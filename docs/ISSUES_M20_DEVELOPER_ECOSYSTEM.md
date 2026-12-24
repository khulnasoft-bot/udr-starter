# M20 — Developer Ecosystem Tranche 1 (C1–C3)

Phase C of the post-1.0 roadmap: make UDR approachable to third-party
developers. This milestone delivers the plugin SDK, compatibility &
conformance tooling, and the theme package specification. No schema
changes; all APIs additive.

## Scope

| Issue | Capability | Delivered |
| ----- | ---------- | --------- |
| C1 | Official plugin development SDK | `udr_core.plugins` package: `sdk.py` (`make_manifest`, `starter_source`, `entry_point_toml`, `PluginKit`) |
| C2 | Plugin compatibility and conformance suite | `plugins/compatibility.py`, `plugins/conformance.py` |
| C3 | Theme package specification | `docs/THEME_PACKAGE_SPEC.md` + `theme/package.py` (`inspect_theme_package`) |

## C1 — SDK (`plugins/sdk.py`)

`udr_core.plugins` is now a package; the original contract module is
`plugins/__init__.py` with identical exports — `udr_core.plugins`
imports are unchanged.

- `make_manifest(name, version, ...)` — validated `PluginManifest`
  with the current `api_version` default.
- `starter_source(...)` / `entry_point_toml(...)` — generate a minimal
  plugin module and its `pyproject.toml` entry-point snippet.
- `PluginKit` — typed wrapper over `UDRRegistry` for `register()`:
  `extension(name, model, plugin=...)`, `validate(item)`,
  `registered()`.

## C2 — Compatibility (`plugins/compatibility.py`)

- `SUPPORTED_PLUGIN_API_VERSIONS` maps supported `api_version`s to
  the UDR release that introduced them.
- `check_compatibility(plugin_or_manifest) -> CompatibilityReport`:
  errors for missing/malformed/unsupported manifests; warnings for
  api-version drift; infos for capability declarations.

## C2 — Conformance (`plugins/conformance.py`)

`conformance_check(plugin, *, document=None, parser_source=None,
parser_options=None) -> ConformanceReport` runs structural and
behavioral checks:

- manifest validity, API compatibility, `register()` executes against
  a fresh `UDRRegistry`.
- Parser plugins: metadata/options_model/`can_parse`/`parse` contract;
  with `parser_source`, actually parses and requires a `Document`.
- Exporter plugins: `name`/`export` contract; with `document`, verifies
  export does not mutate the input.
- Processor plugins: `name`/`process` contract; with `document`,
  requires a `Document` return.

Findings are `pass`/`fail`/`skip`; plugin exceptions are captured as
failures, never propagated. Discovery is never triggered — callers
pass the plugin object explicitly.

## C3 — Theme package spec

- `docs/THEME_PACKAGE_SPEC.md` — normative spec: layout, manifest
  fields, required `document` template, template-key conventions,
  inheritance, security invariants, and the finding codes emitted by
  the inspector.
- `udr_core.inspect_theme_package(name_or_path)` →
  `ThemePackageReport`: load failure, unsupported
  `theme_api_version` (supports `0.1`/`0.2`), missing required
  templates, missing kind coverage without `item` fallback, and
  informational notes. `compatible` is False on any error finding.

## Non-goals / deferred

- C4–C9 (discovery CLI, asset storage backends, service API, docs
  site) remain open.
- Plugin sandboxing guarantees unchanged — see `docs/PLUGIN_CONTRACT.md`.
- No entry-point auto-loading added anywhere; `load_entry_points()`
  stays the explicit opt-in.

## Tests

`tests/test_plugins_ecosystem.py` — 20 tests covering compatibility
verdicts, SDK helpers, conformance pass/fail/skip paths (including
exporter mutation detection and parser smoke tests), and theme package
inspection against the bundled `themes/default` plus synthetic themes.
