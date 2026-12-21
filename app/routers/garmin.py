from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_config
from app.db import get_session
from app.integrations.garmin import GarminClient
from app.integrations.garmin.errors import GarminError
from app.integrations.garmin.synchronizer import SyncAlreadyRunning, is_running, run_sync
from app.models import SyncLog

router = APIRouter(prefix="/garmin", tags=["garmin"])
cron_router = APIRouter(prefix="/cron", tags=["cron"])  # protégé par CRON_SECRET (voir main.py)


def _iso(d):
    return d.isoformat() + "Z" if d else None


def _serialize(log: SyncLog | None) -> dict | None:
    if log is None:
        return None
    return {
        "id": log.id,
        "trigger": log.trigger,
        "status": log.status,
        "started_at": _iso(log.started_at),
        "finished_at": _iso(log.finished_at),
        "activities_added": log.activities_added,
        "activities_linked": log.activities_linked,
        "error": log.error,
        "sleep_days": log.sleep_days,
        "metric_days": log.metric_days,
    }


def _run(session: Session, trigger: str, days: int | None = None) -> dict:
    cfg = get_config()
    if not cfg.garmin_key:
        raise HTTPException(400, "GARMIN_PERSONAL_API_KEY absente.")
    try:
        with GarminClient(cfg.garmin_key, cfg.garmin_api_base_url) as client:
            log = run_sync(session, client, trigger=trigger, budget_s=cfg.garmin_sync_budget_s, days=days)
    except SyncAlreadyRunning:
        raise HTTPException(409, "Une synchronisation est déjà en cours.") from None
    return _serialize(log)


@router.get("/status")
def status(check: bool = False, session: Session = Depends(get_session)):
    """État local (dernière synchro, en cours ?). `?check=true` teste en plus la clé auprès de Garmin."""
    cfg = get_config()
    expiry = cfg.garmin_key_expiry
    out = {
        "configured": cfg.garmin_key is not None,
        "running": is_running(session),
        "last_sync": _serialize(session.scalars(select(SyncLog).order_by(SyncLog.id.desc())).first()),
        "key_expires_on": expiry.isoformat() if expiry else None,
        "key_days_left": (expiry - date.today()).days if expiry else None,
    }
    if check and cfg.garmin_key:
        try:
            with GarminClient(cfg.garmin_key, cfg.garmin_api_base_url) as client:
                client.get_user_profile_settings()
            out["authenticated"] = True
        except GarminError as e:
            out["authenticated"], out["detail"] = False, str(e)
    return out


@router.post("/sync")
def sync(days: int | None = Query(default=None, ge=1, le=365), session: Session = Depends(get_session)):
    """Synchro immédiate. `days` force la fenêtre (ex. rattrapage d'historique)."""
    return _run(session, "manual", days)


@cron_router.get("/garmin-sync")  # Vercel Cron appelle en GET
def cron_sync(session: Session = Depends(get_session)):
    return _run(session, "cron")
