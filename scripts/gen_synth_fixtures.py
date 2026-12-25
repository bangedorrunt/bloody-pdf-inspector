#!/usr/bin/env python3
"""Generate small synthetic PDF fixtures for regression tests (fixtures/synth)."""
import os

def build_pdf(objs, root=1):
    out = bytearray(b'%PDF-1.4\n')
    offsets = {}
    for num, body in objs:
        offsets[num] = len(out)
        out += f'{num} 0 obj\n'.encode() + body + b'\nendobj\n'
    xref = len(out)
    maxn = max(offsets)
    out += f'xref\n0 {maxn+1}\n'.encode()
    out += b'0000000000 65535 f \n'
    for i in range(1, maxn + 1):
        if i in offsets:
            out += f'{offsets[i]:010d} 00000 n \n'.encode()
        else:
            out += b'0000000000 65535 f \n'
    out += f'trailer\n<< /Size {maxn+1} /Root {root} 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return bytes(out)

def stream_obj(data, extra=b''):
    return b'<< /Length ' + str(len(data)).encode() + b' ' + extra + b'>>\nstream\n' + data + b'\nendstream'

def simple_pdf(content, resources=b'<< /Font << /F1 4 0 R >> >>', extra_page=b'', extra_objs=[]):
    objs = [
        (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
        (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
        (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources ' + resources + b' /Contents 6 0 R ' + extra_page + b'>>'),
        (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
        (6, stream_obj(content)),
    ]
    objs += extra_objs
    return build_pdf(objs)

def lzw_encode(data, early=1, clear_at=None):
    table = {bytes([i]): i for i in range(256)}
    next_code = 258
    width = 9
    bits = []
    def emit(code, w):
        for i in range(w - 1, -1, -1):
            bits.append((code >> i) & 1)
    emit(256, width)
    w = b''
    n = 0
    for b in data:
        wc = w + bytes([b])
        if wc in table:
            w = wc
        else:
            emit(table[w], width)
            n += 1
            if next_code < 4096:
                table[wc] = next_code
                next_code += 1
                if next_code + early > (1 << width) and width < 12:
                    width += 1
            else:
                emit(256, width)
                table = {bytes([i]): i for i in range(256)}
                next_code = 258
                width = 9
            if clear_at is not None and n == clear_at:
                emit(256, width)
                table = {bytes([i]): i for i in range(256)}
                next_code = 258
                width = 9
            w = bytes([b])
    if w:
        emit(table[w], width)
    emit(257, width)
    while len(bits) % 8:
        bits.append(0)
    out = bytearray()
    for i in range(0, len(bits), 8):
        v = 0
        for j in range(8):
            v = (v << 1) | bits[i + j]
        out.append(v)
    return bytes(out)

here = os.path.dirname(os.path.abspath(__file__))
out_dir = os.path.join(os.path.dirname(here), 'fixtures', 'synth')
os.makedirs(out_dir, exist_ok=True)

def write(name, data):
    open(os.path.join(out_dir, name), 'wb').write(data)

# ActualText: simple, nested, U+FFFD fallback, named property resource.
write('actualtext.pdf', simple_pdf(b'/Span << /ActualText (Hello) >> BDC BT /F1 12 Tf 72 700 Td (World) Tj ET EMC'))
write('actualtext_nested.pdf', simple_pdf(b'/Span << /ActualText (Outer) >> BDC /Span << /ActualText (Inner) >> BDC BT /F1 12 Tf 72 700 Td (Fake) Tj ET EMC EMC'))
write('actualtext_fffd.pdf', simple_pdf(b'/Span << /ActualText (A\\357\\277\\275B) >> BDC BT /F1 12 Tf 72 700 Td (Glyphs) Tj ET EMC'))
write('actualtext_named.pdf', simple_pdf(b'/Span /AT BDC BT /F1 12 Tf 72 700 Td (World) Tj ET EMC',
      resources=b'<< /Font << /F1 4 0 R >> /Properties << /AT << /ActualText (Named) >> >> >>'))

# Form XObject text: only text in form; form with own resources; nested forms.
form = b'BT /F1 12 Tf 72 700 Td (Hello from form) Tj ET'
write('form_text.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> /XObject << /Fm0 5 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (5, stream_obj(form, b'/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >>')),
    (6, stream_obj(b'q 1 0 0 1 0 0 cm /Fm0 Do Q')),
]))
write('form_nested.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> /XObject << /Fm0 5 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (5, stream_obj(b'q /Fm1 Do Q', b'/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /XObject << /Fm1 7 0 R >> >>')),
    (6, stream_obj(b'/Fm0 Do')),
    (7, stream_obj(b'BT /F1 12 Tf 72 700 Td (Nested form text) Tj ET', b'/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >>')),
]))
write('form_own_resources.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /XObject << /Fm0 5 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (5, stream_obj(b'BT /F9 12 Tf 72 700 Td (Form own font) Tj ET', b'/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font << /F9 4 0 R >> >>')),
    (6, stream_obj(b'/Fm0 Do')),
]))
# Form DAG that would expand to 20^4 = 160,000 leaf invocations without a budget.
_budget_objs = [
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> /XObject << /Fm0 7 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (6, stream_obj(b'/Fm0 Do')),
]
for _lvl in range(4):
    _next = f'Fm{_lvl+1}'.encode()
    _body = b' '.join([b'/' + _next + b' Do'] * 20)
    _res = b'<< /XObject << /' + _next + b' ' + str(8 + _lvl).encode() + b' 0 R >> >>'
    _budget_objs.append((7 + _lvl, stream_obj(_body, b'/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources ' + _res)))
_budget_objs.append((11, stream_obj(b'BT /F1 12 Tf 72 700 Td (Leaf) Tj ET', b'/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >>')))
write('form_budget.pdf', build_pdf(_budget_objs))
write('form_unbalanced_q.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> /XObject << /Fm0 5 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (5, stream_obj(b'BT /F1 12 Tf 10 10 Td (Inside form) Tj ET Q', b'/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >>')),
    (6, stream_obj(b'q 1 0 0 1 100 100 cm /Fm0 Do Q BT /F1 12 Tf 72 700 Td (After form) Tj ET')),
]))
write('form_white_text.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> /XObject << /Fm0 5 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (5, stream_obj(b'1 g BT /F1 12 Tf 72 700 Td (Hidden white form) Tj ET 0 g BT /F1 12 Tf 72 680 Td (Visible black form) Tj ET', b'/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >>')),
    (6, stream_obj(b'1 g BT /F1 12 Tf 72 740 Td (Page white) Tj ET 0 g /Fm0 Do')),
]))

# Mixed PDF: a text page and an image-only page (detector flags the image page).
write('mixed_scanned_page.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R 7 0 R] /Count 2 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (6, stream_obj(b'BT /F1 12 Tf 72 700 Td (Hello text page with enough words to classify as text) Tj ET BT /F1 12 Tf 72 680 Td (Second line of readable text on the first page) Tj ET BT /F1 12 Tf 72 660 Td (Third line of readable text on the first page) Tj ET')),
    (7, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /XObject << /Im0 8 0 R >> >> /Contents 9 0 R >>'),
    (8, stream_obj(b'\xff\xff\xff', b'/Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceRGB /BitsPerComponent 8')),
    (9, stream_obj(b'q 612 0 0 792 0 0 cm /Im0 Do Q')),
]))

# Inline image: full page, and inline image with text.
write('inline_image.pdf', simple_pdf(b'q 612 0 0 792 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 ID \x00 EI Q', resources=b'<< >>'))
write('inline_image_text.pdf', simple_pdf(b'q 612 0 0 792 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 ID \x00 EI Q BT /F1 12 Tf 72 700 Td (Visible text) Tj ET'))

# LZW: KwKwK, clear code mid-stream, table full (long input).
payload = b'BT /F1 12 Tf 72 700 Td (' + b'AB' * 600 + b') Tj ET'
write('lzw_kwkwk.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (6, stream_obj(lzw_encode(payload), b'/Filter /LZWDecode')),
]))
payload2 = b'BT /F1 12 Tf 72 700 Td (' + b'abcdefghij' * 80 + b') Tj ET'
write('lzw_clear.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (6, stream_obj(lzw_encode(payload2, clear_at=40), b'/Filter /LZWDecode')),
]))
payload3 = b'BT /F1 12 Tf 72 700 Td (' + bytes((65 + (i * 7) % 26 for i in range(4000))) + b') Tj ET'
write('lzw_table_full.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (6, stream_obj(lzw_encode(payload3), b'/Filter /LZWDecode')),
]))

# Rotated page with /Rotate 90 and two columns.
write('rotated_page.pdf', simple_pdf(b'BT /F1 12 Tf 72 700 Td (Rotated text) Tj ET', extra_page=b'/Rotate 90 '))
write('rotated_two_col.pdf', simple_pdf(b'BT /F1 12 Tf 72 700 Td (Left column) Tj ET BT /F1 12 Tf 320 700 Td (Right column) Tj ET', extra_page=b'/Rotate 90 '))

# Link annotation.
write('link.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 6 0 R /Annots [7 0 R] >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (6, stream_obj(b'BT /F1 12 Tf 72 700 Td (Link text) Tj ET')),
    (7, b'<< /Type /Annot /Subtype /Link /Rect [72 700 200 720] /A << /S /URI /URI (https://example.com) >> >>'),
]))

# Type0 font with a CIDToGIDMap stream: the TrueType program's cmap maps
# Unicode->GID, so the program fallback must be repaired through the
# CIDToGIDMap (CID->GID->Unicode) rather than read as GID->Unicode.
def minimal_ttf(pairs, num_glyphs):
    import struct, math
    segs = []
    for cp, gid in sorted(pairs):
        if segs and cp == segs[-1][1] + 1 and gid == segs[-1][2] + (cp - segs[-1][0]):
            segs[-1] = (segs[-1][0], cp, segs[-1][2])
        else:
            segs.append((cp, cp, gid))
    segs.append((0xFFFF, 0xFFFF, 0))
    n = len(segs)
    end_codes = b''.join(struct.pack('>H', e) for _, e, _ in segs)
    start_codes = b''.join(struct.pack('>H', s) for s, _, _ in segs)
    deltas = b''.join(struct.pack('>H', (g - s) & 0xFFFF) for s, _, g in segs)
    range_offsets = b'\x00\x00' * n
    entry_selector = int(math.floor(math.log2(n)))
    search_range = 2 * (1 << entry_selector)
    range_shift = 2 * n - search_range
    sub = struct.pack('>HHHHHHH', 4, 16 + 8 * n, 0, 2 * n, search_range, entry_selector, range_shift)
    sub += end_codes + b'\x00\x00' + start_codes + deltas + range_offsets
    cmap = struct.pack('>HHHHI', 0, 1, 3, 1, 12) + sub
    maxp = struct.pack('>IH', 0x00010000, num_glyphs) + b'\x00' * 26
    tables = [(b'cmap', cmap), (b'maxp', maxp)]
    header = struct.pack('>IHHHH', 0x00010000, len(tables), 0, 0, 0)
    offset = 12 + 16 * len(tables)
    records = b''
    body = b''
    for tag, data in tables:
        records += tag + struct.pack('>III', 0, offset, len(data))
        body += data
        offset += len(data)
        while offset % 4:
            body += b'\x00'
            offset += 1
    return header + records + body

import struct as _struct
_ttf_pairs = [(0x2d, 9), (0x34, 16), (0x2e, 10), (0x31, 13), (0x67, 45), (0x6f, 52), (0x68, 46), (0x6c, 49)]
_ttf = minimal_ttf(_ttf_pairs, 64)
_cid_map = [0] * 64
_cid_map[0x2d] = 9
_cid_map[0x34] = 16
_cid_map[0x2e] = 10
_cid_map[0x31] = 13
_cid_stream = b''.join(_struct.pack('>H', g) for g in _cid_map)
_tounicode = b"""/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Adobe-Identity-UCS def
/CMapType 2 def
1 begincodespacerange
<0000> <ffff>
endcodespacerange
4 beginbfrange
<002d> <002d> [<002d>]
<002e> <002e> [<002e>]
<0031> <0031> [<0031>]
<0034> <0034> [<0034>]
endbfrange
endcmap
CMapName currentdict /CMap defineresource pop
end
end
"""
write('cid_to_gid_map.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 10 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type0 /BaseFont /ABCDEF+Test /Encoding /Identity-H /DescendantFonts [5 0 R] /ToUnicode 9 0 R >>'),
    (5, b'<< /Type /Font /Subtype /CIDFontType2 /BaseFont /ABCDEF+Test /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /FontDescriptor 6 0 R /CIDToGIDMap 8 0 R /DW 500 /W [0 [500 500]] >>'),
    (6, b'<< /Type /FontDescriptor /FontName /ABCDEF+Test /Flags 4 /FontBBox [0 0 1000 1000] /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 /FontFile2 7 0 R >>'),
    (7, stream_obj(_ttf, b'/Length1 ' + str(len(_ttf)).encode())),
    (8, stream_obj(_cid_stream)),
    (9, stream_obj(_tounicode)),
    (10, stream_obj(b'BT /F1 12 Tf 72 700 Td <002D0034002E0031> Tj ET')),
]))

print('wrote synthetic fixtures to', out_dir)

# Form XObject graphics: rects/lines drawn inside a form stay out of page
# rect/line collections (only text crosses the form boundary).
write('form_graphics.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> /XObject << /Fm0 5 0 R >> >> /Contents 6 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'),
    (5, stream_obj(b'0 0 1 RG 1 w 100 100 200 100 re S 50 50 m 300 300 l S BT /F1 12 Tf 72 700 Td (Form text) Tj ET',
                   b'/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >>')),
    (6, stream_obj(b'/Fm0 Do')),
]))

# Simple fonts with a sparse ToUnicode CMap: bytes the CMap leaves out read
# through the font's Differences, then the single-byte fallback.
_cmap_one = b"""/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Adobe-Identity-UCS def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
1 beginbfchar
<41> <0041>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end
"""
write('simple_cmap_fallback.pdf', build_pdf([
    (1, b'<< /Type /Catalog /Pages 2 0 R >>'),
    (2, b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>'),
    (3, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R /F2 7 0 R /F3 10 0 R >> >> /Contents 13 0 R >>'),
    (4, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 5 0 R >>'),
    (5, stream_obj(_cmap_one)),
    (7, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Differences [128 /Euro] >> /ToUnicode 8 0 R >>'),
    (8, stream_obj(_cmap_one)),
    (10, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Differences [65 /A 128 /globe] >> /ToUnicode 11 0 R >>'),
    (11, stream_obj(_cmap_one)),
    (13, stream_obj(b'BT /F1 12 Tf 72 700 Td (A\\200\\222) Tj ET BT /F2 12 Tf 72 680 Td (A\\200) Tj ET BT /F3 12 Tf 72 660 Td (A\\200) Tj ET')),
]))
