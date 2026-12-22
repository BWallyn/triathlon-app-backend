"""Client minimal de l'API publique Withings (OAuth2 + getmeas)."""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests

AUTH_URL = "https://account.withings.com/oauth2_user/authorize2"
API = "https://wbsapi.withings.net"
# types getmeas : poids, masse maigre, % gras, masse grasse, muscle, hydratation, os
MEAS_TYPES = {
    1: "weight_kg",
    5: "fat_free_mass_kg",
    6: "fat_ratio_pct",
    8: "fat_mass_kg",
    76: "muscle_mass_kg",
    77: "hydration_kg",
    88: "bone_mass_kg",
}


class WithingsError(Exception):
    """Les messages ne contiennent jamais de secret ni de token."""


def authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    query = {"response_type": "code", "client_id": client_id, "scope": "user.metrics",
             "redirect_uri": redirect_uri, "state": state}
    return f"{AUTH_URL}?{urlencode(query)}"


def _post(path: str, data: dict, token: str | None = None) -> dict:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        resp = requests.post(API + path, data=data, headers=headers, timeout=20)
        resp.raise_for_status()
        payload = resp.json()
    except (requests.RequestException, ValueError) as e:
        raise WithingsError(f"Appel Withings impossible ({type(e).__name__}).") from None
    if payload.get("status") != 0:
        raise WithingsError(f"Withings a répondu status={payload.get('status')}.")
    return payload.get("body") or {}


def request_token(client_id: str, client_secret: str, **grant) -> dict:
    return _post("/v2/oauth2", {"action": "requesttoken", "client_id": client_id,
                                "client_secret": client_secret, **grant})


def decode_groups(groups: list[dict], tz: str) -> list[dict]:
    """value × 10^unit. Les pesées ambiguës (attrib=1 : autre personne possible) sont écartées."""
    out = []
    for g in groups:
        if g.get("attrib") == 1:
            continue
        values = {MEAS_TYPES[m["type"]]: round(m["value"] * 10 ** m["unit"], 2)
                  for m in g.get("measures", []) if m.get("type") in MEAS_TYPES}
        if "weight_kg" not in values:
            continue
        at = datetime.fromtimestamp(g["date"], UTC).astimezone(ZoneInfo(tz))
        out.append({"id": g["grpid"], "measured_at": at.isoformat(), **values})
    return sorted(out, key=lambda r: r["measured_at"])


def get_measures(token: str, **window: int) -> list[dict]:
    """window : startdate=… (historique) ou lastupdate=… (incrémental)."""
    groups, offset, tz = [], None, "Europe/Paris"
    while True:
        data = {"action": "getmeas", "category": 1, **window,
                "meastypes": ",".join(map(str, MEAS_TYPES))}
        if offset is not None:
            data["offset"] = offset
        body = _post("/measure", data, token)
        groups += body.get("measuregrps", [])
        tz = body.get("timezone") or tz
        if not body.get("more"):
            return decode_groups(groups, tz)
        offset = body.get("offset")
