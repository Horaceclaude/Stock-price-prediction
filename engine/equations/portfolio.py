"""Portfolio construction and risk.

Eq 67 Ledoit-Wolf (2004) shrinkage correlation matrix
Eq 68 Constrained mean-variance (Markowitz 1952) as a fractional-Kelly portfolio:
       max  mu'w - (1/(2f)) w'(Sigma + Omega)w   s.t. 0 <= w_i <= cap, sector sums <= cap_s, sum w <= 1
Eq 69 Euler risk contributions RC_i = w_i (Sigma w)_i / sigma_p, effective number of bets 1 / sum(share_i^2)
Eq 70 Correlated multivariate Student-t Monte Carlo of the portfolio
Eq 71 Herfindahl-Hirschman concentration index HHI = sum s_k^2
"""
from __future__ import annotations

import numpy as np
from scipy import optimize


def ledoit_wolf_corr(returns: np.ndarray) -> np.ndarray:
    """Sample correlation of standardized returns shrunk toward the identity with the Ledoit-Wolf optimal
    intensity: fewer spurious extreme correlations when there are many stocks and limited history."""
    from sklearn.covariance import LedoitWolf

    x = np.asarray(returns, float)
    x = (x - np.nanmean(x, axis=0)) / np.nanstd(x, axis=0)
    x = np.nan_to_num(x)
    lw = LedoitWolf().fit(x)
    c = lw.covariance_
    d = np.sqrt(np.diag(c))
    return c / np.outer(d, d)


def kelly_portfolio(mu, cov, kelly_fraction: float, cap, sectors=None, sector_cap=1.0,
                    param_var=None, max_total: float = 1.0, fully_invested: bool = False) -> np.ndarray:
    """Eq 68. Long-only fractional-Kelly weights with position, sector and budget limits (rest = cash).
    `cap` may be one number or one limit per asset; `sector_cap` one number or a {group: limit} dict."""
    mu = np.asarray(mu, float)
    S = np.asarray(cov, float) + (np.diag(param_var) if param_var is not None else 0.0)
    n = len(mu)
    if n == 0:
        return np.zeros(0)
    caps = np.broadcast_to(np.asarray(cap, float), (n,)).copy()
    lam = 1.0 / max(kelly_fraction, 1e-6)

    def neg(w):
        return -(mu @ w - 0.5 * lam * w @ S @ w)

    def grad(w):
        return -(mu - lam * S @ w)

    if fully_invested:  # "must buy": every dollar goes into the holdings
        cons = [{"type": "eq", "fun": lambda w: w.sum() - 1.0, "jac": lambda w: np.ones(n)}]
    else:
        cons = [{"type": "ineq", "fun": lambda w: max_total - w.sum(), "jac": lambda w: -np.ones(n)}]
    if sectors is not None:
        sectors = np.asarray(sectors)
        for g in np.unique(sectors):
            m = (sectors == g).astype(float)
            c = sector_cap.get(g, 1.0) if isinstance(sector_cap, dict) else sector_cap
            cons.append({"type": "ineq", "fun": lambda w, m=m, c=c: c - m @ w, "jac": lambda w, m=m: -m})
    w0 = np.minimum(caps, max_total / n) * 0.5
    res = optimize.minimize(neg, w0, jac=grad, bounds=[(0.0, float(c)) for c in caps], constraints=cons, method="SLSQP",
                            options={"maxiter": 500, "ftol": 1e-12})
    w = np.clip(res.x, 0.0, caps)
    w[w < 0.005] = 0.0  # positions under 0.5% are not worth the trading cost
    if fully_invested and w.sum() > 0:
        w = w / w.sum()
    elif w.sum() > max_total:
        w *= max_total / w.sum()
    return w


def risk_contributions(w, cov) -> dict:
    """Eq 69. Share of portfolio volatility coming from each position; effective number of bets."""
    w = np.asarray(w, float)
    S = np.asarray(cov, float)
    var = float(w @ S @ w)
    if var <= 0:
        return {"vol": 0.0, "share": np.zeros_like(w), "enb": 0.0}
    rc = w * (S @ w) / np.sqrt(var)
    share = rc / rc.sum()
    pos = share[share > 0]
    return {"vol": float(np.sqrt(var)), "share": share, "enb": float(1.0 / np.sum(pos**2)) if len(pos) else 0.0}


def herfindahl(weights) -> float:
    """Eq 71. HHI of (sector) weights, normalized to the invested part: 1 = everything in one group."""
    w = np.asarray([x for x in weights if x > 0], float)
    if w.sum() <= 0:
        return 0.0
    s = w / w.sum()
    return float(np.sum(s**2))


def portfolio_monte_carlo(w, mu, cov, costs, cash_return: float, nu: float = 5.0, n: int = 20000,
                          seed: int = 11) -> dict:
    """Eq 70. Simulate correlated Student-t returns (fat tails, joint crashes) for the positions;
    the uninvested part earns cash_return. Returns are for the whole amount, after trading costs."""
    w = np.asarray(w, float)
    k = len(w)
    rng = np.random.default_rng(seed)
    if k == 0 or w.sum() <= 0:
        r = np.full(n, cash_return)
    else:
        L = np.linalg.cholesky(np.asarray(cov) + 1e-12 * np.eye(k))
        z = rng.standard_normal((n, k)) @ L.T
        g = rng.chisquare(nu, n) / nu
        t = z / np.sqrt(g)[:, None] * np.sqrt((nu - 2) / nu)  # unit-variance multivariate t
        R = np.asarray(mu)[None, :] + t
        r = np.maximum(R - np.asarray(costs), -1.0) @ w + (1 - w.sum()) * cash_return      # a holding can lose at most what was paid for it
    q = [0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99]
    srt = np.sort(r)
    var95, var99 = -np.quantile(r, 0.05), -np.quantile(r, 0.01)
    return {"expected": float(r.mean()), "quantiles": {f"{x:g}": float(np.quantile(r, x)) for x in q},
            "prob_gain": float(np.mean(r > 0)), "prob_beat_cash": float(np.mean(r > cash_return)),
            "var_95": float(var95), "var_99": float(var99),
            "es_95": float(-srt[: max(1, int(0.05 * n))].mean()), "es_99": float(-srt[: max(1, int(0.01 * n))].mean())}
