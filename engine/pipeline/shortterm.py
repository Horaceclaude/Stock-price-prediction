"""Short-horizon forecasts for one stock or ETF: next trading day, 3 days, 1 week (5 days) and 1 month (21 days).

Volatility at these horizons is forecast with the day-by-day term structures of GJR-GARCH-t, GARCH-t, HAR
and EWMA (these models are at their most accurate over days), combined with weights earned in an honest
out-of-sample test (Eq 78) and, for Hong Kong stocks with listed options, blended with the near-month
implied volatility. The expected return is the required return scaled to the horizon plus the weekly
cross-sectional model's view weighted by its measured calibration (Black-Litterman), and the distribution
comes from filtered historical simulation (Eq 82): the GJR-GARCH volatility process driven by this stock's
own past standardized daily shocks, so the shape of the ranges (how peaked, how fat the tails) is the
stock's real one. Tested out of sample, this matched the 1-in-20 and 1-in-100 loss levels far better than
Student-t shocks plus separate jumps, which counted fat tails twice. Everything is reported after the
round-trip trading cost (Eq 63).

For borrowed money (margin), the simulation also keeps each path's LOWEST point, so the chance of a
margin call before the end of the holding period can be computed (Eq 79), not just the end result.
"""
from __future__ import annotations

import math
import zlib

import numpy as np

from ..equations import combine as C
from ..equations import evaluation as E
from ..equations import microstructure as MS
from ..equations.simulation import tame

HORIZONS = {1: "Next trading day", 3: "3 trading days", 5: "1 week", 10: "2 weeks", 21: "1 month"}
TAU = 0.05
IV_WEIGHT = 0.5         # near-month implied volatility's share in the 1-week and 1-month variance (HK options)
# probabilities at which the end-of-period and lowest-point distributions are exported for the leverage tool
LEV_GRID = [0.001, 0.002, 0.005, 0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7,
            0.75, 0.8, 0.85, 0.9, 0.925, 0.95, 0.97, 0.98, 0.99, 0.995, 0.998, 0.999]
# typical maintenance margin (equity / position value below which the broker calls); editable on the site
MAINTENANCE = {"US": 0.25, "HK": 0.30}
SHOCK_CAP = 10.0        # standardized shocks beyond this are treated as data errors in filtered historical simulation


def margin_call_level(leverage: float, maintenance: float) -> float:
    """Price fall (as 1 + return) at which a position bought with `leverage` x your own money hits the
    maintenance margin: equity / position = m  <=>  (1+R) = (L-1) / (L (1-m))."""
    if leverage <= 1:
        return 0.0
    return (leverage - 1) / (leverage * (1 - maintenance))


def barrier_probability(b: float, mu: float, sigma: float, T: float) -> float:
    """Eq 79 closed form: chance that Brownian motion with drift mu and volatility sigma (per day) falls to
    log-level b < 0 at some time before T days (reflection principle)."""
    from scipy.stats import norm

    if b >= 0:
        return 1.0
    if sigma <= 0 or T <= 0:
        return 0.0
    sT = sigma * math.sqrt(T)
    return float(min(1.0, norm.cdf((b - mu * T) / sT) + math.exp(2 * mu * b / sigma**2) * norm.cdf((b + mu * T) / sT)))


def _simulate(h: int, garch: dict | None, jumps: dict, target_var: float, mean_log: float, n: int, seed: int,
              shocks=None):
    """Daily paths for h days, rescaled to the target variance and mean. With `shocks` (standardized GARCH
    residuals) the daily shocks are drawn from the stock's own history (filtered historical simulation,
    Eq 82; jumps are already in those shocks); otherwise Student-t shocks plus Merton jumps."""
    rng = np.random.default_rng(seed)
    pool = None
    if shocks is not None:
        sh = np.asarray(shocks, float)
        sh = sh[np.isfinite(sh)]
        # cap at 10 standard deviations: a bigger "shock" is almost always a data error (e.g. an unadjusted
        # split), and one such value would inflate the spread estimate and squeeze every normal day's range
        sh = np.clip(sh, -SHOCK_CAP, SHOCK_CAP)
        if len(sh) >= 250 and sh.std() > 0:
            pool = (sh - sh.mean()) / sh.std()
    if garch and garch.get("ok"):
        om, a, g, b = garch["omega"], garch["alpha"], garch.get("gamma", 0.0), garch["beta"]
        nu = garch.get("nu") or 1e6
        hv = np.full(n, garch["next_var_daily"])
    else:
        om = a = g = b = None
        nu = 1e6
        hv = np.full(n, target_var / h)
    scale = math.sqrt(nu / (nu - 2)) if nu < 1e5 else 1.0
    lam = (jumps or {}).get("lambda", 0.0) / 252 if pool is None else 0.0
    cum = np.zeros(n)
    paths = np.empty((h, n))
    for step in range(h):
        if pool is not None:
            z = pool[rng.integers(0, len(pool), n)]
        else:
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
        paths[step] = cum
    # spread matched on the tamed end values (see simulation.tame); center = the model's expected log return
    sd = tame(cum).std()
    scale = math.sqrt(target_var) / sd if sd > 0 else 1.0
    # every point of the path is rescaled the same way as the end, so the path's low is consistent with it
    adj = (paths - paths.mean(axis=1, keepdims=True)) * scale + mean_log * (np.arange(1, h + 1)[:, None] / h)
    return tame(adj[-1]), np.minimum(adj.min(axis=0), 0.0)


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


CAL_PRIOR_N = 125          # Eq 87: a security's own calibration counts fully only after many test windows
CAL_BOUNDS = (0.8, 1.6)    # never narrow a range by more than 20% or widen it by more than 60%


def calibration_factor(scales, prior_n: float = CAL_PRIOR_N, level: float = 0.8) -> float:
    """Eq 87 (split-conformal calibration, Vovk et al. 2005; Angelopoulos & Bates 2023): `scales` are, for past test
    windows, the factor by which the 80% range would have had to be widened (>1) or could have been narrowed (<1) to
    just contain the move. Their 80th percentile is the factor that would have made the range right 80% of the time;
    it is shrunk toward 1 (no change) by n / (n + prior_n), so a few windows cannot move the range much."""
    sc = np.asarray(scales, float)
    sc = sc[np.isfinite(sc)]
    if len(sc) < 20:
        return 1.0
    raw = float(np.quantile(sc, level))
    w = len(sc) / (len(sc) + prior_n)
    return float(np.clip(1.0 + w * (raw - 1.0), *CAL_BOUNDS))


def range_backtest(var_daily, returns, z: dict, h: int) -> dict:
    """Out-of-sample check of the ranges exactly as the site draws them: the combined volatility forecast
    made the day before (models fitted only on earlier data) times this stock's simulated quantile
    multipliers. Counts how often the actual h-day move fell inside the 80% range and below the
    1-in-20 and 1-in-100 loss levels; Kupiec test (Eq 57) on each.
    It also measures the calibration of Eq 87 honestly: the factor is learned on the first half of the test windows
    only and scored on the second half, next to the uncalibrated ranges on the same days."""
    v = np.asarray(var_daily, float)
    x = np.asarray(returns, float)
    n = len(x) // h
    if n < 20:
        return {"ok": False}
    inside = b05 = b01 = 0
    scale = np.empty(n)
    moves = np.empty(n)
    sds = np.empty(n)
    for k in range(n):
        i = k * h
        sd = math.sqrt(v[i] * h)
        move = float(x[i: i + h].sum())
        inside += int(z["0.1"] * sd <= move <= z["0.9"] * sd)
        b05 += int(move < z["0.05"] * sd)
        b01 += int(move < z["0.01"] * sd)
        # widening needed to contain this move in the 80% range (z["0.1"] < 0 < z["0.9"])
        scale[k] = move / (z["0.9"] * sd) if move >= 0 else move / (z["0.1"] * sd)
        moves[k], sds[k] = move, sd
    k80 = E.kupiec_pof(n, n - inside, 0.20)
    k05 = E.kupiec_pof(n, b05, 0.05)
    k01 = E.kupiec_pof(n, b01, 0.01)
    half = n // 2
    c_half = calibration_factor(scale[:half])
    m2, s2 = moves[half:], sds[half:]

    def rates(c):
        return {"inside": int(np.sum((z["0.1"] * c * s2 <= m2) & (m2 <= z["0.9"] * c * s2))),
                "breach_05": int(np.sum(m2 < z["0.05"] * c * s2)), "breach_01": int(np.sum(m2 < z["0.01"] * c * s2))}
    return {"ok": True, "n": n, "inside": inside, "breach_05": b05, "breach_01": b01, "inside_rate": inside / n,
            "breach_05_rate": b05 / n, "breach_01_rate": b01 / n, "kupiec_pvalue": k80["pvalue"], "pass": k80["pass"],
            "kupiec_05_pvalue": k05["pvalue"], "kupiec_01_pvalue": k01["pvalue"], "method": "out-of-sample combined model",
            "calibration": calibration_factor(scale),
            "calibration_test": {"n": int(len(m2)), "factor_from_first_half": c_half, "raw": rates(1.0), "calibrated": rates(c_half)}}


SIM_POINTS = 512        # order statistics of the shock pool exported for the website's simulator


def shock_points(shocks, k: int = SIM_POINTS):
    """The stock's own standardized daily shocks as the website's simulator draws them: clipped at 10 standard deviations
    and standardized exactly as in _simulate, then summarized by k evenly spaced order statistics (minimum and maximum
    included); the browser samples a uniform rank and interpolates between neighbors."""
    if shocks is None:
        return None
    sh = np.asarray(shocks, float)
    sh = np.clip(sh[np.isfinite(sh)], -SHOCK_CAP, SHOCK_CAP)
    if len(sh) < 250 or sh.std() <= 0:
        return None
    pool = (sh - sh.mean()) / sh.std()
    q = np.quantile(pool, np.linspace(0.0, 1.0, k))
    q = (q - q.mean()) / q.std()
    return [round(float(v), 4) for v in q]


def sim_garch(garch: dict | None) -> dict | None:
    if not (garch and garch.get("ok")):
        return None
    return {"omega": float(garch["omega"]), "alpha": float(garch["alpha"]), "gamma": float(garch.get("gamma", 0.0)),
            "beta": float(garch["beta"]), "nu": float(garch.get("nu") or 1e6), "var0": float(garch["next_var_daily"])}


def oos_export(backtest: dict | None) -> dict | None:
    """The combined daily variance forecasts of the out-of-sample test (each made the day before, by models fitted
    only on earlier days, weighted by the first half of the test), with the day each is for. The stock page's
    "When to sell" accuracy check rebuilds the tool's chances for those past days from them."""
    if not backtest or backtest.get("days") is None:
        return None
    v, days = np.asarray(backtest.get("var"), float), list(backtest["days"])
    if len(v) != len(days) or len(v) < 50 or not np.all(np.isfinite(v)) or np.any(v <= 0):
        return None
    return {"t": [int(d) for d in days], "v": [float(f"{float(x):.4g}") for x in v]}


def short_term(sid: str, market: str, price: float, rf: float, re_annual: float, var_1y: float,
               garch_t: dict, gjr: dict, har: dict, ewma_daily: float, jumps: dict, spread: float,
               short_model: dict | None, n_paths: int = 20000, event: dict | None = None,
               log_returns=None, *, stamp_duty: bool = True, vol_weights: dict | None = None,
               backtest: dict | None = None, iv_near: dict | None = None, dip: float = 0.0,
               gaps: dict | None = None, shocks=None, extra_vol: dict | None = None) -> dict:
    cost = MS.round_trip_cost(market, spread, stamp_duty)
    event = event or {}
    out = {"round_trip_cost": cost, "spread": spread, "fees_per_side": MS.fees_per_side(market, stamp_duty),
           "stamp_duty": bool(stamp_duty and market == "HK"), "horizons": {},
           "next_results_date": event.get("next_date"), "results_in_trading_days": event.get("results_days", event.get("days")), "next_notice_date": event.get("notice_date"),
           "results_day_variance_ratio": event.get("ratio"), "results_events_used": event.get("n_events"),
           "vol_weights": vol_weights or {}, "lev_grid": LEV_GRID, "intraday_dip": float(dip),
           "maintenance_default": MAINTENANCE[market], "gaps": gaps or {"ok": False}}
    iv = (iv_near or {}).get("atm_iv_near")
    if iv is not None and np.isfinite(iv) and iv > 0:
        out["implied_vol_near"] = {"iv": float(iv), "days": (iv_near or {}).get("days_near"), "weight": IV_WEIGHT}
    checks = {}
    # what the website's simulator needs to redraw these paths in the browser (same method as _simulate)
    sim_g = gjr if gjr and gjr.get("ok") else garch_t
    out["sim"] = {"method": "filtered historical simulation" if shock_points(shocks) else "Student-t shocks",
                  "garch": sim_garch(sim_g), "shocks": shock_points(shocks), "jumps": jumps or {}, "h": {}}
    oos = oos_export(backtest)
    if oos:
        out["sim"]["oos"] = oos
    if not (backtest and len(backtest.get("returns", [])) >= 100) and log_returns is not None:
        checks = {str(h): range_coverage(log_returns, h) for h in (1, 5)}
    live_g = gjr if gjr and gjr.get("ok") else garch_t
    if backtest and len(backtest.get("returns", [])) >= 100:
        for h in (1, 5):
            # the range shape for the test comes from the same method, using only data from BEFORE the test days
            if backtest.get("garch") and backtest.get("shocks") is not None:
                shape, _ = _simulate(h, backtest["garch"], None, 1e-4 * h, 0.0, min(n_paths, 20000),
                                     seed=zlib.crc32(f"{sid}:bt:{h}".encode()), shocks=backtest["shocks"])
            else:
                shape, _ = _simulate(h, live_g, None, 1e-4 * h, 0.0, min(n_paths, 20000),
                                     seed=zlib.crc32(f"{sid}:bt:{h}".encode()), shocks=shocks)
            sd_l = float(np.std(shape))
            mu_l = float(np.mean(shape))
            z = {f"{q:g}": (float(np.quantile(shape, q)) - mu_l) / sd_l for q in (0.01, 0.05, 0.1, 0.9)} if sd_l > 0 else None
            if z:
                checks[str(h)] = range_backtest(backtest["var"], backtest["returns"], z, h)
    # Eq 87: widen (or narrow) the ranges by what this security's own past test windows showed was needed
    c1 = (checks.get("1") or {}).get("calibration", 1.0) or 1.0
    c5 = (checks.get("5") or {}).get("calibration", 1.0) or 1.0
    cal = {1: c1, 3: math.sqrt(c1 * c5), 5: c5}
    out["range_calibration"] = {str(h): round(float(cal.get(h, c5)), 4) for h in HORIZONS}
    for h, label in HORIZONS.items():
        comps = {}
        for name, m in (("gjr_t", gjr), ("garch_t", garch_t)):
            if m and m.get("ok") and m.get("var_path"):
                comps[name] = float(np.sum(m["var_path"][:h]))
        if har and har.get("var_path"):
            comps["har"] = float(np.sum(har["var_path"][:h]))
        if np.isfinite(ewma_daily):
            comps["ewma"] = float(ewma_daily * h)
        for k, v in (extra_vol or {}).items():   # e.g. the volatility-index model (Eq 27)
            if v is not None and np.isfinite(v) and v > 0:
                comps[k] = float(v * h)
        # Eq 78: weights earned out of sample (equal weights when no test was possible)
        wts = {k: (vol_weights or {}).get(k, 0.0 if vol_weights else 1.0) for k in comps}
        if sum(wts.values()) <= 0:
            wts = {k: 1.0 for k in comps}
        tot = sum(wts.values())
        var_h = float(sum(wts[k] * comps[k] for k in comps) / tot) if comps else var_1y * h / 252
        if "implied_vol_near" in out and h >= 5:
            comps["implied"] = iv**2 * h / 252
            var_h = (1 - IV_WEIGHT) * var_h + IV_WEIGHT * comps["implied"]
        c_h = float(cal.get(h, c5))
        var_h *= c_h * c_h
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
        logr, low = _simulate(h, gjr if gjr and gjr.get("ok") else garch_t, jumps, var_h, bl["mean"], n_paths,
                              seed=zlib.crc32(f"{sid}:{h}".encode()), shocks=shocks)
        out["sim"]["h"][str(h)] = {"mu": float(bl["mean"]), "var": float(var_h)}
        gross = np.expm1(logr)
        # expected simple return over h days = the required return for h days times the tested view (Eq 31);
        # taken from the model, not from averaging simulated paths (a few extreme paths could dominate that)
        exp_g = math.expm1(bl["mean"] + 0.5 * var_1y * h / 252)
        net = gross - cost
        cash = rf * h / 252
        q = [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]
        srt = np.sort(net)
        out["horizons"][str(h)] = {
            "label": label, "days": h, "sigma": math.sqrt(var_h), "vol_components": {k: math.sqrt(v) for k, v in comps.items()},
            "expected_gross": exp_g, "expected_net": exp_g - cost, "cash_return": cash,
            "price_quantiles": {f"{x:g}": float(price * math.exp(np.quantile(logr, x))) for x in q},
            "net_return_quantiles": {f"{x:g}": float(np.quantile(net, x)) for x in q},
            "prob_up": float(np.mean(gross > 0)), "prob_net_gain": float(np.mean(net > 0)),
            "prob_beat_cash": float(np.mean(net > cash)),
            "var_95": float(-np.quantile(net, 0.05)), "es_95": float(-srt[: int(0.05 * len(srt))].mean()),
            "es_99": float(-srt[: int(0.01 * len(srt))].mean()),
            "es_975": float(-srt[: int(0.025 * len(srt))].mean()),   # Basel FRTB confidence level
            "signal_to_noise": float(abs(exp_g) / math.sqrt(var_h)) if var_h > 0 else 0.0,
            "cost_to_expected_gain": float(cost / exp_g) if exp_g > 0 else None,
            "alpha": float(alpha), "model_weight": float(bl["weights"].get("short-term model", 0.0)),
            "includes_results": includes_results, "calibration_factor": c_h,
            "sizing": {"mu_excess": float(exp_g - cost - cash), "sigma2": float(np.var(net)), "param_var": float(bl["var"]),
                       "es99": float(-srt[: int(0.01 * len(srt))].mean())},
            # for the leverage tool: end-of-period gross return and the path's lowest point (incl. the typical
            # intraday dip below the close), at the probabilities in LEV_GRID
            "lev": {"end": [round(float(v), 5) for v in np.quantile(gross, LEV_GRID)],
                    "low": [round(float(v), 5) for v in np.quantile(np.expm1(np.minimum(low + dip, 0.0)), LEV_GRID)]},
        }
        if h == 21:
            # Eq 79 example for the ledger: 2x leverage, default maintenance margin, within 1 month
            L, m = 2.0, MAINTENANCE[market]
            b = math.log(margin_call_level(L, m))
            out["margin_example"] = {"leverage": L, "maintenance": m, "days": h,
                                     "p_simulated": float(np.mean(low + dip < b)),
                                     "p_closed_form": barrier_probability(b - dip, bl["mean"] / h, math.sqrt(var_h / h), h)}
    out["range_check"] = checks
    if "1" in out["horizons"] and "10" in out["horizons"]:
        out["frtb"] = {"es975_1d": out["horizons"]["1"]["es_975"], "es975_10d": out["horizons"]["10"]["es_975"]}
    return out
