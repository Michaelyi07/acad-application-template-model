"""Database engine wiring. Configuration is read only from the environment."""
from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set. Configuration and credentials are read "
            "only from environment variables — export DATABASE_URL first "
            '(e.g. postgresql+psycopg://user:pass@host:5432/db).'
        )
    return url


engine = create_engine(_database_url(), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
