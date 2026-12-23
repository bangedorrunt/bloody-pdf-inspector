#!/usr/bin/env python3
"""Generate src/bidi_tables.blood from the pinned Unicode data.

Sources:
- unicode-bidi 0.3.18 char_data/tables.rs (Unicode 16.0.0): bidi class ranges
  and paired brackets, matching the reference's unicode_bidi dependency.
- reference/pdf-inspector/src/bidi_mirroring.rs: Bidi_Mirroring_Glyph table.
- Python unicodedata (Unicode 16.0.0): combining marks (General_Category=Mark),
  NFKC decompositions of Hebrew/Arabic presentation forms, and compositions
  of spacing accents with base letters.
"""
import os, re, sys, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "reference", "pdf-inspector", "src")
UBIDI = os.path.expanduser(
    "~/.cargo/registry/src/index.crates.io-1949cf8c6b5b557f/unicode-bidi-0.3.18/src/char_data/tables.rs"
)

CLASSES = ["AL","AN","B","BN","CS","EN","ES","ET","FSI","L","LRE","LRI","LRO","NSM","ON","PDF","PDI","R","RLE","RLI","RLO","S","WS"]
CLASS_CODE = {c: i for i, c in enumerate(CLASSES)}

def parse_char(s):
    m = re.fullmatch(r"\\u\{([0-9a-fA-F]+)\}", s)
    if m:
        return int(m.group(1), 16)
    if s.startswith("\\"):
        mp = {"n": 10, "r": 13, "t": 9, "\\": 92, "'": 39, '"': 34, "0": 0}
        if s[1:] in mp:
            return mp[s[1:]]
        if s.startswith("\\x"):
            return int(s[2:], 16)
        return ord(s[-1])
    return ord(s)

def rust_str(s):
    out = []
    for ch in s:
        cp = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif 32 <= cp < 127:
            out.append(ch)
        else:
            out.append("\\u{%04X}" % cp)
    return '"' + "".join(out) + '"'

def bidi_class_table():
    text = open(UBIDI, encoding="utf-8").read()
    m = re.search(r"pub const bidi_class_table: &'static \[\(char, char, BidiClass\)\] = &\[(.*?)\n\];", text, re.S)
    body = m.group(1)
    rows = []
    for m in re.finditer(r"\('((?:\\.|[^'])*)',\s*(?:'((?:\\.|[^'])*)',\s*)?(\w+)\)", body):
        lo, hi, cls = m.group(1), m.group(2), m.group(3)
        if cls not in CLASS_CODE:
            continue
        a = parse_char(lo)
        b = parse_char(hi) if hi is not None else a
        rows.append((a, b, CLASS_CODE[cls]))
    return rows

def bidi_pairs_table():
    text = open(UBIDI, encoding="utf-8").read()
    m = re.search(r"pub const bidi_pairs_table: &'static \[\(char, char, Option<char>\)\] = &\[(.*?)\n\];", text, re.S)
    body = m.group(1)
    rows = []
    for lo, hi, opt, sk in re.findall(r"\('((?:\\.|[^'])*)',\s*'((?:\\.|[^'])*)',\s*(None|Some\('((?:\\.|[^'])*)'\))\)", body):
        open_cp = parse_char(lo)
        close_cp = parse_char(hi)
        skeleton = parse_char(sk) if sk else open_cp
        rows.append((open_cp, close_cp, skeleton))
    return rows

def mirroring_table():
    text = open(os.path.join(REF, "bidi_mirroring.rs"), encoding="utf-8").read()
    rows = []
    for a, b in re.findall(r"\('((?:\\.|[^'])*)', '((?:\\.|[^'])*)'\)", text):
        rows.append((parse_char(a), parse_char(b)))
    rows.sort()
    return rows

def combining_ranges():
    ranges = []
    start = None
    prev = None
    for cp in range(0x110000):
        is_mark = unicodedata.category(chr(cp)).startswith("M")
        if is_mark:
            if start is None:
                start = cp
            prev = cp
        else:
            if start is not None:
                ranges.append((start, prev))
                start = None
    if start is not None:
        ranges.append((start, prev))
    return ranges

def alphabetic_ranges():
    ranges = []
    start = None
    prev = None
    for cp in range(0x110000):
        is_alpha = chr(cp).isalpha()
        if is_alpha:
            if start is None:
                start = cp
            prev = cp
        else:
            if start is not None:
                ranges.append((start, prev))
                start = None
    if start is not None:
        ranges.append((start, prev))
    return ranges

def presentation_forms():
    rows = []
    for cp in list(range(0xFB1D, 0xFB50)) + list(range(0xFB50, 0xFE00)) + list(range(0xFE70, 0xFEFF)):
        ch = chr(cp)
        nfkc = unicodedata.normalize("NFKC", ch)
        if nfkc != ch:
            rows.append((cp, nfkc))
    return rows

ACCENTS = [0x00AF, 0x00B4, 0x0060, 0x02C6, 0x02DC, 0x00A8, 0x02C7, 0x02D8, 0x02DA, 0x00B8, 0x02DB, 0x02D9, 0x02DD]
ACCENT_MARKS = {
    0x00AF: 0x0304, 0x00B4: 0x0301, 0x0060: 0x0300, 0x02C6: 0x0302, 0x02DC: 0x0303,
    0x00A8: 0x0308, 0x02C7: 0x030C, 0x02D8: 0x0306, 0x02DA: 0x030A, 0x00B8: 0x0327,
    0x02DB: 0x0328, 0x02D9: 0x0307, 0x02DD: 0x030B,
}

def compositions():
    rows = []
    for base in range(0x20, 0x3000):
        b = chr(base)
        if unicodedata.category(b).startswith("M"):
            continue
        for mark in sorted(set(ACCENT_MARKS.values())):
            composed = unicodedata.normalize("NFC", b + chr(mark))
            if len(composed) == 1 and composed != b:
                rows.append((base, mark, ord(composed)))
    rows.sort()
    return rows

def emit(name, ty, rows, fmt):
    out = ["pub const %s: [%s; %d] = [" % (name, ty, len(rows))]
    line = "    "
    for row in rows:
        item = fmt(row) + ", "
        if len(line) + len(item) > 110:
            out.append(line.rstrip())
            line = "    "
        line += item
    if line.strip():
        out.append(line.rstrip())
    out.append("]")
    return "\n".join(out)

def main():
    parts = []
    parts.append("namespace pdf_inspector\n")
    parts.append("// Generated by scripts/gen_bidi_tables.py from the pinned Unicode data.")
    parts.append("// Do not edit by hand.\n")
    parts.append("// Bidi class codes: " + ", ".join("%d=%s" % (i, c) for i, c in enumerate(CLASSES)) + "\n")
    parts.append(emit("BIDI_CLASS_RANGES", "(u32, u32, u8)", bidi_class_table(), lambda r: "(%d, %d, %d)" % r))
    parts.append("")
    parts.append(emit("BIDI_PAIRS", "(u32, u32, u32)", bidi_pairs_table(), lambda r: "(%d, %d, %d)" % r))
    parts.append("")
    parts.append(emit("BIDI_MIRRORING", "(u32, u32)", mirroring_table(), lambda r: "(%d, %d)" % r))
    parts.append("")
    parts.append(emit("COMBINING_MARK_RANGES", "(u32, u32)", combining_ranges(), lambda r: "(%d, %d)" % r))
    parts.append("")
    parts.append(emit("ALPHABETIC_RANGES", "(u32, u32)", alphabetic_ranges(), lambda r: "(%d, %d)" % r))
    parts.append("")
    parts.append(emit("PRESENTATION_FORMS", "(u32, str)", presentation_forms(), lambda r: "(%d, %s)" % (r[0], rust_str(r[1]))))
    parts.append("")
    parts.append(emit("SPACING_ACCENT_MARKS", "(u32, u32)", sorted(ACCENT_MARKS.items()), lambda r: "(%d, %d)" % r))
    parts.append("")
    parts.append(emit("COMPOSITIONS", "(u32, u32, u32)", compositions(), lambda r: "(%d, %d, %d)" % r))
    parts.append("")
    out = "\n".join(parts) + "\n"
    path = os.path.join(ROOT, "src", "bidi_tables.blood")
    open(path, "w", encoding="utf-8").write(out)
    print("wrote", path, len(out), "bytes")

if __name__ == "__main__":
    main()
