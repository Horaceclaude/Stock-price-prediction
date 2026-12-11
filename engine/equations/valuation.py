"""Fundamental valuation from financial reports.

Eq 4  FCFF = EBIT(1-t) + D&A - CapEx - dNWC
Eq 5  WACC = E/V Re + D/V Rd (1-t)
Eq 6  Discounted cash flow (two-stage, growth fades to terminal)
Eq 7  Gordon growth terminal value / dividend discount model
Eq 8  Residual income model (Ohlson 1995)
Eq 9  DuPont decomposition and sustainable growth g = ROE (1 - payout)
Eq 10 Relative valuation (peer multiples)
Eq 37 ROE mean reversion  ROE_{t+k} = ROE* + rho^k (ROE_t - ROE*)   (Fama & French 2000)
Eq 39 Implied cost of capital (Gebhardt, Lee & Swaminathan 2001)
Eq 40 Implied equity risk premium (Damodaran)
Eq 41 Country risk premium (Damodaran)
"""
from __future__ import annotations

import numpy as np
from scipy import optimize

ROE_FADE_RHO = 0.62  # Fama & French (2000): profitability reverts ~38% per year -> rho ~ 0.62


def _finite(*xs) -> bool:
    return all(x is not None and np.isfinite(x) for x in xs)


# ---------------------------------------------------------------- Eq 4 / 5
def fcff(ebit, tax_rate, da, capex, delta_nwc):
    """Eq 4. capex is a positive cash outflow."""
    return ebit * (1.0 - tax_rate) + da - capex - delta_nwc


def wacc(equity_value, debt_value, cost_equity, cost_debt, tax_rate):
    """Eq 5."""
    v = equity_value + debt_value
    if v <= 0:
        return np.nan
    return equity_value / v * cost_equity + debt_value / v * cost_debt * (1.0 - tax_rate)


# ---------------------------------------------------------------- Eq 6 / 7
def gordon(cash_flow_next, r, g):
    """Eq 7: P = CF_1 / (r - g)."""
    if r - g <= 1e-4:
        return np.nan
    return cash_flow_next / (r - g)


def dcf_enterprise_value(fcff0, discount, g1, g_terminal, years: int = 10, hold_years: int = 0) -> dict:
    """Eq 6: V = sum FCFF_t/(1+WACC)^t + TV_N/(1+WACC)^N with growth fading linearly g1 -> g_terminal.
    hold_years > 0 keeps g1 for that many years first and fades over the rest (the growth-friendly variant)."""
    if not _finite(fcff0, discount, g1, g_terminal) or fcff0 <= 0 or discount - g_terminal <= 0.01:
        return {"ok": False}
    pv = 0.0
    cf = fcff0
    steps = []
    for t in range(1, years + 1):
        if hold_years > 0:
            g = g1 if t <= hold_years else g1 + (g_terminal - g1) * (t - hold_years) / max(years - hold_years, 1)
        else:
            g = g1 + (g_terminal - g1) * (t - 1) / max(years - 1, 1)
        cf *= 1.0 + g
        df = 1.0 / (1.0 + discount) ** t
        pv += cf * df
        steps.append({"year": t, "growth": g, "fcff": cf, "discount_factor": df, "pv": cf * df})
    tv = gordon(cf * (1.0 + g_terminal), discount, g_terminal)
    pv_tv = tv / (1.0 + discount) ** years
    return {"ok": True, "ev": pv + pv_tv, "pv_explicit": pv, "pv_terminal": pv_tv, "terminal_value": tv,
            "terminal_share": pv_tv / (pv + pv_tv), "steps": steps}


def value_driver_dcf(nopat0, roic0, discount, g1, g_terminal, ronic_terminal, years: int = 10, hold_years: int = 0,
                     max_reinvest: float = 0.9) -> dict:
    """Eq 6, value-driver form (McKinsey, "Valuation", ch. 3 and 14; Damodaran's fundamental growth):
    FCFF_t = NOPAT_t x (1 - g_t / RONIC_t): a company only has to reinvest what its growth needs, given the return it earns
    on new capital. RONIC fades from today's return on invested capital to `ronic_terminal` by year N, and
    TV = NOPAT_{N+1} x (1 - g / RONIC) / (WACC - g). With RONIC = WACC in the long run (the cautious choice) growth after
    year N adds no value. Unlike starting from one year's free cash flow, a heavy investment year does not make a
    fast-growing, high-return company look worthless."""
    if not _finite(nopat0, roic0, discount, g1, g_terminal, ronic_terminal) or nopat0 <= 0 or discount - g_terminal <= 0.01:
        return {"ok": False}
    if roic0 <= 0 or ronic_terminal <= 0:
        return {"ok": False}
    pv, nopat, steps = 0.0, nopat0, []
    for t in range(1, years + 1):
        if hold_years > 0:
            g = g1 if t <= hold_years else g1 + (g_terminal - g1) * (t - hold_years) / max(years - hold_years, 1)
        else:
            g = g1 + (g_terminal - g1) * (t - 1) / max(years - 1, 1)
        ronic = roic0 + (ronic_terminal - roic0) * t / years
        rr = float(np.clip(g / ronic, 0.0, max_reinvest))
        nopat *= 1.0 + g
        fcff = nopat * (1.0 - rr)
        df = 1.0 / (1.0 + discount) ** t
        pv += fcff * df
        steps.append({"year": t, "growth": g, "nopat": nopat, "return_on_new_capital": ronic, "reinvestment_rate": rr,
                      "fcff": fcff, "discount_factor": df, "pv": fcff * df})
    rr_t = float(np.clip(g_terminal / ronic_terminal, 0.0, max_reinvest))
    tv = nopat * (1.0 + g_terminal) * (1.0 - rr_t) / (discount - g_terminal)
    pv_tv = tv / (1.0 + discount) ** years
    return {"ok": True, "ev": pv + pv_tv, "pv_explicit": pv, "pv_terminal": pv_tv, "terminal_value": tv,
            "terminal_share": pv_tv / (pv + pv_tv), "terminal_reinvestment_rate": rr_t, "steps": steps}


def implied_growth(target_ev, nopat0, roic0, discount, g_terminal, ronic_terminal, years: int = 10,
                   hold_years: int = 0, lo: float = -0.5, hi: float = 1.5) -> dict:
    """Reverse DCF ("price-implied expectations": Rappaport & Mauboussin, Expectations Investing, 2001): the starting
    growth rate of operating profit after tax that makes the value-driver DCF (same path, same returns on new
    capital, same discount rate) equal to the enterprise value the market pays today. Solved with Brent's method.
    When even growth of `lo` (shrinking) is worth more than the price, or growth of `hi` is worth less, the bound is
    reported instead."""
    if not _finite(target_ev, nopat0, roic0, discount, g_terminal, ronic_terminal) or target_ev <= 0 or nopat0 <= 0:
        return {"ok": False}

    def gap(g):
        d = value_driver_dcf(nopat0, roic0, discount, g, g_terminal, ronic_terminal, years, hold_years)
        return d["ev"] - target_ev if d.get("ok") else np.nan

    f_lo, f_hi = gap(lo), gap(hi)
    if not _finite(f_lo, f_hi):
        return {"ok": False}
    if f_lo >= 0:
        return {"ok": True, "growth": lo, "bound": "below"}
    if f_hi <= 0:
        return {"ok": True, "growth": hi, "bound": "above"}
    from scipy.optimize import brentq

    g = float(brentq(gap, lo, hi, xtol=1e-9, rtol=1e-12, maxiter=200))
    return {"ok": True, "growth": g, "bound": None}


def ddm_value(dps0, cost_equity, g) -> float:
    """Eq 7 (dividend form): P0 = D1 / (r - g)."""
    if not _finite(dps0, cost_equity, g) or dps0 <= 0:
        return np.nan
    return gordon(dps0 * (1.0 + g), cost_equity, g)


# ---------------------------------------------------------------- Eq 8 / 37
def roe_path(roe0, roe_star, years: int, rho: float = ROE_FADE_RHO) -> np.ndarray:
    """Eq 37: ROE_{t+k} = ROE* + rho^k (ROE_t - ROE*)."""
    k = np.arange(1, years + 1)
    return roe_star + rho**k * (roe0 - roe_star)


def residual_income_value(book0, roe0, cost_equity, payout, roe_star, years: int = 12,
                          rho: float = ROE_FADE_RHO) -> dict:
    """Eq 8: V0 = B0 + sum (ROE_t - r) B_{t-1} / (1+r)^t, with ROE fading by Eq 37 and a
    terminal residual income that keeps decaying at the same rate rho."""
    if not _finite(book0, roe0, cost_equity, payout, roe_star) or book0 <= 0 or cost_equity <= 0:
        return {"ok": False}
    payout = float(np.clip(payout, 0.0, 1.0))
    roes = roe_path(roe0, roe_star, years, rho)
    b = book0
    pv = 0.0
    ri = 0.0
    for t, roe in enumerate(roes, start=1):
        ri = (roe - cost_equity) * b
        pv += ri / (1.0 + cost_equity) ** t
        b = b + roe * b * (1.0 - payout)
    terminal = ri * rho / (1.0 + cost_equity - rho) / (1.0 + cost_equity) ** years
    return {"ok": True, "value": book0 + pv + terminal, "pv_ri": pv, "pv_terminal": terminal}


# ---------------------------------------------------------------- Eq 9
def dupont(net_income, sales, assets, equity) -> dict:
    if not _finite(net_income, sales, assets, equity) or sales == 0 or assets == 0 or equity == 0:
        return {}
    margin, turnover, leverage = net_income / sales, sales / assets, assets / equity
    return {"net_margin": margin, "asset_turnover": turnover, "equity_multiplier": leverage,
            "roe": margin * turnover * leverage}


def sustainable_growth(roe, payout) -> float:
    """Eq 9: g = ROE x (1 - payout)."""
    if not _finite(roe, payout):
        return np.nan
    return roe * (1.0 - float(np.clip(payout, 0.0, 1.0)))


# ---------------------------------------------------------------- Eq 10
def multiple_value(metric_per_share, peer_multiple) -> float:
    """Eq 10: P_implied = peer median multiple x company metric."""
    if not _finite(metric_per_share, peer_multiple) or metric_per_share <= 0 or peer_multiple <= 0:
        return np.nan
    return metric_per_share * peer_multiple


# ---------------------------------------------------------------- Eq 39
def icc_price(r, book0, froe1, roe_star, payout, years: int = 12):
    """Residual-income price for a given discount rate r (vectorised). FROE fades linearly from
    the forecast FROE_1 to the long-run ROE* by year `years` (GLS 2001); terminal value is the
    year-T residual income as a perpetuity."""
    r = np.asarray(r, float)
    b = np.asarray(book0, float) * np.ones_like(r)
    price = b.copy()
    payout = np.clip(payout, 0.0, 1.0)
    ri = np.zeros_like(r)
    for t in range(1, years + 1):
        froe = froe1 + (roe_star - froe1) * (t - 1) / (years - 1)
        ri = (froe - r) * b
        if t < years:
            price = price + ri / (1.0 + r) ** t
        else:
            price = price + ri / (r * (1.0 + r) ** (t - 1))
        b = b * (1.0 + froe * (1.0 - payout))
    return price


def implied_cost_of_capital(price, book0, froe1, roe_star, payout, lo=0.005, hi=0.6, iters=60):
    """Eq 39: solve P_0 = B_0 + sum (FROE_t - r) B_{t-1}/(1+r)^t + TV for r by bisection.
    Works on numpy arrays (one root per stock)."""
    price = np.asarray(price, float)
    lo_arr = np.full_like(price, lo)
    hi_arr = np.full_like(price, hi)
    f_lo = icc_price(lo_arr, book0, froe1, roe_star, payout) - price
    f_hi = icc_price(hi_arr, book0, froe1, roe_star, payout) - price
    valid = np.isfinite(f_lo) & np.isfinite(f_hi) & (np.sign(f_lo) != np.sign(f_hi)) & (price > 0)
    for _ in range(iters):
        mid = 0.5 * (lo_arr + hi_arr)
        f_mid = icc_price(mid, book0, froe1, roe_star, payout) - price
        left = np.sign(f_mid) == np.sign(f_lo)
        lo_arr = np.where(left, mid, lo_arr)
        f_lo = np.where(left, f_mid, f_lo)
        hi_arr = np.where(left, hi_arr, mid)
    out = 0.5 * (lo_arr + hi_arr)
    return np.where(valid, out, np.nan)


# ---------------------------------------------------------------- Eq 40
def implied_erp(cash_yield, g_high, g_terminal, rf, years: int = 5) -> dict:
    """Eq 40: solve 1 = sum_{t<=5} cy (1+g)^t/(1+r)^t + cy (1+g)^5 (1+g_T) / ((r-g_T)(1+r)^5)."""
    if not _finite(cash_yield, g_high, g_terminal, rf) or cash_yield <= 0:
        return {"ok": False}

    def f(r):
        pv = sum(cash_yield * (1 + g_high) ** t / (1 + r) ** t for t in range(1, years + 1))
        cf_t = cash_yield * (1 + g_high) ** years * (1 + g_terminal)
        return pv + cf_t / ((r - g_terminal) * (1 + r) ** years) - 1.0

    try:
        r = optimize.brentq(f, g_terminal + 0.001, 1.0)
    except ValueError:
        return {"ok": False}
    return {"ok": True, "r": r, "erp": r - rf}


# ---------------------------------------------------------------- Eq 41
def country_risk_premium(default_spread, equity_to_bond_vol) -> float:
    """Eq 41: CRP = default spread x (sigma_equity / sigma_bond)."""
    if not _finite(default_spread, equity_to_bond_vol):
        return np.nan
    return default_spread * equity_to_bond_vol


def residual_income_value_vec(book0, roe0, cost_equity, payout, roe_star, years: int = 12,
                              rho: float = ROE_FADE_RHO) -> np.ndarray:
    """Vectorised Eq 8 + Eq 37 (same maths as residual_income_value, for whole panels at once)."""
    b = np.asarray(book0, float).copy()
    roe0 = np.asarray(roe0, float)
    re = np.asarray(cost_equity, float)
    pay = np.clip(np.asarray(payout, float), 0.0, 1.0)
    v = b.copy()
    ri = np.zeros_like(b)
    for t in range(1, years + 1):
        roe = roe_star + rho**t * (roe0 - roe_star)
        ri = (roe - re) * b
        v = v + ri / (1.0 + re) ** t
        b = b + roe * b * (1.0 - pay)
    v = v + ri * rho / (1.0 + re - rho) / (1.0 + re) ** years
    bad = ~np.isfinite(v) | (np.asarray(book0, float) <= 0) | (re <= 0)
    return np.where(bad, np.nan, v)
