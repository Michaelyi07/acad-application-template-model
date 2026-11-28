"""AC-2: 同一联系人同一课期第二份非 withdrawn 申请插入失败（部分唯一索引）。"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AcadApplicationTemplate
from tests.conftest import (
    CONTACT_1, CONTACT_2, ORG, SESSION_A, SESSION_B,
    make_application, make_template,
)


def _template(session: Session) -> AcadApplicationTemplate:
    row = make_template(status="published")
    session.add(row)
    session.commit()
    return row


def test_second_active_application_for_same_contact_session_fails(session):
    t = _template(session)
    session.add(make_application(t, contact_id=CONTACT_1, status="submitted"))
    session.commit()

    with pytest.raises(IntegrityError):
        session.add(make_application(t, contact_id=CONTACT_1, status="draft"))
        session.commit()
    session.rollback()


def test_withdrawn_frees_the_slot(session):
    t = _template(session)
    session.add(make_application(t, contact_id=CONTACT_1, status="withdrawn"))
    session.commit()
    # 旧申请已 withdrawn：新申请可插入
    session.add(make_application(t, contact_id=CONTACT_1, status="draft"))
    session.commit()


def test_different_sessions_are_independent(session):
    t = _template(session)
    session.add(make_application(t, session_id=SESSION_A, contact_id=CONTACT_1))
    session.add(make_application(t, session_id=SESSION_B, contact_id=CONTACT_1))
    session.commit()  # 同一联系人、不同课期：两份都允许


def test_different_contacts_same_session_ok(session):
    t = _template(session)
    session.add(make_application(t, session_id=SESSION_A, contact_id=CONTACT_1))
    session.add(make_application(t, session_id=SESSION_A, contact_id=CONTACT_2))
    session.commit()


def test_null_contact_non_member_applications_not_blocked(session):
    """非会员申请 applicant_contact_id 为空（lead 回填前），NULL 不参与唯一。"""
    t = _template(session)
    session.add(make_application(t, session_id=SESSION_A, contact_id=None))
    session.add(make_application(t, session_id=SESSION_A, contact_id=None))
    session.commit()
