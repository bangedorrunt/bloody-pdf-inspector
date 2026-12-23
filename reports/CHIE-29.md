# CHIE-29 — bloodypdfinspector Phase 0: pure-Blood core port

## Outcome

Created public repo `bangedorrunt/bloodypdfinspector` and shipped Phase 0 of a
pure-Blood port of `firecrawl/pdf-inspector` (MIT, pinned
`fb599f2ff4637d96c09aa5cbdeaff6893e40bcbc`). No Rust, C, FFI, or network in the
port; the Rust reference is vendored under `reference/pdf-inspector/` for
comparison only.

**Shipped**

- Workspace scaffold: root library `pdf_inspector` (`src/`), CLI member
  `pdf_inspector_cli` (`cli/`), `package.blood`, `package.lock`,
  `workspace.blood`, `blood-lint.json`, `.gitignore`, MIT `LICENSE`.
- Core modules: `types`, generated `encoding_tables` (6 base encodings, 3304
  glyph names, 12 base-14 width tables), `encoding`, `tounicode`, `pdf_doc`
  (header validation, encryption marker, xref repair with object-stream
  expansion and `/Info` preservation, lenient page-tree collection, Flate with
  raw-deflate fallback, ASCIIHex/ASCII85/LZW/RunLength, PNG/TIFF predictors),
  `fonts` (simple/Type0, `/W`, `/Differences`, base-14 width fallback),
  `content_stream` (tokenizer, geometry, page interpreter), `extractor` (line
  grouping, super/subscript merging and digit fusion, formatting, text
  quality, pure-RTL reversal), `detector` (page signals, classification, OCR
  routing, metadata, pure `classify_page_analyses`), `markdown` (headings,
  paragraphs, lists, code blocks, captions, bold/italic/underline/strikeout,
  sup/sub, URLs, page breaks, post-processing), and `lib` (public API:
  `process_pdf*`, `detect_pdf*`, `classify_pdf_mem`,
  `extract_pages_markdown*`).
- CLI: `pdf_inspector pdf2md <file> [--raw|--json|--detect-only]`,
  `pdf_inspector detect <file> [--json]`, `--version`, `--help`.
- Verification:
  - `pkg/verify` detector model (`src/verify/detector_model.blood`): abstract
    state over up to two pages, six page profiles, config, classification/OCR
    output; conformance SUT calls the real `classify_page_analyses`; six
    planted-bug mutants caught by `verify.breaks`; honest proof survives; two
    broken SUTs caught; exhaustive model-vs-real equivalence test.
  - Property tests (`src/property_tests.blood`): tokenizer arbitrary bytes,
    ligature expansion idempotence/control stripping, PDF text-string decoding,
    detector invariants over random profiles.
  - Fixture tests (`src/detector_fixture_tests.blood`): all 45 fixtures match
    the reference detector's type, confidence, OCR pages/reasons, page count,
    title, author (including encrypted error).
  - Snapshot tests (`src/snapshot_tests.blood`): five Phase 0 parity snapshots
    match (`base_encoding_without_differences`, `ligature_glyph_names`,
    `symbol_builtin_encoding`, `hebrew_visual_order`,
    `author_block_superscripts`).
  - Gated differential harness (`scripts/diff.sh`, `PDFI_DIFF=1`): 45/45
    detector fixtures match, 5/5 Markdown parity fixtures match; 13 deferred
    Markdown snapshots reported as notes.
- README with API, module map, verification, phase plan, documented gaps, and
  reference pin.

**Gates**

- `blood check` — ok.
- `blood test` — 41 picked, 41 passed, 0 failed, 0 refused.
- `blood lint src cli/src` — exit 0, 0 warnings/errors.
- `blood build pdf_inspector.main -o pdf_inspector` — ok; `--version` prints
  `pdf_inspector 0.1.0`.
- `PDFI_DIFF=1 scripts/diff.sh` — detector parity 45/45, Markdown parity 5/5.

**Documented gaps (deferred to later phases)**

- Tables and layout complexity (`layout` default; table snapshots deferred).
- Full bidi/RTL layout (mixed direction, Arabic presentation forms,
  glyph-by-glyph runs; pure-RTL lines only).
- Embedded TrueType glyph-name resolution (`glyph_names_in_embedded_fonts`).
- Structure tree, region/table APIs, math, furniture stripping.
- Symbol/ZapfDingbats base-14 width tables.
- `processing_time_ms` is 0 (no clock dependency).
- Out of scope per user directive: Python/Node/WASM bindings, OCR, vision,
  hosted services.

## PR

No PR; pushed directly to `main` of `bangedorrunt/bloodypdfinspector` (new
public repo). Commit: see `git log -1` / report commit in repo.

## Needs

None.

## Cost

One crew thread (deepseek flash), ~2.5 hours wall-clock, no external spend.

## Lesson

- Blood 0.0.19 traps that mattered: `let mut` is gone; `Vec` indexing returns
  views so mutate `v[i].field` directly rather than through a local binding;
  `std.compress.deflate.inflate_zlib` rejects valid 16K-window zlib streams
  (header `0x48 0x89`) — fall back to `inflate_raw(raw[2..])`; `pdf.Error` is
  an enum so catch arms must name variants or use the error value; `str`
  slicing must be on char boundaries; `find` fails `NotFound`; `std.os.args()`
  omits argv0.
- `pkg/pdf`'s strict parse fails on corrupt object streams; rebuilding a
  classic xref with object-stream expansion, `/Info` preservation, and a
  lenient page-tree walk recovered `2013-app2` and `broken_startxref_pointer`
  to full reference parity.
- The pure `classify_page_analyses` seam made the detector model's conformance
  SUT exercise real code; the exhaustive model-vs-real test caught a Mixed
  OCR-mask divergence (garbled pages added by Phase 3) before shipping.
