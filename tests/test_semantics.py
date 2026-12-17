# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""B1/B2: canonical inline semantics, annotations, and table grids."""

from __future__ import annotations

from udr_core.models.document import Document
from udr_core.models.elements import (
    DocumentItem,
    SectionItem,
    TableCell,
    TableItem,
    TableRow,
    TextItem,
)
from udr_core.models.inline import TextRun
from udr_core.semantics import (
    canonicalize_runs,
    document_annotations,
    grid_cell,
    grid_for_table,
    normalize_inline,
    runs_text,
)


def _doc(*items: DocumentItem) -> Document:
    return Document(body=[item.id for item in items], items=list(items))


class TestCanonicalizeRuns:
    def test_merges_adjacent_identical(self) -> None:
        runs = [
            TextRun(text="Hello ", bold=True),
            TextRun(text="world", bold=True),
            TextRun(text="!"),
        ]
        out = canonicalize_runs(runs)
        assert [r.text for r in out] == ["Hello world", "!"]
        assert out[0].bold is True

    def test_drops_empty_unannotated(self) -> None:
        runs = [
            TextRun(text=""),
            TextRun(text="x", italic=True),
            TextRun(text="", bold=True),
        ]
        out = canonicalize_runs(runs)
        assert len(out) == 1 and out[0].text == "x"

    def test_keeps_empty_annotated(self) -> None:
        runs = [TextRun(text="", footnote="1"), TextRun(text="after")]
        out = canonicalize_runs(runs)
        assert len(out) == 2
        assert out[0].footnote == "1"

    def test_does_not_merge_different_annotations(self) -> None:
        runs = [
            TextRun(text="a", link="https://x"),
            TextRun(text="b", link="https://y"),
        ]
        assert len(canonicalize_runs(runs)) == 2

    def test_input_not_mutated(self) -> None:
        runs = [TextRun(text="a"), TextRun(text="b")]
        canonicalize_runs(runs)
        assert len(runs) == 2

    def test_text_preserved(self) -> None:
        runs = [TextRun(text="a", bold=True), TextRun(text=""), TextRun(text="b")]
        assert runs_text(canonicalize_runs(runs)) == "ab"


class TestAnnotations:
    def test_text_item_annotations(self) -> None:
        item = TextItem(
            text="see docs",
            runs=[
                TextRun(text="see "),
                TextRun(text="docs", link="https://d.example", link_title="Docs"),
                TextRun(text="", footnote="fn1"),
                TextRun(text="img", image="pic.png", image_alt="A pic"),
            ],
        )
        found = document_annotations(_doc(item))
        kinds = [a.kind for a in found]
        assert kinds == ["link", "footnote", "image"]
        link = found[0]
        assert link.owner_id == item.id
        assert link.container == "runs"
        assert link.run_index == 1
        assert link.start == 4 and link.end == 8
        assert link.target == "https://d.example"
        assert link.title == "Docs"
        assert found[1].target == "fn1"
        assert found[2].target == "pic.png"
        assert found[2].alt_text == "A pic"

    def test_linked_image_yields_two_annotations(self) -> None:
        item = TextItem(
            text="x",
            runs=[TextRun(text="pic", link="https://x", image="p.png")],
        )
        found = document_annotations(_doc(item))
        assert {a.kind for a in found} == {"link", "image"}

    def test_section_title_runs(self) -> None:
        item = SectionItem(title="T", title_runs=[TextRun(text="T", link="https://t")])
        doc = Document(body=[item.id], items=[item])
        found = document_annotations(doc)
        assert len(found) == 1
        assert found[0].container == "title_runs"

    def test_table_cell_runs_offsets(self) -> None:
        cell = TableCell(
            text="ab",
            runs=[TextRun(text="a"), TextRun(text="b", footnote="f")],
        )
        item = TableItem(rows=[TableRow(cells=[cell])])
        found = document_annotations(_doc(item))
        assert len(found) == 1
        ann = found[0]
        assert ann.container == "cell_runs"
        assert ann.row_index == 0 and ann.cell_index == 0
        assert ann.start == 1 and ann.end == 2

    def test_no_runs_no_annotations(self) -> None:
        item = TextItem(text="plain")
        assert document_annotations(_doc(item)) == []


class TestNormalizeInline:
    def test_canonicalizes_document(self) -> None:
        item = TextItem(
            text="ab",
            runs=[TextRun(text="a", bold=True), TextRun(text="b", bold=True)],
        )
        doc = _doc(item)
        out = normalize_inline(doc)
        new_item = out.items[0]
        assert isinstance(new_item, TextItem)
        assert new_item.runs is not None
        assert len(new_item.runs) == 1
        assert new_item.runs[0].text == "ab"
        # Original untouched.
        assert doc.items[0].runs is not None and len(doc.items[0].runs) == 2  # type: ignore[union-attr]


def _table(rows: list[list[TableCell]]) -> TableItem:
    return TableItem(rows=[TableRow(cells=r) for r in rows])


class TestTableGrid:
    def test_simple_grid(self) -> None:
        item = _table(
            [
                [TableCell(text="a"), TableCell(text="b")],
                [TableCell(text="c"), TableCell(text="d")],
            ]
        )
        grid = grid_for_table(item)
        assert grid.row_count == 2 and grid.column_count == 2
        assert grid.cell_at(0, 0).row_index == 0  # type: ignore[union-attr]
        assert grid.cell_at(1, 1).row_index == 1  # type: ignore[union-attr]
        assert grid_cell(item, grid, 1, 0).text == "c"  # type: ignore[union-attr]

    def test_column_span(self) -> None:
        item = _table(
            [
                [TableCell(text="wide", column_span=2), TableCell(text="x")],
                [TableCell(text="a"), TableCell(text="b"), TableCell(text="c")],
            ]
        )
        grid = grid_for_table(item)
        assert grid.column_count == 3
        # Row 0: "wide" covers cols 0-1, "x" at col 2.
        assert grid.cell_at(0, 1).cell_index == 0  # type: ignore[union-attr]
        assert grid.cell_at(0, 2).cell_index == 1  # type: ignore[union-attr]
        # Row 1 places cells at cols 0,1,2.
        assert grid.cell_at(1, 2).cell_index == 2  # type: ignore[union-attr]

    def test_row_span_covers_below(self) -> None:
        item = _table(
            [
                [TableCell(text="tall", row_span=2), TableCell(text="b")],
                [TableCell(text="c")],
            ]
        )
        grid = grid_for_table(item)
        assert grid.row_count == 2 and grid.column_count == 2
        # (1,0) is covered by the row-spanning cell from row 0.
        loc = grid.cell_at(1, 0)
        assert loc is not None and loc.row_index == 0  # type: ignore[union-attr]
        assert not grid.is_origin_position(1, 0)
        # Row 1's only cell lands at column 1.
        assert grid.cell_at(1, 1).row_index == 1  # type: ignore[union-attr]

    def test_ragged_rows(self) -> None:
        item = _table(
            [
                [TableCell(text="a"), TableCell(text="b"), TableCell(text="c")],
                [TableCell(text="d")],
            ]
        )
        grid = grid_for_table(item)
        assert grid.column_count == 3
        loc = grid.cell_at(1, 0)
        assert loc is not None and loc.row_index == 1

    def test_overlap_recorded_as_conflict(self) -> None:
        # Row 0: "a" spans rows 0-1 col 0, "gap" col 1, "b" spans
        # rows 0-1 col 2. Row 1's colspan-2 cell lands at col 1 and
        # its span overruns "b"'s coverage at (1,2) -> conflict.
        item = _table(
            [
                [
                    TableCell(text="a", row_span=2),
                    TableCell(text="gap"),
                    TableCell(text="b", row_span=2),
                ],
                [TableCell(text="c", column_span=2)],
            ]
        )
        grid = grid_for_table(item)
        assert grid.conflicts
        # First placement wins at (1,2).
        assert grid.cell_at(1, 2).cell_index == 2  # type: ignore[union-attr]

    def test_row_span_overruns_row_count(self) -> None:
        item = _table([[TableCell(text="a", row_span=5)]])
        grid = grid_for_table(item)
        assert grid.row_count == 5

    def test_header_indices(self) -> None:
        item = TableItem(
            rows=[
                TableRow(
                    cells=[
                        TableCell(text="h1", is_header=True),
                        TableCell(text="h2", is_header=True),
                    ]
                ),
                TableRow(cells=[TableCell(text="a"), TableCell(text="b")]),
            ],
            header_row_count=1,
        )
        grid = grid_for_table(item)
        assert grid.header_row_indices() == [0]
        # Header cells only occupy row 0; body rows cover the same
        # columns, so no column is entirely header.
        assert grid.header_column_indices(item) == []

        # A column is a header column only when every cell covering it
        # is a header cell.
        item2 = TableItem(
            rows=[
                TableRow(
                    cells=[
                        TableCell(text="h1", is_header=True),
                        TableCell(text="a"),
                    ]
                ),
                TableRow(
                    cells=[
                        TableCell(text="h2", is_header=True),
                        TableCell(text="b"),
                    ]
                ),
            ]
        )
        grid2 = grid_for_table(item2)
        assert grid2.header_column_indices(item2) == [0]
