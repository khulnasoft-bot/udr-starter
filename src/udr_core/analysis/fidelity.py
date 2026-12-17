# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Cross-format fidelity metrics (B9).

``compare_documents`` measures how faithfully two documents preserve
each other's *content* — useful for parser round-trip checks and
golden-corpus regression. Metrics are deterministic and explainable:
text-sequence similarity, heading-sequence agreement, and item-count
deltas. Pixel/layout fidelity is out of scope.
"""

from __future__ import annotations

import difflib
import re

from pydantic import Field

from udr_core.layout.reading_order import tree_order
from udr_core.models.base import UDRModel
from udr_core.models.document import Document
from udr_core.models.elements import (
    GroupItem,
    SectionItem,
    TableItem,
    TextItem,
)

_WS_RE = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def _body_text(document: Document) -> str:
    """Flattened body text in tree order."""
    by_id = {item.id: item for item in document.items}
    parts: list[str] = []
    for item_id in tree_order(document):
        item = by_id.get(item_id)
        if item is None or isinstance(item, GroupItem):
            continue
        if isinstance(item, TextItem):
            parts.append(item.text)
        elif isinstance(item, SectionItem) and item.title:
            parts.append(item.title)
        elif isinstance(item, TableItem):
            for row in item.rows:
                for cell in row.cells:
                    parts.append(cell.text)
    return "\n".join(parts)


def _heading_sequence(document: Document) -> list[int]:
    by_id = {item.id: item for item in document.items}
    seq: list[int] = []
    for item_id in tree_order(document):
        item = by_id.get(item_id)
        if item is None:
            continue
        if isinstance(item, SectionItem):
            seq.append(item.level)
        elif isinstance(item, TextItem):
            if item.role == "title":
                seq.append(1)
            elif item.role == "heading" and item.heading_level:
                seq.append(item.heading_level)
    return seq


class FidelityReport(UDRModel):
    """Content-fidelity metrics between two documents."""

    text_similarity: float = Field(ge=0, le=1)
    heading_match: float = Field(ge=0, le=1)
    item_count_delta: int
    table_count_delta: int
    #: Composite score in ``[0, 1]``: mean of the ratio metrics.
    score: float = Field(ge=0, le=1)


def compare_documents(a: Document, b: Document) -> FidelityReport:
    """Compare document ``a`` (reference) against ``b`` (candidate)."""
    text_a, text_b = _norm(_body_text(a)), _norm(_body_text(b))
    if not text_a and not text_b:
        text_sim = 1.0
    elif not text_a or not text_b:
        text_sim = 0.0
    else:
        text_sim = difflib.SequenceMatcher(
            None, text_a, text_b, autojunk=False
        ).ratio()

    heads_a, heads_b = _heading_sequence(a), _heading_sequence(b)
    if not heads_a and not heads_b:
        heading_match = 1.0
    elif not heads_a or not heads_b:
        heading_match = 0.0
    else:
        heading_match = difflib.SequenceMatcher(
            None, heads_a, heads_b, autojunk=False
        ).ratio()

    tables_a = sum(1 for i in a.items if isinstance(i, TableItem))
    tables_b = sum(1 for i in b.items if isinstance(i, TableItem))

    score = (text_sim + heading_match) / 2
    return FidelityReport(
        text_similarity=text_sim,
        heading_match=heading_match,
        item_count_delta=len(b.items) - len(a.items),
        table_count_delta=tables_b - tables_a,
        score=score,
    )
