from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_token: str
    database_url: str = "sqlite:///./data/tri.db"
    cors_origins: str = "http://localhost:5173"

    # Garmin Personal API : la clé ne vit que dans l'environnement (Vercel / .env local).
    garmin_personal_api_key: SecretStr | None = None
    garmin_api_base_url: str = "https://personal.connectapi.garmin.com"

    # Withings (API publique, OAuth2)
    withings_client_id: str | None = None
    withings_client_secret: SecretStr | None = None
    withings_redirect_uri: str | None = None
    withings_token_key: SecretStr | None = None  # clé Fernet : chiffre les tokens en base

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def garmin_key(self) -> str | None:
        k = self.garmin_personal_api_key.get_secret_value().strip() if self.garmin_personal_api_key else ""
        return k or None

    garmin_sync_budget_s: float = 25  # à régler sous la durée max de fonction de ton plan Vercel
    garmin_key_expires_on: str | None = None  # "YYYY-MM-DD", optionnel : affiche un rappel dans l'app
    cron_secret: SecretStr | None = None

    @property
    def cron_secret_value(self) -> str | None:
        v = self.cron_secret.get_secret_value().strip() if self.cron_secret else ""
        return v or None

    @property
    def garmin_key_expiry(self):
        from datetime import date

        try:
            return date.fromisoformat(self.garmin_key_expires_on) if self.garmin_key_expires_on else None
        except ValueError:
            return None


@lru_cache
def get_config() -> Config:
    return Config.model_validate({})
