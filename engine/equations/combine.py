"""Combining signals and forecasts.

Eq 31 Black-Litterman / Bayesian combination
Eq 32 Elastic-net regression (Gu, Kelly & Xiu 2020)
Eq 53 Information coefficient and the fundamental law of active management (Grinold & Kahn)
Eq 54 Fama-MacBeth (1973) cross-sectional regressions
Eq 55 Gradient-boosted regression trees (Friedman 2001)
Eq 56 Bates-Granger (1969) inverse-MSE forecast combination
Eq 66 Neural network (3 hidden layers 32-16-8, "NN3" of Gu, Kelly & Xiu 2020)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .evaluation import nw_tstat


# ---------------------------------------------------------------- Eq 53
def ic_series(panel: pd.DataFrame, feature: str, target: str, date_col: str = "date", min_n: int = 20) -> pd.Series:
    """IC_t = Spearman rank correlation(signal_t, forward return), one value per date.

    All dates at once. Average ranks are whole or half numbers, and so are their distances from the mean rank (n + 1) / 2: their sums
    of products are exact in floating point whatever the order, and the last steps are those of numpy.corrcoef. So the result is the
    same to 13 digits (on most computers to the last one) as ranking and correlating one date after the other (tests/test_equations.py)."""
    x, y = panel[feature].to_numpy(float), panel[target].to_numpy(float)
    keep = ~(np.isnan(x) | np.isnan(y) | pd.isna(panel[date_col]).to_numpy())
    if not keep.any():
        return pd.Series({}, dtype=float)
    x, y = x[keep], y[keep]
    code, days = pd.factorize(panel[date_col].to_numpy()[keep] if not isinstance(panel[date_col].dtype, pd.CategoricalDtype) else panel[date_col][keep].astype(object), sort=True)
    n = np.bincount(code)

    def centered(v):
        """The average rank within each date, minus the mean rank."""
        o = np.lexsort((v, code))
        c, w = code[o], v[o]
        new = np.r_[True, (c[1:] != c[:-1]) | (w[1:] != w[:-1])]                 # a new value or a new date
        run = np.cumsum(new) - 1
        first = np.flatnonzero(new)
        last = np.r_[first[1:], len(o)] - 1
        start = np.r_[0, np.cumsum(n)][c]                                       # where the date starts
        r = np.empty(len(o))
        r[o] = (first[run] + last[run]) / 2 - start + 1 - (n[c] + 1) / 2
        return r

    a, b = centered(x), centered(y)
    aa, bb, ab = (np.bincount(code, q) for q in (a * a, b * b, a * b))
    ok = (n >= min_n) & (aa > 0)                                                # enough stocks, and not all the same value
    with np.errstate(invalid="ignore", divide="ignore"):
        k = np.true_divide(1, n[ok] - 1)
        r = ab[ok] * k / np.sqrt(aa[ok] * k) / np.sqrt(bb[ok] * k)
    return pd.Series(np.clip(r, -1, 1), index=pd.Index(days)[ok] if ok.any() else None, dtype=float)


def ic_summary(ic: pd.Series, nw_lags: int = 11, breadth: int | None = None) -> dict:
    ic = ic.dropna()
    if len(ic) < 12:
        return {"n": int(len(ic)), "mean_ic": np.nan, "t_nw": np.nan}
    out = {"n": int(len(ic)), "mean_ic": float(ic.mean()), "icir": float(ic.mean() / ic.std(ddof=1)),
           "t_nw": nw_tstat(ic.values, nw_lags), "hit_rate": float((ic > 0).mean())}
    if breadth:
        out["ir_fundamental_law"] = float(ic.mean() * np.sqrt(breadth))  # IR ~ IC x sqrt(breadth)
    return out


# ---------------------------------------------------------------- Eq 54
def fama_macbeth(panel: pd.DataFrame, features: list[str], target: str, date_col: str = "date",
                 nw_lags: int = 11, min_n: int = 30) -> dict:
    """Each date: r_{i,t+1} = g0_t + g_t' z_{i,t} + e. Premium = mean(g_t), t-stat with Newey-West lags."""
    gammas = []
    dates = []
    for d, g in panel.groupby(date_col):
        g = g[features + [target]].dropna()
        if len(g) < max(min_n, len(features) + 5):
            continue
        X = np.column_stack([np.ones(len(g)), g[features].values])
        coef, *_ = np.linalg.lstsq(X, g[target].values, rcond=None)
        gammas.append(coef)
        dates.append(d)
    if len(gammas) < 12:
        return {"ok": False}
    G = pd.DataFrame(gammas, index=dates, columns=["const"] + features)
    return {"ok": True, "gamma_series": G, "premium": G.mean().to_dict(),
            "t_nw": {c: nw_tstat(G[c].values, nw_lags) for c in G.columns}, "n_dates": len(G)}


# ---------------------------------------------------------------- Eq 32 / 55
def fit_elastic_net(X: np.ndarray, y: np.ndarray, alpha: float = 1e-3, l1_ratio: float = 0.5):
    """min (1/2N) sum (y - X b)^2 + alpha l1_ratio |b|_1 + alpha (1 - l1_ratio)/2 |b|_2^2."""
    from sklearn.linear_model import ElasticNet

    m = ElasticNet(alpha=alpha, l1_ratio=l1_ratio, max_iter=5000)
    m.fit(X, y)
    return m


def fit_gbt(X: np.ndarray, y: np.ndarray, seed: int = 0):
    """F_m(x) = F_{m-1}(x) + eta h_m(x), shallow trees fitted to residuals; NaN-aware."""
    from sklearn.ensemble import HistGradientBoostingRegressor

    m = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=250, min_samples_leaf=200,
                                      l2_regularization=1.0, early_stopping=True, validation_fraction=0.15,
                                      n_iter_no_change=20, random_state=seed)
    m.fit(X, y)
    return m


def fit_mlp(X: np.ndarray, y: np.ndarray, seed: int = 0, max_rows: int = 100_000):
    """Eq 66: feed-forward network with ReLU layers of 32, 16 and 8 units, L2 penalty and early stopping.
    Missing inputs are set to 0 (the cross-sectional median after rank-normalization)."""
    from sklearn.neural_network import MLPRegressor

    X = np.nan_to_num(np.asarray(X, float))
    y = np.asarray(y, float)
    if len(X) > max_rows:
        idx = np.random.default_rng(seed).choice(len(X), max_rows, replace=False)
        X, y = X[idx], y[idx]
    sd = y.std() or 1.0
    m = MLPRegressor(hidden_layer_sizes=(32, 16, 8), alpha=1e-3, learning_rate_init=1e-3, batch_size=512,
                     max_iter=60, early_stopping=True, validation_fraction=0.15, n_iter_no_change=6,
                     random_state=seed)
    m.fit(X, y / sd)

    class _Scaled:
        def predict(self, Z):
            return m.predict(np.nan_to_num(np.asarray(Z, float))) * sd

    return _Scaled()


# ---------------------------------------------------------------- Eq 56
def bates_granger_weights(mse: dict) -> dict:
    """w_i = (1/MSE_i) / sum_j (1/MSE_j)."""
    inv = {k: 1.0 / v for k, v in mse.items() if v is not None and np.isfinite(v) and v > 0}
    s = sum(inv.values())
    return {k: v / s for k, v in inv.items()} if s > 0 else {}


# ---------------------------------------------------------------- Eq 31
def black_litterman(pi: np.ndarray, sigma: np.ndarray, P: np.ndarray, Q: np.ndarray, omega: np.ndarray,
                    tau: float) -> dict:
    """E[R] = [(tau S)^-1 + P' O^-1 P]^-1 [(tau S)^-1 pi + P' O^-1 Q];  posterior cov = [..]^-1."""
    ts_inv = np.linalg.inv(tau * sigma)
    o_inv = np.linalg.inv(omega)
    A = ts_inv + P.T @ o_inv @ P
    cov = np.linalg.inv(A)
    mean = cov @ (ts_inv @ pi + P.T @ o_inv @ Q)
    return {"mean": mean, "cov": cov}


def omega_from_calibration(slope: float, prior_var: float) -> float:
    """Choose the view variance so that, alone, the view moves the prior by `slope` of the gap:
    posterior = prior + slope (view - prior)  <=>  Omega = prior_var (1 - slope) / slope."""
    slope = float(np.clip(slope, 1e-4, 0.95))
    return prior_var * (1.0 - slope) / slope


def single_asset_bl(prior_mean: float, prior_var: float, views: list[dict]) -> dict:
    """Black-Litterman for one asset. Each view: {'name', 'value', 'slope'} where slope is the
    out-of-sample calibration slope of that forecast (0 = useless, 1 = fully reliable)."""
    usable = [v for v in views if v.get("value") is not None and np.isfinite(v["value"])
              and v.get("slope") is not None and np.isfinite(v["slope"]) and v["slope"] > 0]
    if not usable:
        return {"mean": prior_mean, "var": prior_var, "weights": {}}
    k = len(usable)
    P = np.ones((k, 1))
    Q = np.array([v["value"] for v in usable])
    omega = np.diag([omega_from_calibration(v["slope"], prior_var) for v in usable])
    res = black_litterman(np.array([prior_mean]), np.array([[prior_var]]), P, Q, omega, 1.0)
    prec = {v["name"]: 1.0 / omega_from_calibration(v["slope"], prior_var) for v in usable}
    tot = 1.0 / prior_var + sum(prec.values())
    weights = {"prior": (1.0 / prior_var) / tot, **{n: p / tot for n, p in prec.items()}}
    return {"mean": float(res["mean"][0]), "var": float(res["cov"][0, 0]), "weights": weights}
