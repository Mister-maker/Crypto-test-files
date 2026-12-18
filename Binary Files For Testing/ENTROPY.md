# Entropy Analysis Test Corpus

50 data files for the SynQ Entropy Analysis module, spanning the full quality
range from a true CSPRNG down to a file of zeros. Every file has a deliberate,
documented statistical profile, and every number in the manifest was **measured
from the file it describes** — not asserted.

| | |
|---|---|
| Files | 50 |
| Total size | 309 MB |
| Size range | 1 MB – 64 MB (4 MB is the most common, matching the tool's sample view) |
| NIST SP 800-22 results | 897 individual test outcomes with p-values |
| SQ-style battery results | 400 outcomes (8 per file) |
| Ground truth | `entropy-manifest.json`, `entropy-index.csv` |

## What each card gets

**Shannon entropy.** Measured values run the whole scale: 0.0000 (all zeros),
0.0262 (sparse bits), 1.0040 (middle-square), 3.6054 (UTF-16 text), 4.0531
(hex text), 5.2109 (ASCII log), 5.6575 (base64 text), 6.9055 (mixed regions),
7.0000 (stuck bit), 7.9521 (AES-ECB), 8.0000 (CSPRNG).

**Randomness quality.** Excellent 14, Good 2, Fair 5, Poor 29.

**Crypto suitability.** Suitable 14, Unsuitable 36, each with explicit
`failure_reasons` — entropy below 7.5, NIST pass rate below 85%, chi-square over
the 293.25 critical value, or excessive compressibility.

**Tests passed (n/22).** The battery produces 22 p-values when the random
excursions test has enough cycles to run, and 14 when it doesn't — which is the
behaviour NIST specifies, not a bug. Results span 0/14 through 22/22.

**SQ Intelligence tests (n/8).** Eight descriptive checks mirroring the table in
the UI, with the same shape of output:

| Test | What it measures |
|---|---|
| SQ Distribution Trust Index | chi-square vs the 293.25 critical value at df=255 |
| SQ Compressibility Risk Score | deflate ratio |
| SQ Geometric Uniformity Score | Monte-Carlo pi estimate |
| SQ Serial Independence Score | lag-1 serial correlation |
| SQ Bit Balance Index | ones/zeros ratio |
| SQ Symbol Coverage Score | share of the 256 byte values seen |
| SQ Min-Entropy Margin | min-entropy (most-common-value estimate) |
| SQ Run-Length Plausibility | longest run of ones vs expectation |

`29-base64-text.bin` reproduces the example in your screenshot: entropy 5.66,
Monte-Carlo pi exactly 4.000000, compression ratio in the thousandths, 0/8 on
the SQ battery.

## The files that are worth testing against

Most of the corpus is straightforward. These are the ones that separate a real
analyser from one that reads a single statistic:

| File | Entropy | NIST | Why it matters |
|---|---|---|---|
| `39-sequential-bytes.bin` | 8.0000 | 8/22 | `00..FF` repeated. **Perfectly uniform histogram, zero randomness.** Chi-square passes outright. Anything relying on distribution alone will call this excellent |
| `42-duplicated-halves.bin` | 7.9999 | 14/14 | Strong random data whose second half repeats the first. Passes everything, because no test in either battery looks for repetition at that scale |
| `13-prng-lcg-java48.bin` | 8.0000 | 22/22 | `java.util.Random`. A perfect score from a generator predictable from two outputs |
| `19-prng-rc4-keystream.bin` | 8.0000 | 22/22 | RC4's biases need far more than 4 MB to surface |
| `15-prng-mersenne-twister.bin` | 8.0000 | 22/22 | MT19937 — predictable from 624 outputs, statistically flawless |
| `22-biased-bits-52-48.bin` | 7.9907 | 2/14 | A 52/48 bias is invisible in the entropy figure and obvious to monobit |
| `43-gzip-compressed-corpus.bin` | 7.9979 | 2/14 | Compressed data is not random data |
| `47-aes-ecb-repeated-blocks.bin` | 7.9521 | 10/22 | Only 256 distinct 16-byte ciphertext blocks in 4 MB |
| `11-whitened-xor-folded.bin` | 7.0000 | 2/14 | A whitening step that makes things worse: the fold pins bit 3 high |
| `50-large-mixed-64mb.bin` | 6.9055 | 22/22 | Five regions with the CSPRNG first. **Sample only the head and you get 22/22; the whole file is 6.9 and Poor** |

The last one is the sharpest: it tells you directly whether your analyser reads
the whole file or just a prefix.

## Categories

cryptographic 5 · quantum-source 2 · conditioned 3 · weak-prng 9 · biased 4 ·
raw-hardware 2 · hardware-fault 2 · structured-text 8 · degenerate 7 ·
compressed 1 · media 3 · mixed 1 · large-scale 3

## Files

```
entropy/
  01..50-*.bin            the corpus
  entropy-manifest.json   full ground truth: every metric, every p-value
  entropy-index.csv       one row per file for quick triage
  gen/                    the generator
    sources.py            the 40+ entropy sources
    metrics.py            ent-style statistics + NIST SP 800-22 battery
    build.py              corpus definition and manifest writer
```

## Rebuilding

```bash
python3 gen/build.py
```

Needs `numpy`; `cryptography` is used for the AES and ChaCha20 sources and the
generator falls back to `os.urandom` without it. A full rebuild takes about four
minutes, most of it spent measuring rather than generating.

## How the metrics were computed

`metrics.py` implements the NIST SP 800-22 battery directly — monobit, block
frequency, runs, longest run of ones, binary matrix rank, DFT, non-overlapping
template, Maurer's universal, linear complexity via Berlekamp-Massey, serial,
approximate entropy, cumulative sums both directions, and random excursions for
all eight states — with p-values from an incomplete-gamma implementation rather
than a lookup table. The descriptive statistics follow the classic `ent` tool:
Shannon entropy, min-entropy, chi-square, arithmetic mean, Monte-Carlo pi and
serial correlation.

Two limits worth knowing. The battery runs on the first 8 Mbit of each file
(16 Mbit for random excursions), which is why `50-large-mixed-64mb.bin` scores
22/22 despite its later regions — that file exists precisely to expose
prefix-only analysis, including in this generator. And linear complexity is
capped at 220 blocks for runtime.

A sanity check: `os.urandom` scores 22/22 and 8/8, and a file of zeros scores
0/14 and 0/8.
