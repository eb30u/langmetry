"""JSON-ready finite-sample statistics for independent numeric samples.

Assumptions: observations are independent and finite; order matters only for describe()'s
change point and convergence. describe() uses a seeded 95% percentile bootstrap of the mean
(2000 resamples), raw unscaled MAD, stability = 1/(1+CV) in [0,1], deterministic CUSUM
change-point split (n>=6), and convergence from three recent non-overlapping window medians
(n>=9, >=3 per window, 5% scale tolerance). Bootstrap blocks cap resample storage at
250,000 elements (a few MB) for n<=250,000; peak storage is O(max(n,250000))+O(2000),
never O(2000*n). Undefined/insufficient results are None.
contrast() uses two-sided asymptotic Mann-Whitney with tie correction; rank-biserial effect
is positive for larger after; relative_change is mean change/|before mean|, sign-oriented
positive toward the preferred direction (lower=True means lower is better); no verdict.
power() assumes equal arms, per-arm n, two-sided independent t-test, Cohen's d, noncentral t.
"""

import numpy as np
from scipy import stats

__all__ = ["describe", "contrast", "holm", "power", "dependence", "block_indices"]
_BOOT_B, _BOOT_MAX_ELEMS = 2000, 250_000


def _arr(values):
    try:
        raw = values if isinstance(values, np.ndarray) else list(values)
        if isinstance(raw, np.ndarray):
            if raw.dtype.kind not in "iuf":
                raise ValueError("expected numeric dtype")
        elif any(isinstance(v, (bool, np.bool_, str, bytes)) for v in raw):
            raise ValueError("expected numbers")
        a = np.asarray(raw, dtype=float)
        if a.ndim != 1:
            raise ValueError("expected one sample vector")
    except TypeError as exc:
        raise ValueError("values must be an iterable of finite numbers") from exc
    if a.size and not np.all(np.isfinite(a)):
        raise ValueError("values must be finite numbers")
    if a.size and np.max(np.abs(a)) > 1e100:
        raise ValueError("outside supported statistical range")
    return a


def _f(value):
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if np.isfinite(out) else None


def _boot_ci(a, seed):
    n = a.size
    if n < 3:
        return None
    rng, means = np.random.default_rng(seed), np.empty(_BOOT_B)
    block = max(1, min(_BOOT_B, _BOOT_MAX_ELEMS // n))
    for start in range(0, _BOOT_B, block):
        count = min(block, _BOOT_B - start)
        idx = rng.integers(0, n, size=(count, n))
        means[start : start + count] = a[idx].mean(axis=1)
    return [float(x) for x in np.percentile(means, [2.5, 97.5])]


def _change_point(a):
    n = a.size
    if n < 6:
        return None, None, None
    margin = min(max(2, n // 20), n // 2)
    cusum = np.cumsum(a - a.mean())
    candidates = np.abs(cusum[margin - 1 : n - margin])
    if not candidates.size:
        return None, None, None
    split = int(np.argmax(candidates)) + margin
    peak, scale = float(abs(cusum[split - 1])), float(a.std(ddof=1))
    if peak == 0.0 or scale == 0.0:
        return None, None, None
    stat = peak / (scale * np.sqrt(n))
    return split, float(stat), float(a[split:].mean() - a[:split].mean())


def _convergence(a):
    n = a.size
    if n < 9:
        return None, None, None
    width = max(3, min(10, n // 6))
    if 3 * width > n:
        width = n // 3
    a = a[-3 * width :]
    medians = np.median(a.reshape(3, width), axis=1)
    med = float(np.median(a))
    scale = max(
        abs(med), 1.4826 * float(np.median(np.abs(a - med))), float(a.std(ddof=1))
    )
    delta = float(medians.max() - medians.min())
    return bool(delta <= max(1e-12, 0.05 * scale)), [float(x) for x in medians], delta


def describe(values, seed=1500, *, independent=True):
    """Return JSON-ready summary statistics, diagnostics, and None fallbacks."""
    a = _arr(values)
    n = a.size
    keys = (
        "n",
        "mean",
        "median",
        "std",
        "cv",
        "mean_ci",
        "skew",
        "mad",
        "stability",
        "change_point",
        "change_point_stat",
        "change_point_shift",
        "convergence",
        "convergence_medians",
        "convergence_delta",
    )
    out = dict.fromkeys(keys)
    out["n"] = int(n)
    if n == 0:
        return out
    mean, median = float(a.mean()), float(np.median(a))
    out["mean"], out["median"] = mean, median
    out["mad"] = float(np.median(np.abs(a - median)))
    if n >= 2:
        std = float(a.std(ddof=1))
        cv = np.inf if mean == 0.0 else std / abs(mean)
        out["std"], out["cv"] = std, _f(cv)
        out["stability"] = None if not np.isfinite(cv) else float(1.0 / (1.0 + cv))
    if n >= 3:
        if independent:
            out["mean_ci"] = _boot_ci(a, seed)
        out["skew"] = _f(stats.skew(a, bias=False)) if np.ptp(a) > 0.0 else None
        out["change_point"], out["change_point_stat"], out["change_point_shift"] = (
            _change_point(a)
        )
        out["convergence"], out["convergence_medians"], out["convergence_delta"] = (
            _convergence(a)
        )
    return out


def contrast(before, after, lower=True):
    """Return two-sided Mann-Whitney p, rank-biserial effect, and relative change."""
    b, a = _arr(before), _arr(after)
    out = {"p": None, "effect": None, "relative_change": None}
    if b.size and a.size:
        bm, am = float(b.mean()), float(a.mean())
        if bm != 0.0:
            raw = (am - bm) / abs(bm)
            change = float(-raw if lower else raw)
            out["relative_change"] = 0.0 if change == 0.0 else _f(change)
    if b.size >= 2 and a.size >= 2:
        if np.ptp(np.concatenate((b, a))) == 0.0:
            out["p"], out["effect"] = 1.0, 0.0
            return out
        try:
            res = stats.mannwhitneyu(
                b, a, alternative="two-sided", method="asymptotic", use_continuity=True
            )
        except ValueError:
            return out
        out["p"] = _f(res.pvalue)
        out["effect"] = _f(1.0 - 2.0 * float(res.statistic) / (b.size * a.size))
    return out


def holm(ps):
    """Holm-Bonferroni adjusted p-values, preserving input order."""
    values = [_f(p) for p in ps]
    if any(p is None or p < 0.0 or p > 1.0 for p in values):
        raise ValueError("p-values must be finite and in [0, 1]")
    m, adjusted, running = len(values), [0.0] * len(values), 0.0
    for rank, idx in enumerate(sorted(range(m), key=lambda i: values[i])):
        running = max(running, (m - rank) * values[idx])
        adjusted[idx] = min(1.0, running)
    return adjusted


def power(n, effect, alpha=0.05):
    """Two-sided equal-arm t-test power for per-arm n and Cohen's d effect."""
    effect = _f(effect)
    if effect is None:
        return None
    try:
        n_int = int(n)
    except (TypeError, ValueError, OverflowError):
        return None
    if n_int != n or n_int < 2:
        return None
    if not (0.0 < float(alpha) < 1.0):
        raise ValueError("alpha must be in (0, 1)")
    df = 2 * n_int - 2
    nc = abs(effect) * np.sqrt(n_int / 2.0)
    crit = stats.t.ppf(1.0 - float(alpha) / 2.0, df)
    result = 1.0 - stats.nct.cdf(crit, df, nc) + stats.nct.cdf(-crit, df, nc)
    return _f(np.clip(result, 0.0, 1.0))


def dependence(values, max_lag=None):
    """Biased ACF and diagnostic initial-positive-pair ESS, capped at n."""

    x = _arr(values)
    if x.ndim != 1 or len(x) < 3 or not np.isfinite(x).all():
        raise ValueError("expected finite series of length >=3")
    n = len(x)
    stop = min(n - 1, 100) if max_lag is None else max_lag
    if type(stop) is not int or not 1 <= stop < n:
        raise ValueError("invalid lag")
    y = x - x.mean()
    denominator = y @ y
    if denominator == 0 or np.ptp(x) == 0:
        return dict(acf=None, ess=None)
    acf = [1.0] + [
        float(y[:-lag] @ y[lag:] / denominator) for lag in range(1, stop + 1)
    ]
    total = 0.0
    for i in range(0, len(acf) - 1, 2):
        pair = acf[i] + acf[i + 1]
        if pair <= 0:
            break
        total += pair
    return dict(acf=acf, ess=max(1.0, n / max(1.0, 2 * total - 1.0)))


def block_indices(rng, n, length, shape, method):
    """Diagnostic resampling indices, shape = replicate dimensions."""
    if not 1 <= length < n or type(length) is not int:
        raise ValueError("invalid block length")
    if method == "moving":
        starts = rng.integers(n - length + 1, size=(*shape, (n + length - 1) // length))
        return (starts[..., None] + np.arange(length)).reshape(*shape, -1)[..., :n]
    if method != "stationary":
        raise ValueError("unknown bootstrap")
    out = rng.integers(n, size=(*shape, n))
    restart = rng.random((*shape, n)) < 1 / length
    for j in range(1, n):
        out[..., j] = np.where(restart[..., j], out[..., j], (out[..., j - 1] + 1) % n)
    return out
