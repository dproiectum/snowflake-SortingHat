# 🎩 SortingHat

> **Every person, the right role. Nothing more.**

🇫🇷 [Version française](README.fr.md)

SortingHat is a **role-based access governance tool** built on **Snowflake** and **Streamlit in Snowflake**.
When someone asks for access to a data object, it starts from the object, finds the role that grants it, checks the person's profile, proposes **the smallest sufficient role**, routes the decision to the **data owner**, and **logs everything**.

Like the Sorting Hat at Hogwarts, it looks at who you are and puts you in the right role — no more, no less.

<!-- Screenshots: see docs/DEPLOIEMENT.md, section 4 -->
![Overview](docs/img/vue-ensemble.png)

---

## Why

Writing a `GRANT` is easy. The hard part is the **judgment before the `GRANT`**, and being able to answer an auditor who asks, six months later: *"why did this person have this access?"*

This project reproduces, end to end and with an entirely **fictitious company** (*SecuriHome*, home security), an access process I observed in a real Snowflake + Power BI data platform.

## What the dashboard does

| Page | Question it answers |
|---|---|
| **Overview** | Who has which role? How many anomalies? What expires this week? |
| **Person sheet** | Identity, direct and inherited roles, effective access, alerts, request history |
| **Object sheet** | Which roles grant access to this view / table / warehouse / dashboard, and who holds them |
| **The Sorting Hat** | New request → step-by-step reasoning → decision, proposed role, validator, `GRANT` preview |
| **Validation** | The data owner approves or refuses; nobody approves their own request |
| **Execution** | `ACCESS_ADMIN` executes what was approved — never what they approved themselves |
| **Temporary access** | End dates, reminders, and gaps between the tracking table and real grants |
| **Anomalies** | Leavers with roles, team changes, dormant roles, exceptions that became permanent |
| **Costs** | Warehouse credits charged back to each business group |
| **Audit log** | Who, what, when, why, decided by whom, executed by whom |
| **Backup** | Export the whole governance state as a SQL script, to move to another account |

## Governance principles

1. **Least privilege** — the minimum, but enough to do the job.
2. **Need to know** — a role is not enough; the data owner confirms the need.
3. **Rights go to roles, roles go to people** — never a privilege granted to a person.
4. **Segregation of duties** — the manager decides, `ACCESS_ADMIN` executes.
5. **Personal data masked by default** — the unmasked version belongs to no profile and is always temporary.
6. **Exceptional access is always temporary** — end date set at grant time.
7. **Chargeback** — you work with the role of the group you work for, so compute is billed to that group.
8. **Traceability** — every request, approval, grant and revoke is logged.
9. **The tool follows its own rules** — its employee directory is protected personal data.

## Architecture

```mermaid
flowchart LR
    U[Requester] -->|query fails| R[Request]
    R --> E[Decision engine<br/>8 ordered rules]
    E -->|proposal| V[Data owner<br/>validation]
    V -->|approved| X[ACCESS_ADMIN<br/>controlled GRANT]
    X --> SF[(Snowflake<br/>roles & grants)]
    SF --> M[ACCOUNT_USAGE<br/>metadata]
    M --> D[Streamlit dashboard]
    E & V & X --> J[(Audit log)]
    J --> D
```

**Role model** — 5 business groups × 4 profiles + one central `ACCESS_ADMIN` = **21 profile roles**, built on top of access roles:

```
RH_DATA_ENGINEER ─▶ RH_ANALYTICS_ENGINEER ─▶ RH_USER ─▶ RH_REPORTING_R ─▶ SELECT on RH_DB.REPORTING views
        │                    │                  ▲    └─▶ WH_RH_XS_USAGE
        │                    ├─▶ RH_PREPARE_R    │
        │                    ├─▶ RH_TRANSFORM_RW │
        │                    └─▶ WH_RH_TRANSFORM_ADMIN
        ├─▶ RH_RAW_RW                            │
        └─▶ RH_PIPELINE_ADMIN       RH_MANAGER ──┘ + RH_PREPARE_R + RH_DEMANDES_APPROVER
```

No per-group admin role: it would combine deciding and executing.

## The decision rules

Applied in order; the first one that decides wins, and its number is stored with the decision. Rules live in a table (`GOV_DB.CATALOGUE.REGLES`), not in code.

| # | Question | Decision |
|---|---|---|
| 1 | Is the person active? | Otherwise: refuse |
| 2 | Do they already have a role that covers the object? | Close: explain which role to use |
| 3 | Does the proposed role conflict with a current role? | Refuse, or a reduced alternative |
| 4 | Is the requester also the expected validator? | Another manager validates |
| 5 | Does the object expose unmasked personal data? | Double validation (owner + security), mandatory end date |
| 6 | Is the role in the person's group? | Their manager validates |
| 7 | Otherwise | The owning group's manager validates |
| 8 | Is the need one-off? | Mandatory end date |

Ten scenarios (variants A–J) are covered by `tests/test_moteur.py` and can be replayed in the app.

## Run it

**Local demo (no Snowflake account needed)**

```bash
pip install streamlit pandas
streamlit run app/streamlit_app.py
```

**On Snowflake** — full step-by-step guide (in French): [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md)

1. Snowflake trial account, **Enterprise** edition (masking policies).
2. Run `sql/bootstrap.sql` in a Snowsight worksheet: it clones this repo into Snowflake (Git integration), runs every script and creates the Streamlit app.
3. Or manually: run `sql/manuel_partie1.sql`, upload `donnees/csv/*.csv` to the stage `GOV_DB.CHARGEMENT.DONNEES_CSV`, run `sql/manuel_partie2.sql`, then create the app in `GOV_DB.APP` with role `SORTINGHAT_APP` and paste `app/dist/streamlit_app_snowsight.py`.

**Data ingestion** — the SecuriHome data lives as CSV files in `donnees/csv/`. Loading follows a real ingestion path: files → internal stage (`COPY FILES` from the Git repository, or Snowsight upload) → `COPY INTO` with a named file format → row-count check. CSV dates are anchored on a reference date and shifted to the load date, so the demo anomalies stay true forever.

**Portable by design** — GitHub is the source of truth, the Snowflake account is disposable. Nothing references an account; the app's **Backup** page exports the governance state as SQL. A new account is rebuilt in minutes ([docs/PORTABILITE.md](docs/PORTABILITE.md)).

**Tests**

```bash
pip install -r requirements-dev.txt
pytest -q
```

## Repository

```
snowflake-SortingHat/
├── sql/
│   ├── 00_setup.sql            # databases, schemas, 11 warehouses
│   ├── 01_roles.sql            # 64 roles, privileges, hierarchy (generated)
│   ├── 02_gov_tables.sql       # governance tables + app owner privileges (generated)
│   ├── 03_gov_data.sql         # COPY INTO from the stage + date shift + checks (generated)
│   ├── 04_business_data.sql    # business data RAW → TRANSFORM → REPORTING
│   ├── 05_security.sql         # sensitivity tags, masking policies, exception roles
│   ├── 06_account_admin.sql    # MANAGE GRANTS, credit caps per group
│   ├── manuel_partie1/2.sql    # manual install in two worksheets (before / after CSV upload)
│   ├── bootstrap.sql           # new account <- GitHub, in one run
│   └── mise_a_jour_app.sql     # redeploy the app after a push
├── donnees/
│   ├── csv/                    # the data: one CSV per governance table
│   ├── securihome.py           # fictitious dataset - single source of truth
│   └── generate_sql.py         # renders it as CSV + SQL
├── app/
│   ├── moteur.py               # decision engine (pure pandas, unit-tested)
│   ├── streamlit_app.py        # the dashboard
│   └── build_single_file.py    # single-file build for the Snowsight editor
├── sauvegardes/                # GOV_DB backups exported from the app
├── tests/test_moteur.py        # one test per variant + planted anomalies
└── docs/
```

## Design choices and honest limits

- **Simulated metadata.** In a trial account the 56 employees are not real Snowflake users, so the dashboard reads `GOV_DB.SIMULATION.*`, which has **the same structure** as `SNOWFLAKE.ACCOUNT_USAGE.GRANTS_TO_USERS`, `GRANTS_TO_ROLES` and `WAREHOUSE_METERING_HISTORY`. In production you would point the app at the real views. The roles, privileges, warehouses, tags and masking policies themselves are **real Snowflake objects**.
- **Owner's rights.** A Streamlit in Snowflake app runs with its owner's privileges, not the viewer's. The app therefore never runs a `GRANT`: it records decisions; a controlled procedure executes them. The validator's identity is selected in the UI for the demo.
- **Latency.** `ACCOUNT_USAGE` views can lag up to 2 hours: before a real decision, check live with `SHOW GRANTS TO USER`.
- **Temporary role grants** (`GRANT ROLE ... FOR INTERVAL`) are in preview. Two traps are handled: a new `GRANT` without `RESET EXPIRATION` keeps the longest duration (an exception can silently become permanent), and an expired grant keeps `DELETED_ON` empty until removed.
- **Warehouse sizing.** Snowflake's `MODIFY` privilege allows any size; spending is capped by a monthly resource monitor per group.
- **Power BI** dashboards are catalogue objects (same logic: the role is the workspace security group), not built here.

## Stack

Snowflake (RBAC, warehouses, tags, masking policies, resource monitors, `ACCOUNT_USAGE`) · Streamlit in Snowflake · Python / pandas · pytest · GitHub Actions

---

*SecuriHome and every person in this repository are fictitious. No data, name or internal information from a real company is used.*
