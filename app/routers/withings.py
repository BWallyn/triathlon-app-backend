"""Connexion Withings (OAuth2) et aperçu des pesées."""

from datetime import UTC, date, datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_config
from app.db import get_session
from app.integrations.withings import client as withings
from app.models import BodyMeasurement, WithingsToken

router = APIRouter(prefix="/withings", tags=["withings"])
public_router = APIRouter(prefix="/withings", tags=["withings"])  # retour OAuth, sans API_TOKEN
cron_router = APIRouter(prefix="/cron", tags=["cron"])  # protégé par CRON_SECRET

FIELDS = tuple(withings.MEAS_TYPES.values())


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


def run_sync(session: Session) -> int:
    """1re fois : tout l'historique ; ensuite : ce qui a changé depuis la dernière synchro réussie."""
    token = access_token(session)
    row = session.get(WithingsToken, 1)
    started = _now()
    if row.synced_at is None:
        window = {"startdate": 0}
    else:  # 1 jour de marge ; synced_at est en UTC
        since = row.synced_at.replace(tzinfo=UTC) - timedelta(days=1)
        window = {"lastupdate": int(since.timestamp())}
    try:
        measures = withings.get_measures(token, **window)
    except withings.WithingsError as e:
        row.last_error = str(e)
        session.commit()
        raise HTTPException(502, str(e)) from None

    ids = [m["id"] for m in measures]
    known = {r.id: r for r in session.scalars(
        select(BodyMeasurement).where(BodyMeasurement.id.in_(ids)))}
    added = 0
    for m in measures:
        local = datetime.fromisoformat(m["measured_at"])
        item = known.get(m["id"])
        if item is None:
            item = BodyMeasurement(id=m["id"])
            session.add(item)
            added += 1
        item.day = local.date()  # jour local (celui de la balance)
        item.measured_at = local.astimezone(UTC).replace(tzinfo=None)
        for f in FIELDS:
            setattr(item, f, m.get(f))
    row.synced_at, row.last_added, row.last_error = started, added, None
    session.commit()
    return added


@router.get("/status")
def status(session: Session = Depends(get_session)):
    try:
        _settings()
        configured = True
    except HTTPException:
        configured = False
    row = session.get(WithingsToken, 1)
    return {
        "configured": configured,
        "connected": row is not None,
        "last_sync_at": row.synced_at.isoformat() + "Z" if row and row.synced_at else None,
        "last_added": row.last_added if row else None,
        "last_error": row.last_error if row else None,
        "total": session.scalar(select(func.count()).select_from(BodyMeasurement)),
    }


@router.post("/sync")
def sync(session: Session = Depends(get_session)):
    return {"added": run_sync(session)}


@cron_router.get("/withings-sync")  # Vercel Cron appelle en GET
def cron_sync(session: Session = Depends(get_session)):
    if session.get(WithingsToken, 1) is None:
        return {"status": "skipped"}
    return {"status": "ok", "added": run_sync(session)}


@router.get("/measures")
def list_measures(days: int = 365, session: Session = Depends(get_session)):
    since = date.today() - timedelta(days=max(1, min(days, 3650)))
    rows = session.scalars(select(BodyMeasurement).where(BodyMeasurement.day >= since)
                           .order_by(BodyMeasurement.measured_at))
    return {"measures": [
        {"day": r.day.isoformat(), **{f: getattr(r, f) for f in FIELDS}} for r in rows
    ]}
