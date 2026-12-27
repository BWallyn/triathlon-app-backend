"""Résumé texte à coller dans la conversation avec le coach.

Chaque ligne indique si la valeur est MESURÉE (issue du FIT / saisie) ou ESTIMÉE (calculée).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from statistics import fmean

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import metrics
from app.models import Activity, Wellness
from app.routers.activities import serialize
from app.services import daily_loads, get_settings, missing_settings

SPORT_FR = {"swim": "Natation", "bike": "Vélo", "run": "Course", "other": "Autre"}


def _hms(seconds: float) -> str:
    m = round(seconds / 60)
    return f"{m // 60}h{m % 60:02d}"


def _trend(rows: list[Wellness], field: str, today: date) -> str | None:
    recent = [getattr(w, field) for w in rows if today - timedelta(days=7) < w.day <= today and getattr(w, field) is not None]
    base = [getattr(w, field) for w in rows if today - timedelta(days=35) < w.day <= today - timedelta(days=7) and getattr(w, field) is not None]
    if not recent:
        return None
    txt = f"7 j : {fmean(recent):.1f} (n={len(recent)})"
    if len(base) >= 7:
        txt += f" | 28 j précédents : {fmean(base):.1f} (n={len(base)})"
    else:
        txt += f" | base insuffisante (n={len(base)} sur 28 j)"
    return txt


def coach_summary(session: Session, days: int = 14, end_date: date | None = None) -> str:
    today = end_date or date.today()
    s = get_settings(session)
    miss = missing_settings(s)
    start_day = today - timedelta(days=days - 1)  # `days` jours calendaires, bornes incluses
    since = datetime.combine(start_day, datetime.min.time())
    after = datetime.combine(today + timedelta(days=1), datetime.min.time())
    acts = list(session.scalars(
        select(Activity)
        .where(Activity.start_time >= since, Activity.start_time < after)
        .order_by(Activity.start_time)
    ))

    lines = [f"RÉSUMÉ COACH — {today.isoformat()} — fenêtre : {days} jours", ""]

    lines.append("## Séances (durée/distance/FC/puissance/découplage = mesurés ; charge = estimée)")
    if not acts:
        lines.append("Aucune séance importée sur la période.")
    for a in acts:
        d = serialize(a, s)
        parts = [
            f"{a.start_time:%a %d/%m}",
            SPORT_FR[a.sport] + (" (home trainer/indoor)" if a.indoor else ""),
            _hms(a.duration_s),
        ]
        if a.distance_m:
            parts.append(f"{a.distance_m / 1000:.1f} km")
        if a.avg_hr:
            parts.append(f"FC moy {a.avg_hr:.0f}" + (f"/max {a.max_hr:.0f}" if a.max_hr else ""))
        if a.avg_power:
            parts.append(f"P moy {a.avg_power:.0f} W" + (f" (NP {a.norm_power:.0f})" if a.norm_power else ""))
        if a.decoupling_pct is not None:
            parts.append(f"découplage {a.decoupling_pct:+.1f} % ({a.decoupling_basis})")
        if a.rpe:
            parts.append(f"RPE {a.rpe}/10")
        parts.append(f"charge ~{d['load']} ({d['load_method']})" if d["load"] is not None else "charge : non calculable")
        lines.append("- " + " | ".join(parts))
        if a.notes:
            lines.append(f"    note : {a.notes}")

    # La fenêtre ne filtre que la liste des séances : volume et charge partent de tout l'historique.
    weekly_source = session.scalars(select(Activity).where(Activity.start_time < after))
    weekly = metrics.weekly_volumes(
        [(x.start_time.date(), x.sport, x.duration_s, x.distance_m) for x in weekly_source],
        4,
        today,
    )
    lines += ["", "## Volume hebdo (mesuré, lundi→dimanche)"]
    for w in weekly:
        by = ", ".join(f"{SPORT_FR[k]} {_hms(v['seconds'])}" for k, v in w["sports"].items()) or "rien"
        lines.append(f"- Semaine du {w['week_start']} : {_hms(w['total_seconds'])} ({by})")

    lines += ["", "## Charge (ESTIMÉE)"]
    loads, skipped = daily_loads(session)
    loads = {day: load for day, load in loads.items() if day <= today}
    if loads:
        series = metrics.build_pmc(loads, min(loads), today)
        last = series[-1]
        lines.append(f"- CTL {last['ctl']} | ATL {last['atl']} | TSB {last['tsb']}")
        if last["warmup"]:
            lines.append(f"- ATTENTION : historique importé < {metrics.CTL_DAYS} jours depuis {min(loads)}, CTL sous-estimé.")
        if skipped:
            lines.append(f"- {skipped} séance(s) sans charge calculable (réglages manquants) : métriques incomplètes.")
    else:
        lines.append("- Non calculable (aucune charge disponible).")
    lines.append("- Méthodes : TSS puissance (home trainer, FTP) ; charge FC (TRIMP Banister sur FC moyenne, normalisée à la FC seuil) pour le reste. Les deux ne sont pas strictement comparables.")

    # Une nuit est datée du jour du réveil : pour un résumé arrêté à la veille, on inclut la nuit suivante.
    recovery_day = today if end_date is None else min(end_date + timedelta(days=1), date.today())
    wrows = list(session.scalars(select(Wellness).where(
        Wellness.day > recovery_day - timedelta(days=35), Wellness.day <= recovery_day
    )))
    lines += ["", f"## Récupération (Garmin ou saisie, jusqu'au {recovery_day.isoformat()})"]
    any_w = False
    for field, label in (("hrv_ms", "VFC (ms)"), ("resting_hr", "FC repos (bpm)"), ("sleep_hours", "Sommeil (h)"), ("body_battery", "Body Battery")):
        t = _trend(wrows, field, recovery_day)
        if t:
            any_w = True
            lines.append(f"- {label} — {t}")
    if not any_w:
        lines.append("- Aucune saisie sur les 7 derniers jours.")

    lines += ["", "## Données manquantes"]
    gaps = []
    if miss["hr"]:
        gaps.append("Réglages FC manquants : " + ", ".join(miss["hr"]))
    if miss["power"]:
        gaps.append("FTP home trainer manquante")
    lines += [f"- {g}" for g in gaps] or ["- Aucune donnée de réglage manquante."]
    return "\n".join(lines)
