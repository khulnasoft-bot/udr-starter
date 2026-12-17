# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Canonical inline-run semantics and annotation indexing (B1).

``TextRun`` stores inline formatting plus three annotation channels —
links (``link``/``link_title``), footnotes (``footnote``) and images
(``image``/``image_alt``). This module defines the single canonical
normalization for run lists and projects every annotation channel
into typed ``InlineAnnotation`` records with stable locations.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import Field

from udr_core.models.base import UDRModel
from udr_core.models.document import Document
from udr_core.models.elements import (
    DocumentItem,
    SectionItem,
    TableItem,
    TextItem,
)
from udr_core.models.inline import TextRun

AnnotationKind = Literal["link", "footnote", "image"]

#: Which field of the owning item carries the run list.
RunContainer = Literal["runs", "title_runs", "cell_runs"]

_ANNOTATION_FIELDS = ("link", "footnote", "image")


def runs_text(runs: list[TextRun]) -> str:
    """Concatenated text of a run list (the flattened plain text)."""
    return "".join(run.text for run in runs)


def _has_annotation(run: TextRun) -> bool:
    return any(getattr(run, field) is not None for field in _ANNOTATION_FIELDS)


def _same_format(a: TextRun, b: TextRun) -> bool:
    """True when two runs differ only in ``text``."""
    return a.model_dump(exclude={"text"}) == b.model_dump(exclude={"text"})


def canonicalize_runs(runs: list[TextRun]) -> list[TextRun]:
    """Return the canonical form of a run list.

    - Runs with empty text and no annotation payload are dropped
      (annotation runs legitimately carry empty text — e.g. footnote
      references — so the payload check comes first).
    - Adjacent runs with identical formatting *and* identical
      annotation channels are merged.

    The input list is not mutated; merged runs are new objects.
    """
    merged: list[TextRun] = []
    for run in runs:
        if not run.text and not _has_annotation(run):
            continue
        prev = merged[-1] if merged else None
        if prev is not None and _same_format(prev, run):
            merged[-1] = prev.model_copy(update={"text": prev.text + run.text})
        else:
            merged.append(run)
    return merged


class InlineAnnotation(UDRModel):
    """One annotation channel on one run, with a stable location.

    ``start``/``end`` are character offsets into the flattened text of
    the containing run list (``runs_text`` of that list). For
    ``cell_runs`` containers, ``row_index``/``cell_index`` locate the
    owning ``TableCell``.
    """

    kind: AnnotationKind
    owner_id: UUID
    container: RunContainer
    run_index: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    row_index: int | None = Field(default=None, ge=0)
    cell_index: int | None = Field(default=None, ge=0)
    # link -> URL, footnote -> label, image -> source URI.
    target: str | None = None
    # link -> title, image -> alt text.
    title: str | None = None
    alt_text: str | None = None


def _annotations_in_runs(
    owner_id: UUID,
    runs: list[TextRun],
    *,
    container: RunContainer,
    row_index: int | None = None,
    cell_index: int | None = None,
) -> list[InlineAnnotation]:
    out: list[InlineAnnotation] = []
    offset = 0
    for index, run in enumerate(runs):
        start, end = offset, offset + len(run.text)
        offset = end
        if run.link is not None:
            out.append(
                InlineAnnotation(
                    kind="link",
                    owner_id=owner_id,
                    container=container,
                    run_index=index,
                    start=start,
                    end=end,
                    row_index=row_index,
                    cell_index=cell_index,
                    target=run.link,
                    title=run.link_title,
                )
            )
        if run.footnote is not None:
            out.append(
                InlineAnnotation(
                    kind="footnote",
                    owner_id=owner_id,
                    container=container,
                    run_index=index,
                    start=start,
                    end=end,
                    row_index=row_index,
                    cell_index=cell_index,
                    target=run.footnote,
                )
            )
        if run.image is not None:
            out.append(
                InlineAnnotation(
                    kind="image",
                    owner_id=owner_id,
                    container=container,
                    run_index=index,
                    start=start,
                    end=end,
                    row_index=row_index,
                    cell_index=cell_index,
                    target=run.image,
                    alt_text=run.image_alt,
                )
            )
    return out


def item_annotations(item: DocumentItem) -> list[InlineAnnotation]:
    """All annotations carried by one item's run lists."""
    out: list[InlineAnnotation] = []
    if isinstance(item, TextItem) and item.runs:
        out.extend(
            _annotations_in_runs(item.id, item.runs, container="runs")
        )
    elif isinstance(item, SectionItem) and item.title_runs:
        out.extend(
            _annotations_in_runs(
                item.id, item.title_runs, container="title_runs"
            )
        )
    elif isinstance(item, TableItem):
        for row_index, row in enumerate(item.rows):
            for cell_index, cell in enumerate(row.cells):
                if cell.runs:
                    out.extend(
                        _annotations_in_runs(
                            item.id,
                            cell.runs,
                            container="cell_runs",
                            row_index=row_index,
                            cell_index=cell_index,
                        )
                    )
    return out


def document_annotations(document: Document) -> list[InlineAnnotation]:
    """Every inline annotation in the document, in item order."""
    out: list[InlineAnnotation] = []
    for item in document.items:
        out.extend(item_annotations(item))
    return out


def _canonicalize_item(item: DocumentItem) -> DocumentItem:
    if isinstance(item, TextItem) and item.runs is not None:
        return item.model_copy(
            update={"runs": canonicalize_runs(item.runs)}
        )
    if isinstance(item, SectionItem) and item.title_runs is not None:
        return item.model_copy(
            update={"title_runs": canonicalize_runs(item.title_runs)}
        )
    if isinstance(item, TableItem):
        changed = False
        rows = []
        for row in item.rows:
            cells = []
            row_changed = False
            for cell in row.cells:
                if cell.runs is not None:
                    new_runs = canonicalize_runs(cell.runs)
                    if new_runs != cell.runs:
                        row_changed = True
                        cells.append(cell.model_copy(update={"runs": new_runs}))
                        continue
                cells.append(cell)
            if row_changed:
                changed = True
                rows.append(row.model_copy(update={"cells": cells}))
            else:
                rows.append(row)
        if changed:
            return item.model_copy(update={"rows": rows})
    return item


def normalize_inline(document: Document) -> Document:
    """Return a new ``Document`` with all run lists canonicalized.

    Text is preserved exactly — canonicalization only merges adjacent
    identically-formatted runs and drops empty unannotated runs.
    """
    return document.model_copy(
        update={"items": [_canonicalize_item(item) for item in document.items]}
    )
