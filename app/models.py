"""acad_application_template / acad_bootcamp_application — bootcamp
application-form models (order S6-ACAD-005).

Design rules from the order (订单原文口径):
- 已发布模板业务字段不可修改（name/questions/version/status/org/site/
  created_by）：DB trigger 拒绝这些列的任何 UPDATE；"修改" = 通过 service
  复制为 version+1 的新记录（draft）。软删除标记 deleted_at 不受限——
  统一技术约定的软删除模式保持可用。
- 申请表本身不存手机号：联系方式只以 applicant_contact_id（会员）/
  lead_id（非会员写线索后回填）引用，个人联系方式存在 S2-CRM。
- session_id / applicant_contact_id / lead_id / reviewer_id 属于其他工单
  的对象（S2-CRM / 课期表），本单不建跨工单 FK，对接点见 README。
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class TemplateStatus(enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


class ApplicationStatus(enum.Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    SCREENING = "screening"
    INTERVIEW = "interview"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


TEMPLATE_STATUS_VALUES = tuple(e.value for e in TemplateStatus)
APPLICATION_STATUS_VALUES = tuple(e.value for e in ApplicationStatus)
QUESTION_TYPES = ("text", "textarea", "single", "multi", "file")
MAX_ATTACHMENTS = 5
MAX_DECISION_NOTE_CHARS = 300


class AcadApplicationTemplate(Base):
    """申请表模板（含版本不可变规则，DB trigger 强制）。"""

    __tablename__ = "acad_application_template"

    # --- unified platform columns ---
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # --- template fields (订单原文) ---
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # JSONB 数组：[{key,label,type(text|textarea|single|multi|file),required,max_length,options}]
    questions: Mapped[list] = mapped_column(JSONB, nullable=False)
    version: Mapped[int] = mapped_column(nullable=False, server_default=text("1"))
    status: Mapped[str] = mapped_column(String(20), nullable=False)

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'published')",
                        name="ck_acad_app_template_status"),
        CheckConstraint("version >= 1", name="ck_acad_app_template_version"),
        Index("ix_acad_app_template_status_version", "status", "version"),
    )


class AcadBootcampApplication(Base):
    """训练营申请表（一个联系人对同一课期至多一份非 withdrawn 申请）。"""

    __tablename__ = "acad_bootcamp_application"

    # --- unified platform columns ---
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # --- application fields (订单原文) ---
    # 课期（训练营场次）id；课期表属其他工单，不建跨工单 FK（README 对接点）。
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("acad_application_template.id", ondelete="RESTRICT"),
        nullable=False,
    )
    template_version: Mapped[int] = mapped_column(nullable=False)
    # 会员申请时填写的联系人；S2-CRM 对象，不建跨工单 FK。
    applicant_contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    # 非会员申请写入招商线索后回填；申请表本身不存手机号。
    lead_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    # 申请人自填：企业简称、职位、赛道代码。
    applicant_profile: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # key 对应模板题目 key。
    answers: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # 附件文件 id 数组，<=5（CHECK 强制）。
    attachment_file_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    completeness: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'submitted', 'screening', 'interview', "
            "'accepted', 'rejected', 'withdrawn')",
            name="ck_acad_app_status",
        ),
        CheckConstraint(
            "completeness >= 0 AND completeness <= 100",
            name="ck_acad_app_completeness",
        ),
        CheckConstraint(
            f"jsonb_array_length(attachment_file_ids) <= {MAX_ATTACHMENTS}",
            name="ck_acad_app_attachments_max",
        ),
        CheckConstraint(
            "char_length(decision_note) <= 300 OR decision_note IS NULL",
            name="ck_acad_app_decision_note_len",
        ),
        # 同一联系人同一课期只能有一份非 withdrawn 的申请（订单原文）；
        # applicant_contact_id 可空（非会员走 lead），NULL 不参与唯一。
        Index(
            "uq_acad_app_contact_session_active",
            "session_id",
            "applicant_contact_id",
            unique=True,
            postgresql_where=text("status <> 'withdrawn' AND applicant_contact_id IS NOT NULL"),
        ),
        Index("ix_acad_app_session_status", "session_id", "status"),
        Index("ix_acad_app_template", "template_id", "template_version"),
    )
