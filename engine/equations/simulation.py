"""Price-path models.

Eq 25 Geometric Brownian motion (solved with Ito's lemma)
Eq 26 Merton (1976) jump-diffusion
Eq 27 Black-Scholes-Merton option price and implied-volatility inversion
Eq 28 Monte Carlo estimator, combining Eq 21/44 (GJR-GARCH-t), Eq 26 (jumps) and Eq 46 (regimes)
Eq 29 Value at Risk and Expected Shortfall
"""
from __future__ import annotations

import numpy as np
from scipy import optimize, stats

from ..keep import kept

TRADING_DAYS = 252


# ---------------------------------------------------------------- Eq 25
def gbm_quantiles(s0, mu_log_annual, sigma_annual, years, qs) -> dict:
    """S_T = S_0 exp((mu - sigma^2/2) T + sigma W_T); here mu_log = mu - sigma^2/2 is supplied directly."""
    z = stats.norm.ppf(np.asarray(qs))
    vals = s0 * np.exp(mu_log_annual * years + sigma_annual * np.sqrt(years) * z)
    return {f"{q:g}": float(v) for q, v in zip(qs, vals)}


# ---------------------------------------------------------------- Eq 27
def bsm_price(s, k, t, r, sigma, q=0.0, call=True):
    """C = S e^{-qT} N(d1) - K e^{-rT} N(d2);  P = K e^{-rT} N(-d2) - S e^{-qT} N(-d1)."""
    if t <= 0 or sigma <= 0:
        return max(0.0, (s - k) if call else (k - s))
    d1 = (np.log(s / k) + (r - q + 0.5 * sigma**2) * t) / (sigma * np.sqrt(t))
    d2 = d1 - sigma * np.sqrt(t)
    if call:
        return s * np.exp(-q * t) * stats.norm.cdf(d1) - k * np.exp(-r * t) * stats.norm.cdf(d2)
    return k * np.exp(-r * t) * stats.norm.cdf(-d2) - s * np.exp(-q * t) * stats.norm.cdf(-d1)


def implied_vol(price, s, k, t, r, q=0.0, call=True):
    """Invert Eq 27 for sigma (Brent root-finding). Returns nan when no-arbitrage bounds are violated."""
    if not all(np.isfinite([price, s, k, t, r])) or price <= 0 or t <= 0:
        return np.nan
    intrinsic = max(0.0, (s * np.exp(-q * t) - k * np.exp(-r * t)) if call else (k * np.exp(-r * t) - s * np.exp(-q * t)))
    if price <= intrinsic + 1e-10:
        return np.nan
    f = lambda v: bsm_price(s, k, t, r, v, q, call) - price  # noqa: E731
    try:
        return float(optimize.brentq(f, 1e-4, 5.0, xtol=1e-7))
    except ValueError:
        return np.nan


# ---------------------------------------------------------------- Eq 26
def merton_jump_estimate(std_resid, daily_returns, cond_vol, threshold: float = 3.5) -> dict:
    """Identify jumps as days where the GARCH-standardised return exceeds `threshold`;
    lambda = jumps per year, ln J ~ N(mu_J, sigma_J)."""
    z = np.asarray(std_resid, float)
    r = np.asarray(daily_returns, float)[-len(z):]
    mask = np.abs(z) > threshold
    years = len(z) / TRADING_DAYS
    n = int(mask.sum())
    if years <= 0:
        return {"lambda": 0.0, "mu_j": 0.0, "sigma_j": 0.0, "n_jumps": 0}
    lam = n / years
    if n >= 3:
        jr = r[mask]
        return {"lambda": float(lam), "mu_j": float(np.mean(jr)), "sigma_j": float(np.std(jr, ddof=1)), "n_jumps": n}
    return {"lambda": float(lam), "mu_j": 0.0, "sigma_j": float(np.std(r) * threshold) if n else 0.0, "n_jumps": n}


# ---------------------------------------------------------------- Eq 28
@kept
def monte_carlo_1y(
    s0: float,
    target_mu_log: float,
    target_var: float,
    garch: dict | None = None,
    jumps: dict | None = None,
    regimes: dict | None = None,
    dividend_yield: float = 0.0,
    horizon_days: int = TRADING_DAYS,
    n_paths: int = 20000,
    seed: int = 7,
) -> dict:
    """Simulate daily log returns with GJR-GARCH-t dynamics, Merton jumps and Markov regimes,
    then centre and scale the horizon distribution so that its mean equals the Bayesian
    posterior log return and its variance equals the combined volatility forecast.

    Price = S_0 exp(R_t - q t): the forecast is for the share price, so expected dividends
    (continuous yield q) are removed from the total-return paths.
    """
    rng = np.random.default_rng(seed)
    n, T = n_paths, horizon_days
    sig_daily = np.sqrt(target_var / T)

    # regime chain (Eq 46): converts weekly transition probabilities to daily ones
    if regimes and regimes.get("ok"):
        Pw = np.array(regimes["transition"])
        stay = np.clip(np.diag(Pw), 1e-6, 1 - 1e-6) ** (1 / 5)
        sig_r = np.array(regimes["sigma"])
        stat_s = regimes.get("stationary_stress", 0.2)
        mean_var = (1 - stat_s) * sig_r[0] ** 2 + stat_s * sig_r[1] ** 2
        mult = sig_r / np.sqrt(mean_var)
        state = (rng.random(n) < regimes.get("p_stress_now", 0.0)).astype(int)
    else:
        stay = None
        mult = np.array([1.0, 1.0])
        state = np.zeros(n, dtype=int)

    # GARCH dynamics (Eq 21 + Eq 44)
    use_garch = bool(garch and garch.get("ok"))
    if use_garch:
        omega, alpha, gamma, beta = garch["omega"], garch["alpha"], garch.get("gamma", 0.0), garch["beta"]
        # at least 4 degrees of freedom: below that the t distribution has infinite kurtosis, and a year of
        # compounding produces a few absurd paths (fitted values near 3 occur for stocks with one huge day)
        nu = max(garch.get("nu") or 1e6, 4.0)
        h = np.full(n, garch["next_var_daily"])
    else:
        nu = 1e6
        h = np.full(n, sig_daily**2)
    t_scale = np.sqrt(nu / (nu - 2)) if nu < 1e5 else 1.0

    lam = (jumps or {}).get("lambda", 0.0) / TRADING_DAYS
    mu_j = (jumps or {}).get("mu_j", 0.0)
    sd_j = (jumps or {}).get("sigma_j", 0.0)

    cum = np.zeros(n)
    running_max = np.zeros(n)
    max_dd = np.zeros(n)
    checkpoints = {}
    for t in range(1, T + 1):
        z = rng.standard_t(nu, n) / t_scale if nu < 1e5 else rng.standard_normal(n)
        base = np.sqrt(h) * z          # the GARCH shock
        eps = base * mult[state]       # scaled up or down by the calm / stressed regime
        r = eps
        if lam > 0:
            k = rng.poisson(lam, n)
            has = k > 0
            if has.any():
                r = r + np.where(has, rng.normal(mu_j * k, sd_j * np.sqrt(np.maximum(k, 1))), 0.0)
        if use_garch:
            # the GARCH variance is driven by its own shock only: feeding the regime boost back into it would
            # count the same stress twice and make stressed paths explode
            h = omega + (alpha + gamma * (base < 0)) * base**2 + beta * h
            h = np.minimum(h, 25 * sig_daily**2 + 1e-12)
        if stay is not None:
            flip = rng.random(n) > stay[state]
            state = np.where(flip, 1 - state, state)
        cum += r
        running_max = np.maximum(running_max, cum)
        max_dd = np.minimum(max_dd, cum - running_max)
        if t % 21 == 0 or t == T:
            checkpoints[t] = cum.copy()

    # Robust centring and scaling: the most extreme 0.1% of paths on each side are pulled in to the 0.1% / 99.9%
    # levels before the spread is matched to the volatility forecast. A few astronomically large simulated paths
    # (very fat-tailed shocks compounding for a year) would otherwise squeeze every normal path toward the
    # centre, or dominate an average.
    final = tame(checkpoints[T])
    m, sd = final.mean(), final.std()
    scale = np.sqrt(target_var) / sd if sd > 0 else 1.0
    qs = [0.025, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.975]
    fan = []
    for t, x in sorted(checkpoints.items()):
        frac = t / T
        xw = tame(x)
        adj = (xw - xw.mean()) * scale + target_mu_log * frac - dividend_yield * frac
        fan.append({"day": t, **{f"q{int(q * 1000)}": float(s0 * np.exp(np.quantile(adj, q))) for q in qs}})
    total_log = (final - m) * scale + target_mu_log
    price_log = total_log - dividend_yield
    total_ret = np.exp(total_log) - 1.0
    prices = s0 * np.exp(price_log)
    # The expected (average) return is the model's own: exp(mu + var/2) - 1, i.e. the required return plus the
    # tested views (Eq 31). Averaging simulated paths instead would let a few extreme paths decide it.
    exp_tr = float(np.expm1(target_mu_log + 0.5 * target_var))
    return {
        "n_paths": n,
        "price_quantiles": {f"{q:g}": float(np.quantile(prices, q)) for q in qs},
        "expected_price": float(s0 * np.exp(target_mu_log - dividend_yield + 0.5 * target_var)),
        "expected_total_return": exp_tr,
        "median_total_return": float(np.median(total_ret)),
        "expected_price_return": float(np.expm1(target_mu_log - dividend_yield + 0.5 * target_var)),
        "prob_price_up": float(np.mean(prices > s0)),
        "total_return_sample": total_ret,
        "max_drawdown_median": float(np.median(np.exp(max_dd * scale) - 1.0)),
        "max_drawdown_p10": float(np.quantile(np.exp(max_dd * scale) - 1.0, 0.1)),
        "fan": fan,
        "skew": float(stats.skew(total_log)),
        "excess_kurtosis": float(stats.kurtosis(total_log)),
    }


def tame(x, q: float = 0.001) -> np.ndarray:
    """Pull the most extreme q share of simulated outcomes on each side in to the q / 1-q quantiles."""
    x = np.asarray(x, float)
    lo, hi = np.quantile(x, [q, 1 - q])
    return np.clip(x, lo, hi)


# ---------------------------------------------------------------- Eq 29
def var_es_from_sample(returns, alpha: float = 0.99) -> dict:
    """Historical / simulated VaR and ES of a return sample (positive numbers = losses)."""
    x = np.sort(np.asarray(returns, float))
    x = x[np.isfinite(x)]
    if len(x) < 50:
        return {"var": np.nan, "es": np.nan}
    q = np.quantile(x, 1 - alpha)
    return {"var": float(-q), "es": float(-x[x <= q].mean())}


def var_es_normal(mu, sigma, alpha: float = 0.99) -> dict:
    """VaR_a = -(mu + sigma Phi^-1(1-a)) ;  ES_a = -mu + sigma phi(Phi^-1(a)) / (1-a)."""
    z = stats.norm.ppf(alpha)
    return {"var": float(-(mu - sigma * z)), "es": float(-mu + sigma * stats.norm.pdf(z) / (1 - alpha))}
