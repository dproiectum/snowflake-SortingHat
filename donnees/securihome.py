"""
SecuriHome - fictitious company dataset for SortingHat.

Single source of truth for every generated row:
  * `build_dataset()` returns the governance tables as Python lists of dicts.
    Dates are stored as day offsets relative to "today" (Rel objects), so the
    planted anomalies (role unused for 140 days, access expiring in 2 days...)
    stay true whatever the day the demo is loaded.
  * `to_frames()` renders the dataset as pandas DataFrames (used by tests).
  * `generate_sql.py` renders it as Snowflake INSERT statements.

No real company, person or data is used. Names are drawn from a fixed list
with a fixed seed so the demo is reproducible (Faker is optional, see README).
"""
from __future__ import annotations

import random
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta

SEED = 42
DOMAIN = "securihome.example"
DORMANT_DAYS = 90
REFERENCE_DATE = date(2026, 12, 8)  # CSV dates are anchored here, shifted to "today" at load time  # threshold used by the dashboard (the demo plants a 140-day case)

GROUPS = ["RH", "FINANCE", "COMMERCIAL", "OPS", "MARKETING"]
GROUP_LABELS = {
    "RH": "RH",
    "FINANCE": "Finance",
    "COMMERCIAL": "Commercial",
    "OPS": "Opérations",
    "MARKETING": "Marketing",
    "DATA_PLATEFORME": "Data Plateforme",
    "DIRECTION": "Direction",
}
PROFILES = ["USER", "MANAGER", "ANALYTICS_ENGINEER", "DATA_ENGINEER"]
PROFILE_LEVEL = {"USER": 1, "MANAGER": 2, "ANALYTICS_ENGINEER": 3, "DATA_ENGINEER": 4}


DATE_COLUMNS = {
    "DATE_ARRIVEE", "DATE_DEPART", "DERNIERE_CONNEXION", "CREATED_ON", "DELETED_ON", "EXPIRES_ON",
    "LAST_USED_ON", "DATE_DEBUT", "DATE_FIN", "DATE_CREATION", "DATE_MAJ", "DATE_DECISION", "HORODATAGE",
}


@dataclass(frozen=True)
class Rel:
    """A date relative to today: Rel(-45) = 45 days ago. `ts` = timestamp."""
    days: int
    ts: bool = False
    hour: int = 9

    def to_python(self, today: date):
        d = today + timedelta(days=self.days)
        if self.ts:
            return datetime(d.year, d.month, d.day, self.hour, 0, 0)
        return d


def login_of(first: str, last: str) -> str:
    raw = f"{first}.{last}".lower().replace(" ", "").replace("'", "")
    return unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode()


# --------------------------------------------------------------------------
# Fixed characters (section 5.5 of the base document) + direction
# --------------------------------------------------------------------------
FIXED = [
    # first, last, job, group, profile
    ("Isabelle", "Fournier", "Directrice générale", "DIRECTION", "MANAGER"),
    ("Antoine", "Girard", "Responsable sécurité (RSSI)", "DIRECTION", "MANAGER"),
    ("Paul", "Martin", "Responsable RH", "RH", "MANAGER"),
    ("Claire", "Bernard", "Directrice financière", "FINANCE", "MANAGER"),
    ("Julien", "Petit", "Directeur commercial", "COMMERCIAL", "MANAGER"),
    ("Sophie", "Moreau", "Responsable des opérations", "OPS", "MANAGER"),
    ("Lucas", "Garnier", "Responsable marketing", "MARKETING", "MANAGER"),
    ("Thomas", "Leroy", "Responsable Data Plateforme", "DATA_PLATEFORME", "MANAGER"),
    ("Marie", "Dupont", "Chargée de paie", "RH", "USER"),
    ("Karim", "Haddad", "Data engineer", "DATA_PLATEFORME", "DATA_ENGINEER"),
    ("Léa", "Roux", "Analytics engineer", "MARKETING", "ANALYTICS_ENGINEER"),
    ("Hugo", "Lambert", "Comptable", "FINANCE", "USER"),
    ("Nadia", "Benali", "Administratrice des accès", "DATA_PLATEFORME", "ACCESS_ADMIN"),
]

# Generated staff: (group, profile, job, count)
GENERATED = [
    ("RH", "ANALYTICS_ENGINEER", "Analyste SIRH", 1),
    ("RH", "USER", "Gestionnaire RH", 5),
    ("FINANCE", "ANALYTICS_ENGINEER", "Analyste contrôle de gestion", 1),
    ("FINANCE", "USER", "Comptable", 7),
    ("COMMERCIAL", "ANALYTICS_ENGINEER", "Analyste ventes", 1),
    ("COMMERCIAL", "USER", "Conseiller commercial", 12),
    ("OPS", "ANALYTICS_ENGINEER", "Analyste opérations", 1),
    ("OPS", "USER", "Opérateur de télésurveillance", 10),
    ("MARKETING", "USER", "Chargé de marketing", 4),
    ("DATA_PLATEFORME", "DATA_ENGINEER", "Data engineer", 1),
]

FIRST_NAMES = [
    "Camille", "Nicolas", "Emma", "Mathieu", "Chloé", "Antoine", "Inès", "Romain",
    "Manon", "Alexandre", "Sarah", "Maxime", "Laura", "Quentin", "Julie", "Yanis",
    "Pauline", "Hélène", "Mehdi", "Clara", "Baptiste", "Anaïs", "Théo", "Lina",
    "Vincent", "Océane", "Samuel", "Margaux", "Adrien", "Nina", "Florian", "Zoé",
    "Damien", "Elsa", "Bastien", "Amira", "Cédric", "Lucie", "Rayan", "Justine",
    "Olivier", "Salomé", "Benoît", "Yasmine", "Guillaume", "Agathe",
]
LAST_NAMES = [
    "Lefebvre", "Faure", "Mercier", "Blanc", "Guerin", "Boyer", "Chevalier",
    "Francois", "Legrand", "Gauthier", "Perrin", "Robin", "Clement", "Morin",
    "Nicolas", "Henry", "Roussel", "Mathieu", "Gautier", "Masson", "Marchand",
    "Duval", "Denis", "Dumont", "Marie", "Lemaire", "Noel", "Meyer", "Dufour",
    "Meunier", "Brun", "Blanchard", "Giraud", "Joly", "Riviere", "Lucas",
    "Brunet", "Gaillard", "Barbier", "Arnaud", "Martinez", "Gerard", "Roche",
    "Renard", "Schmitt", "Colin", "Vidal", "Caron", "Picard", "Rey",
]


def _employees(rng: random.Random) -> list[dict]:
    used_names = {(f, l) for f, l, *_ in FIXED}
    rows: list[dict] = []

    def add(first, last, job, group, profile):
        rows.append({
            "EMPLOYE_ID": f"E{len(rows) + 1:03d}",
            "PRENOM": first,
            "NOM": last,
            "EMAIL": f"{login_of(first, last)}@{DOMAIN}",
            "LOGIN": login_of(first, last),
            "POSTE": job,
            "GROUPE": group,
            "PROFIL": profile,
            "MANAGER_ID": None,
            "STATUT": "ACTIF",
            "DATE_ARRIVEE": Rel(-rng.randint(200, 2400)),
            "DATE_DEPART": None,
            "DERNIERE_CONNEXION": Rel(-rng.randint(0, 6), ts=True, hour=rng.randint(8, 18)),
        })

    for f in FIXED:
        add(*f)
    for group, profile, job, count in GENERATED:
        for _ in range(count):
            while True:
                first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
                if (first, last) not in used_names:
                    used_names.add((first, last))
                    break
            add(first, last, job, group, profile)

    by_login = {r["LOGIN"]: r for r in rows}
    managers = {r["GROUPE"]: r["EMPLOYE_ID"] for r in rows if r["PROFIL"] == "MANAGER"}
    dg = by_login["isabelle.fournier"]["EMPLOYE_ID"]
    for r in rows:
        if r["EMPLOYE_ID"] == dg:
            continue
        if r["PROFIL"] == "MANAGER":
            r["MANAGER_ID"] = dg
        else:
            r["MANAGER_ID"] = managers[r["GROUPE"]]

    # Marie is the reference case: recently hired, no RH role yet.
    by_login["marie.dupont"]["DATE_ARRIVEE"] = Rel(-12)
    return rows


# --------------------------------------------------------------------------
# Catalogue: roles, objects, privileges (mirrors sql/01_roles.sql)
# --------------------------------------------------------------------------
ACCESS_ROLE_SUFFIXES = {
    "REPORTING_R": "Lecture des vues de reporting (données sensibles masquées)",
    "PREPARE_R": "Lecture des tables préparées (couche TRANSFORM)",
    "TRANSFORM_RW": "Création et modification des tables et vues TRANSFORM",
    "RAW_RW": "Accès aux données brutes et à l'ingestion (RAW)",
    "PIPELINE_ADMIN": "Création des tâches planifiées, stages et pipes",
    "DEMANDES_APPROVER": "Validation des demandes d'accès du groupe (SortingHat)",
}

PROFILE_COMPOSITION = {
    # profile -> (parent profile or None, access-role suffixes, warehouse roles)
    "USER": (None, ["REPORTING_R"], ["XS_USAGE"]),
    "MANAGER": ("USER", ["PREPARE_R", "DEMANDES_APPROVER"], []),
    "ANALYTICS_ENGINEER": ("USER", ["PREPARE_R", "TRANSFORM_RW"], ["TRANSFORM_ADMIN"]),
    "DATA_ENGINEER": ("ANALYTICS_ENGINEER", ["RAW_RW", "PIPELINE_ADMIN"], []),
}

# (object, type, group, sensitivity, unmasked role, description, privilege layer)
OBJECTS = [
    ("RH_DB.REPORTING.V_ABSENCES", "VIEW", "RH", "PERSONNEL", None, "Absences par salarié (noms visibles, motifs médicaux masqués)", "REPORTING"),
    ("RH_DB.REPORTING.V_EFFECTIFS", "VIEW", "RH", "INTERNE", None, "Effectifs agrégés par service", "REPORTING"),
    ("RH_DB.TRANSFORM.SALAIRES", "TABLE", "RH", "PERSONNEL", "RH_SALAIRES_NON_MASQUES", "Salaires individuels (montants masqués par défaut)", "TRANSFORM"),
    ("RH_DB.TRANSFORM.ABSENCES", "TABLE", "RH", "PERSONNEL", None, "Absences détaillées préparées", "TRANSFORM"),
    ("RH_DB.RAW.ABSENCES_BRUTES", "TABLE", "RH", "PERSONNEL", None, "Export brut du SIRH", "RAW"),
    ("RH_DB.FORMATION.V_FORMATIONS", "VIEW", "RH", "INTERNE", None, "Vue toute neuve sur les formations (aucun rôle encore)", None),
    ("POWERBI: Dashboard Effectifs", "DASHBOARD", "RH", "INTERNE", None, "Workspace Power BI RH", "DASHBOARD"),
    ("FINANCE_DB.REPORTING.V_BUDGET", "VIEW", "FINANCE", "CONFIDENTIEL", None, "Budget vs réalisé par centre de coûts", "REPORTING"),
    ("FINANCE_DB.TRANSFORM.FACTURES", "TABLE", "FINANCE", "CONFIDENTIEL", None, "Factures clients", "TRANSFORM"),
    ("FINANCE_DB.RAW.FACTURES_BRUTES", "TABLE", "FINANCE", "CONFIDENTIEL", None, "Export brut de l'ERP", "RAW"),
    ("POWERBI: Dashboard Budget", "DASHBOARD", "FINANCE", "CONFIDENTIEL", None, "Workspace Power BI Finance", "DASHBOARD"),
    ("COMMERCIAL_DB.REPORTING.V_CONTRATS_SIGNES", "VIEW", "COMMERCIAL", "INTERNE", None, "Contrats signés par mois et par offre", "REPORTING"),
    ("COMMERCIAL_DB.TRANSFORM.CONTRATS", "TABLE", "COMMERCIAL", "INTERNE", None, "Contrats détaillés", "TRANSFORM"),
    ("COMMERCIAL_DB.RAW.CRM_EXPORT", "TABLE", "COMMERCIAL", "INTERNE", None, "Export brut du CRM", "RAW"),
    ("POWERBI: Dashboard Ventes", "DASHBOARD", "COMMERCIAL", "INTERNE", None, "Workspace Power BI Commercial", "DASHBOARD"),
    ("OPS_DB.REPORTING.V_ALARMES", "VIEW", "OPS", "INTERNE", None, "Alarmes par jour, type et région", "REPORTING"),
    ("OPS_DB.TRANSFORM.INTERVENTIONS", "TABLE", "OPS", "INTERNE", None, "Interventions des agents", "TRANSFORM"),
    ("OPS_DB.RAW.ALARMES_BRUTES", "TABLE", "OPS", "INTERNE", None, "Flux brut des centrales d'alarme", "RAW"),
    ("POWERBI: Dashboard Interventions", "DASHBOARD", "OPS", "INTERNE", None, "Workspace Power BI Opérations", "DASHBOARD"),
    ("MARKETING_DB.REPORTING.V_LEADS", "VIEW", "MARKETING", "PERSONNEL", None, "Prospects par campagne (emails masqués)", "REPORTING"),
    ("MARKETING_DB.TRANSFORM.LEADS", "TABLE", "MARKETING", "PERSONNEL", "MARKETING_LEADS_NON_MASQUES", "Prospects détaillés (emails masqués par défaut)", "TRANSFORM"),
    ("MARKETING_DB.RAW.FORMULAIRES_WEB", "TABLE", "MARKETING", "PERSONNEL", None, "Formulaires web bruts", "RAW"),
    ("POWERBI: Dashboard Campagnes", "DASHBOARD", "MARKETING", "INTERNE", None, "Workspace Power BI Marketing", "DASHBOARD"),
    ("GOV_DB.ANNUAIRE.EMPLOYES", "TABLE", "DATA_PLATEFORME", "PERSONNEL", None, "Annuaire SortingHat (synchronisé depuis le SIRH)", "GOV"),
]

CONFLICTS = [
    # Patterns accept * (fnmatch). A conflict exists when the person's roles
    # (with inheritance) contain ROLE_A and the proposed role contains ROLE_B, or the reverse.
    ("ACCESS_ADMIN", "*_DEMANDES_APPROVER", "Séparation des tâches : exécuter les attributions et valider les demandes sont incompatibles"),
    ("COMMERCIAL_MANAGER", "FINANCE_PREPARE_R", "Séparation vente / facturation : le directeur commercial ne consulte pas les factures détaillées de ses propres ventes"),
    ("*_RAW_RW", "*_SALAIRES_NON_MASQUES", "Pas de cumul accès aux données brutes + salaires en clair (risque d'extraction massive)"),
]

RULES = [
    (1, "PERSONNE_ACTIVE", "La personne est-elle active ?", "Sinon : refus"),
    (2, "DEJA_COUVERT", "A-t-elle déjà un rôle qui couvre l'objet ?", "Fermeture : expliquer quel rôle utiliser"),
    (3, "CONFLIT", "Le rôle proposé crée-t-il un conflit avec un rôle actuel ?", "Refus, ou alternative réduite"),
    (4, "AUTO_VALIDATION", "Le demandeur est-il aussi le validateur prévu ?", "Validation par un autre responsable"),
    (5, "DONNEES_PERSONNELLES", "L'objet contient-il des données personnelles non masquées ?", "Double validation (manager + sécurité), accès temporaire obligatoire"),
    (6, "MEME_GROUPE", "Le rôle est-il dans le groupe de la personne ?", "Validation du manager du groupe"),
    (7, "AUTRE_GROUPE", "Sinon", "Validation du manager du groupe propriétaire de l'objet"),
    (8, "PONCTUEL", "Le besoin est-il ponctuel ?", "Date de fin obligatoire"),
]


def _roles_and_privileges():
    roles, gtr = [], []

    def role(name, group, profile, kind, desc, level):
        roles.append({"ROLE_NAME": name, "GROUPE": group, "PROFIL": profile,
                      "TYPE_ROLE": kind, "NIVEAU": level, "DESCRIPTION": desc})

    def grant(priv, on, name, grantee, days=-900):
        gtr.append({"PRIVILEGE": priv, "GRANTED_ON": on, "NAME": name,
                    "GRANTEE_NAME": grantee, "GRANTED_BY": "SECURITYADMIN",
                    "CREATED_ON": Rel(days, ts=True), "DELETED_ON": None})

    for g in GROUPS:
        for suffix, desc in ACCESS_ROLE_SUFFIXES.items():
            role(f"{g}_{suffix}", g, None, "ACCES", desc, 0)
        role(f"WH_{g}_XS_USAGE", g, None, "ACCES", f"Utilisation du warehouse WH_{g}_XS", 0)
        role(f"WH_{g}_TRANSFORM_ADMIN", g, None, "ACCES", f"Utilisation et redimensionnement de WH_{g}_TRANSFORM", 0)
        for p in PROFILES:
            role(f"{g}_{p}", g, p, "PROFIL", f"Profil {p.lower().replace('_', ' ')} du groupe {GROUP_LABELS[g]}", PROFILE_LEVEL[p])

        # role hierarchy: NAME is granted to GRANTEE_NAME (Snowflake convention)
        for p, (parent, suffixes, wh) in PROFILE_COMPOSITION.items():
            if parent:
                grant("USAGE", "ROLE", f"{g}_{parent}", f"{g}_{p}")
            for s in suffixes:
                grant("USAGE", "ROLE", f"{g}_{s}", f"{g}_{p}")
            for w in wh:
                grant("USAGE", "ROLE", f"WH_{g}_{w}", f"{g}_{p}")

        # warehouses
        grant("USAGE", "WAREHOUSE", f"WH_{g}_XS", f"WH_{g}_XS_USAGE")
        for priv in ("USAGE", "OPERATE", "MODIFY", "MONITOR"):
            grant(priv, "WAREHOUSE", f"WH_{g}_TRANSFORM", f"WH_{g}_TRANSFORM_ADMIN")

    # object privileges
    for name, kind, g, _sens, unmasked, _desc, layer in OBJECTS:
        if layer == "REPORTING":
            grant("SELECT", kind, name, f"{g}_REPORTING_R")
        elif layer == "TRANSFORM":
            grant("SELECT", kind, name, f"{g}_PREPARE_R")
            for priv in ("INSERT", "UPDATE", "DELETE"):
                grant(priv, kind, name, f"{g}_TRANSFORM_RW")
        elif layer == "RAW":
            for priv in ("SELECT", "INSERT"):
                grant(priv, kind, name, f"{g}_RAW_RW")
        elif layer == "DASHBOARD":
            grant("VIEW", kind, name, f"{g}_REPORTING_R")
        elif layer == "GOV":
            grant("SELECT", kind, name, "ACCESS_ADMIN")
            grant("SELECT", kind, name, "SORTINGHAT_APP")
        if unmasked:
            grant("SELECT (NON MASQUE)", kind, name, unmasked)

    role("RH_SALAIRES_NON_MASQUES", "RH", None, "EXCEPTION", "Lecture des salaires non masqués (jamais dans un profil, toujours temporaire)", 0)
    role("MARKETING_LEADS_NON_MASQUES", "MARKETING", None, "EXCEPTION", "Lecture des emails prospects non masqués (jamais dans un profil, toujours temporaire)", 0)
    role("ACCESS_ADMIN", "DATA_PLATEFORME", None, "CENTRAL", "Attribue et retire les rôles après validation ; consulte les métadonnées et l'audit", 0)
    role("SORTINGHAT_APP", "DATA_PLATEFORME", None, "CENTRAL", "Propriétaire de l'app SortingHat (droits du propriétaire)", 0)
    grant("USAGE", "WAREHOUSE", "WH_GOV_XS", "ACCESS_ADMIN")
    grant("USAGE", "WAREHOUSE", "WH_GOV_XS", "SORTINGHAT_APP")
    return roles, gtr


# --------------------------------------------------------------------------
# User grants, temporary access, anomalies, requests, audit
# --------------------------------------------------------------------------
def _user_grants(rng, employees):
    by_login = {e["LOGIN"]: e for e in employees}
    gtu = []

    def g(login, role, created, by="ACCESS_ADMIN", expires=None, deleted=None, last_used=None):
        gtu.append({
            "ROLE": role, "GRANTED_TO": "USER", "GRANTEE_NAME": login,
            "GRANTED_BY": by, "CREATED_ON": Rel(created, ts=True),
            "DELETED_ON": Rel(deleted, ts=True) if deleted is not None else None,
            "EXPIRES_ON": Rel(expires, ts=True, hour=18) if expires is not None else None,
            "LAST_USED_ON": Rel(last_used if last_used is not None else -rng.randint(0, 12), ts=True, hour=rng.randint(8, 18)),
        })

    for e in employees:
        if e["GROUPE"] in GROUPS and e["LOGIN"] not in ("marie.dupont",):
            g(e["LOGIN"], f"{e['GROUPE']}_{e['PROFIL']}", e["DATE_ARRIVEE"].days + 1)

    # Data Plateforme works for business groups with the group's role (chargeback)
    g("karim.haddad", "RH_DATA_ENGINEER", -700)
    g("karim.haddad", "FINANCE_DATA_ENGINEER", -500)
    other_de = [e for e in employees if e["GROUPE"] == "DATA_PLATEFORME" and e["PROFIL"] == "DATA_ENGINEER" and e["LOGIN"] != "karim.haddad"][0]
    for grp in ("COMMERCIAL", "OPS", "MARKETING"):
        g(other_de["LOGIN"], f"{grp}_DATA_ENGINEER", -600)
    g("nadia.benali", "ACCESS_ADMIN", -800, by="SECURITYADMIN")
    g("thomas.leroy", "ACCESS_ADMIN", -1000, by="SECURITYADMIN")

    anomalies = {}

    # 1. person who left but still has roles
    com_users = [e for e in employees if e["GROUPE"] == "COMMERCIAL" and e["PROFIL"] == "USER"]
    gone = com_users[-1]
    gone["STATUT"] = "PARTI"
    gone["DATE_DEPART"] = Rel(-45)
    gone["DERNIERE_CONNEXION"] = Rel(-46, ts=True)
    for row in gtu:
        if row["GRANTEE_NAME"] == gone["LOGIN"]:
            row["LAST_USED_ON"] = Rel(-46, ts=True)
    anomalies["parti"] = gone["LOGIN"]

    # 2. moved from Commercial to Ops, kept the old role
    mover = [e for e in employees if e["GROUPE"] == "OPS" and e["PROFIL"] == "USER"][-1]
    mover["POSTE"] = "Opérateur de télésurveillance (ex-Commercial)"
    for row in gtu:
        if row["GRANTEE_NAME"] == mover["LOGIN"]:
            row["CREATED_ON"] = Rel(-30, ts=True)
    g(mover["LOGIN"], "COMMERCIAL_USER", -420, last_used=-33)
    anomalies["mutation"] = mover["LOGIN"]

    # 3. role unused for 140 days
    fin_ae = [e for e in employees if e["GROUPE"] == "FINANCE" and e["PROFIL"] == "ANALYTICS_ENGINEER"][0]
    for row in gtu:
        if row["GRANTEE_NAME"] == fin_ae["LOGIN"]:
            row["LAST_USED_ON"] = Rel(-140, ts=True)
    anomalies["dormant"] = fin_ae["LOGIN"]

    temp = []

    def t(login, role, start, end, demande_id, statut):
        temp.append({"ACCES_ID": f"T{len(temp) + 1:03d}", "EMPLOYE_ID": by_login[login]["EMPLOYE_ID"],
                     "ROLE": role, "DATE_DEBUT": Rel(start, ts=True), "DATE_FIN": Rel(end, ts=True, hour=18),
                     "DEMANDE_ID": demande_id, "STATUT": statut})

    # 4. temporary access expiring in 2 days (Hugo, audit of signed contracts)
    g("hugo.lambert", "COMMERCIAL_USER", -12, expires=2, last_used=-1)
    t("hugo.lambert", "COMMERCIAL_USER", -12, 2, "D002", "ACTIF")
    anomalies["expire_bientot"] = "hugo.lambert"

    # 5. exceptional access became permanent after a new GRANT without RESET EXPIRATION
    mk_user = [e for e in employees if e["GROUPE"] == "MARKETING" and e["PROFIL"] == "USER"][0]
    g(mk_user["LOGIN"], "MARKETING_LEADS_NON_MASQUES", -40, expires=None, last_used=-2)
    t(mk_user["LOGIN"], "MARKETING_LEADS_NON_MASQUES", -40, -10, "D003", "EXPIRE")
    anomalies["devenu_permanent"] = mk_user["LOGIN"]

    # Bonus: expired but never revoked (DELETED_ON stays empty -> native-view trap)
    com_ae = [e for e in employees if e["GROUPE"] == "COMMERCIAL" and e["PROFIL"] == "ANALYTICS_ENGINEER"][0]
    g(com_ae["LOGIN"], "OPS_USER", -17, expires=-3, last_used=-4)
    t(com_ae["LOGIN"], "OPS_USER", -17, -3, "D004", "ACTIF")
    anomalies["expire_non_retire"] = com_ae["LOGIN"]

    # A normal temporary unmasked access (variant F done right)
    rh_ae = [e for e in employees if e["GROUPE"] == "RH" and e["PROFIL"] == "ANALYTICS_ENGINEER"][0]
    g(rh_ae["LOGIN"], "RH_SALAIRES_NON_MASQUES", -4, expires=10, last_used=-1)
    t(rh_ae["LOGIN"], "RH_SALAIRES_NON_MASQUES", -4, 10, "D005", "ACTIF")

    # Variant I done right: Karim works for Marketing with MARKETING_DATA_ENGINEER (temporary mission)
    g("karim.haddad", "MARKETING_DATA_ENGINEER", -20, expires=40)
    t("karim.haddad", "MARKETING_DATA_ENGINEER", -20, 40, "D006", "ACTIF")

    # Variant J history: Paul's temporary unmasked access, expired and revoked properly
    g("paul.martin", "RH_SALAIRES_NON_MASQUES", -59, expires=-38, deleted=-38, last_used=-39)
    t("paul.martin", "RH_SALAIRES_NON_MASQUES", -59, -38, "D001", "RETIRE")

    # Old, properly revoked grant (history)
    g("hugo.lambert", "FINANCE_ANALYTICS_ENGINEER", -300, deleted=-200, last_used=-201)

    return gtu, temp, anomalies


def _requests(employees, anomalies):
    by_login = {e["LOGIN"]: e for e in employees}
    eid = lambda login: by_login[login]["EMPLOYE_ID"]  # noqa: E731
    mk_user, com_ae, rh_ae = anomalies["devenu_permanent"], anomalies["expire_non_retire"], None
    rh_ae = [e for e in employees if e["GROUPE"] == "RH" and e["PROFIL"] == "ANALYTICS_ENGINEER"][0]["LOGIN"]

    D, DEC, J = [], [], []

    def req(did, who, obj, motif, duree, statut, created, role, rule, validator, executor, decision, why, decided):
        D.append({"DEMANDE_ID": did, "DEMANDEUR_ID": eid(who), "OBJET": obj, "MOTIF": motif,
                  "DUREE_JOURS": duree, "NON_MASQUE": "NON_MASQUES" in (role or ""),
                  "STATUT": statut, "DATE_CREATION": Rel(created, ts=True, hour=10),
                  "DATE_MAJ": Rel(decided if decided is not None else created, ts=True, hour=15)})
        DEC.append({"DECISION_ID": f"X{did[1:]}", "DEMANDE_ID": did, "ROLE_PROPOSE": role,
                    "REGLE_APPLIQUEE": rule, "VALIDATEUR_ID": eid(validator) if validator else None,
                    "VALIDATEUR_SECURITE_ID": eid("antoine.girard") if (role or "").endswith("NON_MASQUES") else None,
                    "EXECUTANT_ID": eid(executor) if executor else None, "DECISION": decision,
                    "MOTIF": why, "DATE_DECISION": Rel(decided, ts=True, hour=15) if decided is not None else None})
        J.append({"HORODATAGE": Rel(created, ts=True, hour=10), "ACTEUR_ID": eid(who), "ACTION": "DEMANDE_CREEE",
                  "CIBLE": obj, "DETAIL": motif, "DECIDE_PAR": None, "EXECUTE_PAR": None, "DEMANDE_ID": did})
        if decided is not None and validator:
            J.append({"HORODATAGE": Rel(decided, ts=True, hour=14), "ACTEUR_ID": eid(validator),
                      "ACTION": "DEMANDE_APPROUVEE" if decision != "REFUSER" else "DEMANDE_REFUSEE",
                      "CIBLE": obj, "DETAIL": why, "DECIDE_PAR": eid(validator), "EXECUTE_PAR": None, "DEMANDE_ID": did})
        if executor:
            J.append({"HORODATAGE": Rel(decided, ts=True, hour=16), "ACTEUR_ID": eid(executor), "ACTION": "ROLE_ATTRIBUE",
                      "CIBLE": f"{role} -> {who}", "DETAIL": "GRANT exécuté par la procédure contrôlée",
                      "DECIDE_PAR": eid(validator) if validator else None, "EXECUTE_PAR": eid(executor), "DEMANDE_ID": did})

    req("D001", "paul.martin", "RH_DB.TRANSFORM.SALAIRES", "Préparer la campagne de révision salariale (montants réels)", 21,
        "APPROUVEE", -60, "RH_SALAIRES_NON_MASQUES", 4, "isabelle.fournier", "nadia.benali", "ACCORDER_AUTREMENT",
        "Variante J : Paul ne valide pas sa propre demande ; validation par la Direction générale et le RSSI, 21 jours", -59)
    req("D002", "hugo.lambert", "COMMERCIAL_DB.REPORTING.V_CONTRATS_SIGNES", "Audit de rapprochement contrats / factures (2 semaines)", 14,
        "APPROUVEE", -13, "COMMERCIAL_USER", 7, "julien.petit", "nadia.benali", "ACCORDER_AUTREMENT",
        "Variante D + G : rôle d'un autre groupe, validé par son data owner, avec date de fin", -12)
    req("D003", mk_user, "MARKETING_DB.TRANSFORM.LEADS", "Dédoublonnage des prospects avant campagne", 30,
        "APPROUVEE", -41, "MARKETING_LEADS_NON_MASQUES", 5, "lucas.garnier", "thomas.leroy", "ACCORDER_AUTREMENT",
        "Variante F : double validation (manager + RSSI), 30 jours", -40)
    req("D004", com_ae, "OPS_DB.REPORTING.V_ALARMES", "Analyse croisée ventes / alarmes", 14,
        "APPROUVEE", -18, "OPS_USER", 7, "sophie.moreau", "nadia.benali", "ACCORDER_AUTREMENT",
        "Variante D + G : rôle d'un autre groupe, temporaire", -17)
    req("D005", rh_ae, "RH_DB.TRANSFORM.SALAIRES", "Contrôle de l'égalité salariale (index égalité)", 14,
        "APPROUVEE", -5, "RH_SALAIRES_NON_MASQUES", 5, "paul.martin", "nadia.benali", "ACCORDER_AUTREMENT",
        "Variante F : données personnelles non masquées, double validation, 14 jours", -4)
    req("D006", "karim.haddad", "MARKETING_DB.RAW.FORMULAIRES_WEB", "Nouveau pipeline d'ingestion des formulaires web", 60,
        "APPROUVEE", -21, "MARKETING_DATA_ENGINEER", 7, "lucas.garnier", "nadia.benali", "ACCORDER",
        "Variante I : rôle du groupe Marketing pour que le coût soit refacturé au Marketing", -20)
    req("D007", "julien.petit", "FINANCE_DB.TRANSFORM.FACTURES", "Suivre la facturation de mes équipes", None,
        "REFUSEE", -30, "FINANCE_USER", 3, "claire.bernard", None, "REFUSER",
        "Variante E : conflit vente / facturation. Alternative proposée : FINANCE_DB.REPORTING.V_BUDGET agrégé", -29)
    req("D008", "marie.dupont", "RH_DB.REPORTING.V_ABSENCES", "Préparer la paie du mois à partir des absences", None,
        "EN_ATTENTE", -1, "RH_USER", 6, "paul.martin", None, "ACCORDER",
        "Cas de référence : rôle du groupe de la personne, validation par le manager RH", None)
    # D008 is pending: no validator decision yet
    DEC[-1]["DATE_DECISION"] = None
    J = [j for j in J if not (j["DEMANDE_ID"] == "D008" and j["ACTION"] != "DEMANDE_CREEE")]
    for i, j in enumerate(sorted(J, key=lambda r: r["HORODATAGE"].days), start=1):
        j["EVENEMENT_ID"] = f"J{i:04d}"
    return D, DEC, J


def build_dataset() -> dict:
    rng = random.Random(SEED)
    employees = _employees(rng)
    roles, gtr = _roles_and_privileges()
    gtu, temp, anomalies = _user_grants(rng, employees)
    demandes, decisions, journal = _requests(employees, anomalies)
    by_id = {e["EMPLOYE_ID"]: e for e in employees}

    objets = []
    owners = {e["GROUPE"]: e["EMPLOYE_ID"] for e in employees if e["PROFIL"] == "MANAGER"}
    for i, (name, kind, g, sens, unmasked, desc, _layer) in enumerate(OBJECTS, start=1):
        objets.append({"OBJET_ID": f"O{i:03d}", "NOM_COMPLET": name, "TYPE_OBJET": kind,
                       "GROUPE_PROPRIETAIRE": g, "SENSIBILITE": sens, "DATA_OWNER_ID": owners[g],
                       "ROLE_NON_MASQUE": unmasked, "DESCRIPTION": desc})
    for g in GROUPS:
        for wh, sens in ((f"WH_{g}_XS", "INTERNE"), (f"WH_{g}_TRANSFORM", "INTERNE")):
            objets.append({"OBJET_ID": f"O{len(objets) + 1:03d}", "NOM_COMPLET": wh, "TYPE_OBJET": "WAREHOUSE",
                           "GROUPE_PROPRIETAIRE": g, "SENSIBILITE": sens, "DATA_OWNER_ID": owners[g],
                           "ROLE_NON_MASQUE": None, "DESCRIPTION": f"Warehouse {'courant' if wh.endswith('XS') else 'de transformation'} du groupe {GROUP_LABELS[g]}"})

    return {
        "EMPLOYES": employees,
        "ROLES": roles,
        "OBJETS": objets,
        "CONFLITS": [{"ROLE_A": a, "ROLE_B": b, "MOTIF": m} for a, b, m in CONFLICTS],
        "REGLES": [{"ORDRE": o, "CODE": c, "QUESTION": q, "DECISION": d, "ACTIVE": True} for o, c, q, d in RULES],
        "GRANTS_TO_ROLES": gtr,
        "GRANTS_TO_USERS": gtu,
        "ACCES_TEMPORAIRES": temp,
        "DEMANDES": demandes,
        "DECISIONS": decisions,
        "JOURNAL": journal,
        "_anomalies": anomalies,
        "_by_id": by_id,
    }


def to_frames(today: date | None = None) -> dict:
    """Render the dataset as pandas DataFrames with real dates (used by tests)."""
    import pandas as pd

    today = today or date.today()
    ds = build_dataset()
    frames = {}
    for name, rows in ds.items():
        if name.startswith("_"):
            continue
        rendered = [{k: (v.to_python(today) if isinstance(v, Rel) else v) for k, v in r.items()} for r in rows]
        df = pd.DataFrame(rendered)
        for col in df.columns:
            if col in DATE_COLUMNS:
                df[col] = pd.to_datetime(df[col])
        frames[name] = df
    return frames
