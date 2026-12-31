from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import metrics
from app.models import Activity, AthleteSettings


def get_settings(session: Session) -> AthleteSettings:
    s = session.get(AthleteSettings, 1)
    if s is None:
        s = AthleteSettings(id=1)
        session.add(s)
        session.commit()
    return s


def missing_settings(s: AthleteSettings) -> dict[str, list[str]]:
    """Réglages manquants, par type de charge."""
    return {
        "hr": [k for k in ("hr_max", "hr_rest", "lthr", "trimp_b") if getattr(s, k) is None],
        "power": [k for k in ("ftp_w",) if getattr(s, k) is None],
    }


def activity_load(a: Activity, s: AthleteSettings) -> tuple[float | None, str]:
    """(charge, méthode). Méthode : tss_power | hr | missing."""
    power = a.norm_power or a.avg_power
    if a.sport == "bike" and power and s.ftp_w:
        return round(metrics.tss_power(a.duration_s, power, s.ftp_w), 1), "tss_power"
    if a.avg_hr and not missing_settings(s)["hr"]:
        hr_max = s.hr_max
        hr_rest = s.hr_rest
        lthr = s.lthr
        trimp_b = s.trimp_b
        if hr_max is None or hr_rest is None or lthr is None or trimp_b is None:
            return None, "missing"
        p = metrics.HrParams(hr_max, hr_rest, lthr, trimp_b)
        return round(metrics.hr_load(a.duration_s, a.avg_hr, p), 1), "hr"
    return None, "missing"


def daily_loads(session: Session) -> tuple[dict[date, float], int]:
    """Charge par jour (UTC) et nombre de séances sans charge calculable."""
    s = get_settings(session)
    loads: dict[date, float] = {}
    skipped = 0
    for a in session.scalars(select(Activity)):
        load, _ = activity_load(a, s)
        if load is None:
            skipped += 1
            continue
        d = a.start_time.date()
        loads[d] = loads.get(d, 0.0) + load
    return loads, skipped
