"""Entropy source generators, each with a known and intended statistical profile."""
import hashlib, hmac, json, math, os, random, struct, zlib

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    HAVE_CRYPTO = True
except Exception:
    HAVE_CRYPTO = False


# ------------------------------------------------ cryptographic quality ---
def os_urandom(n, **kw):
    return os.urandom(n)


def aes_ctr_keystream(n, **kw):
    if not HAVE_CRYPTO:
        return os.urandom(n)
    c = Cipher(algorithms.AES(os.urandom(32)), modes.CTR(os.urandom(16)))
    e = c.encryptor()
    return e.update(b"\x00" * n) + e.finalize()


def chacha20_keystream(n, **kw):
    if not HAVE_CRYPTO:
        return os.urandom(n)
    c = Cipher(algorithms.ChaCha20(os.urandom(32), os.urandom(16)), None)
    e = c.encryptor()
    return e.update(b"\x00" * n)


def hmac_drbg(n, **kw):
    key, v = b"\x00" * 32, b"\x01" * 32
    seed = os.urandom(48)
    key = hmac.new(key, v + b"\x00" + seed, hashlib.sha256).digest()
    v = hmac.new(key, v, hashlib.sha256).digest()
    out = bytearray()
    while len(out) < n:
        v = hmac.new(key, v, hashlib.sha256).digest()
        out += v
    return bytes(out[:n])


def hash_drbg_sha512(n, **kw):
    v = os.urandom(111)
    out = bytearray()
    ctr = 0
    while len(out) < n:
        out += hashlib.sha512(v + struct.pack(">Q", ctr)).digest()
        ctr += 1
    return bytes(out[:n])


def ctr_drbg_aes(n, **kw):
    if not HAVE_CRYPTO:
        return hmac_drbg(n)
    key, ctr = os.urandom(32), 0
    out = bytearray()
    while len(out) < n:
        c = Cipher(algorithms.AES(key), modes.ECB())
        e = c.encryptor()
        block = b"".join(struct.pack(">QQ", 0, ctr + i) for i in range(4096))
        out += e.update(block) + e.finalize()
        ctr += 4096
    return bytes(out[:n])


def von_neumann_whitened(n, p=0.63, **kw):
    """Biased bit source run through a von Neumann extractor."""
    rnd = random.Random(1234)
    out = bytearray()
    acc = bits = 0
    while len(out) < n:
        chunk = [1 if rnd.random() < p else 0 for _ in range(16384)]
        for i in range(0, len(chunk) - 1, 2):
            a, b = chunk[i], chunk[i + 1]
            if a != b:
                acc = (acc << 1) | a
                bits += 1
                if bits == 8:
                    out.append(acc)
                    acc = bits = 0
    return bytes(out[:n])


def xor_folded(n, **kw):
    """Two correlated raw streams XOR-folded together."""
    rnd = random.Random(99)
    a = bytearray(rnd.getrandbits(8) & 0xF7 for _ in range(n))
    b = bytearray(rnd.getrandbits(8) | 0x08 for _ in range(n))
    return bytes(x ^ y for x, y in zip(a, b))


def sha256_conditioned(n, **kw):
    """Low-rate biased entropy compressed 4:1 through SHA-256."""
    rnd = random.Random(7)
    out = bytearray()
    while len(out) < n:
        raw = bytes(rnd.choice([0, 1, 1, 3, 7, 15, 31]) for _ in range(128))
        out += hashlib.sha256(raw).digest()
    return bytes(out[:n])


# -------------------------------------------------------- weak PRNGs -----
def lcg_glibc(n, **kw):
    """glibc TYPE_0 style LCG, whole 31-bit state exposed."""
    s = 12345
    out = bytearray()
    while len(out) < n:
        s = (1103515245 * s + 12345) & 0x7FFFFFFF
        out += struct.pack("<I", s)
    return bytes(out[:n])


def lcg_java48(n, **kw):
    s = (0x5DEECE66D ^ 42) & ((1 << 48) - 1)
    out = bytearray()
    while len(out) < n:
        s = (0x5DEECE66D * s + 0xB) & ((1 << 48) - 1)
        out += struct.pack("<I", s >> 16)
    return bytes(out[:n])


def lcg_low_bits(n, **kw):
    """Classic mistake: taking the low byte of an LCG."""
    s = 7
    out = bytearray()
    while len(out) < n:
        s = (1103515245 * s + 12345) & 0xFFFFFFFF
        out.append(s & 0xFF)
    return bytes(out[:n])


def mersenne_twister(n, **kw):
    rnd = random.Random(20260919)
    return rnd.randbytes(n)


def xorshift32(n, **kw):
    s = 2463534242
    out = bytearray()
    while len(out) < n:
        s ^= (s << 13) & 0xFFFFFFFF
        s ^= s >> 17
        s ^= (s << 5) & 0xFFFFFFFF
        out += struct.pack("<I", s)
    return bytes(out[:n])


def middle_square(n, **kw):
    s = 675248
    out = bytearray()
    while len(out) < n:
        sq = s * s
        s = (sq // 1000) % 1000000
        if s == 0:
            s = 675248
        out += struct.pack("<I", s)[:2]
    return bytes(out[:n])


def lfsr16(n, **kw):
    s = 0xACE1
    out = bytearray()
    while len(out) < n:
        byte = 0
        for _ in range(8):
            bit = ((s >> 0) ^ (s >> 2) ^ (s >> 3) ^ (s >> 5)) & 1
            s = (s >> 1) | (bit << 15)
            byte = (byte << 1) | bit
        out.append(byte)
    return bytes(out[:n])


def rc4_keystream(n, **kw):
    key = b"synq-entropy-fixture-key"
    S = list(range(256))
    j = 0
    for i in range(256):
        j = (j + S[i] + key[i % len(key)]) % 256
        S[i], S[j] = S[j], S[i]
    out = bytearray()
    i = j = 0
    while len(out) < n:
        i = (i + 1) % 256
        j = (j + S[i]) % 256
        S[i], S[j] = S[j], S[i]
        out.append(S[(S[i] + S[j]) % 256])
    return bytes(out[:n])


def seed_reuse(n, block=65536, **kw):
    """A CSPRNG re-seeded with the same seed every 64 KiB."""
    out = bytearray()
    while len(out) < n:
        rnd = random.Random(0xC0FFEE)
        out += rnd.randbytes(block)
    return bytes(out[:n])


# ------------------------------------------------ biased / raw hardware --
def biased_bits(n, p=0.60, seed=5, **kw):
    rnd = random.Random(seed)
    out = bytearray()
    for _ in range(n):
        v = 0
        for _ in range(8):
            v = (v << 1) | (1 if rnd.random() < p else 0)
        out.append(v)
    return bytes(out)


def ring_oscillator_raw(n, **kw):
    """Serially correlated jitter samples: each bit sticks to the previous one."""
    rnd = random.Random(31337)
    out = bytearray()
    prev = 0
    for _ in range(n):
        v = 0
        for _ in range(8):
            bit = prev if rnd.random() < 0.72 else 1 - prev
            v = (v << 1) | bit
            prev = bit
        out.append(v)
    return bytes(out)


def adc_lsb_noise(n, **kw):
    """3 noisy LSBs riding on a slow deterministic ramp in the upper bits."""
    rnd = random.Random(808)
    out = bytearray()
    for i in range(n):
        ramp = (int(120 + 100 * math.sin(i / 5000.0)) << 3) & 0xF8
        out.append(ramp | rnd.getrandbits(3))
    return bytes(out)


def markov_correlated(n, **kw):
    rnd = random.Random(4242)
    out = bytearray()
    prev = 0
    for _ in range(n):
        if rnd.random() < 0.55:
            prev = (prev + rnd.choice([-2, -1, 1, 2])) & 0xFF
        else:
            prev = rnd.getrandbits(8)
        out.append(prev)
    return bytes(out)


def stuck_bit(n, mask=0xF7, **kw):
    return bytes(b & mask for b in os.urandom(n))


def truncated_nibble(n, **kw):
    """Only the low nibble carries entropy; the high nibble is constant."""
    return bytes(0xA0 | (b & 0x0F) for b in os.urandom(n))


def skewed_minentropy(n, dominant=0x41, share=0.30, **kw):
    rnd = random.Random(616)
    out = bytearray()
    for _ in range(n):
        out.append(dominant if rnd.random() < share else rnd.getrandbits(8))
    return bytes(out)


# ----------------------------------------------------- structured text ---
_WORDS = ("alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo "
          "lima mike november oscar papa quebec romeo sierra tango uniform "
          "victor whiskey xray yankee zulu").split()


def _text(n, seed=1):
    rnd = random.Random(seed)
    parts = []
    total = 0
    while total < n:
        line = (f"2026-09-19T{rnd.randrange(24):02d}:{rnd.randrange(60):02d}:"
                f"{rnd.randrange(60):02d}Z level={rnd.choice(['INFO','WARN','ERROR','DEBUG'])} "
                f"svc={rnd.choice(_WORDS)} msg=\"{' '.join(rnd.choices(_WORDS, k=8))}\" "
                f"dur={rnd.randrange(1,9999)}ms\n")
        parts.append(line)
        total += len(line)
    return "".join(parts)[:n].encode()


def base64_text(n, **kw):
    import base64
    raw = _text(n, seed=11)
    return base64.b64encode(raw)[:n]


def ascii_log(n, **kw):
    return _text(n, seed=12)


def json_dump(n, **kw):
    rnd = random.Random(13)
    out = bytearray()
    while len(out) < n:
        rec = {"ts": 1789000000 + rnd.randrange(10 ** 6),
               "device": f"dev-{rnd.randrange(10**6):06d}",
               "metric": rnd.choice(_WORDS),
               "value": round(rnd.uniform(-100, 100), 3),
               "unit": rnd.choice(["C", "bar", "rpm", "kWh"]),
               "ok": rnd.choice([True, False])}
        out += (json.dumps(rec) + "\n").encode()
    return bytes(out[:n])


def hex_dump(n, **kw):
    rnd = random.Random(14)
    out = bytearray()
    while len(out) < n:
        out += (bytes(rnd.getrandbits(8) for _ in range(32)).hex() + "\n").encode()
    return bytes(out[:n])


def csv_numeric(n, **kw):
    rnd = random.Random(15)
    out = bytearray(b"timestamp,sensor,value,quality\n")
    while len(out) < n:
        out += (f"{1789000000 + rnd.randrange(10**6)},"
                f"S{rnd.randrange(1, 400):03d},"
                f"{rnd.uniform(-50, 250):.4f},"
                f"{rnd.choice(['Good', 'Bad', 'Uncertain'])}\n").encode()
    return bytes(out[:n])


def utf16_text(n, **kw):
    return _text(n // 2 + 2, seed=16).decode(errors="ignore").encode("utf-16-le")[:n]


def xml_config(n, **kw):
    rnd = random.Random(17)
    out = bytearray(b'<?xml version="1.0" encoding="UTF-8"?>\n<config>\n')
    while len(out) < n:
        out += (f'  <entry key="{rnd.choice(_WORDS)}.{rnd.randrange(999)}" '
                f'value="{rnd.choice(_WORDS)}" enabled="{rnd.choice(["true","false"])}"/>\n'
                ).encode()
    return bytes(out[:n])


# ---------------------------------------------------------- degenerate ---
def all_zeros(n, **kw):
    return b"\x00" * n


def all_ones(n, **kw):
    return b"\xff" * n


def counter32(n, **kw):
    cnt = (n // 4) + 1
    return b"".join(struct.pack("<I", i) for i in range(cnt))[:n]


def sequential_bytes(n, **kw):
    """Perfectly uniform byte histogram, zero randomness: chi-square passes,
    every structural test fails."""
    return (bytes(range(256)) * ((n // 256) + 1))[:n]


def repeating_pattern(n, period=256, **kw):
    pat = os.urandom(period)
    return (pat * ((n // period) + 1))[:n]


def sparse_single_bit(n, **kw):
    rnd = random.Random(21)
    out = bytearray(n)
    for _ in range(n // 512):
        out[rnd.randrange(n)] = 1 << rnd.randrange(8)
    return bytes(out)


def duplicated_halves(n, **kw):
    half = os.urandom(n // 2)
    return (half + half)[:n]


# ------------------------------------------------------ media / packed ---
def gzip_corpus(n, **kw):
    out = bytearray()
    while len(out) < n:
        out += zlib.compress(_text(200_000, seed=len(out) % 97), 9)
    return bytes(out[:n])


def jpeg_like(n, **kw):
    rnd = random.Random(23)
    body = bytearray(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    while len(body) < n - 2:
        run = rnd.randrange(8, 64)
        body += bytes(rnd.getrandbits(8) for _ in range(run))
        if rnd.random() < 0.05:
            body += b"\xff\x00"
    return bytes(body[:n - 2]) + b"\xff\xd9"


def pcm_sine(n, **kw):
    out = bytearray()
    for i in range(n // 2):
        v = int(20000 * math.sin(i / 40.0) + 3000 * math.sin(i / 7.3))
        out += struct.pack("<h", max(-32768, min(32767, v)))
    return bytes(out[:n])


def bitmap_gradient(n, **kw):
    rnd = random.Random(24)
    out = bytearray()
    w = 1024
    for i in range(n):
        x, y = i % w, i // w
        out.append(((x * 3 + y * 5) // 8 + rnd.randrange(4)) & 0xFF)
    return bytes(out)


def aes_ecb_repeats(n, **kw):
    """ECB over a repeating plaintext: high entropy, but duplicated blocks."""
    if not HAVE_CRYPTO:
        return repeating_pattern(n, 16)
    c = Cipher(algorithms.AES(os.urandom(32)), modes.ECB())
    e = c.encryptor()
    # 256 distinct plaintext blocks cycled to fill the file: the byte histogram
    # stays uniform, but only 256 distinct 16-byte ciphertext blocks ever appear
    cycle = b"".join(struct.pack("16s", f"SYNQ-BLOCK-{i:04d}".encode())
                     for i in range(256))
    reps = (n // len(cycle)) + 1
    return e.update(cycle * reps)[:n]
