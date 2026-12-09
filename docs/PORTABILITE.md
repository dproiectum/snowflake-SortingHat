# Portabilité : changer de compte Snowflake sans rien perdre

**Principe : GitHub est la source de vérité, Snowflake est jetable.**
Un compte d'essai qui se termine ne coûte rien : on recrée tout sur un nouveau compte en 10 minutes.

## Les 3 couches

| Couche | Où elle vit | Comment on la recrée |
|---|---|---|
| **Code** : SQL, moteur, app | GitHub | `sql/bootstrap.sql` clone le dépôt dans Snowflake et lance tout |
| **Données de départ** : SecuriHome | Fichiers CSV dans `donnees/csv/` (GitHub) | Copiés dans un stage puis chargés par `COPY INTO`, dates décalées au jour du chargement |
| **État** : demandes, décisions, journal créés dans l'app | Snowflake | Page **💾 Sauvegarde** → fichier `.sql` rangé dans `sauvegardes/` |

Rien n'est attaché à un compte : aucun identifiant de compte, aucun mot de passe, aucun nom d'utilisateur dans le code.

## Avant la fin d'un essai (5 min)

1. Dans l'app, page **💾 Sauvegarde** → télécharger `gov_db_AAAAMMJJ.sql`.
2. Le mettre dans `sauvegardes/`, puis `git add`, `commit`, `push`.

## Sur le nouveau compte (10 min)

1. Créer l'essai : édition **Enterprise**, AWS, même région que d'habitude.
2. Coller `sql/bootstrap.sql` dans une feuille SQL (il pointe déjà vers `dproiectum/snowflake-SortingHat`), tout sélectionner (`Ctrl+A`) puis **Run**.
   *Pour un autre projet : changer l'adresse du dépôt aux 2 endroits indiqués.*
   - Le script relie Snowflake au dépôt GitHub public, lance tous les scripts, puis crée l'app Streamlit.
3. Pour restaurer l'état : décommenter la section 5 avec le nom de la sauvegarde.

Si `EXECUTE IMMEDIATE FROM` pose problème sur un compte, on peut toujours revenir à la méthode manuelle : `manuel_partie1.sql`, envoi des CSV dans le stage, `manuel_partie2.sql`, puis l'app à la main (voir `DEPLOIEMENT.md`).

## Pour les prochains projets

Reprendre la même structure, et SortingHat sert de modèle :

```
mon-projet/
├── sql/
│   ├── 00_... 0N_...       # scripts idempotents (IF NOT EXISTS / OR REPLACE)
│   ├── manuel_partie1/2    # installation manuelle
│   └── bootstrap.sql       # GitHub -> nouveau compte, en une fois
├── donnees/csv/            # les données en CSV, chargées par COPY INTO
├── app/                    # Streamlit (avec un mode local sans Snowflake)
└── sauvegardes/            # état exporté avant la fin d'un compte
```

Règles à garder :

- **Tout en code**, jamais de clic dans l'interface qu'on ne saurait pas refaire.
- **Scripts rejouables** : les relancer deux fois ne casse rien.
- **Dates relatives** (`DATEADD(day, -45, CURRENT_DATE())`) dans les données de démo, pour que la démo reste vraie quel que soit le jour.
- **Pas de secret dans le dépôt** : dépôt public, sans jeton ; mots de passe hors de Git.
- **Un mode local** dans l'app : la démo tourne même sans compte Snowflake (et sur Streamlit Community Cloud).
