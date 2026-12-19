from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_config


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal = None


def normalize_url(url: str) -> str:
    """Accepte l'URL telle que Neon la fournit (postgres:// ou postgresql://) et force le driver psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def engine_kwargs(url: str) -> dict:
    """SQLite en local ; PostgreSQL (Neon) en production."""
    if url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    return {
        # Neon met la base en veille et coupe les connexions inactives : on vérifie avant usage.
        "pool_pre_ping": True,
        "pool_recycle": 300,
        # Pas de requêtes préparées côté serveur : compatible avec le pooler (PgBouncer) de Neon.
        "connect_args": {"prepare_threshold": None},
    }


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        url = get_config().database_url
        # Neon donne "postgresql://..." ; le driver psycopg 3 veut "postgresql+psycopg://..."
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)

        if url.startswith("sqlite"):
            if ":memory:" not in url:
                Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
            kwargs = {"connect_args": {"check_same_thread": False}}  # SQLite uniquement
        else:
            kwargs = {"pool_pre_ping": True, "pool_recycle": 300}  # Postgres / Neon
        _engine = create_engine(url, **kwargs)
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def init_db() -> None:
    """Brings the database to the latest schema (`alembic upgrade head`). Idempotent."""
    from alembic import command
    from alembic.config import Config as AlembicConfig

    root = Path(__file__).resolve().parent.parent
    cfg = AlembicConfig(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")


def get_session() -> Iterator[Session]:
    get_engine()
    assert _SessionLocal is not None
    with _SessionLocal() as session:
        yield session
