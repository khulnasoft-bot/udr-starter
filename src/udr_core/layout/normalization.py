# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Layout normalization transforms (B3).

``LayoutReference.reading_order`` is the producer-declared ordinal of
a placement within its item's own ``layout`` list — a hint, never a
document-global order. ``normalize_layout_order`` returns a new
``Document`` with that field populated for placements that lack it.
"""

from __future__ import annotations

from udr_core.models.document import Document
from udr_core.models.elements import DocumentItem


def _normalize_item(item: DocumentItem) -> DocumentItem:
    if not item.layout:
        return item
    refs = [
        ref.model_copy(update={"reading_order": index})
        if ref.reading_order is None
        else ref
        for index, ref in enumerate(item.layout)
    ]
    if all(
        new is old for new, old in zip(refs, item.layout, strict=True)
    ):
        return item
    return item.model_copy(update={"layout": refs})


def normalize_layout_order(document: Document) -> Document:
    """Return a new ``Document`` with per-item ``reading_order`` filled in.

    Producer-supplied values are preserved; only ``None`` entries are
    assigned their index within the item's ``layout`` list.
    """
    items = [_normalize_item(item) for item in document.items]
    if all(
        new is old for new, old in zip(items, document.items, strict=True)
    ):
        return document
    return document.model_copy(update={"items": items})
