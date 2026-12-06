from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import metrics
from app.db import get_session
from app.models import Activity
from app.services import daily_loads, get_settings, missing_settings

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/pmc")
def pmc(days: int = 120, session: Session = Depends(get_session)):
    loads, skipped = daily_loads(session)
    s = get_settings(session)
    if not loads:
        return {"series": [], "skipped_activities": skipped, "missing": missing_settings(s)}
    start, end = min(loads), date.today()
    series = metrics.build_pmc(loads, start, end)
    return {
        "series": series[-min(days, len(series)) :],
        "history_start": start.isoformat(),
        "skipped_activities": skipped,
        "missing": missing_settings(s),
    }


@router.get("/weekly")
def weekly(weeks: int = 12, session: Session = Depends(get_session)):
    weeks = max(1, min(weeks, 52))
    rows = [
        (a.start_time.date(), a.sport, a.duration_s, a.distance_m)
        for a in session.scalars(select(Activity))
    ]
    return metrics.weekly_volumes(rows, weeks, date.today())
