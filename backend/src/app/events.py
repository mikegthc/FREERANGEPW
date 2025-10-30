from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import event, update
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapper

from src.app.models import Document, EditablePageContent


def _touch_parent(connection: Connection, document_id: int) -> None:
    connection.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(updated_at=datetime.now(UTC))
    )

@event.listens_for(EditablePageContent, "after_insert")
def _epc_after_insert(
    mapper: Mapper[EditablePageContent],
    connection: Connection,
    target: EditablePageContent,
) -> None:
    if target.document_id:
        _touch_parent(connection, int(target.document_id))

@event.listens_for(EditablePageContent, "after_update")
def _epc_after_update(
    mapper: Mapper[EditablePageContent],
    connection: Connection,
    target: EditablePageContent,
) -> None:
    if target.document_id:
        _touch_parent(connection, int(target.document_id))

@event.listens_for(EditablePageContent, "after_delete")
def _epc_after_delete(
    mapper: Mapper[EditablePageContent],
    connection: Connection,
    target: EditablePageContent,
) -> None:
    if target.document_id:
        _touch_parent(connection, int(target.document_id))
