# Triathlon App Backend

API FastAPI de suivi d'entraînement triathlon : import de fichiers `.FIT` Garmin, charge
(CTL/ATL/TSB), volumes hebdo, saisie du matin (VFC, FC repos, sommeil) et **résumé texte pour le coach**.

## Démarrage

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # puis définir API_TOKEN
uvicorn app.main:app --reload
pytest
```

Docs interactives : http://localhost:8000/docs (authentification : bouton *Authorize*, jeton = `API_TOKEN`).

## Base de données

Le stockage est choisi par la variable `DATABASE_URL` (SQLAlchemy), sans changement de code :

| Environnement | `DATABASE_URL` |
|---|---|
| Local (défaut) | `sqlite:///./data/tri.db` (rien à définir) |
| Production | URL de connexion Neon, ex. `postgresql://user:mdp@ep-xxx-pooler.region.aws.neon.tech/neondb?sslmode=require` |

- Les URL `postgres://` et `postgresql://` sont converties automatiquement vers le driver `psycopg` (v3).
- Garde `sslmode=require` dans l'URL Neon.
- Neon coupe les connexions inactives et met la base en veille : le pool vérifie chaque connexion avant usage
  (`pool_pre_ping`) et la recycle toutes les 5 min. La première requête après une veille peut être plus lente.
- Les requêtes préparées côté serveur sont désactivées, ce qui est compatible avec l'hôte *pooled* de Neon.
- Les tests tournent sur SQLite (base temporaire).

### Migrations (Alembic)

Le schéma est géré par Alembic (`alembic.ini`, dossier `migrations/`). La base est mise à jour toute seule au
démarrage de l'API (`alembic upgrade head`, sans effet si elle est déjà à jour), en local comme sur Neon.

```bash
alembic upgrade head                                   # appliquer à la main (utilise DATABASE_URL)
alembic upgrade head --sql                             # afficher le SQL sans l'exécuter
alembic revision --autogenerate -m "ajout d'une colonne"   # après avoir modifié app/models.py
alembic current                                        # version de la base
alembic downgrade -1                                   # annuler la dernière migration
```

- Après toute modification de `app/models.py` : générer la migration, **relire le fichier créé**, le committer
  avec le modèle. Le test `tests/test_migrations.py` échoue si un modèle et ses migrations divergent.
- Une base locale créée avant Alembic (par `create_all`) est reprise telle quelle au premier démarrage.
- Les commandes `alembic` lisent la même configuration que l'API : `API_TOKEN` et `DATABASE_URL` doivent être définis
  (fichier `.env` ou variables d'environnement).
- Le dossier `alembic.ini` + `migrations/` doit être présent à côté de `app/` sur le serveur (installation
  éditable `pip install -e .` ou copie du dépôt entier).
- Si l'API tourne avec plusieurs workers/instances, lance plutôt `alembic upgrade head` une fois au déploiement
  pour éviter deux migrations simultanées.

## Endpoints (tous sous `Authorization: Bearer <API_TOKEN>`, sauf `/health`)

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/activities/upload` | Import de un ou plusieurs `.fit` (dédoublonné par hash) |
| GET / PATCH / DELETE | `/activities`, `/activities/{id}` | Liste, RPE + notes, suppression |
| GET / PUT | `/settings` | FC max, FC repos, FC seuil, coefficient TRIMP, FTP |
| PUT / GET | `/wellness/{jour}`, `/wellness` | Saisie du matin |
| GET | `/metrics/pmc`, `/metrics/weekly` | CTL/ATL/TSB, volumes par discipline |
| GET | `/summary/coach` | Texte à coller dans la conversation avec le coach |

## Choix de calcul (tout est une estimation, signalée comme telle)

- **Rien n'est supposé** : aucun réglage n'a de valeur par défaut. Tant qu'il manque (FC max, FC repos,
  FC seuil, coefficient de Banister, FTP), la charge des séances concernées est « non calculable » et
  l'API liste les réglages manquants.
- **Home trainer (capteur)** : TSS = durée(h) × (NP/FTP)² × 100.
- **Course, natation, vélo route (sans puissance)** : TRIMP de Banister sur la **FC moyenne**, normalisé
  pour que 60 min à la FC seuil = 100. Sous-estime les séances très variables. Le coefficient `trimp_b`
  (≈ 1,92 / 1,67 selon la littérature) est choisi par l'athlète. La FC en natation (brassard) est à valider.
- **CTL/ATL** : moyennes exponentielles 42 j / 7 j ; TSB = CTL(veille) − ATL(veille). Les 42 premiers
  jours d'historique sont marqués `warmup` (CTL sous-estimé : l'historique démarre à 0).
- **Découplage** : (EF₁ − EF₂)/EF₁ avec EF = puissance (ou vitesse) / FC par moitié ; uniquement ≥ 40 min.
- Dates en UTC.

## Limites connues

- Pas de zones de FC ni de CSS natation : à ajouter après les tests de calibration.
