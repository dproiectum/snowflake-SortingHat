# Mettre SortingHat en ligne sur Snowflake — pas à pas

Durée : environ 30 minutes si tout se passe bien.

## 0. Essayer l'app sans Snowflake (facultatif, 5 min)

Sur votre ordinateur, avec Python installé :

```bash
pip install streamlit pandas
streamlit run app/streamlit_app.py
```

L'app s'ouvre dans le navigateur, en **mode démo local**, avec les mêmes données fictives. Pratique pour la montrer même sans compte Snowflake.

## 1. Créer le compte d'essai (10 min)

1. Aller sur signup.snowflake.com.
2. Choisir l'édition **Enterprise** (obligatoire pour le masquage des données).
3. Cloud **AWS**, région **Europe (Paris ou Frankfurt)**.
4. Valider l'email, choisir un nom d'utilisateur et un mot de passe. **Ne jamais partager ce mot de passe**, ni dans un chat, ni sur GitHub.

## 2. Créer les objets et charger les données (10 min)

> ⚠️ **Important dans Snowsight (Workspaces)** : le bouton **Run** n'exécute que l'instruction sous le curseur.
> Pour lancer un script entier, **sélectionnez tout** (`Ctrl+A`, ou `Cmd+A` sur Mac), **puis** cliquez sur **Run**.

> **Méthode rapide, une fois le dépôt publié sur GitHub** : `sql/bootstrap.sql` fait les étapes 2 et 3 d'un coup,
> directement depuis GitHub, y compris la copie des CSV (voir `docs/PORTABILITE.md`). La méthode manuelle ci-dessous marche toujours.

**2a. Les objets** : dans Snowsight, **Projects → Workspaces** (ou *Worksheets*) → nouveau fichier **SQL**, coller `sql/manuel_partie1.sql`, puis **tout sélectionner** (`Ctrl+A`) puis **Run** (`Ctrl + Entrée`).
Cela crée les rôles, les warehouses, les tables, et le stage d'arrivée des fichiers `GOV_DB.CHARGEMENT.DONNEES_CSV`.

**2b. Les fichiers** : **Data → Databases → GOV_DB → CHARGEMENT → Stages → DONNEES_CSV → + Files**, puis sélectionner les 11 fichiers du dossier `donnees/csv/` et cliquer sur **Upload**.

**2c. Le chargement** : nouvelle feuille SQL, coller `sql/manuel_partie2.sql`, puis **tout sélectionner** (`Ctrl+A`) et **Run**.
Le script fait `COPY INTO` de chaque fichier, décale les dates au jour du chargement, génère les données métier, pose le masquage et les plafonds de crédits.

**Vérifier** : à la fin du chargement, le tableau de contrôle doit afficher `LOADED = EXPECTED` pour les 11 tables. Puis :

```sql
SELECT COUNT(*) FROM GOV_DB.ANNUAIRE.EMPLOYES;          -- 56
SHOW ROLES LIKE '%_USER';                               -- RH_USER, FINANCE_USER...
```

En cas d'erreur : copiez le message **et** la ligne concernée, et envoyez-les-moi.

## 3. Créer l'app Streamlit (10 min)

> **Méthode rapide** : `sql/mise_a_jour_app.sql` crée (ou recrée) l'app depuis GitHub. C'est aussi lui qu'on relance après chaque modification du code poussée sur GitHub.

1. En haut à gauche de Snowsight, changer de rôle : **SORTINGHAT_APP**.
   *(Si le rôle n'apparaît pas : `USE ROLE SECURITYADMIN; GRANT ROLE SORTINGHAT_APP TO USER "<votre_utilisateur>";`)*
2. **Projects → Streamlit → + Streamlit App**.
   - Nom : `SORTINGHAT`
   - Emplacement : base `GOV_DB`, schéma `APP`
   - Warehouse : `WH_GOV_XS`
   - Si on vous propose un environnement d'exécution, choisir celui sur **warehouse**.
3. Dans l'éditeur, **tout effacer**, puis coller le contenu de `app/dist/streamlit_app_snowsight.py`.
4. Menu **Packages** : vérifier que `pandas` est présent, et choisir la **version la plus récente de Streamlit**.
5. **Run**. Le bandeau de gauche doit afficher « ❄️ Connecté à Snowflake (GOV_DB) ».

## 4. Les captures pour le README (10 min)

Faire une capture de chaque écran, en mode clair, fenêtre large :

| Fichier | Écran |
|---|---|
| `docs/img/vue-ensemble.png` | Vue d'ensemble |
| `docs/img/choixpeau.png` | Le Choixpeau, cas de Marie (variante A) |
| `docs/img/choixpeau-refus.png` | Le Choixpeau, Julien Petit → `FACTURES` (variante E) |
| `docs/img/fiche-personne.png` | Fiche personne de Camille Guerin (rôle hors équipe) |
| `docs/img/anomalies.png` | Anomalies |
| `docs/img/couts.png` | Coûts par groupe |

## 5. Publier sur GitHub

```bash
git init
git add .
git commit -m "SortingHat: RBAC governance on Snowflake + Streamlit"
git branch -M main
git remote add origin https://github.com/dproiectum/snowflake-SortingHat.git
git push -u origin main
```

## Budget

- L'essai donne 400 $ de crédits sur 30 jours. Tous les warehouses sont en XS et s'arrêtent après 60 secondes d'inactivité.
- Une démo complète coûte quelques centimes.
- Tout est en scripts et en CSV : sur un nouveau compte, `bootstrap.sql` recrée le projet en quelques minutes.
