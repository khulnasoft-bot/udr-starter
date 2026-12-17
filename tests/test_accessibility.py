# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""B4/B5: accessibility audit, HTML a11y output, PDF /Lang."""

from __future__ import annotations

import io

from udr_core.accessibility import (
    A11ySeverity,
    FindingCode,
    audit_document,
)
from udr_core.exporters.html import HtmlExporter, HtmlOptions
from udr_core.models.assets import Asset
from udr_core.models.document import Document
from udr_core.models.elements import (
    PictureItem,
    SectionItem,
    TableCell,
    TableItem,
    TableRow,
    TextItem,
)
from udr_core.models.inline import TextRun
from udr_core.renderers.pdf import render_pdf


def _doc(
    *items: object,
    language: str | None = "en",
    title: str | None = "T",
    **kwargs: object,
) -> Document:
    return Document(
        items=list(items),  # type: ignore[arg-type]
        body=[i.id for i in items],  # type: ignore[union-attr]
        language=language,
        title=title,
        **kwargs,
    )


def _export(document: Document) -> str:
    buf = io.BytesIO()
    HtmlExporter().export(document, buf, options=HtmlOptions())
    return buf.getvalue().decode("utf-8")


class TestAuditDocumentLevel:
    def test_clean_document_has_no_errors(self) -> None:
        item = TextItem(text="Hello")
        doc = _doc(item, language="en", title="T")
        report = audit_document(doc)
        assert report.ok
        assert report.findings == []

    def test_missing_language_and_title(self) -> None:
        item = TextItem(text="Hello")
        report = audit_document(_doc(item, language=None, title=None))
        codes = {f.code for f in report.findings}
        assert FindingCode.MISSING_LANGUAGE in codes
        assert FindingCode.MISSING_TITLE in codes
        assert report.ok  # warnings/infos only


class TestAuditItems:
    def test_picture_without_alt(self) -> None:
        pic = PictureItem(asset_id="a1")
        doc = Document(
            items=[pic],
            assets=[Asset(id="a1", uri="pic.png", media_type="image/png")],
            body=[pic.id],
            language="en",
            title="T",
        )
        report = audit_document(doc)
        assert any(f.code == FindingCode.IMAGE_WITHOUT_ALT for f in report.findings)

    def test_picture_with_alt_clean(self) -> None:
        pic = PictureItem(asset_id="a1", alt_text="A cat")
        doc = Document(
            items=[pic],
            assets=[Asset(id="a1", uri="pic.png", media_type="image/png")],
            body=[pic.id],
            language="en",
            title="T",
        )
        assert audit_document(doc).findings == []

    def test_inline_image_without_alt(self) -> None:
        item = TextItem(
            text="x",
            runs=[TextRun(text="", image="pic.png")],
        )
        report = audit_document(_doc(item, language="en"))
        assert any(f.code == FindingCode.IMAGE_WITHOUT_ALT for f in report.findings)

    def test_empty_link_text(self) -> None:
        item = TextItem(
            text="x",
            runs=[TextRun(text="", link="https://x")],
        )
        report = audit_document(_doc(item, language="en"))
        assert any(f.code == FindingCode.EMPTY_LINK_TEXT for f in report.findings)

    def test_linked_image_is_not_empty_link(self) -> None:
        item = TextItem(
            text="x",
            runs=[TextRun(text="", link="https://x", image="p.png", image_alt="p")],
        )
        report = audit_document(_doc(item, language="en"))
        assert not any(f.code == FindingCode.EMPTY_LINK_TEXT for f in report.findings)

    def test_heading_level_skip(self) -> None:
        h1 = TextItem(text="T", role="title")
        h3 = TextItem(text="S", role="heading", heading_level=3)
        doc = _doc(h1, h3, language="en")
        report = audit_document(doc)
        skips = report.by_code(FindingCode.HEADING_LEVEL_SKIP)
        assert len(skips) == 1
        assert skips[0].item_id == h3.id

    def test_no_skip_for_sequential_headings(self) -> None:
        h1 = TextItem(text="T", role="title")
        h2 = TextItem(text="S", role="heading", heading_level=2)
        doc = _doc(h1, h2, language="en")
        assert audit_document(doc).by_code(FindingCode.HEADING_LEVEL_SKIP) == []

    def test_section_levels_count(self) -> None:
        s1 = SectionItem(title="A", level=1)
        s3 = SectionItem(title="B", level=3)
        doc = Document(
            items=[s1, s3], body=[s1.id, s3.id], language="en", title="T"
        )
        report = audit_document(doc)
        assert report.by_code(FindingCode.HEADING_LEVEL_SKIP)

    def test_empty_heading_is_error(self) -> None:
        h = TextItem(text="  ", role="heading", heading_level=1)
        report = audit_document(_doc(h, language="en"))
        errs = [f for f in report.findings if f.severity == A11ySeverity.ERROR]
        assert any(f.code == FindingCode.EMPTY_HEADING for f in errs)
        assert not report.ok

    def test_table_without_headers_info(self) -> None:
        table = TableItem(rows=[TableRow(cells=[TableCell(text="a")])])
        report = audit_document(_doc(table, language="en"))
        infos = report.by_code(FindingCode.TABLE_WITHOUT_HEADERS)
        assert infos and infos[0].severity == A11ySeverity.INFO

    def test_table_with_header_clean(self) -> None:
        table = TableItem(
            rows=[
                TableRow(cells=[TableCell(text="h", is_header=True)]),
                TableRow(cells=[TableCell(text="a")]),
            ],
            header_row_count=1,
        )
        assert audit_document(_doc(table, language="en")).findings == []

    def test_unresolved_footnote(self) -> None:
        item = TextItem(
            text="x",
            runs=[TextRun(text="", footnote="9")],
        )
        note = TextItem(
            text="note", role="footnote", metadata={"footnote_label": "1"}
        )
        doc = Document(
            items=[item, note],
            body=[item.id, note.id],
            language="en",
            title="T",
        )
        report = audit_document(doc)
        assert any(f.code == FindingCode.UNRESOLVED_FOOTNOTE for f in report.findings)

    def test_resolved_footnote_clean(self) -> None:
        item = TextItem(
            text="x",
            runs=[TextRun(text="", footnote="1")],
        )
        note = TextItem(
            text="note", role="footnote", metadata={"footnote_label": "1"}
        )
        doc = Document(
            items=[item, note],
            body=[item.id, note.id],
            language="en",
            title="T",
        )
        assert audit_document(doc).findings == []


class TestHtmlAccessibility:
    def test_th_scope_col_for_header_rows(self) -> None:
        table = TableItem(
            rows=[
                TableRow(
                    cells=[
                        TableCell(text="H1", is_header=True),
                        TableCell(text="H2", is_header=True),
                    ]
                ),
                TableRow(cells=[TableCell(text="a"), TableCell(text="b")]),
            ],
            header_row_count=1,
        )
        html = _export(_doc(table))
        assert 'scope="col"' in html
        assert "<th" in html

    def test_th_scope_row_for_header_columns(self) -> None:
        table = TableItem(
            rows=[
                TableRow(
                    cells=[
                        TableCell(text="r1", is_header=True),
                        TableCell(text="a"),
                    ]
                ),
                TableRow(
                    cells=[
                        TableCell(text="r2", is_header=True),
                        TableCell(text="b"),
                    ]
                ),
            ]
        )
        html = _export(_doc(table))
        assert 'scope="row"' in html

    def test_footnote_ref_links_to_note(self) -> None:
        para = TextItem(
            text="see note",
            runs=[TextRun(text="see "), TextRun(text="", footnote="1")],
        )
        note = TextItem(
            text="the note",
            role="footnote",
            metadata={"footnote_label": "1"},
        )
        html = _export(_doc(para, note))
        assert 'href="#udr-note-1"' in html
        assert 'id="udr-note-1"' in html
        assert "udr-footnote-ref" in html

    def test_unresolved_footnote_still_renders(self) -> None:
        para = TextItem(
            text="x", runs=[TextRun(text="", footnote="zzz")]
        )
        html = _export(_doc(para))
        assert "<sup>[zzz]</sup>" in html


class TestPdfLanguage:
    def test_lang_in_catalog(self) -> None:
        doc = _doc(TextItem(text="hi"), language="en-US", title="T")
        pdf = render_pdf(doc)
        assert b"/Lang (en-US)" in pdf

    def test_no_lang_when_absent(self) -> None:
        doc = _doc(TextItem(text="hi"), language=None)
        pdf = render_pdf(doc)
        assert b"/Lang" not in pdf

    def test_language_option_overrides(self) -> None:
        doc = _doc(TextItem(text="hi"), language="en")
        pdf = render_pdf(doc, options={"language": "fr"})
        assert b"/Lang (fr)" in pdf
