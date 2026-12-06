"""Lecture des fichiers .FIT Garmin (une activité par message `session`)."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import fmean

import fitdecode

MIN_DECOUPLING_S = 40 * 60

SPORT_MAP = {
    "running": "run",
    "cycling": "bike",
    "e_biking": "bike",
    "swimming": "swim",
}
INDOOR_SUB = {"indoor_cycling", "virtual_activity", "treadmill", "indoor_running", "spin"}


@dataclass
class ParsedActivity:
    file_hash: str
    start_time: datetime
    sport: str
    sub_sport: str | None
    indoor: bool
    duration_s: float
    distance_m: float | None
    ascent_m: float | None
    avg_hr: float | None
    max_hr: float | None
    avg_power: float | None
    norm_power: float | None
    decoupling_pct: float | None
    decoupling_basis: str | None


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def decoupling(records: list[dict], duration_s: float) -> tuple[float | None, str | None]:
    """Découplage = (EF1 − EF2) / EF1 × 100, EF = sortie moyenne / FC moyenne par moitié.

    Sortie = puissance si présente, sinon vitesse. Positif = dérive cardiaque. None si séance
    < 40 min ou données insuffisantes. Les échantillons à FC ou sortie nulle sont écartés.
    """
    if duration_s < MIN_DECOUPLING_S:
        return None, None
    for key, basis in (("power", "power"), ("enhanced_speed", "speed"), ("speed", "speed")):
        pts = [
            (r["timestamp"], r["heart_rate"], r[key])
            for r in records
            if _num(r.get("heart_rate")) and _num(r.get(key)) and r["heart_rate"] > 0 and r[key] > 0
            and r.get("timestamp")
        ]
        if len(pts) < 100:
            continue
        t0, t1 = pts[0][0], pts[-1][0]
        mid = t0 + (t1 - t0) / 2
        h1 = [p for p in pts if p[0] <= mid]
        h2 = [p for p in pts if p[0] > mid]
        if not h1 or not h2:
            continue
        ef1 = fmean(p[2] for p in h1) / fmean(p[1] for p in h1)
        ef2 = fmean(p[2] for p in h2) / fmean(p[1] for p in h2)
        return round((ef1 - ef2) / ef1 * 100, 2), basis
    return None, None


def summarize(file_bytes: bytes, frames: list[tuple[str, dict]]) -> list[ParsedActivity]:
    sessions = [f for n, f in frames if n == "session"]
    records = [f for n, f in frames if n == "record"]
    out = []
    for i, s in enumerate(sessions):
        start = s.get("start_time")
        if not isinstance(start, datetime):
            continue
        duration = _num(s.get("total_timer_time")) or _num(s.get("total_elapsed_time"))
        if not duration:
            continue
        end = start + timedelta(seconds=_num(s.get("total_elapsed_time")) or duration)
        recs = [r for r in records if isinstance(r.get("timestamp"), datetime) and start <= r["timestamp"] <= end]
        sport_raw = str(s.get("sport") or "")
        sub = s.get("sub_sport")
        sub = str(sub) if sub and str(sub) != "generic" else None
        dec, basis = decoupling(recs, duration)
        out.append(
            ParsedActivity(
                file_hash=hashlib.sha256(file_bytes + f"#{i}".encode()).hexdigest(),
                start_time=start,
                sport=SPORT_MAP.get(sport_raw, "other"),
                sub_sport=sub,
                indoor=sub in INDOOR_SUB,
                duration_s=duration,
                distance_m=_num(s.get("total_distance")),
                ascent_m=_num(s.get("total_ascent")),
                avg_hr=_num(s.get("avg_heart_rate")),
                max_hr=_num(s.get("max_heart_rate")),
                avg_power=_num(s.get("avg_power")),
                norm_power=_num(s.get("normalized_power")),
                decoupling_pct=dec,
                decoupling_basis=basis,
            )
        )
    return out


def parse_fit(file_bytes: bytes) -> list[ParsedActivity]:
    frames: list[tuple[str, dict]] = []
    with fitdecode.FitReader(io.BytesIO(file_bytes)) as reader:
        for frame in reader:
            if isinstance(frame, fitdecode.FitDataMessage) and frame.name in ("session", "record"):
                frames.append((frame.name, {f.name: f.value for f in frame.fields}))
    return summarize(file_bytes, frames)
