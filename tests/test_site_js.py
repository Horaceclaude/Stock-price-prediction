"""The website's chart indicators and price simulator (site/indicators.js, site/simcore.js) checked from Python:
indicators against independent reference implementations, the simulator against the engine's own simulators and
against closed-form probabilities. Needs Node.js (present on GitHub's runners); skipped where it is missing."""
from datetime import date, timedelta
import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from scipy import stats

from engine.equations import simulation as SIMPY
from engine.pipeline import shortterm as ST

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
RUN = Path(__file__).parent / "js" / "run.js"


def js(mode: str, data: dict, tmp_path: Path):
    i, o = tmp_path / f"{mode}_in.json", tmp_path / f"{mode}_out.json"
    i.write_text(json.dumps(data))
    subprocess.run([NODE, str(RUN), mode, str(i), str(o)], check=True, timeout=300)
    return json.loads(o.read_text())


def arr(x):
    return np.array([np.nan if v is None else v for v in x], float)


# ------------------------------------------------------------------ reference indicators (written independently)
def ref_sma(c, n):
    return np.array([np.nan if i < n - 1 else np.mean(c[i - n + 1:i + 1]) for i in range(len(c))])


def ref_ema(c, n):
    out, a = np.full(len(c), np.nan), 2 / (n + 1)
    start = int(np.argmax(np.isfinite(c)))
    if len(c) - start < n:
        return out
    out[start + n - 1] = np.mean(c[start:start + n])
    for i in range(start + n, len(c)):
        out[i] = a * c[i] + (1 - a) * out[i - 1]
    return out


def ref_rsi(c, n=14):
    d = np.diff(c)
    up, dn = np.clip(d, 0, None), np.clip(-d, 0, None)
    out = np.full(len(c), np.nan)
    g, l = up[:n].mean(), dn[:n].mean()
    out[n] = 100 - 100 / (1 + g / l)
    for i in range(n + 1, len(c)):
        g = (g * (n - 1) + up[i - 1]) / n
        l = (l * (n - 1) + dn[i - 1]) / n
        out[i] = 100 - 100 / (1 + g / l)
    return out


@pytest.fixture(scope="module")
def ohlcv():
    rng = np.random.default_rng(11)
    n = 300
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    o = c * np.exp(rng.normal(0, 0.005, n))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.006, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.006, n)))
    v = rng.integers(1000, 5000, n).astype(float)
    session = [i // 78 for i in range(n)]
    return {"o": o.tolist(), "h": h.tolist(), "l": lo.tolist(), "c": c.tolist(), "v": v.tolist(), "session": session}


def test_indicators_match_the_textbook_definitions(ohlcv, tmp_path):
    r = js("indicators", ohlcv, tmp_path)
    c, h, lo, v = (np.array(ohlcv[k]) for k in ("c", "h", "l", "v"))
    np.testing.assert_allclose(arr(r["sma20"]), ref_sma(c, 20), rtol=1e-12, equal_nan=True)
    np.testing.assert_allclose(arr(r["ema20"]), ref_ema(c, 20), rtol=1e-12, equal_nan=True)
    mid = ref_sma(c, 20)
    sd = np.array([np.nan if i < 19 else np.std(c[i - 19:i + 1]) for i in range(len(c))])   # population SD
    np.testing.assert_allclose(arr(r["boll"]["up"]), mid + 2 * sd, rtol=1e-12, equal_nan=True)
    np.testing.assert_allclose(arr(r["boll"]["lo"]), mid - 2 * sd, rtol=1e-12, equal_nan=True)
    np.testing.assert_allclose(arr(r["rsi14"]), ref_rsi(c, 14), rtol=1e-10, equal_nan=True)
    line = ref_ema(c, 12) - ref_ema(c, 26)
    sig = ref_ema(line, 9)
    np.testing.assert_allclose(arr(r["macd"]["line"]), line, rtol=1e-10, equal_nan=True)
    np.testing.assert_allclose(arr(r["macd"]["signal"]), sig, rtol=1e-10, equal_nan=True)
    np.testing.assert_allclose(arr(r["macd"]["hist"]), line - sig, rtol=1e-9, atol=1e-12, equal_nan=True)
    tr = np.maximum.reduce([h - lo, np.abs(h - np.r_[np.nan, c[:-1]]), np.abs(lo - np.r_[np.nan, c[:-1]])])
    tr[0] = h[0] - lo[0]
    atr = np.full(len(c), np.nan)
    atr[13] = tr[:14].mean()
    for i in range(14, len(c)):
        atr[i] = (atr[i - 1] * 13 + tr[i]) / 14
    np.testing.assert_allclose(arr(r["atr14"]), atr, rtol=1e-12, equal_nan=True)
    tp = (h + lo + c) / 3
    ses = np.array(ohlcv["session"])
    vw = np.empty(len(c))
    for s in set(ohlcv["session"]):
        m = ses == s
        vw[m] = np.cumsum(tp[m] * v[m]) / np.cumsum(v[m])               # restarts every session
    np.testing.assert_allclose(arr(r["vwap"]), vw, rtol=1e-12)
    # slow stochastic 14, 3, 3 (pandas rolling windows as the reference)
    import pandas as pd
    hh, ll = pd.Series(h).rolling(14).max(), pd.Series(lo).rolling(14).min()
    k = (100 * (pd.Series(c) - ll) / (hh - ll)).rolling(3).mean()
    d = k.rolling(3).mean()
    np.testing.assert_allclose(arr(r["stoch"]["k"]), k.to_numpy(), rtol=1e-11, equal_nan=True)
    np.testing.assert_allclose(arr(r["stoch"]["d"]), d.to_numpy(), rtol=1e-11, equal_nan=True)
    # on-balance volume
    ob = np.r_[0, np.cumsum(np.sign(np.diff(c)) * v[1:])]
    np.testing.assert_allclose(arr(r["obv"]), ob, rtol=1e-12)
    # Heikin Ashi
    o = np.array(ohlcv["o"])
    hc = (o + h + lo + c) / 4
    ho = np.empty(len(c)); ho[0] = (o[0] + c[0]) / 2
    for i in range(1, len(c)):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    np.testing.assert_allclose(arr(r["ha"]["c"]), hc, rtol=1e-12)
    np.testing.assert_allclose(arr(r["ha"]["o"]), ho, rtol=1e-12)
    np.testing.assert_allclose(arr(r["ha"]["h"]), np.maximum.reduce([h, ho, hc]), rtol=1e-12)
    np.testing.assert_allclose(arr(r["ha"]["l"]), np.minimum.reduce([lo, ho, hc]), rtol=1e-12)


def test_random_numbers_have_the_right_distributions(tmp_path):
    r = js("rng", {"seed": 42, "n": 40000, "nu": 5.0, "lam": 0.3}, tmp_path)
    u, z, t, p = (np.array(r[k]) for k in ("u", "z", "t", "p"))
    assert 0 < u.min() and u.max() < 1 and stats.kstest(u, "uniform").pvalue > 0.001
    assert stats.kstest(z, "norm").pvalue > 0.001
    assert stats.kstest(t, "t", args=(5.0,)).pvalue > 0.001
    assert abs(p.mean() - 0.3) < 0.02 and abs(p.var() - 0.3) < 0.03
    assert js("rng", {"seed": 42, "n": 5, "nu": 5.0, "lam": 0.3}, tmp_path)["u"] == r["u"][:5]   # same seed, same numbers


def _short_inputs():
    rng = np.random.default_rng(5)
    shocks = rng.standard_t(4, 1500)
    garch = {"ok": True, "omega": 2e-6, "alpha": 0.05, "gamma": 0.08, "beta": 0.88, "nu": 6.0, "next_var_daily": 4e-4}
    return shocks, garch


@pytest.mark.parametrize("h", [1, 5, 21])
def test_short_horizon_simulator_matches_the_engine(h, tmp_path):
    shocks, garch = _short_inputs()
    mu, var = 0.001 * h, 4e-4 * h * 1.1
    eng, _ = ST._simulate(h, garch, None, var, mu, 40000, seed=3, shocks=shocks)
    sim = {"garch": ST.sim_garch(garch), "shocks": ST.shock_points(shocks), "jumps": {}, "h": {str(h): {"mu": mu, "var": var}}}
    r = js("short", {"sim": sim, "h": h, "n": 40000, "seed": 9}, tmp_path)
    assert abs(r["end_mean_raw"] - mu) < 1e-12                    # centered exactly on the forecast's mean
    assert abs(r["tamed_std"] - math.sqrt(var)) < 1e-9             # and scaled exactly to its spread
    sd = math.sqrt(var)
    for q in (0.05, 0.25, 0.5, 0.75, 0.95):
        assert abs(math.log(r["quantiles"][str(q)]) - np.quantile(eng, q)) < 0.035 * sd, q


def test_one_year_simulator_matches_the_engine(tmp_path):
    garch = {"ok": True, "omega": 3e-6, "alpha": 0.06, "gamma": 0.07, "beta": 0.87, "nu": 5.0, "next_var_daily": 5e-4}
    jumps = {"lambda": 3.0, "mu_j": -0.02, "sigma_j": 0.05}
    reg = {"ok": True, "transition": [[0.97, 0.03], [0.10, 0.90]], "sigma": [0.025, 0.06], "stationary_stress": 0.23,
           "p_stress_now": 0.3}
    mu, var, q = 0.08, 0.12, 0.02
    eng = SIMPY.monte_carlo_1y(100.0, mu, var, garch=garch, jumps=jumps, regimes=reg, dividend_yield=q, n_paths=30000, seed=4)
    year = {"mu": mu, "var": var, "q": q, "garch": ST.sim_garch(garch), "jumps": jumps,
            "regimes": {k: reg[k] for k in ("transition", "sigma", "stationary_stress", "p_stress_now")}}
    r = js("year", {"year": year, "n": 30000, "seed": 2}, tmp_path)
    assert abs(r["tamed_std"] - math.sqrt(var)) < 1e-9
    for k in ("0.05", "0.25", "0.5", "0.75", "0.95"):
        assert abs(math.log(r["quantiles"][k] * 100 / eng["price_quantiles"][k])) < 0.035 * math.sqrt(var), k


@pytest.mark.parametrize("h", [1, 5])
def test_touch_probability_matches_the_reflection_principle(h, tmp_path):
    """Plain random walk (no GARCH, normal shocks, no drift): P(the price touches b at any moment within T) =
    2 (1 - Phi(b / sigma sqrt(T))). With the Brownian-bridge correction this holds even for one daily step."""
    var = 4e-4 * h
    sim = {"garch": None, "shocks": None, "jumps": {}, "h": {str(h): {"mu": 0.0, "var": var}}}
    b = math.sqrt(var)                                          # one standard deviation above today's price
    r = js("short", {"sim": sim, "h": h, "n": 60000, "seed": 21, "up": math.exp(b), "down": math.exp(-1.5 * b)}, tmp_path)
    exact_up = 2 * (1 - stats.norm.cdf(1.0))
    exact_dn = 2 * (1 - stats.norm.cdf(1.5))
    se = math.sqrt(exact_up * (1 - exact_up) / 60000)
    assert abs(r["p_touch_up"] - exact_up) < 4 * se + 0.004
    assert abs(r["p_touch_down"] - exact_dn) < 4 * math.sqrt(exact_dn * (1 - exact_dn) / 60000) + 0.004
    assert abs(r["p_end_above"] - (1 - stats.norm.cdf(1.0))) < 0.01        # finishing above is half of touching
    assert abs(r["p_end_between"] - (stats.norm.cdf(1.0) - stats.norm.cdf(-1.5))) < 0.01
    assert abs(r["p_end_above"] + r["p_end_below"] + r["p_end_between"] - 1) < 1e-12


# ------------------------------------------------------------------ chart data handling (site/chart.js)
def test_chart_weeks_ranges_and_reference_closes(tmp_path):
    from engine.pipeline import charts as CH
    import pandas as pd
    rng = np.random.default_rng(8)
    idx = pd.bdate_range("2019-01-02", "2026-12-10")
    idx = idx[rng.random(len(idx)) > 0.03]                         # some holidays
    c = 50 * np.exp(np.cumsum(rng.normal(0, 0.015, len(idx))))
    px = pd.DataFrame({"open": c * 0.995, "high": c * 1.01, "low": c * 0.99, "close": c,
                       "volume": rng.integers(1, 9, len(idx)) * 1000.0}, index=idx)
    P = CH.daily_payload(px, None, "USD")
    day = lambda t: (pd.Timestamp(t) - pd.Timestamp("1970-01-01")).days
    daily = [{"t": t, "o": o, "h": h, "l": l, "c": cc, "v": v} for t, o, h, l, cc, v in
             zip(P["d"]["t"], P["d"]["o"], P["d"]["h"], P["d"]["l"], P["d"]["c"], P["d"]["v"])]
    # two intraday sessions: Dec 9 and 10, 2026 (exchange-local seconds), 5-minute bars
    t9, t10 = day("2026-12-09") * 86400 + 34200, day("2026-12-10") * 86400 + 34200
    ts = [t9 + 300 * i for i in range(78)] + [t10 + 300 * i for i in range(78)]
    I = {"t": ts, "o": [10.0] * 156, "h": [10.1] * 156, "l": [9.9] * 156, "c": [10.0] * 77 + [10.05] + [10.2] * 78,
         "v": [100] * 156, "range_prev_close": 9.5}
    r = js("chartdata", {"daily": daily, "P": P, "I": I}, tmp_path)
    # weekly bars built in the browser = the engine's weekly bars
    wk = CH.weekly(CH.clean_ohlc(px[px.index >= pd.Timestamp("1970-01-01") + pd.Timedelta(days=P["d"]["t"][0])]))
    assert [b["t"] for b in r["weekly"]] == [day(t) for t in wk.index]
    for k, col in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"), ("v", "volume")):
        np.testing.assert_allclose([b[k] for b in r["weekly"]], [CH._sig(x) if k != "v" else x for x in wk[col]], rtol=1e-12)
    # ranges start on the same calendar day k months back (month ends clamped, as pandas does)
    last = pd.Timestamp("1970-01-01") + pd.Timedelta(days=P["d"]["t"][-1])
    for rg, k in (("1M", 1), ("3M", 3), ("6M", 6), ("1Y", 12), ("3Y", 36), ("5Y", 60)):
        assert r["ranges"][rg]["from"] == day(last - pd.DateOffset(months=k)) * 86400, rg
    assert r["ranges"]["YTD"]["from"] == day(pd.Timestamp(last.year, 1, 1)) * 86400
    assert r["ranges"]["1Y"]["unit"] == "daily" and r["ranges"]["5Y"]["unit"] == r["ranges"]["MAX"]["unit"] == "weekly"
    assert r["ranges"]["MAX"]["n"] == len(P["w"]["t"]) + len(r["weekly"])
    # 1 day: measured from the official close of the previous session (Dec 9), 5 days: from the close before the first
    close = dict(zip(P["d"]["t"], P["d"]["c"]))
    assert r["ref"]["1D"]["ref"] == close[day("2026-12-09")] and r["ref"]["1D"]["n"] == 78
    prev = max(t for t in P["d"]["t"] if t < day("2026-12-09"))
    assert r["ref"]["5D"]["ref"] == close[prev] and r["ref"]["5D"]["n"] == 156


def test_the_line_under_the_chart_counts_the_regular_session_like_the_header(tmp_path):
    """Dec 24, 2026, Adobe: 1D said +1.81% (the last trade after the close, 208.77) while the header said +2.07% (the official close, 209.30);
    the lowest price was one from before the opening. The regular session counts, and the newest trade outside it stands apart."""
    d0 = 20810                                                     # Dec 23, 2026 is day 20810, Dec 24 the day after
    P = {"d": {"t": [d0 - 1, d0, d0 + 1], "o": [204.0, 204.5, 206.96], "h": [207.0, 206.0, 210.44], "l": [203.0, 203.5, 206.5], "c": [204.2, 205.05, 209.3], "v": [5, 5, 5]}, "w": None, "div": []}
    # (minute of the day, high, low, close, outside the regular session)
    day = {d0: [(570, 205.9, 203.6, 205.0, 0), (955, 205.5, 204.5, 205.0, 0)],
           d0 + 1: [(480, 205.6, 205.35, 205.5, 1), (570, 210.4, 206.6, 210.0, 0), (775, 210.0, 208.9, 209.25, 0), (990, 208.9, 208.77, 208.77, 1)]}

    def bars(days):
        b = [(t * 86400 + m * 60, h, lo, c, x) for t, q in days.items() for m, h, lo, c, x in q]
        return {"t": [x[0] for x in b], "o": [x[3] for x in b], "h": [x[1] for x in b], "l": [x[2] for x in b], "c": [x[3] for x in b], "v": [None] * len(b), "x": [x[4] for x in b]}
    early = {"d": {k: v[:2] for k, v in P["d"].items()}, "w": None, "div": []}
    full, no_late = js("chartdata", {"daily": [], "P": P, "I": bars(day), "live": [bars(day), bars({**day, d0 + 1: day[d0 + 1][:3]})]}, tmp_path)["measured"]
    assert full["1D"] == {"c": 209.3, "hi": 210.44, "lo": 206.5, "x": 208.77}                 # the header's own price, the key numbers' own range
    assert full["5D"] == {"c": 209.3, "hi": 210.44, "lo": 203.5, "x": 208.77}
    assert full["1M"] == {"c": 209.3, "hi": 210.44, "lo": 203.0, "x": None}                   # daily bars never had any other
    assert no_late["1D"] == {"c": 209.3, "hi": 210.44, "lo": 206.5, "x": None}
    # before the opening: 1 day has only the early trades, and no change of a day that hasn't begun; 5 days end with the last close
    pre, = js("chartdata", {"daily": [], "P": early, "I": bars(day), "live": [bars({**day, d0 + 1: day[d0 + 1][:1]})]}, tmp_path)["measured"]
    assert pre["1D"] == {"c": None, "hi": 205.6, "lo": 205.35, "x": 205.5} and pre["5D"] == {"c": 205.05, "hi": 206.0, "lo": 203.5, "x": 205.5}
    # a day that the daily file doesn't have yet is measured from its 5-minute bars
    new, = js("chartdata", {"daily": [], "P": early, "I": bars(day), "live": [bars(day)]}, tmp_path)["measured"]
    assert new["1D"] == {"c": 209.25, "hi": 210.4, "lo": 206.6, "x": 208.77}


def test_vwap_leaves_out_trades_outside_the_regular_session(tmp_path):
    """The live bars before the opening have no volume: they ended the VWAP of the whole day, and the page said that the day's volume was missing."""
    d0 = 20811
    P = {"d": {"t": [d0 - 1, d0], "o": [10, 10], "h": [12, 12], "l": [6, 6], "c": [9.0, 12.0], "v": [5, 5]}, "w": None, "div": []}
    # early trade, three regular bars, late trade; the next day's early trade and a live bar whose volume isn't there yet
    b = [(d0, 480, 9.0, None, 1), (d0, 570, 10.0, 100, 0), (d0, 575, 11.0, 300, 0), (d0, 580, 12.0, 100, 0), (d0, 990, 8.0, None, 1), (d0 + 1, 480, 7.0, None, 1), (d0 + 1, 570, 6.0, None, 0)]
    bars = {"t": [t * 86400 + m * 60 for t, m, *_ in b], **{k: [x[2] for x in b] for k in "ohlc"}, "v": [x[3] for x in b], "x": [x[4] for x in b]}
    r, = js("chartdata", {"daily": [], "P": P, "I": bars, "live": [bars]}, tmp_path)["vwap"]
    assert r == [None, 10.0, pytest.approx(10.75), pytest.approx(11.0), None, None, None]


def test_a_finger_on_the_chart_reads_a_bar_and_still_scrolls_the_page():
    """A tap showed nothing, and a finger moved up or down on the chart was swallowed by it (tried out in a browser on Dec 25, 2026)."""
    src = (RUN.parents[2] / "site" / "chart.js").read_text(encoding="utf-8")
    assert "handleScroll: { vertTouchDrag: false }" in src
    assert "if (!measuring && finger) pick(" in src and "else rest(); });" in src             # the tapped bar stays; measuring keeps its own taps


def test_total_return_mode_matches_the_adjusted_close_method(tmp_path):
    """Adjusted close (CRSP / Yahoo): every close before an ex-dividend day times (1 - dividend / previous close)."""
    from engine.pipeline import charts as CH
    import pandas as pd
    idx = pd.bdate_range("2021-01-04", "2026-12-10")
    c = np.linspace(50, 80, len(idx))
    px = pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1000.0,
                       "dividend": 0.0}, index=idx)
    ex = [idx[300], idx[900], idx[1400]]                          # one in the weekly part, two in the daily part
    for k, d in enumerate(ex):
        px.loc[d, "dividend"] = 1.0 + k
    P = CH.daily_payload(px, None, "USD")
    daily = [{"t": t, "o": 1, "h": 1, "l": 1, "c": 1, "v": 0} for t in P["d"]["t"][:3]]
    I = {"t": [P["d"]["t"][-1] * 86400 + 34200 + 300 * i for i in range(20)], "o": [1.0] * 20, "h": [1.0] * 20,
         "l": [1.0] * 20, "c": [1.0] * 20, "v": [1] * 20}
    r = js("chartdata", {"daily": daily, "P": P, "I": I}, tmp_path)["total_return"]
    bars = list(zip(P["w"]["t"], P["w"]["c"])) + list(zip(P["d"]["t"], P["d"]["c"]))
    def factor(t):
        f = 1.0
        for day, amt in P["div"]:
            prev = [cc for tt, cc in bars if tt < day][-1]
            if t < day:
                f *= 1 - amt / prev
        return f
    exp_d = [cc * factor(t) for t, cc in zip(P["d"]["t"], P["d"]["c"])]
    exp_w = [cc * factor(t) for t, cc in zip(P["w"]["t"], P["w"]["c"])]
    np.testing.assert_allclose(r["d_c"], exp_d, rtol=1e-12)
    np.testing.assert_allclose(r["w_c"], exp_w, rtol=1e-12)
    assert r["d_c"][-1] == P["d"]["c"][-1] and r["d_c"][0] < P["d"]["c"][0]   # latest price unchanged, older lowered


def test_value_stars_use_the_same_margin_of_safety_as_the_score(tmp_path):
    """The stars in 'The short answer' and the score's value points must agree, and both must follow the security's
    own uncertainty rating (Eq 89), the one shown in its Uncertainty badge."""
    from engine.pipeline import score as S
    ups = [-0.6, -0.4, -0.25, -0.1, 0.0, 0.1, 0.2, 0.35, 0.5, 0.9, 2.0, 5.0]
    cases, want = [], []
    for level, d in S.MARGIN_OF_SAFETY.items():
        for up in ups:
            cases.append({"fair_value": {"value": 10.0, "upside_vs_market": up}, "scorecard": {"uncertainty": {"level": level}},
                          "forecast": {"volatility": {"sigma_1y": 0.1}}})
            raw = ((1 + d) - 1 / (1 + up)) / (2 * d)          # the score's straight line, before clipping
            assert min(abs(raw - b) for b in (0, 0.25, 0.75, 1)) > 1e-6
            want.append({"n": 5 if raw >= 1 else 4 if raw >= 0.75 else 3 if raw >= 0.25 else 2 if raw >= 0 else 1,
                         "unc": level, "D": d})
            assert S.value_points(up, level) == min(1.0, max(0.0, raw))
    # pages made before the uncertainty rating existed: the old rule from price swings alone
    cases.append({"fair_value": {"value": 10.0, "upside": 0.5}, "forecast": {"volatility": {"sigma_1y": 0.25}}})
    want.append({"n": 5, "unc": "Medium", "D": 0.3})                 # price = 1/1.5 = 0.67 x value <= 0.7
    cases.append({"fair_value": {"value": None, "upside": 0.5}})
    want.append(None)
    assert js("stars", {"cases": cases}, tmp_path) == want


def test_live_bars_replace_or_extend_the_latest_session(tmp_path):
    """Live 5-minute bars (from the 15-minute feed) extend the nightly bars and add a provisional daily bar; data that
    is not newer than the nightly files is ignored."""
    day0 = 20433                                                           # a Friday, as a day number
    P = {"d": {"t": [day0 - 1, day0], "o": [10, 11], "h": [11, 12], "l": [9, 10], "c": [10.5, 11.5], "v": [100, 200]}}
    t_fri = day0 * 86400 + 34200                                           # 09:30 on the exchange clock
    I = {"t": [t_fri, t_fri + 300], "o": [11, 11.2], "h": [11.3, 11.6], "l": [10.9, 11.1], "c": [11.2, 11.5], "v": [5, 6],
         "interval": "5m"}
    mon = (day0 + 3) * 86400 + 34200
    L = {"prev": 11.5, "bars": [[mon, 11.6, 11.9, 11.5, 11.8], [mon + 300, 11.8, 12.4, 11.7, 12.2]]}
    out = js("livemerge", {"P": P, "I": I, "L": L}, tmp_path)
    assert out["d"]["t"] == [day0 - 1, day0, day0 + 3] and out["d"]["c"][-1] == 12.2
    assert out["d"]["h"][-1] == 12.4 and out["d"]["l"][-1] == 11.5 and out["d"]["o"][-1] == 11.6
    assert out["i"]["t"] == [t_fri, t_fri + 300, mon, mon + 300] and out["i"]["v"] == [5, 6, None, None]
    # the nightly run already has a part of Monday: live bars from that session replace it
    I2 = dict(I, t=I["t"] + [mon], o=I["o"] + [11.6], h=I["h"] + [11.7], l=I["l"] + [11.5], c=I["c"] + [11.6], v=I["v"] + [9])
    P2 = {"d": {k: v + [x] for (k, v), x in zip(P["d"].items(), [day0 + 3, 11.6, 11.7, 11.5, 11.6, 9])}}
    out2 = js("livemerge", {"P": P2, "I": I2, "L": L}, tmp_path)
    assert out2["i"]["t"] == [t_fri, t_fri + 300, mon, mon + 300] and out2["i"]["c"][-2:] == [11.8, 12.2]
    assert out2["d"]["t"][-1] == day0 + 3 and out2["d"]["c"][-1] == 12.2 and len(out2["d"]["t"]) == 3
    # live data that is not newer than the nightly bars changes nothing
    assert js("livemerge", {"P": P2, "I": I2, "L": {"bars": [[mon, 11.6, 11.7, 11.5, 11.6]]}}, tmp_path) is None
    # the source's own high, low and volume of the day widen today's bar; those of another day, or from before the opening, don't
    iso = (date(1970, 1, 1) + timedelta(days=day0 + 3)).isoformat()
    day = lambda **k: js("livemerge", {"P": P, "I": I, "L": L, "q": dict({"date": iso, "session": "regular", "high": 12.5, "low": 11.4, "volume": 70}, **k)}, tmp_path)["d"]
    assert [day()[k][-1] for k in "ohlcv"] == [11.6, 12.5, 11.4, 12.2, 70]
    for k in ({"date": "2025-01-03"}, {"session": "pre"}, {"high": None, "low": None, "volume": None}):
        assert [day(**k)[x][-1] for x in "ohlcv"] == [11.6, 12.4, 11.5, 12.2, None]


def test_live_extended_hours_and_market_clock(tmp_path):
    """US pre-market and after-hours bars are added to the 5-minute chart (flagged, drawn faded) but never make a
    daily bar; the full update's complete session keeps its bars and volumes; the market clock knows the sessions."""
    day0 = 20433                                    # a day number (only the time of day matters here)
    P = {"d": {"t": [day0 - 1, day0], "o": [10, 11], "h": [11, 12], "l": [9, 10], "c": [10.5, 11.5], "v": [100, 200]}}
    fri = day0 * 86400
    I = {"t": [fri + 34200, fri + 57300], "o": [11, 11.4], "h": [11.3, 11.6], "l": [10.9, 11.3], "c": [11.2, 11.5],
         "v": [5, 60], "interval": "5m"}       # 09:30 and 15:55: a complete session
    mon = (day0 + 3) * 86400
    pre = {"bars": [[mon + 4 * 3600, 11.5, 11.6, 11.5, 11.6], [mon + 9 * 3600, 11.6, 11.7, 11.6, 11.7]]}
    post_same = {"bars": [[fri + 57300, 11.4, 11.55, 11.3, 11.45], [fri + 16 * 3600, 11.5, 11.6, 11.5, 11.55]]}
    reg_mon = {"bars": pre["bars"] + [[mon + 34200, 11.7, 11.9, 11.6, 11.8]]}
    out = js("livemerge2", {"merges": [{"P": P, "I": I, "L": pre, "market": "US"},
                                       {"P": P, "I": I, "L": post_same, "market": "US"},
                                       {"P": P, "I": I, "L": reg_mon, "market": "US"}],
                            "moments": [["US", "2026-12-14T10:50:00Z"], ["HK", "2026-12-14T10:50:00Z"],
                                        ["US", "2026-12-14T15:00:00Z"], ["US", "2026-12-14T22:00:00Z"],
                                        ["HK", "2026-12-14T04:30:00Z"], ["US", "2026-12-19T15:00:00Z"],
                                        ["US", "2026-07-14T13:45:00Z"]]}, tmp_path)
    m_pre, m_post, m_reg = out["merges"]
    # pre-market only: bars added and flagged, no daily bar for Monday yet
    assert m_pre["i"]["t"][-2:] == [mon + 4 * 3600, mon + 9 * 3600] and m_pre["i"]["x"] == [0, 0, 1, 1]
    assert m_pre["d"]["t"] == [day0 - 1, day0] and not m_pre["daily"] and m_pre["extended"]
    # after hours of the day the full update has: its 15:55 bar (with volume 60) is kept, 16:00 added
    assert m_post["i"]["t"] == [fri + 34200, fri + 57300, fri + 16 * 3600] and m_post["i"]["v"] == [5, 60, None]
    assert m_post["i"]["c"][1] == 11.5 and m_post["i"]["x"] == [0, 0, 1] and not m_post["daily"]
    # the regular session opens: a provisional daily bar from the regular bars only
    assert m_reg["d"]["t"][-1] == day0 + 3 and m_reg["d"]["o"][-1] == 11.7 and m_reg["d"]["c"][-1] == 11.8 and m_reg["daily"]
    assert out["sessions"] == ["pre", "after", "regular", "post", "lunch", "weekend", "regular"]
    assert out["opens"][0] == "2026-12-14T14:30:00.000Z" and out["opens"][1] == "2026-12-15T01:30:00.000Z"
    assert out["opens"][5] == "2026-12-21T14:30:00.000Z"                    # Saturday -> Monday
    assert out["lines"][0].startswith("US pre-market trading") and "09:30 New York time" in out["lines"][0]
    assert out["lines"][1].startswith("Hong Kong market closed") and "on Tuesday at 09:30 HKT" in out["lines"][1]
    assert out["lines"][4] == "Hong Kong market: lunch break until 13:00 HKT."


def test_one_latest_price_whichever_live_file_is_newer(tmp_path):
    """GitHub caches the quotes file and each bars file separately, so they can come from consecutive refreshes: the
    page moves the quote to the bars' last price when the bars are newer, and extends the bars with a newer quote."""
    off = -5 * 3600
    t = 1797267000                                                  # UTC seconds of a price at 12:10 New York
    slot = (t + off) // 300 * 300
    bf_newer = {"tz_offset": off, "t_last": t + 240, "bars": [[slot - 300, 234.8, 234.9, 234.6, 234.65], [slot, 234.65, 234.65, 234.09, 234.13]]}
    q_old = [234.55, 238.93, t, 234.55, "regular"]
    bf_older = {"tz_offset": off, "t_last": t - 400, "bars": [[slot - 300, 234.8, 234.9, 234.6, 234.65]]}
    q_new = [234.40, 238.93, t + 200, 234.40, "regular"]
    out = js("livemerge2", {"merges": [], "moments": [], "fixes": [
        {"q": q_old, "bf": bf_newer, "market": "US"}, {"q": q_new, "bf": bf_older, "market": "US"},
        {"q": q_new, "bf": {"tz_offset": off, "bars": bf_older["bars"]}, "market": "US"}]}, tmp_path)
    assert out["withBars"][0] == [234.13, 238.93, t + 240, 234.13, "regular"]     # the bars are newer: their price
    assert out["patchBars"][0]["bars"] == bf_newer["bars"]                          # ... and they are left alone
    assert out["withBars"][1] == q_new                                              # the quote is newer: kept
    assert out["patchBars"][1]["bars"][-1] == [slot, 234.65, 234.65, 234.4, 234.4]  # ... and it extends the bars
    assert out["patchBars"][2]["bars"] == bf_older["bars"]                          # an old bars file: left alone


def test_chart_times_name_their_time_zone(tmp_path):
    """Chart times are the exchange's clock: the zone is named (EST/EDT, HKT);
    the full update's next start is 16:40 HKT / 16:25 New York time on weekdays. (Node runs these tests in UTC.)"""
    import os
    assert os.environ.get("TZ", "UTC") in ("UTC", "Etc/UTC", "")
    t1220 = 1797252000 + 12 * 3600 + 20 * 60 - 1797252000 % 86400      # Dec 14, 2026 12:20 on an exchange clock
    out = js("livemerge2", {"merges": [], "moments": [],
                            "zones": [["US", "2026-12-15T01:00:00Z"], ["US", "2026-07-14T15:00:00Z"], ["HK", "2026-12-15T01:00:00Z"]],
                            "barTimes": [["US", t1220], ["HK", t1220]],
                            "updates": [["HK", "2026-12-15T01:00:00Z"], ["US", "2026-12-15T01:00:00Z"], ["US", "2026-12-19T03:00:00Z"],
                                        ["HK", "2026-12-15T09:00:00Z"]]}, tmp_path)
    assert out["zones"] == [["EST", "UTC\u22125", "New York time (EST)"], ["EDT", "UTC\u22124", "New York time (EDT)"],
                            ["HKT", "UTC+8", "Hong Kong time (HKT)"]]
    assert out["barTimes"][0] == ["2026-12-14T17:20:00.000Z"]          # 12:20 New York = 17:20 UTC
    assert out["barTimes"][1] == ["2026-12-14T04:20:00.000Z"]          # 12:20 HKT = 04:20 UTC
    assert out["updates"] == ["2026-12-15T08:40:00.000Z", "2026-12-15T21:25:00.000Z", "2026-12-21T21:25:00.000Z",
                              "2026-12-16T08:40:00.000Z"]
