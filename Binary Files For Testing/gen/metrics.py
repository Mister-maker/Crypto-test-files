"""Entropy and randomness metrics.

Two families:
  * `ent`-style descriptive statistics (Shannon entropy, min-entropy, chi-square,
    arithmetic mean, Monte-Carlo pi, serial correlation, compressibility)
  * a NIST SP 800-22 test battery, implemented directly so the manifest carries
    real measured p-values rather than assertions.
"""
import math, zlib
import numpy as np

# --------------------------------------------------------------- gamma ----
def _gser(a, x):
    ap, s, d = a, 1.0 / a, 1.0 / a
    for _ in range(1000):
        ap += 1
        d *= x / ap
        s += d
        if abs(d) < abs(s) * 1e-14:
            break
    return s * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gcf(a, x):
    tiny = 1e-300
    b, c, d = x + 1.0 - a, 1.0 / tiny, 1.0 / (x + 1.0 - a)
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def igamc(a, x):
    """Regularised upper incomplete gamma Q(a, x)."""
    if x < 0 or a <= 0:
        return 0.0
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gser(a, x)
    return _gcf(a, x)


def erfc(x):
    return math.erfc(x)


CHI2_CRIT_255_05 = 293.2478        # alpha = 0.05, df = 255


# ------------------------------------------------------- descriptive -----
def descriptive(data: bytes, mc_limit=4_000_000):
    a = np.frombuffer(data, dtype=np.uint8)
    n = a.size
    counts = np.bincount(a, minlength=256).astype(np.float64)
    p = counts / n
    nz = p[p > 0]
    shannon = abs(float(-(nz * np.log2(nz)).sum()))
    pmax = float(p.max())
    min_entropy = float(-math.log2(pmax)) if pmax > 0 else 0.0
    expected = n / 256.0
    chi2 = float(((counts - expected) ** 2 / expected).sum())
    chi2_p = igamc(255 / 2.0, chi2 / 2.0)
    mean = float(a.mean())

    # Monte-Carlo pi: consecutive 6-byte pairs as (x, y) in the unit square
    m = min(n - (n % 6), mc_limit - (mc_limit % 6))
    pi_est, pi_err = float("nan"), float("nan")
    if m >= 6:
        b = a[:m].reshape(-1, 6).astype(np.float64)
        x = (b[:, 0] * 65536 + b[:, 1] * 256 + b[:, 2]) / 16777216.0
        y = (b[:, 3] * 65536 + b[:, 4] * 256 + b[:, 5]) / 16777216.0
        inside = ((x - 0.5) ** 2 + (y - 0.5) ** 2) <= 0.25
        pi_est = float(4.0 * inside.mean())
        pi_err = float(abs(pi_est - math.pi) / math.pi * 100.0)

    # serial correlation coefficient
    if n > 1:
        x0 = a[:-1].astype(np.float64)
        x1 = a[1:].astype(np.float64)
        t1 = float((x0 * x1).sum()) + float(a[-1]) * float(a[0])
        t2 = float(a.astype(np.float64).sum())
        t3 = float((a.astype(np.float64) ** 2).sum())
        denom = n * t3 - t2 * t2
        scc = (n * t1 - t2 * t2) / denom if denom else float("nan")
    else:
        scc = float("nan")

    comp = zlib.compress(data[:min(len(data), 8_000_000)], 9)
    ratio = len(comp) / float(min(len(data), 8_000_000))

    return dict(
        sample_size_bytes=n,
        shannon_entropy_bits_per_byte=round(shannon, 4),
        shannon_entropy_pct_of_max=round(100.0 * shannon / 8.0, 2),
        min_entropy_bits_per_byte=round(min_entropy, 4),
        chi_square=round(chi2, 2),
        chi_square_critical_005_df255=CHI2_CRIT_255_05,
        chi_square_p_value=float(f"{chi2_p:.6g}"),
        chi_square_verdict="pass" if chi2 <= CHI2_CRIT_255_05 else "fail",
        arithmetic_mean=round(mean, 4),
        arithmetic_mean_ideal=127.5,
        monte_carlo_pi=round(pi_est, 6) if pi_est == pi_est else None,
        monte_carlo_pi_error_pct=round(pi_err, 4) if pi_err == pi_err else None,
        serial_correlation=round(scc, 6) if scc == scc else None,
        compression_ratio=round(ratio, 6),
        compressibility_verdict="pass" if ratio > 0.95 else "fail",
        distinct_byte_values=int((counts > 0).sum()),
        byte_coverage_pct=round(100.0 * (counts > 0).sum() / 256.0, 2),
        most_common_byte=int(counts.argmax()),
        most_common_byte_freq_pct=round(100.0 * pmax, 4),
    )


# ------------------------------------------------------------- NIST ------
def _bits(data, max_bits):
    a = np.frombuffer(data[:max_bits // 8 + 1], dtype=np.uint8)
    b = np.unpackbits(a)[:max_bits]
    return b.astype(np.int8)


def t_monobit(b):
    n = b.size
    s = int((2 * b.astype(np.int64) - 1).sum())
    p = erfc(abs(s) / math.sqrt(n) / math.sqrt(2))
    return p, dict(sum=s)


def t_block_frequency(b, M=128):
    n = b.size
    N = n // M
    if N < 1:
        return None, {}
    blocks = b[:N * M].reshape(N, M)
    pi = blocks.mean(axis=1)
    chi2 = float(4.0 * M * ((pi - 0.5) ** 2).sum())
    return igamc(N / 2.0, chi2 / 2.0), dict(blocks=N, chi_square=round(chi2, 3))


def t_runs(b):
    n = b.size
    pi = float(b.mean())
    if abs(pi - 0.5) >= 2.0 / math.sqrt(n):
        return 0.0, dict(pi=round(pi, 5), note="failed monobit pre-condition")
    v = int(1 + (b[1:] != b[:-1]).sum())
    num = abs(v - 2.0 * n * pi * (1 - pi))
    den = 2.0 * math.sqrt(2.0 * n) * pi * (1 - pi)
    return erfc(num / den), dict(runs=v, pi=round(pi, 5))


def t_longest_run(b):
    n = b.size
    if n >= 750000:
        M, K, N = 10000, 6, n // 10000
        pi = [0.0882, 0.2092, 0.2483, 0.1933, 0.1208, 0.0675, 0.0727]
        K, cls = 6, [10, 11, 12, 13, 14, 15, 16]
    elif n >= 6272:
        M, N = 128, n // 128
        pi = [0.1174, 0.2430, 0.2493, 0.1752, 0.1027, 0.1124]
        K, cls = 5, [4, 5, 6, 7, 8, 9]
    else:
        return None, {}
    blocks = b[:N * M].reshape(N, M).astype(np.int32)
    # longest run of ones per row, vectorised over rows
    run = np.zeros(N, dtype=np.int32)
    best = np.zeros(N, dtype=np.int32)
    for j in range(M):
        run = (run + 1) * blocks[:, j]
        np.maximum(best, run, out=best)
    idx = np.clip(best - cls[0], 0, K)
    nu = np.bincount(idx, minlength=K + 1)[:K + 1].tolist()
    chi2 = sum((nu[i] - N * pi[i]) ** 2 / (N * pi[i]) for i in range(K + 1))
    return igamc(K / 2.0, chi2 / 2.0), dict(blocks=N, chi_square=round(chi2, 3))


def _rank(mat):
    m = mat.copy()
    rows, cols = m.shape
    r = 0
    for c in range(cols):
        piv = None
        for i in range(r, rows):
            if m[i, c]:
                piv = i
                break
        if piv is None:
            continue
        m[[r, piv]] = m[[piv, r]]
        sel = m[:, c].copy().astype(bool)
        sel[r] = False
        m[sel] ^= m[r]
        r += 1
        if r == rows:
            break
    return r


def t_rank(b, Q=32, limit=400):
    n = b.size
    N = min(limit, n // (Q * Q))
    if N < 38:
        return None, {}
    mats = b[:N * Q * Q].reshape(N, Q, Q).astype(np.uint8)
    f = [0, 0, 0]
    for k in range(N):
        r = _rank(mats[k])
        if r == Q:
            f[0] += 1
        elif r == Q - 1:
            f[1] += 1
        else:
            f[2] += 1
    p_ = [0.2888, 0.5776, 0.1336]
    chi2 = sum((f[i] - p_[i] * N) ** 2 / (p_[i] * N) for i in range(3))
    return math.exp(-chi2 / 2.0), dict(matrices=N, full_rank=f[0],
                                       chi_square=round(chi2, 3))


def t_dft(b):
    n = b.size - (b.size % 2)
    x = 2.0 * b[:n].astype(np.float64) - 1.0
    s = np.fft.rfft(x)
    mod = np.abs(s[:n // 2])
    T = math.sqrt(math.log(1.0 / 0.05) * n)
    N0 = 0.95 * n / 2.0
    N1 = float((mod < T).sum())
    d = (N1 - N0) / math.sqrt(n * 0.95 * 0.05 / 4.0)
    return erfc(abs(d) / math.sqrt(2)), dict(peaks_below_T=int(N1),
                                             expected=round(N0, 1))


def t_non_overlapping_template(b, m=9, N=8):
    n = b.size
    M = n // N
    if M < m:
        return None, {}
    tmpl = np.array([0] * (m - 1) + [1], dtype=np.int8)
    mu = (M - m + 1) / 2.0 ** m
    var = M * (1.0 / 2 ** m - (2 * m - 1) / 2.0 ** (2 * m))
    if var <= 0:
        return None, {}
    W = []
    weights = (1 << np.arange(m - 1, -1, -1)).astype(np.int64)
    target = int((tmpl.astype(np.int64) * weights).sum())
    for j in range(N):
        blk = b[j * M:(j + 1) * M].astype(np.int64)
        win = np.lib.stride_tricks.sliding_window_view(blk, m)
        hits = np.flatnonzero((win * weights).sum(axis=1) == target)
        cnt, last = 0, -m
        for h in hits:                      # non-overlapping: skip m on a match
            if h >= last + m:
                cnt += 1
                last = h
        W.append(cnt)
    chi2 = sum((w - mu) ** 2 / var for w in W)
    return igamc(N / 2.0, chi2 / 2.0), dict(blocks=N, chi_square=round(chi2, 3))


def t_serial(b, m=3):
    n = b.size

    def psi2(mm):
        if mm <= 0:
            return 0.0
        ext = np.concatenate([b, b[:mm - 1]])
        idx = np.zeros(n, dtype=np.int64)
        for i in range(mm):
            idx = (idx << 1) | ext[i:i + n]
        c = np.bincount(idx, minlength=1 << mm).astype(np.float64)
        return float((c ** 2).sum()) * (1 << mm) / n - n

    p1, p2, p3 = psi2(m), psi2(m - 1), psi2(m - 2)
    d1, d2 = p1 - p2, p1 - 2 * p2 + p3
    return (igamc(2 ** (m - 2), d1 / 2.0), igamc(2 ** (m - 3), d2 / 2.0),
            dict(del1=round(d1, 3), del2=round(d2, 3)))


def t_approximate_entropy(b, m=2):
    n = b.size

    def phi(mm):
        ext = np.concatenate([b, b[:mm]])
        idx = np.zeros(n, dtype=np.int64)
        for i in range(mm):
            idx = (idx << 1) | ext[i:i + n]
        c = np.bincount(idx, minlength=1 << mm).astype(np.float64) / n
        nzc = c[c > 0]
        return float((nzc * np.log(nzc)).sum())

    ap = phi(m) - phi(m + 1)
    chi2 = 2.0 * n * (math.log(2) - ap)
    return igamc(2 ** (m - 1), chi2 / 2.0), dict(apen=round(ap, 6))


def t_cusum(b):
    n = b.size
    x = 2 * b.astype(np.int64) - 1
    out = []
    for mode in (0, 1):
        s = np.cumsum(x if mode == 0 else x[::-1])
        z = int(np.abs(s).max())
        if z == 0:
            out.append(1.0)
            continue
        total = 0.0
        k0 = int((-n / z + 1) // 4)
        k1 = int((n / z - 1) // 4)
        for k in range(k0, k1 + 1):
            total += (_phi((4 * k + 1) * z / math.sqrt(n))
                      - _phi((4 * k - 1) * z / math.sqrt(n)))
        k0 = int((-n / z - 3) // 4)
        for k in range(k0, k1 + 1):
            total -= (_phi((4 * k + 3) * z / math.sqrt(n))
                      - _phi((4 * k + 1) * z / math.sqrt(n)))
        out.append(max(0.0, min(1.0, 1.0 - total)))
    return out[0], out[1], dict()


def _phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2)))


def t_universal(b, L=7, Q=1280, max_bits=2_000_000):
    b = b[:max_bits]
    n = b.size
    K = n // L - Q
    if K < 1000:
        return None, {}
    blocks = b[:(Q + K) * L].reshape(-1, L)
    w = np.zeros(blocks.shape[0], dtype=np.int64)
    for i in range(L):
        w = (w << 1) | blocks[:, i]
    tab = np.zeros(1 << L, dtype=np.int64)
    for i in range(Q):
        tab[w[i]] = i + 1
    total = 0.0
    for i in range(Q, Q + K):
        v = w[i]
        total += math.log2(i + 1 - tab[v])
        tab[v] = i + 1
    fn = total / K
    exp_v = {7: 6.1962507}[L]
    var = {7: 3.125}[L]
    c = 0.7 - 0.8 / L + (4 + 32.0 / L) * (K ** (-3.0 / L)) / 15
    sigma = c * math.sqrt(var / K)
    return erfc(abs((fn - exp_v) / (math.sqrt(2) * sigma))), dict(fn=round(fn, 5))


def _berlekamp_massey(s):
    n = len(s)
    c = np.zeros(n, dtype=np.int8)
    bb = np.zeros(n, dtype=np.int8)
    c[0] = bb[0] = 1
    l, m = 0, -1
    for i in range(n):
        d = s[i]
        for j in range(1, l + 1):
            d ^= c[j] & s[i - j]
        if d:
            t = c.copy()
            for j in range(n - (i - m)):
                c[j + i - m] ^= bb[j]
            if l <= i // 2:
                l = i + 1 - l
                m = i
                bb = t
    return l


def t_linear_complexity(b, M=500, max_blocks=220):
    N = min(max_blocks, b.size // M)
    if N < 30:
        return None, {}
    mu = M / 2.0 + (9 + (-1) ** (M + 1)) / 36.0 - (M / 3.0 + 2.0 / 9) / 2 ** M
    nu = [0] * 7
    for k in range(N):
        l = _berlekamp_massey(b[k * M:(k + 1) * M])
        t = (-1) ** M * (l - mu) + 2.0 / 9
        if t <= -2.5:
            nu[0] += 1
        elif t <= -1.5:
            nu[1] += 1
        elif t <= -0.5:
            nu[2] += 1
        elif t <= 0.5:
            nu[3] += 1
        elif t <= 1.5:
            nu[4] += 1
        elif t <= 2.5:
            nu[5] += 1
        else:
            nu[6] += 1
    pi = [0.010417, 0.03125, 0.125, 0.5, 0.25, 0.0625, 0.020833]
    chi2 = sum((nu[i] - N * pi[i]) ** 2 / (N * pi[i]) for i in range(7))
    return igamc(3.0, chi2 / 2.0), dict(blocks=N, chi_square=round(chi2, 3))


def t_random_excursions(b, max_bits=16_000_000):
    b = b[:max_bits]
    x = 2 * b.astype(np.int64) - 1
    s = np.cumsum(x)
    sp = np.concatenate([[0], s, [0]])
    zero_idx = np.where(sp == 0)[0]
    J = len(zero_idx) - 1
    if J < 500:
        return [], dict(cycles=J, note="too few cycles")
    states = [-4, -3, -2, -1, 1, 2, 3, 4]
    # NIST SP 800-22 table for pi(x, k), k = 0..5 (last entry is "5 or more")
    pi_tab = {
        1: [0.5000000, 0.2500000, 0.1250000, 0.0625000, 0.0312500, 0.0312500],
        2: [0.7500000, 0.0625000, 0.0468750, 0.0351563, 0.0263672, 0.0791016],
        3: [0.8333333, 0.0277778, 0.0231481, 0.0192901, 0.0160751, 0.0803755],
        4: [0.8750000, 0.0156250, 0.0136719, 0.0119629, 0.0104675, 0.0732727],
    }
    counts = {st: [0] * 6 for st in states}
    for c in range(J):
        seg = sp[zero_idx[c]:zero_idx[c + 1] + 1]
        vals, cnts = np.unique(seg, return_counts=True)
        for st in states:
            k = int(cnts[vals == st][0]) if (vals == st).any() else 0
            counts[st][min(k, 5)] += 1
    ps = []
    for st in states:
        pi6 = pi_tab[abs(st)]
        chi2 = sum((counts[st][k] - J * pi6[k]) ** 2 / (J * pi6[k])
                   for k in range(6) if pi6[k] > 0)
        ps.append((st, igamc(2.5, chi2 / 2.0)))
    return ps, dict(cycles=J)


NIST_ALPHA = 0.01


def nist_battery(data: bytes, max_bits=8_000_000):
    b = _bits(data, min(max_bits, len(data) * 8))
    res = []

    def add(name, p, extra=None):
        if p is None:
            res.append(dict(test=name, p_value=None, result="not-run",
                            detail=extra or {}))
        else:
            res.append(dict(test=name, p_value=float(f"{p:.6g}"),
                            result="pass" if p >= NIST_ALPHA else "fail",
                            detail=extra or {}))

    p, d = t_monobit(b);                       add("Frequency (Monobit)", p, d)
    p, d = t_block_frequency(b);               add("Block Frequency", p, d)
    p, d = t_runs(b);                          add("Runs", p, d)
    p, d = t_longest_run(b);                   add("Longest Run of Ones", p, d)
    p, d = t_rank(b);                          add("Binary Matrix Rank", p, d)
    p, d = t_dft(b);                           add("Discrete Fourier Transform", p, d)
    p, d = t_non_overlapping_template(b);      add("Non-overlapping Template", p, d)
    p, d = t_universal(b);                     add("Maurer Universal Statistical", p, d)
    p, d = t_linear_complexity(b);             add("Linear Complexity", p, d)
    p1, p2, d = t_serial(b);                   add("Serial (1)", p1, d); add("Serial (2)", p2, d)
    p, d = t_approximate_entropy(b);           add("Approximate Entropy", p, d)
    p1, p2, d = t_cusum(b);                    add("Cumulative Sums (forward)", p1, d)
    add("Cumulative Sums (reverse)", p2, d)
    exc, d = t_random_excursions(b)
    if exc:
        for st, p in exc:
            add(f"Random Excursions (x={st})", p, d)
    else:
        add("Random Excursions", None, d)

    run = [t for t in res if t["result"] != "not-run"]
    passed = [t for t in run if t["result"] == "pass"]
    return dict(
        bits_analysed=int(b.size),
        alpha=NIST_ALPHA,
        tests_run=len(run),
        tests_passed=len(passed),
        pass_rate_pct=round(100.0 * len(passed) / max(1, len(run)), 1),
        tests=res,
    )


# -------------------------------------------------------- verdicts -------
def verdict(desc, nist):
    e = desc["shannon_entropy_bits_per_byte"]
    rate = nist["pass_rate_pct"]
    if e >= 7.99 and rate >= 85:
        quality = "Excellent"
    elif e >= 7.9 and rate >= 70:
        quality = "Good"
    elif e >= 7.0 and rate >= 40:
        quality = "Fair"
    else:
        quality = "Poor"
    suitable = e >= 7.5 and rate >= 85
    reasons = []
    if e < 7.5:
        reasons.append(f"entropy {e:.2f} < 7.5")
    if rate < 85:
        reasons.append(f"NIST {nist['tests_passed']}/{nist['tests_run']} < 85%")
    if desc["chi_square"] > CHI2_CRIT_255_05:
        reasons.append(f"chi-square {desc['chi_square']:.1f} > {CHI2_CRIT_255_05}")
    if desc["compression_ratio"] < 0.95:
        reasons.append(f"compresses to {desc['compression_ratio']*100:.2f}%")
    return dict(randomness_quality=quality,
                crypto_suitability="Suitable" if suitable else "Unsuitable",
                failure_reasons=reasons)


# ------------------------------------------- SQ-style randomness battery --
def sq_battery(data: bytes, desc: dict, nist: dict):
    """Eight descriptive checks mirroring the 'SQ Intelligence tests' table."""
    a = np.frombuffer(data, dtype=np.uint8)
    n = a.size
    bits = np.unpackbits(a[:min(n, 2_000_000)])
    ones = float(bits.mean()) if bits.size else float("nan")

    # longest run of ones across the sampled bit stream
    longest = 0
    if bits.size:
        d = np.diff(np.concatenate([[0], bits, [0]]))
        starts = np.flatnonzero(d == 1)
        ends = np.flatnonzero(d == -1)
        longest = int((ends - starts).max()) if starts.size else 0
    expected_longest = math.log2(bits.size) if bits.size else 0

    chi2 = desc["chi_square"]
    ratio = desc["compression_ratio"]
    pi = desc["monte_carlo_pi"]
    scc = desc["serial_correlation"]
    mean = desc["arithmetic_mean"]
    cover = desc["byte_coverage_pct"]
    hmin = desc["min_entropy_bits_per_byte"]

    tests = [
        dict(test="SQ Distribution Trust Index",
             measured=f"chi2={chi2} / crit {CHI2_CRIT_255_05}",
             value=chi2, threshold=CHI2_CRIT_255_05,
             result="pass" if chi2 <= CHI2_CRIT_255_05 else "fail",
             interpretation=("Byte distribution is consistent with uniform"
                             if chi2 <= CHI2_CRIT_255_05
                             else "Non-random pattern detected")),
        dict(test="SQ Compressibility Risk Score",
             measured=f"{ratio:.4f} ratio", value=ratio, threshold=0.95,
             result="pass" if ratio > 0.95 else "fail",
             interpretation=("Incompressible, as expected of a strong source"
                             if ratio > 0.95 else "Data compresses easily (poor entropy)")),
        dict(test="SQ Geometric Uniformity Score",
             measured=(f"{pi:.6f} vs pi" if pi is not None else "n/a"),
             value=pi, threshold=0.05,
             result=("pass" if pi is not None and abs(pi - math.pi) / math.pi < 0.01
                     else "fail"),
             interpretation=("Monte-Carlo pi estimate matches the expected value"
                             if pi is not None and abs(pi - math.pi) / math.pi < 0.01
                             else "Pi estimate deviates further from pi than sampling "
                                  "noise explains")),
        dict(test="SQ Serial Independence Score",
             measured=f"{scc:.6f}" if scc is not None else "n/a",
             value=scc, threshold=0.01,
             result="pass" if scc is not None and abs(scc) < 0.01 else "fail",
             interpretation=("Adjacent bytes are uncorrelated"
                             if scc is not None and abs(scc) < 0.01
                             else "Adjacent bytes are correlated")),
        dict(test="SQ Bit Balance Index",
             measured=f"{ones:.6f} ones ratio", value=ones, threshold=0.005,
             result="pass" if abs(ones - 0.5) < 0.005 else "fail",
             interpretation=("Ones and zeros are balanced"
                             if abs(ones - 0.5) < 0.005 else "Bit stream is biased")),
        dict(test="SQ Symbol Coverage Score",
             measured=f"{cover:.2f}% of 256 values", value=cover, threshold=99.0,
             result="pass" if cover >= 99.0 else "fail",
             interpretation=("Full byte alphabet observed" if cover >= 99.0
                             else "Restricted symbol alphabet")),
        dict(test="SQ Min-Entropy Margin",
             measured=f"{hmin:.4f} bits/byte", value=hmin, threshold=7.0,
             result="pass" if hmin >= 7.0 else "fail",
             interpretation=("Worst-case predictability is acceptable"
                             if hmin >= 7.0
                             else "A single symbol is far more likely than the rest")),
        dict(test="SQ Run-Length Plausibility",
             measured=f"longest run {longest} vs expected ~{expected_longest:.1f}",
             value=longest, threshold=round(expected_longest, 1),
             result="pass" if abs(longest - expected_longest) <= 6 else "fail",
             interpretation=("Run lengths look plausible"
                             if abs(longest - expected_longest) <= 6
                             else "Run-length profile is implausible for a random source")),
    ]
    passed = sum(1 for t in tests if t["result"] == "pass")
    return dict(tests_passed=passed, tests_run=len(tests), tests=tests)
