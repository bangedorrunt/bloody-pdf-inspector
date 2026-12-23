# bloodypdfinspector

A pure-Blood port of [firecrawl/pdf-inspector](https://github.com/firecrawl/pdf-inspector)
(MIT), pinned at commit `fb599f2ff4637d96c09aa5cbdeaff6893e40bcbc`. No Rust, no C,
no FFI, no network: the library, CLI, verification harness, and fixtures are all
Blood.

**Status: Phase 0 — core library, detection, Markdown, verification, and
differential harness.** The core PDF loader, encodings/fonts, content-stream
interpreter, text extractor, detector, Markdown converter, per-page extraction,
CLI, `pkg/verify` detector model, property tests, and gated differential
harness are implemented and green. Tables, structure-tree roles, region/table
APIs, math, full bidi/RTL layout, embedded TrueType glyph-name resolution, and
CJK/CMap tables are deferred to later phases and listed under **Documented
gaps** below.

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
- `pkg/verify` (test dependency) for property tests and the detector model.
- No other runtime dependencies.

## Build, test, lint

```bash
export PATH="$HOME/.blood/bin:$PATH"

blood check                         # type/ownership/effect check
blood test                          # 41 tests: unit, fixture, snapshot, property, verify model
blood lint src cli/src              # 0 warnings
blood build pdf_inspector.main -o pdf_inspector
./pdf_inspector --version           # pdf_inspector 0.1.0
./pdf_inspector pdf2md --raw fixtures/base_encoding_without_differences.pdf
./pdf_inspector detect --json fixtures/scan_with_native_header_text.pdf

PDFI_DIFF=1 scripts/diff.sh         # gated differential harness vs Rust reference
```

`blood test` exits 2 when no test matches a filter; use `blood test --list` to
see test names. The built binary is ignored by git (`/pdf_inspector`).

The differential harness runs only with `PDFI_DIFF=1`. It expects the Rust
reference binaries at `~/.capy/work/pdfi-ref/pdf-inspector/target/release/`
(override with `PDFI_REF_DIR`), uses a temporary directory, and compares:

- detector JSON (`pdf_type`, `page_count`, `pages_needing_ocr`,
  `ocr_reasons_by_page`, `confidence`, `title`, `author`) on all 45 fixtures;
- Markdown (`pdf2md --raw`) on the five Phase 0 parity fixtures.

Current result: **45/45 detector fixtures match, 5/5 Markdown parity fixtures
match**, 13 Markdown snapshots deferred and reported as notes.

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
- `src/encoding.blood` — text-string decoding, glyph-name lookup, ligature
  expansion, font style heuristics, garbage/CID-garbage detection, encoding
  issue detection.
- `src/tounicode.blood` — ToUnicode CMap parsing, lookup, decoding, and
  `CidDecodeStats`.
- `src/pdf_doc.blood` — PDF loading, header validation, encryption marker
  detection, xref repair (classic rebuild, object-stream expansion, `/Info`
  preservation), lenient page-tree collection, object/dict helpers, stream
  filters (Flate with raw-deflate fallback, ASCIIHex, ASCII85, LZW, RunLength)
  and PNG/TIFF predictors.
- `src/fonts.blood` — font dictionaries, simple/Type0 parsing, `/W` arrays,
  `/Differences`, base-14 width fallback, decoding, string widths.
- `src/content_stream.blood` — tokenizer, geometry, page content interpreter
  (`q/Q/cm/BT/ET/Tf/TL/Tr/Tc/Tw/Tz/Ts/Td/TD/Tm/T*/Tj/TJ/'/"`, `Do` forms and
  images, paths/rects, marked content).
- `src/extractor.blood` — line grouping, super/subscript merging and digit
  fusion, line formatting (`**`, `*`, `<u>`, `<s>`, `<sup>`, `<sub>`), document
  extraction, text-quality analysis, simple pure-RTL line reversal.
- `src/detector.blood` — page analysis (text ops, images, templates, vector
  text, invisible text, font signals), classification, OCR routing, newspaper
  layout signal, document info; pure `classify_page_analyses` used by the
  verify SUT.
- `src/markdown.blood` — positioned items to Markdown: headings by font-size
  tiers and rarity/isolation, paragraphs, lists, code blocks (monospace),
  captions, bold/italic/underline/strikeout, sup/sub, URL links, page breaks,
  post-processing (spaces, hyphenation, page numbers, URLs).
- `src/lib.blood` — public API and pipeline (`detect → extract → Markdown`,
  Mixed invisible-text retry, garbage-text handling, sparse-extraction OCR
  flag, per-page extraction).
- `src/verify/detector_model.blood` — `pkg/verify` model of detector
  classification/OCR routing, conformance SUT over `classify_page_analyses`,
  six planted-bug mutants, and six broken SUTs.
- `src/verify/detector_model_tests.blood` — exhaustive exploration,
  conformance, mutation checks, honest-survives, broken-SUT checks, and an
  exhaustive model-vs-real equivalence test over every configuration.
- `src/*_tests.blood` — unit, fixture, snapshot, property, and API tests.
- `cli/src/main.blood` — minimal `pdf2md`/`detect` CLI for tests and the
  differential harness.

## Verification

- **Detector model** (`src/verify/detector_model.blood`): abstract state over
  up to two pages, six page profiles (empty, text, scan, vector, invisible,
  garbled), config (`min_ops`, threshold), and output (type, confidence, OCR
  mask, per-page reasons). Invariants cover idle cleanliness, result presence,
  confidence range, OCR mask bounds, scanned-not-text, threshold respect,
  OCR pages for image docs, text-based OCR only on garbled pages, mixed
  confidence, mixed OCR non-empty, and OCR/reason consistency.
- **Conformance SUT** calls the real `classify_page_analyses` on
  `PageAnalysis` values built from the model's page profiles.
- **Mutation checks**: six planted bugs (drop OCR pages, scanned-as-text, drop
  garbled reason, wrong mixed confidence, extra text OCR pages, ignore
  threshold) are each caught by `verify.breaks`; the honest proof survives.
- **Broken SUTs**: conformance catches SUTs that drop OCR pages or ignore the
  threshold.
- **Property tests** (`src/property_tests.blood`): tokenizer never traps on
  arbitrary bytes; `expand_ligatures` is idempotent and strips controls;
  `decode_pdf_text_string` never traps; detector classification invariants
  hold over random page profiles/configs.
- **Fixture tests** (`src/detector_fixture_tests.blood`): all 45 fixtures match
  the reference detector's type, confidence, OCR pages/reasons, page count,
  title, and author (including the encrypted error).
- **Snapshot tests** (`src/snapshot_tests.blood`): the five Phase 0 parity
  snapshots match the vendored reference Markdown.

## Phase plan

- **Phase 0 (this repo state)** — scaffold, core types, PDF loader with xref
  repair and object-stream expansion, encodings/fonts/CMaps, content-stream
  interpreter, extractor with script merging, detector with OCR routing,
  Markdown core, per-page extraction, CLI, fixtures/snapshots, property tests,
  detector verify model, gated differential harness, README/report.
- **Phase 1** — tables (line/rect/heuristic detection and Markdown tables),
  layout complexity (`pages_with_tables`, `pages_with_columns`, `is_complex`),
  furniture stripping (repeated headers/footers), heading sequence and wrapped
  bold heading heuristics.
- **Phase 2** — structure tree (tagged PDF roles, MCID mapping, tagged tables),
  region text extraction, table extraction APIs, vector-grid detection.
- **Phase 3** — math (glyph/latex), full bidi/RTL layout (mixed direction,
  Arabic presentation forms, glyph-by-glyph runs), embedded TrueType
  glyph-name resolution, CJK/CMap tables, remaining base-14 Symbol/ZapfDingbats
  metrics.
- **Out of scope (per user directive)** — Python/Node/WASM bindings, OCR,
  vision models, hosted services, and non-core language bindings. The CLI is
  minimal and exists for tests and the differential harness.

## Documented gaps (Phase 0)

- **Tables and layout complexity**: table detection/formatting is not
  implemented; `layout` is always the default (`is_complex: false`, empty
  table/column page lists). Snapshots involving tables (`nexo-price-en`,
  `p1244-1996`, `real-estate-pricing`, `td9264`, `thermo-freon12`,
  `shannon-entropy-p1-2`, `2013-app2`) differ from the reference.
- **Full bidi/RTL**: only pure-RTL lines (no Latin/digits) are reversed
  cluster-wise; mixed-direction lines, Arabic presentation forms (NFKC
  shaping), and glyph-by-glyph RTL runs are deferred. `hebrew_visual_order`
  matches; the other RTL snapshots are deferred.
- **Embedded TrueType glyph names**: `glyph_names_in_embedded_fonts` is not
  decoded through the embedded font's `cmap`/glyph names; the fixture is
  deferred.
- **Structure tree, regions, tables APIs, math, vision/OCR**: not implemented
  in Phase 0.
- **Base-14 metrics**: Courier/Helvetica/Times tables are generated; Symbol and
  ZapfDingbats width tables are not yet generated (their encodings and glyph
  names are).
- **Furniture stripping**: repeated header/footer removal is not implemented;
  `strip_headers_footers` is accepted but currently a no-op.
- **`processing_time_ms`**: reported as 0 (no clock dependency in the pure
  library).
- **`cmap_gaps`**: populated from extraction CMap stats; embedded-font cmap
  gap reporting is deferred with embedded glyph names.

## Reference pin

- Repository: `firecrawl/pdf-inspector`, commit
  `fb599f2ff4637d96c09aa5cbdeaff6893e40bcbc`, MIT license.
- Vendored source: `reference/pdf-inspector/` (see `PINNED_COMMIT`).
- License: `LICENSE` (MIT copy of the reference).
- Fixtures: `fixtures/` (47 entries including `fonts/`), snapshots:
  `snapshots/` (18 reference Markdown files).
- Table generator: `scripts/gen_tables.py` and `scripts/enc_tables.txt`.
