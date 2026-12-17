# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Extraction-quality reporting (B8).

``assess_quality`` scores how much *evidence* a document carries —
provenance coverage, layout coverage, inline-run coverage, table-grid
integrity — and emits findings for gaps. Scores are coverage ratios
in ``[0, 1]``; ``overall`` is their mean. This is a diagnostic view,
not a correctness guarantee.
"""

from __future__ import annotations

from pydantic import Field

from udr_core.models.base import UDRModel
from udr_core.models.document import Document
from udr_core.models.elements import (
    GroupItem,
    SectionItem,
    TableItem,
    TextItem,
)
from udr_core.semantics import grid_for_table


class QualityFinding(UDRModel):
    """One quality observation about an item or the document."""

    code: str
    severity: str  # "info" | "warning"
    message: str
    item_id: str | None = None


class QualityReport(UDRModel):
    """Coverage scores and findings for a document's evidence."""

    scores: dict[str, float] = Field(default_factory=dict)
    overall: float = 0.0
    findings: list[QualityFinding] = Field(default_factory=list)
    item_count: int = 0


def _ratio(part: int, whole: int) -> float:
    return part / whole if whole else 1.0


def assess_quality(document: Document) -> QualityReport:
    """Assess extraction evidence coverage for ``document``."""
    items = document.items
    content_items = [
        i for i in items if not isinstance(i, (GroupItem, SectionItem))
    ]
    findings: list[QualityFinding] = []

    # Provenance coverage.
    with_prov = sum(1 for i in items if i.provenance)
    prov_score = _ratio(with_prov, len(items))
    if prov_score < 1.0:
        missing = [i.id for i in items if not i.provenance]
        findings.append(
            QualityFinding(
                code="missing_provenance",
                severity="warning",
                message=(
                    f"{len(missing)} item(s) carry no provenance records."
                ),
            )
        )

    # Layout coverage — only scored when the document is paginated.
    if document.pages:
        with_layout = sum(1 for i in items if i.layout)
        layout_score = _ratio(with_layout, len(items))
        if layout_score < 1.0:
            findings.append(
                QualityFinding(
                    code="missing_layout",
                    severity="info",
                    message=(
                        f"{len(items) - with_layout} item(s) have no "
                        "layout references on a paginated document."
                    ),
                )
            )
    else:
        layout_score = 1.0  # layout is optional for unpaginated docs

    # Inline-run coverage: text items with runs reconstruct their text.
    text_items = [i for i in items if isinstance(i, TextItem)]
    nonempty_text = [
        i for i in text_items if i.text.strip() and i.runs
    ]
    runs_score = _ratio(len(nonempty_text), len(text_items))
    if text_items and runs_score < 0.5:
        findings.append(
            QualityFinding(
                code="low_runs_coverage",
                severity="info",
                message=(
                    f"Only {len(nonempty_text)}/{len(text_items)} text "
                    "items preserve inline runs."
                ),
            )
        )

    # Table-grid integrity: spans that overrun or overlap.
    tables = [i for i in items if isinstance(i, TableItem)]
    bad_tables = 0
    for table in tables:
        grid = grid_for_table(table)
        if grid.conflicts or grid.row_count > len(table.rows) + 1:
            bad_tables += 1
            findings.append(
                QualityFinding(
                    code="table_grid_conflict",
                    severity="warning",
                    message=(
                        f"Table spans overrun/overlap "
                        f"({len(grid.conflicts)} conflict(s))."
                    ),
                    item_id=str(table.id),
                )
            )
    table_score = _ratio(len(tables) - bad_tables, len(tables))

    # Empty content items.
    empty = [
        i
        for i in content_items
        if isinstance(i, TextItem) and not i.text.strip()
    ]
    if empty:
        findings.append(
            QualityFinding(
                code="empty_text_items",
                severity="info",
                message=f"{len(empty)} text item(s) are empty.",
            )
        )

    scores = {
        "provenance": prov_score,
        "layout": layout_score,
        "inline_runs": runs_score,
        "table_integrity": table_score,
    }
    overall = sum(scores.values()) / len(scores)
    return QualityReport(
        scores=scores,
        overall=overall,
        findings=findings,
        item_count=len(items),
    )
