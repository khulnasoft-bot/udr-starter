# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Confidence and extraction-quality rollup (B8).

``confidence_report`` aggregates the per-record ``confidence`` values
parsers may attach to ``ProvenanceRecord`` and combines them with the
structural coverage scores from ``assess_quality`` into a single
report. Where no confidence evidence exists the report says so rather
than fabricating a number.
"""

from __future__ import annotations

from udr_core.analysis.quality_report import QualityReport, assess_quality
from udr_core.models.base import UDRModel
from udr_core.models.document import Document


class ConfidenceReport(UDRModel):
    """Aggregated extraction confidence for a document."""

    #: Mean of declared ``ProvenanceRecord.confidence`` values, or
    #: ``None`` when no record declares one.
    declared_mean: float | None = None
    declared_count: int = 0
    item_count: int = 0
    #: Fraction of items whose provenance declares confidence.
    coverage: float = 0.0
    quality: QualityReport
    #: True when at least one confidence value was declared.
    has_evidence: bool = False


def confidence_report(document: Document) -> ConfidenceReport:
    """Roll up declared confidences plus structural quality scores."""
    confidences: list[float] = []
    items_with_confidence: set[object] = set()
    for item in document.items:
        for record in item.provenance:
            if record.confidence is not None:
                confidences.append(record.confidence)
                items_with_confidence.add(item.id)

    coverage = (
        len(items_with_confidence) / len(document.items)
        if document.items
        else 1.0
    )
    return ConfidenceReport(
        declared_mean=(
            sum(confidences) / len(confidences) if confidences else None
        ),
        declared_count=len(confidences),
        item_count=len(document.items),
        coverage=coverage,
        quality=assess_quality(document),
        has_evidence=bool(confidences),
    )
