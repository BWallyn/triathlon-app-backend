from datetime import date, timedelta
from statistics import fmean

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import metrics
from app.db import get_session
from app.models import Wellness
from app.readiness import BASE_DAYS, readiness
from app.services import daily_loads

router = APIRouter(prefix="/readiness", tags=["readiness"])

FIELDS = (
    "resting_hr", "hrv_ms", "hrv_avg7_ms", "sleep_hours", "motivation",
    "soreness", "sleep_quality", "fatigue", "stress"
)


@router.get("")
def get_readiness(days: int = 1, session: Session = Depends(get_session)):
    """Score du jour et, avec `days` > 1, les `days` derniers jours (pour regarder la tendance / calibrer)."""
    days = max(1, min(days, 90))
    today = date.today()
    since = today - timedelta(days=days + BASE_DAYS + 13)
    rows = session.scalars(select(Wellness).where(Wellness.day >= since))
    wellness = {w.day: {k: getattr(w, k) for k in FIELDS} for w in rows}

    # ACWR = ATL/CTL (moyennes exponentielles). Non calculable tant que l'historique de charge est < 42 j
    # (CTL sous-estimé) : rien n'est supposé, la composante charge est alors retirée.
    loads, _ = daily_loads(session)
    pmc = {p["day"]: p for p in metrics.build_pmc(loads, min(loads), today)} if loads else {}

    # VFC nocturne -> moyenne glissante 7 j (≥ 4 valeurs), sauf si Garmin l'a déjà fournie
    for d, w in wellness.items():
        if w["hrv_avg7_ms"] is None:
            win = [
                wellness[x]["hrv_ms"]
                for x in (d - timedelta(days=j) for j in range(7))
                if x in wellness and wellness[x]["hrv_ms"] is not None
            ]
            w["hrv_avg7_ms"] = fmean(win) if len(win) >= 4 else None

    def acwr(d: date) -> float | None:
        p = pmc.get(d.isoformat())
        return None if p is None or p["warmup"] or p["ctl"] <= 0 else p["atl"] / p["ctl"]

    series = [readiness(wellness, acwr(d), d) for d in (today - timedelta(days=i) for i in range(days - 1, -1, -1))]
    return {"today": series[-1], "series": series}
