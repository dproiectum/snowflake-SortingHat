"""
SortingHat - Every person, the right role. Nothing more.

Streamlit in Snowflake dashboard for role-based access governance.
Runs in two modes:
  * Snowflake : reads / writes GOV_DB through the active Snowpark session
  * Local demo: `streamlit run app/streamlit_app.py` - same app on the
                generated SecuriHome dataset, no Snowflake account needed

The app never executes a GRANT. It records decisions; a controlled procedure
executes them (simulated in the demo by writing to GOV_DB.SIMULATION).
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from moteur import (BUSINESS_GROUPS, active_grants, cost_by_group, decide, descendants, detect_anomalies,  # noqa: F401
                    effective_access, people_for_object, person_roles, roles_for_object)

st.set_page_config(page_title="Gestion des accès · SortingHat", page_icon="🎩", layout="wide")

TABLES = {
    "EMPLOYES": "ANNUAIRE.EMPLOYES",
    "ROLES": "CATALOGUE.ROLES",
    "OBJETS": "CATALOGUE.OBJETS",
    "CONFLITS": "CATALOGUE.CONFLITS",
    "REGLES": "CATALOGUE.REGLES",
    "GRANTS_TO_ROLES": "SIMULATION.GRANTS_TO_ROLES",
    "GRANTS_TO_USERS": "SIMULATION.GRANTS_TO_USERS",
    "METERING": "SIMULATION.WAREHOUSE_METERING_HISTORY",
    "DEMANDES": "DEMANDES.DEMANDES",
    "DECISIONS": "DEMANDES.DECISIONS",
    "ACCES_TEMPORAIRES": "DEMANDES.ACCES_TEMPORAIRES",
    "JOURNAL": "AUDIT.JOURNAL",
}
DATE_COLUMNS = {"DATE_ARRIVEE", "DATE_DEPART", "DERNIERE_CONNEXION", "CREATED_ON", "DELETED_ON", "EXPIRES_ON",
                "LAST_USED_ON", "DATE_DEBUT", "DATE_FIN", "DATE_CREATION", "DATE_MAJ", "DATE_DECISION",
                "HORODATAGE", "START_TIME", "END_TIME"}
GROUP_LABELS = {"RH": "RH", "FINANCE": "Finance", "COMMERCIAL": "Commercial", "OPS": "Opérations",
                "MARKETING": "Marketing", "DATA_PLATEFORME": "Data Plateforme", "DIRECTION": "Direction"}
DECISION_LABELS = {
    "ACCORDER": ("✅", "Accorder", "#1f7a4d"),
    "ACCORDER_AUTREMENT": ("🪄", "Accorder autrement", "#2f5fb3"),
    "EN_ATTENTE": ("⏸️", "En attente", "#a86b00"),
    "REFUSER": ("⛔", "Refuser", "#b3261e"),
    "FERMER": ("ℹ️", "Déjà couvert", "#5b5b5b"),
}

st.markdown("""
<style>
.sh-badge {display:inline-block;padding:2px 10px;border-radius:12px;font-size:0.8rem;font-weight:600;color:white;margin-right:6px}
.sh-PERSONNEL {background:#b3261e} .sh-CONFIDENTIEL {background:#a86b00} .sh-INTERNE {background:#2f5fb3}
.sh-card {border:1px solid rgba(128,128,128,0.25);border-radius:10px;padding:14px 18px;margin-bottom:10px}
.sh-banner {border-radius:10px;padding:16px 20px;color:white;margin:8px 0 16px 0}
.sh-step {padding:6px 0;border-bottom:1px dashed rgba(128,128,128,0.25)}
.sh-muted {opacity:0.7;font-size:0.85rem}
</style>
""", unsafe_allow_html=True)


# =============================================================================
# Data access: Snowflake or local demo
# =============================================================================
def _snowpark_session():
    try:
        from snowflake.snowpark.context import get_active_session
        return get_active_session()
    except Exception:
        return None


SESSION = _snowpark_session()
MODE = "snowflake" if SESSION is not None else "local"


def _fix_dates(df: pd.DataFrame) -> pd.DataFrame:
    from decimal import Decimal
    for c in df.columns:
        if c in DATE_COLUMNS:
            df[c] = pd.to_datetime(df[c])
        elif df[c].dtype == object and df[c].map(lambda v: isinstance(v, Decimal)).any():
            df[c] = pd.to_numeric(df[c], errors="coerce")  # NUMBER columns come back as Decimal
    return df


@st.cache_data(ttl=120, show_spinner="Lecture de GOV_DB…")
def _load_snowflake(version: int) -> dict:
    out = {}
    for key, table in TABLES.items():
        out[key] = _fix_dates(SESSION.sql(f"SELECT * FROM GOV_DB.{table}").to_pandas())
    return out


def _local_metering() -> pd.DataFrame:
    import random
    rng = random.Random(7)
    base = {"RH": 0.35, "FINANCE": 0.60, "COMMERCIAL": 0.45, "OPS": 0.80, "MARKETING": 0.30}
    today = pd.Timestamp.now().normalize()
    rows = []
    for i in range(1, 91):
        d = today - pd.Timedelta(days=i)
        we = 0.2 if d.dayofweek >= 5 else 1
        for g, b in base.items():
            rows.append({"START_TIME": d, "END_TIME": d + pd.Timedelta(days=1), "WAREHOUSE_NAME": f"WH_{g}_XS",
                         "CREDITS_USED": round(b * we * rng.uniform(0.5, 1.5), 4)})
            rows.append({"START_TIME": d, "END_TIME": d + pd.Timedelta(days=1), "WAREHOUSE_NAME": f"WH_{g}_TRANSFORM",
                         "CREDITS_USED": round(b * 2.5 * we * rng.uniform(0.5, 1.5), 4)})
    return pd.DataFrame(rows)


def load() -> dict:
    if MODE == "snowflake":
        return _load_snowflake(st.session_state.get("data_version", 0))
    if "local_data" not in st.session_state:
        here = os.path.dirname(os.path.abspath(__file__))
        sys.path[:0] = [os.path.join(here, "..", "donnees"), os.path.join(here, "..", "..", "donnees")]
        from securihome import to_frames
        frames = to_frames()
        frames["METERING"] = _local_metering()
        st.session_state["local_data"] = frames
    return st.session_state["local_data"]


def _sql_value(v):
    if isinstance(v, (pd.Timestamp, datetime)):
        return pd.Timestamp(v).strftime("%Y-%m-%d %H:%M:%S")
    return v


def insert(key: str, row: dict):
    if MODE == "snowflake":
        cols = list(row)
        q = f"INSERT INTO GOV_DB.{TABLES[key]} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})"
        SESSION.sql(q, params=[_sql_value(row[c]) for c in cols]).collect()
        st.session_state["data_version"] = st.session_state.get("data_version", 0) + 1
    else:
        df = st.session_state["local_data"][key]
        new = _fix_dates(pd.DataFrame([row]))
        st.session_state["local_data"][key] = pd.concat([df, new], ignore_index=True)


def update(key: str, values: dict, where: dict, only_active: bool = False):
    if MODE == "snowflake":
        sets = ", ".join(f"{c} = ?" for c in values)
        conds = " AND ".join(f"{c} = ?" for c in where) + (" AND DELETED_ON IS NULL" if only_active else "")
        q = f"UPDATE GOV_DB.{TABLES[key]} SET {sets} WHERE {conds}"
        SESSION.sql(q, params=[_sql_value(v) for v in values.values()] + list(where.values())).collect()
        st.session_state["data_version"] = st.session_state.get("data_version", 0) + 1
    else:
        df = st.session_state["local_data"][key]
        m = pd.Series(True, index=df.index)
        for c, v in where.items():
            m &= df[c] == v
        if only_active:
            m &= df["DELETED_ON"].isna()
        for c, v in values.items():
            df.loc[m, c] = pd.Timestamp(v) if c in DATE_COLUMNS and v is not None else v


def next_id(df: pd.DataFrame, col: str, prefix: str, width: int) -> str:
    nums = df[col].dropna().astype(str).str.replace(prefix, "", regex=False)
    nums = pd.to_numeric(nums, errors="coerce").dropna()
    return f"{prefix}{int(nums.max() if len(nums) else 0) + 1:0{width}d}"


def journal(t, acteur, action, cible, detail, demande_id=None, decide_par=None, execute_par=None):
    insert("JOURNAL", {"EVENEMENT_ID": next_id(t["JOURNAL"], "EVENEMENT_ID", "J", 4),
                       "HORODATAGE": datetime.now().replace(microsecond=0), "ACTEUR_ID": acteur, "ACTION": action,
                       "CIBLE": cible, "DETAIL": detail, "DECIDE_PAR": decide_par, "EXECUTE_PAR": execute_par,
                       "DEMANDE_ID": demande_id})


def backup_sql(t: dict) -> str:
    """Full snapshot of GOV_DB as a SQL script (dates are absolute: an exact restore)."""
    def lit(v):
        if v is None or (not isinstance(v, str) and pd.isna(v)):
            return "NULL"
        if isinstance(v, (bool,)) or type(v).__name__ == "bool_":
            return "TRUE" if v else "FALSE"
        if isinstance(v, (pd.Timestamp, datetime)):
            ts = pd.Timestamp(v)
            return "'" + ts.strftime("%Y-%m-%d" if ts == ts.normalize() else "%Y-%m-%d %H:%M:%S") + "'"
        if isinstance(v, (int, float)) or type(v).__name__.startswith(("int", "float")):
            f = float(v)
            return str(int(f)) if f.is_integer() else repr(f)
        return "'" + str(v).replace("'", "''") + "'"

    out = [f"-- SortingHat - sauvegarde de GOV_DB du {datetime.now():%Y-%m-%d %H:%M}",
           "-- Restauration : EXECUTE IMMEDIATE FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sauvegardes/<ce fichier>;",
           "USE ROLE SYSADMIN;", "USE WAREHOUSE WH_GOV_XS;", ""]
    for key, table in TABLES.items():
        df = t[key]
        cols = list(df.columns)
        out.append(f"TRUNCATE TABLE GOV_DB.{table};")
        rows = [tuple(r) for r in df.itertuples(index=False, name=None)]
        for i in range(0, len(rows), 500):
            values = ",\n  ".join("(" + ", ".join(lit(v) for v in r) + ")" for r in rows[i:i + 500])
            out.append(f"INSERT INTO GOV_DB.{table} ({', '.join(cols)}) VALUES\n  {values};")
        out.append("")
    return "\n".join(out)


# =============================================================================
# Helpers
# =============================================================================
def now() -> pd.Timestamp:
    return pd.Timestamp.now().floor("s")


def names(t) -> dict:
    e = t["EMPLOYES"]
    return dict(zip(e["EMPLOYE_ID"], e["PRENOM"] + " " + e["NOM"]))


def badge(sens) -> str:
    if not isinstance(sens, str):
        return ""
    return f'<span class="sh-badge sh-{sens}">{sens}</span>'


def fmt_date(v, with_time=False) -> str:
    if v is None or pd.isna(v):
        return "—"
    return pd.Timestamp(v).strftime("%d/%m/%Y %H:%M" if with_time else "%d/%m/%Y")


def person_picker(t, label="Personne", key=None, default_login=None, only_active=False):
    e = t["EMPLOYES"].sort_values(["NOM", "PRENOM"])
    if only_active:
        e = e[e["STATUT"] == "ACTIF"]
    opts = e["LOGIN"].tolist()
    labels = dict(zip(e["LOGIN"], e["PRENOM"] + " " + e["NOM"] + " — " + e["EMAIL"] + " (" + e["GROUPE"].map(GROUP_LABELS) + ")"))
    idx = opts.index(default_login) if (default_login in opts and key not in st.session_state) else 0
    return st.selectbox(label, opts, index=idx, format_func=lambda x: labels[x], key=key)


def object_picker(t, label="Objet", key=None, default=None):
    o = t["OBJETS"].sort_values(["GROUPE_PROPRIETAIRE", "TYPE_OBJET", "NOM_COMPLET"])
    opts = o["NOM_COMPLET"].tolist()
    labels = dict(zip(o["NOM_COMPLET"], o["NOM_COMPLET"] + "  ·  " + o["TYPE_OBJET"] + "  ·  " + o["SENSIBILITE"]))
    idx = opts.index(default) if (default in opts and key not in st.session_state) else 0
    return st.selectbox(label, opts, index=idx, format_func=lambda x: labels[x], key=key)


# --- Compatibility with older Streamlit versions (Streamlit in Snowflake may run an old one) ---
_CC = getattr(st, "column_config", None)


def col_date(label, fmt="DD/MM/YYYY"):
    return _CC.DatetimeColumn(label, format=fmt) if _CC else label


def col_check(label):
    return _CC.CheckboxColumn(label) if _CC else label


def rerun():
    (getattr(st, "rerun", None) or st.experimental_rerun)()


def divider():
    (getattr(st, "divider", None) or (lambda: st.markdown("---")))()


def chart(df, x, y, color, kind="bar", height=300):
    """Grouped chart that works on every Streamlit version (Altair ships with Streamlit)."""
    import altair as alt
    df = df[[x, y, color]].copy()
    df[y] = pd.to_numeric(df[y], errors="coerce").astype(float)  # Snowflake returns Decimal
    df[color] = df[color].astype(str)
    if kind == "bar":
        df[x] = df[x].astype(str)
    base = alt.Chart(df)
    mark = base.mark_bar() if kind == "bar" else base.mark_line(point=True)
    x_enc = (alt.X(f"{x}:N", title=None, axis=alt.Axis(labelAngle=0)) if kind == "bar"
             else alt.X(f"{x}:T", title=None,
                        axis=alt.Axis(format="%d/%m", labelAngle=0, labelPadding=8,
                                      labelOverlap=True, tickCount=12)))
    enc = mark.encode(x=x_enc,
                      y=alt.Y(f"{y}:Q", title=None, stack=True if kind == "bar" else None),
                      color=alt.Color(f"{color}:N", title=None),
                      tooltip=[x, color, y])
    st.altair_chart(enc.properties(height=height, padding={"left": 5, "right": 5, "top": 5, "bottom": 25}),
                    use_container_width=True)


def show_df(df, **kw):
    cfg = kw.pop("column_config", None)
    try:
        if _CC and cfg:
            st.dataframe(df, hide_index=True, use_container_width=True, column_config=cfg, **kw)
        else:
            st.dataframe(df, hide_index=True, use_container_width=True, **kw)
    except TypeError:  # very old Streamlit: no hide_index / column_config
        st.dataframe(df.reset_index(drop=True), use_container_width=True)


def go_to(page: str, **state):
    """Button callback: callbacks run before widgets are drawn, so they may set widget keys."""
    st.session_state.update(state)
    st.session_state["page"] = page


# =============================================================================
# Pages
# =============================================================================
PROFILE_LABELS = {
    "USER": "Utilisateur",
    "MANAGER": "Manager",
    "ANALYTICS_ENGINEER": "Analytics engineer",
    "DATA_ENGINEER": "Data engineer",
}
PROFILE_RIGHTS = pd.DataFrame([
    ("Lire les vues de reporting (données sensibles masquées)", "✓", "✓", "✓", "✓"),
    ("Lire toutes les tables préparées du groupe", "", "✓", "✓", "✓"),
    ("Valider les demandes d'accès du groupe (data owner)", "", "✓", "", ""),
    ("Créer et modifier tables et vues (couche TRANSFORM)", "", "", "✓", "✓"),
    ("Accéder aux données brutes et à l'ingestion (RAW)", "", "", "", "✓"),
    ("Créer pipelines, tâches planifiées, stages", "", "", "", "✓"),
    ("Utiliser le warehouse XS du groupe", "✓", "✓", "✓", "✓"),
    ("Utiliser et redimensionner le warehouse de transformation", "", "", "✓", "✓"),
    ("Voir les données personnelles non masquées", "sur demande", "sur demande", "sur demande", "sur demande"),
], columns=["Ce qu'on peut faire", "Utilisateur", "Manager", "Analytics engineer", "Data engineer"])


def roles_section(t, act):
    st.subheader("Comment un rôle est construit")

    # 1. La formule
    st.markdown("""
<div class="sh-card" style="text-align:center">
  <div style="font-size:1.25rem;font-weight:700">1 rôle de profil = 1 groupe + 1 profil</div>
  <div style="margin-top:8px"><code>RH</code> + <code>USER</code> = <code>RH_USER</code></div>
</div>""", unsafe_allow_html=True)
    st.markdown("""
- **Le groupe** dit *pour qui* on travaille et *qui paie* le calcul : RH, Finance, Commercial, Opérations, Marketing.
- **Le profil** dit *ce qu'on peut faire* : Utilisateur, Manager, Analytics engineer, Data engineer.
- **5 groupes × 4 profils = 20 rôles de profil**, plus `ACCESS_ADMIN`, central, qui exécute les attributions : **21 rôles** donnés aux personnes.
- Un rôle de profil **ne porte aucun droit lui-même** : il regroupe des **rôles d'accès** techniques (`RH_REPORTING_R`, `WH_RH_XS_USAGE`…), qui portent les droits sur les objets. On ne donne jamais un rôle d'accès ni un droit directement à une personne.
- **Héritage** : Utilisateur ⊂ Analytics engineer ⊂ Data engineer, et Utilisateur ⊂ Manager.
""")

    # 2. Les 20 rôles de profil
    roles = t["ROLES"]
    prof = set(roles[roles["TYPE_ROLE"] == "PROFIL"]["ROLE_NAME"])
    counts = act.groupby("ROLE").size()
    rows = []
    for g in BUSINESS_GROUPS:
        row = {"Groupe": GROUP_LABELS[g]}
        for p, label in PROFILE_LABELS.items():
            r = f"{g}_{p}"
            row[label] = f"{r}  ({int(counts.get(r, 0))})" if r in prof else "—"
        rows.append(row)
    st.markdown("**Les 20 rôles de profil** (entre parenthèses : nombre de personnes)")
    show_df(pd.DataFrame(rows))

    # 3. Ce que chaque profil peut faire
    st.markdown("**Ce que chaque profil peut faire** (identique dans chaque groupe)")
    show_df(PROFILE_RIGHTS)

    with st.expander("🔎 Voir de quoi est fait un rôle de profil"):
        prof_roles = sorted(t["ROLES"][t["ROLES"]["TYPE_ROLE"] == "PROFIL"]["ROLE_NAME"])
        pick = st.selectbox("Rôle de profil", prof_roles,
                            index=prof_roles.index("RH_USER") if "RH_USER" in prof_roles else 0, key="ov_role")
        gtr = t["GRANTS_TO_ROLES"]
        gtr_act = gtr[gtr["DELETED_ON"].isna()]
        inherited = descendants([pick], gtr)
        sub = gtr_act[(gtr_act["GRANTED_ON"] == "ROLE") & (gtr_act["GRANTEE_NAME"].isin(inherited))]
        privs = gtr_act[(gtr_act["GRANTED_ON"] != "ROLE") & (gtr_act["GRANTEE_NAME"].isin(inherited))]
        cc = st.columns(2)
        with cc[0]:
            st.markdown(f"**Rôles contenus dans `{pick}`**")
            show_df(sub[["GRANTEE_NAME", "NAME"]].rename(columns={"GRANTEE_NAME": "Rôle", "NAME": "contient"}))
        with cc[1]:
            st.markdown("**Droits obtenus au final**")
            show_df(privs.groupby(["NAME", "GRANTED_ON"], as_index=False)
                    .agg(PRIVILEGES=("PRIVILEGE", lambda x: ", ".join(sorted(set(x)))),
                         PORTE_PAR=("GRANTEE_NAME", "first"))
                    .rename(columns={"NAME": "Objet", "GRANTED_ON": "Type", "PRIVILEGES": "Droits",
                                     "PORTE_PAR": "Rôle d'accès"}))


def page_overview(t):
    n = now()
    st.title("🔐 Gestion des accès")
    st.caption("SortingHat · Chaque personne, le bon rôle. Rien de plus. — "
               "Gouvernance des accès Snowflake de SecuriHome (entreprise fictive)")
    emp, gtu = t["EMPLOYES"], t["GRANTS_TO_USERS"]
    act = active_grants(gtu, n)
    anomalies = detect_anomalies(t, n)
    dd = t["DEMANDES"].merge(t["DECISIONS"][["DEMANDE_ID", "EXECUTANT_ID"]], on="DEMANDE_ID", how="left")
    pending = dd[dd["STATUT"].isin(["NOUVELLE", "EN_ATTENTE"]) | ((dd["STATUT"] == "APPROUVEE") & dd["EXECUTANT_ID"].isna())]
    soon = act[act["EXPIRES_ON"].notna() & (act["EXPIRES_ON"] <= n + pd.Timedelta(days=7))]

    roles_section(t, act)

    st.subheader("Tableau de bord")
    c = st.columns(5)
    c[0].metric("Employés actifs", int((emp["STATUT"] == "ACTIF").sum()), help="Annuaire synchronisé depuis le SIRH")
    c[1].metric("Attributions actives", len(act), help="Rôles attribués à des personnes, ni retirés ni expirés")
    c[2].metric("Anomalies graves", int((anomalies["GRAVITE"] == "HAUTE").sum()), delta=f"{len(anomalies)} au total", delta_color="off")
    c[3].metric("Demandes ouvertes", len(pending))
    c[4].metric("Expirent sous 7 jours", len(soon))

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Qui a quel rôle ?")
        roles = t["ROLES"][["ROLE_NAME", "GROUPE", "PROFIL", "TYPE_ROLE"]]
        m = act.merge(roles, left_on="ROLE", right_on="ROLE_NAME", how="left")
        prof = m[m["TYPE_ROLE"] == "PROFIL"].groupby(["GROUPE", "PROFIL"]).size().reset_index(name="PERSONNES")
        prof["GROUPE"] = prof["GROUPE"].map(GROUP_LABELS)
        prof["PROFIL"] = prof["PROFIL"].map(PROFILE_LABELS).fillna(prof["PROFIL"])
        chart(prof, "GROUPE", "PERSONNES", "PROFIL", height=300)
        st.caption("Rôles de profil attribués, par groupe. Les data engineers de Data Plateforme apparaissent dans "
                   "les groupes pour lesquels ils travaillent (refacturation).")
    with right:
        st.subheader("Anomalies détectées")
        if anomalies.empty:
            st.success("Aucune anomalie.")
        for _, a in anomalies.head(6).iterrows():
            icon = {"HAUTE": "🔴", "MOYENNE": "🟠", "INFO": "🔵"}[a["GRAVITE"]]
            st.markdown(f"{icon} **{a['TYPE']}** — {a['PERSONNE']}  \n<span class='sh-muted'>{a['DETAIL']}</span>",
                        unsafe_allow_html=True)
        st.button("Voir toutes les anomalies →", on_click=go_to, args=("🚨 Anomalies",))


    st.subheader("Le parcours d'une demande")
    st.markdown(
        "0. **Échec** — la requête renvoie *Object does not exist or not authorized*\n"
        "1. **Objet** exact\n"
        "2. **Rôles** qui y donnent accès\n"
        "3. **Le plus petit** rôle suffisant\n"
        "4. **Profil** de la personne\n"
        "5. **Validation** par le data owner\n"
        "6. **Attribution** par `ACCESS_ADMIN`\n"
        "7. **Trace** dans le journal")
    st.button("🧙 Essayer avec le cas de Marie Dupont", on_click=go_to, args=("🧙 Le Choixpeau",),
              kwargs={"ch_login": "marie.dupont", "ch_obj": "RH_DB.REPORTING.V_ABSENCES"})


def page_person(t):
    n = now()
    nm = names(t)
    st.title("👤 Fiche personne")
    login = person_picker(t, "Rechercher une personne (nom ou email)", key="fp_login",
                          default_login=st.session_state.get("fp_default", "marie.dupont"))
    e = t["EMPLOYES"][t["EMPLOYES"]["LOGIN"] == login].iloc[0]
    roles = person_roles(login, t["GRANTS_TO_USERS"], t["GRANTS_TO_ROLES"], t["ROLES"], n)
    access = effective_access(login, t["GRANTS_TO_USERS"], t["GRANTS_TO_ROLES"], t["OBJETS"], n)
    anomalies = detect_anomalies(t, n)
    mine = anomalies[anomalies["LOGIN"] == login]

    status = "🟢 Active" if e["STATUT"] == "ACTIF" else f"🔴 {e['STATUT'].capitalize()} depuis le {fmt_date(e['DATE_DEPART'])}"
    st.markdown(f"""<div class="sh-card">
      <h3 style="margin:0">{e['PRENOM']} {e['NOM']}</h3>
      <div class="sh-muted">{e['EMAIL']} · {e['POSTE']}</div>
      <div style="margin-top:8px">Groupe <b>{GROUP_LABELS.get(e['GROUPE'], e['GROUPE'])}</b> ·
      Manager <b>{nm.get(e['MANAGER_ID'], '—')}</b> · {status} ·
      Arrivée {fmt_date(e['DATE_ARRIVEE'])} · Dernière connexion {fmt_date(e['DERNIERE_CONNEXION'], True)}</div>
    </div>""", unsafe_allow_html=True)

    direct = roles[roles["ORIGINE"] == "Direct"] if not roles.empty else roles
    c = st.columns(4)
    c[0].metric("Rôles directs", len(direct))
    c[1].metric("Rôles hérités", int((roles["ORIGINE"] == "Hérité").sum()) if not roles.empty else 0)
    c[2].metric("Objets accessibles", access["OBJET"].nunique() if not access.empty else 0)
    c[3].metric("Alertes", len(mine))

    tabs = st.tabs(["Rôles", "Accès effectifs", f"Alertes ({len(mine)})", "Historique"])
    with tabs[0]:
        if direct.empty:
            st.info("Aucun rôle. Toute requête renverra « Object does not exist or not authorized ».")
        else:
            d = direct.copy()
            d["GROUPE"] = d["GROUPE"].map(GROUP_LABELS).fillna(d["GROUPE"])
            d["HORS_EQUIPE"] = (d["GROUPE"] != GROUP_LABELS.get(e["GROUPE"])) & (d["TYPE_ROLE"] == "PROFIL")
            show_df(d[["ROLE", "TYPE_ROLE", "GROUPE", "ATTRIBUE_PAR", "ATTRIBUE_LE", "EXPIRE_LE", "DERNIER_USAGE", "HORS_EQUIPE"]],
                    column_config={
                        "ATTRIBUE_LE": col_date("Attribué le", "DD/MM/YYYY"),
                        "EXPIRE_LE": col_date("Expire le", "DD/MM/YYYY"),
                        "DERNIER_USAGE": col_date("Dernier usage", "DD/MM/YYYY"),
                        "HORS_EQUIPE": col_check("Hors équipe")})
            with st.expander("Rôles hérités (hiérarchie)"):
                show_df(roles[roles["ORIGINE"] == "Hérité"][["ROLE", "VIA", "TYPE_ROLE", "GROUPE"]])
    with tabs[1]:
        if access.empty:
            st.info("Aucun accès.")
        else:
            show_df(access[["OBJET", "TYPE", "PRIVILEGES", "SENSIBILITE", "VIA_ROLE", "ROLE_PORTEUR"]],
                    column_config={"VIA_ROLE": "Via le rôle", "ROLE_PORTEUR": "Rôle qui porte le droit"})
            st.caption("Que voit-elle réellement ? Les colonnes personnelles restent masquées sauf rôle d'exception.")
    with tabs[2]:
        if mine.empty:
            st.success("Aucune alerte pour cette personne.")
        else:
            show_df(mine[["GRAVITE", "TYPE", "ROLE", "DETAIL", "ACTION_RECOMMANDEE"]])
    with tabs[3]:
        d = t["DEMANDES"][t["DEMANDES"]["DEMANDEUR_ID"] == e["EMPLOYE_ID"]]
        if d.empty:
            st.info("Aucune demande passée.")
        else:
            h = d.merge(t["DECISIONS"], on="DEMANDE_ID", how="left", suffixes=("", "_D"))
            h["VALIDATEUR"] = h["VALIDATEUR_ID"].map(nm)
            h["EXECUTANT"] = h["EXECUTANT_ID"].map(nm)
            show_df(h[["DEMANDE_ID", "DATE_CREATION", "OBJET", "STATUT", "ROLE_PROPOSE", "REGLE_APPLIQUEE",
                       "VALIDATEUR", "EXECUTANT", "MOTIF_D"]].rename(columns={"MOTIF_D": "MOTIF_DECISION"}),
                    column_config={"DATE_CREATION": col_date("Créée le", "DD/MM/YYYY")})


def page_object(t):
    n = now()
    nm = names(t)
    st.title("🗂️ Fiche objet")
    obj = object_picker(t, "Schéma, vue, table, warehouse ou dashboard", key="fo_obj",
                        default=st.session_state.get("fo_default", "RH_DB.REPORTING.V_ABSENCES"))
    o = t["OBJETS"][t["OBJETS"]["NOM_COMPLET"] == obj].iloc[0]
    cov = roles_for_object(obj, t["GRANTS_TO_ROLES"], t["ROLES"])
    people = people_for_object(obj, t["GRANTS_TO_USERS"], t["GRANTS_TO_ROLES"], t["ROLES"], t["EMPLOYES"], n)

    unmasked = o["ROLE_NON_MASQUE"] if isinstance(o["ROLE_NON_MASQUE"], str) else None
    st.markdown(f"""<div class="sh-card">
      <h3 style="margin:0">{obj}</h3>
      <div style="margin:6px 0">{badge(o['SENSIBILITE'])}<span class="sh-muted">{o['TYPE_OBJET']} · groupe {GROUP_LABELS.get(o['GROUPE_PROPRIETAIRE'])}</span></div>
      <div>{o['DESCRIPTION']}</div>
      <div style="margin-top:6px">Data owner : <b>{nm.get(o['DATA_OWNER_ID'], '—')}</b>
      {' · Version non masquée : <code>' + unmasked + '</code> (jamais dans un profil, toujours temporaire)' if unmasked else ''}</div>
    </div>""", unsafe_allow_html=True)

    c = st.columns(3)
    c[0].metric("Rôles qui y donnent accès", len(cov))
    c[1].metric("Personnes ayant accès", people["EMAIL"].nunique() if not people.empty else 0)
    c[2].metric("dont personnes parties", int((people["STATUT"] != "ACTIF").sum()) if not people.empty else 0)

    tabs = st.tabs(["Rôles", "Personnes", "Demandes"])
    with tabs[0]:
        if cov.empty:
            st.warning("Aucun rôle ne couvre cet objet (variante C) : un rôle d'accès doit être créé avec le data owner.")
        else:
            show_df(cov[["ROLE", "TYPE_ROLE", "PROFIL", "DIRECT", "VIA", "PRIVILEGES"]],
                    column_config={"DIRECT": col_check("Droit direct"),
                                   "VIA": "Hérite de"})
            st.caption("Le Choixpeau propose toujours le plus petit rôle de cette liste qui suffit au besoin.")
    with tabs[1]:
        if people.empty:
            st.info("Personne n'a accès.")
        else:
            p = people.copy()
            p["GROUPE"] = p["GROUPE"].map(GROUP_LABELS)
            show_df(p, column_config={
                "EXPIRES_ON": col_date("Expire le", "DD/MM/YYYY"),
                "LAST_USED_ON": col_date("Dernier usage", "DD/MM/YYYY")})
    with tabs[2]:
        d = t["DEMANDES"][t["DEMANDES"]["OBJET"] == obj].copy()
        if d.empty:
            st.info("Aucune demande sur cet objet.")
        else:
            d["DEMANDEUR"] = d["DEMANDEUR_ID"].map(nm)
            show_df(d[["DEMANDE_ID", "DATE_CREATION", "DEMANDEUR", "MOTIF", "STATUT"]])


def render_decision(t, d):
    nm = names(t)
    icon, label, color = DECISION_LABELS[d.decision]
    st.markdown(f"""<div class="sh-banner" style="background:{color}">
       <div style="font-size:1.4rem;font-weight:700">{icon} {label}{' · variante ' + d.variante if d.variante else ''}</div>
       <div>{d.message}</div></div>""", unsafe_allow_html=True)
    c = st.columns(4)
    c[0].metric("Rôle proposé", d.role_propose or "—")
    c[1].metric("Règle décisive", f"n° {d.regle}" if d.regle else "—")
    c[2].metric("Validation", nm.get(d.validateur_id, "—"))
    c[3].metric("Durée", f"{d.duree_jours} jours" if d.duree_jours else "Permanent" if d.decision.startswith("ACCORDER") else "—")
    if d.alternative:
        st.info(d.alternative)

    st.markdown("**Le raisonnement du Choixpeau**")
    icons = {"ok": "✔️", "info": "🔎", "warn": "⚠️", "stop": "🛑"}
    html = "".join(f"<div class='sh-step'>{icons.get(s['ETAT'], '•')} <b>{s['N']}. {s['ETAPE']}</b> — {s['RESULTAT']}</div>"
                   for s in d.etapes)
    st.markdown(html, unsafe_allow_html=True)
    if d.sql:
        st.markdown("**Ce que `ACCESS_ADMIN` exécutera après validation** (l'app n'exécute jamais de GRANT) :")
        st.code(d.sql, language="sql")


def page_choixpeau(t):
    st.title("🧙 Le Choixpeau")
    st.caption("Une personne demande l'accès à un objet. On part de l'objet pour trouver le rôle, puis on vérifie la personne.")
    with st.form("choixpeau"):
        c = st.columns(2)
        with c[0]:
            login = person_picker(t, "Qui demande ?", key="ch_login",
                                  default_login=st.session_state.get("ch_person", "marie.dupont"))
        with c[1]:
            obj = object_picker(t, "Quel objet ?", key="ch_obj",
                                default=st.session_state.get("ch_object", "RH_DB.REPORTING.V_ABSENCES"))
        motif = st.text_input("Pourquoi ? (motif précis et vérifiable)", value="Préparer la paie du mois à partir des absences")
        c = st.columns(3)
        non_masque = c[0].checkbox("Besoin des données personnelles non masquées")
        ponctuel = c[1].checkbox("Besoin ponctuel")
        duree = c[2].number_input("Durée (jours)", min_value=1, max_value=90, value=14)
        submitted = st.form_submit_button("🎩 Consulter le Choixpeau", type="primary")

    with st.expander("Scénarios de démonstration (variantes A à J)"):
        st.markdown("""
| Variante | Essayez | Ce qui se passe |
|---|---|---|
| A | Marie Dupont → `RH_DB.REPORTING.V_ABSENCES` | Cas de référence : `RH_USER`, validé par David Martin |
| B | Marie Dupont → `RH_DB.TRANSFORM.SALAIRES` | Pas de profil manager : petit rôle d'accès `RH_PREPARE_R` |
| C | Marie Dupont → `RH_DB.FORMATION.V_FORMATIONS` | Aucun rôle : création d'un rôle d'accès avec le data owner |
| D | Marie Dupont → `COMMERCIAL_DB.REPORTING.V_CONTRATS_SIGNES` | Autre groupe : validé par Julien Petit, temporaire |
| E | Julien Petit → `FINANCE_DB.TRANSFORM.FACTURES` | Conflit vente / facturation : refus + vue agrégée |
| F | Marie Dupont → `RH_DB.TRANSFORM.SALAIRES` + non masqué | Validé par le data owner, accès limité à 14 jours |
| G | Marie Dupont → `V_ABSENCES` + ponctuel | Date de fin et retrait automatique |
| I | Maxime Lefort → `OPS_DB.RAW.ALARMES_BRUTES` | `OPS_DATA_ENGINEER` : coût refacturé aux Opérations |
| J | David Martin → `RH_DB.TRANSFORM.SALAIRES` + non masqué | Il ne valide pas sa propre demande |
| R1 | La personne partie (voir Anomalies) → n'importe quel objet | Refus : personne inactive |
""")

    if submitted:
        d = decide(t, login, obj, now(), non_masque=non_masque, ponctuel=ponctuel,
                   duree_jours=int(duree) if (ponctuel or non_masque) else None)
        st.session_state["ch_result"] = {"d": d, "login": login, "obj": obj, "motif": motif, "non_masque": non_masque}
        st.session_state.pop("ch_saved", None)

    res = st.session_state.get("ch_result")
    if not res:
        return
    d = res["d"]
    render_decision(t, d)
    e_id = t["EMPLOYES"][t["EMPLOYES"]["LOGIN"] == res["login"]]["EMPLOYE_ID"].iloc[0]
    open_req = t["DEMANDES"][(t["DEMANDES"]["DEMANDEUR_ID"] == e_id) & (t["DEMANDES"]["OBJET"] == res["obj"])
                             & t["DEMANDES"]["STATUT"].isin(["NOUVELLE", "EN_ATTENTE"])]
    if not open_req.empty and not st.session_state.get("ch_saved"):
        st.warning(f"Demande déjà en cours pour cet objet : {', '.join(open_req['DEMANDE_ID'])}. "
                   "Pas besoin d'en créer une nouvelle (voir la page Validation).")

    if st.session_state.get("ch_saved"):
        st.success(f"Demande {st.session_state['ch_saved']} enregistrée et tracée dans le journal d'audit.")
        return
    if st.button("📝 Enregistrer la demande et la proposition", type="primary"):
        e = t["EMPLOYES"][t["EMPLOYES"]["LOGIN"] == res["login"]].iloc[0]
        did = next_id(t["DEMANDES"], "DEMANDE_ID", "D", 3)
        ts = datetime.now().replace(microsecond=0)
        insert("DEMANDES", {"DEMANDE_ID": did, "DEMANDEUR_ID": e["EMPLOYE_ID"], "OBJET": res["obj"], "MOTIF": res["motif"],
                            "DUREE_JOURS": d.duree_jours, "NON_MASQUE": bool(res["non_masque"]), "STATUT": d.statut_demande,
                            "DATE_CREATION": ts, "DATE_MAJ": ts})
        insert("DECISIONS", {"DECISION_ID": "X" + did[1:], "DEMANDE_ID": did, "ROLE_PROPOSE": d.role_propose,
                             "REGLE_APPLIQUEE": d.regle, "VALIDATEUR_ID": d.validateur_id,
                             "EXECUTANT_ID": None,
                             "DECISION": d.decision, "MOTIF": d.message,
                             "DATE_DECISION": ts if d.decision in ("REFUSER", "FERMER") else None})
        t = load()
        journal(t, e["EMPLOYE_ID"], "DEMANDE_CREEE", res["obj"], res["motif"], did)
        t = load()
        journal(t, None, "PROPOSITION_MOTEUR", res["obj"],
                f"{d.decision} {d.role_propose or ''} (règle {d.regle}, variante {d.variante})", did)
        st.session_state["ch_saved"] = did
        rerun()


def _approvals(t, demande_id) -> set:
    j = t["JOURNAL"]
    return set(j[(j["DEMANDE_ID"] == demande_id) & (j["ACTION"] == "DEMANDE_APPROUVEE")]["ACTEUR_ID"].dropna())


def page_validation(t):
    nm = names(t)
    st.title("✅ Validation des demandes")
    st.caption("Le data owner (manager du groupe) décide. Personne ne valide sa propre demande. "
               "Dans Snowflake, l'app tourne avec les droits de son propriétaire : l'identité est simulée ici.")
    emp = t["EMPLOYES"]
    validators = emp[emp["PROFIL"] == "MANAGER"]
    me = st.selectbox("Je suis", validators["EMPLOYE_ID"], format_func=lambda x: f"{nm[x]} — {emp.set_index('EMPLOYE_ID').loc[x, 'POSTE']}",
                      index=list(validators["EMPLOYE_ID"]).index(emp[emp["LOGIN"] == "david.martin"]["EMPLOYE_ID"].iloc[0]))
    dem = t["DEMANDES"].merge(t["DECISIONS"], on="DEMANDE_ID", suffixes=("", "_D"))
    todo = dem[(dem["STATUT"] == "EN_ATTENTE") & (dem["VALIDATEUR_ID"] == me)]
    todo = todo[[me not in _approvals(t, d) for d in todo["DEMANDE_ID"]]]
    if todo.empty:
        st.success("Aucune demande en attente de votre validation.")
    for _, r in todo.iterrows():
        with st.expander(f"{r['DEMANDE_ID']} · {nm.get(r['DEMANDEUR_ID'])} → {r['OBJET']}", expanded=True):
            st.markdown(f"**Motif :** {r['MOTIF']}  \n**Rôle proposé :** `{r['ROLE_PROPOSE']}` · règle {r['REGLE_APPLIQUEE']}  \n"
                        f"**Proposition du moteur :** {r['MOTIF_D']}  \n"
                        f"**Durée :** {str(int(r['DUREE_JOURS'])) + ' jours' if pd.notna(r['DUREE_JOURS']) else 'permanent'}")
            needed = {r["VALIDATEUR_ID"]}
            if r["DEMANDEUR_ID"] == me:
                st.error("Vous êtes le demandeur : vous ne pouvez pas valider cette demande.")
                continue
            comment = st.text_input("Commentaire", key=f"c_{r['DEMANDE_ID']}", value="Besoin confirmé")
            c = st.columns(2)
            if c[0].button("Approuver", key=f"a_{r['DEMANDE_ID']}", type="primary"):
                journal(t, me, "DEMANDE_APPROUVEE", r["OBJET"], comment, r["DEMANDE_ID"], decide_par=me)
                t2 = load()
                if needed <= _approvals(t2, r["DEMANDE_ID"]):
                    ts = datetime.now().replace(microsecond=0)
                    update("DEMANDES", {"STATUT": "APPROUVEE", "DATE_MAJ": ts}, {"DEMANDE_ID": r["DEMANDE_ID"]})
                    update("DECISIONS", {"DATE_DECISION": ts}, {"DEMANDE_ID": r["DEMANDE_ID"]})
                rerun()
            if c[1].button("Refuser", key=f"r_{r['DEMANDE_ID']}"):
                ts = datetime.now().replace(microsecond=0)
                update("DEMANDES", {"STATUT": "REFUSEE", "DATE_MAJ": ts}, {"DEMANDE_ID": r["DEMANDE_ID"]})
                update("DECISIONS", {"DECISION": "REFUSER", "MOTIF": comment, "DATE_DECISION": ts}, {"DEMANDE_ID": r["DEMANDE_ID"]})
                journal(load(), me, "DEMANDE_REFUSEE", r["OBJET"], comment, r["DEMANDE_ID"], decide_par=me)
                rerun()

    st.subheader("Toutes les demandes")
    d = dem.copy()
    d["DEMANDEUR"] = d["DEMANDEUR_ID"].map(nm)
    d["VALIDATEUR"] = d["VALIDATEUR_ID"].map(nm)
    d["EXECUTANT"] = d["EXECUTANT_ID"].map(nm)
    show_df(d.sort_values("DATE_CREATION", ascending=False)[
        ["DEMANDE_ID", "DATE_CREATION", "DEMANDEUR", "OBJET", "STATUT", "ROLE_PROPOSE", "REGLE_APPLIQUEE", "VALIDATEUR", "EXECUTANT"]],
        column_config={"DATE_CREATION": col_date("Créée le", "DD/MM/YYYY")})


def page_execution(t):
    n = now()
    nm = names(t)
    st.title("🔑 Exécution (ACCESS_ADMIN)")
    st.caption("Le data custodian exécute ce qui a été validé — et seulement cela. Il n'exécute jamais une demande "
               "qu'il a validée ou qu'il a faite lui-même.")
    act = active_grants(t["GRANTS_TO_USERS"], n)
    admins = t["EMPLOYES"][t["EMPLOYES"]["LOGIN"].isin(act[act["ROLE"] == "ACCESS_ADMIN"]["GRANTEE_NAME"])]
    me = st.selectbox("Je suis", admins["EMPLOYE_ID"], format_func=lambda x: nm[x])
    dem = t["DEMANDES"].merge(t["DECISIONS"], on="DEMANDE_ID", suffixes=("", "_D"))
    todo = dem[(dem["STATUT"] == "APPROUVEE") & dem["EXECUTANT_ID"].isna()]
    st.subheader(f"À exécuter ({len(todo)})")
    if todo.empty:
        st.success("Rien à exécuter.")
    for _, r in todo.iterrows():
        e = t["EMPLOYES"][t["EMPLOYES"]["EMPLOYE_ID"] == r["DEMANDEUR_ID"]].iloc[0]
        duree = int(r["DUREE_JOURS"]) if pd.notna(r["DUREE_JOURS"]) else None
        sql = f'GRANT ROLE {r["ROLE_PROPOSE"]} TO USER "{e["LOGIN"]}"' + (f" FOR INTERVAL '{duree} DAYS';" if duree else ";")
        with st.expander(f"{r['DEMANDE_ID']} · {r['ROLE_PROPOSE']} → {nm[r['DEMANDEUR_ID']]}", expanded=True):
            st.markdown(f"Validé par **{nm.get(r['VALIDATEUR_ID'])}**")
            st.code(sql, language="sql")
            if me in (r["VALIDATEUR_ID"], r["DEMANDEUR_ID"]):
                st.error("Séparation des tâches : vous avez validé ou fait cette demande.")
                continue
            if st.button("Exécuter via la procédure contrôlée", key=f"x_{r['DEMANDE_ID']}", type="primary"):
                ts = datetime.now().replace(microsecond=0)
                exp = ts + timedelta(days=duree) if duree else None
                insert("GRANTS_TO_USERS", {"ROLE": r["ROLE_PROPOSE"], "GRANTED_TO": "USER", "GRANTEE_NAME": e["LOGIN"],
                                           "GRANTED_BY": "ACCESS_ADMIN", "CREATED_ON": ts, "DELETED_ON": None,
                                           "EXPIRES_ON": exp, "LAST_USED_ON": None})
                if duree:
                    insert("ACCES_TEMPORAIRES", {"ACCES_ID": next_id(load()["ACCES_TEMPORAIRES"], "ACCES_ID", "T", 3),
                                                 "EMPLOYE_ID": e["EMPLOYE_ID"], "ROLE": r["ROLE_PROPOSE"], "DATE_DEBUT": ts,
                                                 "DATE_FIN": exp, "DEMANDE_ID": r["DEMANDE_ID"], "STATUT": "ACTIF"})
                update("DECISIONS", {"EXECUTANT_ID": me}, {"DEMANDE_ID": r["DEMANDE_ID"]})
                journal(load(), me, "ROLE_ATTRIBUE", f"{r['ROLE_PROPOSE']} -> {e['LOGIN']}", sql, r["DEMANDE_ID"],
                        decide_par=r["VALIDATEUR_ID"], execute_par=me)
                rerun()

    st.subheader("Retraits recommandés")
    anomalies = detect_anomalies(t, n)
    rev = anomalies[anomalies["GRAVITE"] == "HAUTE"].drop_duplicates(["LOGIN", "ROLE"])
    if rev.empty:
        st.success("Aucun retrait en attente.")
    for i, a in rev.iterrows():
        c = st.columns([5, 1])
        c[0].markdown(f"**{a['TYPE']}** — {a['PERSONNE']} · `{a['ROLE']}`  \n<span class='sh-muted'>{a['DETAIL']}</span>",
                      unsafe_allow_html=True)
        if c[1].button("REVOKE", key=f"rv_{i}"):
            ts = datetime.now().replace(microsecond=0)
            update("GRANTS_TO_USERS", {"DELETED_ON": ts}, {"GRANTEE_NAME": a["LOGIN"], "ROLE": a["ROLE"]}, only_active=True)
            e = t["EMPLOYES"][t["EMPLOYES"]["LOGIN"] == a["LOGIN"]].iloc[0]
            update("ACCES_TEMPORAIRES", {"STATUT": "RETIRE"}, {"EMPLOYE_ID": e["EMPLOYE_ID"], "ROLE": a["ROLE"]})
            journal(load(), me, "ROLE_RETIRE", f"{a['ROLE']} -> {a['LOGIN']}", f"{a['TYPE']} : REVOKE ROLE {a['ROLE']} FROM USER \"{a['LOGIN']}\"",
                    execute_par=me)
            rerun()


def page_temporary(t):
    n = now()
    nm = names(t)
    st.title("⏳ Accès temporaires")
    st.caption("Les rôles de profil sont permanents tant que la personne occupe le poste. "
               "Les accès exceptionnels ont toujours une date de fin.")
    tmp = t["ACCES_TEMPORAIRES"].copy()
    tmp["PERSONNE"] = tmp["EMPLOYE_ID"].map(nm)
    tmp["JOURS_RESTANTS"] = (tmp["DATE_FIN"].dt.normalize() - n.normalize()).dt.days
    an = detect_anomalies(t, n)
    flagged = an[an["TYPE"].isin(["Accès exceptionnel devenu permanent", "Accès expiré non retiré"])]

    c = st.columns(3)
    c[0].metric("Actifs", int(((tmp["STATUT"] == "ACTIF") & (tmp["JOURS_RESTANTS"] >= 0)).sum()))
    c[1].metric("Rappel au manager (≤ 3 jours)", int(((tmp["STATUT"] == "ACTIF") & tmp["JOURS_RESTANTS"].between(0, 3)).sum()))
    c[2].metric("Écarts avec Snowflake", len(flagged))

    def status(r):
        if r["STATUT"] == "RETIRE":
            return "Retiré"
        if r["JOURS_RESTANTS"] < 0:
            return "Expiré"
        if r["JOURS_RESTANTS"] <= 3:
            return "Rappel envoyé"
        return "Actif"
    tmp["ETAT"] = tmp.apply(status, axis=1)
    show_df(tmp.sort_values("DATE_FIN")[["PERSONNE", "ROLE", "DATE_DEBUT", "DATE_FIN", "JOURS_RESTANTS", "ETAT", "DEMANDE_ID"]],
            column_config={"DATE_DEBUT": col_date("Début", "DD/MM/YYYY"),
                           "DATE_FIN": col_date("Fin", "DD/MM/YYYY")})

    st.subheader("Contrôle quotidien : table ACCES_TEMPORAIRES vs attributions réelles")
    if flagged.empty:
        st.success("Aucun écart.")
    else:
        show_df(flagged[["GRAVITE", "TYPE", "PERSONNE", "ROLE", "DETAIL", "ACTION_RECOMMANDEE"]])
    with st.expander("Le mécanisme natif Snowflake et ses pièges"):
        st.code("GRANT ROLE RH_SALAIRES_NON_MASQUES TO USER \"marie.dupont\" FOR INTERVAL '14 DAYS';", language="sql")
        st.markdown("- Sans `RESET EXPIRATION`, un nouveau `GRANT` du même rôle garde la durée la plus longue : "
                    "un `GRANT` normal rend l'accès **permanent**.\n"
                    "- Dans `GRANTS_TO_USERS`, une attribution expirée garde `DELETED_ON` vide : "
                    "filtrer à la fois `DELETED_ON` **et** `EXPIRES_ON`.\n"
                    "- Fonctionnalité en préversion : SortingHat garde un filet de sécurité (rappel J-3, contrôle, `REVOKE`).")


def page_anomalies(t):
    n = now()
    st.title("🚨 Anomalies")
    dormant = st.slider("Seuil d'un rôle dormant (jours)", 30, 180, 90, step=10)
    an = detect_anomalies(t, n, dormant_days=dormant)
    c = st.columns(3)
    for col, sev, label in zip(c, ["HAUTE", "MOYENNE", "INFO"], ["🔴 Graves", "🟠 À revoir", "🔵 Information"]):
        col.metric(label, int((an["GRAVITE"] == sev).sum()))
    if an.empty:
        st.success("Aucune anomalie.")
        return
    types = st.multiselect("Types", sorted(an["TYPE"].unique()), default=sorted(an["TYPE"].unique()))
    show_df(an[an["TYPE"].isin(types)][["GRAVITE", "TYPE", "PERSONNE", "EMAIL", "ROLE", "DETAIL", "ACTION_RECOMMANDEE"]])
    st.caption("Les retraits se font depuis la page Exécution, par ACCESS_ADMIN, et sont tracés dans le journal.")
    pick = st.selectbox("Ouvrir la fiche de", an["LOGIN"].unique(),
                        format_func=lambda x: an[an["LOGIN"] == x]["PERSONNE"].iloc[0])
    st.button("Ouvrir la fiche personne →", on_click=go_to, args=("👤 Fiche personne",), kwargs={"fp_login": pick})


def page_costs(t):
    st.title("💶 Coûts par groupe")
    st.caption("Chaque groupe a ses warehouses : le coût de calcul lui est imputé (refacturation). "
               "C'est pourquoi un data engineer travaille toujours avec le rôle du groupe pour lequel il travaille.")
    c = st.columns(2)
    days = c[0].selectbox("Période", [30, 60, 90], index=0, format_func=lambda d: f"{d} derniers jours")
    price = c[1].number_input("Prix d'un crédit ($)", 1.0, 5.0, 3.0, 0.5)
    m = cost_by_group(t["METERING"], price)
    m = m[m["START_TIME"] >= now().normalize() - pd.Timedelta(days=days)]
    m["GROUPE"] = m["GROUPE"].map(GROUP_LABELS)
    by = m.groupby(["GROUPE", "TYPE"], as_index=False)[["CREDITS_USED", "COUT_USD"]].sum()
    tot = by.groupby("GROUPE", as_index=False)[["CREDITS_USED", "COUT_USD"]].sum().sort_values("COUT_USD", ascending=False)
    if tot.empty:
        st.info("Aucune consommation sur la période.")
        return
    k = st.columns(len(tot))
    for col, (_, r) in zip(k, tot.iterrows()):
        col.metric(r["GROUPE"], f"{r['COUT_USD']:,.0f} $", f"{r['CREDITS_USED']:.1f} crédits", delta_color="off")
    chart(by, "GROUPE", "COUT_USD", "TYPE", height=320)
    m["JOUR"] = pd.to_datetime(m["START_TIME"]).dt.normalize()
    daily = m.groupby(["JOUR", "GROUPE"], as_index=False)["COUT_USD"].sum()
    chart(daily, "JOUR", "COUT_USD", "GROUPE", kind="line", height=280)
    st.caption("Source : WAREHOUSE_METERING_HISTORY (copie simulée de SNOWFLAKE.ACCOUNT_USAGE). "
               "Un plafond mensuel de crédits par groupe (resource monitor) suspend les warehouses en cas de dépassement.")


def page_audit(t):
    nm = names(t)
    st.title("📜 Journal d'audit")
    st.caption("« Pourquoi cette personne avait-elle cet accès ? » — chaque demande, validation, attribution et retrait.")
    j = t["JOURNAL"].copy()
    for c in ("ACTEUR_ID", "DECIDE_PAR", "EXECUTE_PAR"):
        j[c.replace("_ID", "")] = j[c].map(nm)
    j["ACTEUR"] = j["ACTEUR"].fillna("Moteur SortingHat")
    acts = sorted(j["ACTION"].unique())
    sel = st.multiselect("Actions", acts, default=acts)
    show_df(j[j["ACTION"].isin(sel)].sort_values("HORODATAGE", ascending=False)[
        ["HORODATAGE", "ACTEUR", "ACTION", "CIBLE", "DETAIL", "DECIDE_PAR", "EXECUTE_PAR", "DEMANDE_ID"]],
        column_config={"HORODATAGE": col_date("Quand", "DD/MM/YYYY HH:mm")})


def page_backup(t):
    st.title("💾 Sauvegarde")
    st.caption("Snowflake est jetable, GitHub garde tout. Avant la fin d'un compte d'essai, téléchargez l'état de GOV_DB "
               "(demandes, décisions, journal…) et rangez-le dans le dossier sauvegardes/ du dépôt.")
    c = st.columns(4)
    c[0].metric("Demandes", len(t["DEMANDES"]))
    c[1].metric("Décisions", len(t["DECISIONS"]))
    c[2].metric("Événements d'audit", len(t["JOURNAL"]))
    c[3].metric("Attributions", len(t["GRANTS_TO_USERS"]))
    name = f"gov_db_{datetime.now():%Y%m%d}.sql"
    st.download_button("⬇️ Télécharger la sauvegarde (.sql)", data=backup_sql(t).encode("utf-8"),
                       file_name=name, mime="text/plain", type="primary")
    st.markdown(f"""
**Restaurer sur un nouveau compte**

1. Mettez `{name}` dans le dossier `sauvegardes/` du dépôt GitHub et poussez-le.
2. Sur le nouveau compte, lancez `sql/bootstrap.sql` (tout est recréé depuis GitHub).
3. Décommentez la section 5 de `bootstrap.sql` avec ce nom de fichier, ou collez simplement le fichier dans une feuille SQL.

Sans sauvegarde, rien de grave : les données SecuriHome de départ sont regénérées à l'identique.
""")


PAGES = {
    "🎩 Vue d'ensemble": page_overview,
    "👤 Fiche personne": page_person,
    "🗂️ Fiche objet": page_object,
    "🧙 Le Choixpeau": page_choixpeau,
    "✅ Validation": page_validation,
    "🔑 Exécution": page_execution,
    "⏳ Accès temporaires": page_temporary,
    "🚨 Anomalies": page_anomalies,
    "💶 Coûts": page_costs,
    "📜 Journal d'audit": page_audit,
    "💾 Sauvegarde": page_backup,
}


def main():
    t = load()
    with st.sidebar:
        st.markdown("## 🎩 SortingHat")
        st.caption("Every person, the right role. Nothing more.")
        if "page" not in st.session_state:
            st.session_state["page"] = list(PAGES)[0]
        page = st.radio("Navigation", list(PAGES), key="page", label_visibility="collapsed")
        divider()
        st.caption(("❄️ Connecté à Snowflake (GOV_DB)" if MODE == "snowflake" else "💻 Mode démo local")
                   + f"  \n📅 {now():%d/%m/%Y}  \n🏠 SecuriHome — entreprise et données fictives")
        if MODE == "snowflake" and st.button("↻ Recharger les données"):
            st.cache_data.clear()
            rerun()
    PAGES[page](t)


main()
