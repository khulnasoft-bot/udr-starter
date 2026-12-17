# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""UDR semantics → web/accessibility mappings (B4).

Data-only reference table documenting how each built-in item ``role``
and ``TextItem.role`` is expected to surface in accessible output
(HTML element, ARIA role, PDF structure type). Exporters implement
these mappings; the audit uses them to reason about structure.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RoleSemantics:
    """How one UDR role is expected to be exposed to assistive tech."""

    html_element: str
    aria_role: str | None
    pdf_structure: str
    notes: str = ""


#: ``GroupItem.role`` / container semantics.
ITEM_ROLE_SEMANTICS: dict[str, RoleSemantics] = {
    "generic": RoleSemantics("div", None, "Div", "transparent container"),
    "list": RoleSemantics("ul/ol", "list", "L", "list semantics via children"),
    "figure": RoleSemantics(
        "figure", "figure", "Figure",
        "requires figcaption or alt text on the image",
    ),
    "table_group": RoleSemantics(
        "div", None, "Div", "groups related tables; not a data table"
    ),
    "columns": RoleSemantics(
        "div", None, "Div",
        "visual columns must not imply reading order",
    ),
    "other": RoleSemantics("div", None, "Div", "unclassified grouping"),
}

#: ``TextItem.role`` semantics (block-level text roles).
TEXT_ROLE_SEMANTICS: dict[str, RoleSemantics] = {
    "paragraph": RoleSemantics("p", None, "P"),
    "title": RoleSemantics("h1", "doc-title", "H1"),
    "heading": RoleSemantics("hN", "heading", "Hn", "N = heading_level"),
    "caption": RoleSemantics(
        "figcaption/p", None, "Caption",
        "should be associated with its figure/table",
    ),
    "footnote": RoleSemantics(
        "aside", "doc-footnote", "Note",
        "must be referenceable from its footnote run",
    ),
    "quote": RoleSemantics("blockquote", "blockquote", "BlockQuote"),
    "list_item": RoleSemantics("li", "listitem", "LI"),
    "other": RoleSemantics("p", None, "P"),
}

__all__ = ["ITEM_ROLE_SEMANTICS", "RoleSemantics", "TEXT_ROLE_SEMANTICS"]
