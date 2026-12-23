# CHIE-31 — bloody-pdf-inspector Phase 1: layout, tables, markdown, bidi, base-14, glyph names, verification

## Outcome

Shipped Phase 1 of the pure-Blood port of `firecrawl/pdf-inspector` (MIT,
pinned `fb599f2ff4637d96c09aa5cbdeaff6893e40bcbc`) in
`bangedorrunt/bloody-pdf-inspector` (renamed from `bloodypdfinspector`; package
name/namespace remain `pdf_inspector`). No Rust, C, FFI, or network in the
port; the Rust reference remains vendored under `reference/pdf-inspector/` for
comparison only.

**Shipped**

- Layout/reading order: `src/layout.blood` (single-column and multi-column
  line grouping, newspaper/tabular ordering, straggler splitting, banded
  layout, table-page skip), `src/merge.blood` (fragment line grouping, item
  merging, TJ tracking, bidi line ordering), `src/text_utils.blood`.
- Tables: `src/tables.blood`, `src/tables_rects.blood`,
  `src/tables_lines.blood`, `src/tables_heuristic.blood`,
  `src/tables_grid.blood`, `src/tables_cell_text.blood`,
  `src/tables_columns.blood`, `src/tables_financial.blood`,
  `src/tables_format.blood` — rect/line/heuristic detection, grid assignment,
  merged cells, cell cleanup, TOC/financial handling, Markdown formatting.
- Markdown pipeline: split into `src/markdown_analysis.blood`,
  `src/markdown_classify.blood`, `src/markdown_heading.blood`,
  `src/markdown_preprocess.blood`, `src/markdown_furniture.blood`,
  `src/markdown_postprocess.blood`, `src/markdown_convert.blood`, and
  `src/markdown.blood` (table detection per page, page-number removal mask,
  hint-region heuristic tables, heading/paragraph/furniture/postprocess).
- Bidi/RTL: `src/bidi_tables.blood`, `src/bidi.blood` (Unicode bidi classes,
  mirroring, paired brackets, presentation-form normalization, UBA levels,
  visual/logical conversion, `logical_line_order`), `src/bidi_tests.blood`.
- Base-14 Symbol/ZapfDingbats metrics: `src/base14_metrics.blood` and tests.
- Embedded TrueType glyph names: `src/ttf.blood`, `src/mac_glyph_order.blood`,
  `src/glyph_resolve.blood`, `src/ttf_tests.blood`.
- CJK CMap: `src/adobe_korea1.blood` (Adobe Korea1 table).
- Underline/strikeout: `src/underline.blood` — full geometric port with
  repeated-ruling, segmented-row, tabular, fraction, flanking-vertical,
  connected-graphics, snug-owner, and strike-rescue filters; `PdfLine` now
  carries `stroke_width`.
- Layout complexity: `compute_layout_complexity` in `src/lib.blood` populates
  `pages_with_tables`, `pages_with_columns`, and `is_complex` for
  `process_pdf_mem` and `extract_pages_markdown_mem`.
- Detector refinements and 45/45 detector parity retained.
- Verification: new `pkg/verify` models with conformance SUTs, planted mutants,
  honest-survives checks, and broken-SUT checks:
  - `src/verify/unionfind_model.blood` + tests (real `UnionFind`).
  - `src/verify/table_pipeline_model.blood` + tests (real `Table.new`,
    `is_complete_data_table`, `table_to_markdown`).
  - `src/verify/reading_order_model.blood` + tests (real
    `group_into_lines_layout`).
  - `src/verify/bidi_pipeline_model.blood` + tests (real `logical_to_visual` /
    `visual_to_logical`).
  - Existing detector model retained.
- Property tests added for bidi length/character preservation, underline
  candidate invariants, `table_to_markdown` shape, and reading-order item
  preservation.
- Differential harness updated: 17 Markdown parity fixtures (the five Phase 0
  fixtures plus 12 previously deferred snapshots now matching); one deferred
  snapshot remains (`2013-app2`).
- README updated for Phase 1 status, module map, verification, phase plan,
  documented gaps, and repo name `bloody-pdf-inspector`.
- Git remote updated to `https://github.com/bangedorrunt/bloody-pdf-inspector.git`.

**Gates**

- `blood check` — ok.
- `blood test` — 163 picked, 163 passed, 0 failed, 0 refused (102 executed,
  61 cached).
- `blood lint src cli/src` — exit 0, 0 warnings/errors (advice-only diagnostics
  remain).
- `blood build pdf_inspector.main -o pdf_inspector` — ok.
- `PDFI_DIFF=1 scripts/diff.sh` — detector parity 45/45 fixtures; Markdown
  parity 17/17 fixtures; 1 deferred snapshot (`2013-app2`, tagged
  structure-tree table; ref 30062 bytes, ours 30099 bytes).

**Deferred / documented gaps**

- `2013-app2` uses the reference's PDF structure-tree table detection
  (`/StructTreeRoot` roles/MCIDs); structure-tree roles and tagged tables are
  Phase 2. The snapshot is deferred and reported by the harness.
- Region/table public APIs, math/LaTeX, and OCR/vision remain out of Phase 1.
- Layout complexity is wired through the port's table/column detectors; on
  ambiguous pages it can differ from the reference's full chart-region and
  side-by-side band analysis.
- `processing_time_ms` remains 0; embedded-font cmap gap reporting is limited
  to the resolved glyph-name path.

## PR

No PR; pushed directly to `main` of `bangedorrunt/bloody-pdf-inspector`.
Code commit: `2915fc6` (`Phase 1: layout, tables, markdown, bidi, base-14,
glyph names, verification`). Report commit follows.

## Needs

None.

## Cost

One crew thread (deepseek flash), no external spend.

## Lesson

- Blood 0.0.19 traps that mattered: `let mut` is gone; `Vec` indexing yields
  views, so mutate `v[i].field` directly or clone before moving; `move`
  parameters are needed when returning an owned `Vec`; `priv` helpers are
  visible across sibling files in the same namespace but not across
  namespaces; `blood lint --fix` can add `@derive(Copy)` and then require a
  second pass to remove now-redundant `.clone()` calls.
- The td9264 underline diff was not a rule-geometry bug alone: the reference
  keeps repeated-span rules when they snugly own a row and discards
  same-row segmented rules; porting the full filter set (plus `stroke_width`
  on `PdfLine`) closed the snapshot exactly.
- Dehyphenation suffix matching (`sta- bilized` matching the word
  `stabilized`) was fixed by requiring a word-start boundary in both the
  vocabulary scrub and join passes; this closed `real-estate-pricing`.
- Structure-tree table detection is a separate ~3.2k-line subsystem in the
  reference; deferring `2013-app2` to Phase 2 was the honest scope call rather
  than approximating a tagged table with the heuristic detector.
