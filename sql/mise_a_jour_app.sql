-- =============================================================================
-- SortingHat - mise_a_jour_app.sql
-- After pushing app changes to GitHub: refresh the Git clone and rebuild the app.
-- (CREATE STREAMLIT copies the files once; a new push needs a new CREATE.)
-- Select all (Ctrl+A / Cmd+A), then Run.
-- =============================================================================
USE ROLE SYSADMIN;
ALTER GIT REPOSITORY GOV_DB.APP.SORTINGHAT_REPO FETCH;

USE ROLE SORTINGHAT_APP;
DROP STREAMLIT IF EXISTS GOV_DB.APP.SORTINGHAT;
CREATE STREAMLIT GOV_DB.APP.SORTINGHAT
    FROM @GOV_DB.APP.SORTINGHAT_REPO/branches/main/app/
    MAIN_FILE = 'streamlit_app.py'
    RUNTIME_NAME = 'SYSTEM$WAREHOUSE_RUNTIME'
    QUERY_WAREHOUSE = WH_GOV_XS
    TITLE = 'SortingHat';
