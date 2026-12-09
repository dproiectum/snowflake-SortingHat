# 🎩 SortingHat

> **Chaque personne, le bon rôle. Rien de plus.**

🇬🇧 [English version](README.md)

SortingHat est un outil de **gouvernance des accès par rôle (RBAC)** construit sur **Snowflake** et **Streamlit in Snowflake**.
Quand une personne demande l'accès à un objet de données, l'outil part de l'objet pour trouver le rôle qui y donne accès, vérifie le profil de la personne, propose **le plus petit rôle suffisant**, fait valider par le **data owner** et **trace toute la décision**.

Comme le Choixpeau de Poudlard : il regarde qui tu es et te place dans le bon rôle, ni plus, ni moins.

![Vue d'ensemble](docs/img/vue-ensemble.png)

## Pourquoi

Écrire un `GRANT` est facile. Le vrai sujet, c'est **le jugement avant le `GRANT`**, et pouvoir répondre à un auditeur qui demande six mois plus tard : *« pourquoi cette personne avait-elle cet accès ? »*

Le projet reproduit de bout en bout, avec une **entreprise entièrement fictive** (*SecuriHome*, télésurveillance), un processus observé sur une plateforme Snowflake + Power BI en entreprise.

## Architecture

![Architecture de SortingHat](docs/img/architecture_fr.svg)

## Le dashboard

| Page | Question |
|---|---|
| **Vue d'ensemble** | Qui a quel rôle ? Combien d'anomalies ? Qu'est-ce qui expire cette semaine ? |
| **Fiche personne** | Identité, rôles directs et hérités, accès effectifs, alertes, historique |
| **Fiche objet** | Quels rôles donnent accès à cet objet, et qui les détient |
| **Le Choixpeau** | Nouvelle demande → raisonnement étape par étape → décision, rôle, validateur, `GRANT` |
| **Validation** | Le data owner approuve ou refuse ; personne ne valide sa propre demande |
| **Exécution** | `ACCESS_ADMIN` exécute ce qui a été validé, jamais ce qu'il a validé lui-même |
| **Accès temporaires** | Dates de fin, rappels, écarts avec les attributions réelles |
| **Anomalies** | Départs avec rôles, changements d'équipe, rôles dormants, exceptions devenues permanentes |
| **Coûts** | Crédits des warehouses refacturés à chaque groupe |
| **Journal d'audit** | Qui, quoi, quand, pourquoi, décidé par qui, exécuté par qui |

## Lancer le projet

**Démo locale, sans compte Snowflake**

```bash
pip install streamlit pandas
streamlit run app/streamlit_app.py
```

**Sur Snowflake** : guide pas à pas dans [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md).

**Tests** : `pip install -r requirements-dev.txt && pytest -q`

## En entretien (30 secondes)

« Pendant mon expérience, j'ai vu que les accès aux données Snowflake étaient gérés par rôles, avec une vérification manuelle des groupes de chaque personne avant chaque attribution. J'ai reproduit ce processus de bout en bout dans SortingHat : comme le Choixpeau, l'outil part de l'objet demandé, trouve le plus petit rôle suffisant, vérifie le profil de la personne, fait valider par le data owner et trace chaque décision. Le dashboard montre en un coup d'œil qui a accès à quoi, ce qui expire, ce qui coûte, et les anomalies. »

Les détails techniques (principes, règles de décision, architecture, limites assumées) sont dans le [README anglais](README.md).

---

*SecuriHome et toutes les personnes de ce dépôt sont fictives.*
