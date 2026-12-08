"""'Invest my money': suggested portfolios per market (US in USD, HK in HKD), horizon and risk profile.

Uses Eq 67 (Ledoit-Wolf correlations), Eq 68 (fractional-Kelly mean-variance with stock and sector caps;
whatever is not invested stays in cash), Eq 69 (risk contributions, effective number of bets),
Eq 70 (correlated Student-t Monte Carlo of the whole amount, after trading costs) and Eq 71 (HHI).
Expected returns are the per-stock Bayesian forecasts for the SAME horizon, after round-trip costs, so a
1-day portfolio is judged on 1-day numbers (it is usually all cash: costs exceed the expected gain).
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
MIN_ADV = {"US": 5e6, "HK": 2e7}   # average daily traded value (USD / HKD): keep to stocks you can trade easily
MAX_CANDIDATES = 60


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


def build(results: list[dict], prices: dict[str, pd.Series], market: str) -> dict:
    """prices: id -> adjusted close series (for correlations)."""
    out = {"market": market, "currency": "USD" if market == "US" else "HKD", "horizons": {}}
    pool = [r for r in results if r["market"] == market and r["scorecard"]["rating"] not in ("Avoid", "Reduce")
            and r.get("stale_days", 0) <= 5 and (r["sizing_inputs"].get("adv_value") or 0) >= MIN_ADV[market]]
    for h, label in HORIZONS.items():
        rows = []
        for r in pool:
            x = _inputs(r, h)
            if x is None:
                continue
            mu, sig, pvar, cost, rf = x
            cash = rf * int(h) / 252
            # same rule as the single-stock calculator: Hold-rated stocks count at half strength
            ex = (mu - cost - cash) * RATING_FACTOR.get(r["scorecard"]["rating"], 0.0)
            if ex > 0 and sig > 0:
                rows.append({"r": r, "mu": mu, "sig": sig, "pvar": pvar, "cost": cost, "excess": ex, "cash": cash})
        rows.sort(key=lambda z: -z["excess"] / z["sig"])
        rows = rows[:MAX_CANDIDATES]
        # "must buy": the best available stocks even when none is expected to beat cash after costs
        forced_rows = []
        for r in pool:
            x = _inputs(r, h)
            if x is None:
                continue
            mu, sig, pvar, cost, rf = x
            if sig > 0:
                forced_rows.append({"r": r, "mu": mu, "sig": sig, "pvar": pvar, "cost": cost, "cash": rf * int(h) / 252,
                                    "excess": (mu - cost - rf * int(h) / 252) * RATING_FACTOR.get(r["scorecard"]["rating"], 0.0)})
        forced_rows.sort(key=lambda z: -z["excess"] / z["sig"])
        forced_rows = forced_rows[:MAX_CANDIDATES]
        cash_h = (pool[0]["forecast"]["risk_free"] if pool else 0.0) * int(h) / 252
        hout = {"label": label, "days": int(h), "n_candidates": len(rows), "cash_return": cash_h, "profiles": {}}
        if len(rows) >= 3:
            ids = [z["r"]["id"] for z in rows]
            rets = pd.DataFrame({i: np.log(prices[i]).diff() for i in ids if i in prices}).iloc[-504:]
            keep = [i for i in ids if i in rets and rets[i].notna().sum() >= 250]
            rows = [z for z in rows if z["r"]["id"] in keep]
            rets = rets[keep].fillna(0.0)
            if len(rows) >= 3:
                corr = PF.ledoit_wolf_corr(rets.values)
                sig = np.array([z["sig"] for z in rows])
                cov = np.outer(sig, sig) * corr
                mu_ex = np.array([z["excess"] for z in rows])
                pvar = np.array([z["pvar"] for z in rows])
                secs = [z["r"].get("sector") or "Mixed / unclear" for z in rows]
                # an unknown sector is not one big sector: each unclear stock is its own group for the cap
                groups = [s if s != "Mixed / unclear" else "unclear:" + z["r"]["id"] for s, z in zip(secs, rows)]
                for prof, pp in sizing.PROFILES.items():
                    w = PF.kelly_portfolio(mu_ex, cov, pp["kelly_fraction"], pp["max_weight"], groups, SECTOR_CAP[prof], pvar)
                    hout["profiles"][prof] = _describe(w, rows, cov, secs, cash_h, prof, corr)
        for prof in sizing.PROFILES:
            hout["profiles"].setdefault(prof, _describe(np.zeros(0), [], np.zeros((0, 0)), [], cash_h, prof, None))
            hout["profiles"][prof]["forced"] = _forced(forced_rows, prices, prof, cash_h)
        out["horizons"][h] = hout
    return out


def _describe(w, rows, cov, secs, cash_h, prof, corr) -> dict:
    w = np.asarray(w, float)
    pos = sorted([i for i in range(len(w)) if w[i] > 0], key=lambda i: -w[i])
    limits = {"max_weight": sizing.PROFILES[prof]["max_weight"], "sector_cap": SECTOR_CAP[prof]}
    if not pos:
        mc = PF.portfolio_monte_carlo(np.zeros(0), np.zeros(0), np.zeros((0, 0)), np.zeros(0), cash_h)
        return {"invested": 0.0, "cash": 1.0, "positions": [], "stats": mc, "sectors": {}, "enb": 0.0, "hhi": 0.0, **limits,
                "note": "No stock's expected return beats cash after trading costs and risk at this horizon, so the suggestion is to keep the money in cash."}
    wp = w[pos]
    cv = cov[np.ix_(pos, pos)]
    mu_g = np.array([rows[i]["mu"] for i in pos])
    costs = np.array([rows[i]["cost"] for i in pos])
    mc = PF.portfolio_monte_carlo(wp, mu_g, cv, costs, cash_h)
    rc = PF.risk_contributions(wp, cv)
    sec_w: dict = {}
    for i, k in enumerate(pos):
        sec_w[secs[k]] = sec_w.get(secs[k], 0.0) + float(wp[i])
    positions = []
    for i, k in enumerate(pos):
        r = rows[k]["r"]
        positions.append({"id": r["id"], "symbol": r["symbol"], "name": r["name"], "sector": secs[k],
                          "sector_source": r.get("sector_source"), "weight": float(wp[i]), "price": r["price"],
                          "lot": r.get("board_lot", 1), "rating": r["scorecard"]["rating"], "score": r["scorecard"]["score"],
                          "expected_gross": rows[k]["mu"], "cost": rows[k]["cost"], "sigma": rows[k]["sig"],
                          "risk_share": float(rc["share"][i])})
    # correlations among the positions (same order) so the browser can re-simulate the portfolio that can
    # actually be bought after rounding to whole shares / board lots
    sub = np.asarray(corr)[np.ix_(pos, pos)] if corr is not None else np.eye(len(pos))
    return {"invested": float(wp.sum()), "cash": float(1 - wp.sum()), "positions": positions, "stats": mc,
            "sectors": dict(sorted(sec_w.items(), key=lambda kv: -kv[1])), "enb": rc["enb"],
            "hhi": PF.herfindahl(list(sec_w.values())), "portfolio_sigma": rc["vol"], **limits,
            "corr": [[round(float(v), 4) for v in row] for row in sub]}


def _forced(rows: list, prices: dict, prof: str, cash_h: float) -> dict:
    """Fully invested portfolio (Eq 68 with sum w = 1). Limits are relaxed only if they make full
    investment impossible (too few stocks or sectors), and the relaxation is reported."""
    ids = [z["r"]["id"] for z in rows]
    rets = pd.DataFrame({i: np.log(prices[i]).diff() for i in ids if i in prices}).iloc[-504:]
    keep = [i for i in ids if i in rets and rets[i].notna().sum() >= 250]
    rows = [z for z in rows if z["r"]["id"] in keep]
    if len(rows) < 2:
        return {"positions": [], "note": "Not enough tradable stocks for a fully invested portfolio."}
    rets = rets[keep].fillna(0.0)
    corr = PF.ledoit_wolf_corr(rets.values)
    sig = np.array([z["sig"] for z in rows])
    cov = np.outer(sig, sig) * corr
    mu_ex = np.array([z["excess"] for z in rows])
    pvar = np.array([z["pvar"] for z in rows])
    secs = [z["r"].get("sector") or "Mixed / unclear" for z in rows]
    groups = [s if s != "Mixed / unclear" else "unclear:" + z["r"]["id"] for s, z in zip(secs, rows)]
    pp = sizing.PROFILES[prof]
    cap, scap, relaxed = pp["max_weight"], SECTOR_CAP[prof], []
    n = len(rows)
    if n * cap < 1:
        cap = 1.0 / n + 1e-3
        relaxed.append(f"per-stock limit raised to {cap:.0%} (only {n} suitable stocks)")
    counts = pd.Series(groups).value_counts()
    if sum(min(scap, c * cap) for c in counts) < 1:
        scap = 1.0
        relaxed.append("sector limit removed (not enough different sectors)")
    w = PF.kelly_portfolio(mu_ex, cov, pp["kelly_fraction"], cap, groups, scap, pvar, fully_invested=True)
    d = _describe(w, rows, cov, secs, cash_h, prof, corr)
    d["max_weight"], d["sector_cap"] = cap, scap
    d["relaxed"] = relaxed
    d["expected_beats_cash"] = bool(d["stats"]["expected"] > cash_h) if d.get("stats") else False
    return d
