"""Honest forecast evaluation.

Eq 33 Out-of-sample R^2 (Campbell & Thompson 2008) and Diebold-Mariano (1995) test
Eq 57 Kupiec (1995) proportion-of-failures coverage test
Eq 58 Pinball (quantile) loss
Eq 59 Deflated Sharpe ratio (Bailey & Lopez de Prado 2014)
Eq 60 Newey-West (1987) HAC standard errors for overlapping 12-month returns
"""
from __future__ import annotations

import numpy as np
from scipy import stats

EULER_GAMMA = 0.5772156649015329


# ---------------------------------------------------------------- Eq 60
def newey_west_var_of_mean(x, lags: int) -> float:
    """V = (G_0 + 2 sum_{l=1..L} (1 - l/(L+1)) G_l) / T  for the sample mean of x."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    T = len(x)
    if T < 3:
        return np.nan
    e = x - x.mean()
    lrv = e @ e / T
    for lag in range(1, min(lags, T - 1) + 1):
        w = 1.0 - lag / (lags + 1.0)
        lrv += 2.0 * w * (e[lag:] @ e[:-lag]) / T
    return float(max(lrv, 1e-300) / T)


def nw_tstat(x, lags: int) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return np.nan
    return float(x.mean() / np.sqrt(newey_west_var_of_mean(x, lags)))


# ---------------------------------------------------------------- Eq 33
def r2_oos(actual, predicted, benchmark) -> float:
    """R^2_OS = 1 - sum (r - r_hat)^2 / sum (r - r_bar)^2 (benchmark = historical-mean forecast)."""
    a, p, b = (np.asarray(v, float) for v in (actual, predicted, benchmark))
    ok = np.isfinite(a) & np.isfinite(p) & np.isfinite(b)
    if ok.sum() < 20:
        return np.nan
    den = np.sum((a[ok] - b[ok]) ** 2)
    return float(1 - np.sum((a[ok] - p[ok]) ** 2) / den) if den > 0 else np.nan


def diebold_mariano(err_model, err_bench, h: int = 12) -> dict:
    """d_t = e_bench^2 - e_model^2 ; DM = mean(d) / sqrt(NW var). Positive DM => model better."""
    e1, e2 = np.asarray(err_model, float), np.asarray(err_bench, float)
    ok = np.isfinite(e1) & np.isfinite(e2)
    d = e2[ok] ** 2 - e1[ok] ** 2
    if len(d) < 20:
        return {"dm": np.nan, "pvalue": np.nan}
    dm = d.mean() / np.sqrt(newey_west_var_of_mean(d, max(h - 1, 0)))
    return {"dm": float(dm), "pvalue": float(2 * (1 - stats.norm.cdf(abs(dm))))}


# ---------------------------------------------------------------- Eq 57
def kupiec_pof(n_obs: int, n_fail: int, p_expected: float) -> dict:
    """LR = -2 ln[(1-p)^(T-x) p^x] + 2 ln[(1-x/T)^(T-x) (x/T)^x] ~ chi2(1)."""
    T, x, p = int(n_obs), int(n_fail), float(p_expected)
    if T <= 0:
        return {"lr": np.nan, "pvalue": np.nan, "fail_rate": np.nan}
    phat = x / T

    def ll(prob):
        prob = min(max(prob, 1e-12), 1 - 1e-12)
        return (T - x) * np.log(1 - prob) + x * np.log(prob)

    lr = -2 * (ll(p) - ll(phat))
    return {"lr": float(lr), "pvalue": float(1 - stats.chi2.cdf(lr, 1)), "fail_rate": float(phat),
            "expected_rate": p, "n": T, "pass": bool(1 - stats.chi2.cdf(lr, 1) > 0.05)}


# ---------------------------------------------------------------- Eq 58
def pinball_loss(y, q_pred, tau: float) -> float:
    """L_tau(y, q) = (tau - 1{y < q}) (y - q), averaged."""
    y, q = np.asarray(y, float), np.asarray(q_pred, float)
    ok = np.isfinite(y) & np.isfinite(q)
    u = y[ok] - q[ok]
    return float(np.mean(np.maximum(tau * u, (tau - 1) * u))) if ok.any() else np.nan


# ---------------------------------------------------------------- Eq 59
def probabilistic_sharpe(sr_hat: float, sr_benchmark: float, T: int, skew: float, kurt: float) -> float:
    """PSR = Phi((SR - SR*) sqrt(T-1) / sqrt(1 - g3 SR + (g4 - 1)/4 SR^2)); SR per period, kurt non-excess."""
    den = 1 - skew * sr_hat + (kurt - 1) / 4 * sr_hat**2
    if T < 3 or den <= 0:
        return np.nan
    return float(stats.norm.cdf((sr_hat - sr_benchmark) * np.sqrt(T - 1) / np.sqrt(den)))


def deflated_sharpe(returns, sr_trials) -> dict:
    """DSR = PSR evaluated at SR_0, the Sharpe ratio expected from the best of N unskilled trials:
    SR_0 = sqrt(V[SR]) ((1-g) Phi^-1(1-1/N) + g Phi^-1(1-1/(N e)))."""
    r = np.asarray(returns, float)
    r = r[np.isfinite(r)]
    trials = np.asarray([s for s in sr_trials if np.isfinite(s)], float)
    if len(r) < 12 or r.std(ddof=1) == 0:
        return {"dsr": np.nan}
    sr = r.mean() / r.std(ddof=1)
    n = max(len(trials), 1)
    if n > 1 and trials.var(ddof=1) > 0:
        v = trials.var(ddof=1)
        sr0 = np.sqrt(v) * ((1 - EULER_GAMMA) * stats.norm.ppf(1 - 1 / n)
                            + EULER_GAMMA * stats.norm.ppf(1 - 1 / (n * np.e)))
    else:
        sr0 = 0.0
    dsr = probabilistic_sharpe(sr, sr0, len(r), float(stats.skew(r)), float(stats.kurtosis(r, fisher=False)))
    return {"dsr": dsr, "sr_per_period": float(sr), "sr0": float(sr0), "n_trials": int(n), "T": int(len(r))}
