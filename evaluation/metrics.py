"""Forecast error metrics of the backtest: plain functions of numbers, no app code.

Point metrics take the actual value y and a point forecast; probabilistic ones take the forecast's quantiles or its
sample (the Monte Carlo paths). Sums over origins are pooled before dividing (WAPE-style), so a quiet month does not
weigh more than a busy one and days without spending do not divide by zero."""
import numpy as np

QUANTILES = (0.1, 0.5, 0.9)


def mae(y, yhat) -> float:
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    return float(np.abs(y - yhat).mean())


def wape(y, yhat) -> float:
    """Sum of absolute errors over the sum of actual values; nan when nothing was spent."""
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    total = np.abs(y).sum()
    return float(np.abs(y - yhat).sum() / total) if total else float("nan")


def bias(y, yhat) -> float:
    """Mean of forecast minus actual: > 0 means the forecast spends more than really was spent."""
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    return float((yhat - y).mean())


def pinball(y, q, tau: float):
    """Quantile (pinball) loss of the tau-quantile forecast q; elementwise."""
    y, q = np.asarray(y, float), np.asarray(q, float)
    d = y - q
    return np.maximum(tau * d, (tau - 1) * d)


def winkler(y, lo, hi, alpha: float):
    """Interval score of the central (1 - alpha) interval [lo, hi]: its width plus 2/alpha times the miss; elementwise."""
    y, lo, hi = np.asarray(y, float), np.asarray(lo, float), np.asarray(hi, float)
    return (hi - lo) + 2 / alpha * np.maximum(lo - y, 0) + 2 / alpha * np.maximum(y - hi, 0)


def crps_sample(y: float, sample) -> float:
    """CRPS of a forecast given by a sample: E|X - y| - E|X - X'| / 2 (exact for the empirical distribution)."""
    x = np.sort(np.asarray(sample, float))
    n = len(x)
    if n == 0:
        return float("nan")
    first = np.abs(x - y).mean()
    i = np.arange(1, n + 1)
    pairs = 2 * ((2 * i - n - 1) * x).sum() / (n * n)  # E|X - X'|
    return float(first - pairs / 2)


def covered(y, lo, hi):
    y, lo, hi = np.asarray(y, float), np.asarray(lo, float), np.asarray(hi, float)
    return (lo <= y) & (y <= hi)


def block_ci(diff, block: int = 13, reps: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Mean of paired differences with a 95% interval from a moving-block bootstrap: neighbouring origins overlap
    (step < horizon), so they are resampled in blocks, not one by one."""
    d = np.asarray(diff, float)
    d = d[~np.isnan(d)]
    if len(d) == 0:
        return float("nan"), float("nan"), float("nan")
    b = max(1, min(block, len(d)))
    starts = np.arange(len(d) - b + 1)
    rng = np.random.default_rng(seed)
    k = int(np.ceil(len(d) / b))
    means = np.array([np.concatenate([d[s:s + b] for s in rng.choice(starts, k)])[:len(d)].mean() for _ in range(reps)])
    return float(d.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))
