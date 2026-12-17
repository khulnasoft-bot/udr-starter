# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Document accessibility model and audit (B4).

The accessibility layer is an *analysis* view over the canonical
document: it never mutates items and never changes the schema. The
:class:`AccessibilityReport` produced by :func:`audit_document`
describes how well a document will survive translation into
accessible HTML/PDF — missing language, absent alt text, skipped
heading levels, unresolved footnote references, and similar defects.
"""

from udr_core.accessibility.audit import audit_document
from udr_core.accessibility.mappings import (
    ITEM_ROLE_SEMANTICS,
    TEXT_ROLE_SEMANTICS,
    RoleSemantics,
)
from udr_core.accessibility.model import (
    A11ySeverity,
    AccessibilityFinding,
    AccessibilityReport,
    FindingCode,
)

__all__ = [
    "A11ySeverity",
    "AccessibilityFinding",
    "AccessibilityReport",
    "FindingCode",
    "ITEM_ROLE_SEMANTICS",
    "RoleSemantics",
    "TEXT_ROLE_SEMANTICS",
    "audit_document",
]
