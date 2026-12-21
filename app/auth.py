import hmac

from fastapi import Header, HTTPException, status

from app.config import get_config


def require_token(authorization: str | None = Header(default=None)) -> None:
    expected = get_config().api_token
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(token, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide ou absent")


def require_cron_secret(authorization: str | None = Header(default=None)) -> None:
    expected = get_config().cron_secret_value
    if expected is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "CRON_SECRET non configuré")
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide ou absent")
