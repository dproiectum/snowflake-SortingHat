-- =============================================================================
-- SortingHat - 04_business_data.sql
-- SecuriHome business data (RAW -> TRANSFORM -> REPORTING) for the 5 groups.
-- HR tables are built from GOV_DB.ANNUAIRE.EMPLOYES so everything stays consistent.
-- Random values use fixed seeds: the demo is reproducible.
-- Run as: SYSADMIN (after 03_gov_data.sql)
-- =============================================================================
USE ROLE SYSADMIN;
USE WAREHOUSE WH_GOV_XS;

-- -----------------------------------------------------------------------------
-- RH
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE RH_DB.TRANSFORM.SALAIRES AS
SELECT e.EMPLOYE_ID,
       e.PRENOM || ' ' || e.NOM                               AS NOM_COMPLET,
       e.POSTE,
       e.GROUPE                                               AS SERVICE,
       (CASE e.PROFIL WHEN 'MANAGER' THEN 72000 WHEN 'DATA_ENGINEER' THEN 58000
                      WHEN 'ANALYTICS_ENGINEER' THEN 52000 WHEN 'ACCESS_ADMIN' THEN 50000 ELSE 36000 END
        + MOD(ABS(HASH(e.EMPLOYE_ID)), 9000))::NUMBER(10,0)  AS SALAIRE_BRUT_ANNUEL,
       (MOD(ABS(HASH(e.LOGIN)), 40) * 100)::NUMBER(10,0)      AS PRIME_ANNUELLE
FROM GOV_DB.ANNUAIRE.EMPLOYES e;

CREATE OR REPLACE TABLE RH_DB.RAW.ABSENCES_BRUTES AS
SELECT TO_JSON(OBJECT_CONSTRUCT('matricule', e.EMPLOYE_ID,
                        'debut', DATEADD(day, -UNIFORM(1, 180, RANDOM(11)), CURRENT_DATE()),
                        'jours', UNIFORM(1, 10, RANDOM(12)),
                        'code', ARRAY_CONSTRUCT('CP', 'RTT', 'MAL', 'FOR', 'ENF')[UNIFORM(0, 4, RANDOM(13))]::VARCHAR
       )) AS PAYLOAD,
       CURRENT_TIMESTAMP() AS INGESTED_AT
FROM GOV_DB.ANNUAIRE.EMPLOYES e, TABLE(GENERATOR(ROWCOUNT => 3));

CREATE OR REPLACE TABLE RH_DB.TRANSFORM.ABSENCES AS
SELECT PARSE_JSON(a.PAYLOAD):matricule::VARCHAR           AS EMPLOYE_ID,
       e.PRENOM || ' ' || e.NOM                            AS NOM_COMPLET,
       e.GROUPE                                            AS SERVICE,
       PARSE_JSON(a.PAYLOAD):debut::DATE                   AS DATE_DEBUT,
       PARSE_JSON(a.PAYLOAD):jours::INT                    AS NB_JOURS,
       DECODE(PARSE_JSON(a.PAYLOAD):code::VARCHAR, 'CP', 'Congés payés', 'RTT', 'RTT',
              'MAL', 'Arrêt maladie', 'FOR', 'Formation', 'ENF', 'Enfant malade') AS MOTIF
FROM RH_DB.RAW.ABSENCES_BRUTES a
JOIN GOV_DB.ANNUAIRE.EMPLOYES e ON e.EMPLOYE_ID = PARSE_JSON(a.PAYLOAD):matricule::VARCHAR;

CREATE OR REPLACE VIEW RH_DB.REPORTING.V_ABSENCES COMMENT = 'Absences per employee - medical reasons masked' AS
SELECT EMPLOYE_ID, NOM_COMPLET, SERVICE, DATE_DEBUT, NB_JOURS, MOTIF
FROM RH_DB.TRANSFORM.ABSENCES;

CREATE OR REPLACE VIEW RH_DB.REPORTING.V_EFFECTIFS COMMENT = 'Headcount per department' AS
SELECT SERVICE, COUNT(*) AS EFFECTIF
FROM RH_DB.TRANSFORM.SALAIRES
GROUP BY SERVICE;

-- Variant C: a brand-new view that no role covers yet
CREATE OR REPLACE VIEW RH_DB.FORMATION.V_FORMATIONS AS
SELECT * FROM VALUES ('Sécurité des données', 24), ('RGPD pour les managers', 11), ('Snowflake avancé', 6)
    AS t (FORMATION, NB_INSCRITS);

-- -----------------------------------------------------------------------------
-- COMMERCIAL
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE COMMERCIAL_DB.RAW.CRM_EXPORT AS
SELECT TO_JSON(OBJECT_CONSTRUCT(
         'contrat', 'C' || LPAD(SEQ4() + 1, 5, '0'),
         'client', 'CL' || LPAD(UNIFORM(1, 900, RANDOM(21)), 5, '0'),
         'offre', ARRAY_CONSTRUCT('Essentiel', 'Confort', 'Premium')[UNIFORM(0, 2, RANDOM(22))]::VARCHAR,
         'region', ARRAY_CONSTRUCT('Île-de-France', 'Auvergne-Rhône-Alpes', 'Occitanie', 'Hauts-de-France', 'Nouvelle-Aquitaine')[UNIFORM(0, 4, RANDOM(23))]::VARCHAR,
         'signature', DATEADD(day, -UNIFORM(0, 365, RANDOM(24)), CURRENT_DATE())
       )) AS PAYLOAD,
       CURRENT_TIMESTAMP() AS INGESTED_AT
FROM TABLE(GENERATOR(ROWCOUNT => 600));

CREATE OR REPLACE TABLE COMMERCIAL_DB.TRANSFORM.CONTRATS AS
SELECT PARSE_JSON(PAYLOAD):contrat::VARCHAR  AS CONTRAT_ID,
       PARSE_JSON(PAYLOAD):client::VARCHAR   AS CLIENT_ID,
       PARSE_JSON(PAYLOAD):offre::VARCHAR    AS OFFRE,
       PARSE_JSON(PAYLOAD):region::VARCHAR   AS REGION,
       PARSE_JSON(PAYLOAD):signature::DATE   AS DATE_SIGNATURE,
       DECODE(PARSE_JSON(PAYLOAD):offre::VARCHAR, 'Essentiel', 29.90, 'Confort', 44.90, 'Premium', 64.90)::NUMBER(8,2) AS MONTANT_MENSUEL
FROM COMMERCIAL_DB.RAW.CRM_EXPORT;

CREATE OR REPLACE VIEW COMMERCIAL_DB.REPORTING.V_CONTRATS_SIGNES COMMENT = 'Signed contracts per month and offer' AS
SELECT DATE_TRUNC('month', DATE_SIGNATURE) AS MOIS, OFFRE,
       COUNT(*) AS NB_CONTRATS, SUM(MONTANT_MENSUEL) AS REVENU_MENSUEL
FROM COMMERCIAL_DB.TRANSFORM.CONTRATS
GROUP BY 1, 2;

-- -----------------------------------------------------------------------------
-- FINANCE
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE FINANCE_DB.RAW.FACTURES_BRUTES AS
SELECT TO_JSON(OBJECT_CONSTRUCT('contrat', CONTRAT_ID, 'client', CLIENT_ID, 'montant', MONTANT_MENSUEL,
                        'mois', DATEADD(month, m.n, DATE_TRUNC('month', DATE_SIGNATURE)))) AS PAYLOAD,
       CURRENT_TIMESTAMP() AS INGESTED_AT
FROM COMMERCIAL_DB.TRANSFORM.CONTRATS c
JOIN (SELECT SEQ4() AS n FROM TABLE(GENERATOR(ROWCOUNT => 12))) m
  ON DATEADD(month, m.n, DATE_TRUNC('month', c.DATE_SIGNATURE)) <= CURRENT_DATE();

CREATE OR REPLACE TABLE FINANCE_DB.TRANSFORM.FACTURES AS
SELECT 'F' || LPAD(ROW_NUMBER() OVER (ORDER BY PAYLOAD), 6, '0') AS FACTURE_ID,
       PARSE_JSON(PAYLOAD):client::VARCHAR  AS CLIENT_ID,
       PARSE_JSON(PAYLOAD):contrat::VARCHAR AS CONTRAT_ID,
       PARSE_JSON(PAYLOAD):mois::DATE       AS DATE_FACTURE,
       PARSE_JSON(PAYLOAD):montant::NUMBER(8,2) AS MONTANT_HT,
       IFF(UNIFORM(1, 100, RANDOM(31)) <= 6, 'IMPAYEE', 'PAYEE') AS STATUT
FROM FINANCE_DB.RAW.FACTURES_BRUTES;

CREATE OR REPLACE VIEW FINANCE_DB.REPORTING.V_BUDGET COMMENT = 'Invoiced revenue vs budget per month' AS
SELECT DATE_FACTURE AS MOIS,
       SUM(MONTANT_HT) AS REALISE,
       ROUND(SUM(MONTANT_HT) * 1.05, -2) AS BUDGET,
       SUM(IFF(STATUT = 'IMPAYEE', MONTANT_HT, 0)) AS IMPAYES
FROM FINANCE_DB.TRANSFORM.FACTURES
GROUP BY 1;

-- -----------------------------------------------------------------------------
-- OPS
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE OPS_DB.RAW.ALARMES_BRUTES AS
SELECT TO_JSON(OBJECT_CONSTRUCT(
         'id', 'A' || LPAD(SEQ4() + 1, 6, '0'),
         'contrat', 'C' || LPAD(UNIFORM(1, 600, RANDOM(41)), 5, '0'),
         'type', ARRAY_CONSTRUCT('Intrusion', 'Incendie', 'Panne secteur', 'Batterie faible', 'Test')[UNIFORM(0, 4, RANDOM(42))]::VARCHAR,
         'horodatage', DATEADD(minute, -UNIFORM(0, 60 * 24 * 90, RANDOM(43)), CURRENT_TIMESTAMP()::TIMESTAMP_NTZ),
         'delai_min', UNIFORM(1, 25, RANDOM(44)),
         'fausse_alarme', UNIFORM(1, 100, RANDOM(45)) <= 70
       )) AS PAYLOAD,
       CURRENT_TIMESTAMP() AS INGESTED_AT
FROM TABLE(GENERATOR(ROWCOUNT => 2000));

CREATE OR REPLACE TABLE OPS_DB.TRANSFORM.INTERVENTIONS AS
SELECT PARSE_JSON(a.PAYLOAD):id::VARCHAR              AS ALARME_ID,
       PARSE_JSON(a.PAYLOAD):contrat::VARCHAR         AS CONTRAT_ID,
       PARSE_JSON(a.PAYLOAD):type::VARCHAR            AS TYPE_ALARME,
       PARSE_JSON(a.PAYLOAD):horodatage::TIMESTAMP_NTZ AS HORODATAGE,
       c.REGION,
       PARSE_JSON(a.PAYLOAD):delai_min::INT           AS DELAI_MINUTES,
       PARSE_JSON(a.PAYLOAD):fausse_alarme::BOOLEAN   AS FAUSSE_ALARME
FROM OPS_DB.RAW.ALARMES_BRUTES a
LEFT JOIN COMMERCIAL_DB.TRANSFORM.CONTRATS c ON c.CONTRAT_ID = PARSE_JSON(a.PAYLOAD):contrat::VARCHAR;

CREATE OR REPLACE VIEW OPS_DB.REPORTING.V_ALARMES COMMENT = 'Alarms per day, type and region' AS
SELECT HORODATAGE::DATE AS JOUR, TYPE_ALARME, REGION,
       COUNT(*) AS NB_ALARMES,
       ROUND(AVG(DELAI_MINUTES), 1) AS DELAI_MOYEN_MIN,
       SUM(IFF(FAUSSE_ALARME, 1, 0)) AS NB_FAUSSES_ALARMES
FROM OPS_DB.TRANSFORM.INTERVENTIONS
GROUP BY 1, 2, 3;

-- -----------------------------------------------------------------------------
-- MARKETING (prospect emails = personal data)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE MARKETING_DB.RAW.FORMULAIRES_WEB AS
SELECT TO_JSON(OBJECT_CONSTRUCT(
         'id', 'L' || LPAD(SEQ4() + 1, 5, '0'),
         'prenom', ARRAY_CONSTRUCT('Alice', 'Bruno', 'Clément', 'Diane', 'Eva', 'Fabien', 'Gaëlle', 'Henri', 'Iris', 'Jules')[UNIFORM(0, 9, RANDOM(51))]::VARCHAR,
         'campagne', ARRAY_CONSTRUCT('Rentrée sereine', 'Vacances protégées', 'Black Friday', 'Parrainage')[UNIFORM(0, 3, RANDOM(52))]::VARCHAR,
         'cp', LPAD(UNIFORM(1000, 95999, RANDOM(53)), 5, '0'),
         'date', DATEADD(day, -UNIFORM(0, 180, RANDOM(54)), CURRENT_DATE()),
         'converti', UNIFORM(1, 100, RANDOM(55)) <= 12
       )) AS PAYLOAD,
       CURRENT_TIMESTAMP() AS INGESTED_AT
FROM TABLE(GENERATOR(ROWCOUNT => 800));

CREATE OR REPLACE TABLE MARKETING_DB.TRANSFORM.LEADS AS
SELECT PARSE_JSON(PAYLOAD):id::VARCHAR       AS LEAD_ID,
       PARSE_JSON(PAYLOAD):prenom::VARCHAR   AS PRENOM,
       LOWER(PARSE_JSON(PAYLOAD):prenom::VARCHAR) || '.' || LOWER(PARSE_JSON(PAYLOAD):id::VARCHAR) || '@example.com' AS EMAIL,
       PARSE_JSON(PAYLOAD):cp::VARCHAR       AS CODE_POSTAL,
       PARSE_JSON(PAYLOAD):campagne::VARCHAR AS CAMPAGNE,
       PARSE_JSON(PAYLOAD):date::DATE        AS DATE_CREATION,
       PARSE_JSON(PAYLOAD):converti::BOOLEAN AS CONVERTI
FROM MARKETING_DB.RAW.FORMULAIRES_WEB;

CREATE OR REPLACE VIEW MARKETING_DB.REPORTING.V_LEADS COMMENT = 'Leads per campaign - emails masked' AS
SELECT LEAD_ID, CAMPAGNE, EMAIL, LEFT(CODE_POSTAL, 2) AS DEPARTEMENT, DATE_CREATION, CONVERTI
FROM MARKETING_DB.TRANSFORM.LEADS;
