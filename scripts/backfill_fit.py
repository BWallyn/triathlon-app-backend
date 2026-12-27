"""Recalcule la puissance normalisée manquante et la FC figée sur les activités déjà synchronisées.

    python -m scripts.backfill_fit            # simulation : n'écrit rien
    python -m scripts.backfill_fit --apply    # écrit dans la base de DATABASE_URL

À lancer après le déploiement de la migration 0013. Seules les activités venues de la synchro Garmin
sont concernées (les imports manuels n'ont pas de fichier à retélécharger). La NP existante est conservée.
"""

from __future__ import annotations

import argparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_config
from app.db import get_engine
from app.fit_parser import parse_fit
from app.integrations.garmin import GarminClient
from app.integrations.garmin.errors import GarminError, GarminRateLimitError
from app.integrations.garmin.synchronizer import _extract_fit
from app.models import Activity


def apply_parsed(session: Session, parsed) -> list[str]:
    """Met à jour les activités correspondant aux séances d'un fichier. Renvoie les changements."""
    changes = []
    for p in parsed:
        start = p.start_time.replace(tzinfo=None)  # la base stocke de l'UTC naïf
        a = session.scalars(select(Activity).where(Activity.start_time == start, Activity.sport == p.sport)).first()
        if a is None:
            continue
        if a.norm_power is None and p.norm_power is not None:
            a.norm_power = p.norm_power
            changes.append(f"{start:%d/%m %H:%M} {a.sport} : NP {p.norm_power:.0f} W (moy. {a.avg_power or 0:.0f})")
        if a.hr_frozen_s != p.hr_frozen_s:
            a.hr_frozen_s = p.hr_frozen_s
            changes.append(f"{start:%d/%m %H:%M} {a.sport} : FC figée {p.hr_frozen_s} s")
    return changes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="écrit réellement en base")
    args = ap.parse_args()
    cfg = get_config()
    if not cfg.garmin_key:
        raise SystemExit("GARMIN_PERSONAL_API_KEY absente.")
    engine = get_engine()
    print("Base :", engine.url.render_as_string(hide_password=True))
    with Session(engine) as s, GarminClient(cfg.garmin_key, cfg.garmin_api_base_url) as client:
        ids = list(s.scalars(select(Activity.garmin_activity_id)
                             .where(Activity.garmin_activity_id.is_not(None))
                             .order_by(Activity.start_time)))
        for gid in ids:
            try:
                changes = apply_parsed(s, parse_fit(_extract_fit(client.download_activity(gid))))
            except GarminRateLimitError as e:
                print(f"Limite de débit Garmin, relancer plus tard : {e}")
                break
            except (GarminError, ValueError) as e:
                print(f"⚠ {gid} ignorée : {e}")
                continue
            for line in changes:
                print(line)
            if args.apply:
                s.commit()
            else:
                s.rollback()
    print(f"{len(ids)} activités Garmin." + ("" if args.apply else " SIMULATION : rien n'a été écrit."))


if __name__ == "__main__":
    main()
