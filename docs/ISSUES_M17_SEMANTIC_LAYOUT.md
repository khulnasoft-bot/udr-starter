# M17 — Semantic & layout normalization (v1.1.0, Phase B items B1–B3)

First tranche of the v1.1.0 "Universal Document Intelligence" phase.
All work is **additive**: no schema-version bump, no changes to the
persisted `Document` contract. The new code provides canonical
*analysis* views over the existing models — parsers keep emitting the
same shapes, and consumers opt in.

## B1 — Canonical inline and annotation semantics

`TextRun` carries inline formatting plus three annotation channels
(`link`/`link_title`, `footnote`, `image`/`image_alt`) as flat fields.
Each parser already re-implements run merging differently. B1 adds
`udr_core.semantics.inline`:

- `canonicalize_runs(runs)` — the single canonical normalization:
  drop empty runs that carry no annotation payload (footnote/image/link
  runs legitimately have empty text), merge adjacent runs whose
  non-text fields are identical.
- `InlineAnnotation` — a typed record for every annotation channel on a
  run: `kind` (`link`/`footnote`/`image`), owner item, container
  (`runs`/`title_runs`/`cell_runs`), run index, character offsets
  within the container's flattened text, and the target/title/alt.
- `document_annotations(document)` — walks `TextItem.runs`,
  `SectionItem.title_runs`, and every `TableCell.runs`, emitting one
  `InlineAnnotation` per annotation channel present (a linked image
  yields both a `link` and an `image` record).
- `normalize_inline(document)` — returns a new `Document` with every
  run list canonicalized. Pure; input is not mutated.

## B2 — Unified table-grid and span normalization

`TableItem` stores source-preserving rows/cells with `row_span`,
`column_span`, `is_header`, and `header_row_count`, but irregular
source tables (ragged rows, overlapping spans, spans that overrun the
row count) have no canonical interpretation. B2 adds
`udr_core.semantics.tables`:

- `grid_for_table(item)` → `TableGrid`: places every cell on a
  rectangular occupancy grid. Each `TableCell` claims the next free
  column; `row_span`/`column_span` mark coverage. Overlaps are
  first-wins and recorded in `TableGrid.conflicts` — malformed input
  is reported, never silently dropped or fabricated.
- `TableGrid.cell_at(row, column)` resolves any grid position —
  including positions covered by a span — to the originating
  `CellLocation` (`row_index`/`cell_index` into `item.rows`, origin
  `row`/`column`, spans, `is_origin`).
- `row_count`/`column_count` reflect the *resolved* grid, which can
  exceed `len(item.rows)` when spans overrun.
- `header_row_indices()` / `header_column_indices()` derive header
  geometry from `header_row_count` and per-cell `is_header`.

## B3 — Reading-order and layout relationship model

`LayoutReference.reading_order` existed but was undefined and misused
(PDF stored the page index; PPTX stored z-order). B3 defines the
semantics and adds `udr_core.layout`:

- **Field semantics** (documented on `LayoutReference`):
  `reading_order` is the producer-declared ordinal of a placement
  *within its item's own layout sequence* — a hint, not a
  document-global order. `None` means unordered. The PDF parser's
  page-index misuse is removed.
- `reading_order.tree_order(document)` — canonical semantic order:
  depth-first traversal of `body`, then `furniture`, then `unplaced`.
- `reading_order.compute_reading_order(document)` →
  `ReadingOrderResult`: total item order. Items with page/document
  geometry sort by `(page_number, y, x)`; items without geometry keep
  tree order and trail paged content. Each `ReadingOrderEntry` carries
  both `order` (physical) and `tree_index` (semantic) so consumers can
  detect divergence (e.g. multi-column layouts).
- `regions.item_regions(document)` / `page_regions(...)` — flatten
  every layout reference into `ItemRegion` records.
- `relationships.spatial_relations(document)` — pairwise
  `LayoutRelation`s on the same page: `CONTAINS`, `OVERLAPS`, and
  `PRECEDES` (immediate reading-order neighbors with disjoint boxes).
- `normalization.normalize_layout_order(document)` — returns a new
  `Document` with `reading_order` filled in as the placement index for
  refs that lack it.

## Non-goals

- No schema-version bump; no changes to `Document` validation.
- No parser rewrites — normalization is opt-in via the new modules.
- Column-aware reading order (newspaper-style detection) is deferred;
  `(page, y, x)` ordering is documented as the v1 heuristic.

## Verification

- New tests: `tests/test_semantics.py` (19), `tests/test_layout_analysis.py` (14)
- `ruff check .` clean; `mypy src/udr_core` clean (**120 files**)
- `pytest`: 717 passed locally; 12 pre-existing environment failures
  (DejaVu font files absent on macOS, `RLIMIT_AS` best-effort sandbox
  limits) — unrelated to this change and green on Linux CI
- `python scripts/generate_schema.py` — no schema drift (no persisted
  model changed)
