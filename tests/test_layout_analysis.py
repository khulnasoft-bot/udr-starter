# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""B3: reading order, regions, spatial relations, layout normalization."""

from __future__ import annotations

from uuid import uuid4

from udr_core.layout import (
    compute_reading_order,
    item_regions,
    normalize_layout_order,
    page_regions,
    spatial_relations,
    tree_order,
)
from udr_core.models.document import Document
from udr_core.models.elements import (
    GroupItem,
    SectionItem,
    TextItem,
)
from udr_core.models.layout import (
    BoundingBox,
    LayoutReference,
    Page,
)


def _page(number: int = 1) -> Page:
    return Page(id=uuid4(), page_number=number, width=612, height=792)


def _ref(
    page: Page, x: float, y: float, w: float = 100, h: float = 20
) -> LayoutReference:
    return LayoutReference(
        page_id=page.id,
        bbox=BoundingBox(x=x, y=y, width=w, height=h),
        coordinate_space="page",
        unit="pt",
    )


def _text(
    text: str, *refs: LayoutReference, layer: str = "body"
) -> TextItem:
    return TextItem(text=text, layer=layer, layout=list(refs))


class TestTreeOrder:
    def test_dfs_body_then_furniture_then_unplaced(self) -> None:
        leaf1 = _text("leaf1")
        leaf2 = _text("leaf2")
        section = SectionItem(title="s", children=[leaf1.id, leaf2.id])
        furn = _text("furn", layer="header")
        loose = _text("loose")
        doc = Document(
            items=[section, leaf1, leaf2, furn, loose],
            body=[section.id],
            furniture=[furn.id],
            unplaced=[loose.id],
        )
        assert tree_order(doc) == [
            section.id,
            leaf1.id,
            leaf2.id,
            furn.id,
            loose.id,
        ]

    def test_group_children_in_order(self) -> None:
        a = _text("a")
        b = _text("b")
        group = GroupItem(children=[b.id, a.id])
        doc = Document(items=[group, a, b], body=[group.id])
        assert tree_order(doc) == [group.id, b.id, a.id]


class TestReadingOrder:
    def test_geometry_sorts_by_page_y_x(self) -> None:
        page = _page(1)
        top = _text("top", _ref(page, 50, 50))
        bottom = _text("bottom", _ref(page, 50, 500))
        doc = Document(items=[bottom, top], pages=[page], body=[bottom.id, top.id])
        result = compute_reading_order(doc)
        assert result.sorted_ids() == [top.id, bottom.id]
        # Tree order preserved in tree_index.
        entries = {e.item_id: e for e in result.entries}
        assert entries[top.id].order == 0
        assert entries[top.id].tree_index == 1
        assert entries[top.id].page_number == 1

    def test_page_number_primary(self) -> None:
        p1, p2 = _page(1), _page(2)
        later_page_top = _text("p2top", _ref(p2, 50, 10))
        first_page_bottom = _text("p1bottom", _ref(p1, 50, 700))
        doc = Document(
            items=[later_page_top, first_page_bottom],
            pages=[p1, p2],
            body=[later_page_top.id, first_page_bottom.id],
        )
        assert compute_reading_order(doc).sorted_ids() == [
            first_page_bottom.id,
            later_page_top.id,
        ]

    def test_no_geometry_keeps_tree_order_and_trails(self) -> None:
        page = _page(1)
        placed = _text("placed", _ref(page, 0, 0))
        plain = _text("plain")
        doc = Document(items=[plain, placed], pages=[page], body=[plain.id, placed.id])
        result = compute_reading_order(doc)
        # Geometric item first despite later tree position.
        assert result.sorted_ids() == [placed.id, plain.id]
        entries = {e.item_id: e for e in result.entries}
        assert entries[plain.id].page_number is None
        assert entries[plain.id].placement_count == 0

    def test_pure_tree_document(self) -> None:
        a = _text("a")
        b = _text("b")
        doc = Document(items=[a, b], body=[a.id, b.id])
        result = compute_reading_order(doc)
        assert result.sorted_ids() == [a.id, b.id]

    def test_order_of(self) -> None:
        a = _text("a")
        doc = Document(items=[a], body=[a.id])
        result = compute_reading_order(doc)
        assert result.order_of(a.id) == 0
        assert result.order_of(uuid4()) is None


class TestRegions:
    def test_item_regions_flatten(self) -> None:
        page = _page(1)
        item = _text("x", _ref(page, 1, 2), _ref(page, 3, 4))
        doc = Document(items=[item], pages=[page], body=[item.id])
        regions = item_regions(doc)
        assert len(regions) == 2
        assert regions[0].layout_index == 0
        assert regions[0].page_id == page.id
        assert regions[0].bbox.x == 1
        assert page_regions(doc, page.id) == regions
        assert page_regions(doc, uuid4()) == []


class TestSpatialRelations:
    def _doc_two(self):
        page = _page(1)
        outer = _text("outer", _ref(page, 0, 0, 200, 200))
        inner = _text("inner", _ref(page, 50, 50, 50, 50))
        sibling = _text("sib", _ref(page, 400, 400, 50, 50))
        doc = Document(
            items=[outer, inner, sibling],
            pages=[page],
            body=[outer.id, inner.id, sibling.id],
        )
        return doc, outer, inner, sibling, page

    def test_contains(self) -> None:
        doc, outer, inner, _s, _p = self._doc_two()
        rels = spatial_relations(doc)
        contains = [r for r in rels if r.kind.value == "contains"]
        assert len(contains) == 1
        assert contains[0].a_item_id == outer.id
        assert contains[0].b_item_id == inner.id

    def test_precedes_for_disjoint_flow(self) -> None:
        doc, _outer, inner, sibling, _p = self._doc_two()
        rels = spatial_relations(doc)
        kinds = {(r.a_item_id, r.b_item_id, r.kind.value) for r in rels}
        # Reading order is outer -> inner -> sibling; outer/inner
        # intersect so only the disjoint inner -> sibling pair precedes.
        assert (inner.id, sibling.id, "precedes") in kinds
        assert not any(k == "precedes" and a == _outer.id for a, _b, k in kinds)

    def test_no_relations_across_pages(self) -> None:
        p1, p2 = _page(1), _page(2)
        a = _text("a", _ref(p1, 0, 0, 100, 100))
        b = _text("b", _ref(p2, 0, 0, 100, 100))
        doc = Document(items=[a, b], pages=[p1, p2], body=[a.id, b.id])
        assert spatial_relations(doc) == []

    def test_self_placements_never_relate(self) -> None:
        page = _page(1)
        item = _text("x", _ref(page, 0, 0, 100, 100), _ref(page, 10, 10, 50, 50))
        doc = Document(items=[item], pages=[page], body=[item.id])
        assert spatial_relations(doc) == []


class TestNormalizeLayoutOrder:
    def test_fills_missing_reading_order(self) -> None:
        page = _page(1)
        item = _text("x", _ref(page, 0, 0), _ref(page, 1, 1))
        doc = Document(items=[item], pages=[page], body=[item.id])
        out = normalize_layout_order(doc)
        new_item = out.items[0]
        assert [r.reading_order for r in new_item.layout] == [0, 1]
        # Original untouched.
        assert [r.reading_order for r in doc.items[0].layout] == [None, None]

    def test_preserves_existing(self) -> None:
        page = _page(1)
        ref = _ref(page, 0, 0).model_copy(update={"reading_order": 7})
        item = _text("x", ref, _ref(page, 1, 1))
        doc = Document(items=[item], pages=[page], body=[item.id])
        out = normalize_layout_order(doc)
        assert [r.reading_order for r in out.items[0].layout] == [7, 1]
