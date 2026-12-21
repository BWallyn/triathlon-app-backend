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

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def garmin_key(self) -> str | None:
        k = self.garmin_personal_api_key.get_secret_value().strip() if self.garmin_personal_api_key else ""
        return k or None


@lru_cache
def get_config() -> Config:
    return Config.model_validate({})