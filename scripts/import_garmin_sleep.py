"""Import ponctuel de l'historique depuis l'export CSV Garmin « Sleep » (4 semaines par fichier).

Usage (depuis la racine du dépôt backend, avec le .env habituel) :

    python -m scripts.import_garmin_sleep Sleep.csv [Sleep2.csv ...] [--dry-run] [--overwrite] [--with-hrv]

- Remplit `sleep_hours`, `resting_hr`, `body_battery` (et `hrv_ms` avec --with-hrv).
- Ne touche jamais aux champs subjectifs (motivation, courbatures, fatigue, stress...) ni aux notes.
- Par défaut, une valeur déjà saisie à la main n'est PAS écrasée (--overwrite pour forcer).
- Les exports se chevauchent sans risque : réimporter la même période est idempotent.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DURATION = re.compile(r"^\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*min)?\s*$")

# colonne du CSV -> (champ Wellness, min exclu/inclus géré plus bas)
BOUNDS = {  # mêmes bornes que WellnessIn (app/routers/wellness.py)
    "resting_hr": (25, 130, False),   # gt / lt
    "hrv_ms": (0, 400, False),
    "sleep_hours": (0, 16, True),     # ge / le
    "body_battery": (0, 100, True),
}


@dataclass
class Row:
    day: date
    sleep_hours: float | None
    resting_hr: float | None
    body_battery: float | None
    hrv_ms: float | None


def _num(v: str | None) -> float | None:
    v = (v or "").strip().replace(",", ".")
    if v in ("", "--"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _hours(v: str | None) -> float | None:
    m = DURATION.match(v or "")
    if not m or not (m.group(1) or m.group(2)):
        return None
    return round((int(m.group(1) or 0) * 60 + int(m.group(2) or 0)) / 60, 2)


def _ok(field: str, value: float | None) -> bool:
    if value is None:
        return False
    lo, hi, inclusive = BOUNDS[field]
    return lo <= value <= hi if inclusive else lo < value < hi


def parse_csv(path: Path) -> tuple[list[Row], list[str]]:
    """Lit un export Garmin. Renvoie (lignes valides, avertissements)."""
    warnings: list[str] = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        needed = ["Resting Heart Rate", "Body Battery", "HRV Status", "Duration"]
        missing = [c for c in needed if c not in cols]
        if missing:
            raise SystemExit(
                f"{path.name} : colonnes introuvables {missing} (export en anglais attendu). Trouvé : {cols}"
            )
        date_col = cols[0]  # « Sleep Score 4 Weeks » : le libellé de la 1re colonne varie
        rows: list[Row] = []
        for i, r in enumerate(reader, start=2):
            try:
                day = date.fromisoformat((r[date_col] or "").strip())
            except ValueError:
                warnings.append(f"{path.name}:{i} date illisible {r[date_col]!r}, ligne ignorée")
                continue
            vals = {
                "sleep_hours": _hours(r["Duration"]),
                "resting_hr": _num(r["Resting Heart Rate"]),
                "body_battery": _num(r["Body Battery"]),
                "hrv_ms": _num(r["HRV Status"]),
            }
            for k, v in list(vals.items()):
                if v is not None and not _ok(k, v):
                    warnings.append(f"{path.name}:{i} {k}={v} hors bornes, ignoré")
                    vals[k] = None
            rows.append(Row(day=day, **vals))
    return rows, warnings


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="n'écrit rien, affiche le bilan")
    ap.add_argument("--overwrite", action="store_true", help="écrase aussi les valeurs déjà saisies")
    ap.add_argument("--with-hrv", action="store_true", help="importe aussi la colonne « HRV Status » dans hrv_ms")
    args = ap.parse_args()

    by_day: dict[date, Row] = {}
    warnings: list[str] = []
    for p in args.files:  # en cas de doublon entre fichiers, le dernier fichier gagne
        rows, w = parse_csv(p)
        warnings += w
        by_day.update({r.day: r for r in rows})

    fields = ["sleep_hours", "resting_hr", "body_battery"] + (["hrv_ms"] if args.with_hrv else [])
    created = updated = kept = 0

    # Imports tardifs : le script peut être lancé sans que l'app ait tourné.
    from app.db import get_engine, init_db
    from app.models import Wellness
    from sqlalchemy.orm import Session

    init_db()
    with Session(get_engine()) as s:
        for day, r in sorted(by_day.items()):
            w = s.get(Wellness, day)
            is_new = w is None
            if is_new:
                w = Wellness(day=day)
            changed = False
            for k in fields:
                new, old = getattr(r, k), getattr(w, k)
                if new is None:
                    continue
                if old is not None and not args.overwrite:
                    kept += old != new
                    continue
                if old != new:
                    setattr(w, k, new)
                    changed = True
            if changed and not args.dry_run:
                s.add(w)
            created += is_new and changed
            updated += (not is_new) and changed
        if not args.dry_run:
            s.commit()

    span = f"{min(by_day)} → {max(by_day)}" if by_day else "aucune ligne"
    print(f"{len(by_day)} jours lus ({span}) | créés : {created} | complétés : {updated} "
          f"| valeurs saisies conservées et différentes du CSV : {kept}" + (" | DRY-RUN" if args.dry_run else ""))
    for w in warnings:
        print("  ⚠", w, file=sys.stderr)


if __name__ == "__main__":
    main()