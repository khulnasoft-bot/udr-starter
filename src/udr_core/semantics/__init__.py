# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Semantic analysis over the canonical UDR document model.

These modules provide normalized *views* of documents — canonical
inline runs, annotation indexes, resolved table grids — without
changing the persisted schema. Everything here is additive and
opt-in: parsers keep emitting source-preserving shapes.
"""

from udr_core.semantics.inline import (
    InlineAnnotation,
    canonicalize_runs,
    document_annotations,
    normalize_inline,
    runs_text,
)
from udr_core.semantics.tables import (
    CellLocation,
    TableGrid,
    grid_cell,
    grid_for_table,
)

__all__ = [
    "CellLocation",
    "InlineAnnotation",
    "TableGrid",
    "document_annotations",
    "canonicalize_runs",
    "grid_cell",
    "grid_for_table",
    "normalize_inline",
    "runs_text",
]
