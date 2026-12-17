# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Accessibility report model (B4)."""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import Field

from udr_core.models.base import UDRModel


class A11ySeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class FindingCode(StrEnum):
    """Stable machine-readable finding codes."""

    MISSING_LANGUAGE = "missing_language"
    MISSING_TITLE = "missing_title"
    IMAGE_WITHOUT_ALT = "image_without_alt"
    EMPTY_LINK_TEXT = "empty_link_text"
    HEADING_LEVEL_SKIP = "heading_level_skip"
    EMPTY_HEADING = "empty_heading"
    TABLE_WITHOUT_HEADERS = "table_without_headers"
    UNRESOLVED_FOOTNOTE = "unresolved_footnote"


class AccessibilityFinding(UDRModel):
    """One accessibility observation about the document."""

    code: FindingCode
    severity: A11ySeverity
    message: str
    item_id: UUID | None = None
    #: Optional secondary location, e.g. run index inside the item.
    detail: str | None = None


class AccessibilityReport(UDRModel):
    """Result of :func:`udr_core.accessibility.audit_document`."""

    findings: list[AccessibilityFinding] = Field(default_factory=list)

    @property
    def errors(self) -> list[AccessibilityFinding]:
        return [f for f in self.findings if f.severity == A11ySeverity.ERROR]

    @property
    def warnings(self) -> list[AccessibilityFinding]:
        return [f for f in self.findings if f.severity == A11ySeverity.WARNING]

    @property
    def infos(self) -> list[AccessibilityFinding]:
        return [f for f in self.findings if f.severity == A11ySeverity.INFO]

    @property
    def ok(self) -> bool:
        """True when no ERROR-severity findings were reported."""
        return not self.errors

    def by_code(self, code: FindingCode) -> list[AccessibilityFinding]:
        return [f for f in self.findings if f.code == code]
