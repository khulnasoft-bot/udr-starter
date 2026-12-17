# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Tests for the analysis package (B6–B9) and column detection."""

from __future__ import annotations

from uuid import uuid4

from udr_core import (
    BoundingBox,
    Document,
    LayoutReference,
    Page,
    ProvenanceRecord,
    Source,
    TextItem,
    TextRun,
    assess_quality,
    column_reading_order,
    compare_documents,
    confidence_report,
    detect_columns,
    diff_documents,
)


def _doc(*texts: str, language: str | None = "en", title: str | None = "T") -> Document:
    items = [TextItem(text=t) for t in texts]
    return Document(
        title=title,
        language=language,
        items=items,
        body=[i.id for i in items],
    )


def _page() -> Page:
    return Page(id=uuid4(), page_number=1, width=600.0, height=800.0)


def _placed(text: str, page: Page, *, x: float, y: float) -> TextItem:
    return TextItem(
        text=text,
        layout=[
            LayoutReference(
                page_id=page.id,
                coordinate_space="page",
                bbox=BoundingBox(x=x, y=y, width=100.0, height=12.0),
            )
        ],
    )


class TestDiffDocuments:
    def test_identical_documents(self):
        a = _doc("hello", "world")
        b = _doc("hello", "world")
        diff = diff_documents(a, b)
        assert diff.identical
        assert diff.before_count == 2 and diff.after_count == 2

    def test_added_removed(self):
        a = _doc("keep", "drop")
        b = _doc("keep", "new")
        diff = diff_documents(a, b)
        assert "drop" in diff.removed
        assert "new" in diff.added
        assert not diff.changed

    def test_changed_metadata(self):
        a = TextItem(text="same")
        b = TextItem(text="same", metadata={"k": "v"})
        diff = diff_documents(
            Document(items=[a], body=[a.id]), Document(items=[b], body=[b.id])
        )
        assert len(diff.changed) == 1
        assert diff.changed[0].kind == "text"
        assert not diff.identical

    def test_duplicate_signatures_pair_in_order(self):
        a = _doc("x", "x")
        b = _doc("x", "x", "x")
        diff = diff_documents(a, b)
        assert diff.added_count == 1
        assert diff.removed_count == 0


class TestAssessQuality:
    def test_clean_document(self):
        item = TextItem(
            text="hi",
            provenance=[ProvenanceRecord(source_id="s1")],
        )
        report = assess_quality(
            Document(
                items=[item],
                body=[item.id],
                title="t",
                sources=[Source(id="s1")],
            )
        )
        assert report.scores["provenance"] == 1.0
        assert all(f.severity != "warning" for f in report.findings)

    def test_missing_provenance_and_layout(self):
        page = _page()
        item = TextItem(
            text="hi",
            layout=[
                LayoutReference(
                    page_id=page.id,
                    coordinate_space="page",
                    bbox=BoundingBox(x=0, y=0, width=10, height=10),
                )
            ],
        )
        doc = Document(items=[item], pages=[page], body=[item.id])
        report = assess_quality(doc)
        codes = {f.code for f in report.findings}
        assert "missing_provenance" in codes
        assert report.scores["provenance"] == 0.0

    def test_runs_coverage(self):
        with_runs = TextItem(text="hi", runs=[TextRun(text="hi")])
        without = TextItem(text="ho")
        items = [with_runs, without]
        report = assess_quality(
            Document(items=items, body=[i.id for i in items])
        )
        assert report.scores["inline_runs"] == 0.5

    def test_empty_text_item_reported(self):
        report = assess_quality(_doc("  "))
        assert any(
            f.code == "empty_text_items" for f in report.findings
        )


class TestConfidenceReport:
    def test_no_declared_confidence(self):
        doc = _doc("a")
        report = confidence_report(doc)
        assert not report.has_evidence
        assert report.declared_mean is None
        assert report.declared_count == 0

    def test_declared_confidence_aggregated(self):
        items = [
            TextItem(
                text="a",
                provenance=[
                    ProvenanceRecord(
                        source_id="s", confidence=0.8
                    )
                ],
            ),
            TextItem(
                text="b",
                provenance=[
                    ProvenanceRecord(
                        source_id="s", confidence=0.4
                    )
                ],
            ),
        ]
        report = confidence_report(
            Document(
                items=items,
                body=[i.id for i in items],
                sources=[Source(id="s")],
            )
        )
        assert report.has_evidence
        assert abs(report.declared_mean - 0.6) < 1e-9
        assert report.declared_count == 2
        assert report.coverage == 1.0
        assert report.quality.item_count == 2


class TestCompareDocuments:
    def test_identical_scores_one(self):
        a = _doc("same text", "more")
        report = compare_documents(a, _doc("same text", "more"))
        assert report.score == 1.0
        assert report.text_similarity == 1.0

    def test_divergent_text_lowers_score(self):
        a = _doc("alpha beta gamma")
        b = _doc("completely different words here")
        report = compare_documents(a, b)
        assert report.text_similarity < 0.5
        assert report.score < 1.0

    def test_item_and_table_count_deltas(self):
        a = _doc("one")
        b = _doc("one", "two", "three")
        report = compare_documents(a, b)
        assert report.item_count_delta == 2


class TestColumnDetection:
    def test_two_columns_detected(self):
        page = _page()
        left = [
            _placed(f"L{i}", page, x=50.0, y=50.0 + i * 20.0)
            for i in range(3)
        ]
        right = [
            _placed(f"R{i}", page, x=400.0, y=50.0 + i * 20.0)
            for i in range(3)
        ]
        all_items = [*left, *right]
        doc = Document(
            items=all_items,
            pages=[page],
            body=[i.id for i in all_items],
        )
        columns = detect_columns(doc)
        assert len(columns) == 2
        assert columns[0].x1 <= columns[1].x0

    def test_single_column_when_no_gutter(self):
        page = _page()
        items = [
            _placed(f"t{i}", page, x=50.0, y=50.0 + i * 20.0)
            for i in range(3)
        ]
        doc = Document(items=items, pages=[page], body=[i.id for i in items])
        columns = detect_columns(doc)
        assert len(columns) == 1

    def test_column_reading_order_reads_down_columns(self):
        """Interleaved y-coords across columns order column-wise."""
        page = _page()
        # Left column lines and right column lines at same y values —
        # pure (y, x) order would interleave them.
        left_top = _placed("L-top", page, x=50.0, y=50.0)
        right_top = _placed("R-top", page, x=400.0, y=50.0)
        left_bottom = _placed("L-bottom", page, x=50.0, y=200.0)
        right_bottom = _placed("R-bottom", page, x=400.0, y=60.0)
        items=[right_bottom, left_bottom, right_top, left_top]
        doc = Document(items=items, pages=[page], body=[i.id for i in items])
        result = column_reading_order(doc)
        ids = [str(e.item_id) for e in result.entries]
        texts = {
            str(i.id): i.text for i in doc.items
        }
        ordered_texts = [texts[i] for i in ids]
        # Left column finishes before right column starts.
        assert ordered_texts.index("L-bottom") < ordered_texts.index(
            "R-top"
        )

    def test_unplaced_items_come_last(self):
        page = _page()
        placed = _placed("p", page, x=50.0, y=50.0)
        loose = TextItem(text="loose")
        doc = Document(items=[loose, placed], pages=[page], body=[loose.id, placed.id])
        result = column_reading_order(doc)
        assert result.entries[-1].item_id == loose.id
