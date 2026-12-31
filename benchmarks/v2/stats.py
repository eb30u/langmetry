"""Small, dependency-free statistical helpers for finite samples.

The module intentionally uses only the Python 3.10 standard library.  Samples
may contain any finite real values (negative, zero, or positive).  All
statistical functions are pure: they do not read files, use the network, spawn
processes, or retain mutable state.

Method notes
------------
* Sample variance and standard deviation use ``n - 1`` (Bessel's correction).
* Quantiles (including p50, p90, p95, p99, p999, Q1, and Q3) use linear
  interpolation between order statistics (Hyndman-Fan type 7):
  ``h = (n - 1) * q`` and ``(1 - f) * x[floor(h)] + f * x[ceil(h)]``.
* ``mad`` is the unscaled median absolute deviation from the median.  ``iqr``
  is Q3 - Q1.  Outliers are original-input indices outside Tukey's fences,
  ``[Q1 - 1.5 * IQR, Q3 + 1.5 * IQR]``.
* ``cv`` is ``stdev / abs(mean)`` (a dimensionless ratio), or ``None`` when the
  mean is zero.  Using the absolute mean gives a nonnegative dispersion ratio
  for signed samples.
* ``ci95`` is the two-sided 95% Student-t interval for the mean.  Critical
  values and p-values are computed from the regularized incomplete beta
  function rather than approximate tables.
* For one observation, sample dispersion quantities (stdev, variance, cv, mad,
  iqr, and ci95) are ``None``; no interval or sample-spread estimate exists.
* ``compare`` performs a two-sided Welch (unequal-variance) t-test on
  ``after - before``.  ``delta`` is the signed relative change
  ``(mean(after) - mean(before)) / abs(mean(before))``.  A verdict requires
  both Welch significance at alpha = 0.05 and ``abs(delta) >= threshold``.
  If the baseline mean is zero, the relative change is undefined and the
  verdict is inconclusive.  Degenerate or zero-variance comparisons are
  handled conservatively: no positive claim of improvement/regression is made
  when uncertainty cannot be estimated (both variances zero, or either sample
  has fewer than two observations); in those cases p is unavailable.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Iterable, Optional

__all__ = ["summary", "compare"]


_ALPHA = 0.05


def _as_finite_samples(values: Iterable[float], name: str) -> list[float]:
    """Materialize an iterable as finite floats, rejecting invalid samples."""
    if isinstance(values, (str, bytes, bytearray)):
        raise TypeError(f"{name} must be an iterable of real numbers")

    try:
        sample = list(values)
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable of real numbers") from exc

    if not sample:
        raise ValueError(f"{name} must contain at least one value")

    result: list[float] = []
    for index, value in enumerate(sample):
        if isinstance(value, (str, bytes, bytearray, bool)):
            raise TypeError(f"{name}[{index}] must be a real number")
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise TypeError(f"{name}[{index}] must be a real number") from exc
        if not math.isfinite(number):
            raise ValueError(f"{name}[{index}] must be finite")
        result.append(number)
    return result


def _mean(values: list[float]) -> float:
    return math.fsum(values) / len(values)


def _quantile(sorted_values: list[float], q: float) -> float:
    """Hyndman-Fan type-7 quantile on an already sorted, nonempty sample."""
    n = len(sorted_values)
    if n == 1:
        return sorted_values[0]
    position = (n - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    fraction = position - lower
    return sorted_values[lower] + fraction * (
        sorted_values[upper] - sorted_values[lower]
    )


def _sample_variance(values: list[float], mean: float) -> float:
    """Unbiased sample variance for a sample of size at least two."""
    return math.fsum((value - mean) ** 2 for value in values) / (len(values) - 1)


def _beta_continued_fraction(a: float, b: float, x: float) -> float:
    """Evaluate the continued fraction for the incomplete beta function."""
    max_iterations = 300
    epsilon = 3.0e-14
    minimum = 1.0e-300

    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < minimum:
        d = minimum
    d = 1.0 / d
    h = d

    for m in range(1, max_iterations + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < minimum:
            d = minimum
        c = 1.0 + aa / c
        if abs(c) < minimum:
            c = minimum
        d = 1.0 / d
        h *= d * c

        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < minimum:
            d = minimum
        c = 1.0 + aa / c
        if abs(c) < minimum:
            c = minimum
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) <= epsilon:
            break

    return h


def _regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b) for positive a, b."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0

    log_beta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log1p(-x) - log_beta)
    if x < (a + 1.0) / (a + b + 2.0):
        value = front * _beta_continued_fraction(a, b, x) / a
    else:
        value = 1.0 - (front * _beta_continued_fraction(b, a, 1.0 - x) / b)
    return min(1.0, max(0.0, value))


def _student_t_cdf(t_value: float, df: float) -> float:
    """CDF of Student's t distribution with positive degrees of freedom."""
    if t_value == 0.0:
        return 0.5
    x = df / (df + t_value * t_value)
    tail = 0.5 * _regularized_incomplete_beta(0.5 * df, 0.5, x)
    return 1.0 - tail if t_value > 0.0 else tail


def _student_t_two_sided_p(t_value: float, df: float) -> float:
    """Two-sided p-value P(|T_df| >= |t_value|)."""
    if t_value == 0.0:
        return 1.0
    x = df / (df + t_value * t_value)
    p_value = _regularized_incomplete_beta(0.5 * df, 0.5, x)
    return min(1.0, max(0.0, p_value))


@lru_cache(maxsize=256)
def _student_t_critical_95(df: float) -> float:
    """Two-sided 95% critical value t_{0.975, df} via bisection."""
    target = 0.975
    low = 0.0
    high = 2.0
    while _student_t_cdf(high, df) < target:
        high *= 2.0

    for _ in range(80):
        middle = (low + high) * 0.5
        if _student_t_cdf(middle, df) < target:
            low = middle
        else:
            high = middle
    return (low + high) * 0.5


def summary(values: Iterable[float]) -> dict[str, object]:
    """Return descriptive statistics and a Student-t 95% mean interval.

    Parameters
    ----------
    values:
        Nonempty iterable of finite real numbers.  Signed and zero values are
        accepted.

    Returns
    -------
    dict
        Keys: ``n``, ``min``, ``max``, ``mean``, ``median``, ``stdev``,
        ``variance``, ``p50``, ``p90``, ``p95``, ``p99``, ``p999``, ``cv``,
        ``mad``, ``iqr``, ``outliers``, and ``ci95``.  ``outliers`` contains
        zero-based indices into the original input order.  For ``n == 1``,
        ``stdev``, ``variance``, ``cv``, ``mad``, ``iqr``, and ``ci95`` are
        ``None``.
    """
    sample = _as_finite_samples(values, "values")
    ordered = sorted(sample)
    n = len(sample)
    mean = _mean(sample)

    p50 = _quantile(ordered, 0.50)
    q1 = _quantile(ordered, 0.25)
    q3 = _quantile(ordered, 0.75)

    if n == 1:
        return {
            "n": n,
            "min": ordered[0],
            "max": ordered[0],
            "mean": mean,
            "median": p50,
            "stdev": None,
            "variance": None,
            "p50": p50,
            "p90": _quantile(ordered, 0.90),
            "p95": _quantile(ordered, 0.95),
            "p99": _quantile(ordered, 0.99),
            "p999": _quantile(ordered, 0.999),
            "cv": None,
            "mad": None,
            "iqr": None,
            "outliers": [],
            "ci95": None,
        }

    variance = _sample_variance(sample, mean)
    stdev = math.sqrt(variance)
    cv = stdev / abs(mean) if mean != 0.0 else None

    deviations = [abs(value - p50) for value in sample]
    mad = _quantile(sorted(deviations), 0.50)
    iqr = q3 - q1

    lower_fence = q1 - 1.5 * iqr
    upper_fence = q3 + 1.5 * iqr
    outliers = [
        index
        for index, value in enumerate(sample)
        if value < lower_fence or value > upper_fence
    ]

    critical = _student_t_critical_95(float(n - 1))
    margin = critical * stdev / math.sqrt(n)
    ci95 = (mean - margin, mean + margin)

    return {
        "n": n,
        "min": ordered[0],
        "max": ordered[-1],
        "mean": mean,
        "median": p50,
        "stdev": stdev,
        "variance": variance,
        "p50": p50,
        "p90": _quantile(ordered, 0.90),
        "p95": _quantile(ordered, 0.95),
        "p99": _quantile(ordered, 0.99),
        "p999": _quantile(ordered, 0.999),
        "cv": cv,
        "mad": mad,
        "iqr": iqr,
        "outliers": outliers,
        "ci95": ci95,
    }


def compare(
    before: Iterable[float],
    after: Iterable[float],
    lower: bool = True,
    threshold: float = 0.02,
) -> dict[str, object]:
    """Compare two independent samples with a two-sided Welch t-test.

    Parameters
    ----------
    before, after:
        Nonempty iterables of finite real numbers representing independent
        samples in original and changed conditions.
    lower:
        If ``True``, a lower ``after`` mean is an improvement.  If ``False``,
        a higher ``after`` mean is an improvement.
    threshold:
        Nonnegative finite practical-significance threshold for
        ``abs(delta)``, where ``delta`` is the signed relative change from
        ``before`` to ``after``.

    Returns
    -------
    dict
        ``{"verdict": ..., "p": ..., "delta": ...}``.  ``verdict`` is
        ``"improved"``, ``"regressed"``, or ``"inconclusive"``.  ``p`` is the
        two-sided Welch p-value, and ``delta`` is relative to
        ``abs(mean(before))`` (or ``None`` if that mean is zero).

    Notes
    -----
    Significance uses alpha = 0.05 and practical significance uses
    ``abs(delta) >= threshold``.  Zero-variance comparisons never produce a
    directional verdict when variance-based uncertainty is unavailable: if
    both samples are constant or either has fewer than two observations, the
    p-value is unavailable.  If one sample has nonzero variance,
    the standard Welch calculation remains defined and is used.
    """
    before_sample = _as_finite_samples(before, "before")
    after_sample = _as_finite_samples(after, "after")

    if not isinstance(lower, bool):
        raise TypeError("lower must be a bool")

    if isinstance(threshold, bool):
        raise TypeError("threshold must be a real number")
    try:
        threshold_value = float(threshold)
    except (TypeError, ValueError, OverflowError) as exc:
        raise TypeError("threshold must be a real number") from exc
    if not math.isfinite(threshold_value) or threshold_value < 0.0:
        raise ValueError("threshold must be finite and nonnegative")

    before_mean = _mean(before_sample)
    after_mean = _mean(after_sample)
    n_before = len(before_sample)
    n_after = len(after_sample)

    if before_mean != 0.0:
        delta: Optional[float] = (after_mean - before_mean) / abs(before_mean)
    else:
        delta = None

    if delta is not None and not math.isfinite(delta):
        delta = None
    if n_before < 2 or n_after < 2:
        return {"verdict": "inconclusive", "p": None, "delta": delta}

    before_variance = _sample_variance(before_sample, before_mean)
    after_variance = _sample_variance(after_sample, after_mean)

    if before_variance == 0.0 and after_variance == 0.0:
        return {"verdict": "inconclusive", "p": None, "delta": delta}

    before_term = before_variance / n_before
    after_term = after_variance / n_after
    standard_error_squared = before_term + after_term
    if standard_error_squared <= 0.0 or not math.isfinite(standard_error_squared):
        return {"verdict": "inconclusive", "p": None, "delta": delta}

    standard_error = math.sqrt(standard_error_squared)
    t_statistic = (after_mean - before_mean) / standard_error

    denominator = 0.0
    if before_term > 0.0:
        denominator += ((before_term / standard_error_squared) ** 2) / (n_before - 1)
    if after_term > 0.0:
        denominator += ((after_term / standard_error_squared) ** 2) / (n_after - 1)
    if denominator <= 0.0 or not math.isfinite(denominator):
        return {"verdict": "inconclusive", "p": None, "delta": delta}

    degrees_of_freedom = 1.0 / denominator
    p_value = _student_t_two_sided_p(t_statistic, degrees_of_freedom)
    if not math.isfinite(p_value):
        return {"verdict": "inconclusive", "p": None, "delta": delta}

    verdict = "inconclusive"
    if delta is not None and p_value < _ALPHA and abs(delta) >= threshold_value:
        if lower:
            verdict = "improved" if delta < 0.0 else "regressed"
        else:
            verdict = "improved" if delta > 0.0 else "regressed"

    return {"verdict": verdict, "p": p_value, "delta": delta}
