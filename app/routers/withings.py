"""Connexion Withings (OAuth2) et aperçu des pesées."""

import time
from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.config import get_config
from app.db import get_session
from app.integrations.withings import client as withings
from app.models import WithingsToken

router = APIRouter(prefix="/withings", tags=["withings"])
public_router = APIRouter(prefix="/withings", tags=["withings"])  # retour OAuth, sans API_TOKEN


def _settings() -> tuple[str, str, str, Fernet]:
    c = get_config()
    if not (c.withings_client_id and c.withings_client_secret
            and c.withings_redirect_uri and c.withings_token_key):
        raise HTTPException(503, "Variables WITHINGS_* manquantes.")
    return (c.withings_client_id, c.withings_client_secret.get_secret_value(),
            c.withings_redirect_uri, Fernet(c.withings_token_key.get_secret_value()))


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _save(session: Session, body: dict, box: Fernet) -> None:
    row = session.get(WithingsToken, 1) or WithingsToken(id=1)
    row.userid = str(body["userid"])
    row.access_token = box.encrypt(body["access_token"].encode()).decode()
    row.refresh_token = box.encrypt(body["refresh_token"].encode()).decode()
    row.expires_at = _now() + timedelta(seconds=int(body["expires_in"]))
    session.add(row)
    session.commit()  # immédiatement : le refresh token change à chaque renouvellement


def access_token(session: Session) -> str:
    client_id, secret, _, box = _settings()
    row = session.get(WithingsToken, 1)
    if row is None:
        raise HTTPException(409, "Withings n'est pas connecté.")
    try:
        if row.expires_at - _now() < timedelta(minutes=5):
            refresh = box.decrypt(row.refresh_token.encode()).decode()
            _save(session, withings.request_token(
                client_id, secret, grant_type="refresh_token", refresh_token=refresh), box)
        return box.decrypt(row.access_token.encode()).decode()
    except InvalidToken:
        raise HTTPException(409, "Clé de chiffrement changée : reconnecte Withings.") from None


@router.get("/authorize-url")
def get_authorize_url():
    client_id, _, redirect_uri, box = _settings()
    state = box.encrypt(b"withings").decode()
    return {"url": withings.authorize_url(client_id, redirect_uri, state)}


@public_router.head("/callback")
def callback_check():
    """Withings vérifie l'URL de retour avec une requête HEAD à l'enregistrement."""
    return Response()


@public_router.get("/callback", response_class=PlainTextResponse)
def callback(code: str = "", state: str = "", session: Session = Depends(get_session)):
    client_id, secret, redirect_uri, box = _settings()
    try:
        box.decrypt(state.encode(), ttl=600)
    except InvalidToken:
        raise HTTPException(400, "Lien expiré ou invalide : redemande une URL.") from None
    try:
        body = withings.request_token(client_id, secret, grant_type="authorization_code",
                                      code=code, redirect_uri=redirect_uri)
    except withings.WithingsError as e:
        raise HTTPException(502, str(e)) from None
    _save(session, body, box)
    return "Withings connecté. Tu peux fermer cet onglet."


@router.get("/preview")
def preview(days: int = 30, session: Session = Depends(get_session)):
    """Lecture directe chez Withings, sans rien stocker (étape 1)."""
    start = int(time.time()) - max(1, min(days, 365)) * 86400
    try:
        rows = withings.get_measures(access_token(session), start)
    except withings.WithingsError as e:
        raise HTTPException(502, str(e)) from None
    return {"count": len(rows), "measures": rows}
