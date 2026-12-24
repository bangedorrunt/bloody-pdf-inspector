# bloody-pdf-inspector

A pure-Blood port of [firecrawl/pdf-inspector](https://github.com/firecrawl/pdf-inspector)
(MIT), pinned at commit `fb599f2ff4637d96c09aa5cbdeaff6893e40bcbc`. No Rust, no C,
no FFI, no network: the library, CLI, verification harness, and fixtures are all
Blood.

**Status: Phase 1 — layout, tables, Markdown, bidi/RTL, base-14 metrics,
embedded glyph names, and verification.** The core PDF loader,
encodings/fonts, content-stream interpreter, text extractor, detector,
layout/reading order, table detection/formatting, Markdown pipeline, full
bidi/RTL resolution, base-14 Symbol/ZapfDingbats metrics, embedded TrueType
glyph-name resolution, Adobe Korea1 CMap, underline/strikeout detection,
layout complexity, per-page extraction, CLI, `pkg/verify` models, property
tests, and gated differential harness are implemented and green. Structure-tree
roles/tagged tables, region/table public APIs, math, and OCR/vision remain
deferred to later phases and are listed under **Documented gaps** below.

The Rust reference is vendored under `reference/pdf-inspector/` (source,
license, pinned commit) for comparison only; it is not built or linked by this
port. Reference fixtures live in `fixtures/`, reference Markdown snapshots in
`snapshots/`.

## Requirements

- Blood 0.0.19 (`export PATH="$HOME/.blood/bin:$PATH"`).
- Built-in `pkg/pdf` (resolved from the Blood package registry; see
  `package.lock`) for PDF object parsing. Missing pieces — ASCII85/LZW/
  RunLength filters, Flate raw-deflate fallback, encryption detection, xref
  repair with object-stream expansion, lenient page-tree collection, content
  tokenizer, fonts/CMaps — are implemented in this repo.
- `pkg/verify` (test dependency) for property tests and the verification models.
- No other runtime dependencies.

## Build, test, lint

```bash
export PATH="$HOME/.blood/bin:$PATH"

blood check                         # type/ownership/effect check
blood test                          # 169 tests: unit, fixture, snapshot, property, verify models
blood lint src cli/src              # 0 warnings
blood build pdf_inspector.main -o pdf_inspector
./pdf_inspector --version           # pdf_inspector 0.1.0
./pdf_inspector pdf2md --raw fixtures/base_encoding_without_differences.pdf
./pdf_inspector detect --json fixtures/scan_with_native_header_text.pdf

PDFI_DIFF=1 scripts/diff.sh         # gated differential harness vs Rust reference
scripts/build-release.sh            # optimized release binary: LTO + PGO trained on fixtures
```

`blood test` exits 2 when no test matches a filter; use `blood test --list` to
see test names. The built binary is ignored by git (`/pdf_inspector`).

The differential harness runs only with `PDFI_DIFF=1`. It expects the Rust
reference binaries at `~/.capy/work/pdfi-ref/pdf-inspector/target/release/`
(override with `PDFI_REF_DIR`), uses a temporary directory, and compares:

- detector JSON (`pdf_type`, `page_count`, `pages_needing_ocr`,
  `ocr_reasons_by_page`, `confidence`, `title`, `author`) on all 46 fixtures;
- Markdown (`pdf2md --raw`) on the 17 parity fixtures (the five Phase 0
  fixtures plus the 12 previously deferred snapshots closed in Phase 1).

Current result: **46/46 detector fixtures match, 17/17 Markdown parity fixtures
match**, 1 Markdown snapshot deferred (`2013-app2`, tagged structure-tree table)
and reported as a note.

## Benchmarks

`scripts/bench.py` compares the Blood binary against the Rust reference
binaries on the same machine, interleaving Blood and Rust runs per sample
(alternating order), with warmup and median wall time reported. It covers
`detect --json` and `pdf2md --raw` on every fixture (per-file and total), CLI
startup (`--help`, no args), repeated runs, and output parity on every run.

```bash
scripts/build-release.sh            # PGO + LTO release build -> ./pdf_inspector
python3 scripts/bench.py --samples 5 --warmup 1 --json bench.json
```

Measured on Mikasa (Apple M4 Max, macOS arm64), release builds, 5 samples,
median wall time:

| Benchmark | Blood | Rust | Speedup |
|---|---:|---:|---:|
| detect-pdf total (46 fixtures) | 313.1 ms | 548.4 ms | 1.75x |
| pdf2md total (46 fixtures) | 7521.1 ms | 30717.2 ms | 4.08x |
| detect bits_pilani_feedback (6.2 MB, 430 pages) | 161.4 ms | 276.5 ms | 1.71x |
| detect multiline_indent_cell_rect_grid (1.7 MB) | 34.1 ms | 74.3 ms | 2.18x |
| pdf2md bits_pilani_feedback | 6845.4 ms | 28429.5 ms | 4.15x |
| pdf2md multiline_indent_cell_rect_grid | 473.5 ms | 1821.5 ms | 3.85x |
| startup: --help | 2.3 ms | 3.4 ms | 1.48x |
| repeated: detect small x20 | 57.7 ms | 92.8 ms | 1.61x |
| repeated: pdf2md medium x10 | 77.8 ms | 138.7 ms | 1.78x |

Every fixture and every benchmark is faster in Blood; the smallest per-file
margin is 1.42x (CLI startup). Parity stays 46/46 detector and 17/17 Markdown
(`2013-app2` deferred).

## Library API

Namespace `pdf_inspector` (`src/lib.blood`):

```blood
// Memory entry points
process_pdf_mem(buffer: [u8]) -> Result<PdfProcessResult, PdfError>
detect_pdf_mem(buffer: [u8]) -> Result<PdfProcessResult, PdfError>
process_pdf_mem_with_options(buffer: [u8], options: PdfOptions) -> Result<PdfProcessResult, PdfError>
process_pdf_mem_with_config(buffer: [u8], config: DetectionConfig, markdown_options: MarkdownOptions) -> Result<PdfProcessResult, PdfError>
classify_pdf_mem(buffer: [u8]) -> Result<PdfClassification, PdfError>
extract_pages_markdown_mem(buffer: [u8], pages: Option<Vec<u32>>) -> Result<PagesExtractionResult, PdfError>

// File entry points (need { std.sys.Fs })
process_pdf(path: str) -> Result<PdfProcessResult, PdfError>
detect_pdf(path: str) -> Result<PdfProcessResult, PdfError>
process_pdf_with_options(path: str, options: PdfOptions) -> Result<PdfProcessResult, PdfError>
process_pdf_with_config(path: str, config: DetectionConfig, markdown_options: MarkdownOptions) -> Result<PdfProcessResult, PdfError>
process_pdf_with_config_pages(path: str, config: DetectionConfig, markdown_options: MarkdownOptions, page_filter: Option<Vec<u32>>) -> Result<PdfProcessResult, PdfError>
extract_pages_markdown(path: str, pages: Option<Vec<u32>>) -> Result<PagesExtractionResult, PdfError>
```

`PdfProcessResult` carries `pdf_type`, `markdown`, `page_count`,
`pages_needing_ocr` (1-indexed), `ocr_reasons_by_page`, document-info fields
(`title`, `author`, `subject`, `keywords`, `creator`, `producer`,
`creation_date`, `mod_date`), `confidence`, `layout`, `has_encoding_issues`,
and `cmap_gaps`. `classify_pdf_mem` returns 0-indexed OCR pages, matching the
reference.

CLI (`cli/src/main.blood`, binary `pdf_inspector`):

```text
pdf_inspector pdf2md <file> [--raw] [--json] [--detect-only]
pdf_inspector detect <file> [--json]
pdf_inspector --version | --help
```

## Module map

- `src/types.blood` — public types, options, errors, constants.
- `src/encoding_tables.blood` — generated base encodings (Standard, WinAnsi,
  MacRoman, MacExpert, Symbol, ZapfDingbats), 3304 glyph names, base-14 width
  tables for Courier/Helvetica/Times (regular/bold/oblique/bold-oblique).
- `src/base14_metrics.blood` — Symbol and ZapfDingbats base-14 width metrics.
- `src/encoding.blood` — text-string decoding, glyph-name lookup, ligature
  expansion, font style heuristics, garbage/CID-garbage detection, encoding
  issue detection.
- `src/tounicode.blood` — ToUnicode CMap parsing, lookup, decoding, and
  `CidDecodeStats`.
- `src/adobe_korea1.blood` — Adobe Korea1 CMap table for CJK decoding.
- `src/pdf_doc.blood` — PDF loading, header validation, encryption marker
  detection, xref repair (classic rebuild, object-stream expansion, `/Info`
  preservation), lenient page-tree collection, object/dict helpers, stream
  filters (Flate with raw-deflate fallback, ASCIIHex, ASCII85, LZW, RunLength)
  and PNG/TIFF predictors.
- `src/fonts.blood` — font dictionaries, simple/Type0 parsing, `/W` arrays,
  `/Differences`, base-14 width fallback, decoding, string widths.
- `src/ttf.blood`, `src/mac_glyph_order.blood`, `src/glyph_resolve.blood` —
  embedded TrueType `cmap`/glyph-name resolution and Mac glyph ordering.
- `src/content_stream.blood` — tokenizer, geometry, page content interpreter
  (`q/Q/cm/BT/ET/Tf/TL/Tr/Tc/Tw/Tz/Ts/Td/TD/Tm/T*/Tj/TJ/'/"`, `Do` forms and
  images, paths/rects, marked content), TJ sub-run splitting and tracking.
- `src/extractor.blood` — line grouping, super/subscript merging and digit
  fusion, line formatting (`**`, `*`, `<u>`, `<s>`, `<sup>`, `<sub>`), document
  extraction, text-quality analysis.
- `src/underline.blood` — geometric underline/strikeout detection with
  repeated-ruling, segmented-row, tabular, fraction, flanking-vertical,
  connected-graphics, and snug-owner filters.
- `src/bidi_tables.blood`, `src/bidi.blood` — Unicode bidi classes, mirroring,
  paired brackets, presentation-form normalization, UBA levels, visual/logical
  conversion, and `logical_line_order`.
- `src/text_utils.blood` — shared text and item helpers.
- `src/merge.blood` — fragment line grouping, item merging, TJ tracking,
  bidi line ordering, and overlap preservation.
- `src/layout.blood` — single-column and multi-column line grouping,
  newspaper/tabular ordering, straggler splitting, banded layout, and
  table-page skip.
- `src/detector.blood` — page analysis (text ops, images, templates, vector
  text, invisible text, font signals), classification, OCR routing, newspaper
  layout signal, document info; pure `classify_page_analyses` used by the
  verify SUT.
- `src/markdown.blood` — positioned items to Markdown orchestration: table
  detection per page, page-number removal mask, furniture stripping, heading
  and paragraph emission.
- `src/markdown_analysis.blood` — font statistics, heading tiers, paragraph
  thresholds, isolation and wrapped-bold analysis.
- `src/markdown_classify.blood` — line classification (headings, lists, code,
  captions, furniture).
- `src/markdown_heading.blood` — heading level detection and sequence
  classification.
- `src/markdown_preprocess.blood` — line preprocessing and cleanup.
- `src/markdown_furniture.blood` — repeated header/footer detection and
  stripping.
- `src/markdown_postprocess.blood` — spacing, hyphenation/dehyphenation,
  page-number and URL cleanup.
- `src/markdown_convert.blood` — Markdown emission for paragraphs, headings,
  lists, code, tables, images, links, and inline decorations.
- `src/tables.blood`, `src/tables_rects.blood`, `src/tables_lines.blood`,
  `src/tables_heuristic.blood`, `src/tables_grid.blood`,
  `src/tables_cell_text.blood`, `src/tables_columns.blood`,
  `src/tables_financial.blood`, `src/tables_format.blood` — table detection
  from rects, lines, and heuristics; grid assignment, merged cells, cell
  cleanup, financial/TOC handling, and Markdown formatting.
- `src/lib.blood` — public API and pipeline (`detect → extract → layout
  complexity → Markdown`, Mixed invisible-text retry, garbage-text handling,
  sparse-extraction OCR flag, per-page extraction).
- `src/verify/detector_model.blood` — `pkg/verify` model of detector
  classification/OCR routing, conformance SUT over `classify_page_analyses`,
  six planted-bug mutants, and six broken SUTs.
- `src/verify/unionfind_model.blood` — union-find model with union-by-rank,
  path compression, component-size and merge invariants, conformance SUT over
  the real `UnionFind`, planted mutants, and broken SUTs.
- `src/verify/table_pipeline_model.blood` — table validate/format pipeline
  model, conformance SUT over `Table.new` / `is_complete_data_table` /
  `table_to_markdown`, planted mutants, and broken SUTs.
- `src/verify/reading_order_model.blood` — reading-order pipeline model,
  conformance SUT over `group_into_lines_layout`, planted mutants, and broken
  SUTs.
- `src/verify/bidi_pipeline_model.blood` — bidi round-trip pipeline model,
  conformance SUT over `logical_to_visual` / `visual_to_logical`, planted
  mutants, and broken SUTs.
- `src/verify/*_model_tests.blood` — exhaustive exploration, conformance,
  mutation checks, honest-survives, and broken-SUT checks.
- `src/*_tests.blood` — unit, fixture, snapshot, property, and API tests.
- `cli/src/main.blood` — minimal `pdf2md`/`detect` CLI for tests and the
  differential harness.
- `scripts/gen_tables.py`, `scripts/gen_bidi_tables.py`,
  `scripts/gen_korea1_table.py` — generated-table scripts.

## Verification

- **Detector model** (`src/verify/detector_model.blood`): abstract state over
  up to two pages, six page profiles (empty, text, scan, vector, invisible,
  garbled), config (`min_ops`, threshold), and output (type, confidence, OCR
  mask, per-page reasons). Invariants cover idle cleanliness, result presence,
  confidence range, OCR mask bounds, scanned-not-text, threshold respect,
  OCR pages for image docs, text-based OCR only on garbled pages, mixed
  confidence, mixed OCR non-empty, and OCR/reason consistency. Conformance SUT
  calls the real `classify_page_analyses`; six planted bugs are caught and the
  honest proof survives.
- **Union-find model** (`src/verify/unionfind_model.blood`): abstract
  union-find over up to four elements with union-by-rank and path compression.
  Invariants cover parent/rank/size bounds, acyclicity, component-size
  consistency, find-returns-root, size-returns-component, and
  union-merges-components. Conformance SUT drives the real `UnionFind`; planted
  no-op-union, wrong-find, and wrong-size bugs are caught; broken SUTs that
  skip union or misreport find are caught.
- **Table pipeline model** (`src/verify/table_pipeline_model.blood`): load,
  validate, format phases for data and TOC tables. Invariants cover idle/loaded
  cleanliness, completeness rule, and formatted row/column/markdown shape.
  Conformance SUT uses real `Table.new`, `is_complete_data_table`, and
  `table_to_markdown`; planted always-complete, dropped-row, extra-column, and
  empty-markdown bugs are caught; broken SUTs are caught.
- **Reading-order model** (`src/verify/reading_order_model.blood`): load,
  detect-columns, assign, order, emit phases. Invariants cover column validity,
  assignment/order completeness, and emitted item uniqueness. Conformance SUT
  calls real `group_into_lines_layout`; planted dropped-item, duplicate-item,
  zero-column, and dropped-order bugs are caught; broken SUTs are caught.
- **Bidi pipeline model** (`src/verify/bidi_pipeline_model.blood`): load,
  resolve, emit phases over empty/LTR/RTL/mixed text and both base directions.
  Invariants cover input length, script flags, output length preservation, and
  round-trip preservation. Conformance SUT calls real `logical_to_visual` and
  `visual_to_logical`; planted dropped-character, duplicated-character, and
  broken-roundtrip bugs are caught; broken SUTs are caught.
- **Property tests** (`src/property_tests.blood`): tokenizer never traps on
  arbitrary bytes; `expand_ligatures` is idempotent and strips controls;
  `decode_pdf_text_string` never traps; detector classification invariants
  hold over random page profiles/configs; bidi reordering preserves length and
  characters; underline detection only marks candidate text items;
  `table_to_markdown` emits a header separator and every row; reading order
  preserves every item exactly once.
- **Fixture tests** (`src/detector_fixture_tests.blood`): all 46 fixtures match
  the reference detector's type, confidence, OCR pages/reasons, page count,
  title, and author (including the encrypted error).
- **Snapshot tests** (`src/snapshot_tests.blood`): the 17 parity snapshots
  match the vendored reference Markdown; `2013-app2` remains deferred.
- **Layout complexity tests** (`src/lib_tests.blood`): table and column
  fixtures report complex layout pages.

## Phase plan

- **Phase 0 (complete)** — scaffold, core types, PDF loader with xref repair
  and object-stream expansion, encodings/fonts/CMaps, content-stream
  interpreter, extractor with script merging, detector with OCR routing,
  Markdown core, per-page extraction, CLI, fixtures/snapshots, property tests,
  detector verify model, gated differential harness, README/report.
- **Phase 1 (complete)** — layout/reading order (multi-column, newspaper/tabular
  ordering, straggler splitting, banded layout, table-page skip), tables
  (rect/line/heuristic detection and Markdown formatting), Markdown
  convert/heading/analysis/furniture/postprocess, full bidi/RTL (UBA,
  mirroring, presentation forms, mixed direction, glyph-by-glyph runs),
  base-14 Symbol/ZapfDingbats metrics, embedded TrueType glyph names, Adobe
  Korea1 CMap, underline/strikeout detection, layout complexity, 12 deferred
  Markdown snapshots closed, and new `pkg/verify` models + property tests.
- **Phase 2** — structure tree (tagged PDF roles, MCID mapping, tagged tables),
  region text extraction, table extraction APIs, vector-grid detection, math
  (glyph/latex), and remaining robustness work.
- **Out of scope (per user directive)** — Python/Node/WASM bindings, OCR,
  vision models, hosted services, and non-core language bindings. The CLI is
  minimal and exists for tests and the differential harness.

## Documented gaps (Phase 1)

- **Tagged structure-tree tables**: `2013-app2` uses a PDF structure tree
  (`/StructTreeRoot` table roles) in the reference; structure-tree role/MCID
  mapping and tagged-table detection are Phase 2. The fixture is deferred and
  reported by the differential harness.
- **Region/table public APIs and math**: region text extraction, table
  extraction APIs, and math/LaTeX are not implemented in Phase 1.
- **Layout complexity heuristics**: `pages_with_tables` and
  `pages_with_columns` are wired through the port's table and column
  detectors; ambiguous pages can differ from the reference's full chart-region
  and side-by-side band analysis.
- **`processing_time_ms`**: reported as 0 (no clock dependency in the pure
  library).
- **`cmap_gaps`**: populated from extraction CMap stats; embedded-font cmap
  gap reporting is limited to the resolved glyph-name path.
- **OCR/vision**: out of scope; OCR flags and reasons are reported for the
  caller.

## Reference pin

- Repository: `firecrawl/pdf-inspector`, commit
  `fb599f2ff4637d96c09aa5cbdeaff6893e40bcbc`, MIT license.
- Vendored source: `reference/pdf-inspector/` (see `PINNED_COMMIT`).
- License: `LICENSE` (MIT copy of the reference).
- Fixtures: `fixtures/` (47 entries including `fonts/`), snapshots:
  `snapshots/` (18 reference Markdown files).
- Table generators: `scripts/gen_tables.py`, `scripts/gen_bidi_tables.py`, `scripts/gen_korea1_table.py`, and `scripts/enc_tables.txt`.
