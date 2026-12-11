"""Would following the Quick trades page have made money? A walk-forward replay of its ranking on past years.

Every number the page shows for a stock comes from the nightly run. This script rebuilds, for every trading day
of past years, the page's default ranking ("Best expected result after costs", only positive results), using only
what was known that day:

* the weekly short-horizon models (same signals, same signal tests, same four models as engine/pipeline/models.py)
  are retrained every January on the 10 years before, like the nightly run's 10-year window;
* the blend weights of the four models (Bates-Granger) and the weight the page gives the model's view (the
  calibration slope's conservative lower bound) come only from earlier test years, never from the year traded;
* expected result after costs = exp(ln(1 + required return) x h/252 + weight x model view) - 1 - round-trip cost,
  the page's formula, where the required return is CAPM with a 2-year Blume beta (as on the stock pages) and the
  round-trip cost is estimated from the year before (Corwin-Schultz spread, fees, Hong Kong stamp duty).

Then every h trading days the top N securities are bought, held h days and sold, paying the round-trip cost.
Two timings: at the close the ranking used ("ideal") and at the next morning's open ("realistic": the list is
published after the US close and around the Hong Kong open). Compared, over the same days, with the equal-weight
average of the same stocks (no trading costs) and with the market index.

Survivorship bias: the stocks are today's listed companies followed back in time (free data has no delisted
shares), so absolute returns are flattered for every strategy here; the comparison with the equal-weight average
of the same stocks is the fairer one.

    python scripts/backtest_quick.py --cache cache --out backtest [--site-data store/site_data] [--markets US,HK]
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine.equations import combine as C                 # noqa: E402
from engine.equations import microstructure as MS         # noqa: E402
from engine.pipeline import models as M                   # noqa: E402
from engine.pipeline import panel as P                    # noqa: E402

log = logging.getLogger("backtest")
INDEX_FILE = {"US": "_GSPC", "HK": "_HSI"}
INDEX_NAME = {"US": "S&P 500", "HK": "Hang Seng Index"}
TOTAL_RETURN_FILE = {"US": "SPY", "HK": "2800.HK"}          # index funds: price plus dividends
DEFAULT_RATES = {"US": {"rf": 0.047, "erp": 0.0446}, "HK": {"rf": 0.0336, "erp": 0.0567}}
MIN_EQUITY_PREMIUM = 0.03                                   # as engine/pipeline/analyze.py
HORIZONS = (1, 3, 5)
LABEL = {1: "next trading day", 3: "3 trading days", 5: "1 week"}
FAMOUS = {"US": ["US:NVDA", "US:TSLA", "US:AAPL", "US:MSFT", "US:META", "US:AMZN", "US:AMD", "US:PLTR"],
          "HK": ["HK:0700", "HK:9988", "HK:3690", "HK:1810", "HK:0005", "HK:0941"]}


# ---------------------------------------------------------------------------------------------- data
def load_bundles(cache: Path, markets: list[str]) -> list[dict]:
    out = []
    for f in sorted((cache / "bundles").glob("*.pkl")):
        try:
            with open(f, "rb") as fh:
                b = pickle.load(fh)
        except Exception as exc:                            # a half-written file
            log.warning("skip %s: %s", f.name, exc)
            continue
        m = b.get("meta") or {}
        px = b.get("prices")
        if m.get("market") not in markets or m.get("is_etf") or px is None or len(px) < 800:
            continue
        out.append(b)
    return out


def index_series(cache: Path, name: str) -> pd.Series | None:
    f = cache / "prices" / f"{name}.parquet"
    if not f.exists():
        return None
    df = pd.read_parquet(f)
    s = df["adjclose"].where(df["adjclose"] > 0).dropna()
    s.index = pd.to_datetime(s.index).normalize()
    return s[~s.index.duplicated(keep="last")].sort_index()


def extras(b: dict, idx_ret: pd.Series) -> pd.DataFrame:
    """Per stock and day: the Blume-adjusted 2-year beta known that day, next-morning-open forward returns, and
    the traded value (to skip days without trading)."""
    px = b["prices"]
    f = (px["adjclose"] / px["close"]).replace([np.inf, -np.inf], np.nan).ffill().fillna(1.0)
    ao = np.log(px["open"] * f)
    la = np.log(px["adjclose"])
    r = la.diff()
    mkt = idx_ret.reindex(r.index)
    both = r.notna() & mkt.notna()
    rr, mm = r.where(both), mkt.where(both)
    cov = rr.rolling(504, min_periods=60).cov(mm)
    var = mm.rolling(504, min_periods=60).var()
    beta = 0.67 * (cov / var) + 0.33
    d = pd.DataFrame({"beta_adj": beta, "traded": (px["close"] * px["volume"]).fillna(0.0)}, index=px.index)
    for h in HORIZONS:
        d[f"open_{h}d"] = ao.shift(-(1 + h)) - ao.shift(-1)     # buy at tomorrow's open, sell h days later at the open
    d.index = pd.to_datetime(d.index).normalize()
    d.index.name = "date"
    return d.reset_index()


def yearly_costs(b: dict, years: list[int]) -> dict:
    """Round-trip cost per calendar year, estimated from the 252 trading days before that year began."""
    px = b["prices"]
    etp, stamp = MS.cost_flags(b["meta"])
    out = {}
    for y in years:
        w = px[px.index < pd.Timestamp(year=y, month=1, day=1)].iloc[-252:]
        if len(w) < 60:
            continue
        sp = MS.spread_estimate(w["high"], w["low"], w["close"], b["meta"]["market"], etp=etp)
        out[y] = MS.round_trip_cost(b["meta"]["market"], sp, stamp)
    return out


# ---------------------------------------------------------------------------------------------- models
def walk_forward(q: pd.DataFrame, weekly: np.ndarray, h: int, test_years: list[int], window_years: int = 10) -> pd.DataFrame:
    """Out-of-sample predictions of the four models for every day of every test year (models trained on weekly rows
    of the `window_years` before the year, with the nightly run's purge gap and signal tests)."""
    tcol = f"fwd_{h}d"
    lags = max(0, int(np.ceil(h / 5)) - 1)
    purge = pd.Timedelta(days=int(np.ceil(h / 5)) * 7 + 7)
    y_raw = q[tcol] - q.groupby("date")[tcol].transform("mean")
    parts = []
    for Y in test_years:
        start = pd.Timestamp(year=Y, month=1, day=1)
        trm = weekly & (q["date"] >= start - pd.DateOffset(years=window_years)) & (q["date"] < start - purge) & y_raw.notna()
        train = q.loc[trm].copy()
        if train["date"].nunique() < 100:
            log.info("  %d: not enough training weeks (%d)", Y, train["date"].nunique())
            continue
        lo, hi = train.assign(_y=y_raw[trm])["_y"].quantile([0.005, 0.995])
        train["y"] = y_raw[trm].clip(lo, hi)
        test = q[(q["date"] >= start) & (q["date"] <= pd.Timestamp(year=Y, month=12, day=31))]
        if test.empty:
            continue
        feats, _ = M.select_signals(train, P.SHORT_FEATURES, "y", lags, min_dates=100)
        preds = M._fit_predict(train, test, feats, "y", lags)
        t = pd.DataFrame({"row": test.index, "year": Y})
        for k, v in preds.items():
            t[k] = np.asarray(v, float)
        t["n_signals"] = len(feats)
        t["signals"] = ",".join(feats)
        parts.append(t)
        log.info("  %dd %d: %d signals %s", h, Y, len(feats), feats)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def blend_for_year(q: pd.DataFrame, oos: pd.DataFrame, weekly: np.ndarray, h: int, Y: int) -> tuple[dict, float, dict]:
    """Bates-Granger weights and the calibration slope (lower bound) from the test years BEFORE Y only."""
    past = oos[oos["year"] < Y]
    if past.empty:
        return {}, 0.0, {"n_months": 0}
    rows = q.loc[past["row"].values]
    keep = weekly[past["row"].values]
    tcol = f"fwd_{h}d"
    y = (rows[tcol] - rows.groupby("date")[tcol].transform("mean")).values
    df = pd.DataFrame({"date": rows["date"].values, "y": y}, index=past.index)
    for k in M.MODELS:
        df[k] = past[k].values
    df = df[keep & np.isfinite(df["y"].values)]
    if df.empty:
        return {}, 0.0, {"n_months": 0}
    lo, hi = df["y"].quantile([0.005, 0.995])
    df["y"] = df["y"].clip(lo, hi)
    mse = {k: float(np.nanmean((df["y"] - df[k]) ** 2)) for k in M.MODELS}
    w = C.bates_granger_weights(mse)
    df["combo"] = sum(w[k] * df[k] for k in w)
    slope, cal = M._calibration_slope(df, "combo")
    return w, float(slope), cal


# ---------------------------------------------------------------------------------------------- trading
def stats(r: pd.Series, h: int, invested=None) -> dict:
    """Growth, risk and hit rate of one series of holding-period returns. `invested` marks the periods with at least
    one security bought (the others earned the cash rate): the per-trade numbers use only those."""
    r = pd.Series(r, dtype=float).dropna()
    if len(r) < 5:
        return {"periods": int(len(r))}
    inv = pd.Series(True, index=r.index) if invested is None else pd.Series(np.asarray(invested, bool)[: len(r)], index=r.index)
    ri = r[inv]
    ppy = 252 / h
    eq = (1 + r).cumprod()
    years = len(r) / ppy
    dd = float((eq / eq.cummax() - 1).min())
    sd = float(r.std(ddof=1))
    return {"periods": int(len(r)), "invested_periods": int(inv.sum()), "years": round(years, 2),
            "mean_per_trade": float(ri.mean()) if len(ri) else None, "median_per_trade": float(ri.median()) if len(ri) else None,
            "hit_rate": float((ri > 0).mean()) if len(ri) else None,
            "cagr": float(eq.iloc[-1] ** (1 / years) - 1) if eq.iloc[-1] > 0 else -1.0,
            "growth_of_10000": float(10000 * eq.iloc[-1]), "vol_annual": sd * math.sqrt(ppy),
            "sharpe_rf0": float(r.mean() / sd * math.sqrt(ppy)) if sd > 0 else None,
            "max_drawdown": dd, "worst_period": float(r.min()), "best_period": float(r.max())}


def capm_vs(r: pd.Series, mkt: pd.Series, h: int) -> dict:
    df = pd.concat([r.rename("r"), mkt.rename("m")], axis=1).dropna()
    if len(df) < 30 or df["m"].var() <= 0 or df["r"].std() < 1e-9:
        return {}
    b = float(np.cov(df["r"], df["m"], ddof=1)[0, 1] / df["m"].var(ddof=1))
    a = float(df["r"].mean() - b * df["m"].mean())
    resid = df["r"] - a - b * df["m"]
    se = float(resid.std(ddof=2) / math.sqrt(len(df)))
    return {"beta": b, "alpha_per_year": a * 252 / h, "alpha_t": a / se if se > 0 else None}


def simulate(day: pd.DataFrame, h: int, top: int, idx_level: pd.Series, rf: float, key: str = "expected",
             positive_only: bool = True) -> pd.DataFrame:
    """Every h trading days: buy the top `top` by `key` (only positive expected results if positive_only), hold h
    days. Returns one row per holding period."""
    dates = np.sort(day["date"].unique())
    rows = []
    gb = dict(tuple(day.groupby("date")))
    for t in dates[::h]:
        g = gb[t]
        g = g[np.isfinite(g[key]) & np.isfinite(g[f"fwd_{h}d"]) & (g["traded"] > 0)]
        if g.empty:
            continue
        ew = float(np.expm1(g[f"fwd_{h}d"]).mean())
        cand = g[g["expected"] > 0] if positive_only else g
        if key == "alpha" and g["alpha"].round(12).nunique() < 10:
            cand = g.iloc[0:0]                                   # the model had no view that year: stay in cash
        pick = cand.nlargest(top, key)
        i0 = idx_level.index.searchsorted(pd.Timestamp(t))
        ix = float(idx_level.iloc[i0 + h] / idx_level.iloc[i0] - 1) if i0 + h < len(idx_level) and idx_level.index[i0] == pd.Timestamp(t) else np.nan
        cash = rf * h / 252
        if pick.empty:
            rows.append({"date": t, "n": 0, "gross": cash, "net": cash, "net_open": cash, "cost": 0.0, "ew": ew, "index": ix,
                         "picks": ""})
            continue
        gross = np.expm1(pick[f"fwd_{h}d"])
        op = np.expm1(pick[f"open_{h}d"])
        n = len(pick)
        fill = (top - n) / top                                   # unfilled slots stay in cash
        rows.append({"date": t, "n": n, "gross": float(gross.mean()) * (1 - fill) + fill * cash,
                     "net": float((gross - pick["cost"]).mean()) * (1 - fill) + fill * cash,
                     "net_open": float(np.nanmean(op - pick["cost"])) * (1 - fill) + fill * cash if op.notna().any() else np.nan,
                     "cost": float(pick["cost"].mean()) * (1 - fill), "ew": ew, "index": ix,
                     "picks": "|".join(pick["id"])})
    return pd.DataFrame(rows)


def famous_trades(day: pd.DataFrame, sims: dict, ids: list[str], h: int) -> dict:
    out = {}
    tcol = f"fwd_{h}d"
    sim = sims.get((h, 10))
    if sim is None or sim.empty:
        return out
    picked = {(d, s) for d, ps in zip(sim["date"], sim["picks"]) for s in str(ps).split("|") if s}
    rebal = set(sim["date"])
    on = day[day["date"].isin(rebal)]
    rank = on.groupby("date")["expected"].rank(ascending=False)
    for sid in ids:
        g = on[on["id"] == sid].sort_values("date")
        if g.empty:
            continue
        g = g.assign(net=np.expm1(g[tcol]) - g["cost"], gross=np.expm1(g[tcol]))
        g["rank"] = rank.reindex(g.index).values
        inn = g[[(d, sid) in picked for d in g["date"]]]
        out[sid] = {"periods_available": int(len(g)), "times_picked": int(len(inn)),
                    "mean_net_when_picked": float(inn["net"].mean()) if len(inn) else None,
                    "hit_rate_when_picked": float((inn["net"] > 0).mean()) if len(inn) else None,
                    "mean_gross_all_periods": float(g["gross"].mean()),
                    "median_rank": float(g["rank"].median()) if g["rank"].notna().any() else None,
                    "best": [(str(pd.Timestamp(d).date()), float(x)) for d, x in inn.nlargest(5, "net")[["date", "net"]].values],
                    "worst": [(str(pd.Timestamp(d).date()), float(x)) for d, x in inn.nsmallest(5, "net")[["date", "net"]].values],
                    "by_year": {int(y): {"picked": int(len(gg)), "mean_net": float(gg["net"].mean())}
                                for y, gg in inn.groupby(pd.to_datetime(inn["date"]).dt.year)}}
    return out


# ---------------------------------------------------------------------------------------------- main
def run_market(m: str, bundles: list[dict], cache: Path, rates: dict, years_back: int, tops: list[int]) -> dict:
    t0 = time.time()
    idx_lvl = index_series(cache, INDEX_FILE[m])
    if idx_lvl is None:
        return {"status": f"no {INDEX_NAME[m]} history in the cache"}
    idx_ret = np.log(idx_lvl / idx_lvl.shift(1)).dropna()
    tr_lvl = index_series(cache, TOTAL_RETURN_FILE[m])
    bench = tr_lvl if tr_lvl is not None and len(tr_lvl) > 1000 else idx_lvl
    frames, ext, costs = [], [], {}
    for b in bundles:
        try:
            sp = P.short_panel(b, idx_ret, years=years_back, daily=True)
        except Exception as exc:
            log.warning("panel %s failed: %s", b["meta"]["id"], exc)
            continue
        sp = sp[~sp["is_live"]]
        frames.append(sp)
        e = extras(b, idx_ret)
        e["id"] = b["meta"]["id"]
        ext.append(e)
        yrs = sorted({d.year for d in sp["date"]})
        for y, c in yearly_costs(b, yrs).items():
            costs[(b["meta"]["id"], y)] = c
    if not frames:
        return {"status": "no stocks"}
    q = pd.concat(frames, ignore_index=True)
    q = q.merge(pd.concat(ext, ignore_index=True), on=["id", "date"], how="left")
    log.info("%s: %d stocks, %d stock-days (%.0fs)", m, q["id"].nunique(), len(q), time.time() - t0)
    q = M.short_features(q, {})                              # costs are set per year below
    yr = q["date"].dt.year
    q["cost"] = [costs.get((i, y), np.nan) for i, y in zip(q["id"], yr)]
    q["cost"] = q["cost"].fillna(q.groupby(yr)["cost"].transform("median"))
    q = q.reset_index(drop=True)
    per = q["date"].dt.to_period("W-FRI")
    weekly = (q.groupby(["id", per])["date"].transform("max") == q["date"]).values
    years = sorted(set(yr))
    test_years = [y for y in years if y >= years[0] + 3]
    rf, erp = rates["rf"], rates["erp"]
    re = np.maximum(rf + q["beta_adj"].fillna(1.0) * erp, rf + MIN_EQUITY_PREMIUM)
    q["sigma_ann"] = q["vol_1m"]
    res = {"market": m, "stocks": int(q["id"].nunique()), "first_date": str(q["date"].min().date()),
           "last_date": str(q["date"].max().date()), "rates": rates, "horizons": {}}
    for h in HORIZONS:
        th = time.time()
        oos = walk_forward(q, weekly, h, test_years)
        if oos.empty:
            res["horizons"][str(h)] = {"status": "no out-of-sample years"}
            continue
        trade_years = sorted(oos["year"].unique())[1:]           # the first test year only calibrates
        blends, parts = {}, []
        for Y in trade_years:
            w, slope, cal = blend_for_year(q, oos, weekly, h, Y)
            o = oos[oos["year"] == Y]
            alpha = sum(w.get(k, 0.0) * o[k].values for k in M.MODELS) if w else np.zeros(len(o))
            parts.append(pd.DataFrame({"row": o["row"].values, "alpha": alpha, "slope": slope}))
            blends[int(Y)] = {"weights": w, "slope": slope, "calibration": cal, "signals": o["signals"].iloc[0]}
        a = pd.concat(parts, ignore_index=True)
        day = q.loc[a["row"].values, ["id", "date", f"fwd_{h}d", f"open_{h}d", "cost", "traded", "sigma_ann"]].copy()
        day["alpha"] = a["alpha"].values
        day["slope"] = a["slope"].values
        w_view = np.where(day["slope"] > 0, np.clip(day["slope"], 1e-4, 0.95), 0.0)
        day["expected"] = np.expm1(np.log1p(re.values[a["row"].values]) * h / 252 + w_view * day["alpha"].values) - day["cost"].values
        day["ratio"] = day["expected"] / (day["sigma_ann"] * math.sqrt(h / 252))
        sims, out = {}, {"trade_years": f"{trade_years[0]}-{trade_years[-1]}", "blend_by_year": blends,
                         "share_of_days_with_model_view": float((day["slope"] > 0).mean()), "strategies": {}}
        bench_r = None
        for top in tops:
            for name, key, pos in (("page default: best expected after costs, positives only", "expected", True),
                                   ("best for the risk (expected / typical move)", "ratio", True),
                                   ("model view only (no required return), any sign", "alpha", False)):
                if name.startswith("best for") and top != 10:
                    continue
                if name.startswith("model view") and top != 10:
                    continue
                sim = simulate(day, h, top, bench, rf, key, pos)
                if name.startswith("page default"):
                    sims[(h, top)] = sim
                if sim.empty:
                    continue
                r = pd.Series(sim["net"].values, index=pd.to_datetime(sim["date"]))
                ro = pd.Series(sim["net_open"].values, index=r.index)
                ew = pd.Series(sim["ew"].values, index=r.index)
                ix = pd.Series(sim["index"].values, index=r.index)
                bench_r = (ew, ix)
                inv = (sim["n"] > 0).values
                by_year = {int(y): {"strategy": float((1 + g["net"]).prod() - 1), "realistic_open": float((1 + g["net_open"].fillna(0)).prod() - 1),
                                    "equal_weight": float((1 + g["ew"]).prod() - 1), "index": float((1 + g["index"].fillna(0)).prod() - 1),
                                    "beat_equal_weight_share": float((g["net"] > g["ew"]).mean())}
                           for y, g in sim.groupby(pd.to_datetime(sim["date"]).dt.year)}
                out["strategies"][f"{name}, top {top}"] = {
                    "ideal_close": stats(r, h, inv), "realistic_open": stats(ro, h, inv), "before_costs": stats(pd.Series(sim["gross"].values), h, inv),
                    "share_beating_equal_weight": float((r[inv] > ew[inv]).mean()) if inv.any() else None,
                    "mean_cost_per_trade": float(sim.loc[inv, "cost"].mean()) if inv.any() else 0.0,
                    "cost_per_year": float(sim["cost"].mean() * 252 / h), "periods_in_cash": int((sim["n"] == 0).sum()),
                    "capm_vs_index": capm_vs(r, ix, h), "by_year": by_year,
                    "equity_monthly": {str(k.date()): round(float(v), 4) for k, v in (1 + r).cumprod().resample("ME").last().items()}}
        if bench_r is not None:
            ew, ix = bench_r
            out["equal_weight_same_stocks"] = stats(ew, h) | {"equity_monthly": {str(k.date()): round(float(v), 4) for k, v in (1 + ew).cumprod().resample("ME").last().items()}}
            out["index"] = stats(ix, h) | {"name": INDEX_NAME[m] + (" (with dividends, via its index fund)" if bench is tr_lvl else ""),
                                           "equity_monthly": {str(k.date()): round(float(v), 4) for k, v in (1 + ix.fillna(0)).cumprod().resample("ME").last().items()}}
        out["famous"] = famous_trades(day, sims, FAMOUS.get(m, []), h)
        res["horizons"][str(h)] = out
        log.info("%s %dd done (%.0fs)", m, h, time.time() - th)
    return res


def pct(x, nd=1):
    return "–" if x is None or not np.isfinite(x) else f"{100 * x:+.{nd}f}%"


def _n(x, fmt="{:.2f}"):
    return "–" if x is None or (isinstance(x, float) and not np.isfinite(x)) else fmt.format(x)


def report_md(results: dict) -> str:
    L = ["# Quick trades backtest", "", f"Generated {results['generated']}. Stocks: today's listed companies followed back "
         "(survivorship bias flatters absolute returns; compare with the equal-weight column).", ""]
    for m, res in results["markets"].items():
        if "horizons" not in res:
            L += [f"## {m}: {res.get('status')}", ""]
            continue
        L += [f"## {m}: {res['stocks']} stocks, {res['first_date']} to {res['last_date']}", ""]
        for h, out in res["horizons"].items():
            if "strategies" not in out:
                continue
            h = int(h)
            L += [f"### Hold {LABEL[h]} ({out['trade_years']}; the model's view was used on "
                  f"{100 * out['share_of_days_with_model_view']:.0f}% of days)", "",
                  "| Strategy | Invested | Per trade (after costs) | Trades in profit | Beat equal-weight | Yearly (ideal) | Yearly (next open) | Before costs | Market beta | Yearly return not explained by the market (t) | Worst drop | $10,000 became |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for name, s in out["strategies"].items():
                a, o, g, cp = s["ideal_close"], s["realistic_open"], s["before_costs"], s.get("capm_vs_index") or {}
                inv = a.get("invested_periods", 0) / max(1, a.get("periods", 1))
                L.append(f"| {name} | {100 * inv:.0f}% | {pct(a.get('mean_per_trade'), 2)} | {_n(a.get('hit_rate'), '{:.0%}')} | "
                         f"{_n(s['share_beating_equal_weight'], '{:.0%}')} | {pct(a.get('cagr'))} | {pct(o.get('cagr'))} | {pct(g.get('cagr'))} | "
                         f"{_n(cp.get('beta'))} | {pct(cp.get('alpha_per_year'))} ({_n(cp.get('alpha_t'), '{:.1f}')}) | "
                         f"{pct(a.get('max_drawdown'), 0)} | ${a.get('growth_of_10000', float('nan')):,.0f} |")
            for k, lab in (("equal_weight_same_stocks", "Equal-weight, same stocks (no costs)"), ("index", None)):
                s = out.get(k) or {}
                if s:
                    L.append(f"| {lab or s.get('name')} | 100% | {pct(s.get('mean_per_trade'), 2)} | {_n(s.get('hit_rate'), '{:.0%}')} | – | "
                             f"{pct(s.get('cagr'))} | – | – | {'1.00' if k == 'index' else '–'} | – | {pct(s.get('max_drawdown'), 0)} | ${s.get('growth_of_10000', float('nan')):,.0f} |")
            main = next((v for k, v in out["strategies"].items() if k.startswith("page default") and k.endswith("top 10")), None)
            if main:
                L += ["", "Year by year (page default, top 10, after costs):", "",
                      "| Year | Strategy | Next-open timing | Equal-weight | Index | Periods beating equal-weight |", "|---|---|---|---|---|---|"]
                for y, v in sorted(main["by_year"].items(), key=lambda kv: int(kv[0])):
                    L.append(f"| {y} | {pct(v['strategy'])} | {pct(v['realistic_open'])} | {pct(v['equal_weight'])} | {pct(v['index'])} | {v['beat_equal_weight_share']:.0%} |")
            fam = out.get("famous") or {}
            if fam:
                L += ["", "Famous names (page default, top 10):", "",
                      "| Stock | Times picked | Average result when picked (after costs) | Picks in profit | Its average result over all periods (before costs) |",
                      "|---|---|---|---|---|"]
                for sid, v in fam.items():
                    L.append(f"| {sid} | {v['times_picked']} of {v['periods_available']} | {pct(v['mean_net_when_picked'], 2)} | "
                             f"{_n(v['hit_rate_when_picked'], '{:.0%}')} | {pct(v['mean_gross_all_periods'], 2)} |")
            L.append("")
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--out", default="backtest")
    ap.add_argument("--site-data", default=None, help="folder with markets/US.json etc. for today's rf and ERP")
    ap.add_argument("--markets", default="US,HK")
    ap.add_argument("--years", type=int, default=14, help="years of history per stock")
    ap.add_argument("--top", default="5,10,20")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cache, out = Path(a.cache), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    markets = [x for x in a.markets.split(",") if x]
    rates = dict(DEFAULT_RATES)
    if a.site_data:
        for m in markets:
            f = Path(a.site_data) / "markets" / f"{m}.json"
            if f.exists():
                j = json.loads(f.read_text())
                if j.get("rf") is not None and j.get("erp") is not None:
                    rates[m] = {"rf": float(j["rf"]), "erp": float(j["erp"])}
    results = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "markets": {}}
    for m in markets:
        bundles = load_bundles(cache, [m])
        log.info("%s: %d stock bundles", m, len(bundles))
        results["markets"][m] = run_market(m, bundles, cache, rates[m], a.years, [int(x) for x in a.top.split(",")])
        del bundles
    (out / "quick_backtest.json").write_text(json.dumps(results, default=float, separators=(",", ":")))
    md = report_md(results)
    (out / "quick_backtest.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
