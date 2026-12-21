"""Échange de la clé Personal API contre un token Bearer (valable 24 h, pas de refresh)."""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass, field

import requests

from app.integrations.garmin.errors import GarminAuthError

TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"
FALLBACK_TTL_S = 3600  # prudent : utilisé seulement si le token n'a pas de claim `exp`


@dataclass(frozen=True)
class BearerToken:
    access_token: str = field(repr=False)  # jamais dans les logs
    expires_at: float

    def expires_within(self, seconds: float) -> bool:
        return self.expires_at - time.time() <= seconds


def _jwt_exp(token: str) -> float | None:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return float(json.loads(base64.urlsafe_b64decode(payload))["exp"])
    except Exception:  # noqa: BLE001 - token opaque ou mal formé : on retombe sur le TTL prudent
        return None


def _extract_token(resp) -> str:
    """Format de réponse non documenté dans ce que j'ai pu lire : on accepte JSON ou JWT brut."""
    try:
        body = resp.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        for key in ("access_token", "accessToken", "token"):
            if isinstance(body.get(key), str) and body[key]:
                return body[key]
        raise GarminAuthError(f"Réponse de token inattendue (clés : {sorted(body)}).")
    text = (resp.text or "").strip()
    if text.count(".") == 2:
        return text
    raise GarminAuthError("Réponse de token inattendue (ni JSON, ni JWT).")


def obtain_token(api_key: str, base_url: str, *, session=None, timeout: float = 15) -> BearerToken:
    http = session or requests
    try:
        resp = http.post(
            base_url.rstrip("/") + TOKEN_PATH,
            headers={"Authorization": f"ApiKey {api_key}"},
            timeout=timeout,
        )
    except requests.RequestException as e:
        raise GarminAuthError(f"Garmin injoignable ({type(e).__name__}).") from None
    if resp.status_code in (401, 403):
        raise GarminAuthError("Clé refusée par Garmin (expirée, supprimée ou invalide).")
    if resp.status_code >= 400:
        raise GarminAuthError(f"Échec de l'obtention du token (HTTP {resp.status_code}).")
    token = _extract_token(resp)
    return BearerToken(token, _jwt_exp(token) or time.time() + FALLBACK_TTL_S)
