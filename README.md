# Triathlon App Backend

API FastAPI de suivi d'entraînement triathlon : import de fichiers `.FIT` Garmin, charge
(CTL/ATL/TSB), volumes hebdo, saisie du matin (VFC, FC repos, sommeil), plan de course
(courses + phases) et **résumé texte pour le coach**.

## Démarrage

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # puis définir API_TOKEN
uvicorn app.main:app --reload
pytest
```

Docs interactives : http://localhost:8000/docs (authentification : bouton *Authorize*, jeton = `API_TOKEN`).

## Endpoints (tous sous `Authorization: Bearer <API_TOKEN>`, sauf `/health`)

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/activities/upload` | Import de un ou plusieurs `.fit` (dédoublonné par hash) |
| GET / PATCH / DELETE | `/activities`, `/activities/{id}` | Liste, RPE + notes, suppression |
| GET / PUT | `/settings` | FC max, FC repos, FC seuil, coefficient TRIMP, FTP |
| PUT / GET | `/wellness/{jour}`, `/wellness` | Saisie du matin |
| GET | `/metrics/pmc`, `/metrics/weekly` | CTL/ATL/TSB, volumes par discipline |
| GET / POST / PUT / DELETE | `/plan/races`, `/plan/races/{id}` | Courses du plan (nom, date, distance en texte libre, notes) |
| GET / POST / PUT / DELETE | `/plan/phases`, `/plan/phases/{id}` | Phases de préparation (nom, début, fin, notes) |
| GET | `/summary/coach` | Texte à coller dans la conversation avec le coach |
| GET / POST / DELETE | `/plan/workouts`, `/plan/workouts/{id}` | Séances prévues (jour, sport, titre libre) ; `GET` accepte `from_day` / `to_day` |

Le plan est vide au départ : rien n'est pré-rempli. `PUT` remplace tous les champs de l'élément.
Les tables `races` et `phases` sont créées au démarrage par `create_all` (aucune migration nécessaire
pour de nouvelles tables).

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

- Pas de migrations (`create_all`) : à ajouter avec Alembic dès que le schéma se stabilise.
- Pas de zones de FC ni de CSS natation : à ajouter après les tests de calibration.
- Pas de nom d'appareil Garmin stocké (le frontend affiche simplement « Garmin »).
