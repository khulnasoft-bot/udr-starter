# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Plugin conformance suite (C2).

``conformance_check`` exercises a plugin object against the published
contracts — manifest validity, API compatibility, registration, and
(when samples are supplied) parser/exporter/processor behavior — and
returns a structured ``ConformanceReport``. It never imports entry
points and never executes plugin code beyond the explicit calls made
here; callers decide what to pass in.
"""

from __future__ import annotations

import io
from collections.abc import Mapping
from typing import Any

from pydantic import Field

from udr_core.models.base import UDRModel
from udr_core.models.document import Document
from udr_core.plugins import (
    ExporterPlugin,
    ParserPlugin,
    PluginManifest,
    ProcessorPlugin,
)
from udr_core.plugins.compatibility import check_compatibility
from udr_core.registry import UDRRegistry


class ConformanceFinding(UDRModel):
    """One conformance check outcome."""

    check: str
    status: str  # "pass" | "fail" | "skip"
    message: str


class ConformanceReport(UDRModel):
    """Aggregate result of :func:`conformance_check`."""

    plugin_name: str | None = None
    findings: list[ConformanceFinding] = Field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(f.status != "fail" for f in self.findings)

    @property
    def failures(self) -> list[ConformanceFinding]:
        return [f for f in self.findings if f.status == "fail"]

    @property
    def checks_run(self) -> int:
        return sum(1 for f in self.findings if f.status != "skip")


def _add(
    findings: list[ConformanceFinding],
    check: str,
    ok: bool,
    message: str,
) -> None:
    findings.append(
        ConformanceFinding(
            check=check, status="pass" if ok else "fail", message=message
        )
    )


def _skip(
    findings: list[ConformanceFinding], check: str, message: str
) -> None:
    findings.append(
        ConformanceFinding(check=check, status="skip", message=message)
    )


def _manifest_of(plugin: Any) -> PluginManifest | None:
    manifest = getattr(plugin, "manifest", None)
    if isinstance(manifest, PluginManifest):
        return manifest
    if isinstance(manifest, dict):
        try:
            return PluginManifest.model_validate(manifest)
        except Exception:
            return None
    return None


def conformance_check(
    plugin: Any,
    *,
    document: Document | None = None,
    parser_source: bytes | None = None,
    parser_options: Mapping[str, Any] | None = None,
) -> ConformanceReport:
    """Run the plugin conformance suite against ``plugin``.

    Parameters
    ----------
    plugin:
        The plugin object (class or instance) exposing ``manifest`` and
        ``register``.
    document:
        Optional ``Document`` used to smoke-test ``ExporterPlugin.export``
        (verifying non-mutation) and ``ProcessorPlugin.process``.
    parser_source:
        Optional input bytes used to smoke-test ``ParserPlugin.parse``.
        When given, the parser's ``options_model`` is instantiated with
        ``parser_options`` (or defaults) and a minimal
        ``ParserContext`` is supplied.
    parser_options:
        Options mapping validated against the parser's
        ``options_model``.
    """
    findings: list[ConformanceFinding] = []
    manifest = _manifest_of(plugin)
    name = manifest.name if manifest else None

    # --- manifest -----------------------------------------------------
    if manifest is None:
        _add(
            findings,
            "manifest",
            False,
            "No valid PluginManifest found on the plugin.",
        )
    else:
        _add(
            findings,
            "manifest",
            True,
            f"Manifest valid: name={manifest.name!r} "
            f"version={manifest.version!r}.",
        )

    # --- api compatibility ---------------------------------------------
    compat = check_compatibility(plugin)
    _add(
        findings,
        "api-compatibility",
        compat.compatible,
        "; ".join(f.message for f in compat.findings)
        or "compatible",
    )

    # --- UDRPlugin contract --------------------------------------------
    register = getattr(plugin, "register", None)
    _add(
        findings,
        "register-callable",
        callable(register),
        "register() is callable" if callable(register) else
        "register() missing or not callable",
    )
    if callable(register) and isinstance(manifest, PluginManifest):
        try:
            probe = UDRRegistry()
            register(probe)
            _add(
                findings,
                "register-executes",
                True,
                "register() ran against a fresh UDRRegistry.",
            )
        except Exception as exc:  # plugin bug — report, don't raise
            _add(
                findings,
                "register-executes",
                False,
                f"register() raised {type(exc).__name__}: {exc}",
            )

    # --- parser contract ------------------------------------------------
    if isinstance(plugin, ParserPlugin) or (
        hasattr(plugin, "metadata") and hasattr(plugin, "parse")
    ):
        metadata = getattr(plugin, "metadata", None)
        _add(
            findings,
            "parser-metadata",
            getattr(metadata, "name", None) is not None
            and getattr(metadata, "version", None) is not None,
            f"ParserMetadata name={getattr(metadata, 'name', None)!r} "
            f"version={getattr(metadata, 'version', None)!r}.",
        )
        options_model = getattr(plugin, "options_model", None)
        from pydantic import BaseModel

        _add(
            findings,
            "parser-options-model",
            isinstance(options_model, type)
            and issubclass(options_model, BaseModel),
            "options_model is a BaseModel subclass"
            if isinstance(options_model, type)
            and issubclass(options_model, BaseModel)
            else "options_model is not a BaseModel subclass",
        )
        _add(
            findings,
            "parser-can-parse-callable",
            callable(getattr(plugin, "can_parse", None)),
            "can_parse() is callable",
        )
        _add(
            findings,
            "parser-parse-callable",
            callable(getattr(plugin, "parse", None)),
            "parse() is callable",
        )
        if parser_source is not None and callable(
            getattr(plugin, "parse", None)
        ):
            try:
                from udr_core.parsers.base import ParserContext

                if isinstance(options_model, type) and issubclass(
                    options_model, BaseModel
                ):
                    options = options_model.model_validate(
                        dict(parser_options or {})
                    )
                else:
                    options = BaseModel()
                result = plugin.parse(
                    io.BytesIO(parser_source),
                    options=options,
                    context=ParserContext(source_name="conformance"),
                )
                _add(
                    findings,
                    "parser-parse-executes",
                    isinstance(result, Document),
                    "parse() returned a Document"
                    if isinstance(result, Document)
                    else f"parse() returned {type(result).__name__}",
                )
            except Exception as exc:
                _add(
                    findings,
                    "parser-parse-executes",
                    False,
                    f"parse() raised {type(exc).__name__}: {exc}",
                )
        else:
            _skip(
                findings,
                "parser-parse-executes",
                "No parser_source supplied; parse() not exercised.",
            )
    elif hasattr(plugin, "parse"):
        _add(
            findings,
            "parser-contract",
            False,
            "Plugin exposes parse() but fails the ParserPlugin protocol.",
        )

    # --- exporter contract ----------------------------------------------
    if isinstance(plugin, ExporterPlugin) or hasattr(plugin, "export"):
        _add(
            findings,
            "exporter-name",
            isinstance(getattr(plugin, "name", None), str)
            and bool(getattr(plugin, "name", "")),
            f"Exporter name={getattr(plugin, 'name', None)!r}.",
        )
        export = getattr(plugin, "export", None)
        _add(
            findings,
            "exporter-export-callable",
            callable(export),
            "export() is callable",
        )
        if document is not None and callable(export):
            before = document.model_dump(mode="json")
            buf = io.BytesIO()
            try:
                export(document, buf)
                mutated = document.model_dump(mode="json") != before
                _add(
                    findings,
                    "exporter-non-mutating",
                    not mutated,
                    "export() did not mutate the document"
                    if not mutated
                    else "export() mutated the input document",
                )
            except Exception as exc:
                _add(
                    findings,
                    "exporter-non-mutating",
                    False,
                    f"export() raised {type(exc).__name__}: {exc}",
                )
        else:
            _skip(
                findings,
                "exporter-non-mutating",
                "No document supplied; export() not exercised.",
            )

    # --- processor contract ----------------------------------------------
    if isinstance(plugin, ProcessorPlugin) or hasattr(plugin, "process"):
        _add(
            findings,
            "processor-name",
            isinstance(getattr(plugin, "name", None), str)
            and bool(getattr(plugin, "name", "")),
            f"Processor name={getattr(plugin, 'name', None)!r}.",
        )
        process = getattr(plugin, "process", None)
        _add(
            findings,
            "processor-process-callable",
            callable(process),
            "process() is callable",
        )
        if document is not None and callable(process):
            try:
                result = process(document)
                _add(
                    findings,
                    "processor-returns-document",
                    isinstance(result, Document),
                    "process() returned a Document"
                    if isinstance(result, Document)
                    else f"process() returned {type(result).__name__}",
                )
            except Exception as exc:
                _add(
                    findings,
                    "processor-returns-document",
                    False,
                    f"process() raised {type(exc).__name__}: {exc}",
                )
        else:
            _skip(
                findings,
                "processor-returns-document",
                "No document supplied; process() not exercised.",
            )

    return ConformanceReport(plugin_name=name, findings=findings)
