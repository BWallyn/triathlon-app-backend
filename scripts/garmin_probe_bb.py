"""Sonde Body Battery : structure et écart au réveil seulement."""

from __future__ import annotations

import sys
from datetime import date, timedelta

from app.config import get_config
from app.integrations.garmin import GarminClient


def describe(v, depth: int = 1) -> str:
    if isinstance(v, dict):
        if depth == 0:
            return "{…}"
        return "{" + ", ".join(f"{k}:{describe(x, depth - 1)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return f"list[{len(v)}]"
    return type(v).__name__


def main() -> None:
    cfg = get_config()
    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today() - timedelta(days=1)
    start = day - timedelta(days=6)
    with GarminClient(cfg.garmin_key, cfg.garmin_api_base_url) as c:
        bb = c.get_daily_body_battery(start, day)
        desc = bb[0].get("bodyBatteryValueDescriptorDTOList", [])
        print("descripteurs :", [(d.get("bodyBatteryValueDescriptorIndex"), d.get("bodyBatteryValueDescriptorKey")) for d in desc])
        print("points par jour :", [(r.get("date"), len(r.get("bodyBatteryValuesArray") or [])) for r in bb])

        ds = c.get_daily_summaries(start, day)
        first = (ds.get("data") or [{}])[0]
        for k in ("bodyBattery", "heartRate", "stress", "movement"):
            print(f"daily_summaries.{k} :", describe(first.get(k)))

        end_ms = c.get_daily_sleep(day).get("sleepEndTimestampGMT")
        row = next((r for r in bb if r.get("date") == day.isoformat()), None)
        pts = (row or {}).get("bodyBatteryValuesArray") or []
        if end_ms and pts:
            gaps = sorted(abs(p[0] - end_ms) / 60000 for p in pts)
            print(f"écart minimal entre la fin de sommeil et un point : {gaps[0]:.0f} min")
        else:
            print("écart au réveil non calculable (pas de fin de sommeil ou pas de points)")


if __name__ == "__main__":
    main()
