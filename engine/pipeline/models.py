"""Cross-sectional return models, trained per market on the whole panel, with an honest walk-forward test.

For every test year Y the models only see labels that were fully known before Y starts (12-month
targets => training dates <= Jan(Y-1)), then predict every month of Y. Signals must pass a
Newey-West t > 3 information-coefficient test inside the training window (Harvey, Liu & Zhu 2016).
"""
from __future__ import annotations

import logging
import warnings

import numpy as np
import pandas as pd

from ..equations import combine as C
from ..equations import evaluation as E
from ..equations import timeseries as TS
from .panel import EXPECTED_SIGN, FEATURES, SHORT_FEATURES, SHORT_HORIZONS, SURVIVORSHIP_EXCLUDED

log = logging.getLogger(__name__)
T_HURDLE = 3.0
NW_LAGS = 11  # overlapping 12-month returns sampled monthly
MIN_TRAIN_MONTHS = 60


def prepare(panel: pd.DataFrame) -> pd.DataFrame:
    """Rank-normalise each feature within each month to [-0.5, 0.5]; demean targets within each month."""
    p = panel.copy()
    p["excess_12m"] = p["fwd_12m"] - np.log1p(p["rf"].fillna(0))
    for f in FEATURES:
        r = p.groupby("date")[f].rank(pct=True)
        n = p.groupby("date")[f].transform("count")
        p["z_" + f] = np.where(n >= 10, r - 0.5, np.nan)
    p["y"] = p["excess_12m"] - p.groupby("date")["excess_12m"].transform("mean")
    p["y1"] = p["fwd_1m"] - p.groupby("date")["fwd_1m"].transform("mean")
    lo, hi = p["y"].quantile([0.005, 0.995])
    p["y"] = p["y"].clip(lo, hi)
    return p


MODELS = ("fm", "enet", "gbt", "mlp")
MAX_TEST_YEARS = 15  # walk-forward over the most recent 15 years (keeps the nightly run within its time limit)


def select_signals(train: pd.DataFrame, features=None, target: str = "y", nw_lags: int = NW_LAGS,
                   min_dates: int = 36) -> tuple[list[str], dict]:
    """A signal is used when its information coefficient passes t > 3 (Newey-West) AND points the way published
    research found (EXPECTED_SIGN); size and illiquidity are never used (survivorship bias, see panel.py)."""
    table, chosen = {}, []
    for f in (features or FEATURES):
        ic = C.ic_series(train, "z_" + f, target)
        s = C.ic_summary(ic, nw_lags)
        table[f] = s
        if f in SURVIVORSHIP_EXCLUDED:
            s["excluded"] = "survivorship"
            continue
        sign = EXPECTED_SIGN.get(f, 0)
        mean_ic = s.get("mean_ic")
        if sign and mean_ic is not None and np.isfinite(mean_ic) and np.sign(mean_ic) != sign:
            s["excluded"] = "wrong sign"
            continue
        if s.get("n", 0) >= min_dates and np.isfinite(s.get("t_nw", np.nan)) and abs(s["t_nw"]) > T_HURDLE:
            chosen.append(f)
    return chosen, table


def _fit_predict(train: pd.DataFrame, test: pd.DataFrame, feats: list[str], target: str = "y",
                 nw_lags: int = NW_LAGS) -> dict:
    if not feats:
        z = np.zeros(len(test))
        return {k: z for k in MODELS}
    cols = ["z_" + f for f in feats]
    tr = train.dropna(subset=[target])
    Xtr = tr[cols].fillna(0.0).values
    Xte = test[cols].fillna(0.0).values
    out = {}
    fm = C.fama_macbeth(tr, cols, target, nw_lags=nw_lags)
    if fm.get("ok"):
        g = np.array([fm["premium"][c] for c in cols])
        out["fm"] = Xte @ g
    else:
        out["fm"] = np.zeros(len(test))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        out["enet"] = C.fit_elastic_net(Xtr, tr[target].values, alpha=1e-4).predict(Xte)
        if len(tr) > 2000:
            out["gbt"] = C.fit_gbt(tr[cols].values, tr[target].values).predict(test[cols].values)
            out["mlp"] = C.fit_mlp(Xtr, tr[target].values).predict(Xte)
        else:
            out["gbt"] = out["enet"]
            out["mlp"] = out["enet"]
    return out


def _calibration_slope(df: pd.DataFrame, col: str) -> tuple[float, dict]:
    """Monthly slope of realised on predicted (both demeaned within the month), averaged over time.
    The weight used is the conservative lower bound: mean - 2 Newey-West standard errors, clipped to [0, 1]."""
    slopes = []
    for _, g in df.dropna(subset=[col, "y"]).groupby("date"):
        x, yv = g[col].values, g["y"].values
        if len(g) >= 10 and np.sum(x * x) > 0:
            slopes.append(np.sum(x * yv) / np.sum(x * x))
    if len(slopes) < 24:
        return 0.0, {"n_months": len(slopes)}
    s = np.asarray(slopes)
    se = float(np.sqrt(E.newey_west_var_of_mean(s, NW_LAGS)))
    lower = float(np.clip(s.mean() - 2 * se, 0.0, 1.0))
    return lower, {"mean": float(s.mean()), "se": se, "lower_bound_used": lower, "n_months": len(s)}


def _long_short(df: pd.DataFrame, col: str) -> pd.Series:
    """Top-decile minus bottom-decile next-month return, formed each month on the prediction. Months in which the
    model made no real ranking (no signal passed the tests, so every forecast is the same) are left out, otherwise
    ties would be split arbitrarily and the 'portfolio' would measure nothing."""
    rets = {}
    for d, g in df.dropna(subset=[col, "y1"]).groupby("date"):
        if len(g) < 30 or g[col].nunique() < 10:
            continue
        q = g[col].rank(pct=True)
        rets[d] = g.loc[q >= 0.9, "y1"].mean() - g.loc[q <= 0.1, "y1"].mean()
    return pd.Series(rets, dtype=float).sort_index()


def run_market(panel: pd.DataFrame, market: str, erp: float) -> dict:
    p = prepare(panel[panel["market"] == market])
    dates = np.sort(p["date"].unique())
    out: dict = {"market": market, "n_stocks_now": int(p[p["date"] == dates[-1]]["id"].nunique()) if len(dates) else 0,
                 "n_months": int(len(dates)), "first_month": str(pd.Timestamp(dates[0]).date()) if len(dates) else None}
    if len(dates) < MIN_TRAIN_MONTHS + 24:
        out["status"] = "insufficient history for a walk-forward test"
        out["live"] = {}
        out["selected"] = []
        return out
    years = sorted({pd.Timestamp(d).year for d in dates})
    first_test = pd.Timestamp(dates[0]).year + MIN_TRAIN_MONTHS // 12 + 1
    oos = []
    selections = {}
    ou_c = []
    for Y in [y for y in years if y >= max(first_test, years[-1] - MAX_TEST_YEARS + 1)]:
        cutoff = pd.Timestamp(year=Y - 1, month=1, day=31)
        train = p[(p["date"] <= cutoff) & p["y"].notna()]
        test = p[(p["date"] >= pd.Timestamp(year=Y, month=1, day=1)) & (p["date"] <= pd.Timestamp(year=Y, month=12, day=31))]
        if train["date"].nunique() < MIN_TRAIN_MONTHS - 12 or test.empty:
            continue
        feats, _ = select_signals(train)
        selections[Y] = feats
        preds = _fit_predict(train, test, feats)
        t = test[["id", "date", "y", "y1", "excess_12m", "fwd_12m", "rf", "vol_yz_3m", "beta_1y", "z_fv_gap",
                  "fv_gap"]].copy()
        for k, v in preds.items():
            t[k] = v
        # valuation view: closure speed (Eq 24) estimated on training data only
        ou = ou_panel(train)
        c = ou.get("closure_1y") or 0.0
        ou_c.append(c)
        t["val_view"] = c * t["fv_gap"] - (c * t["fv_gap"]).groupby(t["date"]).transform("mean")
        oos.append(t)
    if not oos:
        out["status"] = "insufficient history for a walk-forward test"
        out["live"] = {}
        out["selected"] = []
        return out
    o = pd.concat(oos, ignore_index=True)
    # Eq 56: Bates-Granger weights from out-of-sample MSE
    mse = {k: float(np.nanmean((o["y"] - o[k]) ** 2)) for k in MODELS}
    w = C.bates_granger_weights(mse)
    o["combo"] = sum(w[k] * o[k] for k in w)
    lab = o.dropna(subset=["y"])
    ic = C.ic_series(lab, "combo", "y")
    ev = {
        "test_years": f"{lab['date'].min().year}-{lab['date'].max().year}" if len(lab) else None,
        "n_predictions": int(len(lab)),
        "ic": C.ic_summary(ic, NW_LAGS, breadth=out["n_stocks_now"]),
        "r2_oos": E.r2_oos(lab["y"], lab["combo"], np.zeros(len(lab))),
        "diebold_mariano": E.diebold_mariano(lab["y"] - lab["combo"], lab["y"], h=12),
    }
    ev["calibration_slope_ml"], ev["calibration_ml"] = _calibration_slope(lab, "combo")
    ev["calibration_slope_valuation"], ev["calibration_valuation"] = _calibration_slope(lab, "val_view")
    ev.update({
        "model_mse": mse, "bates_granger_weights": w,
    })
    # Eq 30 / 59: long-short portfolio of each model, deflated for the number of models tried
    ls = {k: _long_short(o, k).dropna() for k in MODELS + ("combo",)}
    srs = [s.mean() / s.std(ddof=1) for s in ls.values() if len(s) >= 24 and s.std(ddof=1) > 0]
    combo_ls = ls["combo"]
    if len(combo_ls) >= 24:
        ev["long_short"] = {"months": int(len(combo_ls)), "mean_monthly": float(combo_ls.mean()),
                            "sharpe_annual": float(combo_ls.mean() / combo_ls.std(ddof=1) * np.sqrt(12)),
                            "deflated_sharpe": E.deflated_sharpe(combo_ls.values, srs)}
    else:  # too few months in which the model actually ranked stocks to judge a strategy built on it
        ev["long_short"] = {"months": int(len(combo_ls)), "note": "too few months with a real ranking (fewer than 24)"}
    # Eq 57 / 58: are 80% bands honest? ex-ante band = prior mean + alpha +/- 1.2816 sigma
    band = lab.dropna(subset=["fwd_12m", "vol_yz_3m"])
    if len(band) > 200:
        mu = np.log1p(band["rf"].fillna(0)) + band["beta_1y"].clip(0, 2.5).fillna(1) * erp + \
             ev["calibration_slope_ml"] * band["combo"] - 0.5 * band["vol_yz_3m"] ** 2
        sig = band["vol_yz_3m"].clip(0.05, 2.0)
        lo, hi = mu - 1.2816 * sig, mu + 1.2816 * sig
        miss = ((band["fwd_12m"] < lo) | (band["fwd_12m"] > hi)).sum()
        ev["band_80"] = E.kupiec_pof(len(band), int(miss), 0.20)
        ev["pinball"] = {str(tau): E.pinball_loss(band["fwd_12m"], mu + z * sig, tau)
                         for tau, z in [(0.1, -1.2816), (0.5, 0.0), (0.9, 1.2816)]}
    out["evaluation"] = ev
    out["selection_by_year"] = {str(k): v for k, v in selections.items()}
    # ---------------- live model: train on everything labelled, predict the latest month
    latest = p["date"].max()
    train = p[p["y"].notna()]
    feats, table = select_signals(train)
    out["selected"] = feats
    out["ic_table"] = table
    now = p[p["date"] == latest].copy()
    preds = _fit_predict(train, now, feats)
    now["alpha"] = sum(w[k] * preds[k] for k in w) if w else 0.0
    ou = ou_panel(train)
    out["ou"] = ou
    fm = C.fama_macbeth(train, ["z_" + f for f in feats], "y", nw_lags=NW_LAGS) if feats else {"ok": False}
    if fm.get("ok"):
        out["fm_premia"] = {k[2:]: {"premium": float(v), "t_nw": float(fm["t_nw"][k])}
                            for k, v in fm["premium"].items() if k != "const"}
    pct = {f: now.set_index("id")["z_" + f] + 0.5 for f in FEATURES}
    out["live"] = {r["id"]: {"alpha": float(r["alpha"]) if np.isfinite(r["alpha"]) else 0.0,
                             "percentiles": {f: (None if not np.isfinite(pct[f].get(r["id"], np.nan)) else float(pct[f][r["id"]]))
                                             for f in FEATURES}}
                   for _, r in now.iterrows()}
    out["latest_month"] = str(pd.Timestamp(latest).date())
    out["status"] = "ok"
    return out


def ou_panel(p: pd.DataFrame) -> dict:
    """Eq 24 on x = ln(FV/P): annual AR(1) with stock fixed effects -> closure fraction per year."""
    d = p[["id", "date", "fv_gap"]].dropna().copy()
    if len(d) < 500:
        return {"ok": False, "closure_1y": 0.0}
    d["key"] = d["date"] + pd.offsets.MonthEnd(12)
    nxt = d[["id", "date", "fv_gap"]].rename(columns={"date": "key", "fv_gap": "x_next"})
    m = d.merge(nxt, on=["id", "key"], how="inner")
    res = TS.ou_fit_panel(m, "id", "fv_gap", "x_next")
    if not res.get("ok"):
        return {"ok": False, "closure_1y": 0.0}
    return res


# ====================================================================== short horizons (1, 3, 5, 21 days)
def short_features(p: pd.DataFrame, costs: dict) -> pd.DataFrame:
    """Cross-sectional features of the short-horizon models, per date: sector momentum and within-sector
    reversal (Eq 73), every signal as its rank among that date's stocks (-0.5 ... +0.5), and each stock's
    round-trip trading cost."""
    p = p.copy()
    # Eq 73: sector momentum and within-sector reversal (unclear sectors count as their own group)
    grp = np.where(p["sector"].eq("Mixed / unclear"), "u:" + p["id"], p["sector"])
    p["_g"] = grp
    p["sector_mom_1m"] = p.groupby(["date", "_g"])["ret_1m"].transform("mean")
    p.loc[p.groupby(["date", "_g"])["ret_1m"].transform("count") < 3, "sector_mom_1m"] = np.nan
    p["ind_rev_1w"] = -(p["ret_1w"] - p.groupby(["date", "_g"])["ret_1w"].transform("mean"))
    p.loc[p.groupby(["date", "_g"])["ret_1w"].transform("count") < 3, "ind_rev_1w"] = np.nan
    for f in SHORT_FEATURES:
        rnk = p.groupby("date")[f].rank(pct=True)
        cnt = p.groupby("date")[f].transform("count")
        p["z_" + f] = np.where(cnt >= 10, rnk - 0.5, np.nan)
    p["cost"] = p["id"].map(costs).fillna(np.nanmedian(list(costs.values())) if costs else 0.002)
    return p


def edge_stats(arr, dates=None, universe=None, per_year: float = 52.0) -> dict:
    """Summary of a strategy's per-period results against the average security: arr rows = (before costs, after
    costs). The mean with its standard error and 95% range (mean +- 1.96 standard errors, a normal approximation), how
    often it was ahead, the max drawdown after costs (the largest fall of the compounded value prod(1 + r) from its
    previous high, a negative number: the textbook definition), the information ratio after costs scaled to a year
    (mean / standard deviation x sqrt(periods a year): the Sharpe ratio of a return measured against the average
    security instead of cash), and how many securities were ranked per period. Periods are assumed not to overlap."""
    a = np.asarray(arr, float).reshape(-1, 2)
    k = len(a)
    out: dict = {"periods": int(k)}
    if not k:
        return out
    for j, name in ((0, "gross"), (1, "net")):
        x = a[:, j]
        m = float(x.mean())
        se = float(x.std(ddof=1) / np.sqrt(k)) if k > 1 else float("nan")
        out[f"{name}_mean"] = m
        out[f"{name}_hit_rate"] = float((x > 0).mean())
        out[f"{name}_se"] = se if np.isfinite(se) else None
        out[f"{name}_ci95"] = [m - 1.96 * se, m + 1.96 * se] if np.isfinite(se) else None
    net = a[:, 1]
    wealth = np.concatenate([[1.0], np.cumprod(1.0 + net)])
    out["net_max_drawdown"] = float(np.min(wealth / np.maximum.accumulate(wealth) - 1.0))
    sd = float(net.std(ddof=1)) if k > 1 else 0.0
    out["net_info_ratio_ann"] = float(net.mean() / sd * np.sqrt(per_year)) if sd > 0 else None
    if universe is not None and len(universe):
        out["n_universe"] = float(np.mean(universe))
    if dates is not None and len(dates):
        ds = sorted(pd.Timestamp(d) for d in dates)
        out["first_date"], out["last_date"] = str(ds[0].date()), str(ds[-1].date())
    return out


def decile_tables(o: pd.DataFrame, tcol: str) -> dict:
    """The out-of-sample test of a ranking, one period per test date (weekly): the top 10% minus the bottom 10%, and a
    buyer of the top 10% against the average security (no short selling), before and after one round trip of each
    security's trading costs. Needs more than 20 periods; each summarised by edge_stats (52 periods a year)."""
    rows, buy, days_used, univ = [], [], [], []
    for d, g in o.dropna(subset=["combo", tcol]).groupby("date"):
        if len(g) < 30 or g["combo"].nunique() < 10:   # no view that day: nothing to rank
            continue
        days_used.append(d)
        univ.append(len(g))
        qq = g["combo"].rank(pct=True)
        top, bot = g[qq >= 0.9], g[qq <= 0.1]
        gross = top[tcol].mean() - bot[tcol].mean()
        rows.append((gross, gross - top["cost"].mean() - bot["cost"].mean()))
        edge = top[tcol].mean() - g[tcol].mean()
        buy.append((edge, edge - top["cost"].mean()))
    if len(rows) <= 20:
        return {}
    return {"long_short": edge_stats(rows, days_used, univ), "top_decile": edge_stats(buy, days_used, univ)}


def run_short_market(sp: pd.DataFrame, market: str, costs: dict) -> dict:
    """Weekly cross-sectional models for the next 1, 3, 5 and 21 trading days, tested walk-forward.

    `costs` maps stock id -> round-trip trading cost; the long-short test is reported before and after it.
    """
    p = sp[sp["market"] == market].copy()
    if p.empty:
        return {"status": "no data", "horizons": {}}
    live_date = p.loc[p["is_live"], "date"].max()
    p.loc[p["is_live"], "date"] = live_date  # rank all live rows together
    p = short_features(p, costs)
    dates = np.sort(p.loc[~p["is_live"], "date"].unique())
    years = sorted({pd.Timestamp(d).year for d in dates})
    out = {"market": market, "status": "ok", "horizons": {}, "live_date": str(pd.Timestamp(live_date).date()),
           "n_stocks": int(p.loc[p["is_live"], "id"].nunique())}
    if len(dates) < 150:
        out["status"] = "insufficient history"
        return out
    test_years = [y for y in years if y >= years[0] + 3][-3:]
    for hz in SHORT_HORIZONS:
        tcol = f"fwd_{hz}d"
        q = p.copy()
        q["y"] = q[tcol] - q.groupby("date")[tcol].transform("mean")
        lo, hi = q["y"].quantile([0.005, 0.995])
        q["y"] = q["y"].clip(lo, hi)
        lags = max(0, int(np.ceil(hz / 5)) - 1)
        purge = pd.Timedelta(days=int(np.ceil(hz / 5)) * 7 + 7)
        oos = []
        for Y in test_years:
            start = pd.Timestamp(year=Y, month=1, day=1)
            train = q[(q["date"] < start - purge) & q["y"].notna() & ~q["is_live"]]
            test = q[(q["date"] >= start) & (q["date"] <= pd.Timestamp(year=Y, month=12, day=31)) & ~q["is_live"]]
            if train["date"].nunique() < 100 or test.empty:
                continue
            feats, _ = select_signals(train, SHORT_FEATURES, "y", lags, min_dates=100)
            preds = _fit_predict(train, test, feats, "y", lags)
            t = test[["id", "date", "y", tcol, "cost"]].copy()
            for k, v in preds.items():
                t[k] = v
            oos.append(t)
        res: dict = {"days": hz}
        if oos:
            o = pd.concat(oos, ignore_index=True).dropna(subset=["y"])
            mse = {k: float(np.nanmean((o["y"] - o[k]) ** 2)) for k in MODELS}
            w = C.bates_granger_weights(mse)
            o["combo"] = sum(w[k] * o[k] for k in w)
            ic = C.ic_series(o, "combo", "y")
            slope, cal = _calibration_slope(o, "combo")
            made = o[(o["combo"] != 0) & (o["y"] != 0)]  # only score real predictions (0 = model had no view)
            hit = float(np.mean(np.sign(made["combo"]) == np.sign(made["y"]))) if len(made) else None
            res.update({"test_years": f"{min(test_years)}-{max(test_years)}", "n_predictions": int(len(o)),
                        "ic": C.ic_summary(ic, lags), "r2_oos": E.r2_oos(o["y"], o["combo"], np.zeros(len(o))),
                        "diebold_mariano": E.diebold_mariano(o["y"] - o["combo"], o["y"], h=max(1, lags + 1)),
                        "calibration_slope": slope, "calibration": cal, "direction_hit_rate": hit,
                        "bates_granger_weights": w, "model_mse": mse})
            if hz <= 5:  # weekly rebalanced top-minus-bottom decile, before and after trading costs
                res.update(decile_tables(o, tcol))
        else:
            res.update({"calibration_slope": 0.0, "bates_granger_weights": {}})
        # live model on all labelled weeks
        train = q[q["y"].notna() & ~q["is_live"]]
        feats, table = select_signals(train, SHORT_FEATURES, "y", lags, min_dates=100)
        live = q[q["is_live"]]
        preds = _fit_predict(train, live, feats, "y", lags)
        w = res.get("bates_granger_weights") or {k: 1 / len(MODELS) for k in MODELS}
        alpha = sum(w.get(k, 0) * preds[k] for k in MODELS) if feats else np.zeros(len(live))
        res["selected"] = feats
        res["ic_table"] = {k: {"mean_ic": v.get("mean_ic"), "t_nw": v.get("t_nw")} for k, v in table.items()}
        res["live"] = {i: float(a) for i, a in zip(live["id"], np.asarray(alpha, float)) if np.isfinite(a)}
        # today's value of each selected signal, as a rank (-0.5 ... +0.5) and as measured, so the Quick score
        # (Eq 90) can say which signals moved a security; run.py takes these out before the model is shared
        if feats:
            zs = live[["z_" + f for f in feats]].to_numpy(float)
            raw = live[feats].to_numpy(float)
            res["live_z"] = {i: [round(float(v), 4) if np.isfinite(v) else None for v in row] for i, row in zip(live["id"], zs)}
            res["live_raw"] = {i: [float(v) if np.isfinite(v) else None for v in row] for i, row in zip(live["id"], raw)}
            res["signs"] = {f: float(np.sign((table.get(f) or {}).get("mean_ic") or 0.0)) for f in feats}
        out["horizons"][str(hz)] = res
        log.info("%s %sd model: selected=%s", market, hz, feats)
    return out
