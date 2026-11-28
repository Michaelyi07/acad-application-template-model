"""Shared fixtures — real PostgreSQL via the real Alembic migration chain
(no metadata.create_all; tests exercise the actual DDL including the partial
unique index and the published-template immutability trigger).

Runtime: PostgreSQL 16 (DATABASE_URL, default local PG16 on port 5433).
No SQLite fallback.
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATABASE_URL = os.environ.get("DATABASE_URL")

import pytest  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402


def _alembic_config() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", DATABASE_URL)
    return cfg


@pytest.fixture(scope="session", autouse=True)
def migrated_schema():
    if not DATABASE_URL:
        pytest.fail(
            "DATABASE_URL is not set — export it first, e.g. "
            "postgresql+psycopg://postgres@127.0.0.1:5433/acad_application_test"
        )
    if not DATABASE_URL.startswith("postgresql"):
        pytest.fail(
            "These tests must run against PostgreSQL "
            f"(got DATABASE_URL={DATABASE_URL!r}); no SQLite fallback."
        )
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        conn.execute(text("DROP TABLE IF EXISTS acad_bootcamp_application CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS acad_application_template CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS alembic_version CASCADE"))
        conn.execute(text("DROP FUNCTION IF EXISTS acad_app_template_lock_guard()"))
        conn.commit()
    engine.dispose()

    command.upgrade(_alembic_config(), "head")
    yield
    command.downgrade(_alembic_config(), "base")


@pytest.fixture(autouse=True)
def clean_tables(migrated_schema):
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        # single statement: template is FK-referenced by application
        conn.execute(text(
            "TRUNCATE TABLE acad_bootcamp_application, acad_application_template"
        ))
        conn.commit()
    engine.dispose()
    yield


@pytest.fixture
def session():
    engine = create_engine(DATABASE_URL)
    local = sessionmaker(bind=engine)
    s = local()
    yield s
    s.close()
    engine.dispose()


# ---- shared builders (deterministic fictional fixtures) ----

ORG = uuid.UUID("00000000-0000-4000-8000-000000000001")
SITE = uuid.UUID("00000000-0000-4000-8000-000000000002")
SESSION_A = uuid.UUID("00000000-0000-4000-8000-0000000000aa")
SESSION_B = uuid.UUID("00000000-0000-4000-8000-0000000000bb")
CONTACT_1 = uuid.UUID("00000000-0000-4000-8000-0000000000c1")
CONTACT_2 = uuid.UUID("00000000-0000-4000-8000-0000000000c2")

QUESTIONS_V1 = [
    {"key": "company_short", "label": "企业简称", "type": "text",
     "required": True, "max_length": 40},
    {"key": "track", "label": "赛道", "type": "single",
     "required": True, "options": ["消费品", "工业品", "数字服务"]},
]
QUESTIONS_V2 = [
    *QUESTIONS_V1,
    {"key": "goal", "label": "参训目标", "type": "textarea", "required": False},
]


def make_template(status: str = "draft", questions: list | None = None,
                  version: int = 1):
    from app.models import AcadApplicationTemplate
    return AcadApplicationTemplate(
        org_id=ORG, site_id=SITE, name="训练营申请表（虚构）",
        questions=questions if questions is not None else QUESTIONS_V1,
        version=version, status=status,
    )


def make_application(template_row, session_id=SESSION_A,
                     contact_id: uuid.UUID | None = CONTACT_1,
                     status: str = "submitted", **overrides):
    from app.models import AcadBootcampApplication
    fields = dict(
        org_id=ORG, site_id=SITE, session_id=session_id,
        template_id=template_row.id, template_version=template_row.version,
        applicant_contact_id=contact_id,
        applicant_profile={"company_short": "晨曦科技（虚构）", "title": "创始人",
                           "track_code": "consumer"},
        answers={"company_short": "晨曦"},
        attachment_file_ids=[],
        completeness=80, status=status,
    )
    fields.update(overrides)
    return AcadBootcampApplication(**fields)
