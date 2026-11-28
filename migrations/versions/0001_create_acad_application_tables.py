"""create acad_application_template + acad_bootcamp_application

Revision ID: 0001
Revises:
Create Date: 2026-11-28
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

IMMUTABLE_GUARD = """
CREATE FUNCTION acad_app_template_lock_guard() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'published' THEN
        -- business fields are immutable (copy as version+1 instead);
        -- the soft-delete marker (deleted_at) and updated_at REMAIN updatable
        -- so the platform's unified soft-delete convention keeps working.
        IF NEW.name IS DISTINCT FROM OLD.name
           OR NEW.questions IS DISTINCT FROM OLD.questions
           OR NEW.version IS DISTINCT FROM OLD.version
           OR NEW.status IS DISTINCT FROM OLD.status
           OR NEW.org_id IS DISTINCT FROM OLD.org_id
           OR NEW.site_id IS DISTINCT FROM OLD.site_id
           OR NEW.created_by IS DISTINCT FROM OLD.created_by THEN
            RAISE EXCEPTION 'published template business fields are immutable; copy as version+1 instead';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""

IMMUTABLE_GUARD_DROP = """
DROP FUNCTION IF EXISTS acad_app_template_lock_guard();
"""


def upgrade() -> None:
    op.create_table(
        "acad_application_template",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("questions", postgresql.JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acad_application_template")),
        sa.CheckConstraint("status IN ('draft', 'published')",
                           name=op.f("ck_acad_app_template_status")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_acad_app_template_version")),
    )
    op.create_index("ix_acad_app_template_status_version", "acad_application_template",
                    ["status", "version"], unique=False)

    op.create_table(
        "acad_bootcamp_application",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("template_version", sa.Integer(), nullable=False),
        sa.Column("applicant_contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("applicant_profile", postgresql.JSONB(), nullable=False),
        sa.Column("answers", postgresql.JSONB(), nullable=False),
        sa.Column("attachment_file_ids", postgresql.JSONB(), nullable=False),
        sa.Column("completeness", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reviewer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["template_id"], ["acad_application_template.id"],
                                ondelete="RESTRICT", name=op.f("fk_acad_bootcamp_application_template_id_acad_application_template")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acad_bootcamp_application")),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'screening', 'interview', "
            "'accepted', 'rejected', 'withdrawn')",
            name=op.f("ck_acad_app_status")),
        sa.CheckConstraint("completeness >= 0 AND completeness <= 100",
                           name=op.f("ck_acad_app_completeness")),
        sa.CheckConstraint("jsonb_array_length(attachment_file_ids) <= 5",
                           name=op.f("ck_acad_app_attachments_max")),
        sa.CheckConstraint("char_length(decision_note) <= 300 OR decision_note IS NULL",
                           name=op.f("ck_acad_app_decision_note_len")),
    )
    # 同一联系人同一课期只能有一份非 withdrawn 的申请（订单原文，部分唯一索引）
    op.create_index(
        "uq_acad_app_contact_session_active", "acad_bootcamp_application",
        ["session_id", "applicant_contact_id"], unique=True,
        postgresql_where=sa.text("status <> 'withdrawn' AND applicant_contact_id IS NOT NULL"),
    )
    op.create_index("ix_acad_app_session_status", "acad_bootcamp_application",
                    ["session_id", "status"], unique=False)
    op.create_index("ix_acad_app_template", "acad_bootcamp_application",
                    ["template_id", "template_version"], unique=False)

    # 已发布模板不可修改：DB 层硬闸（应用层走 service 复制 version+1）
    op.execute(IMMUTABLE_GUARD)
    op.execute(
        "CREATE TRIGGER trg_acad_app_template_immutable "
        "BEFORE UPDATE ON acad_application_template "
        "FOR EACH ROW EXECUTE FUNCTION acad_app_template_lock_guard();"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_acad_app_template_immutable ON acad_application_template;")
    op.execute(IMMUTABLE_GUARD_DROP)
    op.drop_index("ix_acad_app_template", table_name="acad_bootcamp_application")
    op.drop_index("ix_acad_app_session_status", table_name="acad_bootcamp_application")
    op.drop_index("uq_acad_app_contact_session_active", table_name="acad_bootcamp_application")
    op.drop_table("acad_bootcamp_application")
    op.drop_index("ix_acad_app_template_status_version", table_name="acad_application_template")
    op.drop_table("acad_application_template")
