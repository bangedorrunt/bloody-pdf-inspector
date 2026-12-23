#!/usr/bin/env python3
"""Generate src/adobe_korea1.blood from the reference Adobe-Korea1 CID table."""
import re, sys, pathlib

root = pathlib.Path(__file__).resolve().parent.parent
src = root / "reference/pdf-inspector/src/adobe_korea1.rs"
out = root / "src/adobe_korea1.blood"
text = src.read_text()
pairs = re.findall(r"\((\d+),\s*(0x[0-9A-Fa-f]+)\)", text)
rows = [(int(c), int(u, 16)) for c, u in pairs]
assert rows, "no entries parsed"
lines = [
    "namespace pdf_inspector",
    "",
    "// Adobe-Korea1 CID-to-Unicode mapping table, generated from the reference",
    "// adobe_korea1.rs (UniKS-UCS2 column, first mapping per CID).",
    "",
    f"pub const ADOBE_KOREA1_CID_TO_UNICODE: [(u16, u16); {len(rows)}] = [",
]
for i in range(0, len(rows), 6):
    chunk = ", ".join(f"({c}, {u})" for c, u in rows[i:i+6])
    lines.append(f"    {chunk},")
lines.append("]")
lines.append("")
lines.append("pub fn lookup_korea1(cid: u16) -> Option<u32> {")
lines.append("    let lo: u64 = 0")
lines.append("    let hi: u64 = ADOBE_KOREA1_CID_TO_UNICODE.len()")
lines.append("    while lo < hi {")
lines.append("        let mid: u64 = lo + (hi - lo) / 2")
lines.append("        let entry = ADOBE_KOREA1_CID_TO_UNICODE[mid]")
lines.append("        if entry.0 == cid { return .Some(entry.1.to_u32()) }")
lines.append("        if entry.0 < cid { lo = mid + 1 } else { hi = mid }")
lines.append("    }")
lines.append("    .None")
lines.append("}")
lines.append("")
out.write_text("\n".join(lines))
print(f"wrote {out} with {len(rows)} entries")
