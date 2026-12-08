"""Short-horizon forecasts for one stock: next trading day, 3 days, 1 week (5 days) and 1 month (21 days).

Volatility at these horizons is forecast with the day-by-day term structures of GJR-GARCH-t, GARCH-t and
HAR (these models are at their most accurate over days), the expected return is the required return
scaled to the horizon plus the weekly cross-sectional model's view weighted by its measured calibration
(Black-Litterman), and the distribution comes from simulating the GJR-GARCH-t process with jumps.
Everything is reported after the round-trip trading cost (Eq 63).
"""
from __future__ import annotations

import math
import zlib

import numpy as np

from ..equations import combine as C
from ..equations import evaluation as E
from ..equations import microstructure as MS

HORIZONS = {1: "Next trading day", 3: "3 trading days", 5: "1 week", 21: "1 month"}
TAU = 0.05


def _simulate(h: int, garch: dict | None, jumps: dict, target_var: float, mean_log: float, n: int, seed: int):
    rng = np.random.default_rng(seed)
    if garch and garch.get("ok"):
        om, a, g, b = garch["omega"], garch["alpha"], garch.get("gamma", 0.0), garch["beta"]
        nu = garch.get("nu") or 1e6
        hv = np.full(n, garch["next_var_daily"])
    else:
        om = a = g = b = None
        nu = 1e6
        hv = np.full(n, target_var / h)
    scale = math.sqrt(nu / (nu - 2)) if nu < 1e5 else 1.0
    lam = (jumps or {}).get("lambda", 0.0) / 252
    cum = np.zeros(n)
    for _ in range(h):
        z = rng.standard_t(nu, n) / scale if nu < 1e5 else rng.standard_normal(n)
        eps = np.sqrt(hv) * z
        r = eps
        if lam > 0:
            k = rng.poisson(lam, n)
            if k.any():
                r = r + np.where(k > 0, rng.normal(jumps.get("mu_j", 0.0) * k, jumps.get("sigma_j", 0.0) * np.sqrt(np.maximum(k, 1))), 0.0)
        if om is not None:
            hv = om + (a + g * (eps < 0)) * eps**2 + b * hv
        cum += r
    sd = cum.std()
    return (cum - cum.mean()) * (math.sqrt(target_var) / sd if sd > 0 else 1.0) + mean_log


def range_coverage(log_returns, h: int, lam: float = 0.94, window: int = 500) -> dict:
    """Honest check of short-term ranges: for each past day, forecast volatility with EWMA (no fitted
    parameters, so no look-ahead), draw the 80% range for the next h days and count how often the
    actual move landed inside. Kupiec test (Eq 57) on the misses."""
    r = np.asarray(log_returns, float)
    r = r[np.isfinite(r)]
    if len(r) < window + 100:
        return {"ok": False}
    s2 = np.var(r[:60])
    var = np.empty(len(r))
    for i, x in enumerate(r):
        var[i] = s2               # forecast for day i made with data up to i-1
        s2 = lam * s2 + (1 - lam) * x * x
    start = len(r) - window
    hits = n = 0
    for i in range(start, len(r) - h + 1, h):  # non-overlapping windows
        move = r[i: i + h].sum()
        inside = abs(move) <= 1.2816 * math.sqrt(var[i] * h)
        hits += inside
        n += 1
    if n < 20:
        return {"ok": False}
    k = E.kupiec_pof(n, n - hits, 0.20)
    return {"ok": True, "inside_rate": hits / n, "n": n, "kupiec_pvalue": k["pvalue"], "pass": k["pass"]}


def short_term(sid: str, market: str, price: float, rf: float, re_annual: float, var_1y: float,
               garch_t: dict, gjr: dict, har: dict, ewma_daily: float, jumps: dict, spread: float,
               short_model: dict | None, n_paths: int = 20000, event: dict | None = None,
               log_returns=None) -> dict:
    cost = MS.round_trip_cost(market, spread)
    event = event or {}
    out = {"round_trip_cost": cost, "spread": spread, "fees_per_side": MS.FEES_PER_SIDE[market], "horizons": {},
           "next_results_date": event.get("next_date"), "results_in_trading_days": event.get("days"),
           "results_day_variance_ratio": event.get("ratio"), "results_events_used": event.get("n_events")}
    if log_returns is not None:
        out["range_check"] = {str(h): range_coverage(log_returns, h) for h in (1, 5)}
    for h, label in HORIZONS.items():
        comps = {}
        for name, m in (("gjr_t", gjr), ("garch_t", garch_t)):
            if m and m.get("ok") and m.get("var_path"):
                comps[name] = float(np.sum(m["var_path"][:h]))
        if har and har.get("var_path"):
            comps["har"] = float(np.sum(har["var_path"][:h]))
        if np.isfinite(ewma_daily):
            comps["ewma"] = float(ewma_daily * h)
        var_h = float(np.mean(list(comps.values()))) if comps else var_1y * h / 252
        # Eq 77: if results are due inside this holding period, add the typical extra results-day variance
        d = event.get("days")
        includes_results = bool(d is not None and np.isfinite(d) and 0 <= d < h and event.get("jump_var"))
        if includes_results:
            var_h += float(event["jump_var"])
        prior = (math.log1p(re_annual) - 0.5 * var_1y) * h / 252
        hm = ((short_model or {}).get("horizons") or {}).get(str(h), {})
        alpha = (hm.get("live") or {}).get(sid, 0.0)
        slope = hm.get("calibration_slope", 0.0) or 0.0
        bl = C.single_asset_bl(prior, TAU * var_h, [{"name": "short-term model", "value": prior + alpha, "slope": slope}])
        logr = _simulate(h, gjr if gjr and gjr.get("ok") else garch_t, jumps, var_h, bl["mean"], n_paths,
                         seed=zlib.crc32(f"{sid}:{h}".encode()))
        gross = np.expm1(logr)
        net = gross - cost
        cash = rf * h / 252
        q = [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]
        srt = np.sort(net)
        out["horizons"][str(h)] = {
            "label": label, "days": h, "sigma": math.sqrt(var_h), "vol_components": {k: math.sqrt(v) for k, v in comps.items()},
            "expected_gross": float(gross.mean()), "expected_net": float(net.mean()), "cash_return": cash,
            "price_quantiles": {f"{x:g}": float(price * math.exp(np.quantile(logr, x))) for x in q},
            "net_return_quantiles": {f"{x:g}": float(np.quantile(net, x)) for x in q},
            "prob_up": float(np.mean(gross > 0)), "prob_net_gain": float(np.mean(net > 0)),
            "prob_beat_cash": float(np.mean(net > cash)),
            "var_95": float(-np.quantile(net, 0.05)), "es_95": float(-srt[: int(0.05 * len(srt))].mean()),
            "es_99": float(-srt[: int(0.01 * len(srt))].mean()),
            "signal_to_noise": float(abs(gross.mean()) / math.sqrt(var_h)) if var_h > 0 else 0.0,
            "cost_to_expected_gain": float(cost / gross.mean()) if gross.mean() > 0 else None,
            "alpha": float(alpha), "model_weight": float(bl["weights"].get("short-term model", 0.0)),
            "includes_results": includes_results,
            "sizing": {"mu_excess": float(net.mean() - cash), "sigma2": float(np.var(net)), "param_var": float(bl["var"]),
                       "es99": float(-srt[: int(0.01 * len(srt))].mean())},
        }
    return out
