"""One test per variant of the base document (section 7) + the planted anomalies (section 5.8)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "donnees")]

from moteur import active_grants, decide, detect_anomalies, effective_access, roles_for_object  # noqa: E402
from securihome import build_dataset, to_frames  # noqa: E402

NOW = pd.Timestamp.now().floor("s")


@pytest.fixture(scope="module")
def t():
    return to_frames(NOW.date())


def eid(t, login):
    return t["EMPLOYES"].set_index("LOGIN").loc[login, "EMPLOYE_ID"]


ANOMALIES = build_dataset()["_anomalies"]


def test_reference_case_A(t):
    d = decide(t, "marie.dupont", "RH_DB.REPORTING.V_ABSENCES", NOW)
    assert (d.decision, d.role_propose, d.regle) == ("ACCORDER", "RH_USER", 6)
    assert d.validateur_id == eid(t, "david.martin")  # data owner RH


def test_B_no_manager_profile_for_a_prepared_table(t):
    d = decide(t, "marie.dupont", "RH_DB.TRANSFORM.SALAIRES", NOW)
    assert d.variante == "B" and d.role_propose == "RH_PREPARE_R"
    assert "MANAGER" not in d.role_propose


def test_C_no_role_covers_the_object(t):
    d = decide(t, "marie.dupont", "RH_DB.FORMATION.V_FORMATIONS", NOW)
    assert d.variante == "C" and d.decision == "EN_ATTENTE"


def test_D_other_group_validated_by_its_owner_and_temporary(t):
    d = decide(t, "marie.dupont", "COMMERCIAL_DB.REPORTING.V_CONTRATS_SIGNES", NOW)
    assert d.role_propose == "COMMERCIAL_USER" and d.validateur_id == eid(t, "julien.petit") and d.regle == 7
    assert d.duree_jours


def test_E_conflict_refused_with_alternative(t):
    d = decide(t, "julien.petit", "FINANCE_DB.TRANSFORM.FACTURES", NOW)
    assert d.decision == "REFUSER" and d.regle == 3 and "V_BUDGET" in (d.alternative or "")


def test_F_unmasked_personal_data_is_temporary_and_validated_by_owner(t):
    d = decide(t, "marie.dupont", "RH_DB.TRANSFORM.SALAIRES", NOW, non_masque=True)
    assert d.role_propose == "RH_SALAIRES_NON_MASQUES" and d.regle == 5 and d.duree_jours == 14
    assert d.validateur_id == eid(t, "david.martin")


def test_G_one_off_need_gets_an_end_date(t):
    d = decide(t, "marie.dupont", "RH_DB.REPORTING.V_ABSENCES", NOW, ponctuel=True, duree_jours=14)
    assert d.duree_jours == 14 and "FOR INTERVAL '14 DAYS'" in d.sql


def test_H_powerbi_dashboard_same_logic(t):
    d = decide(t, "marie.dupont", "POWERBI: Dashboard Effectifs", NOW)
    assert d.role_propose == "RH_USER"


def test_I_data_engineer_uses_the_group_role(t):
    d = decide(t, "maxime.lefort", "OPS_DB.RAW.ALARMES_BRUTES", NOW)
    assert d.role_propose == "OPS_DATA_ENGINEER" and d.variante == "I"


def test_J_nobody_validates_their_own_request(t):
    d = decide(t, "david.martin", "RH_DB.TRANSFORM.SALAIRES", NOW, non_masque=True)
    assert d.regle == 4 and d.validateur_id == eid(t, "isabelle.fournier")


def test_rule1_inactive_person_refused(t):
    d = decide(t, ANOMALIES["parti"], "COMMERCIAL_DB.REPORTING.V_CONTRATS_SIGNES", NOW)
    assert d.decision == "REFUSER" and d.regle == 1


def test_rule2_already_covered(t):
    d = decide(t, "hugo.lambert", "FINANCE_DB.REPORTING.V_BUDGET", NOW)
    assert d.decision == "FERMER" and d.role_propose == "FINANCE_USER"


def test_planted_anomalies_are_all_detected(t):
    types = set(detect_anomalies(t, NOW)["TYPE"])
    assert {"Personne partie avec des rôles", "Rôle hors équipe (changement d'équipe ?)", "Rôle dormant",
            "Accès temporaire qui expire bientôt", "Accès exceptionnel devenu permanent",
            "Accès expiré non retiré"} <= types


def test_expired_grant_is_not_active_even_without_deleted_on(t):
    act = active_grants(t["GRANTS_TO_USERS"], NOW)
    assert act[(act["GRANTEE_NAME"] == ANOMALIES["expire_non_retire"]) & (act["ROLE"] == "OPS_USER")].empty


def test_reporting_role_never_sees_unmasked_salaries(t):
    roles = set(roles_for_object("RH_DB.TRANSFORM.SALAIRES", t["GRANTS_TO_ROLES"], t["ROLES"], include_exceptions=False)["ROLE"])
    assert "RH_SALAIRES_NON_MASQUES" not in roles and "RH_USER" not in roles


def test_marie_has_no_access_at_start(t):
    assert effective_access("marie.dupont", t["GRANTS_TO_USERS"], t["GRANTS_TO_ROLES"], t["OBJETS"], NOW).empty


def test_csv_files_match_tables_and_dataset():
    import csv
    sys.path.insert(0, str(ROOT / "donnees"))
    from generate_sql import DATA_FOR, TABLES, csv_name
    from securihome import build_dataset
    ds = build_dataset()
    for table, key in DATA_FOR.items():
        with open(ROOT / "donnees" / "csv" / csv_name(table), encoding="utf-8") as f:
            rows = list(csv.reader(f))
        assert rows[0] == [c for c, _ in TABLES[table][1]], table
        assert len(rows) - 1 == len(ds[key]), table
        assert all(len(r) == len(rows[0]) for r in rows), table
