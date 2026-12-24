# Copyright (c) Khulnasoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Tests for the developer-ecosystem layer (C1–C3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import BinaryIO, ClassVar

from pydantic import BaseModel, ConfigDict

from udr_core import (
    Document,
    PluginManifest,
    TextItem,
    UDRRegistry,
    check_compatibility,
    conformance_check,
    inspect_theme_package,
    make_manifest,
)
from udr_core.parsers.base import BaseParser, ParserContext, ParserMetadata
from udr_core.plugins.sdk import PluginKit, entry_point_toml, starter_source
from udr_core.theme import ThemeResolver

REPO_ROOT = Path(__file__).resolve().parent.parent


class _ExtensionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: int = 0


class _GoodPlugin:
    manifest = PluginManifest(
        name="org.example.good",
        version="1.0.0",
        capabilities=["element_schema"],
    )

    def register(self, registry: UDRRegistry) -> None:
        registry.register_extension_model(
            plugin=self.manifest.name,
            name="block",
            model=_ExtensionPayload,
        )


class _BadApiPlugin:
    manifest = PluginManifest(
        name="org.example.bad",
        version="1.0.0",
        api_version="9.9",
    )

    def register(self, registry: UDRRegistry) -> None:
        pass


class _RaisingPlugin:
    manifest = PluginManifest(name="org.example.raising", version="1.0.0")

    def register(self, registry: UDRRegistry) -> None:
        raise RuntimeError("boom")


class _EchoOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    suffix: str = ""


def _make_parser() -> BaseParser:
    class P(BaseParser):
        metadata = ParserMetadata(name="echo", version="0.1.0")
        options_model: ClassVar[type[BaseModel]] = _EchoOptions

        def parse(
            self,
            source: BinaryIO,
            *,
            options: _EchoOptions,
            context: ParserContext,
        ) -> Document:
            item = TextItem(text=source.read().decode() + options.suffix)
            return Document(
                title="echo", items=[item], body=[item.id]
            )

    return P()


class _UpperProcessor:
    name = "upper"

    def process(
        self, document: Document, *, options: dict | None = None
    ) -> Document:
        return document


class _MutatingExporter:
    name = "mutating"

    def export(
        self,
        document: Document,
        destination: BinaryIO,
        *,
        options: dict | None = None,
    ) -> None:
        document.title = "mutated"
        destination.write(b"x")


class TestCompatibility:
    def test_supported_manifest_compatible(self):
        report = check_compatibility(_GoodPlugin())
        assert report.compatible
        assert report.plugin_name == "org.example.good"

    def test_unsupported_api_version(self):
        report = check_compatibility(_BadApiPlugin())
        assert not report.compatible
        assert any(
            f.code == "unsupported-api-version" for f in report.findings
        )

    def test_malformed_api_version(self):
        manifest = PluginManifest(
            name="x.y", version="1", api_version="not-a-version"
        )
        report = check_compatibility(manifest)
        assert not report.compatible
        assert any(
            f.code == "malformed-api-version" for f in report.findings
        )

    def test_missing_manifest_is_error(self):
        report = check_compatibility(object())
        assert not report.compatible
        assert report.findings[0].code == "missing-manifest"


class TestSdk:
    def test_make_manifest_defaults(self):
        manifest = make_manifest("org.example.x", "1.2.3")
        assert manifest.name == "org.example.x"
        assert manifest.api_version == "0.1"

    def test_plugin_kit_registers_and_validates(self):
        registry = UDRRegistry()
        kit = PluginKit(registry)
        kit.extension("block", _ExtensionPayload, plugin="org.example.good")
        assert kit.registered() == (("org.example.good", "block"),)
        from udr_core.models.elements import ExtensionItem

        item = ExtensionItem(
            plugin="org.example.good",
            name="block",
            version="1.0.0",
            data={"value": 3},
        )
        payload = kit.validate(item)
        assert isinstance(payload, _ExtensionPayload)
        assert payload.value == 3

    def test_starter_source_is_valid_python(self):
        source = starter_source(plugin_name="org.example.gen")
        compile(source, "<starter>", "exec")
        assert "org.example.gen" in source

    def test_entry_point_toml(self):
        toml = entry_point_toml(plugin_name="org.example.gen")
        assert 'udr.plugins' in toml
        assert "my_plugin:plugin" in toml


class TestConformance:
    def test_good_plugin_passes(self):
        report = conformance_check(_GoodPlugin())
        assert report.passed
        assert report.plugin_name == "org.example.good"
        checks = {f.check for f in report.findings}
        assert "register-executes" in checks

    def test_bad_api_fails(self):
        report = conformance_check(_BadApiPlugin())
        assert not report.passed
        assert any(f.check == "api-compatibility" for f in report.failures)

    def test_register_exception_fails(self):
        report = conformance_check(_RaisingPlugin())
        assert not report.passed
        failing = [f for f in report.failures if f.check == "register-executes"]
        assert failing and "boom" in failing[0].message

    def test_parser_smoke(self):
        parser = _make_parser()
        report = conformance_check(
            parser, parser_source=b"hello", parser_options={"suffix": "!"}
        )
        parse_check = next(
            f for f in report.findings if f.check == "parser-parse-executes"
        )
        assert parse_check.status == "pass"

    def test_parser_bad_options_fail(self):
        parser = _make_parser()
        report = conformance_check(
            parser, parser_source=b"hi", parser_options={"bogus": 1}
        )
        parse_check = next(
            f for f in report.findings if f.check == "parser-parse-executes"
        )
        assert parse_check.status == "fail"

    def test_exporter_mutation_detected(self):
        item = TextItem(text="x")
        doc = Document(title="t", items=[item], body=[item.id])
        report = conformance_check(_MutatingExporter(), document=doc)
        mutation = next(
            f
            for f in report.findings
            if f.check == "exporter-non-mutating"
        )
        assert mutation.status == "fail"

    def test_processor_returns_document(self):
        item = TextItem(text="x")
        doc = Document(title="t", items=[item], body=[item.id])
        report = conformance_check(_UpperProcessor(), document=doc)
        proc = next(
            f
            for f in report.findings
            if f.check == "processor-returns-document"
        )
        assert proc.status == "pass"


class TestThemePackageSpec:
    def test_builtin_default_theme_passes(self):
        report = inspect_theme_package(
            "default", resolver=ThemeResolver([REPO_ROOT / "themes"])
        )
        assert report.compatible
        assert report.name == "udr-default"
        assert report.errors == []

    def test_missing_document_template_is_error(self, tmp_path: Path):
        theme = tmp_path / "bad-theme"
        (theme / "templates").mkdir(parents=True)
        (theme / "templates" / "text.html").write_text("{{ text }}")
        manifest = {
            "name": "bad-theme",
            "version": "0.1.0",
            "theme_api_version": "0.2",
            "templates": {"text": "templates/text.html"},
        }
        (theme / "theme.json").write_text(json.dumps(manifest))
        report = inspect_theme_package(theme)
        assert not report.compatible
        codes = {f.code for f in report.errors}
        assert "missing-template" in codes

    def test_unsupported_theme_api_version(self, tmp_path: Path):
        theme = tmp_path / "future-theme"
        (theme / "templates").mkdir(parents=True)
        (theme / "templates" / "document.html").write_text("doc")
        manifest = {
            "name": "future-theme",
            "version": "0.1.0",
            "theme_api_version": "9.9",
            "templates": {"document": "templates/document.html"},
        }
        (theme / "theme.json").write_text(json.dumps(manifest))
        report = inspect_theme_package(theme)
        assert not report.compatible
        assert any(
            f.code == "unsupported-api-version" for f in report.errors
        )

    def test_missing_kind_templates_warn(self, tmp_path: Path):
        theme = tmp_path / "minimal-theme"
        (theme / "templates").mkdir(parents=True)
        (theme / "templates" / "document.html").write_text("doc")
        (theme / "templates" / "item.html").write_text("item")
        manifest = {
            "name": "minimal-theme",
            "version": "0.1.0",
            "theme_api_version": "0.2",
            "templates": {
                "document": "templates/document.html",
                "item": "templates/item.html",
            },
        }
        (theme / "theme.json").write_text(json.dumps(manifest))
        report = inspect_theme_package(theme)
        assert report.compatible
        # 'item' fallback exists, so no missing-kind-template warnings.
        assert not any(
            f.code == "missing-kind-template" for f in report.findings
        )

    def test_nonexistent_theme_reports_load_failure(self):
        report = inspect_theme_package("does-not-exist-xyz")
        assert not report.compatible
        assert report.findings[0].code == "load-failed"
