-- =============================================================================
-- SortingHat - 00_setup.sql
-- Databases, schemas and warehouses for the fictitious company SecuriHome.
-- Run as: SYSADMIN (objects are owned by SYSADMIN, never by ACCOUNTADMIN)
-- =============================================================================
USE ROLE SYSADMIN;

-- -----------------------------------------------------------------------------
-- Governance database (SortingHat itself)
-- -----------------------------------------------------------------------------
CREATE DATABASE IF NOT EXISTS GOV_DB COMMENT = 'SortingHat - access governance';
CREATE SCHEMA IF NOT EXISTS GOV_DB.ANNUAIRE   COMMENT = 'Employee directory (synced nightly from the HRIS)';
CREATE SCHEMA IF NOT EXISTS GOV_DB.CATALOGUE  COMMENT = 'Objects, roles, conflicts, decision rules';
CREATE SCHEMA IF NOT EXISTS GOV_DB.DEMANDES   COMMENT = 'Access requests, decisions, temporary access';
CREATE SCHEMA IF NOT EXISTS GOV_DB.AUDIT      COMMENT = 'Audit log';
CREATE SCHEMA IF NOT EXISTS GOV_DB.SIMULATION COMMENT = 'Copies of SNOWFLAKE.ACCOUNT_USAGE views, same structure, fictitious content';
CREATE SCHEMA IF NOT EXISTS GOV_DB.SECURITE   COMMENT = 'Tags and masking policies';
CREATE SCHEMA IF NOT EXISTS GOV_DB.APP        COMMENT = 'Streamlit app';

-- -----------------------------------------------------------------------------
-- One database per business group, three layers each
--   RAW       : ingested data (data engineers only)
--   TRANSFORM : prepared tables (managers, analytics engineers, data engineers)
--   REPORTING : reporting views (everyone in the group, sensitive columns masked)
-- -----------------------------------------------------------------------------
CREATE DATABASE IF NOT EXISTS RH_DB         COMMENT = 'Group RH - owner: David Martin';
CREATE DATABASE IF NOT EXISTS FINANCE_DB    COMMENT = 'Group Finance - owner: Claire Bernard';
CREATE DATABASE IF NOT EXISTS COMMERCIAL_DB COMMENT = 'Group Commercial - owner: Julien Petit';
CREATE DATABASE IF NOT EXISTS OPS_DB        COMMENT = 'Group Operations - owner: Sophie Moreau';
CREATE DATABASE IF NOT EXISTS MARKETING_DB  COMMENT = 'Group Marketing - owner: Émilie Garnier';

CREATE SCHEMA IF NOT EXISTS RH_DB.RAW;          CREATE SCHEMA IF NOT EXISTS RH_DB.TRANSFORM;          CREATE SCHEMA IF NOT EXISTS RH_DB.REPORTING;
CREATE SCHEMA IF NOT EXISTS FINANCE_DB.RAW;     CREATE SCHEMA IF NOT EXISTS FINANCE_DB.TRANSFORM;     CREATE SCHEMA IF NOT EXISTS FINANCE_DB.REPORTING;
CREATE SCHEMA IF NOT EXISTS COMMERCIAL_DB.RAW;  CREATE SCHEMA IF NOT EXISTS COMMERCIAL_DB.TRANSFORM;  CREATE SCHEMA IF NOT EXISTS COMMERCIAL_DB.REPORTING;
CREATE SCHEMA IF NOT EXISTS OPS_DB.RAW;         CREATE SCHEMA IF NOT EXISTS OPS_DB.TRANSFORM;         CREATE SCHEMA IF NOT EXISTS OPS_DB.REPORTING;
CREATE SCHEMA IF NOT EXISTS MARKETING_DB.RAW;   CREATE SCHEMA IF NOT EXISTS MARKETING_DB.TRANSFORM;   CREATE SCHEMA IF NOT EXISTS MARKETING_DB.REPORTING;

-- Variant C: a brand-new schema that no role covers yet
CREATE SCHEMA IF NOT EXISTS RH_DB.FORMATION COMMENT = 'New - no access role yet (variant C)';

-- -----------------------------------------------------------------------------
-- Warehouses: two per group (XS for daily use, TRANSFORM for heavy jobs)
-- Cost of each warehouse is charged back to its group.
-- -----------------------------------------------------------------------------
CREATE WAREHOUSE IF NOT EXISTS WH_GOV_XS             WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'SortingHat';

CREATE WAREHOUSE IF NOT EXISTS WH_RH_XS              WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group RH - daily use';
CREATE WAREHOUSE IF NOT EXISTS WH_RH_TRANSFORM       WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group RH - transformations';
CREATE WAREHOUSE IF NOT EXISTS WH_FINANCE_XS         WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group Finance - daily use';
CREATE WAREHOUSE IF NOT EXISTS WH_FINANCE_TRANSFORM  WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group Finance - transformations';
CREATE WAREHOUSE IF NOT EXISTS WH_COMMERCIAL_XS      WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group Commercial - daily use';
CREATE WAREHOUSE IF NOT EXISTS WH_COMMERCIAL_TRANSFORM WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group Commercial - transformations';
CREATE WAREHOUSE IF NOT EXISTS WH_OPS_XS             WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group Operations - daily use';
CREATE WAREHOUSE IF NOT EXISTS WH_OPS_TRANSFORM      WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group Operations - transformations';
CREATE WAREHOUSE IF NOT EXISTS WH_MARKETING_XS       WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group Marketing - daily use';
CREATE WAREHOUSE IF NOT EXISTS WH_MARKETING_TRANSFORM WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE COMMENT = 'Group Marketing - transformations';
