from sqlalchemy import create_engine

from app.db import engine_kwargs, normalize_url


def test_normalize_neon_urls():
    expected = "postgresql+psycopg://u:p@ep-x-pooler.eu-west-2.aws.neon.tech/db?sslmode=require"
    assert normalize_url("postgresql://u:p@ep-x-pooler.eu-west-2.aws.neon.tech/db?sslmode=require") == expected
    assert normalize_url("postgres://u:p@ep-x-pooler.eu-west-2.aws.neon.tech/db?sslmode=require") == expected


def test_normalize_leaves_other_urls_alone():
    assert normalize_url("sqlite:///./data/tri.db") == "sqlite:///./data/tri.db"
    assert normalize_url("postgresql+psycopg://u:p@h/db") == "postgresql+psycopg://u:p@h/db"


def test_sqlite_kwargs():
    assert engine_kwargs("sqlite:///./x.db") == {"connect_args": {"check_same_thread": False}}


def test_postgres_engine_builds_without_connecting():
    url = normalize_url("postgresql://u:p@localhost/db?sslmode=require")
    engine = create_engine(url, **engine_kwargs(url))  # lazy : aucune connexion tentée
    assert engine.dialect.name == "postgresql" and engine.dialect.driver == "psycopg"
    assert engine.pool._pre_ping is True
