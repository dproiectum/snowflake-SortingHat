"""
SortingHat decision engine - pure Python / pandas, no Snowflake dependency.

Every function takes plain DataFrames with the same columns as the GOV_DB
tables (and the SNOWFLAKE.ACCOUNT_USAGE views they mirror), so the engine is
unit-tested locally and runs unchanged inside Streamlit in Snowflake.

Snowflake convention for role grants (GRANTS_TO_ROLES):
    GRANTED_ON = 'ROLE', NAME = granted role, GRANTEE_NAME = role that receives it
    -> GRANTEE_NAME inherits every privilege of NAME.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fnmatch import fnmatch

import pandas as pd

PROFILE_LEVEL = {"USER": 1, "MANAGER": 2, "ANALYTICS_ENGINEER": 3, "DATA_ENGINEER": 4}
BUSINESS_GROUPS = ["RH", "FINANCE", "COMMERCIAL", "OPS", "MARKETING"]
DEFAULT_EXCEPTION_DAYS = 14
DEFAULT_CROSS_GROUP_DAYS = 30


# ---------------------------------------------------------------------------
# Role graph
# ---------------------------------------------------------------------------
def _active(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["DELETED_ON"].isna()] if "DELETED_ON" in df else df


def role_edges(gtr: pd.DataFrame) -> pd.DataFrame:
    e = _active(gtr)
    e = e[e["GRANTED_ON"] == "ROLE"]
    return e[["NAME", "GRANTEE_NAME"]].rename(columns={"NAME": "CHILD", "GRANTEE_NAME": "PARENT"})


def descendants(roles, gtr: pd.DataFrame) -> set[str]:
    """Roles inherited by `roles` (including themselves)."""
    edges = role_edges(gtr)
    children = edges.groupby("PARENT")["CHILD"].apply(set).to_dict()
    seen, todo = set(), list(roles)
    while todo:
        r = todo.pop()
        if r in seen:
            continue
        seen.add(r)
        todo.extend(children.get(r, ()))
    return seen


def ancestors(roles, gtr: pd.DataFrame) -> set[str]:
    """Roles that inherit `roles` (including themselves)."""
    edges = role_edges(gtr)
    parents = edges.groupby("CHILD")["PARENT"].apply(set).to_dict()
    seen, todo = set(), list(roles)
    while todo:
        r = todo.pop()
        if r in seen:
            continue
        seen.add(r)
        todo.extend(parents.get(r, ()))
    return seen


# ---------------------------------------------------------------------------
# Person sheet
# ---------------------------------------------------------------------------
def active_grants(gtu: pd.DataFrame, now: pd.Timestamp) -> pd.DataFrame:
    """Active grants = not revoked AND not expired.
    Trap: an expired grant keeps DELETED_ON empty until it is really removed,
    so filtering on DELETED_ON alone is wrong."""
    m = gtu["DELETED_ON"].isna() & (gtu["EXPIRES_ON"].isna() | (gtu["EXPIRES_ON"] > now))
    return gtu[m]


def person_roles(login: str, gtu, gtr, roles, now) -> pd.DataFrame:
    """Direct + inherited roles of a person, with origin."""
    direct = active_grants(gtu, now)
    direct = direct[direct["GRANTEE_NAME"] == login]
    rows = []
    for _, g in direct.iterrows():
        rows.append({"ROLE": g["ROLE"], "ORIGINE": "Direct", "VIA": None,
                     "ATTRIBUE_PAR": g["GRANTED_BY"], "ATTRIBUE_LE": g["CREATED_ON"],
                     "EXPIRE_LE": g["EXPIRES_ON"], "DERNIER_USAGE": g["LAST_USED_ON"]})
        for inherited in sorted(descendants([g["ROLE"]], gtr) - {g["ROLE"]}):
            rows.append({"ROLE": inherited, "ORIGINE": "Hérité", "VIA": g["ROLE"],
                         "ATTRIBUE_PAR": None, "ATTRIBUE_LE": None, "EXPIRE_LE": None, "DERNIER_USAGE": None})
    df = pd.DataFrame(rows, columns=["ROLE", "ORIGINE", "VIA", "ATTRIBUE_PAR", "ATTRIBUE_LE", "EXPIRE_LE", "DERNIER_USAGE"])
    if df.empty:
        return df.assign(GROUPE=None, TYPE_ROLE=None)
    meta = roles[["ROLE_NAME", "GROUPE", "TYPE_ROLE"]].rename(columns={"ROLE_NAME": "ROLE"})
    return df.merge(meta, on="ROLE", how="left")


def effective_access(login: str, gtu, gtr, objets, now) -> pd.DataFrame:
    """What the person can really reach: object, privilege, sensitivity, through which direct role."""
    direct = active_grants(gtu, now)
    direct = direct[direct["GRANTEE_NAME"] == login]["ROLE"].tolist()
    privs = _active(gtr)
    privs = privs[privs["GRANTED_ON"] != "ROLE"]
    rows = []
    for d in direct:
        clos = descendants([d], gtr)
        sub = privs[privs["GRANTEE_NAME"].isin(clos)]
        for _, p in sub.iterrows():
            rows.append({"OBJET": p["NAME"], "TYPE": p["GRANTED_ON"], "PRIVILEGE": p["PRIVILEGE"],
                         "ROLE_PORTEUR": p["GRANTEE_NAME"], "VIA_ROLE": d})
    df = pd.DataFrame(rows, columns=["OBJET", "TYPE", "PRIVILEGE", "ROLE_PORTEUR", "VIA_ROLE"])
    if df.empty:
        return df.assign(SENSIBILITE=None)
    df = (df.groupby(["OBJET", "TYPE", "VIA_ROLE"], as_index=False)
            .agg(PRIVILEGES=("PRIVILEGE", lambda s: ", ".join(sorted(set(s)))),
                 ROLE_PORTEUR=("ROLE_PORTEUR", "first")))
    sens = objets[["NOM_COMPLET", "SENSIBILITE"]].rename(columns={"NOM_COMPLET": "OBJET"})
    return df.merge(sens, on="OBJET", how="left").sort_values(["SENSIBILITE", "OBJET"], na_position="last")


# ---------------------------------------------------------------------------
# Object sheet
# ---------------------------------------------------------------------------
def roles_for_object(obj: str, gtr, roles, include_exceptions=True) -> pd.DataFrame:
    privs = _active(gtr)
    direct = privs[(privs["NAME"] == obj) & (privs["GRANTED_ON"] != "ROLE")]
    if not include_exceptions:
        direct = direct[~direct["PRIVILEGE"].str.contains("NON MASQUE")]
    rows = []
    for role_name, grp in direct.groupby("GRANTEE_NAME"):
        p = ", ".join(sorted(set(grp["PRIVILEGE"])))
        rows.append({"ROLE": role_name, "DIRECT": True, "VIA": None, "PRIVILEGES": p})
        for anc in sorted(ancestors([role_name], gtr) - {role_name}):
            rows.append({"ROLE": anc, "DIRECT": False, "VIA": role_name, "PRIVILEGES": p})
    df = pd.DataFrame(rows, columns=["ROLE", "DIRECT", "VIA", "PRIVILEGES"])
    if df.empty:
        return df.assign(GROUPE=None, PROFIL=None, TYPE_ROLE=None, NIVEAU=None)
    df = (df.sort_values("DIRECT", ascending=False).drop_duplicates("ROLE")
            .merge(roles.rename(columns={"ROLE_NAME": "ROLE"})[["ROLE", "GROUPE", "PROFIL", "TYPE_ROLE", "NIVEAU"]],
                   on="ROLE", how="left"))
    return df.sort_values(["DIRECT", "NIVEAU", "ROLE"], ascending=[False, True, True])


def people_for_object(obj: str, gtu, gtr, roles, employes, now) -> pd.DataFrame:
    covering = set(roles_for_object(obj, gtr, roles)["ROLE"])
    g = active_grants(gtu, now)
    g = g[g["ROLE"].isin(covering)]
    df = g.merge(employes, left_on="GRANTEE_NAME", right_on="LOGIN", how="left")
    return df[["PRENOM", "NOM", "EMAIL", "GROUPE", "STATUT", "ROLE", "EXPIRES_ON", "LAST_USED_ON"]]


# ---------------------------------------------------------------------------
# Anomalies
# ---------------------------------------------------------------------------
def _conflict_hits(have: set[str], other: set[str], conflits: pd.DataFrame) -> list[str]:
    hits = []
    for _, c in conflits.iterrows():
        a, b = c["ROLE_A"], c["ROLE_B"]
        if (any(fnmatch(r, a) for r in have) and any(fnmatch(r, b) for r in other)) or \
           (any(fnmatch(r, b) for r in have) and any(fnmatch(r, a) for r in other)):
            hits.append(c["MOTIF"])
    return hits


def detect_anomalies(t: dict, now: pd.Timestamp, dormant_days: int = 90, soon_days: int = 7) -> pd.DataFrame:
    emp, gtu, gtr, roles, temp = t["EMPLOYES"], t["GRANTS_TO_USERS"], t["GRANTS_TO_ROLES"], t["ROLES"], t["ACCES_TEMPORAIRES"]
    act = active_grants(gtu, now).merge(emp, left_on="GRANTEE_NAME", right_on="LOGIN", how="left")
    act = act.merge(roles[["ROLE_NAME", "GROUPE", "TYPE_ROLE"]].rename(columns={"ROLE_NAME": "ROLE", "GROUPE": "GROUPE_ROLE"}),
                    on="ROLE", how="left")
    temp_pairs = set(zip(temp["EMPLOYE_ID"], temp["ROLE"]))
    out = []

    def add(sev, kind, r, detail, action):
        out.append({"GRAVITE": sev, "TYPE": kind, "PERSONNE": f"{r['PRENOM']} {r['NOM']}", "EMAIL": r["EMAIL"],
                    "LOGIN": r["LOGIN"], "ROLE": r.get("ROLE"), "DETAIL": detail, "ACTION_RECOMMANDEE": action})

    for _, r in act.iterrows():
        if r["STATUT"] != "ACTIF":
            add("HAUTE", "Personne partie avec des rôles", r,
                f"Partie le {pd.Timestamp(r['DATE_DEPART']).date()}, a encore {r['ROLE']}", f"REVOKE ROLE {r['ROLE']} et désactiver l'utilisateur")
        elif (r["TYPE_ROLE"] == "PROFIL" and r["GROUPE"] in BUSINESS_GROUPS and r["GROUPE_ROLE"] != r["GROUPE"]
              and (r["EMPLOYE_ID"], r["ROLE"]) not in temp_pairs):
            add("MOYENNE", "Rôle hors équipe (changement d'équipe ?)", r,
                f"Groupe actuel {r['GROUPE']}, rôle du groupe {r['GROUPE_ROLE']} sans accès temporaire associé",
                "Confirmer avec le manager, puis REVOKE")
        if pd.notna(r["LAST_USED_ON"]) and r["LAST_USED_ON"] < now - pd.Timedelta(days=dormant_days):
            days = (now.normalize() - r["LAST_USED_ON"].normalize()).days
            add("MOYENNE", "Rôle dormant", r, f"{r['ROLE']} non utilisé depuis {days} jours (seuil {dormant_days})",
                "Revue des accès : confirmer le besoin ou retirer")
        if pd.notna(r["EXPIRES_ON"]) and r["EXPIRES_ON"] <= now + pd.Timedelta(days=soon_days):
            days = max((r["EXPIRES_ON"].normalize() - now.normalize()).days, 0)
            add("INFO", "Accès temporaire qui expire bientôt", r, f"{r['ROLE']} expire dans {days} jour(s)",
                "Rappel au manager : prolonger ou laisser expirer")
        if r["TYPE_ROLE"] == "EXCEPTION" and (r["EMPLOYE_ID"], r["ROLE"]) not in temp_pairs:
            add("HAUTE", "Accès exceptionnel sans ticket", r, f"{r['ROLE']} sans demande ni date de fin", "REVOKE immédiat")

    # Expired but never revoked: DELETED_ON empty while EXPIRES_ON is past
    exp = gtu[gtu["DELETED_ON"].isna() & gtu["EXPIRES_ON"].notna() & (gtu["EXPIRES_ON"] <= now)]
    for _, r in exp.merge(emp, left_on="GRANTEE_NAME", right_on="LOGIN").iterrows():
        add("HAUTE", "Accès expiré non retiré", r,
            f"{r['ROLE']} expiré le {r['EXPIRES_ON'].date()}, toujours présent (DELETED_ON vide)", f"REVOKE ROLE {r['ROLE']}")

    # Exceptional access that became permanent (new GRANT without RESET EXPIRATION)
    last_temp = temp[temp["STATUT"] != "RETIRE"].sort_values("DATE_FIN").groupby(["EMPLOYE_ID", "ROLE"]).tail(1)
    for _, tr in last_temp.iterrows():
        e = emp[emp["EMPLOYE_ID"] == tr["EMPLOYE_ID"]].iloc[0]
        g = act[(act["GRANTEE_NAME"] == e["LOGIN"]) & (act["ROLE"] == tr["ROLE"])]
        for _, gr in g.iterrows():
            if pd.isna(gr["EXPIRES_ON"]) or gr["EXPIRES_ON"] > tr["DATE_FIN"] + pd.Timedelta(days=1):
                add("HAUTE", "Accès exceptionnel devenu permanent", gr,
                    f"Prévu jusqu'au {tr['DATE_FIN'].date()} (demande {tr['DEMANDE_ID']}), attribution sans fin dans Snowflake",
                    "GRANT ... UNTIL avec RESET EXPIRATION, ou REVOKE")

    # Segregation-of-duties conflicts already held
    for login, grp in act.groupby("GRANTEE_NAME"):
        have = descendants(grp["ROLE"].tolist(), gtr)
        for motif in set(_conflict_hits(have, have, t["CONFLITS"])):
            add("HAUTE", "Conflit de rôles", grp.iloc[0], motif, "Retirer l'un des deux rôles")

    order = {"HAUTE": 0, "MOYENNE": 1, "INFO": 2}
    df = pd.DataFrame(out, columns=["GRAVITE", "TYPE", "PERSONNE", "EMAIL", "LOGIN", "ROLE", "DETAIL", "ACTION_RECOMMANDEE"])
    return df.sort_values("GRAVITE", key=lambda s: s.map(order)).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Decision engine
# ---------------------------------------------------------------------------
@dataclass
class Decision:
    decision: str                       # ACCORDER | ACCORDER_AUTREMENT | EN_ATTENTE | REFUSER | FERMER
    role_propose: str | None = None
    regle: int | None = None
    variante: str | None = None
    validateur_id: str | None = None
    validateur_securite_id: str | None = None
    duree_jours: int | None = None
    message: str = ""
    sql: str | None = None
    warehouse: str | None = None
    etapes: list = field(default_factory=list)
    alternative: str | None = None

    @property
    def statut_demande(self) -> str:
        return {"REFUSER": "REFUSEE", "FERMER": "FERMEE"}.get(self.decision, "EN_ATTENTE")


def _rule_active(regles: pd.DataFrame | None, n: int) -> bool:
    if regles is None or regles.empty:
        return True
    r = regles[regles["ORDRE"] == n]
    return r.empty or bool(r.iloc[0]["ACTIVE"])


def decide(t: dict, login: str, objet: str, now: pd.Timestamp, non_masque: bool = False,
           ponctuel: bool = False, duree_jours: int | None = None) -> Decision:
    emp_df, gtu, gtr, roles, objets = t["EMPLOYES"], t["GRANTS_TO_USERS"], t["GRANTS_TO_ROLES"], t["ROLES"], t["OBJETS"]
    regles = t.get("REGLES")
    emp = emp_df[emp_df["LOGIN"] == login].iloc[0]
    obj = objets[objets["NOM_COMPLET"] == objet].iloc[0]
    G = obj["GROUPE_PROPRIETAIRE"]
    name = lambda eid: (lambda r: f"{r['PRENOM']} {r['NOM']}")(emp_df[emp_df["EMPLOYE_ID"] == eid].iloc[0])  # noqa: E731
    steps = []

    def step(n, label, result, state="ok"):
        steps.append({"N": n, "ETAPE": label, "RESULTAT": result, "ETAT": state})

    step("1", "Préciser l'objet", f"{objet} ({obj['TYPE_OBJET']}, {obj['SENSIBILITE']}, groupe {G})", "info")
    if non_masque and pd.isna(obj["ROLE_NON_MASQUE"]):
        step("1", "Version non masquée", "Cet objet n'a pas de version non masquée : demande traitée en accès standard", "info")
        non_masque = False

    # Rule 1 - active person
    if _rule_active(regles, 1) and emp["STATUT"] != "ACTIF":
        step("R1", "La personne est-elle active ?", f"Non ({emp['STATUT']})", "stop")
        return Decision("REFUSER", regle=1, message="La personne n'est plus active : aucun accès ne peut être attribué.", etapes=steps)
    step("R1", "La personne est-elle active ?", "Oui")

    # Roles that cover the object
    cov = roles_for_object(objet, gtr, roles, include_exceptions=non_masque)
    if non_masque:
        cov = cov[cov["ROLE"] == obj["ROLE_NON_MASQUE"]]
    covering = set(cov["ROLE"])
    step("2", "Chercher les rôles qui donnent accès", ", ".join(cov["ROLE"].head(8)) or "Aucun", "info")

    # Rule 2 - already covered?
    mine = person_roles(login, gtu, gtr, roles, now)
    mine_direct = set(mine[mine["ORIGINE"] == "Direct"]["ROLE"])
    have = set(mine["ROLE"])
    wh = f"WH_{G}_XS" if G in BUSINESS_GROUPS else "WH_GOV_XS"
    if _rule_active(regles, 2) and covering & have:
        via = mine[mine["ROLE"].isin(covering)]
        first = via.iloc[0]
        use = first["VIA"] if pd.notna(first["VIA"]) else first["ROLE"]
        step("R2", "A-t-elle déjà un rôle qui couvre l'objet ?", f"Oui : {use}", "stop")
        return Decision("FERMER", role_propose=use, regle=2, warehouse=wh, etapes=steps,
                        message=f"Accès déjà possible : utilise le rôle {use} et le warehouse {wh} (USE ROLE {use}; USE WAREHOUSE {wh};).")
    step("R2", "A-t-elle déjà un rôle qui couvre l'objet ?", "Non")

    # Choose the smallest sufficient role
    same_group = emp["GROUPE"] == G
    if same_group:
        target = f"{G}_{emp['PROFIL']}" if emp["PROFIL"] in PROFILE_LEVEL else f"{G}_USER"
    elif emp["GROUPE"] == "DATA_PLATEFORME" and emp["PROFIL"] == "DATA_ENGINEER":
        target = f"{G}_DATA_ENGINEER"   # variant I: work for a group with that group's role (chargeback)
    else:
        target = f"{G}_USER"
    variante, decision, alternative = None, "ACCORDER", None

    if not covering:
        step("3", "Choisir le plus petit rôle", "Aucun rôle ne couvre l'objet", "stop")
        if G not in BUSINESS_GROUPS:
            return Decision("REFUSER", regle=None, variante=None, etapes=steps,
                            message="Objet réservé aux rôles centraux (ACCESS_ADMIN, app SortingHat) : pas d'accès métier possible.")
        schema = objet.split(".")[1] if "." in objet else "OBJET"
        new_role = f"{G}_{schema}_R"
        return Decision("EN_ATTENTE", role_propose=new_role, regle=None, variante="C", validateur_id=obj["DATA_OWNER_ID"],
                        etapes=steps, warehouse=wh,
                        message=(f"Aucun rôle ne couvre cet objet. Créer le rôle d'accès {new_role} avec le data owner "
                                 f"({name(obj['DATA_OWNER_ID'])}), le rattacher au bon profil, puis attribuer."),
                        sql=(f"CREATE ROLE {new_role};\nGRANT USAGE ON SCHEMA {'.'.join(objet.split('.')[:2])} TO ROLE {new_role};\n"
                             f"GRANT SELECT ON VIEW {objet} TO ROLE {new_role};\nGRANT ROLE {new_role} TO ROLE {G}_USER;"))
    if non_masque:
        proposed = obj["ROLE_NON_MASQUE"]
        variante, decision = "F", "ACCORDER_AUTREMENT"
        step("3", "Choisir le plus petit rôle", f"{proposed} (rôle d'exception, jamais dans un profil)")
    else:
        allowed = descendants([target], gtr)
        candidates = cov[(cov["TYPE_ROLE"] == "PROFIL") & cov["ROLE"].isin(allowed)].sort_values("NIVEAU")
        if not candidates.empty:
            proposed = candidates.iloc[0]["ROLE"]
            bigger = [r for r in cov[cov["TYPE_ROLE"] == "PROFIL"]["ROLE"] if r != proposed]
            step("3", "Choisir le plus petit rôle", f"{proposed} (écartés : {', '.join(bigger[:4]) or '-'})")
            if not same_group:
                variante = "I" if target.endswith("_DATA_ENGINEER") else "D"
        else:
            access = cov[(cov["DIRECT"]) & (cov["TYPE_ROLE"] == "ACCES")]
            if access.empty:
                step("3", "Choisir le plus petit rôle", "Seuls des rôles centraux couvrent l'objet", "stop")
                return Decision("REFUSER", regle=None, etapes=steps,
                                message=("Objet réservé aux rôles centraux (" + ", ".join(sorted(covering)) +
                                         ") : aucun rôle métier ne peut y donner accès."))
            proposed = access.iloc[0]["ROLE"]
            variante, decision = "B", "ACCORDER_AUTREMENT"
            smallest_profile = cov[cov["TYPE_ROLE"] == "PROFIL"].sort_values("NIVEAU")
            sp = smallest_profile.iloc[0]["ROLE"] if not smallest_profile.empty else "-"
            step("3", "Choisir le plus petit rôle",
                 f"Seul un profil supérieur couvre l'objet ({sp}) : on ne donne pas ce profil, mais le rôle d'accès {proposed}")
            alternative = f"Si toute l'équipe en a besoin : rattacher {proposed} au profil {target}."

    step("4", "Regarder le profil de la personne",
         f"{emp['PRENOM']} {emp['NOM']} - {emp['POSTE']} - groupe {emp['GROUPE']} - rôles directs : {', '.join(sorted(mine_direct)) or 'aucun'}", "info")

    # Rule 3 - conflicts
    if _rule_active(regles, 3):
        hits = _conflict_hits(have, descendants([proposed], gtr), t["CONFLITS"])
        if hits:
            step("R3", "Le rôle proposé crée-t-il un conflit ?", hits[0], "stop")
            alt_views = objets[(objets["GROUPE_PROPRIETAIRE"] == G) & (objets["TYPE_OBJET"] == "VIEW")
                               & objets["NOM_COMPLET"].str.contains(".REPORTING.", regex=False)]
            alt = None
            for v in alt_views["NOM_COMPLET"]:
                if not _conflict_hits(have, descendants([f"{G}_USER"], gtr), t["CONFLITS"]):
                    alt = v
                    break
            return Decision("REFUSER", role_propose=proposed, regle=3, variante="E", etapes=steps,
                            validateur_id=obj["DATA_OWNER_ID"],
                            alternative=f"Accorder autrement : vue agrégée {alt} via {G}_USER" if alt else None,
                            message=f"Refus : {hits[0]}.")
        step("R3", "Le rôle proposé crée-t-il un conflit ?", "Non")

    # Rules 4-7 - who validates
    validator = obj["DATA_OWNER_ID"]
    regle = 6 if same_group else 7
    if _rule_active(regles, 4) and validator == emp["EMPLOYE_ID"]:
        validator = emp["MANAGER_ID"]
        regle, variante = 4, "J"
        step("R4", "Le demandeur est-il aussi le validateur ?", f"Oui : validation par {name(validator)}", "warn")
    else:
        step("R4", "Le demandeur est-il aussi le validateur ?", "Non")

    sec = None
    duree = duree_jours
    if non_masque and _rule_active(regles, 5):
        rssi = emp_df[emp_df["POSTE"].str.contains("RSSI", na=False)]
        sec = rssi.iloc[0]["EMPLOYE_ID"] if not rssi.empty else None
        duree = duree or DEFAULT_EXCEPTION_DAYS
        regle = min(regle, 5)
        step("R5", "Données personnelles non masquées ?", f"Oui : double validation (data owner + {name(sec) if sec else 'sécurité'}), {duree} jours maximum", "warn")
    else:
        step("R5", "Données personnelles non masquées ?", "Non")

    step("R6" if same_group else "R7", "Qui valide ?",
         f"{name(validator)} ({'manager du groupe de la personne' if same_group else 'data owner du groupe ' + G})")

    if ponctuel or (not same_group and variante == "D"):
        duree = duree or DEFAULT_CROSS_GROUP_DAYS
        decision = "ACCORDER_AUTREMENT"
        if variante in (None, "D") and ponctuel:
            variante = "G" if variante is None else "D+G"
        step("R8", "Le besoin est-il ponctuel ?", f"Accès temporaire : {duree} jours, retrait automatique", "warn")
    else:
        step("R8", "Le besoin est-il ponctuel ?", "Non : accès permanent lié au poste" if not duree else f"{duree} jours")

    user = f'"{login}"'
    sql = f"GRANT ROLE {proposed} TO USER {user}" + (f" FOR INTERVAL '{duree} DAYS';" if duree else ";")
    if variante is None:
        variante = "A"
    msg = {
        "A": f"Attribuer {proposed} après validation de {name(validator)}.",
        "B": f"Accorder autrement : le rôle d'accès {proposed} plutôt qu'un profil supérieur.",
        "D": f"Rôle d'un autre groupe : validation par le data owner {name(validator)}, accès temporaire.",
        "D+G": f"Rôle d'un autre groupe, besoin ponctuel : {duree} jours, validé par {name(validator)}.",
        "F": f"Données personnelles en clair : double validation et {duree} jours maximum.",
        "G": f"Besoin ponctuel : {proposed} pour {duree} jours.",
        "I": f"{proposed} : le coût du travail est refacturé au groupe {G}.",
        "J": f"Personne ne valide sa propre demande : validation par {name(validator)}.",
    }.get(variante, "")
    step("5", "Proposition", f"{proposed} - {msg}", "ok")
    return Decision(decision, role_propose=proposed, regle=regle, variante=variante, validateur_id=validator,
                    validateur_securite_id=sec, duree_jours=duree, message=msg, sql=sql, warehouse=wh,
                    etapes=steps, alternative=alternative)


def cost_by_group(metering: pd.DataFrame, credit_price: float = 3.0) -> pd.DataFrame:
    m = metering.copy()
    m["GROUPE"] = m["WAREHOUSE_NAME"].str.extract(r"^WH_([A-Z]+)_")[0]
    m["TYPE"] = m["WAREHOUSE_NAME"].str.endswith("_XS").map({True: "XS (courant)", False: "Transformation"})
    m["COUT_USD"] = m["CREDITS_USED"].astype(float) * credit_price
    return m
