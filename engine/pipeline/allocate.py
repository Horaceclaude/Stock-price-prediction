"""'Invest my money': suggested portfolios per market (US in USD, HK in HKD), horizon and risk profile,
built from stocks only, ETFs only, or both.

Uses Eq 67 (Ledoit-Wolf correlations), Eq 68 (fractional-Kelly mean-variance with position and sector caps;
whatever is not invested stays in cash), Eq 69 (risk contributions, effective number of bets),
Eq 70 (correlated Student-t Monte Carlo of the whole amount, after trading costs) and Eq 71 (HHI).
Expected returns are the per-security Bayesian forecasts for the SAME horizon, after round-trip costs, so a
1-day portfolio is judged on 1-day numbers (it is usually all cash: costs exceed the expected gain).
Leveraged and inverse funds are never suggested: they are short-term trading tools.
"""
from __future__ import annotations

import logging
import math

import numpy as np
import pandas as pd

from ..equations import portfolio as PF
from ..equations import sizing
from .score import RATING_FACTOR

log = logging.getLogger(__name__)
HORIZONS = {"1": "Next trading day", "3": "3 trading days", "5": "1 week", "21": "1 month", "252": "1 year"}
SECTOR_CAP = {"conservative": 0.20, "balanced": 0.25, "aggressive": 0.35}
# An ETF already holds many shares, so one ETF may take a bigger slice than one stock; ETFs of the same kind
# (e.g. two S&P 500 funds) share a group limit.
ETF_LIMITS = {"conservative": {"max_weight": 0.30, "group_cap": 0.40},
              "balanced": {"max_weight": 0.40, "group_cap": 0.50},
              "aggressive": {"max_weight": 0.50, "group_cap": 0.70}}
MIN_ADV = {"US": 5e6, "HK": 2e7}   # average daily traded value (USD / HKD): keep to things you can trade easily
MAX_CANDIDATES = 60
UNIVERSES = {"stocks": "Stocks only", "etfs": "ETFs only", "both": "Stocks and ETFs"}


def _inputs(r: dict, h: str):
    if h == "252":
        fc = r["forecast"]
        cost = fc.get("round_trip_cost", 0.0)
        si = r["sizing_inputs"]
        return fc["expected_total_return"], math.sqrt(si["sigma2"]), si["param_var"], cost, fc["risk_free"]
    st = (r.get("short_term") or {}).get("horizons", {}).get(h)
    if not st:
        return None
    cost = r["short_term"]["round_trip_cost"]
    return st["expected_gross"], math.sqrt(st["sizing"]["sigma2"]), st["sizing"]["param_var"], cost, r["forecast"]["risk_free"]


def _limit(r: dict, prof: str) -> tuple[float, str, float]:
    """(position limit, group key, group limit) for one holding."""
    if r.get("is_etf"):
        lim = ETF_LIMITS[prof]
        return lim["max_weight"], "ETF: " + str((r.get("etf") or {}).get("category") or "other"), lim["group_cap"]
    sec = r.get("sector") or "Mixed / unclear"
    # an unknown sector is not one big sector: each unclear stock is its own group for the cap
    return sizing.PROFILES[prof]["max_weight"], (sec if sec != "Mixed / unclear" else "unclear:" + r["id"]), SECTOR_CAP[prof]


def _label(r: dict) -> str:
    return "ETF: " + str((r.get("etf") or {}).get("category") or "other") if r.get("is_etf") else (r.get("sector") or "Mixed / unclear")


def eligible(results: list[dict], market: str) -> list[dict]:
    return [r for r in results if r["market"] == market and r["scorecard"]["rating"] not in ("Avoid", "Reduce")
            and r.get("stale_days", 0) <= 5 and (r["sizing_inputs"].get("adv_value") or 0) >= MIN_ADV[market]
            and not (r.get("etf") or {}).get("leveraged_inverse") and not (r.get("etf") or {}).get("covered_call")]


def build(results: list[dict], prices: dict[str, pd.Series], market: str) -> dict:
    """prices: id -> adjusted close series (for correlations)."""
    out = {"market": market, "currency": "USD" if market == "US" else "HKD", "universes": {}}
    base = eligible(results, market)
    for u, label in UNIVERSES.items():
        pool = [r for r in base if u == "both" or (u == "etfs") == bool(r.get("is_etf"))]
        out["universes"][u] = {"label": label, "n_pool": len(pool), "horizons": _build_pool(pool, prices)}
    out["horizons"] = out["universes"]["stocks"]["horizons"]  # older pages read this
    return out


def _build_pool(pool: list[dict], prices: dict) -> dict:
    res = {}
    for h, label in HORIZONS.items():
        rows, forced_rows = [], []
        for r in pool:
            x = _inputs(r, h)
            if x is None:
                continue
            mu, sig, pvar, cost, rf = x
            cash = rf * int(h) / 252
            # same rule as the single-stock calculator: Hold-rated holdings count at half strength
            ex = (mu - cost - cash) * RATING_FACTOR.get(r["scorecard"]["rating"], 0.0)
            if sig > 0:
                z = {"r": r, "mu": mu, "sig": sig, "pvar": pvar, "cost": cost, "excess": ex, "cash": cash}
                forced_rows.append(z)  # "must buy": the best available even when none beats cash after costs
                if ex > 0:
                    rows.append(z)
        rows.sort(key=lambda z: -z["excess"] / z["sig"])
        rows = rows[:MAX_CANDIDATES]
        forced_rows.sort(key=lambda z: -z["excess"] / z["sig"])
        forced_rows = forced_rows[:MAX_CANDIDATES]
        cash_h = (pool[0]["forecast"]["risk_free"] if pool else 0.0) * int(h) / 252
        hout = {"label": label, "days": int(h), "n_candidates": len(rows), "cash_return": cash_h, "profiles": {}}
        prep = _prepare(rows, prices) if len(rows) >= 3 else None
        for prof in sizing.PROFILES:
            if prep and len(prep["rows"]) >= 3:
                caps, groups, gcap = _limits(prep["rows"], prof)
                w = PF.kelly_portfolio(prep["mu_ex"], prep["cov"], sizing.PROFILES[prof]["kelly_fraction"], caps, groups,
                                       gcap, prep["pvar"])
                hout["profiles"][prof] = _describe(w, prep, cash_h, prof, caps, groups, gcap)
            else:
                hout["profiles"][prof] = _describe(np.zeros(0), None, cash_h, prof, np.zeros(0), [], {})
            hout["profiles"][prof]["forced"] = _forced(forced_rows, prices, prof, cash_h)
        res[h] = hout
    return res


def _prepare(rows: list, prices: dict) -> dict | None:
    ids = [z["r"]["id"] for z in rows]
    rets = pd.DataFrame({i: np.log(prices[i]).diff() for i in ids if i in prices}).iloc[-504:]
    keep = [i for i in ids if i in rets and rets[i].notna().sum() >= 250]
    rows = [z for z in rows if z["r"]["id"] in keep]
    if not rows:
        return None
    rets = rets[keep].fillna(0.0)
    corr = PF.ledoit_wolf_corr(rets.values)
    sig = np.array([z["sig"] for z in rows])
    return {"rows": rows, "corr": corr, "cov": np.outer(sig, sig) * corr, "mu_ex": np.array([z["excess"] for z in rows]),
            "pvar": np.array([z["pvar"] for z in rows])}


def _limits(rows: list, prof: str):
    lim = [_limit(z["r"], prof) for z in rows]
    caps = np.array([x[0] for x in lim])
    groups = [x[1] for x in lim]
    gcap = {g: c for _, g, c in lim}
    return caps, groups, gcap


def _describe(w, prep, cash_h, prof, caps, groups, gcap) -> dict:
    w = np.asarray(w, float)
    pos = sorted([i for i in range(len(w)) if w[i] > 0], key=lambda i: -w[i])
    limits = {"max_weight": sizing.PROFILES[prof]["max_weight"], "sector_cap": SECTOR_CAP[prof],
              "etf_max_weight": ETF_LIMITS[prof]["max_weight"], "etf_group_cap": ETF_LIMITS[prof]["group_cap"]}
    if not pos:
        mc = PF.portfolio_monte_carlo(np.zeros(0), np.zeros(0), np.zeros((0, 0)), np.zeros(0), cash_h)
        return {"invested": 0.0, "cash": 1.0, "positions": [], "stats": mc, "sectors": {}, "enb": 0.0, "hhi": 0.0, **limits,
                "note": "Nothing's expected return beats cash after trading costs and risk at this horizon, so the suggestion is to keep the money in cash."}
    rows, cov, corr = prep["rows"], prep["cov"], prep["corr"]
    wp = w[pos]
    cv = cov[np.ix_(pos, pos)]
    mu_g = np.array([rows[i]["mu"] for i in pos])
    costs = np.array([rows[i]["cost"] for i in pos])
    mc = PF.portfolio_monte_carlo(wp, mu_g, cv, costs, cash_h)
    rc = PF.risk_contributions(wp, cv)
    sec_w: dict = {}
    positions = []
    for i, k in enumerate(pos):
        r = rows[k]["r"]
        lab = _label(r)
        sec_w[lab] = sec_w.get(lab, 0.0) + float(wp[i])
        positions.append({"id": r["id"], "symbol": r["symbol"], "name": r["name"], "sector": lab,
                          "sector_source": r.get("sector_source"), "is_etf": bool(r.get("is_etf")),
                          "weight": float(wp[i]), "price": r["price"], "price_date": r.get("price_date"),
                          "stamp": bool((r.get("short_term") or {}).get("stamp_duty", True)), "lot": r.get("board_lot", 1),
                          "rating": r["scorecard"]["rating"], "score": r["scorecard"]["score"],
                          "expected_gross": rows[k]["mu"], "cost": rows[k]["cost"], "sigma": rows[k]["sig"],
                          "risk_share": float(rc["share"][i]), "cap": float(caps[k]), "group": groups[k],
                          "group_cap": float(gcap.get(groups[k], 1.0))})
    # correlations among the positions (same order) so the browser can re-simulate the portfolio that can
    # actually be bought after rounding to whole shares / board lots
    sub = np.asarray(corr)[np.ix_(pos, pos)]
    return {"invested": float(wp.sum()), "cash": float(1 - wp.sum()), "positions": positions, "stats": mc,
            "sectors": dict(sorted(sec_w.items(), key=lambda kv: -kv[1])), "enb": rc["enb"],
            "hhi": PF.herfindahl(list(sec_w.values())), "portfolio_sigma": rc["vol"], **limits,
            "corr": [[round(float(v), 4) for v in row] for row in sub]}


def _forced(rows: list, prices: dict, prof: str, cash_h: float) -> dict:
    """Fully invested portfolio (Eq 68 with sum w = 1). Limits are relaxed only if they make full
    investment impossible (too few holdings or sectors), and the relaxation is reported."""
    prep = _prepare(rows, prices) if len(rows) >= 2 else None
    if not prep or len(prep["rows"]) < 2:
        return {"positions": [], "note": "Not enough tradable choices for a fully invested portfolio."}
    caps, groups, gcap = _limits(prep["rows"], prof)
    relaxed = []
    n = len(caps)
    if caps.sum() < 1:
        caps = np.maximum(caps, 1.0 / n + 1e-3)
        relaxed.append(f"per-holding limit raised to {caps.max():.0%} (only {n} suitable choices)")
    room = sum(min(gcap[g], caps[[i for i, x in enumerate(groups) if x == g]].sum()) for g in set(groups))
    if room < 1:
        gcap = {g: 1.0 for g in gcap}
        relaxed.append("sector limit removed (not enough different sectors)")
    w = PF.kelly_portfolio(prep["mu_ex"], prep["cov"], sizing.PROFILES[prof]["kelly_fraction"], caps, groups, gcap,
                           prep["pvar"], fully_invested=True)
    d = _describe(w, prep, cash_h, prof, caps, groups, gcap)
    d["relaxed"] = relaxed
    d["expected_beats_cash"] = bool(d["stats"]["expected"] > cash_h) if d.get("stats") else False
    return d
