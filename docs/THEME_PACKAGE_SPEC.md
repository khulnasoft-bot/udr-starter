# UDR Theme Package Specification (v0.2)

Normative specification for theme packages consumed by
`udr_core.theme`. `docs/THEME_CONTRACT.md` remains the narrative
contract; this document is the checklist a theme must satisfy. Theme
API versions are declared in `theme.json` as `theme_api_version`;
UDR supports `0.1` and `0.2` (`SUPPORTED_THEME_API_VERSIONS`).

## 1. Package layout

```text
my-theme/
├── theme.json            # required manifest
├── DESIGN.md             # design-system documents (any declared paths)
├── DESIGN.<variant>.md
├── templates/            # template files referenced by the manifest
└── assets/               # optional static assets
```

Only `theme.json` is mandatory. Everything else is referenced by
manifest paths.

## 2. Manifest (`theme.json`)

Validated by `udr_core.design.models.ThemeManifest`:

| Field | Required | Notes |
| ----- | -------- | ----- |
| `name` | yes | unique theme identifier |
| `version` | no | semver, default `0.1.0` |
| `theme_api_version` | no | default `0.1`; must be in `SUPPORTED_THEME_API_VERSIONS` |
| `description` | no | free text |
| `parent` | no | theme name or path for inheritance |
| `templates` | no* | map of template key → root-relative path |
| `default_design_system` | no | must reference a `design_systems` key |
| `design_systems` | no | map of variant key → `{name, path, mode?}` |
| `tokens` | no | arbitrary theme token map |

`$schema` is permitted and ignored. All manifest paths are resolved
relative to the theme root; paths escaping the root are rejected.

\* At least the `document` template is required for rendering (see §4).

## 3. Design systems

Each `design_systems` entry points at a `DESIGN.md`-format file
(`load_design_md`) and may declare `mode` (`light`, `dark`, ...).
A theme with no design systems renders with empty `design_css`.

## 4. Templates

Template files use the restricted `TemplateEngine` syntax documented
in `docs/THEME_CONTRACT.md` — no code execution, autoescaped output.

Required key: **`document`** — the root template; rendering fails
with `RenderError` without it.

Recommended keys (item dispatch falls back to `item`, then fails):
`section`, `text`, `table`, `picture`, `group`, `extension`, `item`.

## 5. Inheritance

`parent` may name a theme resolvable via `ThemeResolver` search paths
or a directory path. Resolution is recursive and deep-merges
`templates`, `design_systems`, and `tokens`; scalar fields come from
the child unless unset. Cycles raise `ThemeInheritanceError`.

## 6. Security invariants

- Rendering must not mutate the input `Document`.
- Templates cannot rewrite text, IDs, hierarchy, layer, layout,
  provenance, or source data.
- Templates autoescape untrusted text; only renderer-produced
  `SafeHTML` bypasses escaping.
- URL-bearing output must pass through `udr_core.urls` policies.

## 7. Validation

`udr_core.inspect_theme_package(name_or_path)` loads a theme through
`ThemeResolver` and returns a `ThemePackageReport` with findings:

- `load-failed` (error) — directory/manifest/design-system/template
  load failure.
- `unsupported-api-version` (error) — `theme_api_version` not in
  `SUPPORTED_THEME_API_VERSIONS`.
- `missing-template` / `missing-template-file` (error) — required
  `document` template absent.
- `missing-kind-template` (warning) — a common item kind has neither
  a dedicated template nor an `item` fallback.
- `no-design-systems`, `has-parent`, `assets-present` (info).

`report.compatible` is True when no error findings exist.
