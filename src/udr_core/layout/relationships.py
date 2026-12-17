# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Spatial relationships between layout placements (B3).

``spatial_relations`` compares placements that share a page and
belong to *different* items (an item's own fragments never relate to
each other). Three relation kinds are emitted:

- ``CONTAINS`` — one bbox fully contains the other.
- ``OVERLAPS`` — bboxes intersect without containment.
- ``PRECEDES`` — consecutive placements in reading order on the same
  page whose bboxes are disjoint; captures flow adjacency.
"""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import Field

from udr_core.layout.reading_order import compute_reading_order
from udr_core.models.base import UDRModel
from udr_core.models.document import Document
from udr_core.models.layout import BoundingBox


class RelationKind(StrEnum):
    CONTAINS = "contains"
    OVERLAPS = "overlaps"
    PRECEDES = "precedes"


class LayoutRelation(UDRModel):
    """A spatial relationship between two items' placements."""

    kind: RelationKind
    a_item_id: UUID
    b_item_id: UUID
    a_layout_index: int = Field(ge=0)
    b_layout_index: int = Field(ge=0)
    page_id: UUID


def _intersects(a: BoundingBox, b: BoundingBox) -> bool:
    return (
        a.x < b.x + b.width
        and b.x < a.x + a.width
        and a.y < b.y + b.height
        and b.y < a.y + a.height
    )


def _contains(outer: BoundingBox, inner: BoundingBox) -> bool:
    return (
        outer.x <= inner.x
        and outer.y <= inner.y
        and outer.x + outer.width >= inner.x + inner.width
        and outer.y + outer.height >= inner.y + inner.height
        and (outer.width * outer.height)
        > (inner.width * inner.height)
    )


def spatial_relations(document: Document) -> list[LayoutRelation]:
    """All pairwise spatial relations between items on shared pages."""
    # (page_id, item_id, layout_index, bbox) for page-space placements.
    placements: list[tuple[UUID, UUID, int, BoundingBox]] = []
    for item in document.items:
        for index, ref in enumerate(item.layout):
            if ref.page_id is not None and ref.coordinate_space == "page":
                placements.append((ref.page_id, item.id, index, ref.bbox))

    relations: list[LayoutRelation] = []
    by_page: dict[UUID, list[tuple[UUID, int, BoundingBox]]] = {}
    for page_id, item_id, layout_index, bbox in placements:
        by_page.setdefault(page_id, []).append((item_id, layout_index, bbox))

    order = compute_reading_order(document)
    rank = {entry.item_id: entry.order for entry in order.entries}

    for page_id, page_placements in by_page.items():
        # CONTAINS / OVERLAPS for every cross-item pair.
        for i, (a_id, a_idx, a_bbox) in enumerate(page_placements):
            for b_id, b_idx, b_bbox in page_placements[i + 1 :]:
                if a_id == b_id:
                    continue
                kind: RelationKind | None = None
                if _contains(a_bbox, b_bbox):
                    kind = RelationKind.CONTAINS
                elif _contains(b_bbox, a_bbox):
                    kind = RelationKind.CONTAINS
                    a_id, a_idx, a_bbox, b_id, b_idx, b_bbox = (
                        b_id, b_idx, b_bbox, a_id, a_idx, a_bbox
                    )
                elif _intersects(a_bbox, b_bbox):
                    kind = RelationKind.OVERLAPS
                if kind is None:
                    continue
                relations.append(
                    LayoutRelation(
                        kind=kind,
                        a_item_id=a_id,
                        b_item_id=b_id,
                        a_layout_index=a_idx,
                        b_layout_index=b_idx,
                        page_id=page_id,
                    )
                )

        # PRECEDES between consecutive placements of *distinct* items
        # in reading order on this page.
        page_items = sorted(
            page_placements,
            key=lambda p: (rank.get(p[0], 1 << 30), p[1]),
        )
        prev: tuple[UUID, int, BoundingBox] | None = None
        for item_id, layout_index, bbox in page_items:
            if prev is not None and prev[0] != item_id:
                p_id, p_idx, p_bbox = prev
                if not _intersects(p_bbox, bbox) and not (
                    _contains(p_bbox, bbox) or _contains(bbox, p_bbox)
                ):
                    relations.append(
                        LayoutRelation(
                            kind=RelationKind.PRECEDES,
                            a_item_id=p_id,
                            b_item_id=item_id,
                            a_layout_index=p_idx,
                            b_layout_index=layout_index,
                            page_id=page_id,
                        )
                    )
            prev = (item_id, layout_index, bbox)
    return relations
