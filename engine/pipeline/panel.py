"""Monthly point-in-time feature panel (one row per stock per month-end).

Every feature at month t uses only information public at t: prices up to t, and financial statements
whose `available` date (filing / release date) is on or before t. Targets are the next 12 months'
total return (and next month's, for the long-short evaluation).
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from ..equations import events as EV
from ..equations import quality as Q
from ..equations import text_signals
from ..equations import valuation as V

log = logging.getLogger(__name__)

FEATURES = ["mom_12_1", "rev_1m", "vol_yz_3m", "ivol_3m", "beta_1y", "amihud_3m", "log_mcap", "bm", "ep",
            "fv_gap", "icc_spread", "gp_a", "accruals", "fscore", "zscore", "mscore", "roe", "asset_growth", "sue",
            "tone", "similarity", "insider_npr", "short_ratio", "rev_growth", "earn_growth", "margin_chg",
            "net_issuance", "tone_chg"]
FEATURE_LABELS = {
    "mom_12_1": "12-1 month momentum (Eq 18)", "rev_1m": "1-month reversal (Eq 35)",
    "vol_yz_3m": "Yang-Zhang volatility, 3m (Eq 47)", "ivol_3m": "Idiosyncratic volatility (Eq 36)",
    "beta_1y": "Market beta (Eq 15)", "amihud_3m": "Amihud illiquidity (Eq 34)", "log_mcap": "Size (log market cap)",
    "bm": "Book-to-market", "ep": "Earnings yield", "fv_gap": "Fair value gap ln(FV/P) (Eq 8, 37)",
    "icc_spread": "Implied cost of capital - risk-free (Eq 39)", "gp_a": "Gross profitability (Eq 43)",
    "accruals": "Accruals (Eq 42)", "fscore": "Piotroski F-score (Eq 11)", "zscore": "Altman Z'' (Eq 12)",
    "mscore": "Beneish M-score (Eq 13)", "roe": "Return on equity (Eq 9)", "asset_growth": "Asset growth (CMA)",
    "sue": "Standardised unexpected earnings (Eq 14)", "tone": "Report tone (Eq 49)",
    "similarity": "Report similarity (Eq 50)", "insider_npr": "Insider net purchases (Eq 51)",
    "short_ratio": "Short-selling pressure (Eq 52)", "rev_growth": "Revenue growth vs last year (Eq 76)",
    "earn_growth": "Earnings growth vs last year (Eq 76)", "margin_chg": "Margin change vs last year (Eq 76)",
    "net_issuance": "Net share issuance (Eq 75)", "tone_chg": "Change in report tone (Eq 49)",
}
# Survivorship bias guard. The panel is today's listed companies followed back in time, so companies that shrank,
# were taken over or went bust are missing. Signals that mostly measure "was small / thinly traded / in trouble
# back then" then look predictive only because the survivors are, by construction, the ones that later did well.
# 1) size and illiquidity are switched off; 2) every other signal may only be used in the direction published
# research found (an economic prior fixed in advance), so a survivor artefact pointing the other way can't sneak in.
SURVIVORSHIP_EXCLUDED = {"log_mcap", "amihud_3m", "amihud_1m"}
EXPECTED_SIGN = {
    # +1: higher value -> higher later returns; -1: lower later returns; 0: no settled direction (either allowed)
    "mom_12_1": 1, "rev_1m": 1, "vol_yz_3m": -1, "ivol_3m": -1, "beta_1y": -1, "bm": 1, "ep": 1, "fv_gap": 1,
    "icc_spread": 1, "gp_a": 1, "accruals": -1, "fscore": 1, "zscore": 1, "mscore": -1, "roe": 1, "asset_growth": -1,
    "sue": 1, "tone": 1, "similarity": 1, "insider_npr": 1, "short_ratio": -1, "rev_growth": 1, "earn_growth": 1,
    "margin_chg": 1, "net_issuance": -1, "tone_chg": 1,
    "rev_1d": 1, "rev_1w": 1, "high_52w": 1, "max_1m": -1, "vol_1m": -1, "ivol_1m": -1, "abn_volume": 1,
    "sue_recent": 1, "overnight_1m": 0, "intraday_1m": 0, "seasonal": 1, "results_soon": 1, "sector_mom_1m": 1,
    "ind_rev_1w": 1,
}
PANEL_ERP = 0.05      # equity premium used only to build the historical fair-value feature
PANEL_ROE_STAR = 0.10  # long-run ROE the fade model reverts to in the panel


def _dates(values) -> pd.Series:
    """Dates as datetime64[ns]. An impossible date (a typo such as year 0025 in a filing) becomes missing instead of
    stopping the whole stock's panel."""
    d = pd.to_datetime(values if isinstance(values, pd.Series) else pd.Series(values), errors="coerce", format="mixed")
    return d.where((d >= pd.Timestamp("1900-01-01")) & (d <= pd.Timestamp("2100-12-31"))).astype("datetime64[ns]")


def _asof(left: pd.DataFrame, right: pd.DataFrame, on_right: str, cols: list[str], tol_days: int | None = None) -> pd.DataFrame:
    """Attach the latest `cols` whose `on_right` date is on/before each row's date (point-in-time)."""
    r = right.copy()
    r[on_right] = _dates(r[on_right])
    r = r.dropna(subset=[on_right])
    r = r.sort_values(on_right)[[on_right] + cols].rename(columns={on_right: "_k"})
    l = left.sort_values("date").drop(columns=[c for c in cols if c in left.columns])
    kw = {"tolerance": pd.Timedelta(days=tol_days)} if tol_days else {}
    return pd.merge_asof(l, r, left_on="date", right_on="_k", direction="backward", **kw).drop(columns=["_k"])


def report_features(bundle: dict, frame: pd.DataFrame) -> pd.DataFrame:
    """Eq 75-76 (growth, margin change, net issuance) and the change in report tone, point-in-time."""
    cols = ["rev_growth", "earn_growth", "margin_chg", "net_issuance"]
    g = EV.growth_table(bundle.get("fund"))
    if len(g):
        frame = _asof(frame, g, "available", cols, tol_days=550)
    else:
        for c in cols:
            frame[c] = np.nan
    tx = pd.DataFrame(bundle.get("texts", []))
    if len(tx) and "tone" in tx:
        tx["date"] = _dates(tx["date"])
        tx = tx.dropna(subset=["date"]).sort_values("date")
        tx["tone_chg"] = tx["tone"] - tx.groupby("kind")["tone"].shift(1)
        frame = _asof(frame, tx[["date", "tone_chg"]].rename(columns={"date": "tdate"}), "tdate", ["tone_chg"], tol_days=550)
    else:
        frame["tone_chg"] = np.nan
    return frame


def _month_ends(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    s = pd.Series(idx, index=idx)
    return pd.DatetimeIndex(s.groupby(idx.to_period("M")).max().values)


def _rolling_yz(o, h, lo, c, window: int) -> pd.Series:
    overnight = np.log(o / c.shift(1))
    oc = np.log(c / o)
    rs = np.log(h / c) * np.log(h / o) + np.log(lo / c) * np.log(lo / o)
    k = 0.34 / (1.34 + (window + 1) / (window - 1))
    var = overnight.rolling(window).var() + k * oc.rolling(window).var() + (1 - k) * rs.rolling(window).mean()
    return np.sqrt(var.clip(lower=0) * 252)


def fy_metrics(fund: pd.DataFrame) -> pd.DataFrame:
    """Per fiscal year: ratios that need the current and previous year (reporting currency)."""
    fy = fund[fund["ptype"] == "FY"].sort_values("period_end").drop_duplicates("period_end", keep="last")
    if fy.empty:
        return pd.DataFrame()
    recs = fy.to_dict("records")
    rows = []
    for i, cur in enumerate(recs):
        prev = recs[i - 1] if i > 0 else {}
        eq, eq_p = cur.get("equity", np.nan), prev.get("equity", np.nan)
        avg_eq = np.nanmean([eq, eq_p]) if np.isfinite(eq) else np.nan
        ni = cur.get("net_income", np.nan)
        ta, ta_p = cur.get("total_assets", np.nan), prev.get("total_assets", np.nan)
        divs = cur.get("dividends_paid", np.nan)
        rows.append({
            "period_end": cur["period_end"], "available": cur["available"], "currency": cur.get("currency"),
            "roe": ni / avg_eq if np.isfinite(ni) and np.isfinite(avg_eq) and avg_eq > 0 else np.nan,
            "gp_a": Q.gross_profitability(cur.get("revenue", np.nan), cur.get("cogs", np.nan),
                                          cur.get("gross_profit", np.nan), ta),
            "accruals": Q.sloan_accruals(ni, cur.get("cfo", np.nan), ta, ta_p),
            "fscore": Q.piotroski_f(cur, prev, recs[i - 2] if i > 1 else None)["score_9"] if prev else np.nan,
            "zscore": Q.altman_z(cur, np.nan, manufacturer=False)["z"],
            "mscore": Q.beneish_m(cur, prev)["m"] if prev else np.nan,
            "asset_growth": ta / ta_p - 1 if np.isfinite(ta) and np.isfinite(ta_p) and ta_p > 0 else np.nan,
            "payout": np.clip(divs / ni, 0, 1) if np.isfinite(divs) and np.isfinite(ni) and ni > 0 else 0.0,
            "equity": eq, "net_income": ni, "shares_fy": cur.get("shares_outstanding", np.nan),
        })
    return pd.DataFrame(rows)


def interim_eps(fund: pd.DataFrame) -> pd.DataFrame:
    it = fund[fund["ptype"] == "I"].sort_values("period_end").drop_duplicates("period_end", keep="last")
    if it.empty:
        return pd.DataFrame()
    eps = it["eps_diluted"].fillna(it["eps_basic"])
    eps = eps.fillna(it["net_income"] / it["shares_outstanding"])
    return pd.DataFrame({"period_end": it["period_end"], "available": it["available"], "eps": eps,
                         "months": it["months"]}).dropna(subset=["eps"])


def stock_panel(bundle: dict, index_ret: pd.Series, rf_month: pd.Series, fx_series: pd.Series | None,
                insider: pd.DataFrame | None, short: pd.Series | None) -> pd.DataFrame:
    px = bundle["prices"]
    meta = bundle["meta"]
    f = (px["adjclose"] / px["close"]).replace([np.inf, -np.inf], np.nan).ffill().fillna(1.0)
    o, h, lo, c = px["open"] * f, px["high"] * f, px["low"] * f, px["close"] * f
    adj = px["adjclose"]
    r = np.log(adj / adj.shift(1))
    mkt = index_ret.reindex(r.index)
    daily = pd.DataFrame(index=px.index)
    daily["mom_12_1"] = adj.shift(21) / adj.shift(252) - 1
    daily["rev_1m"] = -(adj / adj.shift(21) - 1)
    daily["vol_yz_3m"] = _rolling_yz(o, h, lo, c, 63)
    cov = r.rolling(252, min_periods=150).cov(mkt)
    daily["beta_1y"] = cov / mkt.rolling(252, min_periods=150).var()
    b63 = r.rolling(63, min_periods=40).cov(mkt) / mkt.rolling(63, min_periods=40).var()
    resid_var = r.rolling(63, min_periods=40).var() - b63**2 * mkt.rolling(63, min_periods=40).var()
    daily["ivol_3m"] = np.sqrt(resid_var.clip(lower=0) * 252)
    dv = px["close"] * px["volume"]
    daily["amihud_3m"] = (r.abs() / dv.where(dv > 0)).rolling(63, min_periods=40).mean() * 1e6
    daily["adv_value_20d"] = dv.rolling(20, min_periods=10).mean()
    daily["adv_shares_20d"] = px["volume"].rolling(20, min_periods=10).mean()
    daily["close"] = px["close"]
    daily["adj"] = adj
    me = _month_ends(px.index)
    m = daily.loc[me].copy()
    m.index.name = "date"
    m["fwd_12m"] = np.log(m["adj"].shift(-12) / m["adj"])
    m["fwd_1m"] = np.log(m["adj"].shift(-1) / m["adj"])
    m = m.reset_index()
    m["date"] = (m["date"] + pd.offsets.MonthEnd(0)).astype("datetime64[ns]")
    fund = bundle.get("fund", pd.DataFrame())
    if len(fund):
        fund = fund.copy()
        for col in ("available", "period_end"):
            d = pd.to_datetime(fund[col], errors="coerce")
            fund[col] = d.where(d.between("1990-01-01", "2100-01-01")).astype("datetime64[ns]")
        fund = fund.dropna(subset=["available", "period_end"])
    fym = fy_metrics(fund) if len(fund) else pd.DataFrame()
    if len(fym):
        fym = fym.sort_values("available")
        m = pd.merge_asof(m.sort_values("date"), fym.rename(columns={"available": "fy_available"}),
                          left_on="date", right_on="fy_available", direction="backward")
    else:
        for col in ["roe", "gp_a", "accruals", "fscore", "zscore", "mscore", "asset_growth", "payout", "equity",
                    "net_income", "shares_fy"]:
            m[col] = np.nan
    # shares outstanding: latest reported (any period type)
    if len(fund) and fund["shares_outstanding"].notna().any():
        sh = fund[["available", "shares_outstanding"]].dropna().sort_values("available")
        m = pd.merge_asof(m.sort_values("date"), sh.rename(columns={"shares_outstanding": "shares"}),
                          left_on="date", right_on="available", direction="backward").drop(columns=["available"])
    else:
        m["shares"] = np.nan
    m["shares"] = m["shares"].fillna(m["shares_fy"])
    fx = fx_series.reindex(m["date"], method="ffill").values if fx_series is not None else 1.0
    m["fx"] = fx
    m["mcap"] = m["close"] * m["shares"]
    m["log_mcap"] = np.log(m["mcap"].where(m["mcap"] > 0))
    m["bm"] = m["equity"] * m["fx"] / m["mcap"]
    m["ep"] = m["net_income"] * m["fx"] / m["mcap"]
    m["rf"] = rf_month.reindex(m["date"], method="ffill").values
    # fair value (residual income with ROE fade) and implied cost of capital, per share in trading currency
    beta = m["beta_1y"].clip(0.3, 2.0).fillna(1.0)
    re = (m["rf"].fillna(0.03) + beta * PANEL_ERP).clip(0.05, 0.20)
    bvps = m["equity"] * m["fx"] / m["shares"]
    roe0 = m["roe"].clip(-0.5, 0.6)
    fv = V.residual_income_value_vec(bvps.values, roe0.values, re.values, m["payout"].fillna(0).values, PANEL_ROE_STAR)
    m["fv_ps"] = fv
    m["fv_gap"] = np.log(np.where((fv > 0) & (m["close"] > 0), fv / m["close"], np.nan))
    icc = V.implied_cost_of_capital(m["close"].values, bvps.values, roe0.values, PANEL_ROE_STAR,
                                    m["payout"].fillna(0).values)
    m["icc_spread"] = icc - m["rf"].values
    # SUE (Eq 14) from interim EPS
    ie = interim_eps(fund) if len(fund) else pd.DataFrame()
    m["sue"] = np.nan
    if len(ie) >= 6:
        lag = 4 if (ie["months"].astype(str) == "3M").mean() > 0.5 else 2
        ie = ie.sort_values("period_end")
        vals = []
        for _, row in ie.iterrows():
            hist = ie[ie["period_end"] <= row["period_end"]]["eps"]
            vals.append(Q.sue(hist, lag, 2 * lag))
        ie["sue"] = vals
        ie = ie.dropna(subset=["sue"]).sort_values("available")
        if len(ie):
            m = pd.merge_asof(m.sort_values("date"), ie[["available", "sue"]].rename(columns={"sue": "sue_x"}),
                              left_on="date", right_on="available", direction="backward").drop(columns=["available"])
            m["sue"] = m.pop("sue_x")
    # text (Eq 49, 50)
    tx = pd.DataFrame(bundle.get("texts", []))
    if len(tx):
        tx["date"] = _dates(tx["date"])
        tx = tx.dropna(subset=["date"]).sort_values("date")[["date", "tone", "similarity"]].rename(columns={"date": "tdate"})
        m = pd.merge_asof(m.sort_values("date"), tx, left_on="date", right_on="tdate", direction="backward",
                          tolerance=pd.Timedelta(days=550)).drop(columns=["tdate"])
    else:
        m["tone"] = np.nan
        m["similarity"] = np.nan
    # insiders (Eq 51): 6-month net purchase ratio
    m["insider_npr"] = np.nan
    if insider is not None and len(insider):
        ins = insider.assign(month=_dates(insider["month"])).dropna(subset=["month"]).set_index("month").sort_index()
        b6 = ins["buy_shares"].rolling("183D").sum()
        s6 = ins["sell_shares"].rolling("183D").sum()
        npr = ((b6 - s6) / (b6 + s6)).replace([np.inf, -np.inf], np.nan)
        m["insider_npr"] = npr.reindex(m["date"], method="ffill", tolerance=pd.Timedelta(days=40)).values
    # short selling (Eq 52)
    m["short_ratio"] = short.reindex(m["date"], method="ffill", tolerance=pd.Timedelta(days=21)).values \
        if short is not None and len(short) else np.nan
    m = report_features(bundle, m)
    m["id"] = meta["id"]
    m["market"] = meta["market"]
    keep = ["id", "market", "date", "close", "mcap", "rf", "fv_ps", "adv_value_20d", "adv_shares_20d", "fwd_12m",
            "fwd_1m"] + FEATURES
    return m[keep].sort_values("date").reset_index(drop=True)


def hk_short_series(code: int, positions: pd.DataFrame, adv_shares: pd.Series | None) -> pd.Series | None:
    """Days to cover = SFC aggregated short position / 20-day average daily volume (Eq 52)."""
    if positions is None or positions.empty:
        return None
    p = positions[positions["code"] == code].set_index("date")["short_shares"].sort_index()
    if p.empty or adv_shares is None:
        return None
    adv = adv_shares.reindex(p.index, method="ffill")
    return pd.Series([text_signals.days_to_cover(a, b) for a, b in zip(p.values, adv.values)], index=p.index)


# ====================================================================== short horizons
SHORT_FEATURES = ["rev_1d", "rev_1w", "rev_1m", "mom_12_1", "high_52w", "max_1m", "vol_1m", "ivol_1m",
                  "amihud_1m", "abn_volume", "sue_recent", "overnight_1m", "intraday_1m", "seasonal", "rev_growth",
                  "earn_growth", "margin_chg", "net_issuance", "tone_chg", "results_soon", "sector_mom_1m",
                  "ind_rev_1w"]
SHORT_LABELS = {
    "rev_1d": "Yesterday's move, reversed (Eq 35)", "rev_1w": "Last week's move, reversed (Eq 35)",
    "rev_1m": "Last month's move, reversed (Eq 35)", "mom_12_1": "12-1 month momentum (Eq 18)",
    "high_52w": "Distance from 52-week high (Eq 65)", "max_1m": "Largest daily jump last month (Eq 64)",
    "vol_1m": "1-month volatility (Eq 47)", "ivol_1m": "1-month idiosyncratic volatility (Eq 36)",
    "amihud_1m": "Illiquidity (Eq 34)", "abn_volume": "Unusual trading volume",
    "sue_recent": "Recent earnings surprise (Eq 14)", "overnight_1m": "Overnight returns, last month (Eq 72)",
    "intraday_1m": "Daytime returns, last month (Eq 72)", "seasonal": "Same-calendar-month history (Eq 74)",
    "rev_growth": "Revenue growth vs last year (Eq 76)", "earn_growth": "Earnings growth vs last year (Eq 76)",
    "margin_chg": "Margin change vs last year (Eq 76)", "net_issuance": "Net share issuance (Eq 75)",
    "tone_chg": "Change in report tone (Eq 49)", "results_soon": "Results due within 2 weeks (Eq 77)",
    "sector_mom_1m": "Sector's return last month (Eq 73)", "ind_rev_1w": "Last week's move vs its sector, reversed (Eq 73)",
}
SHORT_HORIZONS = (1, 3, 5, 21)


def short_panel(bundle: dict, index_ret: pd.Series, years: int = 10, daily: bool = False) -> pd.DataFrame:
    """Weekly rows (last trading day of each week) plus one live row at the latest date.
    Targets: log return over the next 1, 3, 5 and 21 trading days.
    daily=True keeps every trading day (used by the Quick trades backtest, which ranks stocks every day the way
    the nightly run does, with models trained on the weekly rows)."""
    px = bundle["prices"]
    meta = bundle["meta"]
    f = (px["adjclose"] / px["close"]).replace([np.inf, -np.inf], np.nan).ffill().fillna(1.0)
    o, h, lo, c = px["open"] * f, px["high"] * f, px["low"] * f, px["close"] * f
    la = np.log(px["adjclose"])
    r = la.diff()
    mkt = index_ret.reindex(r.index)
    d = pd.DataFrame(index=px.index)
    d["rev_1d"] = -r
    d["rev_1w"] = -(la - la.shift(5))
    d["rev_1m"] = -(la - la.shift(21))
    d["mom_12_1"] = px["adjclose"].shift(21) / px["adjclose"].shift(252) - 1
    d["high_52w"] = c / c.rolling(252, min_periods=200).max()
    d["max_1m"] = r.rolling(21).max()
    d["vol_1m"] = _rolling_yz(o, h, lo, c, 21)
    b21 = r.rolling(21, min_periods=15).cov(mkt) / mkt.rolling(21, min_periods=15).var()
    rv = r.rolling(21, min_periods=15).var() - b21**2 * mkt.rolling(21, min_periods=15).var()
    d["ivol_1m"] = np.sqrt(rv.clip(lower=0) * 252)
    dv = px["close"] * px["volume"]
    d["amihud_1m"] = (r.abs() / dv.where(dv > 0)).rolling(21, min_periods=15).mean() * 1e6
    vol = px["volume"].where(px["volume"] > 0)
    d["abn_volume"] = np.log(vol.rolling(5, min_periods=3).mean() / vol.rolling(63, min_periods=40).mean())
    # Eq 72: overnight (close -> next open) vs daytime (open -> close) returns over the last month
    d["overnight_1m"] = np.log(o / c.shift(1)).rolling(21, min_periods=15).sum()
    d["intraday_1m"] = np.log(c / o).rolling(21, min_periods=15).sum()
    d["ret_1w"] = la - la.shift(5)
    d["ret_1m"] = la - la.shift(21)
    for hz in SHORT_HORIZONS:
        d[f"fwd_{hz}d"] = la.shift(-hz) - la
    d["sue_recent"] = np.nan
    fund = bundle.get("fund", pd.DataFrame())
    ie = interim_eps(fund) if len(fund) else pd.DataFrame()
    if len(ie) >= 6:
        lag = 4 if (ie["months"].astype(str) == "3M").mean() > 0.5 else 2
        ie = ie.sort_values("period_end").copy()
        ie["sue"] = [Q.sue(ie[ie["period_end"] <= pe]["eps"], lag, 2 * lag) for pe in ie["period_end"]]
        ie["available"] = _dates(ie["available"])
        ie = ie.dropna(subset=["sue", "available"]).sort_values("available")
        if len(ie):
            idx = pd.DataFrame({"date": d.index.astype("datetime64[ns]")})
            m = pd.merge_asof(idx, ie[["available", "sue"]], left_on="date", right_on="available", direction="backward")
            age = (m["date"] - m["available"]).dt.days
            d["sue_recent"] = (m["sue"] * np.exp(-age / 60.0)).values  # post-announcement drift fades over ~2 months
    start = d.index.max() - pd.DateOffset(years=years)
    d = d[d.index >= start]
    wk = d if daily else d.groupby(d.index.to_period("W-FRI")).tail(1)
    live = d.iloc[[-1]]
    out = pd.concat([wk[wk.index != live.index[0]], live])
    out = out.reset_index().rename(columns={out.index.name or "index": "date"})
    out["date"] = pd.to_datetime(out["date"]).astype("datetime64[ns]")
    # Eq 74: average return of the coming calendar month in previous years (needs >= 3 years)
    mret = px["adjclose"].resample("ME").last().pct_change().dropna()
    mdf = pd.DataFrame({"y": mret.index.year, "m": mret.index.month, "r": mret.values})
    seas, memo = [], {}
    for t in out["date"]:
        key = ((t + pd.Timedelta(days=15)).month, t.year)
        if key not in memo:
            h = mdf[(mdf["m"] == key[0]) & (mdf["y"] < key[1])]
            memo[key] = h["r"].mean() if len(h) >= 3 else np.nan
        seas.append(memo[key])
    out["seasonal"] = seas
    # Eq 77: a results announcement is expected within the next 2 weeks (calendar from past announcements)
    ev = EV.trusted_dates(bundle.get("events"))
    evd = [pd.Timestamp(x) for x in ev]
    out["results_soon"] = [
        (lambda dd: float(0 <= dd <= 14) if np.isfinite(dd) else np.nan)(EV.days_to_next_results([e for e in evd if e < t], t))
        for t in out["date"]]
    out = report_features(bundle, out)
    out["is_live"] = False
    out.loc[out.index[-1], "is_live"] = True
    out["id"] = meta["id"]
    out["market"] = meta["market"]
    out["sector"] = meta.get("sector") or "Mixed / unclear"
    own = [f for f in SHORT_FEATURES if f not in ("sector_mom_1m", "ind_rev_1w")]
    return out[["id", "market", "sector", "date", "is_live", "ret_1w", "ret_1m"] + own + [f"fwd_{hz}d" for hz in SHORT_HORIZONS]]
