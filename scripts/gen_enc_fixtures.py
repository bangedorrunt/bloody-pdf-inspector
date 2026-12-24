#!/usr/bin/env python3
"""Generate synthetic encrypted PDF fixtures for the Blood encryption tests.

Covers standard security handler V1/R2 (RC4-40), V2/R3 (RC4-128), V4/R4
(RC4 crypt filter, AESV2, Identity strings, EncryptMetadata false), V5/R5 and
V5/R6 (AESV3), plus empty-user-password owner-only files.

Uses `cryptography` for AES when installed; otherwise falls back to a small
pure-Python AES implementation. Deterministic output (fixed IDs, salts, IVs).
"""

import hashlib
import os
import sys

PAD = bytes([
    0x28, 0xBF, 0x4E, 0x5E, 0x4E, 0x75, 0x8A, 0x41, 0x64, 0x00, 0x4E, 0x56, 0xFF, 0xFA, 0x01, 0x08,
    0x2E, 0x2E, 0x00, 0xB6, 0xD0, 0x68, 0x3E, 0x80, 0x2F, 0x0C, 0xA9, 0xFE, 0x64, 0x53, 0x69, 0x7A,
])

# ---------------------------------------------------------------------------
# AES (cryptography when available, pure-Python fallback)
# ---------------------------------------------------------------------------

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    HAVE_CRYPTO = True
except Exception:
    HAVE_CRYPTO = False


def _gf_mul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return r


def _gf_inv(a):
    if a == 0:
        return 0
    for b in range(1, 256):
        if _gf_mul(a, b) == 1:
            return b
    return 0


def _rotl8(x, n):
    return ((x << n) | (x >> (8 - n))) & 0xFF


SBOX = []
for _i in range(256):
    _inv = _gf_inv(_i)
    SBOX.append(_inv ^ _rotl8(_inv, 1) ^ _rotl8(_inv, 2) ^ _rotl8(_inv, 3) ^ _rotl8(_inv, 4) ^ 0x63)
INV_SBOX = [0] * 256
for _i, _v in enumerate(SBOX):
    INV_SBOX[_v] = _i


def _xtime(x):
    return ((x << 1) ^ (0x1B if x & 0x80 else 0)) & 0xFF


def _expand_key(key):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[i * 4:(i + 1) * 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = w[i - 1][:]
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [SBOX[x] for x in t]
            t[0] ^= rcon
            rcon = _xtime(rcon)
        elif nk > 6 and i % nk == 4:
            t = [SBOX[x] for x in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return bytes(x for word in w for x in word), nr


def _aes_encrypt_block_py(key, block):
    rk, nr = _expand_key(key)
    s = list(block)

    def ark(r):
        for i in range(16):
            s[i] ^= rk[r * 16 + i]

    ark(0)
    for r in range(1, nr + 1):
        s[:] = [SBOX[x] for x in s]
        t = [0] * 16
        for row in range(4):
            for c in range(4):
                t[row + 4 * c] = s[row + 4 * ((c + row) % 4)]
        s[:] = t
        if r < nr:
            for c in range(4):
                b = 4 * c
                a0, a1, a2, a3 = s[b:b + 4]
                tt = a0 ^ a1 ^ a2 ^ a3
                s[b] = a0 ^ tt ^ _xtime(a0 ^ a1)
                s[b + 1] = a1 ^ tt ^ _xtime(a1 ^ a2)
                s[b + 2] = a2 ^ tt ^ _xtime(a2 ^ a3)
                s[b + 3] = a3 ^ tt ^ _xtime(a3 ^ a0)
        ark(r)
    return bytes(s)


def _aes_decrypt_block_py(key, block):
    rk, nr = _expand_key(key)
    s = list(block)

    def ark(r):
        for i in range(16):
            s[i] ^= rk[r * 16 + i]

    ark(nr)
    for r in range(nr - 1, 0, -1):
        t = [0] * 16
        for row in range(4):
            for c in range(4):
                t[row + 4 * ((c + row) % 4)] = s[row + 4 * c]
        s[:] = t
        s[:] = [INV_SBOX[x] for x in s]
        ark(r)
        for c in range(4):
            b = 4 * c
            a0, a1, a2, a3 = s[b:b + 4]
            s[b] = _gf_mul(a0, 0x0E) ^ _gf_mul(a1, 0x0B) ^ _gf_mul(a2, 0x0D) ^ _gf_mul(a3, 0x09)
            s[b + 1] = _gf_mul(a0, 0x09) ^ _gf_mul(a1, 0x0E) ^ _gf_mul(a2, 0x0B) ^ _gf_mul(a3, 0x0D)
            s[b + 2] = _gf_mul(a0, 0x0D) ^ _gf_mul(a1, 0x09) ^ _gf_mul(a2, 0x0E) ^ _gf_mul(a3, 0x0B)
            s[b + 3] = _gf_mul(a0, 0x0B) ^ _gf_mul(a1, 0x0D) ^ _gf_mul(a2, 0x09) ^ _gf_mul(a3, 0x0E)
    t = [0] * 16
    for row in range(4):
        for c in range(4):
            t[row + 4 * ((c + row) % 4)] = s[row + 4 * c]
    s[:] = t
    s[:] = [INV_SBOX[x] for x in s]
    ark(0)
    return bytes(s)


def aes_encrypt_block(key, block):
    if HAVE_CRYPTO:
        c = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
        return c.update(block) + c.finalize()
    return _aes_encrypt_block_py(key, block)


def aes_decrypt_block(key, block):
    if HAVE_CRYPTO:
        c = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
        return c.update(block) + c.finalize()
    return _aes_decrypt_block_py(key, block)


def aes_cbc_encrypt_nopad(key, iv, data):
    assert len(data) % 16 == 0
    if HAVE_CRYPTO:
        c = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        return c.update(data) + c.finalize()
    out = b""
    prev = iv
    for i in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        enc = _aes_encrypt_block_py(key, blk)
        out += enc
        prev = enc
    return out


def aes_cbc_decrypt_nopad(key, iv, data):
    assert len(data) % 16 == 0
    if HAVE_CRYPTO:
        c = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        return c.update(data) + c.finalize()
    out = b""
    prev = iv
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        dec = _aes_decrypt_block_py(key, blk)
        out += bytes(a ^ b for a, b in zip(dec, prev))
        prev = blk
    return out


def aes_cbc_encrypt_pkcs7(key, iv, data):
    pad = 16 - (len(data) % 16)
    return aes_cbc_encrypt_nopad(key, iv, data + bytes([pad]) * pad)


# ---------------------------------------------------------------------------
# RC4 and PDF standard security handler key derivation
# ---------------------------------------------------------------------------

def rc4(key, data):
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) & 0xFF
        s[i], s[j] = s[j], s[i]
    out = bytearray()
    i = j = 0
    for b in data:
        i = (i + 1) & 0xFF
        j = (j + s[i]) & 0xFF
        s[i], s[j] = s[j], s[i]
        out.append(b ^ s[(s[i] + s[j]) & 0xFF])
    return bytes(out)


def pad_pw(pw):
    n = min(len(pw), 32)
    return pw[:n] + PAD[:32 - n]


def compute_file_key_r4(pw, o, p, id0, r, bits, encrypt_metadata=True):
    data = pad_pw(pw) + o + (p & 0xFFFFFFFF).to_bytes(4, "little") + id0
    if r >= 4 and not encrypt_metadata:
        data += b"\xff\xff\xff\xff"
    h = hashlib.md5(data).digest()
    n = bits // 8 if r >= 3 else 5
    if r >= 3:
        for _ in range(50):
            h = hashlib.md5(h[:n]).digest()
    return h[:n]


def compute_owner_key_r4(pw, r, bits):
    h = hashlib.md5(pad_pw(pw)).digest()
    if r >= 3:
        for _ in range(50):
            h = hashlib.md5(h).digest()
    n = bits // 8 if r >= 3 else 5
    return h[:n]


def xor_key(key, x):
    return bytes(b ^ x for b in key)


def compute_o_r4(owner_pw, user_pw, r, bits):
    owner_key = compute_owner_key_r4(owner_pw, r, bits)
    res = rc4(owner_key, pad_pw(user_pw))
    if r >= 3:
        for i in range(1, 20):
            res = rc4(xor_key(owner_key, i), res)
    return res


def compute_u_r2(file_key):
    return rc4(file_key, PAD)


def compute_u_r3_r4(file_key, id0):
    h = hashlib.md5(PAD + id0).digest()
    res = rc4(file_key, h)
    for i in range(1, 20):
        res = rc4(xor_key(file_key, i), res)
    return res + b"\x00" * 16


def r6_hash(pw, salt, user_key=b"", r=6):
    k = hashlib.sha256(pw + salt + user_key).digest()
    if r == 5:
        return k
    round_no = 1
    while True:
        k0 = pw + k + user_key
        k1 = k0 * 64
        e = aes_cbc_encrypt_nopad(k[:16], k[16:32], k1)
        m = sum(e[:16]) % 3
        if m == 0:
            k = hashlib.sha256(e).digest()
        elif m == 1:
            k = hashlib.sha384(e).digest()
        else:
            k = hashlib.sha512(e).digest()
        if round_no >= 64 and e[-1] <= round_no - 32:
            break
        round_no += 1
    return k[:32]


# ---------------------------------------------------------------------------
# Minimal PDF object model and serializer
# ---------------------------------------------------------------------------

class Name:
    def __init__(self, s):
        self.s = s

    def __eq__(self, other):
        return isinstance(other, Name) and self.s == other.s

    def __hash__(self):
        return hash(self.s)


class Ref:
    def __init__(self, num, gen=0):
        self.num = num
        self.gen = gen


class Str:
    def __init__(self, b):
        self.b = b


class HexStr:
    def __init__(self, b):
        self.b = b


class Stream:
    def __init__(self, d, data):
        self.d = d
        self.data = data


def esc_name(s):
    out = "/"
    for b in s.encode("latin-1"):
        if 0x21 <= b <= 0x7E and chr(b) not in "()<>[]{}/%#":
            out += chr(b)
        else:
            out += "#%02X" % b
    return out


def ser_literal(b):
    out = "("
    for x in b:
        if x == 0x5C:
            out += "\\\\"
        elif x == 0x28:
            out += "\\("
        elif x == 0x29:
            out += "\\)"
        elif x == 0x0A:
            out += "\\n"
        elif x == 0x0D:
            out += "\\r"
        elif x == 0x09:
            out += "\\t"
        elif 0x20 <= x <= 0x7E:
            out += chr(x)
        else:
            out += "\\%03o" % x
    return out + ")"


def ser(v):
    if isinstance(v, Name):
        return esc_name(v.s)
    if isinstance(v, Ref):
        return "%d %d R" % (v.num, v.gen)
    if isinstance(v, Str):
        return ser_literal(v.b)
    if isinstance(v, HexStr):
        return "<" + v.b.hex() + ">"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list):
        return "[" + " ".join(ser(x) for x in v) + "]"
    if isinstance(v, dict):
        parts = ["<<"]
        for k, val in v.items():
            parts.append(esc_name(k))
            parts.append(ser(val))
        parts.append(">>")
        return " ".join(parts)
    if isinstance(v, Stream):
        d = dict(v.d)
        if "Length" not in d:
            d["Length"] = len(v.data)
        return ser(d) + "\nstream\n" + v.data.decode("latin-1") + "\nendstream"
    raise TypeError(type(v))


def build_pdf(objects, root_num, info_num, id0, id1, encrypt_num=None):
    out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for num in sorted(objects):
        offsets[num] = len(out)
        out += ("%d 0 obj\n" % num).encode("ascii")
        out += ser(objects[num]).encode("latin-1")
        out += b"\nendobj\n"
    xref_off = len(out)
    size = max(objects) + 1
    out += ("xref\n0 %d\n" % size).encode("ascii")
    out += b"0000000000 65535 f \n"
    for num in range(1, size):
        if num in offsets:
            out += ("%010d 00000 n \n" % offsets[num]).encode("ascii")
        else:
            out += b"0000000000 65535 f \n"
    trailer = "<< /Size %d /Root %d 0 R /Info %d 0 R /ID [<%s><%s>]" % (
        size, root_num, info_num, id0.hex(), id1.hex())
    if encrypt_num is not None:
        trailer += " /Encrypt %d 0 R" % encrypt_num
    trailer += " >>"
    out += ("trailer\n" + trailer + "\nstartxref\n%d\n%%%%EOF\n" % xref_off).encode("ascii")
    return bytes(out)


# ---------------------------------------------------------------------------
# Encryption contexts
# ---------------------------------------------------------------------------

class EncCtx:
    def __init__(self, version, revision, key_bits, file_key, stream_method, string_method,
                 encrypt_metadata=True):
        self.version = version
        self.revision = revision
        self.key_bits = key_bits
        self.file_key = file_key
        self.stream_method = stream_method
        self.string_method = string_method
        self.encrypt_metadata = encrypt_metadata

    def object_key(self, objnum, gen, method):
        if method == "Identity":
            return b""
        if self.version >= 5 or method == "AESV3":
            return self.file_key
        data = self.file_key + objnum.to_bytes(3, "little") + gen.to_bytes(2, "little")
        if method == "AESV2":
            data += b"sAlT"
        n = min(self.key_bits // 8 + 5, 16)
        return hashlib.md5(data).digest()[:n]

    def encrypt_bytes(self, objnum, gen, data, method):
        if method == "Identity":
            return data
        key = self.object_key(objnum, gen, method)
        if method == "RC4":
            return rc4(key, data)
        iv = hashlib.md5(("iv-%d-%s-%d" % (objnum, method, len(data))).encode("ascii")).digest()
        return iv + aes_cbc_encrypt_pkcs7(key, iv, data)


def encrypt_value(v, objnum, gen, ctx):
    if isinstance(v, Str):
        return Str(ctx.encrypt_bytes(objnum, gen, v.b, ctx.string_method))
    if isinstance(v, HexStr):
        return HexStr(ctx.encrypt_bytes(objnum, gen, v.b, ctx.string_method))
    if isinstance(v, list):
        return [encrypt_value(x, objnum, gen, ctx) for x in v]
    if isinstance(v, dict):
        return {k: encrypt_value(val, objnum, gen, ctx) for k, val in v.items()}
    if isinstance(v, Stream):
        is_meta = v.d.get("Type") == Name("Metadata")
        if is_meta and not ctx.encrypt_metadata:
            return v
        d = {k: encrypt_value(val, objnum, gen, ctx) for k, val in v.d.items()}
        data = ctx.encrypt_bytes(objnum, gen, v.data, ctx.stream_method)
        return Stream(d, data)
    return v


def base_objects():
    content = b"BT /F1 12 Tf 72 720 Td (Encrypted fixture text) Tj ET"
    metadata = b"<?xpacket?><x:xmpmeta>metadata-secret</x:xmpmeta>"
    return {
        1: {
            "Type": Name("Catalog"),
            "Pages": Ref(2),
            "Metadata": Ref(7),
        },
        2: {
            "Type": Name("Pages"),
            "Kids": [Ref(3)],
            "Count": 1,
        },
        3: {
            "Type": Name("Page"),
            "Parent": Ref(2),
            "MediaBox": [0, 0, 612, 792],
            "Resources": {"Font": {"F1": Ref(4)}},
            "Contents": Ref(5),
        },
        4: {
            "Type": Name("Font"),
            "Subtype": Name("Type1"),
            "BaseFont": Name("Helvetica"),
        },
        5: Stream({}, content),
        6: {
            "Title": Str(b"Encrypted fixture title"),
            "Subject": HexStr(b"hex-secret"),
            "Producer": Str(b"gen_enc_fixtures.py"),
        },
        7: Stream({"Type": Name("Metadata"), "Subtype": Name("XML")}, metadata),
    }


def make_r2_r4_fixture(user_pw, owner_pw, version, revision, key_bits, cfm,
                       encrypt_metadata=True, string_identity=False,
                       crypt_override=False, indirect_length=False):
    id0 = bytes(range(16))
    id1 = bytes(range(16, 32))
    p = -4
    upw = user_pw.encode("latin-1")
    opw = owner_pw.encode("latin-1")
    o = compute_o_r4(opw, upw, revision, key_bits)
    file_key = compute_file_key_r4(upw, o, p, id0, revision, key_bits, encrypt_metadata)
    if revision == 2:
        u = compute_u_r2(file_key)
    else:
        u = compute_u_r3_r4(file_key, id0)
    if version < 4:
        stream_method = "RC4"
        string_method = "RC4"
    elif cfm in ("None", "Identity"):
        stream_method = "Identity"
        string_method = "Identity"
    else:
        stream_method = "AESV2" if cfm == "AESV2" else "RC4"
        string_method = "Identity" if string_identity else stream_method
    ctx = EncCtx(version, revision, key_bits, file_key, stream_method, string_method, encrypt_metadata)
    objects = base_objects()
    if crypt_override:
        objects[5].d["Filter"] = Name("Crypt")
        objects[5].d["DecodeParms"] = {"Name": Name("StdCF")}
    for num in list(objects):
        objects[num] = encrypt_value(objects[num], num, 0, ctx)
    if indirect_length:
        objects[5].d["Length"] = Ref(9)
        objects[9] = len(objects[5].data)
    enc = {
        "Filter": Name("Standard"),
        "V": version,
        "R": revision,
        "Length": key_bits,
        "O": HexStr(o),
        "U": HexStr(u),
        "P": p,
    }
    if version == 4:
        enc["CF"] = {"StdCF": {"AuthEvent": Name("DocOpen"), "CFM": Name(cfm), "Length": 16}}
        enc["StmF"] = Name("StdCF")
        enc["StrF"] = Name("Identity") if string_identity else Name("StdCF")
        enc["EncryptMetadata"] = encrypt_metadata
    enc_num = 8
    objects[enc_num] = enc
    return build_pdf(objects, 1, 6, id0, id1, enc_num)


def make_r5_r6_fixture(user_pw, owner_pw, revision):
    id0 = bytes(range(16))
    id1 = bytes(range(16, 32))
    p = -1028
    upw = user_pw.encode("utf-8")[:127]
    opw = owner_pw.encode("utf-8")[:127]
    file_key = hashlib.sha256(b"bloody-pdf-inspector-enc-fixture-key").digest()
    u_val_salt = bytes(range(8))
    u_key_salt = bytes(range(8, 16))
    o_val_salt = bytes(range(16, 24))
    o_key_salt = bytes(range(24, 32))
    u_hash = r6_hash(upw, u_val_salt, b"", revision)
    u = u_hash + u_val_salt + u_key_salt
    ue_key = r6_hash(upw, u_key_salt, b"", revision)
    ue = aes_cbc_encrypt_nopad(ue_key, b"\x00" * 16, file_key)
    o_hash = r6_hash(opw, o_val_salt, u, revision)
    o = o_hash + o_val_salt + o_key_salt
    oe_key = r6_hash(opw, o_key_salt, u, revision)
    oe = aes_cbc_encrypt_nopad(oe_key, b"\x00" * 16, file_key)
    perms_plain = bytearray(16)
    perms_bits = 0xFFFFFFFFFFFFFBFC
    perms_plain[0:8] = perms_bits.to_bytes(8, "little")
    perms_plain[8] = ord("T")
    perms_plain[9:12] = b"adb"
    perms = aes_encrypt_block(file_key, bytes(perms_plain))
    ctx = EncCtx(5, revision, 256, file_key, "AESV3", "AESV3", True)
    objects = base_objects()
    for num in list(objects):
        objects[num] = encrypt_value(objects[num], num, 0, ctx)
    enc = {
        "Filter": Name("Standard"),
        "V": 5,
        "R": revision,
        "Length": 256,
        "O": HexStr(o),
        "U": HexStr(u),
        "OE": HexStr(oe),
        "UE": HexStr(ue),
        "P": p,
        "Perms": HexStr(perms),
        "CF": {"StdCF": {"AuthEvent": Name("DocOpen"), "CFM": Name("AESV3"), "Length": 32}},
        "StmF": Name("StdCF"),
        "StrF": Name("StdCF"),
        "EncryptMetadata": True,
    }
    enc_num = 8
    objects[enc_num] = enc
    return build_pdf(objects, 1, 6, id0, id1, enc_num)


def make_plain_encrypt_text():
    id0 = bytes(range(16))
    id1 = bytes(range(16, 32))
    objects = base_objects()
    objects[5] = Stream({}, b"BT /F1 12 Tf 72 720 Td (/Encrypt 1 0 R fake) Tj ET")
    return build_pdf(objects, 1, 6, id0, id1, None)


def make_unsupported_handler():
    id0 = bytes(range(16))
    id1 = bytes(range(16, 32))
    objects = {
        1: {"Type": Name("Catalog"), "Pages": Ref(2)},
        2: {"Type": Name("Pages"), "Kids": [], "Count": 0},
        3: {
            "Filter": Name("Adobe.PubSec"),
            "V": 4,
            "R": 4,
            "Length": 128,
            "O": HexStr(bytes(32)),
            "U": HexStr(bytes(32)),
            "P": -4,
        },
    }
    return build_pdf(objects, 1, 1, id0, id1, 3)


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "fixtures/enc"
    os.makedirs(out_dir, exist_ok=True)
    fixtures = {
        "rc4_40.pdf": make_r2_r4_fixture("user", "owner", 1, 2, 40, None),
        "rc4_128.pdf": make_r2_r4_fixture("user", "owner", 2, 3, 128, None),
        "rc4_128_v4.pdf": make_r2_r4_fixture("user", "owner", 4, 4, 128, "V2"),
        "aes_128.pdf": make_r2_r4_fixture("user", "owner", 4, 4, 128, "AESV2"),
        "aes_128_identity_strings.pdf": make_r2_r4_fixture(
            "user", "owner", 4, 4, 128, "AESV2", string_identity=True),
        "aes_128_no_metadata.pdf": make_r2_r4_fixture(
            "user", "owner", 4, 4, 128, "AESV2", encrypt_metadata=False),
        "aes_128_crypt_override.pdf": make_r2_r4_fixture(
            "user", "owner", 4, 4, 128, "AESV2", crypt_override=True),
        "aes_128_indirect_length.pdf": make_r2_r4_fixture(
            "user", "owner", 4, 4, 128, "AESV2", indirect_length=True),
        "v4_cfm_none.pdf": make_r2_r4_fixture("user", "owner", 4, 4, 128, "None"),
        "v4_cfm_identity.pdf": make_r2_r4_fixture("user", "owner", 4, 4, 128, "Identity"),
        "aes_256_r5.pdf": make_r5_r6_fixture("user", "owner", 5),
        "aes_256.pdf": make_r5_r6_fixture("user", "owner", 6),
        "aes_256_long_password.pdf": make_r5_r6_fixture("a" * 140, "owner", 6),
        "empty_user_rc4.pdf": make_r2_r4_fixture("", "owner", 2, 3, 128, None),
        "empty_user_aes256.pdf": make_r5_r6_fixture("", "owner", 6),
        "plain_encrypt_text.pdf": make_plain_encrypt_text(),
        "unsupported_handler.pdf": make_unsupported_handler(),
    }
    for name, data in fixtures.items():
        path = os.path.join(out_dir, name)
        with open(path, "wb") as f:
            f.write(data)
        print("%s: %d bytes" % (path, len(data)))


if __name__ == "__main__":
    main()
