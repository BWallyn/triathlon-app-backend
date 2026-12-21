"""Lecture des nuits Garmin (fonctions pures)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from app.integrations.garmin.metrics import num, rows_of, to_day, to_float, to_int


@dataclass(frozen=True)
class SleepRow:
    day: date
    garmin_sleep_id: int | None
    start_time: datetime | None
    end_time: datetime | None
    total_s: int
    deep_s: int | None
    light_s: int | None
    rem_s: int | None
    awake_s: int | None
    nap_s: int | None
    score: int | None
    awake_count: int | None
    avg_hr: float | None
    avg_spo2: float | None
    avg_respiration: float | None
    avg_stress: float | None
    scores: dict | None


def sleep_hours(total_s: int) -> float:
    return round(total_s / 3600, 2)


def _ms(v: Any) -> datetime | None:
    n = num(v)
    if n is None or n <= 0:
        return None
    return datetime.fromtimestamp(n / 1000, UTC).replace(tzinfo=None)  # ms epoch -> UTC naïf


def _score(scores: Any) -> int | None:
    overall = scores.get("overall") if isinstance(scores, dict) else None
    return to_int(overall.get("value")) if isinstance(overall, dict) else None


def parse_sleep_list(payload: Any) -> list[SleepRow]:
    out = []
    for r in rows_of(payload, None, "sommeil"):
        day, total = to_day(r.get("calendarDate")), to_int(r.get("sleepTimeSeconds"))
        if day is None or not total:
            continue  # pas de nuit mesurée ce jour-là
        scores = r.get("sleepScores") if isinstance(r.get("sleepScores"), dict) else None
        out.append(SleepRow(
            day=day, garmin_sleep_id=to_int(r.get("id")),
            start_time=_ms(r.get("sleepStartTimestampGMT")), end_time=_ms(r.get("sleepEndTimestampGMT")),
            total_s=total, deep_s=to_int(r.get("deepSleepSeconds")), light_s=to_int(r.get("lightSleepSeconds")),
            rem_s=to_int(r.get("remSleepSeconds")), awake_s=to_int(r.get("awakeSleepSeconds")),
            nap_s=to_int(r.get("napTimeSeconds")), score=_score(scores), awake_count=to_int(r.get("awakeCount")),
            avg_hr=to_float(r.get("avgHeartRate")), avg_spo2=to_float(r.get("averageSpO2Value")),
            avg_respiration=to_float(r.get("averageRespirationValue")), avg_stress=to_float(r.get("avgSleepStress")),
            scores=scores,
        ))
    return out
