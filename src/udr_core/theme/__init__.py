# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Theme loading, inheritance, template rendering, and HTML output for UDR."""

from udr_core.theme.errors import (
    RenderError,
    TemplateError,
    ThemeError,
    ThemeFormatError,
    ThemeInheritanceError,
    ThemeNotFoundError,
)
from udr_core.theme.loader import ResolvedTheme, ThemePackage, ThemeResolver
from udr_core.theme.package import (
    REQUIRED_TEMPLATES,
    SUPPORTED_THEME_API_VERSIONS,
    ThemePackageFinding,
    ThemePackageReport,
    inspect_theme_package,
)
from udr_core.theme.render import HTMLRenderer, load_theme, render_html
from udr_core.theme.template import SafeHTML, Template, TemplateEngine

__all__ = [
    "HTMLRenderer",
    "REQUIRED_TEMPLATES",
    "RenderError",
    "ResolvedTheme",
    "SUPPORTED_THEME_API_VERSIONS",
    "SafeHTML",
    "Template",
    "TemplateEngine",
    "TemplateError",
    "ThemeError",
    "ThemeFormatError",
    "ThemeInheritanceError",
    "ThemeNotFoundError",
    "ThemePackage",
    "ThemePackageFinding",
    "ThemePackageReport",
    "ThemeResolver",
    "inspect_theme_package",
    "load_theme",
    "render_html",
]
