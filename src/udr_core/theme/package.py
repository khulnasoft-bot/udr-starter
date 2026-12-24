# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Theme package inspection and spec validation (C3).

``inspect_theme_package`` loads a theme directory through
``ThemeResolver`` and reports spec-level findings: manifest validity,
``theme_api_version`` compatibility, required template keys, design
-system file loading, and optional assets. See
``docs/THEME_PACKAGE_SPEC.md``.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field

from udr_core.models.base import UDRModel
from udr_core.theme.errors import ThemeError
from udr_core.theme.loader import ThemePackage, ThemeResolver

#: Theme API versions this UDR release can render, mapped to the UDR
#: package versions that introduced them.
SUPPORTED_THEME_API_VERSIONS: dict[str, str] = {
    "0.1": "1.0.0",
    "0.2": "1.0.0",
}

#: Template keys every renderable theme must provide.
REQUIRED_TEMPLATES: tuple[str, ...] = ("document",)


class ThemePackageFinding(UDRModel):
    """One spec-level observation about a theme package."""

    code: str
    severity: str  # "error" | "warning" | "info"
    message: str


class ThemePackageReport(UDRModel):
    """Result of :func:`inspect_theme_package`."""

    path: str
    name: str | None = None
    version: str | None = None
    theme_api_version: str | None = None
    compatible: bool = False
    findings: list[ThemePackageFinding] = Field(default_factory=list)

    @property
    def errors(self) -> list[ThemePackageFinding]:
        return [f for f in self.findings if f.severity == "error"]


def _add(
    findings: list[ThemePackageFinding],
    code: str,
    severity: str,
    message: str,
) -> None:
    findings.append(
        ThemePackageFinding(code=code, severity=severity, message=message)
    )


def inspect_theme_package(
    name_or_path: str | Path,
    *,
    resolver: ThemeResolver | None = None,
) -> ThemePackageReport:
    """Inspect a theme package against the theme package spec (C3).

    Returns a report; never raises for spec violations — load-level
    failures (missing directory, invalid JSON) are reported as error
    findings. ``compatible`` is True when no error findings exist and
    the declared ``theme_api_version`` is supported.
    """
    resolver = resolver or ThemeResolver.default()
    findings: list[ThemePackageFinding] = []

    try:
        package: ThemePackage = resolver.load(name_or_path)
    except ThemeError as exc:
        _add(findings, "load-failed", "error", str(exc))
        return ThemePackageReport(
            path=str(name_or_path), compatible=False, findings=findings
        )

    manifest = package.manifest
    _add(
        findings,
        "manifest-valid",
        "info",
        f"Manifest valid: name={manifest.name!r} "
        f"version={manifest.version!r}.",
    )

    # theme_api_version compatibility.
    api = manifest.theme_api_version
    if api in SUPPORTED_THEME_API_VERSIONS:
        _add(
            findings,
            "api-compatible",
            "info",
            f"theme_api_version {api!r} supported "
            f"(udr-core {SUPPORTED_THEME_API_VERSIONS[api]}+).",
        )
    else:
        _add(
            findings,
            "unsupported-api-version",
            "error",
            f"theme_api_version {api!r} unsupported; this UDR supports "
            f"{sorted(SUPPORTED_THEME_API_VERSIONS)}.",
        )

    # Required templates.
    for key in REQUIRED_TEMPLATES:
        if key not in package.template_paths:
            _add(
                findings,
                "missing-template",
                "error",
                f"Required template {key!r} is not declared in "
                "theme.json templates.",
            )
        elif not package.template_paths[key].is_file():
            _add(
                findings,
                "missing-template-file",
                "error",
                f"Template {key!r} file missing: "
                f"{package.template_paths[key]}.",
            )

    # Item-kind coverage: warn when common kinds have no template and
    # no 'item' fallback exists.
    if "item" not in package.template_paths:
        for kind in ("text", "section", "table", "picture", "group"):
            if kind not in package.template_paths:
                _add(
                    findings,
                    "missing-kind-template",
                    "warning",
                    f"No template for kind {kind!r} and no 'item' "
                    "fallback; rendering such items raises RenderError.",
                )

    # Design systems.
    if not manifest.design_systems:
        _add(
            findings,
            "no-design-systems",
            "info",
            "Theme declares no design systems; rendering uses empty "
            "design_css.",
        )
    if manifest.parent is not None:
        _add(
            findings,
            "has-parent",
            "info",
            f"Theme inherits from {manifest.parent!r}.",
        )

    # Optional assets directory.
    assets_dir = package.root / "assets"
    if assets_dir.is_dir():
        _add(
            findings,
            "assets-present",
            "info",
            f"assets/ directory present ({assets_dir}).",
        )

    compatible = not any(f.severity == "error" for f in findings)
    return ThemePackageReport(
        path=str(package.root),
        name=manifest.name,
        version=manifest.version,
        theme_api_version=api,
        compatible=compatible,
        findings=findings,
    )
