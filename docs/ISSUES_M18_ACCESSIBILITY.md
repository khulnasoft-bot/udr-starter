# M18 — Accessibility architecture (v1.1.0, Phase B items B4–B5)

Second tranche of the v1.1.0 "Universal Document Intelligence" phase,
following M17 (B1–B3). Accessibility is treated as a first-class
*presentation-layer* concern: UDR keeps semantic evidence in the
document and derives accessible output from it — the schema itself is
unchanged.

## B4 — Document accessibility model

New package `udr_core.accessibility`:

- `model.py` — `AccessibilityReport` / `AccessibilityFinding` /
  `A11ySeverity` / `FindingCode`: a typed, serializable audit result.
  `report.ok` is False only on ERROR-severity findings.
- `audit.py` — `audit_document(document)` performs conservative checks
  over the whole tree (tree order from `udr_core.layout`):
  - `missing_language` / `missing_title` (document level)
  - `image_without_alt` (`PictureItem.alt_text`, inline image runs)
  - `empty_link_text` (link runs with no text and no image)
  - `heading_level_skip` (h1→h3 style jumps across sections *and*
    heading-role text items, in reading order)
  - `empty_heading` (ERROR — produces an empty landmark)
  - `table_without_headers` (INFO)
  - `unresolved_footnote` (footnote runs with no matching footnote
    item label — checked only when the document defines footnotes)
- `mappings.py` — `ITEM_ROLE_SEMANTICS` / `TEXT_ROLE_SEMANTICS`:
  data-only reference tables mapping UDR roles to expected HTML
  elements, ARIA roles, and PDF structure types. Documents the
  contract exporters implement; not enforced at runtime.

The audit never mutates the document and never invents intent — it
reports missing evidence only.

## B5 — HTML/PDF accessibility improvements

`exporters/html.py`:

- `<th>` now carries an explicit `scope` attribute. Header-row cells
  get `scope="col"`; cells in header *columns* (derived via the M17
  `TableGrid`, so spans/irregular tables resolve correctly) get
  `scope="row"`.
- Footnote references are now real links: `TextRun.footnote` emits
  `<sup><a class="udr-footnote-ref" href="#udr-note-N">[N]</a></sup>`
  when the label resolves to a `role="footnote"` item, and the
  `<aside class="footnote">` carries a matching `id`. Unresolved
  labels degrade to the previous plain `<sup>[N]</sup>`.
- `align` attributes now index by *resolved grid column* rather than
  source cell index — more correct for spanned/ragged tables.

`renderers/pdf`:

- Catalog `/Lang` entry emitted from `Document.language` (override via
  new `PdfRenderOptions.language`). Assistive tools and PDF viewers
  use it for language-dependent behavior (hyphenation, screen-reader
  pronunciation).
- Still `/Title` + `/Producer` in the Info dict as before.

## Non-goals / deferred

- **Tagged PDF** (structure tree, `/StructTreeRoot`, marked content):
  the honest next step for PDF accessibility but a large project —
  deferred to a later milestone.
- ARIA live-region/landmark markup beyond what semantic HTML already
  provides; role mappings are documented for future use.
- Automatic heading-level *repair* — the audit reports skips; renumbering
  would falsify source semantics.
- Contrast checking — requires theme/color resolution; belongs with
  the design-system lint work.

## Verification

- New tests: `tests/test_accessibility.py` (22)
- `tests/test_exporters.py` updated for `scope` attribute
- `ruff check .` clean; `mypy src/udr_core` clean (**124 files**)
- `pytest`: all tests pass except the 12 pre-existing macOS
  environment failures (DejaVu fonts, `RLIMIT_AS`)
