-- =============================================================================
-- SortingHat - bootstrap.sql
-- Rebuild EVERYTHING on a brand-new Snowflake account, straight from GitHub.
--
--   Repo: https://github.com/dproiectum/snowflake-SortingHat (must stay public).
--   1. Paste this file in a Snowsight SQL worksheet, SELECT ALL (Ctrl+A / Cmd+A),
--      then Run (Ctrl+Enter). In Workspaces, Run without a selection only runs
--      the statement under the cursor.
--   2. Optional: restore a backup (section 5).
--
-- Snowflake = disposable compute. GitHub = source of truth. Nothing is lost
-- when a trial account ends.
-- =============================================================================

-- 1. Let Snowflake read the public GitHub repository -------------------------
USE ROLE ACCOUNTADMIN;
CREATE OR REPLACE API INTEGRATION GITHUB_PUBLIC
    API_PROVIDER = git_https_api
    API_ALLOWED_PREFIXES = ('https://github.com/dproiectum')
    ENABLED = TRUE;
GRANT USAGE ON INTEGRATION GITHUB_PUBLIC TO ROLE SYSADMIN;

-- 2. Clone the repository inside Snowflake ------------------------------------
USE ROLE SYSADMIN;
CREATE DATABASE IF NOT EXISTS GOV_DB;
CREATE SCHEMA IF NOT EXISTS GOV_DB.APP;
CREATE OR REPLACE GIT REPOSITORY GOV_DB.APP.SORTINGHAT_REPO
    API_INTEGRATION = GITHUB_PUBLIC
    ORIGIN = 'https://github.com/dproiectum/snowflake-SortingHat.git';
ALTER GIT REPOSITORY GOV_DB.APP.SORTINGHAT_REPO FETCH;
LS @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sql/;

-- 3. Build everything, loading the data from the CSV files of the repo --------
USE ROLE ACCOUNTADMIN;
EXECUTE IMMEDIATE FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sql/00_setup.sql;
EXECUTE IMMEDIATE FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sql/01_roles.sql;
EXECUTE IMMEDIATE FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sql/02_gov_tables.sql;

-- Ingestion: GitHub CSV files -> internal stage -> COPY INTO (in 03)
USE ROLE SYSADMIN;
COPY FILES INTO @GOV_DB.CHARGEMENT.DONNEES_CSV
    FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/donnees/csv/;
LIST @GOV_DB.CHARGEMENT.DONNEES_CSV;

USE ROLE ACCOUNTADMIN;
EXECUTE IMMEDIATE FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sql/03_gov_data.sql;
EXECUTE IMMEDIATE FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sql/04_business_data.sql;
EXECUTE IMMEDIATE FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sql/05_security.sql;
EXECUTE IMMEDIATE FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sql/06_account_admin.sql;

-- 4. Create the Streamlit app, owned by SORTINGHAT_APP (owner's rights) ---------
USE ROLE SYSADMIN;
GRANT READ ON GIT REPOSITORY GOV_DB.APP.SORTINGHAT_REPO TO ROLE SORTINGHAT_APP;
USE ROLE SORTINGHAT_APP;
DROP STREAMLIT IF EXISTS GOV_DB.APP.SORTINGHAT;
CREATE STREAMLIT GOV_DB.APP.SORTINGHAT
    FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/app/
    MAIN_FILE = 'streamlit_app.py'
    RUNTIME_NAME = 'SYSTEM$WAREHOUSE_RUNTIME'   -- else some accounts default to containers (pyproject.toml)
    QUERY_WAREHOUSE = WH_GOV_XS
    TITLE = 'SortingHat';

-- 5. (Optional) Restore a backup downloaded from the app (page "Sauvegarde")
--    and committed in the repo under sauvegardes/ :
-- USE ROLE SYSADMIN;
-- ALTER GIT REPOSITORY GOV_DB.APP.SORTINGHAT_REPO FETCH;
-- EXECUTE IMMEDIATE FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/sauvegardes/gov_db_AAAAMMJJ.sql;

-- Done: Projects -> Streamlit -> SORTINGHAT (with role SORTINGHAT_APP).
-- After a code change pushed to GitHub: run sql/mise_a_jour_app.sql.
