# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Layout analysis: reading order, regions, and spatial relations.

These modules derive canonical *views* over ``LayoutReference``
placements — they never mutate the document. See
``docs/ISSUES_M17_SEMANTIC_LAYOUT.md`` for the B3 semantics.
"""

from udr_core.layout.columns import (
    ColumnRegion,
    column_reading_order,
    detect_columns,
)
from udr_core.layout.normalization import normalize_layout_order
from udr_core.layout.reading_order import (
    ReadingOrderEntry,
    ReadingOrderResult,
    compute_reading_order,
    tree_order,
)
from udr_core.layout.regions import (
    ItemRegion,
    item_regions,
    page_regions,
)
from udr_core.layout.relationships import (
    LayoutRelation,
    RelationKind,
    spatial_relations,
)

__all__ = [
    "ColumnRegion",
    "ItemRegion",
    "LayoutRelation",
    "ReadingOrderEntry",
    "ReadingOrderResult",
    "RelationKind",
    "column_reading_order",
    "compute_reading_order",
    "detect_columns",
    "item_regions",
    "normalize_layout_order",
    "page_regions",
    "spatial_relations",
    "tree_order",
]
