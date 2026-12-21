"""Sonde manuelle de la Personal API Garmin (aucune écriture en base).

    python -m scripts.garmin_probe [YYYY-MM-DD]
"""

from __future__ import annotations

import io
import json
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

from app.config import get_config
from app.integrations.garmin import GarminClient
from app.integrations.garmin.errors import GarminError

OUT = Path("data/garmin_probe")


def describe(v) -> str:
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}:{type(x).__name__}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return f"list[{len(v)}]" + (f" de {describe(v[0])}" if v else "")
    return type(v).__name__


def probe(name: str, fn):
    try:
        data = fn()
    except GarminError as e:
        print(f"✗ {name}: {e}")
        return None
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    print(f"✓ {name}: {describe(data)}")
    return data


def main() -> None:
    cfg = get_config()
    if not cfg.garmin_key:
        raise SystemExit("GARMIN_PERSONAL_API_KEY absente de l'environnement / .env")
    day = sys.argv[1] if len(sys.argv) > 1 else (date.today() - timedelta(days=1)).isoformat()
    since = (date.today() - timedelta(days=30)).isoformat()

    with GarminClient(cfg.garmin_key, cfg.garmin_api_base_url) as c:
        probe("profile_settings", c.get_user_profile_settings)
        acts = probe("activities", lambda: c.search_activities(limit=5, start_date=since, end_date=date.today()))
        probe("sleep", lambda: c.get_daily_sleep(day))
        probe("hrv", lambda: c.get_daily_hrv(day))

        first = acts[0] if isinstance(acts, list) and acts else None
        act_id = first.get("activityId") if isinstance(first, dict) else None
        if act_id is None:
            print("• Pas d'activityId trouvé : téléchargement non testé (regarde data/garmin_probe/activities.json).")
            return
        try:
            blob = c.download_activity(act_id)
            names = [f"{i.filename} ({i.file_size} o)" for i in zipfile.ZipFile(io.BytesIO(blob)).infolist()]
            print(f"✓ download: ZIP de {len(blob)} o contenant {names}")
        except (GarminError, zipfile.BadZipFile) as e:
            print(f"✗ download: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
