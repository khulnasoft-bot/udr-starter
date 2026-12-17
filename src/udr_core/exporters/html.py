# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Semantic HTML exporter (M5).

Serializes a ``Document`` to clean HTML5 — no theme, no inline styles.
Sections nest inside ``<section>`` elements so subsection boundaries
survive a re-parse; headings use ``<h1>``–``<h6>`` at the declared
level. Lists become ``<ul>``/``<ol>``, tables ``<table>`` with
``colspan``/``rowspan``, pictures ``<figure><img>``, runs become
``<strong>``/``<em>``/``<u>``/``<s>``/``<code>``/``<a>``. Furniture is
skipped unless ``include_furniture`` is set; namespaced extension items
are emitted as ``<pre class="udr-extension">`` JSON blocks.
"""

from __future__ import annotations

import html as html_mod
import json
from typing import Any, BinaryIO, ClassVar

from udr_core.exporters.base import (
    BaseExporter,
    ExporterOptions,
    item_map,
    iter_children,
)
from udr_core.models.assets import Asset
from udr_core.models.document import Document
from udr_core.models.elements import (
    DocumentItem,
    ExtensionItem,
    GroupItem,
    PictureItem,
    SectionItem,
    TableItem,
    TextItem,
)
from udr_core.models.inline import TextRun
from udr_core.semantics import grid_for_table
from udr_core.urls import safe_image_src, safe_link


def _note_label(item: TextItem) -> str:
    """Stable footnote label for DOM id/link generation."""
    meta = item.metadata
    for key in ("note_id", "footnote_label"):
        value = meta.get(key)
        if value is not None:
            return str(value)
    return str(item.id)


def _note_dom_id(item: TextItem) -> str:
    return f"udr-note-{_note_label(item)}"


def _footnote_id_map(document: Document) -> dict[str, str]:
    """Map footnote labels (as used by ``TextRun.footnote``) to DOM ids."""
    mapping: dict[str, str] = {}
    for item in document.items:
        if isinstance(item, TextItem) and item.role == "footnote":
            dom_id = _note_dom_id(item)
            for key in ("note_id", "footnote_label"):
                value = item.metadata.get(key)
                if value is not None:
                    mapping[str(value)] = dom_id
    return mapping


class HtmlOptions(ExporterOptions):
    fragment: bool = False
    """Emit only the ``<body>`` inner content (no html/head/body shell)."""
    lang: str | None = None
    """``lang`` attribute for the ``<html>`` element (default: document language)."""


def _esc(text: str) -> str:
    return html_mod.escape(text, quote=True)


def _run_html(
    run: TextRun, note_ids: dict[str, str] | None = None
) -> str:
    if run.image is not None:
        src = safe_image_src(run.image)
        if src is None:
            return _esc(run.image_alt or "")
        alt = _esc(run.image_alt or "")
        return f'<img src="{_esc(src)}" alt="{alt}">'
    text = _esc(run.text)
    if run.code:
        return f"<code>{text}</code>"
    if run.link is not None:
        href = safe_link(run.link)
        if href is not None:
            title = (
                f' title="{_esc(run.link_title)}"' if run.link_title else ""
            )
            text = f'<a href="{_esc(href)}"{title}>{text}</a>'
    if run.bold:
        text = f"<strong>{text}</strong>"
    if run.italic:
        text = f"<em>{text}</em>"
    if run.strike:
        text = f"<s>{text}</s>"
    if run.underline:
        text = f"<u>{text}</u>"
    if run.footnote:
        label = _esc(run.footnote)
        target = (note_ids or {}).get(run.footnote)
        if target is not None:
            text = (
                f'{text}<sup><a class="udr-footnote-ref" '
                f'href="#{_esc(target)}">[{label}]</a></sup>'
            )
        else:
            text = f"{text}<sup>[{label}]</sup>"
    return text


def inline_html(
    text: str,
    runs: list[TextRun] | None,
    note_ids: dict[str, str] | None = None,
) -> str:
    if not runs:
        return _esc(text)
    return "".join(_run_html(run, note_ids) for run in runs)


_FURNITURE_TAGS = {
    "header": "header",
    "footer": "footer",
    "page_background": "div",
    "margin": "div",
    "floating": "div",
}


class HtmlExporter(BaseExporter[HtmlOptions]):
    """Export a ``Document`` as semantic HTML5."""

    name: ClassVar[str] = "html"
    options_model: ClassVar[type[HtmlOptions]] = HtmlOptions

    def export(
        self,
        document: Document,
        destination: BinaryIO,
        *,
        options: HtmlOptions,
    ) -> None:
        by_id = item_map(document)
        assets = {asset.id: asset for asset in document.assets}
        self._note_ids = _footnote_id_map(document)
        body: list[str] = []
        self._emit_roots(document.body, by_id, assets, options, body)
        for root_id in document.unplaced:
            item = by_id.get(root_id)
            if item is not None:
                self._emit_item(item, by_id, assets, options, body)
        if options.include_furniture:
            for root_id in document.furniture:
                item = by_id.get(root_id)
                if item is not None:
                    self._emit_furniture(item, by_id, assets, options, body)
        content = "\n".join(body)
        if options.fragment:
            payload = content + "\n"
        else:
            lang = options.lang or document.language or ""
            lang_attr = f' lang="{_esc(lang)}"' if lang else ""
            title = _esc(document.title or "")
            payload = (
                "<!DOCTYPE html>\n"
                f'<html{lang_attr}>\n<head>\n<meta charset="utf-8">\n'
                f"<title>{title}</title>\n</head>\n<body>\n"
                f"{content}\n</body>\n</html>\n"
            )
        destination.write(payload.encode("utf-8"))

    def _inline(self, text: str, runs: list[TextRun] | None) -> str:
        return inline_html(text, runs, self._note_ids)

    # -- emission ----------------------------------------------------------

    def _emit_roots(
        self,
        ids: list[Any],
        by_id: dict[Any, DocumentItem],
        assets: dict[str, Asset],
        options: HtmlOptions,
        out: list[str],
    ) -> None:
        for item_id in ids:
            item = by_id.get(item_id)
            if item is not None:
                self._emit_item(item, by_id, assets, options, out)

    def _emit_item(
        self,
        item: DocumentItem,
        by_id: dict[Any, DocumentItem],
        assets: dict[str, Asset],
        options: HtmlOptions,
        out: list[str],
    ) -> None:
        if isinstance(item, SectionItem):
            self._emit_section(item, by_id, assets, options, out)
        elif isinstance(item, TextItem):
            self._emit_text(item, out)
        elif isinstance(item, TableItem):
            out.append(self._table(item))
        elif isinstance(item, PictureItem):
            out.append(self._picture(item, assets))
        elif isinstance(item, GroupItem):
            self._emit_group(item, by_id, assets, options, out)
        elif isinstance(item, ExtensionItem):
            data = json.dumps(item.data, ensure_ascii=False, sort_keys=True)
            out.append(
                f'<!-- udr:extension {item.plugin}.{item.name} '
                f'v{item.version} -->\n'
                f'<pre class="udr-extension" data-plugin="{_esc(item.plugin)}"'
                f' data-name="{_esc(item.name)}"'
                f' data-version="{_esc(item.version)}">'
                f"<code>{_esc(data)}</code></pre>"
            )

    def _emit_section(
        self,
        item: SectionItem,
        by_id: dict[Any, DocumentItem],
        assets: dict[str, Asset],
        options: HtmlOptions,
        out: list[str],
    ) -> None:
        level = min(max(item.level, 1), 6)
        inner: list[str] = []
        for child in iter_children(item, by_id):
            self._emit_item(child, by_id, assets, options, inner)
        heading = ""
        if item.title is not None or item.title_runs is not None:
            heading = (
                f"<h{level}>{self._inline(item.title or '', item.title_runs)}"
                f"</h{level}>\n"
            )
        # <div> is transparent to the HTML parser (unlike <section>,
        # which would add a generic GroupItem on re-import) while still
        # scoping the section's children for correct nesting.
        out.append(f"<div>\n{heading}{chr(10).join(inner)}</div>")

    def _emit_text(self, item: TextItem, out: list[str]) -> None:
        if item.role == "heading" and item.heading_level is not None:
            level = min(max(item.heading_level, 1), 6)
            out.append(
                f"<h{level}>{self._inline(item.text, item.runs)}</h{level}>"
            )
            return
        if item.role == "title":
            out.append(f"<h1>{self._inline(item.text, item.runs)}</h1>")
            return
        if item.role == "quote":
            inner = [
                f"<p>{self._inline(item.text, item.runs)}</p>"
            ]
            out.append(f"<blockquote>{''.join(inner)}</blockquote>")
            return
        if item.role == "footnote":
            label = _note_label(item)
            out.append(
                f'<aside class="footnote" id="{_esc(_note_dom_id(item))}" '
                f'data-note-id="{_esc(label)}">'
                f"<p>{self._inline(item.text, item.runs)}</p></aside>"
            )
            return
        if item.role == "caption":
            out.append(
                f'<p class="caption">{self._inline(item.text, item.runs)}</p>'
            )
            return
        out.append(f"<p>{self._inline(item.text, item.runs)}</p>")

    def _emit_group(
        self,
        item: GroupItem,
        by_id: dict[Any, DocumentItem],
        assets: dict[str, Asset],
        options: HtmlOptions,
        out: list[str],
    ) -> None:
        if item.role == "list":
            out.append(self._list(item, by_id, assets, options))
            return
        inner: list[str] = []
        for child in iter_children(item, by_id):
            self._emit_item(child, by_id, assets, options, inner)
        joined = "".join(inner)
        if item.metadata.get("blockquote"):
            out.append(f"<blockquote>{joined}</blockquote>")
        elif item.role == "figure":
            out.append(f"<figure>{joined}</figure>")
        else:
            out.append(joined)

    def _list(
        self,
        item: GroupItem,
        by_id: dict[Any, DocumentItem],
        assets: dict[str, Asset],
        options: HtmlOptions,
    ) -> str:
        ordered = item.metadata.get("list_style") == "ordered"
        tag = "ol" if ordered else "ul"
        try:
            start = int(item.metadata.get("start") or 1)
        except (TypeError, ValueError):
            start = 1
        start_attr = f' start="{start}"' if ordered and start != 1 else ""
        parts = [f"<{tag}{start_attr}>"]
        for child in iter_children(item, by_id):
            parts.append(self._list_item(child, by_id, assets, options))
        parts.append(f"</{tag}>")
        return "".join(parts)

    def _list_item(
        self,
        child: DocumentItem,
        by_id: dict[Any, DocumentItem],
        assets: dict[str, Asset],
        options: HtmlOptions,
    ) -> str:
        inner: list[str] = []
        if isinstance(child, TextItem):
            task = child.metadata.get("task_state")
            checkbox = ""
            if task == "checked":
                checkbox = '<input type="checkbox" checked disabled> '
            elif task == "unchecked":
                checkbox = '<input type="checkbox" disabled> '
            inner.append(
                f"<p>{checkbox}{self._inline(child.text, child.runs)}</p>"
            )
        elif isinstance(child, GroupItem):
            if child.metadata.get("list_item") or child.role == "generic":
                for sub in iter_children(child, by_id):
                    self._emit_item(sub, by_id, assets, options, inner)
            else:
                self._emit_item(child, by_id, assets, options, inner)
        else:
            self._emit_item(child, by_id, assets, options, inner)
        return f"<li>{''.join(inner)}</li>"

    def _table(self, item: TableItem) -> str:
        parts = ["<table>"]
        if item.caption:
            parts.append(f"<caption>{_esc(item.caption)}</caption>")
        aligns = item.metadata.get("column_align") or []
        # Resolved grid gives true cell positions for scope attributes.
        grid = grid_for_table(item)
        header_cols = set(grid.header_column_indices(item))
        header_rows = set(grid.header_row_indices())
        loc_by_cell = {
            (loc.row_index, loc.cell_index): loc for loc in grid.locations
        }
        for row_index, row in enumerate(item.rows):
            in_header = row_index in header_rows
            if row_index == 0 and in_header:
                parts.append("<thead>")
            elif row_index == item.header_row_count:
                parts.append("</thead><tbody>")
            parts.append("<tr>")
            for cell_index, cell in enumerate(row.cells):
                loc = loc_by_cell.get((row_index, cell_index))
                col = loc.column if loc is not None else cell_index
                tag = "th" if cell.is_header or in_header else "td"
                attrs = ""
                if tag == "th":
                    # Header-row cells head their column; row-header
                    # cells (header columns) head their row.
                    scope = (
                        "col"
                        if in_header or col not in header_cols
                        else "row"
                    )
                    attrs += f' scope="{scope}"'
                if cell.column_span > 1:
                    attrs += f' colspan="{cell.column_span}"'
                if cell.row_span > 1:
                    attrs += f' rowspan="{cell.row_span}"'
                align = (
                    aligns[col]
                    if col < len(aligns) and aligns[col]
                    else None
                )
                if align:
                    attrs += f' align="{_esc(str(align))}"'
                parts.append(
                    f"<{tag}{attrs}>{self._inline(cell.text, cell.runs)}</{tag}>"
                )
            parts.append("</tr>")
        if item.header_row_count:
            if item.header_row_count >= len(item.rows):
                parts.append("</thead>")
            else:
                parts.append("</tbody>")
        parts.append("</table>")
        return "".join(parts)

    def _picture(self, item: PictureItem, assets: dict[str, Asset]) -> str:
        asset = assets.get(item.asset_id)
        uri = (asset.uri if asset is not None else None) or item.asset_id
        src = safe_image_src(uri)
        alt = _esc(item.alt_text or "")
        img = f'<img src="{_esc(src)}" alt="{alt}">' if src else ""
        caption = item.caption
        if not caption:
            # Bare <img> reparses to a bare PictureItem; <figure>
            # would add a GroupItem wrapper on re-import.
            return img
        return (
            f"<figure>{img}<figcaption>{_esc(caption)}</figcaption>"
            "</figure>"
        )

    def _emit_furniture(
        self,
        item: DocumentItem,
        by_id: dict[Any, DocumentItem],
        assets: dict[str, Asset],
        options: HtmlOptions,
        out: list[str],
    ) -> None:
        layer = getattr(item, "layer", "body")
        tag = _FURNITURE_TAGS.get(layer, "div")
        inner: list[str] = []
        self._emit_item(item, by_id, assets, options, inner)
        if tag in {"header", "footer"}:
            attr = ""
        else:
            attr = (
                f' class="udr-furniture" data-layer="{_esc(layer)}"'
            )
        out.append(f"<{tag}{attr}>{''.join(inner)}</{tag}>")
