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
# Intentional divergences from the Rust reference, with the reason. Each is
# still compared and reported; only listed ones do not fail the gate.
documented_md_divergences = {
    "shinagawa_identity_h": "Blood decodes the embedded Adobe-Japan1-UCS2 CMap and emits the real text; the reference reports garbled text and routes the page to OCR",
}
documented_detect_divergences = {
    "shinagawa_identity_h": "Blood decodes the embedded Adobe-Japan1-UCS2 CMap, so the page is not garbled and needs no OCR; the reference reports suspected_garbled_text",
}
documented_json_divergences = {
    "shinagawa_identity_h": "Blood decodes the embedded Adobe-Japan1-UCS2 CMap; the reference reports garbled text, OCR routing, and a different markdown length",
}

def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)

def norm_conf(v):
    return round(float(v) * 100)

detect_fail = []
detect_doc = []
md_fail = []
md_doc = []
json_fail = []
json_doc = []
rc_fail = []
for f in fixtures:
    name = os.path.basename(f)[:-4]
    r = run([ref_detect, "--json", f])
    o = run([ours, "detect", "--json", f])
    if r.returncode != 0:
        combined = (o.stderr or "") + (o.stdout or "")
        if o.returncode == 0 or "encrypted" not in combined.lower():
            detect_fail.append(f"{name}: expected error, got rc={o.returncode} stdout={o.stdout.strip()!r} stderr={o.stderr.strip()!r}")
    else:
        if o.returncode != 0:
            detect_fail.append(f"{name}: ours failed rc={o.returncode} stderr={o.stderr.strip()!r}")
        else:
            rj = json.loads(r.stdout)
            oj = json.loads(o.stdout)
            for key in ("pdf_type", "page_count", "pages_needing_ocr", "ocr_reasons_by_page", "title", "author"):
                if rj.get(key) != oj.get(key):
                    if name in documented_detect_divergences:
                        detect_doc.append(f"{name}: {key} ref={rj.get(key)!r} ours={oj.get(key)!r} ({documented_detect_divergences[name]})")
                    else:
                        detect_fail.append(f"{name}: {key} ref={rj.get(key)!r} ours={oj.get(key)!r}")
            if norm_conf(rj.get("confidence", 0)) != norm_conf(oj.get("confidence", 0)):
                if name in documented_detect_divergences:
                    detect_doc.append(f"{name}: confidence ref={rj.get('confidence')} ours={oj.get('confidence')} ({documented_detect_divergences[name]})")
                else:
                    detect_fail.append(f"{name}: confidence ref={rj.get('confidence')} ours={oj.get('confidence')}")
            # JSON key parity for the detect schema.
            missing = sorted(set(rj.keys()) - set(oj.keys()))
            extra = sorted(set(oj.keys()) - set(rj.keys()))
            if missing or extra:
                json_fail.append(f"{name}: detect keys missing={missing} extra={extra}")
            for key in ("pages_sampled", "pages_with_text", "subject", "keywords", "creator", "producer", "creation_date", "mod_date", "ocr_recommended"):
                if rj.get(key) != oj.get(key):
                    if name in documented_json_divergences:
                        json_doc.append(f"{name}: detect {key} ref={rj.get(key)!r} ours={oj.get(key)!r} ({documented_json_divergences[name]})")
                    else:
                        json_fail.append(f"{name}: detect {key} ref={rj.get(key)!r} ours={oj.get(key)!r}")

    rr = run([ref_pdf2md, "--raw", f])
    oo = run([ours, "pdf2md", "--raw", f])
    if rr.returncode != oo.returncode:
        rc_fail.append(f"{name}: pdf2md --raw rc ref={rr.returncode} ours={oo.returncode}")
    if rr.returncode == 0 and oo.returncode == 0:
        if rr.stdout.strip() != oo.stdout.strip():
            if name in documented_md_divergences:
                md_doc.append(f"{name}: documented divergence ({documented_md_divergences[name]}); ref {len(rr.stdout)} bytes, ours {len(oo.stdout)} bytes")
            else:
                md_fail.append(f"{name}: markdown differs (ref {len(rr.stdout)} bytes, ours {len(oo.stdout)} bytes)")
    elif rr.returncode == 0 or oo.returncode == 0:
        md_fail.append(f"{name}: rc ref={rr.returncode} ours={oo.returncode}")

    # pdf2md --json schema parity (keys and core fields).
    rj2 = run([ref_pdf2md, "--json", f])
    oj2 = run([ours, "pdf2md", "--json", f])
    if rj2.returncode == 0 and oj2.returncode == 0:
        try:
            rjd = json.loads(rj2.stdout)
            ojd = json.loads(oj2.stdout)
            missing = sorted(set(rjd.keys()) - set(ojd.keys()))
            extra = sorted(set(ojd.keys()) - set(rjd.keys()))
            if missing or extra:
                json_fail.append(f"{name}: pdf2md json keys missing={missing} extra={extra}")
            for key in ("pdf_type", "page_count", "has_text", "markdown_length", "pages_needing_ocr", "ocr_reasons_by_page", "is_complex", "pages_with_tables", "pages_with_columns", "has_encoding_issues", "cmap_gaps", "title", "author", "subject", "keywords", "creator", "producer", "creation_date", "mod_date"):
                if rjd.get(key) != ojd.get(key):
                    if name in documented_json_divergences:
                        json_doc.append(f"{name}: pdf2md {key} ref={rjd.get(key)!r} ours={ojd.get(key)!r} ({documented_json_divergences[name]})")
                    else:
                        json_fail.append(f"{name}: pdf2md {key} ref={rjd.get(key)!r} ours={ojd.get(key)!r}")
        except Exception as e:
            json_fail.append(f"{name}: pdf2md json parse error {e}")

print(f"detector parity: {len(fixtures) - len(detect_fail) - len(set(l.split(':')[0] for l in detect_doc))}/{len(fixtures)} fixtures match")
for line in detect_fail:
    print("  DIFF", line)
print(f"documented detector divergences: {len(set(l.split(':')[0] for l in detect_doc))}")
for line in detect_doc:
    print("  NOTE", line)
print(f"markdown parity: {len(fixtures) - len(md_fail) - len(md_doc)}/{len(fixtures)} fixtures match")
for line in md_fail:
    print("  DIFF", line)
print(f"documented markdown divergences: {len(md_doc)}")
for line in md_doc:
    print("  NOTE", line)
print(f"pdf2md --raw exit codes: {len(fixtures) - len(rc_fail)}/{len(fixtures)} match")
for line in rc_fail:
    print("  DIFF", line)
print(f"json schema parity: {len(json_fail)} issue(s)")
for line in json_fail:
    print("  DIFF", line)
print(f"documented json divergences: {len(set(l.split(':')[0] for l in json_doc))}")
for line in json_doc:
    print("  NOTE", line)
sys.exit(1 if detect_fail or md_fail or rc_fail or json_fail else 0)
PY
