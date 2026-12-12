"""Calculs de charge. Fonctions pures, sans accès base.

Toute valeur issue d'ici est une ESTIMATION (jamais une mesure directe) :
- TSS puissance : home trainer avec capteur, nécessite la FTP.
- Charge FC (TRIMP de Banister normalisé) : s'appuie sur la FC MOYENNE de la séance, donc
  sous-estime les séances très variables (fractionné). Normalisée pour que 60 min à la FC
  seuil = 100, afin d'être comparable au TSS (comparaison approximative, pas équivalence).
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

CTL_DAYS = 42
ATL_DAYS = 7


@dataclass(frozen=True)
class HrParams:
    hr_max: float
    hr_rest: float
    lthr: float
    b: float  # coefficient de Banister (valeur de la littérature selon le sexe, saisie par l'athlète)


def banister_trimp(duration_min: float, avg_hr: float, hr_rest: float, hr_max: float, b: float) -> float:
    hrr = (avg_hr - hr_rest) / (hr_max - hr_rest)
    hrr = min(max(hrr, 0.0), 1.0)
    return duration_min * hrr * 0.64 * math.exp(b * hrr)


def hr_load(duration_s: float, avg_hr: float, p: HrParams) -> float:
    """Charge FC normalisée : 60 min à la FC seuil = 100."""
    ref = banister_trimp(60, p.lthr, p.hr_rest, p.hr_max, p.b)
    return banister_trimp(duration_s / 60, avg_hr, p.hr_rest, p.hr_max, p.b) / ref * 100


def tss_power(duration_s: float, power_w: float, ftp_w: float) -> float:
    """TSS = durée(h) × IF² × 100, avec IF = P / FTP (P = puissance normalisée si disponible)."""
    intensity = power_w / ftp_w
    return duration_s / 3600 * intensity**2 * 100


def build_pmc(
    daily_loads: dict[date, float], start: date, end: date
) -> list[dict]:
    """CTL / ATL / TSB quotidiens (moyennes exponentielles, jours sans séance = charge 0).

    TSB du jour = CTL(veille) − ATL(veille). Les CTL_DAYS premiers jours sont marqués `warmup`
    car le CTL démarre à 0 faute d'historique : il est sous-estimé tant que cette période court.
    """
    k_ctl = 1 - math.exp(-1 / CTL_DAYS)
    k_atl = 1 - math.exp(-1 / ATL_DAYS)
    ctl = atl = 0.0
    out = []
    day = start
    i = 0
    while day <= end:
        load = daily_loads.get(day, 0.0)
        tsb = ctl - atl
        ctl += (load - ctl) * k_ctl
        atl += (load - atl) * k_atl
        out.append(
            {
                "day": day.isoformat(),
                "load": round(load, 1),
                "ctl": round(ctl, 1),
                "atl": round(atl, 1),
                "tsb": round(tsb, 1),
                "warmup": i < CTL_DAYS,
            }
        )
        day += timedelta(days=1)
        i += 1
    return out


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def weekly_volumes(
    rows: Sequence[tuple[date, str, float | int, float | int | None]],
    weeks: int,
    today: date,
) -> list[dict]:
    """rows = (jour, sport, durée_s, distance_m). Renvoie `weeks` semaines (lundi→dimanche)."""
    first = week_start(today) - timedelta(weeks=weeks - 1)
    agg: dict[date, dict[str, dict[str, float]]] = defaultdict(
        lambda: defaultdict(lambda: {"seconds": 0.0, "meters": 0.0})
    )
    for day, sport, secs, meters in rows:
        ws = week_start(day)
        if ws < first:
            continue
        agg[ws][sport]["seconds"] += secs
        agg[ws][sport]["meters"] += meters or 0.0
    out = []
    for i in range(weeks):
        ws = first + timedelta(weeks=i)
        sports = {s: {k: round(v, 1) for k, v in d.items()} for s, d in agg.get(ws, {}).items()}
        out.append(
            {
                "week_start": ws.isoformat(),
                "sports": sports,
                "total_seconds": round(sum(d["seconds"] for d in sports.values()), 1),
            }
        )
    return out
