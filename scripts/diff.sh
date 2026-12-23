#!/usr/bin/env bash
# Gated differential harness against the Rust reference (firecrawl/pdf-inspector).
# Runs only when PDFI_DIFF=1. Uses a temp directory; never touches fixtures.
set -euo pipefail

if [ "${PDFI_DIFF:-0}" != "1" ]; then
  echo "diff harness skipped (set PDFI_DIFF=1 to run)"
  exit 0
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REF_DIR="${PDFI_REF_DIR:-$HOME/.capy/work/pdfi-ref/pdf-inspector}"
REF_PDF2MD="$REF_DIR/target/release/pdf2md"
REF_DETECT="$REF_DIR/target/release/detect-pdf"
OURS="$ROOT/pdf_inspector"

if [ ! -x "$REF_PDF2MD" ] || [ ! -x "$REF_DETECT" ]; then
  echo "reference binaries not found under $REF_DIR/target/release" >&2
  exit 2
fi

export PATH="$HOME/.blood/bin:$PATH"
if [ ! -x "$OURS" ] || [ "${PDFI_REBUILD:-0}" = "1" ]; then
  (cd "$ROOT" && blood build pdf_inspector.main -o pdf_inspector >/dev/null)
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

python3 - "$ROOT" "$REF_PDF2MD" "$REF_DETECT" "$OURS" "$TMP" <<'PY'
import glob, json, os, subprocess, sys

root, ref_pdf2md, ref_detect, ours, tmp = sys.argv[1:6]
fixtures = sorted(glob.glob(os.path.join(root, "fixtures", "*.pdf")))
parity_md = {
    "base_encoding_without_differences",
    "ligature_glyph_names",
    "symbol_builtin_encoding",
    "hebrew_visual_order",
    "author_block_superscripts",
    "glyph_names_in_embedded_fonts",
    "nexo-price-en",
    "p1244-1996",
    "real-estate-pricing",
    "rtl_arabic_presentation_forms",
    "rtl_hebrew_glyph_by_glyph",
    "rtl_hebrew_visual_words",
    "rtl_hebrew_visual_words_in_reading_order",
    "rtl_mixed_direction",
    "shannon-entropy-p1-2",
    "td9264",
    "thermo-freon12",
}
deferred_md = {
    "2013-app2",
}

def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)

def norm_conf(v):
    return round(float(v) * 100)

detect_fail = []
md_fail = []
md_deferred = []
for f in fixtures:
    name = os.path.basename(f)[:-4]
    r = run([ref_detect, "--json", f])
    o = run([ours, "detect", "--json", f])
    if r.returncode != 0:
        if o.returncode == 0 or "encrypted" not in (o.stderr or "").lower():
            detect_fail.append(f"{name}: expected error, got rc={o.returncode} stderr={o.stderr.strip()!r}")
    else:
        if o.returncode != 0:
            detect_fail.append(f"{name}: ours failed rc={o.returncode} stderr={o.stderr.strip()!r}")
        else:
            rj = json.loads(r.stdout)
            oj = json.loads(o.stdout)
            for key in ("pdf_type", "page_count", "pages_needing_ocr", "ocr_reasons_by_page", "title", "author"):
                if rj.get(key) != oj.get(key):
                    detect_fail.append(f"{name}: {key} ref={rj.get(key)!r} ours={oj.get(key)!r}")
            if norm_conf(rj.get("confidence", 0)) != norm_conf(oj.get("confidence", 0)):
                detect_fail.append(f"{name}: confidence ref={rj.get('confidence')} ours={oj.get('confidence')}")

    if name in parity_md:
        rr = run([ref_pdf2md, "--raw", f])
        oo = run([ours, "pdf2md", "--raw", f])
        if rr.returncode != 0 or oo.returncode != 0:
            md_fail.append(f"{name}: rc ref={rr.returncode} ours={oo.returncode}")
        elif rr.stdout.strip() != oo.stdout.strip():
            md_fail.append(f"{name}: markdown differs (ref {len(rr.stdout)} bytes, ours {len(oo.stdout)} bytes)")
    elif name in deferred_md:
        rr = run([ref_pdf2md, "--raw", f])
        oo = run([ours, "pdf2md", "--raw", f])
        if rr.returncode == 0 and oo.returncode == 0 and rr.stdout.strip() == oo.stdout.strip():
            md_deferred.append(f"{name}: matches (remove from deferred list)")
        else:
            md_deferred.append(f"{name}: deferred (ref {len(rr.stdout)} bytes, ours {len(oo.stdout)} bytes)")

print(f"detector parity: {len(fixtures) - len(detect_fail)}/{len(fixtures)} fixtures match")
for line in detect_fail:
    print("  DIFF", line)
print(f"markdown parity: {len(parity_md) - len(md_fail)}/{len(parity_md)} parity fixtures match")
for line in md_fail:
    print("  DIFF", line)
print(f"deferred markdown snapshots: {len(md_deferred)}")
for line in md_deferred:
    print("  NOTE", line)
sys.exit(1 if detect_fail or md_fail else 0)
PY
