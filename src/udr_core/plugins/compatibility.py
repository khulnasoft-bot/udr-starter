# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Plugin API compatibility (C2).

UDR plugin API versions are ``major.minor`` strings. A plugin
declares the API version it was written against in
``PluginManifest.api_version``. This module defines which declared
versions UDR can load and produces structured compatibility reports
for manifests or plugin objects.
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from udr_core.models.base import UDRModel
from udr_core.plugins import UDR_PLUGIN_API_VERSION, PluginManifest

#: Plugin API versions this UDR release can load, mapped to the UDR
#: package versions that introduced them.
SUPPORTED_PLUGIN_API_VERSIONS: dict[str, str] = {
    UDR_PLUGIN_API_VERSION: "1.1.0",
}


def parse_api_version(version: str) -> tuple[int, int] | None:
    """Parse a ``major.minor`` API version; ``None`` when malformed."""
    parts = version.strip().split(".")
    if len(parts) != 2:
        return None
    try:
        major, minor = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    return major, minor


def is_compatible(api_version: str) -> bool:
    """True when UDR supports the declared plugin API version."""
    return api_version in SUPPORTED_PLUGIN_API_VERSIONS


def compatible_api_versions() -> tuple[str, ...]:
    """API versions this UDR release supports, sorted."""
    return tuple(sorted(SUPPORTED_PLUGIN_API_VERSIONS))


class CompatibilityFinding(UDRModel):
    """One compatibility observation."""

    code: str
    severity: str  # "error" | "warning" | "info"
    message: str


class CompatibilityReport(UDRModel):
    """Result of checking a plugin manifest/object for compatibility."""

    plugin_name: str | None = None
    api_version: str | None = None
    compatible: bool = False
    findings: list[CompatibilityFinding] = Field(default_factory=list)

    @property
    def errors(self) -> list[CompatibilityFinding]:
        return [f for f in self.findings if f.severity == "error"]


def _manifest_of(plugin_or_manifest: Any) -> PluginManifest | None:
    candidate = (
        plugin_or_manifest
        if isinstance(plugin_or_manifest, PluginManifest)
        else getattr(plugin_or_manifest, "manifest", None)
    )
    if isinstance(candidate, PluginManifest):
        return candidate
    if isinstance(candidate, dict):
        try:
            return PluginManifest.model_validate(candidate)
        except Exception:
            return None
    return None


def check_compatibility(plugin_or_manifest: Any) -> CompatibilityReport:
    """Check a plugin or manifest against this UDR's API contract.

    Errors mean the plugin cannot be loaded safely; warnings/infos are
    advisory. A missing or malformed manifest is an error.
    """
    findings: list[CompatibilityFinding] = []
    manifest = _manifest_of(plugin_or_manifest)

    if manifest is None:
        findings.append(
            CompatibilityFinding(
                code="missing-manifest",
                severity="error",
                message=(
                    "Plugin does not expose a valid PluginManifest "
                    "(manifest attribute or PluginManifest instance)."
                ),
            )
        )
        return CompatibilityReport(compatible=False, findings=findings)

    parsed = parse_api_version(manifest.api_version)
    if parsed is None:
        findings.append(
            CompatibilityFinding(
                code="malformed-api-version",
                severity="error",
                message=(
                    f"api_version {manifest.api_version!r} is not a "
                    "'major.minor' string."
                ),
            )
        )
        return CompatibilityReport(
            plugin_name=manifest.name,
            api_version=manifest.api_version,
            compatible=False,
            findings=findings,
        )

    if manifest.api_version not in SUPPORTED_PLUGIN_API_VERSIONS:
        findings.append(
            CompatibilityFinding(
                code="unsupported-api-version",
                severity="error",
                message=(
                    f"Plugin targets api_version {manifest.api_version!r}; "
                    f"this UDR supports {compatible_api_versions()}."
                ),
            )
        )
    else:
        findings.append(
            CompatibilityFinding(
                code="api-compatible",
                severity="info",
                message=(
                    f"api_version {manifest.api_version!r} is supported "
                    f"(introduced in udr-core "
                    f"{SUPPORTED_PLUGIN_API_VERSIONS[manifest.api_version]})."
                ),
            )
        )

    if manifest.api_version != UDR_PLUGIN_API_VERSION:
        findings.append(
            CompatibilityFinding(
                code="api-version-drift",
                severity="warning",
                message=(
                    f"Plugin declares {manifest.api_version!r} but this "
                    f"UDR's current API is {UDR_PLUGIN_API_VERSION!r}; "
                    "verify behavior before relying on it."
                ),
            )
        )

    if not manifest.capabilities:
        findings.append(
            CompatibilityFinding(
                code="no-capabilities",
                severity="info",
                message="Manifest declares no capabilities.",
            )
        )

    compatible = not any(f.severity == "error" for f in findings)
    return CompatibilityReport(
        plugin_name=manifest.name,
        api_version=manifest.api_version,
        compatible=compatible,
        findings=findings,
    )
