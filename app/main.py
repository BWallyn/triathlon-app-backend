import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import require_cron_secret, require_token
from app.config import get_config
from app.db import init_db
from app.routers import (
    activities,
    garmin,
    metrics,
    nutrition_batch,
    nutrition_foods,
    performance_tests,
    plan,
    readiness,
    settings,
    summary,
    training_zones,
    wellness,
    withings,
    workout_matches,
)
from app.routers.nutrition import nutrition_meals


@asynccontextmanager
async def lifespan(_: FastAPI):
    if os.getenv("VERCEL_ENV") != "preview":  # une preview ne migre jamais la base
        init_db()
    yield


app = FastAPI(title="Tri Coach API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_config().cors_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


for r in (
    activities,
    garmin,
    metrics,
    performance_tests,
    plan,
    readiness,
    settings,
    summary,
    training_zones,
    wellness,
    withings,
    nutrition_foods,
    nutrition_batch,
    nutrition_meals,
    workout_matches
):
    app.include_router(r.router, dependencies=[Depends(require_token)])
app.include_router(garmin.cron_router, dependencies=[Depends(require_cron_secret)])
app.include_router(withings.cron_router, dependencies=[Depends(require_cron_secret)])
app.include_router(withings.public_router)
