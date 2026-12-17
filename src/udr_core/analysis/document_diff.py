# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Document structure comparison and diff (B7).

``diff_documents`` compares two documents *by content*, not by UUID —
parses of the same source produce different item ids, so matching is
by a semantic signature (kind + role + text/title). Items are
reported as added, removed, or changed (same signature position but
different full content — e.g. formatting or metadata drift).
"""

from __future__ import annotations

import hashlib
import json

from pydantic import Field

from udr_core.models.base import UDRModel
from udr_core.models.document import Document
from udr_core.models.elements import (
    DocumentItem,
    GroupItem,
    PictureItem,
    SectionItem,
    TableItem,
    TextItem,
)


def _signature(item: DocumentItem) -> str:
    """Stable content signature used to pair items across documents."""
    if isinstance(item, TextItem):
        return f"text|{item.role}|{item.heading_level}|{item.text}"
    if isinstance(item, SectionItem):
        return f"section|{item.level}|{item.title or ''}"
    if isinstance(item, TableItem):
        payload = [
            [
                [c.text, c.is_header, c.row_span, c.column_span]
                for c in row.cells
            ]
            for row in item.rows
        ]
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()[:16]
        return f"table|{digest}"
    if isinstance(item, PictureItem):
        return f"picture|{item.asset_id}|{item.alt_text or ''}"
    if isinstance(item, GroupItem):
        return f"group|{item.role}"
    return f"{item.kind}|{item.id}"


def _fingerprint(item: DocumentItem) -> str:
    """Full-content fingerprint for change detection."""
    data = item.model_dump(mode="json", exclude={"id", "layout", "provenance"})
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, default=str).encode()
    ).hexdigest()


class ChangedItem(UDRModel):
    """An item present in both documents whose content differs."""

    signature: str
    before_id: str
    after_id: str
    kind: str
    summary: str


class DocumentDiff(UDRModel):
    """Result of :func:`diff_documents`."""

    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    changed: list[ChangedItem] = Field(default_factory=list)
    before_count: int = 0
    after_count: int = 0

    @property
    def identical(self) -> bool:
        return not self.added and not self.removed and not self.changed

    @property
    def added_count(self) -> int:
        return len(self.added)

    @property
    def removed_count(self) -> int:
        return len(self.removed)

    @property
    def changed_count(self) -> int:
        return len(self.changed)


def _summary(item: DocumentItem) -> str:
    if isinstance(item, TextItem):
        return item.text[:80]
    if isinstance(item, SectionItem):
        return item.title or ""
    if isinstance(item, TableItem):
        return f"{len(item.rows)}x{max(len(r.cells) for r in item.rows)}"
    if isinstance(item, PictureItem):
        return item.alt_text or item.asset_id
    return item.kind


def diff_documents(before: Document, after: Document) -> DocumentDiff:
    """Diff ``before`` against ``after`` by content signature.

    Matching is one-to-one per signature in document order: the nth
    occurrence in ``before`` pairs with the nth in ``after``. Items
    with equal signatures but different full fingerprints (formatting,
    metadata, spans) are reported as ``changed``.
    """
    def index(doc: Document) -> dict[str, list[DocumentItem]]:
        out: dict[str, list[DocumentItem]] = {}
        for item in doc.items:
            out.setdefault(_signature(item), []).append(item)
        return out

    before_idx = index(before)
    after_idx = index(after)

    added: list[str] = []
    removed: list[str] = []
    changed: list[ChangedItem] = []

    for sig, after_items in after_idx.items():
        before_items = before_idx.get(sig, [])
        for i, after_item in enumerate(after_items):
            if i < len(before_items):
                before_item = before_items[i]
                if _fingerprint(before_item) != _fingerprint(after_item):
                    changed.append(
                        ChangedItem(
                            signature=sig,
                            before_id=str(before_item.id),
                            after_id=str(after_item.id),
                            kind=after_item.kind,
                            summary=_summary(after_item),
                        )
                    )
            else:
                added.append(_summary(after_item))

    for sig, before_items in before_idx.items():
        after_items = after_idx.get(sig, [])
        for before_item in before_items[len(after_items) :]:
            removed.append(_summary(before_item))

    return DocumentDiff(
        added=added,
        removed=removed,
        changed=changed,
        before_count=len(before.items),
        after_count=len(after.items),
    )
