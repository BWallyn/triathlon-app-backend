"""Score de readiness (v1). Fonctions pures, sans accès base (comme app/metrics.py).

Chaque composante est un z-score PAR RAPPORT À TOI-MÊME (0 = ton état habituel). Le score est une
ESTIMATION heuristique : aucun score composite n'est validé dans la littérature, les poids sont un choix
de conception à ajuster sur tes données.

- hrv  : ln de la moyenne glissante 7 j de Garmin (`hrv_avg7_ms`) vs base des 60 jours précédents.
         Ce n'est PAS la VFC de la nuit : Garmin l'exporte déjà lissée, on ne la lisse pas une 2e fois.
- rhr  : FC repos, 0,7 × moyenne 7 j + 0,3 × valeur du jour, z inversé (FC haute = négatif).
- sleep: durée vs TA médiane des 60 jours précédents (0,5 × dernière nuit + 0,5 × moyenne 3 nuits).
- subj : index de Hooper étendu (motivation, courbatures, qualité de sommeil, fatigue, stress), neutre = 3.
- load : ACWR par moyennes exponentielles (ATL/CTL), malus au-dessus de 1, bonus plafonné en dessous.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import date, timedelta
from statistics import fmean, median, pstdev

WEIGHTS = {"hrv": 0.30, "subj": 0.30, "sleep": 0.15, "rhr": 0.10, "load": 0.15}
SUBJ_SIGNS = {"motivation": +1, "soreness": -1, "sleep_quality": +1, "fatigue": -1, "stress": -1}
BASE_DAYS = 60
MIN_BASELINE = 20  # jours de base minimum, sinon composante non calculable

Wellness = Mapping[date, Mapping[str, float | int | None]]


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _days(today: date, a: int, b: int) -> list[date]:
    """today-a, today-a-1, ..., today-(b-1) : du plus récent au plus ancien."""
    return [today - timedelta(days=i) for i in range(a, b)]


def _vals(by_day: Mapping[date, float], today: date, a: int, b: int, f=float) -> list[float]:
    return [f(by_day[d]) for d in _days(today, a, b) if d in by_day]


def _column(rows: Wellness, key: str) -> dict[date, float]:
    return {d: r[key] for d, r in rows.items() if r.get(key) is not None}


def z_level(by_day: Mapping[date, float], today: date, *, sign: int, log: bool, sd_floor: float,
            max_stale: int = 1) -> float | None:
    """z de la dernière valeur (au plus `max_stale` jour(s) de retard) vs la base [J-7, J-67)."""
    f = math.log if log else float
    fresh = [d for d in _days(today, 0, max_stale + 1) if d in by_day]
    base = _vals(by_day, today, 7, 7 + BASE_DAYS, f)
    if not fresh or len(base) < MIN_BASELINE:
        return None
    mu, sd = fmean(base), max(pstdev(base), sd_floor)
    return sign * _clip((f(by_day[fresh[0]]) - mu) / sd, -3, 3)


def z_recent(by_day: Mapping[date, float], today: date, *, sign: int, log: bool, sd_floor: float) -> float | None:
    """0,7 × z(moyenne 7 j) + 0,3 × z(valeur du jour), base = [J-7, J-67). Il faut ≥ 3 valeurs sur 7 j."""
    f = math.log if log else float
    last7 = _vals(by_day, today, 0, 7, f)
    base = _vals(by_day, today, 7, 7 + BASE_DAYS, f)
    if len(last7) < 3 or len(base) < MIN_BASELINE:
        return None
    mu, sd = fmean(base), max(pstdev(base), sd_floor)
    z7 = (fmean(last7) - mu) / sd
    z1 = (f(by_day[today]) - mu) / sd if today in by_day else z7
    return sign * _clip(0.7 * z7 + 0.3 * z1, -3, 3)


def z_sleep(hours: Mapping[date, float], today: date) -> float | None:
    """Durée vs ta médiane des 60 jours précédant les 3 dernières nuits. Nuit du jour obligatoire."""
    if today not in hours:
        return None
    base = _vals(hours, today, 3, 3 + BASE_DAYS)
    if len(base) < MIN_BASELINE:
        return None
    h = 0.5 * hours[today] + 0.5 * fmean(_vals(hours, today, 0, 3))
    return _clip((h - median(base)) / max(pstdev(base), 0.75), -2, 1)


def z_subjective(rows: Wellness, today: date) -> float | None:
    """Moyenne 3 j de chaque item 1-5 (neutre = 3, écart-type supposé 1,25), au moins 2 items."""
    zs = []
    for key, sign in SUBJ_SIGNS.items():
        vals = [rows[d][key] for d in _days(today, 0, 3) if d in rows and rows[d].get(key) is not None]
        if vals:
            zs.append(sign * (fmean(vals) - 3) / 1.25)
    return _clip(fmean(zs), -3, 3) if len(zs) >= 2 else None


def z_load(acwr: float | None) -> float | None:
    return None if acwr is None else _clip(-(acwr - 1.0) / 0.25, -2, 1)


def zone(score: int) -> str:
    return "key" if score >= 65 else "maintain" if score >= 40 else "easy"


def readiness(wellness: Wellness, acwr: float | None, today: date) -> dict:
    hrv = _column(wellness, "hrv_avg7_ms")
    comps = {
        "hrv": z_level(hrv, today, sign=+1, log=True, sd_floor=0.03),
        "rhr": z_recent(_column(wellness, "resting_hr"), today, sign=-1, log=False, sd_floor=1.5),
        "sleep": z_sleep(_column(wellness, "sleep_hours"), today),
        "subj": z_subjective(wellness, today),
        "load": z_load(acwr),
    }
    out = {
        "day": today.isoformat(),
        "components": {k: None if v is None else round(v, 2) for k, v in comps.items()},
        "hrv_baseline_days": len(_vals(hrv, today, 7, 7 + BASE_DAYS)),
        "flags": [],
    }
    avail = {k: v for k, v in comps.items() if v is not None}
    if len(avail) < 3 or "hrv" not in avail:
        return {**out, "score": None, "zone": None, "status": "insufficient"}

    z = sum(WEIGHTS[k] * v for k, v in avail.items()) / sum(WEIGHTS[k] for k in avail)
    score = _clip(50 + 20 * z, 0, 100)
    flags = out["flags"]
    if comps["hrv"] is not None and comps["rhr"] is not None and comps["hrv"] < -1 and comps["rhr"] < -1:
        score = min(score, 40)
        flags.append("autonomic_conflict")  # VFC basse ET FC repos haute : deux signaux concordent
    w = wellness.get(today, {})
    if (w.get("soreness") or 0) >= 4:
        flags.append("high_soreness")
    if w.get("sleep_hours") is not None and w["sleep_hours"] < 4:
        score = min(score, 60)
        flags.append("short_night")
    last3 = _vals(_column(wellness, "sleep_hours"), today, 0, 3)
    if len(last3) == 3 and fmean(last3) < 7:
        flags.append("low_sleep_3d")  # information seulement, sans effet sur le score
    return {**out, "score": round(score), "zone": zone(round(score)), "status": "ok"}