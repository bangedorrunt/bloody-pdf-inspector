#!/usr/bin/env python3
"""Benchmark Blood pdf_inspector against the Rust reference pdf-inspector.

Runs release binaries on the same machine, interleaving Blood and Rust runs
per sample (alternating order), and reports the median wall time per fixture
and mode. Also checks output parity on every run.
"""
import argparse
import glob
import json
import os
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF_DIR = os.environ.get(
    "PDFI_REF_DIR", os.path.expanduser("~/.capy/work/pdfi-ref/pdf-inspector")
)
REF_DETECT = os.path.join(REF_DIR, "target/release/detect-pdf")
REF_PDF2MD = os.path.join(REF_DIR, "target/release/pdf2md")
OURS = os.environ.get("PDFI_BLOOD_BIN", os.path.join(ROOT, "pdf_inspector"))

# Intentional divergences from the Rust reference, with the reason. Every
# fixture is checked for parity; listed ones are reported as notes instead of
# failures.
DOCUMENTED_DETECT = {
    "shinagawa_identity_h": "Blood decodes the embedded Adobe-Japan1-UCS2 CMap, so the page is not garbled and needs no OCR; the reference reports suspected_garbled_text",
}
DOCUMENTED_MD = {
    "shinagawa_identity_h": "Blood decodes the embedded Adobe-Japan1-UCS2 CMap and emits the real text; the reference reports garbled text and routes the page to OCR",
}


def run(cmd):
    t0 = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True)
    dt = time.perf_counter() - t0
    return dt, p.returncode, p.stdout, p.stderr


def norm_conf(v):
    return round(float(v) * 100)


def detect_parity(name, r, o):
    rrc, rout, rerr = r
    orc, oout, oerr = o
    if rrc != 0:
        combined = (oout or b"") + (oerr or b"")
        if orc == 0 or b"encrypted" not in combined.lower():
            return f"expected error, got rc={orc} stderr={oerr[:120]!r}"
        return None
    if orc != 0:
        return f"ours failed rc={orc} stderr={oerr[:120]!r}"
    try:
        rj = json.loads(rout)
        oj = json.loads(oout)
    except Exception as e:
        return f"bad json: {e}"
    for key in (
        "pdf_type",
        "page_count",
        "pages_needing_ocr",
        "ocr_reasons_by_page",
        "title",
        "author",
    ):
        if rj.get(key) != oj.get(key):
            return f"{key} ref={rj.get(key)!r} ours={oj.get(key)!r}"
    if norm_conf(rj.get("confidence", 0)) != norm_conf(oj.get("confidence", 0)):
        return f"confidence ref={rj.get('confidence')} ours={oj.get('confidence')}"
    return None


def md_parity(name, r, o):
    rrc, rout, _ = r
    orc, oout, oerr = o
    if rrc != 0 or orc != 0:
        if rrc == orc:
            return None
        return f"rc ref={rrc} ours={orc} stderr={oerr[:120]!r}"
    if rout.strip() != oout.strip():
        return f"markdown differs (ref {len(rout)} bytes, ours {len(oout)} bytes)"
    return None


def run_repeat(cmd, repeat):
    t0 = time.perf_counter()
    last = None
    for _ in range(repeat):
        last = run(cmd)
    return time.perf_counter() - t0, last


def bench_pair(blood_cmd, rust_cmd, samples, warmup, repeat=1):
    """Interleaved timing: alternate order each sample, return medians."""
    for _ in range(warmup):
        run_repeat(blood_cmd, repeat)
        run_repeat(rust_cmd, repeat)
    bt, rt = [], []
    last_b = last_r = None
    for s in range(samples):
        if s % 2 == 0:
            b = run_repeat(blood_cmd, repeat)
            r = run_repeat(rust_cmd, repeat)
        else:
            r = run_repeat(rust_cmd, repeat)
            b = run_repeat(blood_cmd, repeat)
        bt.append(b[0])
        rt.append(r[0])
        last_b, last_r = b[1], r[1]
    return statistics.median(bt), statistics.median(rt), last_b, last_r


def fmt_ms(x):
    return f"{x * 1000:.1f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--warmup", type=int, default=1)
    ap.add_argument("--json", default="")
    ap.add_argument("--only", default="", help="substring filter on fixture name")
    ap.add_argument("--skip-md", action="store_true")
    ap.add_argument("--skip-detect", action="store_true")
    args = ap.parse_args()

    for p in (REF_DETECT, REF_PDF2MD, OURS):
        if not os.access(p, os.X_OK):
            print(f"missing executable: {p}", file=sys.stderr)
            return 2

    fixtures = sorted(glob.glob(os.path.join(ROOT, "fixtures", "*.pdf")))
    if args.only:
        fixtures = [f for f in fixtures if args.only in os.path.basename(f)]
    names = [os.path.basename(f)[:-4] for f in fixtures]

    result = {
        "samples": args.samples,
        "warmup": args.warmup,
        "detect": {},
        "pdf2md": {},
        "cli": {},
        "parity": {"detect_fail": [], "md_fail": [], "md_deferred": []},
    }

    if not args.skip_detect:
        print(f"== detect-pdf ({len(fixtures)} fixtures, {args.samples} samples) ==")
        print(f"{'fixture':<48} {'blood ms':>9} {'rust ms':>9} {'speedup':>8}")
        tot_b = tot_r = 0.0
        for f, name in zip(fixtures, names):
            bm, rm, b, r = bench_pair(
                [OURS, "detect", "--json", f],
                [REF_DETECT, "--json", f],
                args.samples,
                args.warmup,
            )
            diff = detect_parity(name, (r[1], r[2], r[3]), (b[1], b[2], b[3]))
            if diff:
                if name in DOCUMENTED_DETECT:
                    result["parity"].setdefault("detect_doc", []).append(f"{name}: {diff} ({DOCUMENTED_DETECT[name]})")
                else:
                    result["parity"]["detect_fail"].append(f"{name}: {diff}")
            result["detect"][name] = {"blood": bm, "rust": rm}
            tot_b += bm
            tot_r += rm
            print(f"{name:<48} {fmt_ms(bm):>9} {fmt_ms(rm):>9} {rm / bm:>7.2f}x")
        result["detect_total"] = {"blood": tot_b, "rust": tot_r}
        print(f"{'TOTAL':<48} {fmt_ms(tot_b):>9} {fmt_ms(tot_r):>9} {tot_r / tot_b:>7.2f}x")

    if not args.skip_md:
        print(f"\n== pdf2md --raw ({len(fixtures)} fixtures, {args.samples} samples) ==")
        print(f"{'fixture':<48} {'blood ms':>9} {'rust ms':>9} {'speedup':>8}")
        tot_b = tot_r = 0.0
        for f, name in zip(fixtures, names):
            bm, rm, b, r = bench_pair(
                [OURS, "pdf2md", "--raw", f],
                [REF_PDF2MD, "--raw", f],
                args.samples,
                args.warmup,
            )
            diff = md_parity(name, (r[1], r[2], r[3]), (b[1], b[2], b[3]))
            if diff:
                if name in DOCUMENTED_MD:
                    result["parity"].setdefault("md_doc", []).append(f"{name}: {diff} ({DOCUMENTED_MD[name]})")
                else:
                    result["parity"]["md_fail"].append(f"{name}: {diff}")
            result["pdf2md"][name] = {"blood": bm, "rust": rm}
            tot_b += bm
            tot_r += rm
            print(f"{name:<48} {fmt_ms(bm):>9} {fmt_ms(rm):>9} {rm / bm:>7.2f}x")
        result["pdf2md_total"] = {"blood": tot_b, "rust": tot_r}
        print(f"{'TOTAL':<48} {fmt_ms(tot_b):>9} {fmt_ms(tot_r):>9} {tot_r / tot_b:>7.2f}x")

    # CLI startup and repeated runs.
    print(f"\n== CLI startup / repeated runs ({args.samples} samples) ==")
    small = os.path.join(ROOT, "fixtures", "thermo-freon12.pdf")
    medium = os.path.join(ROOT, "fixtures", "p1244-1996.pdf")
    cli_cases = [
        ("startup: help", [OURS, "--help"], [REF_DETECT, "--help"], 1),
        ("startup: no args", [OURS], [REF_DETECT], 1),
        ("repeated: detect small x20", [OURS, "detect", "--json", small], [REF_DETECT, "--json", small], 20),
        ("repeated: detect medium x10", [OURS, "detect", "--json", medium], [REF_DETECT, "--json", medium], 10),
        ("repeated: pdf2md medium x10", [OURS, "pdf2md", "--raw", medium], [REF_PDF2MD, "--raw", medium], 10),
    ]
    for label, bcmd, rcmd, repeat in cli_cases:
        bm, rm, _, _ = bench_pair(bcmd, rcmd, args.samples, args.warmup, repeat)
        result["cli"][label] = {"blood": bm, "rust": rm}
        print(f"{label:<48} {fmt_ms(bm):>9} {fmt_ms(rm):>9} {rm / bm:>7.2f}x")

    print("\n== parity ==")
    print(f"detector parity failures: {len(result['parity']['detect_fail'])}")
    for line in result["parity"]["detect_fail"]:
        print("  DIFF", line)
    print(f"markdown parity failures: {len(result['parity']['md_fail'])}")
    for line in result["parity"]["md_fail"]:
        print("  DIFF", line)
    for line in result["parity"].get("detect_doc", []):
        print("  NOTE", line)
    for line in result["parity"].get("md_doc", []):
        print("  NOTE", line)

    if args.json:
        with open(args.json, "w") as fh:
            json.dump(result, fh, indent=2)
        print(f"wrote {args.json}")
    return 1 if result["parity"]["detect_fail"] or result["parity"]["md_fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
