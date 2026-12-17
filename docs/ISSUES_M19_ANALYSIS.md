# M19 — Analysis Layer (B6–B9)

Phase B of the post-1.0 roadmap, tranche 3: analysis capabilities over
the canonical document. All modules are read-only — they produce
reports and orderings, never mutate the document. No schema changes.

## Scope

| Issue | Capability | Delivered |
| ----- | ---------- | --------- |
| B6 | Advanced PDF layout analysis | `udr_core.layout.columns` — column detection + column-aware reading order (geometry-based, no new parser deps) |
| B7 | Document structure comparison and diff | `udr_core.analysis.document_diff` |
| B8 | Confidence and extraction-quality reporting | `udr_core.analysis.confidence`, `quality_report` |
| B9 | Cross-format fidelity benchmark | `udr_core.analysis.fidelity` |
| B10 | Performance and memory optimization | **Deferred** — needs a benchmark harness/baseline first; tracked for a later milestone |

## B6 — Column detection (`layout/columns.py`)

- `detect_columns(document) -> list[ColumnRegion]`: per page, merges
  page-space item x-intervals and splits on gutters ≥ `max(12pt, 3% of
  page width)`. Returns left-to-right `ColumnRegion`s; pages without
  gutters yield one full-width column.
- `column_reading_order(document) -> ReadingOrderResult`: same entry
  shape as `compute_reading_order` but sorts by
  `(page, column, y, x, tree_index)` — newspaper-style ordering that
  doesn't interleave columns. Unplaced items keep tree order at the end.
- Deliberately conservative: this is a *layout hypothesis*, not a
  semantic claim; callers choose between `compute_reading_order`
  (pure geometry) and `column_reading_order`.

## B7 — Document diff (`analysis/document_diff.py`)

`diff_documents(before, after) -> DocumentDiff` matches items by a
content signature (kind + role + text/title/table-content hash) since
re-parses produce different UUIDs. Pairing is one-to-one per signature
in document order; equal signatures with different full fingerprints
(formatting, metadata, spans) are reported as `changed`. Output:
`added`/`removed` summaries, `ChangedItem` records, counts, and an
`identical` property.

## B8 — Confidence & quality (`analysis/confidence.py`, `quality_report.py`)

- `assess_quality(document) -> QualityReport`: coverage scores in
  `[0,1]` — provenance, layout (paginated docs only), inline runs,
  table-grid integrity — plus `QualityFinding`s for gaps
  (`missing_provenance`, `missing_layout`, `low_runs_coverage`,
  `table_grid_conflict`, `empty_text_items`).
- `confidence_report(document) -> ConfidenceReport`: aggregates
  `ProvenanceRecord.confidence` values (`declared_mean`,
  `declared_count`, `coverage`) and embeds the quality report.
  `has_evidence=False` when no parser declared confidences — nothing
  is fabricated.

## B9 — Fidelity metrics (`analysis/fidelity.py`)

`compare_documents(reference, candidate) -> FidelityReport`:

- `text_similarity`: `difflib` ratio over normalized body text in tree
  order (headings, text, table cells included).
- `heading_match`: sequence similarity over the heading-level stream.
- `item_count_delta` / `table_count_delta`.
- `score`: mean of the ratio metrics.

Intended for parser round-trip checks and golden-corpus regression;
pixel/layout fidelity is out of scope.

## Non-goals / deferred

- B10 performance work — requires a committed benchmark baseline;
  premature without one.
- Column-aware reading order is opt-in; `compute_reading_order`
  semantics unchanged (M17).
- No PDF-parser changes: column detection works on any document with
  page-space `LayoutReference`s.

## Tests

`tests/test_analysis.py` — 17 tests covering diff pairing/change
detection, quality dimensions, confidence aggregation, fidelity
metrics, and column detection/ordering edge cases.
