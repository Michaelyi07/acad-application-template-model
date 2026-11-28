"""字段级约束：附件数、completeness、状态枚举、decision_note 长度、FK RESTRICT。"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.conftest import CONTACT_1, make_application, make_template


def _template(session: Session) -> uuid.UUID:
    row = make_template(status="published")
    session.add(row)
    session.commit()
    return row


def test_attachment_file_ids_max_five(session):
    t = _template(session)
    ok = make_application(t,
        attachment_file_ids=[str(uuid.uuid4()) for _ in range(5)])
    session.add(ok)
    session.commit()  # 恰好 5 个：允许

    bad = make_application(t, contact_id=uuid.uuid5(uuid.NAMESPACE_OID, "x"),
                           attachment_file_ids=[str(uuid.uuid4()) for _ in range(6)])
    session.add(bad)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_completeness_must_be_0_to_100(session):
    t = _template(session)
    bad = make_application(t, completeness=101)
    session.add(bad)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_status_must_be_one_of_seven_values(session):
    t = _template(session)
    bad = make_application(t, status="paused")
    session.add(bad)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_decision_note_max_300_chars(session):
    t = _template(session)
    bad = make_application(t, status="rejected", decision_note="很" * 301)
    session.add(bad)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
    good = make_application(t, contact_id=uuid.uuid5(uuid.NAMESPACE_OID, "note-ok"),
                            status="rejected", decision_note="很" * 300)
    session.add(good)
    session.commit()  # 恰好 300：允许


def test_application_requires_existing_template(session):
    """FK RESTRICT：申请必须指向真实存在的模板。"""
    # 造一个未入库的模板对象，引用其 id（未提交，DB 无此行 → FK 违反）
    ghost = make_template(status="published")
    app = make_application(ghost, contact_id=uuid.uuid5(uuid.NAMESPACE_OID, "ghost"))
    session.add(app)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_database_url_is_postgres(session):
    """统一技术约定：真实 PostgreSQL，无 SQLite 回退。"""
    url = str(session.get_bind().url)
    assert url.startswith("postgresql")
