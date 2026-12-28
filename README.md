# Triathlon App Backend

FastAPI application for triathlon training tracking. It centralizes workouts, training load,
recovery, race planning, weight, nutrition, and coach-facing summaries.

## Features

- Import Garmin `.FIT` files with deduplication by file hash.
- Synchronize Garmin activities, sleep data, and daily metrics.
- Connect to Withings using OAuth2 and track weight and body composition.
- Calculate training load with CTL/ATL/TSB, weekly volumes, and readiness.
- Record daily Garmin or manual data: HRV, resting HR, sleep, Body Battery, and subjective scores.
- Manage race plans: races, phases, the main race, and planned workouts.
- Manage foods, recipes, meal planning, and batch cooking.
- Generate a coach summary covering 7 days, workouts, load, recovery, weight, and plans.

## Getting Started

```bash
uv sync --all-groups
cp .env .env.local  # optional: the project also loads variables from .env
uv run uvicorn app.main:app --reload
uv run pytest
```

A standard Python setup is also supported:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
pytest
```

Interactive documentation: <http://localhost:8000/docs>

Swagger authentication: click **Authorize** and enter the `API_TOKEN` value.

## Configuration

Main environment variables:

| Variable | Usage |
|---|---|
| `API_TOKEN` | Bearer token required by the API, except for `/health` and the Withings callback |
| `DATABASE_URL` | Local SQLite database by default or PostgreSQL/Neon in production |
| `CORS_ORIGINS` | Allowed origins, separated by commas |
| `GARMIN_PERSONAL_API_KEY` | Garmin Personal API key |
| `GARMIN_API_BASE_URL` | Optional Garmin API base URL |
| `GARMIN_KEY_EXPIRY_ON` | Optional Garmin key expiry date |
| `GARMIN_SYNC_BUDGET_S` | Maximum time budget for each Garmin synchronization |
| `WITHINGS_CLIENT_ID` | Withings OAuth2 client ID |
| `WITHINGS_CLIENT_SECRET` | Withings OAuth2 client secret |
| `WITHINGS_REDIRECT_URI` | Public URL for `/withings/callback` |
| `WITHINGS_TOKEN_KEY` | Fernet key used to encrypt Withings tokens |
| `CRON_SECRET` | Bearer secret for `/cron/*` routes |

The database schema is managed with Alembic. Outside Vercel preview deployments,
`init_db()` automatically applies migrations through `head` at startup.

```bash
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "description"
```

## Endpoints

All endpoints below require `Authorization: Bearer <API_TOKEN>`, unless stated otherwise.

| Route | Methods | Purpose |
|---|---|---|
| `/health` | GET | Public application health check |
| `/activities/upload` | POST | Import one or more FIT files |
| `/activities`, `/activities/{id}` | GET, PATCH, DELETE | List activities, update RPE/notes, or delete |
| `/settings` | GET, PUT | Max/resting/threshold HR, TRIMP coefficient, and FTP |
| `/wellness/{day}`, `/wellness` | PUT, GET | Record morning wellness data and view history |
| `/readiness` | GET | Today's readiness score and recent trend |
| `/metrics/pmc` | GET | CTL/ATL/TSB and missing configuration data |
| `/metrics/weekly` | GET | Weekly training volume by discipline |
| `/plan/races`, `/plan/races/{id}` | GET, POST, PUT, DELETE | Race plan entries |
| `/plan/races/{id}/main` | POST | Set a race as the main race |
| `/plan/phases`, `/plan/phases/{id}` | GET, POST, PUT, DELETE | Training phases |
| `/plan/workouts`, `/plan/workouts/{id}` | GET, POST, DELETE | Planned workouts |
| `/garmin/status` | GET | Garmin configuration, sync status, and latest result |
| `/garmin/sync` | POST | Start an immediate Garmin synchronization |
| `/cron/garmin-sync` | GET | Scheduled Garmin synchronization protected by `CRON_SECRET` |
| `/withings/authorize-url` | GET | Generate a Withings OAuth2 connection URL |
| `/withings/callback` | HEAD, GET | Public Withings OAuth2 callback |
| `/withings/status` | GET | Withings connection status |
| `/withings/sync`, `/withings/measures` | POST, GET | Synchronize and retrieve body measurements |
| `/cron/withings-sync` | GET | Scheduled Withings synchronization |
| `/nutrition/foods` | GET, POST | Search and create foods |
| `/nutrition/foods/{id}` | GET, PATCH, DELETE | Retrieve, update, or archive a food |
| `/nutrition/recipes` | GET, POST | Recipes and ingredients |
| `/nutrition/meals` | GET, POST | Planned meals for a date range |
| `/nutrition/meals/{id}` | PATCH, DELETE | Mark a meal eaten or delete it |
| `/nutrition/batches` | GET, POST | Batch-cooking preparations |
| `/nutrition/batches/{id}/consume` | POST | Consume a preparation with stock validation |
| `/summary/coach` | GET | Text summary of the available data |

Planning dates use UTC. Date ranges use `from_day` and `to_day` parameters in
`YYYY-MM-DD` format.

## Latest Developments

- Garmin synchronization now imports activities, sleep, and daily metrics and records sync status and results.
- Withings connection now supports OAuth2, encrypted tokens, measurement synchronization, and weight data in summaries.
- Nutrition now includes CIQUAL imports, food search, recipes, meal planning, and batch-cooking stock management.
- Readiness now includes an HRV trend, morning subjective scores, and an ACWR training-load component.
- Coach summaries now include a configurable 7-day view, daily data, weight, plans, planned workouts, and missing data.
- FIT quality checks detect frozen heart-rate readings and estimate normalized power for measured workouts.
- Power-based TSS now uses normalized power when available.
- Alembic migrations now update the database schema automatically at startup.

## Calculation Choices

Every load result is an estimate and is identified as such.

- **No implicit defaults**: if max HR, resting HR, threshold HR, the Banister coefficient,
  or FTP is missing, the affected load is reported as not calculable.
- **Indoor cycling with power**: TSS = duration(hours) × (normalized power/FTP)^2 × 100,
  or average power if normalized power is unavailable.
- **Running, swimming, and outdoor cycling without power**: Banister TRIMP is calculated
  from average heart rate and normalized so 60 minutes at threshold HR equals 100.
  This method underestimates highly variable sessions. The athlete chooses `trimp_b`.
- **CTL/ATL**: 42-day and 7-day exponential moving averages; TSB = previous-day CTL
  minus previous-day ATL. The first 42 historical days are marked `warmup` because
  the history starts from zero.
- **Decoupling**: (EF1 - EF2)/EF1, where EF is power or speed divided by heart rate
  for each half. The calculation requires at least 40 minutes.
- **Suspicious HRV/HR**: HR readings that remain nearly unchanged for a significant
  period are flagged in the activity and coach summary because they may invalidate
  load and decoupling calculations.

## Known Limitations

- Heart-rate zones and swimming CSS are not yet configurable.
- TRIMP load is only approximately comparable with power-based TSS.
- Swimming heart rate depends on the sensor and should be validated by the athlete.
- Monthly views in the client aggregate available data but do not have a dedicated API endpoint.
