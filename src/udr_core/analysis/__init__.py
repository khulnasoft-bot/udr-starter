# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Document analysis: diff, confidence, fidelity, quality (B6–B9).

Analysis modules produce reports over the canonical document — they
never mutate it. See ``docs/ISSUES_M19_ANALYSIS.md``.
"""

from udr_core.analysis.confidence import (
    ConfidenceReport,
    confidence_report,
)
from udr_core.analysis.document_diff import (
    ChangedItem,
    DocumentDiff,
    diff_documents,
)
from udr_core.analysis.fidelity import (
    FidelityReport,
    compare_documents,
)
from udr_core.analysis.quality_report import (
    QualityReport,
    assess_quality,
)

__all__ = [
    "ChangedItem",
    "ConfidenceReport",
    "DocumentDiff",
    "FidelityReport",
    "QualityReport",
    "assess_quality",
    "compare_documents",
    "confidence_report",
    "diff_documents",
]
