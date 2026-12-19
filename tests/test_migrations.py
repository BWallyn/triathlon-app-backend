from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app import models  # noqa: F401
from app.db import Base, get_engine, init_db


def test_migrations_match_models():
    """Fails when a model changes without a matching migration (run `alembic revision --autogenerate`)."""
    init_db()
    init_db()  # idempotent
    with get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == []
