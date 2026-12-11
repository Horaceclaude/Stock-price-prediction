"""Accounting quality and earnings signals.

Eq 11 Piotroski (2000) F-score
Eq 12 Altman Z-score (Z for manufacturers, Z'' for non-manufacturers)
Eq 13 Beneish (1999) M-score
Eq 14 Standardised unexpected earnings (Bernard & Thomas 1989)
Eq 38 Cross-sectional earnings forecast (Hou, van Dijk & Zhang 2012)
Eq 42 Sloan (1996) accruals
Eq 43 Novy-Marx (2013) gross profitability
"""
from __future__ import annotations

import numpy as np
from scipy import stats
import pandas as pd


def _v(d: dict, k: str):
    x = d.get(k) if d else None
    return float(x) if x is not None and np.isfinite(x) else np.nan


def _ok(*xs) -> bool:
    return all(np.isfinite(x) for x in xs)


# ---------------------------------------------------------------- Eq 11
def piotroski_f(cur: dict, prev: dict, prev2: dict | None = None) -> dict:
    """Nine binary signals (Piotroski 2000); returns score, number of signals that could be evaluated, details.
    As in the paper, ROA and asset turnover are scaled by beginning-of-year total assets (so this year's by last
    year-end's, last year's by the year-end before) and leverage is long-term debt over average total assets;
    when the year before last is missing, year-end assets are used for both years so they stay comparable.
    Equity issuance is read from the share count (more than 0.5% more shares = new equity issued)."""
    ta, ta_p, ta_pp = _v(cur, "total_assets"), _v(prev, "total_assets"), _v(prev2 or {}, "total_assets")
    ni, ni_p = _v(cur, "net_income"), _v(prev, "net_income")
    cfo = _v(cur, "cfo")
    tests = {}
    beginning = _ok(ta_p, ta_pp) and ta_p > 0 and ta_pp > 0
    base, base_p = (ta_p, ta_pp) if beginning else (ta, ta_p)
    roa = ni / base if _ok(ni, base) and base > 0 else np.nan
    roa_p = ni_p / base_p if _ok(ni_p, base_p) and base_p > 0 else np.nan
    if _ok(roa):
        tests["roa_positive"] = roa > 0
    if _ok(cfo):
        tests["cfo_positive"] = cfo > 0
    if _ok(roa, roa_p):
        tests["roa_improving"] = roa > roa_p
    if _ok(cfo, ni):
        tests["cfo_exceeds_net_income"] = cfo > ni
    ltd, ltd_p = _v(cur, "long_term_debt"), _v(prev, "long_term_debt")
    if not _ok(ltd, ltd_p):                                       # long-term debt not reported: total debt
        ltd, ltd_p = _v(cur, "total_debt"), _v(prev, "total_debt")
    avg, avg_p = (ta + ta_p) / 2 if _ok(ta, ta_p) else ta, (ta_p + ta_pp) / 2 if _ok(ta_p, ta_pp) else ta_p
    if _ok(ltd, ltd_p, avg, avg_p) and avg > 0 and avg_p > 0:
        tests["leverage_falling"] = ltd / avg < ltd_p / avg_p
    ca, cl, ca_p, cl_p = _v(cur, "current_assets"), _v(cur, "current_liabilities"), _v(prev, "current_assets"), _v(prev, "current_liabilities")
    if _ok(ca, cl, ca_p, cl_p) and cl > 0 and cl_p > 0:
        tests["current_ratio_rising"] = ca / cl > ca_p / cl_p
    sh, sh_p = _v(cur, "shares_outstanding"), _v(prev, "shares_outstanding")
    if _ok(sh, sh_p) and sh_p > 0:
        tests["no_new_shares"] = sh <= sh_p * 1.005
    rev, rev_p = _v(cur, "revenue"), _v(prev, "revenue")
    gp, gp_p = _v(cur, "gross_profit"), _v(prev, "gross_profit")
    if _ok(gp, gp_p, rev, rev_p) and rev > 0 and rev_p > 0:
        tests["gross_margin_rising"] = gp / rev > gp_p / rev_p
    if _ok(rev, rev_p, base, base_p) and base > 0 and base_p > 0:
        tests["asset_turnover_rising"] = rev / base > rev_p / base_p
    score = int(sum(tests.values()))
    n = len(tests)
    return {"score": score, "n_tests": n, "score_9": (score / n * 9.0) if n >= 5 else np.nan,
            "tests": {k: bool(v) for k, v in tests.items()}, "assets_basis": "beginning of year" if beginning else "year end"}


# ---------------------------------------------------------------- Eq 12
def altman_z(cur: dict, market_equity: float, manufacturer: bool) -> dict:
    ta = _v(cur, "total_assets")
    tl = _v(cur, "total_liabilities")
    if not _ok(ta, tl) or ta <= 0 or tl <= 0:
        return {"z": np.nan, "zone": None, "variant": None}
    wc = _v(cur, "current_assets") - _v(cur, "current_liabilities")
    re_ = _v(cur, "retained_earnings")
    ebit = _v(cur, "operating_income")
    sales = _v(cur, "revenue")
    eq = _v(cur, "equity")
    # every ratio must be reported: setting a missing working capital or retained earnings to zero (as this
    # function once did) pulls Z down and can show a false "distress" warning
    if not (np.isfinite(wc) and np.isfinite(re_) and np.isfinite(ebit)):
        return {"z": np.nan, "zone": None, "variant": None}
    x1, x2, x3 = wc / ta, re_ / ta, ebit / ta
    if manufacturer and np.isfinite(market_equity) and np.isfinite(sales):
        z = 1.2 * x1 + 1.4 * x2 + 3.3 * x3 + 0.6 * market_equity / tl + 1.0 * sales / ta
        zone = "safe" if z > 2.99 else ("grey" if z >= 1.81 else "distress")
        return {"z": float(z), "zone": zone, "variant": "Z (manufacturer)"}
    x4 = eq / tl if np.isfinite(eq) else np.nan
    if not np.isfinite(x4):
        return {"z": np.nan, "zone": None, "variant": None}
    z = 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4
    zone = "safe" if z > 2.6 else ("grey" if z >= 1.1 else "distress")
    return {"z": float(z), "zone": zone, "variant": "Z'' (non-manufacturer)"}


# ---------------------------------------------------------------- Eq 13
def beneish_m(cur: dict, prev: dict) -> dict:
    """M = -4.84 + 0.92 DSRI + 0.528 GMI + 0.404 AQI + 0.892 SGI + 0.115 DEPI - 0.172 SGAI
           + 4.679 TATA - 0.327 LVGI. Missing ratios are set to their neutral value (1, or 0 for TATA)."""
    s, s_p = _v(cur, "revenue"), _v(prev, "revenue")
    if not _ok(s, s_p) or s <= 0 or s_p <= 0:
        return {"m": np.nan, "flag": None, "n_components": 0}
    comps = {}
    rec, rec_p = _v(cur, "receivables"), _v(prev, "receivables")
    if _ok(rec, rec_p) and rec_p > 0:
        comps["DSRI"] = (rec / s) / (rec_p / s_p)
    gp, gp_p = _v(cur, "gross_profit"), _v(prev, "gross_profit")
    if _ok(gp, gp_p) and gp > 0:
        comps["GMI"] = (gp_p / s_p) / (gp / s)
    ta, ta_p = _v(cur, "total_assets"), _v(prev, "total_assets")
    ca, ca_p = _v(cur, "current_assets"), _v(prev, "current_assets")
    ppe, ppe_p = _v(cur, "ppe"), _v(prev, "ppe")
    if _ok(ta, ta_p, ca, ca_p, ppe, ppe_p) and ta > 0 and ta_p > 0:
        den = 1 - (ca_p + ppe_p) / ta_p
        if abs(den) > 1e-6:
            comps["AQI"] = (1 - (ca + ppe) / ta) / den
    comps["SGI"] = s / s_p
    dep, dep_p = _v(cur, "da"), _v(prev, "da")
    if _ok(dep, dep_p, ppe, ppe_p) and dep > 0 and dep_p > 0:
        comps["DEPI"] = (dep_p / (dep_p + ppe_p)) / (dep / (dep + ppe))
    sga, sga_p = _v(cur, "sga"), _v(prev, "sga")
    if _ok(sga, sga_p) and sga_p > 0:
        comps["SGAI"] = (sga / s) / (sga_p / s_p)
    ni, cfo = _v(cur, "net_income"), _v(cur, "cfo")
    if _ok(ni, cfo, ta) and ta > 0:
        comps["TATA"] = (ni - cfo) / ta
    cl, cl_p = _v(cur, "current_liabilities"), _v(prev, "current_liabilities")
    td, td_p = _v(cur, "long_term_debt"), _v(prev, "long_term_debt")      # Beneish: current liabilities + LT debt
    if not _ok(td, td_p):
        td, td_p = _v(cur, "total_debt"), _v(prev, "total_debt")
    if _ok(cl, cl_p, td, td_p, ta, ta_p) and ta > 0 and ta_p > 0 and (cl_p + td_p) > 0:
        comps["LVGI"] = ((cl + td) / ta) / ((cl_p + td_p) / ta_p)
    n = len(comps)
    c = {k: comps.get(k, 0.0 if k == "TATA" else 1.0) for k in
         ["DSRI", "GMI", "AQI", "SGI", "DEPI", "SGAI", "TATA", "LVGI"]}
    m = (-4.84 + 0.92 * c["DSRI"] + 0.528 * c["GMI"] + 0.404 * c["AQI"] + 0.892 * c["SGI"]
         + 0.115 * c["DEPI"] - 0.172 * c["SGAI"] + 4.679 * c["TATA"] - 0.327 * c["LVGI"])
    if n < 5:
        return {"m": np.nan, "flag": None, "n_components": n, "components": comps}
    return {"m": float(m), "flag": bool(m > -1.78), "n_components": n,
            "components": {k: float(v) for k, v in comps.items()}}


# ---------------------------------------------------------------- Eq 14
def sue(eps: pd.Series, seasonal_lag: int, window: int) -> float:
    """SUE = (EPS_t - EPS_{t-lag}) / std(last `window` seasonal differences).
    US: quarterly EPS, lag 4, window 8.  HK: half-yearly EPS, lag 2, window 6."""
    e = pd.Series(eps, dtype=float).dropna()
    d = (e - e.shift(seasonal_lag)).dropna()
    if len(d) < max(4, window // 2):
        return np.nan
    sd = d.iloc[-window:].std(ddof=1)
    if not np.isfinite(sd) or sd <= 0:
        return np.nan
    return float(np.clip(d.iloc[-1] / sd, -10, 10))


# ---------------------------------------------------------------- Eq 42 / 43
def sloan_accruals(net_income, cfo, assets_now, assets_prev) -> float:
    """Eq 42: (NI - CFO) / average total assets."""
    if not _ok(net_income, cfo, assets_now):
        return np.nan
    avg = (assets_now + assets_prev) / 2 if np.isfinite(assets_prev) else assets_now
    return float((net_income - cfo) / avg) if avg > 0 else np.nan


def gross_profitability(revenue, cogs, gross_profit, total_assets) -> float:
    """Eq 43: (Revenue - COGS) / total assets."""
    gp = gross_profit if np.isfinite(gross_profit) else (revenue - cogs if _ok(revenue, cogs) else np.nan)
    if not _ok(gp, total_assets) or total_assets <= 0:
        return np.nan
    return float(gp / total_assets)


# ---------------------------------------------------------------- Eq 38
HVZ_COLS = ["ev", "assets", "dividends", "div_payer", "earnings", "neg_e", "accruals"]


def hvz_fit(panel: pd.DataFrame, horizon: int = 1) -> dict:
    """E_{t+h} = b0 + b1 EV + b2 A + b3 D + b4 DD + b5 E + b6 NegE + b7 AC (pooled OLS, winsorised).

    `panel` columns: id, year, HVZ_COLS, earnings. Variables are in one currency (the market's)."""
    p = panel.sort_values(["id", "year"]).copy()
    p["target"] = p.groupby("id")["earnings"].shift(-horizon)
    d = p.dropna(subset=HVZ_COLS + ["target"])
    if len(d) < 200:
        return {"ok": False}
    X = d[HVZ_COLS].astype(float).copy()
    y = d["target"].astype(float)
    for c in ["ev", "assets", "dividends", "earnings", "accruals"]:
        lo, hi = X[c].quantile([0.01, 0.99])
        X[c] = X[c].clip(lo, hi)
    lo, hi = y.quantile([0.01, 0.99])
    y = y.clip(lo, hi)
    A = np.column_stack([np.ones(len(X)), X.values])
    coef, *_ = np.linalg.lstsq(A, y.values, rcond=None)
    pred = A @ coef
    r2 = 1 - np.sum((y.values - pred) ** 2) / np.sum((y.values - y.mean()) ** 2)
    return {"ok": True, "coef": coef.tolist(), "r2": float(r2), "n": int(len(d)), "horizon": horizon}


def hvz_predict(fit: dict, row: dict) -> float:
    if not fit or not fit.get("ok"):
        return np.nan
    x = [row.get(c, np.nan) for c in HVZ_COLS]
    if not all(np.isfinite(v) for v in x):
        return np.nan
    return float(np.dot(fit["coef"], [1.0] + x))


# ---------------------------------------------------------------- Eq 83 Merton / KMV
def merton_distance_to_default(equity_value: float, equity_vol: float, debt: float, rf: float, T: float = 1.0) -> dict:
    """Merton (1974) structural model as used in Moody's KMV: the firm's assets V follow a random walk with
    volatility sigma_V; shareholders own a call option on V with strike = debt F.
        E = V N(d1) - F e^{-rT} N(d2),    sigma_E E = N(d1) sigma_V V
    Both equations are solved for V and sigma_V; then
        DD = [ln(V/F) + (r - sigma_V^2/2) T] / (sigma_V sqrt T),   PD = N(-DD)   (risk-neutral, 1 year)."""
    from scipy.optimize import fsolve

    E, sE, F = float(equity_value), float(equity_vol), float(debt)
    if not (np.isfinite(E) and np.isfinite(sE) and np.isfinite(F)) or E <= 0 or sE <= 0 or F <= 0:
        return {"ok": False}
    sqT = np.sqrt(T)

    def eqs(x):
        V, sV = np.exp(x[0]), np.exp(x[1])
        d1 = (np.log(V / F) + (rf + 0.5 * sV**2) * T) / (sV * sqT)
        d2 = d1 - sV * sqT
        return [(V * stats.norm.cdf(d1) - F * np.exp(-rf * T) * stats.norm.cdf(d2)) / E - 1.0,
                stats.norm.cdf(d1) * sV * V / (sE * E) - 1.0]

    x0 = [np.log(E + F), np.log(max(sE * E / (E + F), 1e-4))]
    sol, info, ier, _ = fsolve(eqs, x0, full_output=True)
    method = "Merton equations solved"
    if ier == 1 and np.max(np.abs(eqs(sol))) < 1e-6:
        V, sV = float(np.exp(sol[0])), float(np.exp(sol[1]))
    else:  # naive version (Bharath & Shumway 2008): asset value = equity + debt, blended volatility
        V = E + F
        sV = E / V * sE + F / V * (0.05 + 0.25 * sE)
        method = "naive approximation (Bharath & Shumway 2008)"
    dd = (np.log(V / F) + (rf - 0.5 * sV**2) * T) / (sV * sqT)
    return {"ok": True, "dd": float(dd), "pd": float(stats.norm.cdf(-dd)), "asset_value": V, "asset_vol": sV,
            "leverage": F / V, "method": method}
