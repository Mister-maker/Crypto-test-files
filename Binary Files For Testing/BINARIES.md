# Binary Scan Test Corpus

50 synthetic binaries for the SynQ Binary Scan module, built to exercise every
tab and every summary card in the scan view. All three supported formats are
covered — ELF, PE (`.exe` `.dll` `.sys`) and Mach-O — plus Mach-O universal
binaries. Nothing here is real software; every symbol, certificate, key and
secret is fabricated.

| | |
|---|---|
| Binaries | 50 |
| Total size | 343 MB |
| Largest file | 88.53 MB (under the 100 MB upload limit) |
| Crypto functions | 2,165 across 155 distinct algorithms |
| Security findings | 1,086 across 26 CWEs |
| Embedded objects | 381 across 15 object types |
| Strings of interest | 13,677 |
| Embedded secrets | 247 across 15 secret types |
| Ground truth | `binaries-manifest.json`, `binaries-index.csv` |

## Coverage of each tab

**Binary card (format / architecture).** ELF 26, PE32+ 9, PE32 4, Mach-O 9,
Mach-O universal 2. Architectures: x86-64, x86, ARM, AArch64, arm64, arm64e,
MIPS, RISC-V, PPC64, SPARC. Kinds: executables, shared objects, relocatable
objects, DLLs, kernel drivers (`.sys`), dylibs, kexts, bundles, and 2- and
3-slice universal binaries.

**Crypto functions tab.** 2,165 symbols carrying algorithm, type, quantum
status, origin and address. Origin splits 1,212 imported vs 953 internal, so the
ORIGIN column has both values to render. Types: signature 470, cipher 270,
key-management 266, hash 265, KEM 177, key-exchange 120, RNG 95, TLS 93, KDF 91,
MAC 70, certificate 66, AEAD 63, password-hash 55, encoding 33, PKI 31. Drawn
from 22 libraries — OpenSSL, libgcrypt, mbedTLS, wolfSSL, NSS, libsodium,
CommonCrypto, Windows CNG/CryptoAPI/Schannel, liboqs, PQClean, pqcrystals,
XMSS-reference, hash-sigs, PKCS#11, TPM2 and application-internal code.

**Quantum readiness card.** Four states are represented so the card is
exercised end to end:

- `quantum-ready` (4 binaries) — pure PQC, e.g. `12-libpqc.so.1`,
  `25-pqc-provider.x64.dll`, `39-libpqc.1.dylib`, `50-firmware-signer`
- `partially-ready` (32) — PQC or hybrid alongside classical
- `quantum-vulnerable` (10) — classical only
- `not-measured` (4) — no cryptographic component at all, matching the
  "No executable component was available for crypto posture analysis" state

Status spread across all symbols: quantum-vulnerable 961, grover-reduced 546,
quantum-safe 402, not-applicable 167, hybrid 89. PQC families present: ML-KEM
512/768/1024, ML-DSA 44/65/87, SLH-DSA (SHA2 and SHAKE), Falcon 512/1024, HQC,
BIKE, FrodoKEM, Classic McEliece, XMSS, XMSS^MT, LMS/HSS. Hybrids: X25519MLKEM768,
SecP256r1MLKEM768, SecP384r1MLKEM1024, composite MLDSA+ECDSA signatures,
`mlkem768x25519-sha256` and `sntrup761x25519-sha512` SSH exchanges, and RFC 9370
IKEv2 additional key exchange.

**Security findings tab.** 1,086 findings in nine categories:

| Category | Count |
|---|---|
| unsafe-function (strcpy, gets, system, CreateRemoteThread, …) | 313 |
| embedded-secret | 247 |
| broken-or-risky-algorithm (MD5, SHA-1, RC4, DES, 3DES, IDEA, …) | 245 |
| hardening (no NX/PIE/RELRO/canary/ASLR/DEP/CFG, RWX, unsigned) | 142 |
| weak-random | 35 |
| certificate-problem | 35 |
| embedded-private-key | 33 |
| hardcoded-key | 19 |
| obsolete-protocol (SSLv3, TLS 1.0) | 17 |

Severity spread: CRITICAL 302, HIGH 444, MEDIUM 170, LOW 170. Hardening is
encoded in the real header bits — `PT_GNU_STACK` execute flag, `PT_GNU_RELRO`
presence, `DF_BIND_NOW`, PE `DllCharacteristics` (DYNAMIC_BASE, NX_COMPAT,
GUARD_CF, FORCE_INTEGRITY), Mach-O `MH_PIE` and `LC_CODE_SIGNATURE` — so a
scanner reading the headers reaches the same conclusion the manifest states.

**Embedded objects tab.** 381 objects: real DER X.509 certificates (valid,
expired, RSA-1024/SHA-1, MD5-signed, self-signed, 10-year validity, code-signing,
client-auth), certificate chains, PEM CA bundles, post-quantum certificates with
genuine ML-DSA/SLH-DSA/LMS/XMSS SPKI OIDs, 20 kinds of PEM block including
`ML-DSA-65 PRIVATE KEY` and `LMS PRIVATE KEY`, PKCS#7/CMS signatures, ZIP and
TAR archives, gzip streams, PNG and JPEG images, SQLite databases, nested ELF
executables, JSON configs and base64 blobs. PE binaries that are marked signed
carry an Authenticode-shaped certificate table in the security data directory.

**Strings tab.** 13,677 planted strings: URLs, file and registry paths, IP
addresses, compiler and library version banners, cipher suite and TLS group
names, HTTP headers, SQL and connection strings, error messages about
certificate validation, and 247 credential-shaped strings (AWS keys, GitHub
PATs, Slack and Stripe tokens, JWTs, AES/DES key hex, hardcoded passwords,
license keys).

## Notable fixtures

| File | Why it is interesting |
|---|---|
| `05-legacy-cgi-handler.x86.elf` | worst case: RWX segment, no NX/PIE/RELRO/canary, 16 banned calls |
| `07-plc-runtime.arm.elf` | zero cryptography — quantum readiness must report "not measured" |
| `12-libpqc.so.1` | pure PQC shared object, should score quantum-ready |
| `13-packed-dropper.x86_64.elf` | packed, stripped, high-entropy section, nested ELF inside |
| `16-debug-build-symbols.x86_64.elf` | unstripped debug build, very large symbol table |
| `17-no-crypto-utility.x86_64.elf` | clean negative control: nothing to report |
| `19-static-monolith.x86_64.elf` | 42 MB, statically linked — almost every symbol internal |
| `20-huge-appliance-image.x86_64.elf` | 88.5 MB, closest to the upload ceiling |
| `24-legacy-crypto.x86.exe` | 32-bit, no ASLR/DEP/CFG, unsigned, CryptoAPI MD5 |
| `26-filter-driver.x64.sys` | signed native kernel driver importing ksecdd |
| `27-unsigned-injector.x64.exe` | no mitigations, heavy process-injection import set |
| `35-resource-only.x86.dll` | resources only, no crypto — negative control for PE |
| `38-universal-agent.macho` | 2-slice universal binary |
| `43-encrypted-app.arm64.macho` | `LC_ENCRYPTION_INFO_64` present, high-entropy text |
| `44-universal-3arch.macho` | 3 slices: x86_64 + arm64 + arm64e |
| `46-clean-tool.arm64.macho` | negative control for the Mach-O path |
| `50-firmware-signer.x86_64.elf` | LMS/XMSS stateful hash-based signing — the realistic OT PQC case |

## Files

```
binaries/
  01..50-*.elf / .exe / .dll / .sys / .macho / .dylib   the corpus
  binaries-manifest.json    full ground truth per binary, per tab
  binaries-index.csv        one row per binary for quick triage
  VALIDATION.txt            independent verification output
  gen/                      the generator
```

## Rebuilding and verifying

```bash
python3 gen/build.py       # regenerate all 50 (about 10 seconds)
python3 gen/validate.py    # re-verify with file(1), nm and otool
```

Only the `cryptography` package is required, and it is used solely to mint the
embedded X.509 certificates.

## How these were produced, and what that means for you

The binaries are written byte by byte by a generator — ELF, PE and Mach-O
headers, program and section tables, symbol tables, import and export
directories, relocations and load commands are all constructed to spec. They are
**structurally valid and fully parseable, but they do not execute**: the `.text`
sections contain repeated instruction-shaped filler rather than a working
program. That is intentional for a scanner corpus, and it is worth knowing
before anyone tries to run one.

Verification is independent: `file(1)` identifies all 50 correctly, `nm` reads
the ELF and Mach-O symbol tables, `otool -L` lists the Mach-O dependencies, and
every crypto symbol the manifest claims is present in the file it claims it in —
100% coverage, zero failures. `VALIDATION.txt` has the per-file results.
