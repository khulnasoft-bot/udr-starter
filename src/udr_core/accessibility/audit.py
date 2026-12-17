# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Document accessibility audit (B4).

:func:`audit_document` inspects a ``Document`` and reports findings a
producer should fix before rendering to accessible HTML/PDF. Checks
are deliberately conservative: they flag *missing evidence* (no alt
text, no language, skipped heading levels), never guess at intent.
"""

from __future__ import annotations

from collections.abc import Iterator

from udr_core.accessibility.model import (
    A11ySeverity,
    AccessibilityFinding,
    AccessibilityReport,
    FindingCode,
)
from udr_core.layout.reading_order import tree_order
from udr_core.models.document import Document
from udr_core.models.elements import (
    DocumentItem,
    PictureItem,
    SectionItem,
    TableItem,
    TextItem,
)
from udr_core.models.inline import TextRun


def _finding(
    code: FindingCode,
    severity: A11ySeverity,
    message: str,
    item: DocumentItem | None = None,
    detail: str | None = None,
) -> AccessibilityFinding:
    return AccessibilityFinding(
        code=code,
        severity=severity,
        message=message,
        item_id=item.id if item is not None else None,
        detail=detail,
    )


def _iter_run_lists(
    item: DocumentItem,
) -> Iterator[tuple[str, list[TextRun]]]:
    """Yield ``(container, runs)`` for every run list on an item."""
    if isinstance(item, TextItem) and item.runs:
        yield "runs", item.runs
    elif isinstance(item, SectionItem) and item.title_runs:
        yield "title_runs", item.title_runs
    elif isinstance(item, TableItem):
        for row in item.rows:
            for cell in row.cells:
                if cell.runs:
                    yield "cell_runs", cell.runs


def _footnote_labels(document: Document) -> set[str]:
    """Labels that footnote-reference runs may legitimately point at."""
    labels: set[str] = set()
    for item in document.items:
        if isinstance(item, TextItem) and item.role == "footnote":
            meta = item.metadata
            for key in ("footnote_label", "note_id"):
                value = meta.get(key)
                if value is not None:
                    labels.add(str(value))
    return labels


def _heading_level(item: DocumentItem) -> int | None:
    """The heading level an item will emit, if it is a heading."""
    if isinstance(item, SectionItem):
        return item.level
    if isinstance(item, TextItem):
        if item.role == "title":
            return 1
        if item.role == "heading" and item.heading_level is not None:
            return item.heading_level
    return None


def _heading_text(item: DocumentItem) -> str:
    if isinstance(item, SectionItem):
        return item.title or ""
    if isinstance(item, TextItem):
        return item.text
    return ""


def audit_document(document: Document) -> AccessibilityReport:
    """Audit ``document`` for accessibility defects.

    Returns an :class:`AccessibilityReport`; ``report.ok`` is False when
    any ERROR-severity finding exists.
    """
    findings: list[AccessibilityFinding] = []

    # -- document-level ---------------------------------------------------
    if not (document.language or "").strip():
        findings.append(
            _finding(
                FindingCode.MISSING_LANGUAGE,
                A11ySeverity.WARNING,
                "Document has no language; accessible output cannot set "
                "lang attributes for screen readers.",
            )
        )
    if not (document.title or "").strip():
        findings.append(
            _finding(
                FindingCode.MISSING_TITLE,
                A11ySeverity.INFO,
                "Document has no title; <title>/PDF metadata will be empty.",
            )
        )

    # -- per-item checks --------------------------------------------------
    footnote_labels = _footnote_labels(document)
    by_id = {item.id: item for item in document.items}

    for item_id in tree_order(document):
        item = by_id.get(item_id)
        if item is None:
            continue

        if isinstance(item, PictureItem):
            if not (item.alt_text or "").strip():
                findings.append(
                    _finding(
                        FindingCode.IMAGE_WITHOUT_ALT,
                        A11ySeverity.WARNING,
                        "Picture has no alt text.",
                        item,
                    )
                )

        if isinstance(item, TableItem):
            has_headers = item.header_row_count > 0 or any(
                cell.is_header for row in item.rows for cell in row.cells
            )
            if not has_headers:
                findings.append(
                    _finding(
                        FindingCode.TABLE_WITHOUT_HEADERS,
                        A11ySeverity.INFO,
                        "Table has no header cells; screen readers cannot "
                        "announce row/column context.",
                        item,
                    )
                )

        # Inline checks over every run list.
        for container, runs in _iter_run_lists(item):
            for index, run in enumerate(runs):
                if run.image is not None and not (
                    run.image_alt or ""
                ).strip():
                    findings.append(
                        _finding(
                            FindingCode.IMAGE_WITHOUT_ALT,
                            A11ySeverity.WARNING,
                            "Inline image has no alt text.",
                            item,
                            detail=f"{container}[{index}]",
                        )
                    )
                if (
                    run.link is not None
                    and run.image is None
                    and not run.text.strip()
                ):
                    findings.append(
                        _finding(
                            FindingCode.EMPTY_LINK_TEXT,
                            A11ySeverity.WARNING,
                            "Link has no discernible text.",
                            item,
                            detail=f"{container}[{index}]",
                        )
                    )
                if (
                    run.footnote is not None
                    and footnote_labels
                    and run.footnote not in footnote_labels
                ):
                    findings.append(
                        _finding(
                            FindingCode.UNRESOLVED_FOOTNOTE,
                            A11ySeverity.WARNING,
                            f"Footnote reference {run.footnote!r} has no "
                            "matching footnote item.",
                            item,
                            detail=f"{container}[{index}]",
                        )
                    )

        # Heading checks.
        level = _heading_level(item)
        if level is not None and not _heading_text(item).strip():
            findings.append(
                _finding(
                    FindingCode.EMPTY_HEADING,
                    A11ySeverity.ERROR,
                    "Heading has no text content.",
                    item,
                )
            )

    # -- heading-level skip pass ------------------------------------------
    prev_level = 0
    for item_id in tree_order(document):
        item = by_id.get(item_id)
        if item is None:
            continue
        level = _heading_level(item)
        if level is None:
            continue
        if level > prev_level + 1:
            findings.append(
                _finding(
                    FindingCode.HEADING_LEVEL_SKIP,
                    A11ySeverity.WARNING,
                    f"Heading level jumps from {prev_level or 'none'} to "
                    f"{level}; skipped levels confuse screen-reader "
                    "navigation.",
                    item,
                )
            )
        prev_level = level

    return AccessibilityReport(findings=findings)
