# bloody-pdf-inspector

A pure-Blood port of [firecrawl/pdf-inspector](https://github.com/firecrawl/pdf-inspector)
(MIT), pinned at commit `fb599f2ff4637d96c09aa5cbdeaff6893e40bcbc`. No Rust, no C,
no FFI, no network: the library, CLI, verification harness, and fixtures are all
Blood.

**Status: Phase 2 complete — full parity with the vendored reference on the
46-fixture corpus.** The loader (encryption/decryption, xref repair, form bbox
repair, overlong numerals, stream filters/predictors), encodings/fonts/CMaps
(full 4,532-entry glyph table, 168 embedded bcmaps, Type1 builtin encodings,
TrueType/CFF metadata, ToUnicode variable-length/3-byte/subset/control-repair),
content-stream interpreter (Form XObjects, inline images, ActualText, painted
bold/colour/strikeout, clip boundaries, word gaps, underline/strikeout),
extractor pipeline (merge, scripts, links, AcroForm fields, positioned APIs,
display frame, page box), detector (reference content scan, form recursion,
inline images, masks, budgets, font fallback), layout/reading order, table
detection/formatting, Markdown pipeline, Phase 2 APIs (structure tree/tagged
tables, region text/table extraction, vector grid, math/LaTeX, form bbox
widening), CLI, `pkg/verify` models, property tests, and the gated differential
harness are implemented and green.

The Rust reference is vendored under `reference/pdf-inspector/` (source,
license, pinned commit) for comparison only; it is not built or linked by this
port. Reference fixtures live in `fixtures/`, reference Markdown snapshots in
`snapshots/`.

## Requirements

- Blood 0.0.21 (`export PATH="$HOME/.blood/bin:$PATH"`).
- Built-in `pkg/pdf` (resolved from the Blood package registry; see
  `package.lock`) for PDF object parsing. Missing pieces — ASCII85/LZW/
  RunLength filters, Flate raw-deflate fallback, encryption/decryption, xref
  repair with object-stream expansion, lenient page-tree collection, content
  tokenizer, fonts/CMaps — are implemented in this repo.
- `pkg/verify` (test dependency) for property tests and the verification models.
- No other runtime dependencies.

## Build, test, lint

```bash
export PATH="$HOME/.blood/bin:$PATH"

blood check                         # type/ownership/effect check
blood test                          # 1125 tests: unit, fixture, snapshot, property, verify models
blood lint src cli/src              # exit 0; advice-only diagnostics (see Lint below)
blood build pdf_inspector.main -o pdf_inspector
./pdf_inspector --version           # pdf_inspector 0.1.0
./pdf_inspector pdf2md --raw fixtures/base_encoding_without_differences.pdf
./pdf_inspector detect --json fixtures/scan_with_native_header_text.pdf

PDFI_DIFF=1 scripts/diff.sh         # gated differential harness vs Rust reference
scripts/build-release.sh            # optimized release binary: LTO + PGO trained on fixtures
```

`blood test` exits 2 when no test matches a filter; use `blood test --list` to
see test names. The built binary is ignored by git (`/pdf_inspector`).

**Lint:** `blood lint src cli/src` exits 0 and prints advice-only diagnostics
(no warnings or errors). `blood-lint.json` allows `unwired_export` and
`clone_in_loop`; the remaining advice covers style suggestions such as
`unmarked_copy`, `manual_for_else`, `needless_clone`, `indexed_for_mut`,
`large_copy_struct`, and `shadowed_param`.

## Differential harness

The differential harness runs only with `PDFI_DIFF=1`. It expects the Rust
reference binaries at `~/.capy/work/pdfi-ref/pdf-inspector/target/release/`
(override with `PDFI_REF_DIR`), uses a temporary directory, and compares all 46
fixtures:

- detector JSON (`pdf_type`, `page_count`, `pages_needing_ocr`,
  `ocr_reasons_by_page`, `confidence`, `title`, `author`, and the full detect
  schema fields);
- Markdown (`pdf2md --raw`) on all 46 fixtures;
- `pdf2md --raw` exit codes on all 46 fixtures;
- `pdf2md --json` schema keys and core fields (`markdown_length`,
  `pages_with_tables`, `pages_with_columns`, `is_complex`, `has_encoding_issues`,
  `pages_needing_ocr`, `ocr_reasons_by_page`, document info).

Current result:

- detector parity: **45/46 fixtures match**, 1 documented divergence
  (`shinagawa_identity_h`);
- markdown parity: **45/46 fixtures match**, 1 documented divergence
  (`shinagawa_identity_h`);
- `pdf2md --raw` exit codes: **46/46 match**;
- JSON schema parity: **0 issues** (only the documented `shinagawa_identity_h`
  fields differ).

`--items-json` was also compared against the reference binary on all 46
fixtures: **45/46 are byte-identical**; only `shinagawa_identity_h` differs
(documented below). The 23 synthetic fixtures under `fixtures/synth/` cover
LZW KwKwK/clear/table-full, Form-only/nested/own-resource/white-filled/
unbalanced-Q/budget-DAG text, inline images, rotated pages, ActualText
(inline/FFFD/named/nested), links, mixed scanned pages, and zero-page PDFs;
all match the reference except the documented ActualText spec-correctness
divergences below. TIFF predictor cases are covered by unit tests in
`src/regression_predictor_tests.blood`.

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

Measured on Mikasa (Apple M4 Max, macOS arm64), release PGO+LTO build, 5
samples, median wall time:

| Fixture | detect Blood ms | detect Rust ms | detect speedup | pdf2md Blood ms | pdf2md Rust ms | pdf2md speedup |
|---|---:|---:|---:|---:|---:|---:|
| `2013-app2` | 5.7 | 12.4 | 2.20x | 25.9 | 43.1 | 1.66x |
| `accessory_building_permit_prose_frame` | 5.1 | 5.9 | 1.15x | 9.8 | 18.5 | 1.88x |
| `author_block_superscripts` | 2.7 | 4.1 | 1.52x | 3.7 | 8.5 | 2.32x |
| `bare_name_struct` | 2.6 | 4.1 | 1.58x | 3.1 | 8.1 | 2.57x |
| `base_encoding_without_differences` | 2.4 | 4.0 | 1.65x | 3.0 | 8.1 | 2.70x |
| `bits_pilani_feedback` | 147.6 | 292.5 | 1.98x | 2966.9 | 27435.2 | 9.25x |
| `broken_startxref_pointer` | 3.2 | 5.5 | 1.74x | 3.0 | 7.7 | 2.57x |
| `cropbox_offset_origin` | 2.9 | 4.4 | 1.53x | 3.1 | 7.0 | 2.27x |
| `encrypted-secret123` | 6.0 | 9.6 | 1.59x | 5.6 | 7.6 | 1.36x |
| `firecrawl_docs_tagged` | 4.0 | 7.1 | 1.77x | 8.2 | 15.1 | 1.85x |
| `font_metadata_faces` | 3.3 | 4.7 | 1.42x | 3.7 | 8.4 | 2.25x |
| `forecast_table_chart` | 5.3 | 10.5 | 1.99x | 3.9 | 9.4 | 2.40x |
| `glyph_names_in_embedded_fonts` | 6.0 | 11.9 | 1.99x | 3.3 | 8.0 | 2.39x |
| `government_positions_women` | 5.7 | 8.9 | 1.57x | 5.2 | 10.7 | 2.08x |
| `greencomp_competence` | 7.2 | 14.4 | 2.01x | 12.4 | 34.3 | 2.76x |
| `handmade-mixed` | 5.7 | 8.5 | 1.47x | 2.8 | 4.3 | 1.53x |
| `hebrew_visual_order` | 5.8 | 10.6 | 1.83x | 3.0 | 7.9 | 2.63x |
| `ligature_glyph_names` | 5.1 | 7.9 | 1.56x | 2.9 | 7.5 | 2.59x |
| `math_scripts` | 5.4 | 7.0 | 1.29x | 3.1 | 7.5 | 2.39x |
| `multiline_indent_cell_rect_grid` | 39.6 | 97.3 | 2.46x | 599.3 | 1768.5 | 2.95x |
| `nexo-price-en` | 4.5 | 5.0 | 1.11x | 8.4 | 14.4 | 1.72x |
| `p1244-1996` | 3.6 | 5.5 | 1.54x | 7.7 | 13.7 | 1.78x |
| `real-estate-pricing` | 4.2 | 6.1 | 1.43x | 9.4 | 17.2 | 1.84x |
| `rotated_margin_stamp` | 2.6 | 4.3 | 1.65x | 3.1 | 7.4 | 2.40x |
| `rtl_arabic_presentation_forms` | 2.7 | 4.0 | 1.45x | 3.4 | 7.9 | 2.32x |
| `rtl_hebrew_glyph_by_glyph` | 2.7 | 4.0 | 1.47x | 3.0 | 7.7 | 2.57x |
| `rtl_hebrew_invisible_logical_words` | 2.8 | 4.1 | 1.48x | 2.7 | 4.5 | 1.66x |
| `rtl_hebrew_visual_words` | 2.6 | 4.1 | 1.60x | 3.2 | 7.9 | 2.45x |
| `rtl_hebrew_visual_words_in_reading_order` | 2.7 | 4.2 | 1.54x | 3.1 | 8.1 | 2.59x |
| `rtl_mixed_direction` | 2.9 | 4.4 | 1.52x | 3.2 | 8.1 | 2.50x |
| `scan_with_native_header_text` | 2.7 | 4.0 | 1.52x | 2.4 | 4.0 | 1.63x |
| `shannon-entropy-p1-2` | 3.4 | 4.9 | 1.44x | 6.4 | 12.3 | 1.92x |
| `shifted_cipher_tounicode` | 3.5 | 5.2 | 1.48x | 7.1 | 12.3 | 1.73x |
| `shinagawa_identity_h` (documented divergence) | 4.0 | 4.7 | 1.17x | 8.2 | 6.6 | 0.80x |
| `stacked_header_glyph_runs` | 2.4 | 3.8 | 1.58x | 3.3 | 7.5 | 2.30x |
| `stacked_header_string_runs` | 2.8 | 3.9 | 1.41x | 3.0 | 7.3 | 2.43x |
| `symbol_builtin_encoding` | 3.0 | 4.3 | 1.41x | 3.0 | 7.3 | 2.48x |
| `td9264` | 3.3 | 6.2 | 1.91x | 10.5 | 18.1 | 1.72x |
| `text_page_with_watermark_image` | 2.6 | 4.0 | 1.55x | 3.6 | 8.4 | 2.37x |
| `thermo-freon12` | 3.2 | 4.5 | 1.43x | 6.7 | 12.4 | 1.87x |
| `tnagriculture_06_12` | 4.3 | 5.7 | 1.33x | 9.2 | 14.6 | 1.58x |
| `upstage_key_functions` | 3.7 | 5.2 | 1.42x | 5.2 | 11.3 | 2.15x |
| `vector_outlined_text_with_caption` | 2.8 | 4.6 | 1.62x | 3.1 | 4.6 | 1.49x |
| `wired_header_data_misalign` | 3.2 | 5.0 | 1.55x | 4.5 | 10.6 | 2.35x |
| `wireless_dense_no_rects` | 2.8 | 4.4 | 1.57x | 4.1 | 9.2 | 2.24x |
| `wireless_two_col_no_rects` | 3.3 | 4.8 | 1.45x | 4.9 | 10.6 | 2.15x |
| **Total** | **353.6** | **652.4** | **1.84x** | **3804.4** | **29679.3** | **7.80x** |

CLI startup and repeated runs:

| Benchmark | Blood ms | Rust ms | speedup |
|---|---:|---:|---:|
| startup: help | 2.7 | 4.0 | 1.50x |
| startup: no args | 2.5 | 3.9 | 1.57x |
| repeated: detect small x20 | 55.0 | 94.6 | 1.72x |
| repeated: detect medium x10 | 31.2 | 52.0 | 1.67x |
| repeated: pdf2md medium x10 | 74.1 | 139.3 | 1.88x |

`shinagawa_identity_h` is the documented intentional divergence: Blood decodes
the embedded Adobe-Japan1-UCS2 CMap and emits the real text, while the Rust
reference reports garbled text and routes the page to OCR (so its `pdf2md`
output is empty and its `pdf2md` time is lower). Every other fixture is faster
in Blood on both `detect` and `pdf2md`; aggregate speedups are 1.84x for
`detect` and 7.80x for `pdf2md`.


## Library API

Namespace `pdf_inspector` (`src/lib.blood`, `src/extractor_pipeline.blood`,
`src/regions.blood`, `src/tables_struct.blood`, `src/structure_tree.blood`,
`src/vector_grid.blood`, `src/math.blood`):

```blood
// Memory entry points
process_pdf_mem(buffer: [u8]) -> Result<PdfProcessResult, PdfError>
detect_pdf_mem(buffer: [u8]) -> Result<PdfProcessResult, PdfError>
process_pdf_mem_with_options(buffer: [u8], options: PdfOptions) -> Result<PdfProcessResult, PdfError>
process_pdf_mem_with_options_timed(buffer: [u8], options: PdfOptions) -> Result<PdfProcessResult, PdfError> needs { std.sys.Clock }
process_pdf_mem_with_config(buffer: [u8], config: DetectionConfig, markdown_options: MarkdownOptions) -> Result<PdfProcessResult, PdfError>
classify_pdf_mem(buffer: [u8]) -> Result<PdfClassification, PdfError>
detect_pdf_type_mem(buffer: [u8]) -> Result<PdfTypeResult, PdfError>
detect_pdf_type_mem_with_config(buffer: [u8], config: DetectionConfig) -> Result<PdfTypeResult, PdfError>
estimate_page_count_from_bytes(buffer: [u8]) -> u32
extract_pages_markdown_mem(buffer: [u8], pages: Option<Vec<u32>>) -> Result<PagesExtractionResult, PdfError>
extract_text_mem(buffer: [u8]) -> Result<str, PdfError>
extract_text_with_positions_mem(buffer: [u8]) -> Result<Vec<TextItem>, PdfError>
extract_text_with_positions_mem_pages(buffer: [u8], page_filter: Option<Vec<u32>>) -> Result<Vec<TextItem>, PdfError>
extract_text_with_positions_mem_in_frame(buffer: [u8], page_filter: Option<Vec<u32>>, frame: PositionFrame) -> Result<Vec<TextItem>, PdfError>
extract_text_with_positions_mem_with_options(buffer: [u8], page_filter: Option<Vec<u32>>, options: PositionOptions) -> Result<Vec<TextItem>, PdfError>
extract_text_with_positions_and_rotations_mem(buffer: [u8]) -> Result<(Vec<TextItem>, Map<u32, PageRotation>), PdfError>
extract_text_with_positions_and_rotations_mem_in_frame(buffer: [u8], page_filter: Option<Vec<u32>>, frame: PositionFrame) -> Result<(Vec<TextItem>, Map<u32, PageRotation>), PdfError>
extract_text_with_positions_and_rotations_mem_with_options(buffer: [u8], page_filter: Option<Vec<u32>>, options: PositionOptions) -> Result<(Vec<TextItem>, Map<u32, PageRotation>), PdfError>

// File entry points (need { std.sys.Fs })
process_pdf(path: str) -> Result<PdfProcessResult, PdfError>
detect_pdf(path: str) -> Result<PdfProcessResult, PdfError>
process_pdf_with_options(path: str, options: PdfOptions) -> Result<PdfProcessResult, PdfError>
process_pdf_with_config(path: str, config: DetectionConfig, markdown_options: MarkdownOptions) -> Result<PdfProcessResult, PdfError>
process_pdf_with_config_pages(path: str, config: DetectionConfig, markdown_options: MarkdownOptions, page_filter: Option<Vec<u32>>) -> Result<PdfProcessResult, PdfError>
detect_pdf_type(path: str) -> Result<PdfTypeResult, PdfError>
detect_pdf_type_with_config(path: str, config: DetectionConfig) -> Result<PdfTypeResult, PdfError>
extract_pages_markdown(path: str, pages: Option<Vec<u32>>) -> Result<PagesExtractionResult, PdfError>
extract_text(path: str) -> Result<str, PdfError>
extract_text_with_positions(path: str) -> Result<Vec<TextItem>, PdfError>
extract_text_with_positions_pages(path: str, page_filter: Option<Vec<u32>>) -> Result<Vec<TextItem>, PdfError>
extract_text_with_positions_pages_with_password(path: str, page_filter: Option<Vec<u32>>, password: Option<str>) -> Result<Vec<TextItem>, PdfError>
extract_text_with_positions_pages_with_password_frame(path: str, page_filter: Option<Vec<u32>>, password: Option<str>, frame: PositionFrame) -> Result<Vec<TextItem>, PdfError>

// Phase 2 APIs
extract_structure_elements_mem(buffer: [u8], pages: Option<Vec<u32>>) -> Result<Vec<StructureElement>, PdfError>
extract_structure_elements(path: str, pages: Option<Vec<u32>>) -> Result<Vec<StructureElement>, PdfError>
extract_text_in_regions_mem(buffer: [u8], page_regions: Vec<(u32, Vec<[f32; 4]>)>) -> Result<Vec<PageRegionResult>, PdfError>
extract_text_in_regions_mem_in_frame(buffer: [u8], page_regions: Vec<(u32, Vec<[f32; 4]>)>, frame: PositionFrame) -> Result<Vec<PageRegionResult>, PdfError>
extract_text_in_regions_mem_with_options(buffer: [u8], page_regions: Vec<(u32, Vec<[f32; 4]>)>, options: PositionOptions) -> Result<Vec<PageRegionResult>, PdfError>
extract_tables_in_regions_mem(buffer: [u8], page_regions: Vec<(u32, Vec<[f32; 4]>)>) -> Result<Vec<PageRegionResult>, PdfError>
extract_tables_in_regions_mem_in_frame(buffer: [u8], page_regions: Vec<(u32, Vec<[f32; 4]>)>, frame: PositionFrame) -> Result<Vec<PageRegionResult>, PdfError>
extract_tables_in_regions_mem_with_options(buffer: [u8], page_regions: Vec<(u32, Vec<[f32; 4]>)>, options: PositionOptions) -> Result<Vec<PageRegionResult>, PdfError>
extract_tables_with_structure_mem(buffer: [u8], inputs: [TsrTableInput]) -> Result<Vec<str>, PdfError>
extract_tables_with_structure_auto_mem(buffer: [u8], inputs: [TsrTableInput]) -> Result<Vec<TableExtractionResult>, PdfError>
extract_tables_with_structure_cells_mem(buffer: [u8], inputs: [TsrTableInput]) -> Result<Vec<Vec<StructuredCell>>, PdfError>
collect_text_in_region(items: [TextItem], rx1: f32, ry1: f32, rx2: f32, ry2: f32, page_height: f32) -> str
collect_text_in_region_in_frame(items: [TextItem], rx1: f32, ry1: f32, rx2: f32, ry2: f32, page_height: f32, rotation: PageRotation) -> str
collect_text_in_region_with_options(items: [TextItem], rx1: f32, ry1: f32, rx2: f32, ry2: f32, page_height: f32, coord_space: RegionCoordSpace, adaptive_threshold: f32) -> str
detect_vector_grid_in_region_mem(buffer: [u8], page_idx: u32, region_pdf_pt_bbox: [f32; 4], render_dpi: f32) -> Result<Option<VectorGridDetection>, PdfError>
extract_math_latex_in_regions_mem(buffer: [u8], page_regions: Vec<(u32, Vec<[f32; 4]>)>, frame: PositionFrame) -> Result<Vec<PageMathRegions>, PdfError>
widen_degenerate_form_bboxes_mem(buffer: [u8]) -> Result<Option<Vec<u8>>, PdfError>
```

`PdfProcessResult` carries `pdf_type`, `markdown`, `page_count`,
`pages_needing_ocr` (1-indexed), `ocr_reasons_by_page`, document-info fields
(`title`, `author`, `subject`, `keywords`, `creator`, `producer`,
`creation_date`, `mod_date`), `confidence`, `layout`, `has_encoding_issues`,
`cmap_gaps`, and `processing_time_ms`. `classify_pdf_mem` returns 0-indexed OCR
pages, matching the reference. `processing_time_ms` is filled by the file entry
points and `process_pdf_mem_with_options_timed`; the pure memory entry points
return 0 because they carry no clock effect.

CLI (`cli/src/main.blood`, single binary `pdf_inspector` with subcommands
`pdf2md`, `detect`, and `dump_ops`):

```text
pdf_inspector pdf2md <file> [output_file] [options]
pdf_inspector detect <file> [--json] [--analyze]
pdf_inspector dump_ops <file> [page] [search]
pdf_inspector --version | --help
```

`pdf2md` accepts the reference flags: `--json`, `--items-json`, `--raw`,
`--compact`, `--pages`, `--select-pages N`, `--password PW`, `--detect-only`,
`--analyze`, `--ocr MODE`, `--ocr-dpi N`, `--ocr-min-confidence N`,
`--ocr-hosted-threshold N`, `--ocr-model-dir DIR`, `--ocr-offline`, `--`, and a
positional output file. Unknown flags are ignored like the reference. `detect`
accepts `--json`, `--analyze`, and `--`. Encrypted PDFs return structured JSON
errors (`{"error":"PDF is encrypted","page_count_hint":N}` for detect,
`{"error":"PDF is encrypted"}` for pdf2md); image-based PDFs exit 2 with
`Error: PDF requires OCR (type: ImageBased)`; missing files report the
reference IO message including the working directory for relative paths. OCR
flags are accepted and return the reference build's
`Error: this pdf2md build does not include OCR; rebuild with --features ocr`
error because OCR/vision is out of scope.

## Module map

- `src/types.blood` — public types, options, errors, constants.
- `src/lib.blood` — public API and pipeline (`detect → extract → layout
  complexity → Markdown`, Mixed invisible-text retry, garbage-text handling,
  sparse-extraction OCR flag, per-page extraction, timed variants, IO error
  formatting).
- `src/pdf_doc.blood` — PDF loading, header validation, encryption/decryption
  integration, xref repair, lenient page-tree collection, object/dict helpers,
  stream filters (Flate with raw-deflate fallback, ASCIIHex, ASCII85, LZW,
  RunLength) and PNG/TIFF predictors (TIFF bpc 1/2/4/8/16 and partial rows).
- `src/xref_repair.blood` — append-EOF, recover-startxref, short-xref rebuild,
  and container repair candidates.
- `src/form_bbox_repair.blood` — degenerate Form XObject bbox widening.
- `src/overlong_numerals.blood` — overlong numeric token saturation.
- `src/text_quality.blood` — encoding/CID/C1/PUA/replacement text-quality
  analysis.
- `src/encryption.blood` — standard security handler (RC4/AES, R2–R6 key
  derivation, permissions, object/stream decryption).
- `src/encoding_tables.blood` — generated base encodings (Standard, WinAnsi,
  MacRoman, MacExpert, Symbol, ZapfDingbats), 4,532 glyph names, base-14 width
  tables for Courier/Helvetica/Times (regular/bold/oblique/bold-oblique).
- `src/base14_metrics.blood` — Symbol and ZapfDingbats base-14 width metrics and
  full base-14 lookup by font name.
- `src/encoding.blood` — text-string decoding, glyph-name lookup, ligature
  expansion, font style heuristics, garbage/CID-garbage detection, encoding
  issue detection.
- `src/bcmaps.blood` — 168 embedded pdf.js binary CMaps with sorted lookup and
  directory override.
- `src/tounicode.blood` — ToUnicode CMap parsing (text/binary, codespaces,
  variable-length and 3-byte codes, UTF-16BE surrogates), lookup, decoding,
  gap interpolation, control-destination repair, subset remap, passthrough, and
  `CidDecodeStats`.
- `src/adobe_korea1.blood` — Adobe Korea1 CMap table for CJK decoding.
- `src/fonts.blood` — font dictionaries, simple/Type0 parsing, `/W` arrays,
  `/Differences`, base-14 width fallback, Type1 builtin encoding wiring,
  descriptor/OS2/post/head metadata, measured fixed-pitch detection, decoding,
  string widths, item font naming.
- `src/ttf.blood`, `src/mac_glyph_order.blood`, `src/glyph_resolve.blood` —
  embedded TrueType `cmap`/glyph-name resolution, OS/2/post/head/CFF metadata,
  and Mac glyph ordering.
- `src/type1.blood` — Type1 builtin encoding parser and program encoding
  application.
- `src/content_stream.blood` — tokenizer (lopdf-compatible operator and
  stop-at-error semantics), geometry, page content interpreter (`q/Q/cm/BT/ET/
  Tf/TL/Tr/Tc/Tw/Tz/Ts/Td/TD/Tm/T*/Tj/TJ/'/"`, `Do` forms and images, inline
  images, paths/rects, marked content, ActualText, painted bold/colour/
  strikeout, clip tracking, word gaps), TJ sub-run splitting and tracking.
- `src/extractor.blood` — line grouping, super/subscript merging and digit
  fusion, line formatting (`**`, `*`, `<u>`, `<s>`, `<sup>`, `<sub>`), document
  extraction, text-quality analysis.
- `src/extractor_pipeline.blood` — positioned extraction pipeline: page-box
  clipping, gid-page detection, CMap coverage aggregation, page thresholds,
  table-underline suppression, link/form-field rotation, visible-page-box
  translation, display-frame conversion, folio context, and positioned public
  APIs.
- `src/extractor_scripts.blood` — script run detection and merging
  (`merge_scripts`, `merge_subscript_items`).
- `src/merge.blood` — fragment line grouping, item merging, detached spacing
  accents, TJ tracking, bidi line ordering, clip-separated runs, and overlap
  preservation.
- `src/links.blood` — hyperlink and AcroForm field extraction (cycles, depth/
  node budgets, UTF-16BE, parent inheritance, annotation fallback).
- `src/word_gaps.blood` — word-gap thresholds, spacing take-back, pending word
  gaps, TJ tracking, pen high-water tracking.
- `src/underline.blood` — geometric underline/strikeout detection with
  repeated-ruling, segmented-row, tabular, fraction, flanking-vertical,
  connected-graphics, and snug-owner filters.
- `src/reading_order.blood` — reading-order and display-frame ordering.
- `src/layout.blood` — single-column and multi-column line grouping,
  newspaper/tabular ordering, straggler splitting, banded layout, and
  table-page skip.
- `src/detector.blood`, `src/detector_scan.blood`, `src/detector_mask.blood`,
  `src/detector_resources.blood`, `src/detector_geometry.blood` — reference
  content scan (form recursion, patterns, inline images, colour spaces,
  byte/operation budgets, clip-only text, decoded text counts, image coverage
  grid, font fallback checks), classification, OCR routing, newspaper layout
  signal, document info; pure `classify_page_analyses` used by the verify SUT.
- `src/markdown.blood` — positioned items to Markdown orchestration: table
  detection per page, page-number removal mask, furniture stripping, heading
  and paragraph emission, chart regions and side-by-side bands.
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
  `src/tables_financial.blood`, `src/tables_format.blood`,
  `src/tables_struct.blood` — table detection from rects, lines, heuristics,
  and tagged structure; grid assignment, merged cells, cell cleanup,
  financial/TOC handling, structured table extraction, and Markdown formatting.
- `src/structure_tree.blood` — tagged PDF structure tree roles, MCID mapping,
  and structure elements.
- `src/regions.blood`, `src/region_tables.blood`, `src/vector_grid.blood` —
  region text/table extraction, region coordinate spaces, vector-grid
  detection, and form bbox widening.
- `src/math.blood` — math region detection, glyph classification, LaTeX
  emission, `MathGate`, `PageBox`, `DisplayPage`, and `PositionFrame`.
- `src/bidi_tables.blood`, `src/bidi.blood` — Unicode bidi classes, mirroring,
  paired brackets, presentation-form normalization, UBA levels, visual/logical
  conversion, and `logical_line_order`.
- `src/text_utils.blood` — shared text and item helpers.
- `src/verify/*_model.blood` — 14 `pkg/verify` models with conformance SUTs over
  real code, planted-bug mutants, and broken SUTs: detector, union-find, table
  pipeline, reading order, bidi pipeline, structure tree, structure table,
  encryption, page number, xref repair, form recursion, form walk budget,
  chart region, and content stream.
- `src/verify/*_model_tests.blood` — exhaustive exploration, conformance,
  mutation checks, honest-survives, and broken-SUT checks (125 `verify.breaks`
  calls).
- `src/*_tests.blood` — unit, fixture, snapshot, property, regression, and API
  tests.
- `cli/src/main.blood`, `cli/src/format.blood`, `cli/src/dump_ops.blood`,
  `cli/src/cli_tests.blood` — CLI, Rust-compatible f32 formatting, lopdf-style
  `dump_ops` formatter, and contract tests.
- `scripts/gen_tables.py`, `scripts/gen_bidi_tables.py`,
  `scripts/gen_korea1_table.py`, `scripts/gen_bcmaps.py` — generated-table
  scripts.

## Verification

- **14 `pkg/verify` models** (`src/verify/`): detector classification/OCR
  routing, union-find, table validate/format pipeline, reading-order pipeline,
  bidi round-trip pipeline, structure tree, structure table, encryption,
  page-number filtering, xref repair, form recursion, form walk budget, chart
  regions, and content-stream interpretation. Each has a conformance SUT over
  real code, planted-bug mutants caught by `verify.breaks`, honest-survives
  checks, and broken-SUT checks.
- **Property tests** (`src/property_tests.blood`): tokenizer never traps on
  arbitrary bytes; `expand_ligatures` is idempotent and strips controls;
  `decode_pdf_text_string` never traps; detector classification invariants
  hold over random page profiles/configs; bidi reordering preserves length and
  characters; underline detection only marks candidate text items;
  `table_to_markdown` emits a header separator and every row; reading order
  preserves every item exactly once; arbitrary bytes, truncated and mutated
  PDFs, malformed ToUnicode CMaps, and hostile PDF structures (negative sizes,
  huge lengths, deep nesting, broken fonts) return typed results without
  trapping.
- **Fixture tests** (`src/detector_fixture_tests.blood`): all 46 fixtures match
  the reference detector's type, confidence, OCR pages/reasons, page count,
  title, and author (including the encrypted error).
- **Snapshot tests** (`src/snapshot_tests.blood`): all 18 reference Markdown
  snapshots are asserted, plus API tests for encrypted/non-PDF/zero-page
  errors, per-page extraction, scanned detection, and Japan1 CMap decoding.
- **Reference test ports**: 43 underline tests, 67 detector scan/clip/budget/
  form tests, 127 extractor pipeline/merge tests, 26 scripts tests, 70 merge
  tests, 39 pipeline/folio/display-frame tests, plus links, encryption, xref
  repair, form bbox repair, overlong numerals, text quality, bcmaps, ToUnicode,
  fonts, TTF, Type1, math, regions, structure tree, tables, and CLI contract
  tests. Regression tests cover bfrange array-form sections continuing past
  `]`, surrogate-pair bfrange bases, and spaced dot leaders in `is_garbage_text`.
- **Differential harness** (`scripts/diff.sh`): detector, Markdown, JSON schema,
  and exit codes on all 46 fixtures; `--items-json` compared on all 46 fixtures.
- **Synthetic fixtures** (`fixtures/synth/`): 23 fixtures for LZW, Form text
  (including nested, own-resource, white-filled, unbalanced-Q and budget-DAG
  forms), inline images, rotation, ActualText (inline/FFFD/named/nested),
  links, mixed scanned pages, and zero-page PDFs; TIFF predictor unit tests
  live in `src/regression_predictor_tests.blood`.

## Intentional divergences and documented gaps

- **`shinagawa_identity_h` (intentional, better):** Blood decodes the embedded
  Adobe-Japan1-UCS2 CMap and emits the real Japanese text; the reference
  reports garbled text, routes the page to OCR, and emits 0 bytes of Markdown.
  This is allowlisted in `scripts/diff.sh` and `scripts/bench.py` and asserted
  by tests.
- **ActualText named property lists and nested spans (intentional, spec-correct):**
  Blood resolves `/Span /AT BDC` through `/Properties` to the named property
  list's `/ActualText`, and an outer ActualText span wins over a nested inner
  span. The reference ignores named property lists and emits the inner span.
  Both behaviors are asserted by `fixtures/synth/actualtext_named.pdf` and
  `actualtext_nested.pdf` tests.
- **Whitespace-only ActualText (intentional, spec-correct):** Blood honors an
  `/ActualText` whose text is only a no-break space (e.g. `20261126112616`
  `certain\u00a0stylistic`); the reference drops whitespace-only ActualText
  and emits the glyph's own character.
- **`dump_ops` on encrypted PDFs (intentional, better):** the reference binary
  panics (exit 101); Blood returns a graceful error (exit 1).
- **Spaced dot leaders are decorative (intentional, matches pdf-inspector 1.14.2):**
  `is_garbage_text` skips runs of three or more `.`/`_`/`·` set a space apart
  (`. . . .`), so a TOC line such as `Benchmarks . . . . 18` is not symbol soup
  and does not route the page to OCR. The reference at `fb599f2` counts spaced
  dots as non-alphanumeric and flags such pages; pdf-inspector 1.14.2 (used by
  the Rust anydoc reference) does not flag them, and Blood matches 1.14.2.
  Corpus examples: `2108.09750` page 2, `2610.14224` page 17 (TOC pages the
  reference flags as `suspected_garbled_text`), and `2603.20105` page 2 (Blood
  decodes the chart labels; the reference emits U+FFFD and flags the page).
  Because the reference flags those pages, its `pages_needing_ocr`,
  `ocr_reasons_by_page`, and `has_encoding_issues` differ on those three
  files (Blood reports no OCR need and no encoding issue).
- **TOC dot-leader trimming (intentional, better):** `format_toc_as_list` trims
  trailing leader dots from TOC titles, so `4.2 From counting to polynomials . . . . 70`
  becomes `4.2 From counting to polynomials\t70`; the reference keeps a stray
  dot (`polynomials.`) or collapses the leaders into `....`. Corpus examples:
  `2112.13213`, `2503.04628`, `2609.17645`, `compiler-book`, `2610.02202`.
- **Footnote order and table headers (intentional, better):** on `2601.13014`
  Blood keeps footnote lines in reading order and includes the table header
  row; the reference splits footnotes into out-of-order paragraphs and treats
  the first data row as the header.
- **Reference URLs (intentional, better):** on `2610.02202` Blood keeps the
  reference URLs as Markdown links; the reference drops them and splits the
  entries.
- **Spurious math-prime table (intentional, better):** on `2503.04628` page 46
  the reference emits a 3x3 table of bare primes (`|′|<sup>2</sup> ...|`);
  Blood emits the page text without that table.
- **Line grouping and math spacing (intentional, layout):** Blood joins
  hyphenated line breaks (`claim-to-evidence` vs `claim-to- evidence` on
  `2605.19337`), merges Unicode superscript/subscript runs (`v₀²` vs
  `v₀<sup>2</sup>` on `1505.01665`), keeps combining marks in order (`σˆ`),
  and groups figure/math lines differently on `2206.10419`, `2611.23476`,
  `2603.16886`, `2610.34073`, `2407.16376`, `2209.10334`, `2602.11708`,
  `2107.05535`, and others. These are formatting differences, not text loss.
- **CLI shape:** Blood ships one binary `pdf_inspector` with `pdf2md`, `detect`,
  and `dump_ops` subcommands; the reference ships three binaries. Flags, JSON
  schemas, exit codes, and error text match the reference. Usage prints
  `pdf_inspector <subcommand>` because `std.os.args()` omits argv0.
- **OCR/vision/hosted services:** out of scope per user directive. OCR flags
  are accepted and return the reference build's "does not include OCR" error.
- **`processing_time_ms`:** filled by file entry points and
  `process_pdf_mem_with_options_timed`; pure memory entry points return 0
  because they carry no clock effect.
- **Code-level approximations (honest):**
  - Form XObject extraction is implemented inline in `content_stream.blood`
    (recursive interpreter with depth cap 5, form resources, matrix, fonts,
    images, clip reset, isolated graphics/text/marked-content state, and a
    per-page `FormWalkBudget` of 10,000 invocations / 1,000,000 operations)
    rather than as a separate `xobjects.blood`. The budget matches the
    reference limits and is modeled by `src/verify/form_budget_model.blood`.
  - `extract_text_from_doc` uses lopdf-compatible content-stream text
    extraction (`Tf` flush, `Tj`/`TJ` collection, `'`/`"`/`T*`/`ET` newlines)
    rather than the reference's `Document::extract_text` call; behavior matches
    the reference on the corpus and tests.
  - `page_has_gid_fonts` recomputes fonts per page (cached across the pipeline)
    and approximates the reference's `glyph_index_chars` through Blood's
    `parse_font` differences/sequences.
  - The detector's `identity_h_font_has_fallback` omits the reference's
    Mac-glyph-order fallback because Blood does not expose
    `cid_to_gid_is_identity` / `font_file_follows_mac_order`.
  - `decoded_text_counts_with_budget` uses Blood's tokenizer and an operation
    count rather than the reference's bounded op parser.
  - `content_stream` does not expose per-run `replaced_text`, per-run CMap
    coverage positions, or `skipped_invisible` to the pipeline; the pipeline
    passes empty replaced-text and page-level coverage.
  - `layout.blood`'s `group_into_lines_with_thresholds_and_charts` passes
    `filter_page_numbers=false` for the non-prefiltered variant; no current
    caller uses that variant.
  - The reference's `stale_identity_cmap_overrides` repair for Type1 fonts
    whose ToUnicode CMap describes the original glyph slots (and needs CFF
    glyph-name lookup) is not ported; Blood uses the CMap, Differences and
    program fallbacks without that repair.
  - `decode_symbol_fallback` for Wingdings is not ported; Symbol and
    ZapfDingbats are covered by their built-in base encodings.
  - CMap role selection always promotes a TrueType fallback over a sequential
    remap when the fallback has more entries; the reference's page-font path
    passes `promote=false` (equivalent when the fallback is sparse-only, may
    differ when a CIDSystemInfo fallback exists alongside a remap).

## Reference pin

- Repository: `firecrawl/pdf-inspector`, commit
  `fb599f2ff4637d96c09aa5cbdeaff6893e40bcbc`, MIT license.
- Vendored source: `reference/pdf-inspector/` (see `PINNED_COMMIT`).
- License: `LICENSE` (MIT copy of the reference).
- Fixtures: `fixtures/` (46 PDFs plus `fixtures/synth/` 23 synthetic PDFs),
  snapshots: `snapshots/` (18 reference Markdown files).
- Table generators: `scripts/gen_tables.py`, `scripts/gen_bidi_tables.py`,
  `scripts/gen_korea1_table.py`, `scripts/gen_bcmaps.py`, and
  `scripts/enc_tables.txt`.
