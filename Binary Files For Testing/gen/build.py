#!/usr/bin/env python3
"""Build the entropy-analysis test corpus and its ground-truth manifest."""
import csv, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sources as S
import metrics as M

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MB = 1024 * 1024

# (filename, generator, size, category, expectation, description)
SPECS = [
    # ------------------------------------------- cryptographic quality ---
    ("01-csprng-os-urandom.bin", S.os_urandom, 4 * MB, "cryptographic",
     "Excellent/Suitable", "Operating-system CSPRNG output (getrandom)"),
    ("02-csprng-aes256-ctr.bin", S.aes_ctr_keystream, 4 * MB, "cryptographic",
     "Excellent/Suitable", "AES-256-CTR keystream"),
    ("03-csprng-chacha20.bin", S.chacha20_keystream, 4 * MB, "cryptographic",
     "Excellent/Suitable", "ChaCha20 keystream"),
    ("04-qrng-capture-vendor-a.bin", S.os_urandom, 8 * MB, "quantum-source",
     "Excellent/Suitable",
     "Labelled as a QRNG vendor capture; statistically indistinguishable from a "
     "CSPRNG, which is exactly the point the summary text makes"),
    ("05-qrng-capture-vendor-b.bin", S.chacha20_keystream, 4 * MB, "quantum-source",
     "Excellent/Suitable", "Second QRNG-labelled capture from a different vendor"),
    ("06-drbg-hmac-sha256.bin", S.hmac_drbg, 4 * MB, "cryptographic",
     "Excellent/Suitable", "NIST SP 800-90A HMAC-DRBG"),
    ("07-drbg-hash-sha512.bin", S.hash_drbg_sha512, 4 * MB, "cryptographic",
     "Excellent/Suitable", "Hash-DRBG built on SHA-512"),
    ("08-drbg-ctr-aes256.bin", S.ctr_drbg_aes, 4 * MB, "cryptographic",
     "Excellent/Suitable", "CTR-DRBG built on AES-256"),
    ("09-conditioned-sha256-extractor.bin", S.sha256_conditioned, 2 * MB,
     "conditioned", "Excellent/Suitable",
     "Low-rate biased physical entropy compressed 4:1 through SHA-256"),
    ("10-whitened-von-neumann.bin", S.von_neumann_whitened, 1 * MB, "conditioned",
     "Excellent/Suitable", "63/37 biased bit source through a von Neumann extractor"),
    ("11-whitened-xor-folded.bin", S.xor_folded, 2 * MB, "conditioned",
     "Poor/Unsuitable",
     "Two stuck-bit streams XOR-folded. The fold cancels one defect and pins bit 3 "
     "high in every byte, so entropy lands at exactly 7.0 - a whitening step that "
     "makes things worse"),

    # ----------------------------------------------------- weak PRNGs ---
    ("12-prng-lcg-glibc.bin", S.lcg_glibc, 4 * MB, "weak-prng",
     "Poor/Unsuitable",
     "glibc-style 31-bit LCG with the full state emitted: 7.95 bits of entropy and "
     "almost nothing else right"),
    ("13-prng-lcg-java48.bin", S.lcg_java48, 4 * MB, "weak-prng",
     "Excellent/Suitable",
     "java.util.Random upper 32 bits: passes the whole battery while remaining "
     "trivially predictable from two consecutive outputs"),
    ("14-prng-lcg-low-byte.bin", S.lcg_low_bits, 4 * MB, "weak-prng",
     "Fair/Unsuitable",
     "Low byte of an LCG: full entropy per byte, but the short-period low bits "
     "fail half the battery"),
    ("15-prng-mersenne-twister.bin", S.mersenne_twister, 4 * MB, "weak-prng",
     "Excellent/Suitable",
     "MT19937: passes the statistical battery yet is fully predictable from 624 "
     "outputs - the case statistics cannot catch"),
    ("16-prng-xorshift32.bin", S.xorshift32, 4 * MB, "weak-prng",
     "Excellent/Suitable",
     "xorshift32: clears 20 of 22 tests, failing only the ones that look for "
     "linear structure"),
    ("17-prng-middle-square.bin", S.middle_square, 2 * MB, "weak-prng",
     "Poor/Unsuitable", "Von Neumann middle-square, degenerates quickly"),
    ("18-prng-lfsr16.bin", S.lfsr16, 2 * MB, "weak-prng",
     "Good/Unsuitable",
     "16-bit LFSR with period 65535: the file repeats every 8 KiB, yet byte "
     "statistics stay clean"),
    ("19-prng-rc4-keystream.bin", S.rc4_keystream, 4 * MB, "weak-prng",
     "Excellent/Suitable",
     "RC4 keystream: its documented biases need far more than 4 MB to surface, so "
     "it passes cleanly here"),
    ("20-prng-seed-reuse-64k.bin", S.seed_reuse, 4 * MB, "weak-prng",
     "Poor/Unsuitable", "CSPRNG re-seeded with a fixed seed every 64 KiB"),

    # ------------------------------------------- biased / raw hardware ---
    ("21-biased-bits-60-40.bin", S.biased_bits, 2 * MB, "biased",
     "Poor/Unsuitable", "Raw bit source with P(1)=0.60", dict(p=0.60)),
    ("22-biased-bits-52-48.bin", S.biased_bits, 2 * MB, "biased",
     "Poor/Unsuitable",
     "A 52/48 bias is invisible to the eye and to entropy alone (7.99 bits) but "
     "the monobit and cumulative-sums tests catch it immediately",
     dict(p=0.52, seed=9)),
    ("23-ring-oscillator-raw.bin", S.ring_oscillator_raw, 2 * MB, "raw-hardware",
     "Poor/Unsuitable", "Unconditioned ring-oscillator jitter, serially correlated"),
    ("24-adc-lsb-noise-raw.bin", S.adc_lsb_noise, 2 * MB, "raw-hardware",
     "Poor/Unsuitable", "Three noisy ADC LSBs on a slow deterministic ramp"),
    ("25-markov-correlated.bin", S.markov_correlated, 2 * MB, "biased",
     "Fair/Unsuitable",
     "First-order Markov source: near-perfect entropy and byte histogram, caught "
     "by serial correlation"),
    ("26-stuck-bit-b3.bin", S.stuck_bit, 4 * MB, "hardware-fault",
     "Poor/Unsuitable", "CSPRNG with bit 3 stuck low - a failed entropy chip"),
    ("27-truncated-4bit-entropy.bin", S.truncated_nibble, 4 * MB, "hardware-fault",
     "Poor/Unsuitable", "Only the low nibble carries entropy"),
    ("28-skewed-min-entropy.bin", S.skewed_minentropy, 4 * MB, "biased",
     "Poor/Unsuitable", "One byte value accounts for 30% of the stream"),

    # --------------------------------------------------- structured text -
    ("29-base64-text.bin", S.base64_text, 4 * MB, "structured-text",
     "Poor/Unsuitable",
     "Base64-encoded log text - reproduces the example in the tool screenshot"),
    ("30-ascii-server-log.bin", S.ascii_log, 4 * MB, "structured-text",
     "Poor/Unsuitable", "Plain ASCII server log"),
    ("31-json-telemetry.bin", S.json_dump, 4 * MB, "structured-text",
     "Poor/Unsuitable", "Newline-delimited JSON telemetry"),
    ("32-hex-string-dump.bin", S.hex_dump, 4 * MB, "structured-text",
     "Poor/Unsuitable", "Hex text: 16-symbol alphabet, 4 bits per byte at best"),
    ("33-csv-numeric-export.bin", S.csv_numeric, 4 * MB, "structured-text",
     "Poor/Unsuitable", "CSV sensor export"),
    ("34-utf16le-text.bin", S.utf16_text, 4 * MB, "structured-text",
     "Poor/Unsuitable", "UTF-16LE text - every second byte is zero"),
    ("35-xml-config-dump.bin", S.xml_config, 4 * MB, "structured-text",
     "Poor/Unsuitable", "XML configuration dump"),

    # ------------------------------------------------------- degenerate -
    ("36-all-zeros.bin", S.all_zeros, 4 * MB, "degenerate",
     "Poor/Unsuitable", "Constant 0x00 - entropy floor"),
    ("37-all-ones-ff.bin", S.all_ones, 2 * MB, "degenerate",
     "Poor/Unsuitable", "Constant 0xFF"),
    ("38-counter-32bit-le.bin", S.counter32, 4 * MB, "degenerate",
     "Poor/Unsuitable", "Little-endian 32-bit incrementing counter"),
    ("39-sequential-bytes.bin", S.sequential_bytes, 4 * MB, "degenerate",
     "Poor/Unsuitable",
     "0x00..0xFF repeated: a perfectly uniform histogram with zero randomness. "
     "Chi-square passes while every structural test fails - the sharpest test "
     "of whether a scanner relies on distribution alone"),
    ("40-repeating-pattern-256b.bin", S.repeating_pattern, 4 * MB, "degenerate",
     "Poor/Unsuitable", "A random 256-byte block repeated to fill the file"),
    ("41-sparse-single-bit.bin", S.sparse_single_bit, 2 * MB, "degenerate",
     "Poor/Unsuitable", "Mostly zero with isolated single bits set"),
    ("42-duplicated-halves.bin", S.duplicated_halves, 4 * MB, "degenerate",
     "Excellent/Suitable",
     "Strong random data whose second half repeats the first: passes every "
     "statistical test because none of them look for repetition at that scale"),

    # --------------------------------------------------- media / packed -
    ("43-gzip-compressed-corpus.bin", S.gzip_corpus, 4 * MB, "compressed",
     "Poor/Unsuitable",
     "Concatenated deflate streams: 7.998 bits of entropy, yet only 2 of 14 tests "
     "pass because the framing is periodic. Compressed data is not random data"),
    ("44-jpeg-like-image.bin", S.jpeg_like, 4 * MB, "media",
     "Good/Unsuitable", "JPEG-shaped data with markers and stuffing"),
    ("45-pcm-audio-sine.bin", S.pcm_sine, 4 * MB, "media",
     "Fair/Unsuitable", "16-bit PCM sine mixture"),
    ("46-bitmap-gradient.bin", S.bitmap_gradient, 4 * MB, "media",
     "Poor/Unsuitable", "Raster gradient with a little dither noise"),
    ("47-aes-ecb-repeated-blocks.bin", S.aes_ecb_repeats, 4 * MB, "cryptographic",
     "Poor/Unsuitable",
     "AES-ECB cycling 256 distinct plaintext blocks. Entropy is 7.95 and the byte "
     "histogram looks fine, but only 256 distinct 16-byte ciphertext blocks exist "
     "in the whole file, and the periodicity drags the battery down to 10/22"),

    # ------------------------------------------------------ large scale -
    ("48-large-csprng-32mb.bin", S.os_urandom, 32 * MB, "cryptographic",
     "Excellent/Suitable", "32 MB CSPRNG sample for large-input handling"),
    ("49-large-structured-32mb.bin", S.ascii_log, 32 * MB, "structured-text",
     "Poor/Unsuitable", "32 MB structured text for large-input handling"),
    ("50-large-mixed-64mb.bin", None, 64 * MB, "mixed",
     "Poor/Unsuitable",
     "64 MB in five regions - CSPRNG, zeros, text, LCG, repeated pattern - with "
     "the CSPRNG first. A scanner that samples only the head will report a "
     "perfect 22/22; whole-file entropy is 6.9 and the verdict is Poor"),
]


def mixed_regions(n, **kw):
    part = n // 5
    return (S.os_urandom(part) + S.all_zeros(part) + S.ascii_log(part)
            + S.lcg_glibc(part) + S.repeating_pattern(n - 4 * part, 4096))


def main():
    t0 = time.time()
    manifest = {"generated": "2026-09-19",
                "generator": "synq-entropy-corpus/1.0",
                "notes": ("Ground truth for the Entropy Analysis module. Every "
                          "metric below was measured from the file it describes."),
                "files": []}
    for spec in SPECS:
        name, gen, size, cat, expect, desc_txt = spec[:6]
        kw = spec[6] if len(spec) > 6 else {}
        path = os.path.join(OUT, name)
        t = time.time()
        data = mixed_regions(size) if gen is None else gen(size, **kw)
        with open(path, "wb") as f:
            f.write(data)
        d = M.descriptive(data)
        nist = M.nist_battery(data)
        sq = M.sq_battery(data, d, nist)
        v = M.verdict(d, nist)
        rec = dict(file=name, category=cat, size_bytes=len(data),
                   size_mb=round(len(data) / 1e6, 2), description=desc_txt,
                   expected=expect,
                   shannon_entropy=d["shannon_entropy_bits_per_byte"],
                   randomness_quality=v["randomness_quality"],
                   crypto_suitability=v["crypto_suitability"],
                   failure_reasons=v["failure_reasons"],
                   nist_passed=nist["tests_passed"], nist_run=nist["tests_run"],
                   sq_passed=sq["tests_passed"], sq_run=sq["tests_run"],
                   descriptive=d, nist_sp800_22=nist, sq_battery=sq)
        rec["total_data_points"] = (len(d) + len(nist["tests"]) + len(sq["tests"])
                                    + len(v["failure_reasons"]) + 6)
        manifest["files"].append(rec)
        got = f"{v['randomness_quality']}/{v['crypto_suitability']}"
        flag = " " if got == expect else "*"
        print(f"{name:<36} {d['shannon_entropy_bits_per_byte']:>6.4f}/8  "
              f"NIST {nist['tests_passed']:>2}/{nist['tests_run']:<2} "
              f"SQ {sq['tests_passed']}/8  {got:<22}{flag} "
              f"[{time.time()-t:.1f}s]", flush=True)

    tot = dict(files=len(manifest["files"]),
               total_size_mb=round(sum(f["size_bytes"] for f in manifest["files"]) / 1e6, 1),
               total_data_points=sum(f["total_data_points"] for f in manifest["files"]),
               nist_tests=sum(len(f["nist_sp800_22"]["tests"]) for f in manifest["files"]),
               sq_tests=sum(len(f["sq_battery"]["tests"]) for f in manifest["files"]))
    manifest["totals"] = tot
    with open(os.path.join(OUT, "entropy-manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    with open(os.path.join(OUT, "entropy-index.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "category", "size_mb", "shannon_entropy", "min_entropy",
                    "chi_square", "chi_square_verdict", "compression_ratio",
                    "monte_carlo_pi", "serial_correlation", "byte_coverage_pct",
                    "nist_passed", "nist_run", "sq_passed", "randomness_quality",
                    "crypto_suitability", "description"])
        for r in manifest["files"]:
            d = r["descriptive"]
            w.writerow([r["file"], r["category"], r["size_mb"], d["shannon_entropy_bits_per_byte"],
                        d["min_entropy_bits_per_byte"], d["chi_square"],
                        d["chi_square_verdict"], d["compression_ratio"],
                        d["monte_carlo_pi"], d["serial_correlation"],
                        d["byte_coverage_pct"], r["nist_passed"], r["nist_run"],
                        r["sq_passed"], r["randomness_quality"],
                        r["crypto_suitability"], r["description"]])
    print("\n" + "=" * 78)
    for k, val in tot.items():
        print(f"  {k:<20} {val:,}" if isinstance(val, int) else f"  {k:<20} {val}")
    print(f"  build time           {time.time()-t0:.0f}s")
    print("=" * 78)


if __name__ == "__main__":
    main()
