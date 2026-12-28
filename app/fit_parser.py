"""Lecture des fichiers .FIT Garmin (une activité par message `session`)."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import fmean

import fitdecode

MIN_DECOUPLING_S = 40 * 60
MIN_NP_S = 20 * 60  # la puissance normalisée n'a pas de sens sur une séance très courte
NP_WINDOW_S = 30
NP_MAX_GAP_S = 10  # au-delà : pause, on ne comble pas
FROZEN_HR_S = 120  # heuristique : FC strictement identique pendant 2 min = suspecte
FROZEN_MAX_GAP_S = 30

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
    hr_frozen_s: int | None = None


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


def normalized_power(records: list[dict]) -> float | None:
    """NP : moyenne glissante 30 s de la puissance (1 Hz, zéros inclus), puissance 4, moyenne, racine 4e.
    Une pause (trou > NP_MAX_GAP_S) repart sur une nouvelle fenêtre."""
    segments: list[list[float]] = []
    prev_t = prev_p = None
    for r in records:
        t, p = r.get("timestamp"), _num(r.get("power"))
        if t is None or p is None:
            continue
        gap = None if prev_t is None else int((t - prev_t).total_seconds())
        if gap is None or gap > NP_MAX_GAP_S:
            segments.append([p])
        elif gap > 0:
            segments[-1].extend([prev_p] * (gap - 1) + [p])
        else:
            continue
        prev_t, prev_p = t, p
    if sum(len(s) for s in segments) < MIN_NP_S:
        return None
    fourth: list[float] = []
    for seg in segments:
        if len(seg) < NP_WINDOW_S:
            continue
        total = sum(seg[:NP_WINDOW_S])
        fourth.append((total / NP_WINDOW_S) ** 4)
        for i in range(NP_WINDOW_S, len(seg)):
            total += seg[i] - seg[i - NP_WINDOW_S]
            fourth.append((total / NP_WINDOW_S) ** 4)
    return round(fmean(fourth) ** 0.25, 1) if fourth else None


def frozen_hr(records: list[dict]) -> int | None:
    """Durée (s) du plus long plateau de FC strictement identique, si >= FROZEN_HR_S."""
    longest = 0
    start = prev_t = value = None
    for r in records:
        t, hr = r.get("timestamp"), _num(r.get("heart_rate"))
        if t is None or not hr:
            start = prev_t = value = None
            continue
        if value != hr or (t - prev_t).total_seconds() > FROZEN_MAX_GAP_S:
            start, value = t, hr
        prev_t = t
        longest = max(longest, int((t - start).total_seconds()))
    return longest if longest >= FROZEN_HR_S else None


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
        sport = SPORT_MAP.get(sport_raw, "other")
        norm = _num(s.get("normalized_power"))
        if norm is None and sport == "bike":
            norm = normalized_power(recs)
        out.append(
            ParsedActivity(
                file_hash=hashlib.sha256(file_bytes + f"#{i}".encode()).hexdigest(),
                start_time=start,
                sport=sport,
                sub_sport=sub,
                indoor=sub in INDOOR_SUB,
                duration_s=duration,
                distance_m=_num(s.get("total_distance")),
                ascent_m=_num(s.get("total_ascent")),
                avg_hr=_num(s.get("avg_heart_rate")),
                max_hr=_num(s.get("max_heart_rate")),
                avg_power=_num(s.get("avg_power")),
                norm_power=norm,
                decoupling_pct=dec,
                decoupling_basis=basis,
                hr_frozen_s=frozen_hr(recs),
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
