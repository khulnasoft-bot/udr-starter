# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Layout regions (B3): flattened placement records per item."""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from udr_core.models.base import UDRModel
from udr_core.models.document import Document
from udr_core.models.layout import BoundingBox


class ItemRegion(UDRModel):
    """One ``LayoutReference`` placement, flattened for analysis."""

    item_id: UUID
    layout_index: int = Field(ge=0)
    page_id: UUID | None = None
    bbox: BoundingBox
    coordinate_space: str
    unit: str


def item_regions(document: Document) -> list[ItemRegion]:
    """Every layout placement in the document, in item order."""
    out: list[ItemRegion] = []
    for item in document.items:
        for index, ref in enumerate(item.layout):
            out.append(
                ItemRegion(
                    item_id=item.id,
                    layout_index=index,
                    page_id=ref.page_id,
                    bbox=ref.bbox,
                    coordinate_space=ref.coordinate_space,
                    unit=ref.unit,
                )
            )
    return out


def page_regions(document: Document, page_id: UUID) -> list[ItemRegion]:
    """Placements on one page, in item order."""
    return [r for r in item_regions(document) if r.page_id == page_id]
