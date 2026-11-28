"""AC-1: 修改已发布模板的 questions 时生成 version+1 新记录，旧申请仍指向旧版本。
同时覆盖 DB trigger 硬闸（published 行 UPDATE 直接被拒）。"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.models import AcadApplicationTemplate, AcadBootcampApplication
from app.service import publish_template, revise_published_template
from tests.conftest import CONTACT_1, ORG, QUESTIONS_V1, QUESTIONS_V2, SESSION_A, SITE, make_application, make_template


def _published_template(session: Session) -> AcadApplicationTemplate:
    row = make_template(status="draft")
    session.add(row)
    session.commit()
    return publish_template(session, row.id)


def test_revise_published_creates_version_plus_one(session):
    v1 = _published_template(session)

    v2 = revise_published_template(session, v1.id, questions=QUESTIONS_V2)

    assert v2.id != v1.id
    assert v2.version == 2
    assert v2.status == "draft"
    assert v2.questions == QUESTIONS_V2
    assert v2.org_id == v1.org_id and v2.site_id == v1.site_id
    session.expire_all()
    fresh_v1 = session.get(AcadApplicationTemplate, v1.id)
    assert fresh_v1.version == 1
    assert fresh_v1.status == "published"
    assert fresh_v1.questions == QUESTIONS_V1  # 旧版本一字未动


def test_old_application_still_points_to_old_version(session):
    v1 = _published_template(session)
    app = make_application(v1, contact_id=CONTACT_1)
    session.add(app)
    session.commit()

    v2 = revise_published_template(session, v1.id, questions=QUESTIONS_V2)
    session.expire_all()

    fresh_app = session.get(AcadBootcampApplication, app.id)
    # 旧申请仍指向旧版本：DB 中 v1 行未动，且引用字段不变
    assert fresh_app.template_id == v1.id
    assert fresh_app.template_version == 1
    assert session.get(AcadApplicationTemplate, v1.id).version == 1
    # 新版本可被后续申请引用
    app2 = make_application(v2, contact_id=uuid.uuid5(uuid.NAMESPACE_OID, "x"),
                            session_id=SESSION_A)
    session.add(app2)
    session.commit()
    assert app2.template_version == 2


def test_db_trigger_blocks_update_on_published_row(session):
    v1 = _published_template(session)
    engine_url = session.get_bind().url
    with pytest.raises(ProgrammingError, match="immutable"):
        with Session(create_engine(engine_url)) as s2:
            s2.execute(
                update(AcadApplicationTemplate)
                .where(AcadApplicationTemplate.id == v1.id)
                .values(questions=[{"key": "hacked", "label": "x", "type": "text",
                                    "required": False}])
            )
            s2.commit()
    # 行未变
    session.expire_all()
    assert session.get(AcadApplicationTemplate, v1.id).questions == QUESTIONS_V1


def test_published_row_can_be_soft_deleted(session):
    """统一软删除约定不受 immutability trigger 影响（deleted_at 放行）。"""
    v1 = _published_template(session)
    engine_url = session.get_bind().url
    with Session(create_engine(engine_url)) as s2:
        row = s2.get(AcadApplicationTemplate, v1.id)
        row.deleted_at = datetime.now(timezone.utc)
        s2.commit()  # 不应抛异常
    session.expire_all()
    fresh = session.get(AcadApplicationTemplate, v1.id)
    assert fresh.deleted_at is not None
    assert fresh.questions == QUESTIONS_V1  # 业务字段依然未动


def test_draft_row_still_editable(session):
    row = make_template(status="draft")
    session.add(row)
    session.commit()
    row.questions = QUESTIONS_V2
    row.name = "训练营申请表 v0.2（虚构）"
    session.commit()
    session.expire_all()
    fresh = session.get(AcadApplicationTemplate, row.id)
    assert fresh.questions == QUESTIONS_V2  # draft 编辑不受限
