"""Client HTTP minimal de la Garmin Personal API (lecture seule)."""

from __future__ import annotations

from datetime import date
from typing import Any

import requests

from app.integrations.garmin.authentication import BearerToken, obtain_token
from app.integrations.garmin.errors import GarminApiError, GarminAuthError, GarminRateLimitError

RENEW_MARGIN_S = 300


def _retry_after(resp) -> int | None:
    v = resp.headers.get("Retry-After", "")
    return int(v) if v.isdigit() else None


class GarminClient:
    def __init__(self, api_key: str, base_url: str, *, timeout: float = 20, session=None):
        if not api_key:
            raise GarminAuthError("Clé Garmin absente (variable GARMIN_PERSONAL_API_KEY).")
        self._api_key = api_key
        self._base = base_url.rstrip("/")
        self._timeout = timeout
        self._http = session or requests.Session()
        self._owns_session = session is None
        self._token: BearerToken | None = None

    def __enter__(self) -> "GarminClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_session:
            self._http.close()

    @property
    def token_expires_at(self) -> float | None:
        return self._token.expires_at if self._token else None

    def _ensure_token(self, force: bool = False) -> BearerToken:
        if force or self._token is None or self._token.expires_within(RENEW_MARGIN_S):
            self._token = obtain_token(self._api_key, self._base, session=self._http, timeout=self._timeout)
        return self._token

    def _request(self, path: str, params: dict | None = None):
        for attempt in (1, 2):
            token = self._ensure_token(force=attempt == 2)
            try:
                resp = self._http.get(
                    self._base + path,
                    params=params,
                    headers={"Authorization": f"Bearer {token.access_token}"},
                    timeout=self._timeout,
                )
            except requests.RequestException as e:
                raise GarminApiError(f"Appel Garmin impossible ({type(e).__name__}).") from None
            if resp.status_code == 401 and attempt == 1:
                continue  # token révoqué avant expiration : on en redemande un, une seule fois
            break
        if resp.status_code == 429:
            raise GarminRateLimitError(_retry_after(resp))
        if resp.status_code >= 400:
            raise GarminApiError(f"HTTP {resp.status_code} sur {path}", resp.status_code)
        return resp

    def get_json(self, path: str, params: dict | None = None) -> Any:
        resp = self._request(path, params)
        return resp.json() if resp.content else None

    def get_bytes(self, path: str) -> bytes:
        return self._request(path).content

    # --- Endpoints (chemins issus du client officiel Garmin) ---

    def get_user_profile_settings(self) -> Any:
        return self.get_json("/userprofile-service/userprofile/settings")

    def search_activities(
        self, *, start: int = 0, limit: int = 20, start_date: date | str | None = None,
        end_date: date | str | None = None, activity_type: str | None = None,
    ) -> Any:
        return self.get_json(
            "/activitylist-service/activities/search/activities",
            {"start": start, "limit": limit, "startDate": start_date, "endDate": end_date,
             "activityType": activity_type},
        )

    def download_activity(self, activity_id: int) -> bytes:
        return self.get_bytes(f"/download-service/files/activity/{int(activity_id)}")

    def get_daily_sleep(self, day: date | str) -> Any:
        return self.get_json("/sleep-service/sleep/dailySleep", {"date": str(day)})

    def get_daily_hrv(self, day: date | str) -> Any:
        return self.get_json(f"/hrv-service/hrv/{day}")

    def get_daily_heart_rate(self, day: date | str) -> Any:
        return self.get_json("/wellness-service/wellness/dailyHeartRate", {"date": str(day)})

    def get_daily_body_battery(self, start: date | str, end: date | str) -> Any:
        return self.get_json("/wellness-service/wellness/bodyBattery/reports/daily",
                             {"startDate": str(start), "endDate": str(end)})

    def get_daily_stress(self, start: date | str, end: date | str) -> Any:
        return self.get_json(f"/usersummary-service/stats/stress/daily/{start}/{end}")

    def get_daily_steps(self, start: date | str, end: date | str) -> Any:
        return self.get_json(f"/usersummary-service/stats/steps/daily/{start}/{end}")

    def get_daily_hrv_summaries(self, start: date | str, end: date | str) -> Any:
        return self.get_json(f"/hrv-service/hrv/daily/{start}/{end}")

    def get_daily_sleep_summaries(self, start: date | str, end: date | str) -> Any:
        return self.get_json("/sleep-service/sleep/dailySleepSummariesByDate",
                             {"startDate": str(start), "endDate": str(end)})

    def get_daily_summaries(self, start: date | str, end: date | str) -> Any:
        return self.get_json("/usersummary-service/v2/dailysummaries",
                             {"startDate": str(start), "endDate": str(end)})
