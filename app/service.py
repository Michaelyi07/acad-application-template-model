"""Service layer for the template immutability rule (订单原文：已发布模板不可
修改，修改即复制为 version+1 的新记录).

The DB trigger (migration 0001) hard-blocks UPDATE on published rows; this
service is the sanctioned path to "modify" a published template: copy it as a
new draft record with version+1. Old applications keep pointing at the old
version via (template_id, template_version).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import AcadApplicationTemplate


def publish_template(session: Session, template_id: uuid.UUID) -> AcadApplicationTemplate:
    """draft -> published. The trigger only locks rows already published."""
    row = session.get(AcadApplicationTemplate, template_id)
    if row is None:
        raise LookupError(f"template {template_id} not found")
    if row.status == "published":
        raise ValueError("template is already published")
    row.status = "published"
    session.commit()
    session.refresh(row)
    return row


def revise_published_template(
    session: Session,
    template_id: uuid.UUID,
    *,
    name: str | None = None,
    questions: list | None = None,
    actor_id: uuid.UUID | None = None,
) -> AcadApplicationTemplate:
    """Copy a published template as version+1 draft row; the original stays
    published and untouched (旧申请仍指向旧版本)."""
    row = session.get(AcadApplicationTemplate, template_id)
    if row is None:
        raise LookupError(f"template {template_id} not found")
    if row.status != "published":
        raise ValueError(
            "only published templates need copy-on-revise; edit drafts in place"
        )

    clone = AcadApplicationTemplate(
        org_id=row.org_id,
        site_id=row.site_id,
        created_by=actor_id,
        name=name if name is not None else row.name,
        questions=questions if questions is not None else row.questions,
        version=row.version + 1,
        status="draft",
    )
    session.add(clone)
    session.commit()
    session.refresh(clone)
    return clone
