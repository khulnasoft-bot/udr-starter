# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Multi-column layout analysis (B6).

``detect_columns`` finds vertical reading columns on a page by
locating wide empty gutters between item bounding boxes.
``column_reading_order`` reuses the M17 reading-order machinery but
orders placements column-by-column (newspaper-style) instead of
pure ``(y, x)`` — useful when the geometry heuristic interleaves
columns.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from udr_core.layout.reading_order import (
    ReadingOrderResult,
    _geom_key,
    tree_order,
)
from udr_core.models.base import UDRModel
from udr_core.models.document import Document


class ColumnRegion(UDRModel):
    """A detected vertical reading column on one page."""

    page_id: UUID
    index: int = Field(ge=0)
    x0: float
    x1: float


def _page_columns(
    intervals: list[tuple[float, float]], page_width: float
) -> list[tuple[float, float]]:
    """Merge x-intervals and split on wide empty gutters.

    A gutter must be at least ``max(12pt, 3% of page width)`` to count
    as a column separator — narrower gaps are intra-column spacing.
    """
    if len(intervals) < 2:
        if not intervals:
            return []
        return [
            (min(x0 for x0, _ in intervals), max(x1 for _, x1 in intervals))
        ]
    intervals = sorted(intervals)
    min_gutter = max(12.0, page_width * 0.03)
    # Merge overlapping/adjacent intervals.
    merged: list[list[float]] = [[intervals[0][0], intervals[0][1]]]
    for x0, x1 in intervals[1:]:
        if x0 <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], x1)
        else:
            merged.append([x0, x1])
    # Split merged span wherever a gutter exceeds the threshold.
    columns: list[tuple[float, float]] = []
    start = merged[0][0]
    prev_end = merged[0][1]
    for x0, x1 in merged[1:]:
        if x0 - prev_end >= min_gutter:
            columns.append((start, prev_end))
            start = x0
        prev_end = max(prev_end, x1)
    columns.append((start, prev_end))
    return columns


def detect_columns(document: Document) -> list[ColumnRegion]:
    """Detect vertical reading columns per page.

    Only page-space placements participate. Returns regions ordered
    left-to-right per page; pages without enough horizontal spread
    yield a single full-width column.
    """
    pages = {p.id: p for p in document.pages}
    by_page: dict[UUID, list[tuple[float, float]]] = {}
    for item in document.items:
        for ref in item.layout:
            if (
                ref.coordinate_space == "page"
                and ref.page_id in pages
            ):
                by_page.setdefault(ref.page_id, []).append(
                    (ref.bbox.x, ref.bbox.x + ref.bbox.width)
                )
    out: list[ColumnRegion] = []
    for page_id, intervals in by_page.items():
        page = pages[page_id]
        for index, (x0, x1) in enumerate(
            _page_columns(intervals, page.width)
        ):
            out.append(
                ColumnRegion(
                    page_id=page_id, index=index, x0=x0, x1=x1
                )
            )
    return out


def _column_index(
    bbox_x: float, columns: list[ColumnRegion]
) -> int:
    for col in columns:
        if col.x0 <= bbox_x < col.x1:
            return col.index
    return len(columns)  # right of all columns: last resort


def column_reading_order(document: Document) -> ReadingOrderResult:
    """Reading order that respects detected multi-column layout.

    Items are grouped by page, then by detected column (left-to-right),
    then by ``(y, x)`` within the column. Falls back to the standard
    ``compute_reading_order`` ordering for items/pages without
    detectable columns. The result keeps both ``order`` and
    ``tree_index`` like the standard result.
    """
    from udr_core.layout.reading_order import ReadingOrderEntry

    pages = {p.id: p for p in document.pages}
    columns_by_page: dict[UUID, list[ColumnRegion]] = {}
    for col in detect_columns(document):
        columns_by_page.setdefault(col.page_id, []).append(col)
    for cols in columns_by_page.values():
        cols.sort(key=lambda c: c.index)

    items = {item.id: item for item in document.items}
    page_numbers = {p.id: p.page_number for p in document.pages}
    order = tree_order(document)
    tree_index = {iid: i for i, iid in enumerate(order)}

    keyed: list[
        tuple[tuple[int, int, int, float, float, int], UUID]
    ] = []
    unplaced: list[tuple[int, UUID]] = []
    for item_id in order:
        item = items.get(item_id)
        if item is None:
            continue
        geom = _geom_key(item, page_numbers)
        if geom is None:
            unplaced.append((tree_index[item_id], item_id))
            continue
        page_number, y, x = geom
        # Find the placement's page to look up columns.
        page_id = next(
            (
                ref.page_id
                for ref in item.layout
                if ref.page_id in pages
            ),
            None,
        )
        cols = columns_by_page.get(page_id, []) if page_id else []
        col_idx = _column_index(x, cols) if cols else 0
        keyed.append(
            ((0, page_number, col_idx, y, x, tree_index[item_id]), item_id)
        )
    unplaced.sort()
    for tree_idx, item_id in unplaced:
        keyed.append(((1, 0, 0, 0.0, 0.0, tree_idx), item_id))
    keyed.sort(key=lambda pair: pair[0])

    entries = []
    for position, (_, item_id) in enumerate(keyed):
        item = items[item_id]
        geom = _geom_key(item, page_numbers)
        entries.append(
            ReadingOrderEntry(
                item_id=item_id,
                order=position,
                tree_index=tree_index[item_id],
                layer=item.layer,
                page_number=geom[0] if geom is not None else None,
                placement_count=len(item.layout),
            )
        )
    return ReadingOrderResult(entries=entries)
