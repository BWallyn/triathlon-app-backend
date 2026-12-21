"""Sonde v2 : structure détaillée des données quotidiennes (aucune écriture en base).

    uv run scripts/garmin_probe.py [YYYY-MM-DD]
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

from app.config import get_config
from app.integrations.garmin import GarminClient
from app.integrations.garmin.errors import GarminError

OUT = Path("data/garmin_probe")


def describe(v, depth: int = 2) -> str:
    if isinstance(v, dict):
        if depth == 0:
            return "{…}"
        return "{" + ", ".join(f"{k}:{describe(x, depth - 1)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return f"list[{len(v)}]" + (f" de {describe(v[0], depth)}" if v else "")
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return f"int({len(str(abs(v)))} chiffres)" if abs(v) > 10**8 else "int"
    return type(v).__name__


def probe(name: str, fn):
    try:
        data = fn()
    except GarminError as e:
        print(f"✗ {name}: {e}")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    print(f"✓ {name}: {describe(data)}")


def main() -> None:
    cfg = get_config()
    if not cfg.garmin_key:
        raise SystemExit("GARMIN_PERSONAL_API_KEY absente de l'environnement / .env")
    day = sys.argv[1] if len(sys.argv) > 1 else (date.today() - timedelta(days=1)).isoformat()
    start = (date.fromisoformat(day) - timedelta(days=6)).isoformat()

    with GarminClient(cfg.garmin_key, cfg.garmin_api_base_url) as c:
        probe("sleep", lambda: c.get_daily_sleep(day))
        probe("hrv", lambda: c.get_daily_hrv(day))
        probe("heart_rate", lambda: c.get_daily_heart_rate(day))
        probe("body_battery", lambda: c.get_daily_body_battery(start, day))
        probe("stress", lambda: c.get_daily_stress(start, day))
        probe("steps", lambda: c.get_daily_steps(start, day))
        probe("hrv_summaries", lambda: c.get_daily_hrv_summaries(start, day))
        probe("sleep_summaries", lambda: c.get_daily_sleep_summaries(start, day))
        probe("daily_summaries", lambda: c.get_daily_summaries(start, day))


if __name__ == "__main__":
    main()
