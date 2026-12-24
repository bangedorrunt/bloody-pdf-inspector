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
print('wrote synthetic fixtures to', out_dir)
