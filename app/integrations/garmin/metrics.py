"""Lecture des métriques quotidiennes Garmin (fonctions pures). Les calories ne sont jamais lues."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.integrations.garmin.errors import GarminApiError


def num(v: Any) -> float | int | None:
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def to_int(v: Any) -> int | None:
    n = num(v)
    return None if n is None else int(round(n))


def to_float(v: Any) -> float | None:
    n = num(v)
    return None if n is None else float(n)


def to_day(v: Any) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def rows_of(payload: Any, key: str | None, what: str) -> list[dict]:
    """Liste de lignes d'une réponse ; None = aucune donnée ; autre forme = erreur explicite."""
    if payload is None:
        return []
    if key and isinstance(payload, dict):
        payload = payload.get(key)
        if payload is None:
            return []
    if not isinstance(payload, list):
        raise GarminApiError(f"Format inattendu pour {what} : relancer scripts.garmin_probe.")
    return [r for r in payload if isinstance(r, dict)]


def _nonneg(v: Any) -> int | None:
    n = to_int(v)
    return n if n is not None and n >= 0 else None  # Garmin peut renvoyer une valeur négative = pas de donnée


def parse_hrv(payload: Any) -> dict[date, dict]:
    out = {}
    for r in rows_of(payload, "hrvSummaries", "HRV"):
        if (d := to_day(r.get("calendarDate"))) is None:
            continue
        status = r.get("status")
        out[d] = {
            "hrv_last_night": to_int(r.get("lastNightAvg")),
            "hrv_weekly_avg": to_int(r.get("weeklyAvg")),
            "hrv_5min_high": to_int(r.get("lastNight5MinHigh")),
            "hrv_status": str(status)[:24] if status else None,
        }
    return out


def parse_stress(payload: Any) -> dict[date, dict]:
    out = {}
    for r in rows_of(payload, None, "stress"):
        if (d := to_day(r.get("calendarDate"))) is None:
            continue
        v = r.get("values") if isinstance(r.get("values"), dict) else {}
        out[d] = {
            "stress_avg": _nonneg(v.get("overallStressLevel")),
            "stress_high": _nonneg(v.get("highStressDuration")),
            "stress_medium": _nonneg(v.get("mediumStressDuration")),
            "stress_low": _nonneg(v.get("lowStressDuration")),
            "stress_rest": _nonneg(v.get("restStressDuration")),
        }
    return out


def parse_steps(payload: Any) -> dict[date, dict]:
    out = {}
    for r in rows_of(payload, None, "pas"):
        if (d := to_day(r.get("calendarDate"))) is not None:
            out[d] = {"steps": _nonneg(r.get("totalSteps")), "step_goal": _nonneg(r.get("stepGoal"))}
    return out


def parse_body_battery(payload: Any) -> dict[date, dict]:
    out = {}
    for r in rows_of(payload, None, "Body Battery"):
        if (d := to_day(r.get("date"))) is not None:
            out[d] = {"bb_charged": to_int(r.get("charged")), "bb_drained": to_int(r.get("drained"))}
    return out


def parse_heart_rate(payload: Any) -> dict[date, dict]:
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise GarminApiError("Format inattendu pour la FC quotidienne : relancer scripts.garmin_probe.")
    if (d := to_day(payload.get("calendarDate"))) is None:
        return {}
    return {d: {"resting_hr": to_int(payload.get("restingHeartRate")),
                "min_hr": to_int(payload.get("minHeartRate")),
                "max_hr": to_int(payload.get("maxHeartRate"))}}


PARSERS = {"HRV": parse_hrv, "stress": parse_stress, "pas": parse_steps, "Body Battery": parse_body_battery}
