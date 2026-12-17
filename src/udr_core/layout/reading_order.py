# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Reading-order analysis (B3).

Two orders are defined:

- **Tree order** — the semantic reading order: depth-first traversal of
  ``body`` roots, then ``furniture``, then ``unplaced``. This is the
  order the document declares; it is always well-defined.
- **Physical order** — derived from layout geometry. Items with
  page/document-space placements sort by ``(page_number, y, x)``;
  items without usable geometry keep tree order and trail paged
  content. The ``(page, y, x)`` key is a v1 heuristic — it does not
  detect newspaper-style columns.

``ReadingOrderEntry`` carries both ``order`` (physical) and
``tree_index`` (semantic) so consumers can detect divergence.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from udr_core.models.base import UDRModel
from udr_core.models.document import Document
from udr_core.models.elements import DocumentItem, children_of

_GEOMETRIC_SPACES = ("page", "document")


def _walk_roots(
    roots: list[UUID], items: dict[UUID, DocumentItem]
) -> list[UUID]:
    """Depth-first order of root ids and their container descendants."""
    out: list[UUID] = []

    def visit(item_id: UUID) -> None:
        out.append(item_id)
        item = items.get(item_id)
        if item is not None:
            for child in children_of(item):
                visit(child)

    for root in roots:
        visit(root)
    return out


def tree_order(document: Document) -> list[UUID]:
    """Canonical semantic order: body, then furniture, then unplaced."""
    items = {item.id: item for item in document.items}
    order = _walk_roots(document.body, items)
    order += _walk_roots(document.furniture, items)
    order += _walk_roots(document.unplaced, items)
    # Items unreachable from any root are invalid documents, but keep
    # the function total anyway.
    seen = set(order)
    order += [item.id for item in document.items if item.id not in seen]
    return order


def _geom_key(
    item: DocumentItem, page_numbers: dict[UUID, int]
) -> tuple[int, float, float] | None:
    """Best (page, y, x) placement key for an item, if it has geometry."""
    best: tuple[int, float, float] | None = None
    for ref in item.layout:
        if ref.coordinate_space not in _GEOMETRIC_SPACES:
            continue
        if ref.coordinate_space == "page":
            if ref.page_id is None or ref.page_id not in page_numbers:
                continue
            page_number = page_numbers[ref.page_id]
        else:
            page_number = 0
        key = (page_number, ref.bbox.y, ref.bbox.x)
        if best is None or key < best:
            best = key
    return best


class ReadingOrderEntry(UDRModel):
    """One item's position in both orderings."""

    item_id: UUID
    order: int = Field(ge=0)
    tree_index: int = Field(ge=0)
    layer: str
    page_number: int | None = None
    placement_count: int = Field(ge=0)


class ReadingOrderResult(UDRModel):
    """Result of :func:`compute_reading_order`."""

    entries: list[ReadingOrderEntry]

    def order_of(self, item_id: UUID) -> int | None:
        for entry in self.entries:
            if entry.item_id == item_id:
                return entry.order
        return None

    def sorted_ids(self) -> list[UUID]:
        return [entry.item_id for entry in self.entries]


def compute_reading_order(document: Document) -> ReadingOrderResult:
    """Compute the physical reading order of every item.

    Items with page/document-space geometry sort by
    ``(page_number, y, x)``; items without geometry retain tree order
    and are placed after all geometric items. Within each group the
    tree index breaks ties, keeping the result deterministic.
    """
    items = {item.id: item for item in document.items}
    page_numbers = {page.id: page.page_number for page in document.pages}
    order = tree_order(document)
    tree_index = {item_id: i for i, item_id in enumerate(order)}

    geom_keys: dict[UUID, tuple[int, float, float] | None] = {}
    keyed: list[tuple[tuple[int, int, float, float, int], UUID]] = []
    unplaced: list[tuple[int, UUID]] = []
    for item_id in order:
        item = items.get(item_id)
        if item is None:
            continue
        geom = _geom_key(item, page_numbers)
        geom_keys[item_id] = geom
        if geom is None:
            unplaced.append((tree_index[item_id], item_id))
        else:
            page_number, y, x = geom
            keyed.append(
                ((0, page_number, y, x, tree_index[item_id]), item_id)
            )
    unplaced.sort()
    for tree_idx, item_id in unplaced:
        keyed.append(((1, 0, 0.0, 0.0, tree_idx), item_id))

    keyed.sort(key=lambda pair: pair[0])
    entries = []
    for position, (_, item_id) in enumerate(keyed):
        item = items[item_id]
        geom = geom_keys[item_id]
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
