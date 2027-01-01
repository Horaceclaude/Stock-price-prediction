"""Full analysis of one stock or ETF: every equation that has data, combined into short-term and 1-year forecasts.

ETFs are funds that hold many securities: they have no company financial statements, so the report-based
equations are marked "not applicable" and the analysis uses prices, risk models and the market model."""
from __future__ import annotations

import logging
import math
import re
import traceback
import zlib

import numpy as np
import pandas as pd

from .. import config
from ..data.prices import SOURCE, close_before, trading_days
from ..equations import combine as C
from ..equations import factors as FA
from ..equations import quality as Q
from ..equations import returns as R
from ..equations import simulation as S
from ..equations import timeseries as TS
from ..equations import valuation as V
from ..equations import volatility as VOL
from ..equations import events as EV
from ..equations import microstructure as MS
from ..equations import stress as STRESS
from . import facts as FACTS
from . import financials as FIN
from . import score as SC
from .panel import interim_eps
from .shortterm import margin_call_level, short_term, sim_garch

log = logging.getLogger(__name__)
FIN_WORDS = ("BANK", "INSUR", "REINSUR", "ASSURANCE", "SECURITIES", "FINANCIAL", "CAPITAL", "CREDIT", "BROKER", "PICC")
# whole words only: "CHINA LIFE", "GF SEC", but not "LIFETECH"; "RE" only as the last word ("CHINA RE", a reinsurer)
FIN_WORD_RE = re.compile(r"\b(LIFE|SEC)\b|\bRE$")
TAU = 0.05            # Black-Litterman uncertainty of the prior mean (as a share of return variance)
ARIMA_SLOPE = 0.05    # time-series return forecasts barely beat the mean (Goyal & Welch 2008): small fixed weight
def trend_signals(px: pd.DataFrame) -> dict:
    """The trend checks traders quote: price vs its 50- and 200-day moving averages (on dividend-adjusted prices) and
    vs its 52-week high. A moving average needs a full window of trading days."""
    adj = px["adjclose"].dropna()
    close = px["close"].dropna()
    out = {}
    for n in (50, 200):
        if len(adj) >= n:
            ma = float(adj.iloc[-n:].mean())
            out[f"vs_ma{n}"] = _f(float(adj.iloc[-1]) / ma - 1) if ma > 0 else None
    if len(close) >= 200:
        hi = float(px["high"].iloc[-252:].max()) if "high" in px else float(close.iloc[-252:].max())
        hi = max(hi, float(close.iloc[-252:].max()))
        out["vs_high_52w"] = _f(float(close.iloc[-1]) / hi - 1) if hi > 0 else None
    if "vs_ma50" in out and "vs_ma200" in out and out["vs_ma50"] is not None and out["vs_ma200"] is not None:
        out["ma50_above_ma200"] = bool(float(adj.iloc[-50:].mean()) > float(adj.iloc[-200:].mean()))
    return out


def parent_share(recs: list[dict]) -> float:
    """Share of the group's profit after tax that belongs to the company's own shareholders; the rest belongs to the
    minority shareholders of its subsidiaries (holding companies such as First Pacific own about half of their main
    businesses). Median of the last 3 years of net profit ÷ (profit before tax − tax), between 0.2 and 1; taken as 1
    unless clearly below 0.9, since one-off items also move the ratio a little. It needs at least two years that agree
    within 35%: a year in which tax or one-offs swallowed the profit (Ericsson 2024) says nothing about minorities."""
    vals = []
    for x in recs[-3:]:
        pt, tx, ni = x.get("pretax_income", np.nan), x.get("income_tax", np.nan), x.get("net_income", np.nan)
        if all(v is not None and np.isfinite(v) for v in (pt, tx, ni)) and pt - tx > 0 and ni > 0:
            vals.append(ni / (pt - tx))
    if len(vals) < 2 or max(vals) > 1.35 * min(vals):
        return 1.0
    sh = float(np.median(vals))
    return float(np.clip(sh, 0.2, 1.0)) if sh < 0.9 else 1.0


def growth_reference(r: dict):
    """The recent growth a price's assumption is compared with: yearly sales growth over the years on file, else
    the latest sales growth vs a year earlier."""
    fin = r.get("financials") or {}
    for g in (fin.get("revenue_cagr"), (fin.get("latest_change") or {}).get("rev_growth")):
        if g is not None and np.isfinite(g):
            return float(g)
    return None


def implied_growth_vs_market(results: list[dict], market: str) -> dict:
    """For each value method, the typical stock's gap between the growth its price assumes (reverse DCF) and its
    recent sales growth, written into every stock's DCF details. At today's rates the formulas make most prices look
    demanding, so a stock is judged against that typical gap, as its value is judged against the typical value gap."""
    out = {}
    for key, tag in (("fair_value", "cautious"), ("fair_value_growth", "growth")):
        rows = []
        for r in results:
            if r.get("market") != market:
                continue
            d = ((r.get(key) or {}).get("details") or {}).get("dcf") or {}
            g, ref = d.get("implied_growth"), growth_reference(r)
            own = key == "fair_value" or d.get("years_held") == 5      # the growth method's own reverse DCF
            if own and d.get("implied_growth_bound") is None and g is not None and ref is not None:
                rows.append((d, g - ref))
        med = float(np.median([x for _, x in rows])) if len(rows) >= 10 else None
        out[tag] = med
        if med is not None:
            for d, _ in rows:
                d["implied_excess_market_median"] = med
    return out


MIN_EQUITY_PREMIUM = 0.03  # floor on (cost of equity - risk-free): very low betas must not imply near-riskless equity
MIN_DCF_SPREAD = 0.03      # terminal growth is kept at least 3 points below the discount rate
RONIC_PERSIST, RONIC_CAP = 0.5, 0.30            # share of today's return-on-capital edge kept in the long run (cautious)
RONIC_PERSIST_GROWTH, RONIC_CAP_GROWTH = 0.75, 0.40   # growth-friendly
MIN_WACC_SPREAD = 0.02     # floor on (discount rate - risk-free): cheap debt must not price a company below government bonds
ETF_NA = "not applicable to an ETF: a fund holding many securities has no company financial statements of its own"
REPORT_EQS = (4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 37, 38, 39, 42, 43, 83, 88)
VOL_TEST_DAYS = 500        # Eq 78: days held back to test the volatility models out of sample


def _f(x):
    """JSON-safe float."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


class Ledger:
    """Records, for every equation, its value for this stock and whether it was used."""

    def __init__(self):
        self.items: dict[str, dict] = {}

    def put(self, n: int, value=None, status: str = "used", note: str | None = None, **detail):
        d = {"status": status}
        if value is not None:
            d["value"] = _f(value) if not isinstance(value, (str, bool)) else value
        if note:
            d["note"] = note
        clean = {}
        for k, v in detail.items():
            if isinstance(v, (int, float, np.floating, np.integer)):
                clean[k] = _f(v)
            elif isinstance(v, (str, bool)) or v is None:
                clean[k] = v
            elif isinstance(v, dict):
                clean[k] = {kk: (_f(vv) if isinstance(vv, (int, float, np.floating, np.integer)) else vv) for kk, vv in v.items()}
            elif isinstance(v, (list, tuple)):
                clean[k] = [(_f(x) if isinstance(x, (int, float, np.floating)) else x) for x in v]
        if clean:
            d["detail"] = clean
        self.items[str(n)] = d

    def na(self, n: int, why: str):
        self.items[str(n)] = {"status": "not available", "note": why}


def is_financial(meta: dict, cur: dict) -> bool:
    sic = meta.get("sic")
    try:
        if sic and 6000 <= int(sic) <= 6799:
            return True
    except (TypeError, ValueError):
        pass
    name = str(meta.get("name", "")).upper()
    if any(w in name for w in FIN_WORDS) or FIN_WORD_RE.search(name):
        return True
    ta, tl = cur.get("total_assets", np.nan), cur.get("total_liabilities", np.nan)
    lev = tl / ta if np.isfinite(ta) and np.isfinite(tl) and ta > 0 else np.nan
    # Hong Kong brokers and insurers (short names like "CICC", "HTSC"): a finance-sector label, which on its own is
    # unreliable, together with the balance sheet of a lender (liabilities at least 80% of assets, equity positive)
    if str(meta.get("sector") or "").startswith("Financ") and np.isfinite(lev) and 0.80 <= lev < 1.0:
        return True
    return bool(np.isfinite(lev) and lev > 0.85 and not np.isfinite(cur.get("current_assets", np.nan)))


def accounts_decide_sector(meta: dict, cur: dict) -> None:
    """A Hong Kong bank or insurer whose announcement speaks mostly of something else (Ping An: hospitals and health care) or of too many
    things: its name or its balance sheet settles it. Property companies keep their label, since many of them owe as much as a lender."""
    if meta.get("sector") not in ("Financials", "Real Estate") and is_financial(meta, cur):
        meta["sector"], meta["sector_source"] = "Financials", "its accounts are those of a bank or insurer"


# US industry codes of rental and leasing businesses (6xxx lenders already count as financial)
LESSOR_SIC = {7359, 7377, 7352}   # equipment, computer and medical-equipment rental and leasing


def is_lessor(meta: dict, cur: dict, report_info: dict | None = None) -> bool:
    """A leasing or financing business (ships, aircraft, equipment): most of its assets are leased-out assets or lease
    receivables paid for with borrowed money. The Altman Z-score and the Beneish M-score were built on manufacturers
    and misread such balance sheets, so they are not used for these companies. US: the industry code. Hong Kong: the
    latest results announcement talks about lease receivables or its leasing business at least 10 times
    (hkex.leasing_mentions; lessees, such as airlines, don't), and liabilities are at least half of assets."""
    try:
        if meta.get("sic") and int(meta["sic"]) in LESSOR_SIC:
            return True
    except (TypeError, ValueError):
        pass
    n = (report_info or {}).get("leasing_mentions")
    ta, tl = cur.get("total_assets", np.nan), cur.get("total_liabilities", np.nan)
    lev = tl / ta if np.isfinite(ta) and np.isfinite(tl) and ta > 0 else np.nan
    return bool(n is not None and n >= 10 and np.isfinite(lev) and lev >= 0.5)


def peer_group(meta: dict, financial: bool) -> str:
    if meta.get("is_reit"):
        return "REIT"
    sic = meta.get("sic")
    try:
        if sic:
            return f"SIC{int(sic) // 100:02d}"
    except (TypeError, ValueError):
        pass
    return "financial" if financial else "non-financial"


def drop_outlier_models(vals: dict) -> tuple[dict, list]:
    """Triangulation, as in a bank's valuation "football field": with three or more value models, one that is more than
    3 times above or below the middle of all of them is left out (it usually reflects a data problem or a one-off year).
    The middle of all models, not of the others: with three models one extreme value would drag the middle of the other
    two so far that a sound model looked like an outlier too, and nothing would be left out."""
    keys = [k for k, v in vals.items() if v is not None and np.isfinite(v) and v > 0]
    if len(keys) < 3:
        return vals, []
    mid = float(np.median([np.log(vals[k]) for k in keys]))
    out = [k for k in keys if abs(np.log(vals[k]) - mid) > np.log(3)]
    if len(out) >= len(keys) - 1:
        return vals, []          # no agreeing majority to compare with
    return {k: v for k, v in vals.items() if k not in out}, out


def warranted_pb(fit: dict, roe: float) -> float:
    """Eq 88 applied to one company: the price-to-book the fitted line gives for its ROE, used only inside the range of
    ROEs and price-to-books the line was fitted on (5th-95th percentile), never extended past it."""
    r_lo, r_hi = fit.get("roe_range") or (-0.1, 0.35)
    b_lo, b_hi = fit.get("pb_range") or (0.05, 10.0)
    return float(np.clip(math.exp(fit["a"] + fit["b"] * float(np.clip(roe, r_lo, r_hi))), b_lo, b_hi))


def latest_fy(fund: pd.DataFrame) -> tuple[dict, dict, list[dict]]:
    fy = fund[fund["ptype"] == "FY"].sort_values("period_end").drop_duplicates("period_end", keep="last") if len(fund) else fund
    if len(fy) and {"revenue", "net_income"} <= set(fy.columns):
        # a year end with only balance-sheet figures (e.g. Ferguson's switch of financial year) is not "the latest year"
        fy = fy[fy["revenue"].notna() | fy["net_income"].notna()]
    recs = fy.to_dict("records") if len(fy) else []
    cur = recs[-1] if recs else {}
    prev = recs[-2] if len(recs) > 1 else {}
    return cur, prev, recs


def traded_days(px: pd.DataFrame) -> int | None:
    """On how many of the last 60 trading days the security changed hands: a price that nobody trades stands still, and the lists on the
    website say so (thin() in site/pagecore.js). None: the price source sends no volumes for it."""
    v = pd.to_numeric(px["volume"], errors="coerce") if "volume" in px else pd.Series(dtype=float)
    return int((v.iloc[-60:] > 0).sum()) if (v > 0).any() else None


def idle_days(px: pd.DataFrame) -> list | None:
    """[trading days without a trade up to now, the day of the last trade or None when it isn't known]: then today's closing price is an old price,
    and the lists say so (idle() in site/pagecore.js reads the same from the price file). A day with a price range had trades. None: traded on the newest day, or the volume isn't known."""
    v = pd.to_numeric(px["volume"], errors="coerce").tolist() if "volume" in px else []
    k, hi, lo = len(v), px["high"].tolist() if v else [], px["low"].tolist() if v else []
    while k > 0 and v[k - 1] == 0 and hi[k - 1] == lo[k - 1]:
        k -= 1
    return None if k == len(v) or not any(x > 0 for x in v) else [len(v) - k, str(px.index[k - 1])[:10] if k > 0 and v[k - 1] > 0 else None]


def analyze(bundle: dict, ctx: dict) -> dict:
    meta = bundle["meta"]
    px = bundle["prices"]
    L = Ledger()
    errors = []
    price = float(px["close"].iloc[-1])
    adj = px["adjclose"]
    r = R.log_returns(adj)
    rf = ctx["rf"]
    is_etf = bool(meta.get("is_etf"))
    lev = meta.get("leverage")
    lev = float(lev) if lev is not None and np.isfinite(lev) else None
    li = bool(meta.get("leveraged_inverse")) if is_etf else False
    etp, stamp = MS.cost_flags(meta)
    out = {"id": meta["id"], "symbol": meta["symbol"], "yahoo": meta.get("yahoo"), "name": meta.get("name"), "market": meta["market"],
           "currency": meta.get("price_currency") or meta.get("trading_currency"), "price": price,
           "price_date": str(px.index[-1].date()), "price_source": meta.get("price_source") or SOURCE, "prev_close": close_before(px, meta["market"]), "board_lot": int(meta.get("board_lot") or 1),
           "stale_days": int(meta.get("stale_days") or 0), "is_etf": is_etf,
           # the step its last 40 days' prices actually use (site/metrics.js shows prices to that many decimals)
           "price_step": MS.observed_step(px[["open", "high", "low", "close"]].iloc[-40:].to_numpy(float).ravel(),
                                          MS.tick_size(meta["market"], float(price), etp)),
           "traded_60": traded_days(px), "idle": idle_days(px)}
    if is_etf:
        out["etf"] = {"category": meta.get("etf_category"), "leverage": lev, "leveraged_inverse": li,
                      "covered_call": bool(meta.get("covered_call"))}

    def guard(fn, label):
        try:
            return fn()
        except Exception as exc:  # never let one model kill the stock's page
            errors.append(f"{label}: {exc}")
            log.debug("%s %s failed: %s", meta["id"], label, traceback.format_exc())
            return None

    pc = meta.get("price_cleaning") or {}
    if pc.get("spikes_removed") or pc.get("history_cut") or pc.get("last_print_dropped"):
        errors.append("price data cleaned: " + "; ".join(x for x in (
            f"{pc['spikes_removed']} one-day bad prints removed" if pc.get("spikes_removed") else "",
            f"history before {pc['history_cut']} not used (data break)" if pc.get("history_cut") else "",
            "the latest price looked wrong and was not used" if pc.get("last_print_dropped") else "") if x))
    big = int((r.iloc[-2520:].abs() > math.log(2)).sum())
    if big:
        errors.append(f"price history: {big} day(s) in the last 10 years where the price doubled or halved; for a fund this is "
                      "usually a data error such as an unadjusted split. Short-term ranges cap such shocks (Eq 82).")
    years_listed = len(r) / 252
    # ---------------- Eq 1-3, 18, 30, 34, 35: diagnostics and price signals
    L.put(1, r.iloc[-252:].mean() * 252, note="mean daily log return x 252 (last year)",
          vol_annual=r.iloc[-252:].std() * np.sqrt(252), n_days=len(r))
    adf = guard(lambda: R.adf_test(np.log(adj.iloc[-1260:])), "ADF") or {}
    L.put(2, adf.get("pvalue"), note="p-value; > 0.05 means the price behaves like a random walk, so returns are modeled",
          stat=adf.get("stat"), unit_root=adf.get("unit_root"))
    vrs = {q: R.variance_ratio(r.iloc[-1260:].values, q) for q in (5, 21, 63)}
    L.put(3, vrs[21]["vr"], note="VR(21): >1 trending, <1 mean-reverting", vr5=vrs[5]["vr"], vr63=vrs[63]["vr"],
          z21=vrs[21]["z"], p21=vrs[21]["pvalue"])
    mom = R.momentum_12_1(adj)
    L.put(18, mom, note="price 1 month ago / price 12 months ago - 1")
    L.put(35, R.short_term_reversal(adj), note="minus last month's return")
    dv = (px["close"] * px["volume"]).iloc[-63:]
    L.put(34, R.amihud_illiquidity(r.iloc[-63:].values, dv.iloc[-len(r.iloc[-63:]):].values),
          note="mean |return| / traded value x 1e6 (63 days)")
    monthly = adj.resample("ME").last().pipe(np.log).diff().dropna()
    ss = R.sharpe_sortino(monthly.iloc[-36:].values, np.log1p(rf) / 12, 12)
    L.put(30, ss["sharpe"], note="last 3 years, monthly", sortino=ss["sortino"],
          max_drawdown_3y=R.max_drawdown(adj.iloc[-756:].values))
    adv_value = float((px["close"] * px["volume"]).iloc[-20:].mean())

    # ---------------- Eq 15, 16, 17, 23, 36: risk and expected return
    idx = ctx["index_ret"]
    bb = FA.beta_blume(r.iloc[-504:], idx)
    beta_adj = bb["beta_adj"] if np.isfinite(bb.get("beta_adj", np.nan)) else 1.0
    L.put(15, bb.get("beta_raw"), note=f"vs {ctx['index_name']}, 2 years daily", beta_adjusted=beta_adj)
    kal = guard(lambda: TS.kalman_beta(r, idx), "Kalman") or {}
    if kal.get("ok"):
        L.put(23, kal["beta_now"], note="time-varying beta today", beta_1y_ago=kal.get("beta_1y_ago"))
    else:
        L.na(23, "not enough overlapping history")
    country = meta.get("country_of_risk") or ctx["home_country"]
    crp_adj = max(0.0, ctx["crp"].get(country, ctx["home_crp"]) - ctx["home_crp"])
    if is_etf:
        # a fund's beta is set by what it holds (a 3x fund has beta ~3, an inverse fund a negative beta), so the
        # raw beta is used without shrinking it toward 1, and without the stock floor on the premium
        beta_adj = bb["beta_raw"] if np.isfinite(bb.get("beta_raw", np.nan)) else 1.0
        crp_adj = 0.0
        re_capm = FA.capm(rf, beta_adj, ctx["erp"])
    else:
        re_capm = max(FA.capm(rf, beta_adj, ctx["erp"]) + crp_adj, rf + MIN_EQUITY_PREMIUM)
    # growth-friendly value method only: count half of a share's bumpiness above the market's when setting its
    # discount rate (two years that include a crash inflate it; analysts usually use longer, calmer measures)
    beta_g = beta_adj if beta_adj <= 1 else 1 + 0.5 * (beta_adj - 1)
    re_growth = re_capm if is_etf else max(FA.capm(rf, beta_g, ctx["erp"]) + crp_adj, rf + MIN_EQUITY_PREMIUM)
    L.put(16, re_capm, note="required return = rf + beta x ERP" + ("" if is_etf else " (+ country premium)"),
          rf=rf, erp=ctx["erp"], crp_adjustment=crp_adj, country=country, beta_used=beta_adj)
    L.put(40, ctx["erp"], note=ctx.get("erp_note", "implied equity risk premium of this market"))
    L.put(41, crp_adj, note=f"country of risk: {country}; premium relative to {ctx['home_country']}",
          crp_country=ctx["crp"].get(country), crp_home=ctx["home_crp"])
    fr = None
    if ctx.get("factors") is not None:
        fac = ctx["factors"]
        if ctx["factor_freq"] == 252:
            ex = r.iloc[-756:] - fac["RF"].reindex(r.index[-756:]).fillna(0)
            fr = guard(lambda: FA.factor_regression(ex, fac[ctx["factor_cols"]], 252), "FF")
        else:
            mr = monthly.copy()
            mr.index = mr.index + pd.offsets.MonthEnd(0)
            ex = (mr - np.log1p(fac["RF"].reindex(mr.index).fillna(0))).iloc[-60:]
            fr = guard(lambda: FA.factor_regression(ex, fac[ctx["factor_cols"]], 12), "FF")
    if fr and fr.get("ok"):
        exp_ff = FA.factor_expected_excess(fr["loadings"], ctx["factor_premia"])
        L.put(17, rf + exp_ff, note=f"factor-model expected return ({ctx['factor_source']})", loadings=fr["loadings"],
              tstats=fr["tstats"], r2=fr["r2"])
        L.put(36, fr["ivol_annual"], note="std of factor-model residuals, annualized")
    else:
        for n in (17, 36):
            if years_listed < 3:
                L.put(n, status="not applicable", note=f"listed too recently: needs 3 years of prices ({years_listed:.1f} available)")
            else:
                L.na(n, "not enough overlapping factor data")

    # ---------------- Eq 20-22, 44-48: volatility
    ohlc_f = (px["adjclose"] / px["close"]).replace([np.inf, -np.inf], np.nan).ffill().fillna(1.0)
    o, h, lo, c = (px[k] * ohlc_f for k in ("open", "high", "low", "close"))
    yz3 = VOL.yang_zhang(o.iloc[-64:], h.iloc[-64:], lo.iloc[-64:], c.iloc[-64:])
    yz1y = VOL.yang_zhang(o.iloc[-253:], h.iloc[-253:], lo.iloc[-253:], c.iloc[-253:])
    L.put(47, yz1y, note="annualized, last year", last_3_months=yz3)
    ew = VOL.ewma_variance(r.iloc[-1000:].values)
    L.put(22, np.sqrt(ew * 252) if np.isfinite(ew) else None, note="current EWMA volatility, annualized")
    g_n = guard(lambda: VOL.fit_garch(r.values, "garch", "normal"), "GARCH") or {"ok": False}
    garch_t = guard(lambda: VOL.fit_garch(r.values, "garch", "t"), "GARCH-t") or {"ok": False}
    gjr = guard(lambda: VOL.fit_garch(r.values, "gjr", "t"), "GJR") or {"ok": False}
    for n, g in ((20, garch_t if garch_t.get("ok") else g_n), (21, gjr)):
        if g.get("ok"):
            L.put(n, np.sqrt(g["var_h"]), note="1-year volatility forecast", alpha=g["alpha"], beta=g["beta"],
                  gamma=g.get("gamma"), persistence=g["persistence"], long_run_vol=g["long_run_vol_annual"],
                  current_vol=np.sqrt(g["current_var_daily"] * 252))
        elif g.get("too_short"):
            L.put(n, status="not applicable", note=f"listed too recently: needs 2 years of daily prices ({years_listed:.1f} available)")
        else:
            L.na(n, g.get("reason", "fit failed"))
    ewf = VOL.ewma_filtered(r.values)
    if garch_t.get("ok"):
        L.put(44, garch_t.get("nu"), note="Student-t degrees of freedom (lower = fatter tails)",
              aic_t=garch_t["aic"], aic_normal=g_n.get("aic") if g_n.get("ok") else None)
    elif ewf.get("ok"):
        from scipy import stats as _st
        nu_fit = float(np.clip(_st.t.fit(np.clip(ewf["std_resid"], -15, 15))[0], 2.1, 100.0))
        L.put(44, nu_fit, note="Student-t degrees of freedom (lower = fatter tails), fitted to returns scaled by their "
              "EWMA volatility because the GARCH-t model could not be fitted")
    else:
        L.put(44, status="not applicable", note=f"listed too recently: needs 1 year of daily prices ({years_listed:.1f} available)")
    rv = VOL.daily_variance_proxy(o.values, h.values, lo.values, c.values)
    har = VOL.har_forecast(rv[-2520:], config.HORIZON_DAYS)
    gaps = MS.overnight_gaps(o, c)    # for the leverage tool: moves while the market is closed
    dip = MS.intraday_dip(lo, c)      # typical intraday low below the close on falling days
    # Eq 78: hold back the last VOL_TEST_DAYS days, fit every model on the days before, score with QLIKE
    rv_aligned = pd.Series(rv, index=px.index[1:]).reindex(r.index).values
    ib = guard(lambda: VOL.implied_beta_variance(r, ctx["index_ret"], ctx.get("implied_index")), "implied beta") \
        if ctx.get("implied_index") is not None else None
    extra = {"vix_beta": ib["series"]} if ib and ib.get("ok") else None
    oos = guard(lambda: VOL.oos_variance_forecasts(r.values, rv_aligned, VOL_TEST_DAYS, extra=extra), "volatility test") or {"ok": False}
    vol_w, backtest = None, None
    if oos.get("ok"):
        fcs, te = oos["forecasts"], oos["returns"]
        half = len(te) // 2
        loss_all = {k: VOL.qlike(v, te**2) for k, v in fcs.items()}
        vol_w = VOL.combination_weights(loss_all)
        # weights from the first half only, so the coverage check on the second half is out of sample too
        w1 = VOL.combination_weights({k: VOL.qlike(v[:half], te[:half] ** 2) for k, v in fcs.items()})
        tm = oos.get("train_model") or {}
        backtest = {"var": sum(w1[k] * fcs[k][half:] for k in w1), "returns": te[half:],
                    "garch": tm if tm.get("ok") else None, "shocks": tm.get("std_resid"),
                    # the day each forecast is for (days since 1970-01-01), for the website's accuracy check
                    "days": [int((d - pd.Timestamp("1970-01-01")).days) for d in r.index[len(r) - len(te) + half:]]}
        best = max(vol_w, key=vol_w.get)
        L.put(78, best, note=f"model weights earned on the last {len(te)} trading days, which the models had not seen",
              **{f"weight_{k}": v for k, v in vol_w.items()}, **{f"qlike_{k}": float(np.mean(v)) for k, v in loss_all.items()})
    elif years_listed < 3:
        L.put(78, status="not applicable", note=f"listed too recently: needs 3 years of prices to fit and then test the models ({years_listed:.1f} available)")
    else:
        L.na(78, "not enough clean price history to hold back a year for testing")
    L.put(48, np.sqrt(har["var_h"]) if np.isfinite(har.get("var_h", np.nan)) else None,
          note="1-year volatility forecast from daily range-based variance")
    base = gjr if gjr.get("ok") else (garch_t if garch_t.get("ok") else {})
    if not base.get("ok") and ewf.get("ok"):
        base = ewf   # no GARCH model: returns filtered by EWMA volatility instead (Hull & White 1998)
    evt = VOL.evt_tail(base["std_resid"]) if base.get("ok") else {"ok": False}
    if evt.get("ok"):
        sd_now = np.sqrt(base["next_var_daily"])
        L.put(45, evt["es_0.99"] * sd_now, note="1-day 99% expected shortfall from the GPD tail",
              var_99_1d=evt["var_0.99"] * sd_now, xi=evt["xi"])
    elif years_listed < 1:
        L.put(45, status="not applicable", note=f"listed too recently: needs 1 year of daily prices ({years_listed:.1f} available)")
    else:
        L.na(45, "not enough data for a tail fit")
    cands = {"gjr_t": gjr.get("var_h") if gjr.get("ok") else None, "garch_t": garch_t.get("var_h") if garch_t.get("ok") else None,
             "har": har.get("var_h"), "ewma": ew * 252 if np.isfinite(ew) else None,
             "yang_zhang_1y": yz1y**2 if np.isfinite(yz1y) else None}
    cands = {k: v for k, v in cands.items() if v is not None and np.isfinite(v) and v > 0}
    var_ts = float(np.mean(list(cands.values()))) if cands else float(r.iloc[-252:].var() * 252)
    iv = ctx.get("iv")
    if iv and np.isfinite(iv.get("atm_iv", np.nan)):
        var_1y = 0.5 * iv["atm_iv"] ** 2 + 0.5 * var_ts
        t_years = iv["days"] / 365
        call = S.bsm_price(iv["spot"], iv["spot"], t_years, rf, iv["atm_iv"])
        L.put(27, iv["atm_iv"], note=f"HKEX at-the-money implied volatility, {iv['days']} days, settlement prices of {iv['date']}",
              bsm_atm_call=call, iv_reinverted=S.implied_vol(call, iv["spot"], iv["spot"], t_years, rf))
    elif ib and ib.get("ok"):
        var_1y = var_ts   # a 30-day market forecast: used for the short horizons (Eq 78 decides its weight), not the year
        L.put(27, ib["vol_annual"], note=f"forward-looking volatility from the options market: {ib['index_name']} "
              f"{ib['index_level']:.1f} (its 30-day forecast for the whole market) x this stock's beta {ib['beta']:.2f}, "
              f"plus its own non-market volatility {ib['idio_vol_annual']:.0%}",
              weight_in_short_term=(vol_w or {}).get("vix_beta"))
    else:
        var_1y = var_ts
        if meta["market"] == "HK" and ctx.get("options_listed"):
            L.na(27, "options on this stock are listed in Hong Kong, but the exchange's option prices could not be read tonight")
        elif meta["market"] == "HK":
            L.put(27, status="not applicable", note="no options are listed on this stock in Hong Kong, so there is no "
                  "option price to read the market's own volatility forecast from")
        else:
            L.na(27, "the market volatility index (VIX) could not be downloaded tonight")
    sigma_1y = float(np.sqrt(var_1y))
    vol_combo = {"sigma_1y": sigma_1y, "components": {k: float(np.sqrt(v)) for k, v in cands.items()},
                 "implied": iv["atm_iv"] if iv else None}
    reg = guard(lambda: TS.hamilton_regimes(adj.resample("W-FRI").last().pipe(np.log).diff().dropna().iloc[-520:]),
                "Hamilton") or {"ok": False}
    if reg.get("ok"):
        L.put(46, reg["p_stress_now"], note="probability the stock is in its stressed regime now",
              calm_vol_weekly=reg["sigma"][0], stress_vol_weekly=reg["sigma"][1],
              stress_duration_weeks=reg["expected_duration_stress"])
    elif reg.get("too_short") or years_listed < 3:
        L.put(46, status="not applicable", note=f"listed too recently: needs 3 years of weekly prices ({years_listed:.1f} available)")
    else:
        L.na(46, "the regime model found no stable calm/stressed split in this price history")
    jumps = S.merton_jump_estimate(base["std_resid"], r.values, None) if base.get("ok") else {"lambda": 0.0, "mu_j": 0.0, "sigma_j": 0.0, "n_jumps": 0}
    L.put(26, jumps["lambda"], note="jumps per year (|shock| > 3.5 sigma)", mean_jump=jumps["mu_j"], jump_sd=jumps["sigma_j"])
    ar = guard(lambda: TS.arima_forecast(monthly.iloc[-120:], 12), "ARIMA") or {"ok": False}
    if ar.get("ok"):
        L.put(19, ar["mean_h"], note=f"ARIMA{tuple(ar['order'])} 12-month log-return forecast")
    elif years_listed < 3:
        L.put(19, status="not applicable", note=f"listed too recently: needs 3 years of monthly prices ({years_listed:.1f} available)")
    else:
        L.na(19, "the time-series model could not be fitted")

    # ---------------- fundamentals: valuation and quality
    fund = bundle.get("fund", pd.DataFrame())
    cur, prev, recs = latest_fy(fund) if not is_etf else ({}, {}, [])
    fx = ctx.get("fx", 1.0) or 1.0
    shares = FACTS.share_count(fund)
    mcap = price * shares if np.isfinite(shares) else np.nan
    # why there is no company value (None: there is one), and the sentence for the methods that need it
    value_unknown = None if is_etf or np.isfinite(mcap) else meta.get("value_unknown") or "shares"
    no_value = FACTS.NO_VALUE.get(value_unknown)
    financial = is_financial(meta, cur) if not is_etf else False
    lessor = (not financial and not is_etf) and is_lessor(meta, cur, bundle.get("report_info"))
    group = peer_group(meta, financial) if not is_etf else "ETF"
    out.update({"financial": financial, "peer_group": group, "market_cap": _f(mcap), "shares_per_receipt": meta.get("shares_per_receipt"),
                "value_unknown": value_unknown, "debt_known": bool(np.isfinite(cur.get("total_debt", np.nan))) if cur else None,
                "business_model": "leasing/financing" if lessor else ("financial" if financial else None),
                "reporting_currency": cur.get("currency"), "fx_reporting_to_trading": _f(fx),
                "fundamentals_source": cur.get("source"), "fiscal_year_end": str(pd.Timestamp(cur["period_end"]).date()) if cur else None})
    fair = {}
    val_detail = {}
    fair_g, val_g = {}, {}      # growth-friendly variant (see below)
    if cur:
        g = lambda k: cur.get(k, np.nan)  # noqa: E731
        ni, eq, eq_p = g("net_income"), g("equity"), prev.get("equity", np.nan)
        avg_eq = np.nanmean([eq, eq_p]) if np.isfinite(eq) else np.nan
        roe = ni / avg_eq if np.isfinite(ni) and np.isfinite(avg_eq) and avg_eq > 0 else np.nan
        divs = g("dividends_paid")
        payout = float(np.clip(divs / ni, 0, 1)) if np.isfinite(divs) and np.isfinite(ni) and ni > 0 else 0.0
        # DuPont on the same averages as the ROE itself, so that the three parts multiply to it (year-end figures gave a second, different ROE)
        ta, ta_p = g("total_assets"), prev.get("total_assets", np.nan)
        du = V.dupont(ni, g("revenue"), np.nanmean([ta, ta_p]) if np.isfinite(ta) else np.nan, avg_eq)
        if du:
            du.update(average_assets=bool(np.isfinite(ta_p)), average_equity=bool(np.isfinite(eq_p)))
        sg = V.sustainable_growth(roe, payout)
        L.put(9, sg, note="sustainable growth = ROE x (1 - payout)", roe_avg_equity=roe, payout=payout,
              **{f"dupont_{k}": v for k, v in du.items()})
        revs = [x.get("revenue") for x in recs[-4:] if np.isfinite(x.get("revenue", np.nan)) and x.get("revenue", 0) > 0]
        cagr = (revs[-1] / revs[0]) ** (1 / (len(revs) - 1)) - 1 if len(revs) >= 2 else np.nan
        g_t = min(rf, config.TERMINAL_GROWTH_CAP)
        g1 = np.nanmean([x for x in (sg, cagr) if np.isfinite(x)]) if any(np.isfinite(x) for x in (sg, cagr)) else g_t
        g1 = float(np.clip(g1, -0.05, 0.15))
        tax = g("income_tax") / g("pretax_income") if np.isfinite(g("income_tax")) and np.isfinite(g("pretax_income")) and g("pretax_income") > 0 else np.nan
        tax = float(np.clip(tax, 0, 0.35)) if np.isfinite(tax) else config.STATUTORY_TAX[meta["market"]]
        debt = g("total_debt") if out["debt_known"] else 0.0        # not known: counted as zero, and the page says so (debt_known)
        cash = g("cash") if np.isfinite(g("cash")) else 0.0
        rd = g("interest_expense") / debt if debt > 0 and np.isfinite(g("interest_expense")) else rf + 0.02
        rd = float(np.clip(rd, rf, rf + 0.06))
        w_g = np.nan
        if np.isfinite(mcap):
            w_raw = V.wacc(mcap, debt * fx, re_capm, rd, tax)
            w = max(w_raw, rf + MIN_WACC_SPREAD)
            w_g = max(V.wacc(mcap, debt * fx, re_growth, rd, tax), rf + MIN_WACC_SPREAD)
            L.put(5, w, note="weighted average cost of capital" + (f" (raised to the floor of risk-free + {MIN_WACC_SPREAD:.0%}: "
                  "lots of cheap debt pushed it below that)" if w > w_raw else ""), cost_equity=re_capm, cost_debt=rd, tax_rate=tax,
                  debt_to_value=debt * fx / (mcap + debt * fx), before_floor=w_raw)
        else:
            w = np.nan
            L.na(5, no_value)
        # Eq 4 / 6: free cash flow to firm, discounted
        def fcff_of(j):
            x = recs[j]
            pr = recs[j - 1] if j > 0 else {}
            ebit = x.get("operating_income", np.nan)
            if not np.isfinite(ebit):
                return np.nan
            nwc = lambda d: (d.get("current_assets", np.nan) - d.get("cash", 0) - d.get("current_liabilities", np.nan))  # noqa: E731
            dnwc = nwc(x) - nwc(pr) if pr and np.isfinite(nwc(x)) and np.isfinite(nwc(pr)) else 0.0
            da = x.get("da", np.nan)
            capex = x.get("capex", np.nan)
            if not np.isfinite(da) and not np.isfinite(capex):
                da = capex = 0.0
            da = da if np.isfinite(da) else capex
            capex = capex if np.isfinite(capex) else da
            return V.fcff(ebit, tax, da, capex, dnwc)
        fcffs = [v for v in (fcff_of(j) for j in range(max(0, len(recs) - 3), len(recs))) if np.isfinite(v)]
        fcff0 = float(np.median(fcffs)) if fcffs else np.nan
        L.put(4, fcff0 * fx if np.isfinite(fcff0) else None, note="median FCFF of the last 3 years (trading currency)",
              years_used=len(fcffs))
        # Value-driver inputs (McKinsey / Damodaran): operating profit after tax (NOPAT) and the return it earns on the
        # capital invested in the business (ROIC = NOPAT / (equity + debt - cash)).
        own = parent_share(recs)            # the company's own share of the group (minority holders own the rest)
        nopats = [x.get("operating_income", np.nan) * (1 - tax) for x in recs[-3:]]
        nopat_last = nopats[-1] if nopats else np.nan
        nopat_med = float(np.nanmedian(nopats)) if any(np.isfinite(v) for v in nopats) else np.nan
        ic = (eq if np.isfinite(eq) else np.nan) + debt - cash
        roic = nopat_last / ic if np.isfinite(nopat_last) and np.isfinite(ic) and ic > 0 else np.nan
        vd_ok = not financial and np.isfinite(nopat_last) and nopat_last > 0 and np.isfinite(shares)
        if vd_ok and np.isfinite(w):
            g_t_dcf = max(0.0, min(g_t, w - MIN_DCF_SPREAD))
            # cautious: start halfway between the latest year and the 3-year middle (a peak year counts only half);
            # today's ROIC (between the discount rate and 100%) fades so that in the long run a company keeps half of its
            # edge over the discount rate, at most 30% on new capital (returns on capital persist only partly:
            # McKinsey's ROIC studies, Mauboussin's competitive-advantage period)
            nopat0 = float(np.nanmean([nopat_last, nopat_med]))
            roic0 = float(np.clip(roic if np.isfinite(roic) else w, w, 1.0))
            ronic_t = float(min(w + RONIC_PERSIST * (roic0 - w), max(RONIC_CAP, w)))
            d = V.value_driver_dcf(nopat0 * fx, roic0, w, min(g1, w - 0.01), g_t_dcf, ronic_t)
            if d.get("ok"):
                # the business's value belongs to the group; minority holders of subsidiaries own part of it
                eq_val = (d["ev"] - (debt - cash) * fx) * own / shares
                if eq_val > 0:
                    fair["dcf"] = eq_val
                val_detail["dcf"] = {"model": "value driver", "nopat_start": nopat0 * fx, "roic": roic if np.isfinite(roic) else None,
                                     "parent_share": own,
                                     "roic_used": roic0, "return_on_new_capital_long_run": ronic_t,
                                     "growth_start": min(g1, w - 0.01), "growth_terminal": g_t_dcf, "terminal_share": d["terminal_share"]}
                # what today's price assumes: the starting growth that makes this same model equal the market's price
                ig = V.implied_growth(price * shares / own + (debt - cash) * fx, nopat0 * fx, roic0, w, g_t_dcf, ronic_t)
                if ig.get("ok"):
                    val_detail["dcf"]["implied_growth"] = ig["growth"]
                    val_detail["dcf"]["implied_growth_bound"] = ig["bound"]
                out["dcf_steps"] = {"model": "value_driver", "nopat0": nopat0 * fx, "roic0": roic0, "ronic_terminal": ronic_t,
                                    "parent_share": own,
                                    "fcff0": fcff0 * fx if np.isfinite(fcff0) else None, "wacc": w, "years": d["steps"],
                                    "terminal_value": d["terminal_value"], "terminal_reinvestment_rate": d["terminal_reinvestment_rate"],
                                    "pv_terminal": d["pv_terminal"], "pv_explicit": d["pv_explicit"], "ev": d["ev"],
                                    "net_debt": (debt - cash) * fx, "shares": shares, "per_share": eq_val,
                                    "growth_start": min(g1, w - 0.01), "growth_terminal": g_t_dcf}
        elif not financial and np.isfinite(w) and np.isfinite(fcff0) and fcff0 > 0 and np.isfinite(shares):
            # no operating profit on file: the simpler free-cash-flow form
            g_t_dcf = max(0.0, min(g_t, w - MIN_DCF_SPREAD))
            d = V.dcf_enterprise_value(fcff0 * fx, w, min(g1, w - 0.01), g_t_dcf)
            if d.get("ok"):
                eq_val = (d["ev"] - (debt - cash) * fx) * own / shares
                if eq_val > 0:
                    fair["dcf"] = eq_val
                val_detail["dcf"] = {"growth_start": min(g1, w - 0.01), "growth_terminal": g_t_dcf,
                                     "terminal_share": d["terminal_share"]}
                # every step, so the "Learn the math" page can walk through this company's own calculation
                out["dcf_steps"] = {"model": "fcff", "fcff0": fcff0 * fx, "wacc": w, "parent_share": own, "years": d["steps"], "terminal_value": d["terminal_value"],
                                    "pv_terminal": d["pv_terminal"], "pv_explicit": d["pv_explicit"], "ev": d["ev"],
                                    "net_debt": (debt - cash) * fx, "shares": shares, "per_share": eq_val,
                                    "growth_start": min(g1, w - 0.01), "growth_terminal": g_t_dcf}
        # The growth-friendly variant, which visitors can choose on the site instead: the latest year's free cash flow
        # as most analysts measure it (operating cash flow minus investment, so pay in shares is not deducted), the
        # recent sales growth (up to 25% a year) kept for 5 years, then fading to the long-run rate by year 10.
        # Its discount rate counts half of the beta above 1. Closer to analysts' values for fast growers; too generous when a boom ends.
        g_growth = float(np.clip(cagr, -0.05, 0.25)) if np.isfinite(cagr) else g1
        g_growth = max(g_growth, min(g1, w - 0.01) if np.isfinite(w) else g1)
        if vd_ok and np.isfinite(w_g):
            # growth-friendly, value-driver form: the latest year's NOPAT, recent sales growth kept for 5 years, and the
            # company keeps three quarters of its edge (return on new capital in the long run up to 40%)
            roic_g = float(np.clip(roic if np.isfinite(roic) else w_g, w_g, 1.0))
            ronic_g = float(min(w_g + RONIC_PERSIST_GROWTH * (roic_g - w_g), max(RONIC_CAP_GROWTH, w_g)))
            g_t_g = max(0.0, min(g_t, w_g - MIN_DCF_SPREAD))
            dg = V.value_driver_dcf(nopat_last * fx, roic_g, w_g, g_growth, g_t_g, ronic_g, years=10, hold_years=5)
            if dg.get("ok"):
                eq_g = (dg["ev"] - (debt - cash) * fx) * own / shares
                if eq_g > 0:
                    fair_g["dcf"] = eq_g
                val_g["dcf"] = {"model": "value driver", "nopat_start": nopat_last * fx, "cash_flow_start": dg["steps"][0]["fcff"],
                                "roic_used": roic_g, "return_on_new_capital_long_run": ronic_g,
                                "growth_start": g_growth, "years_held": 5, "growth_terminal": g_t_g, "discount_rate": w_g,
                                "discount_rate_cautious": w, "beta_used": beta_g, "terminal_share": dg["terminal_share"],
                                "per_share": eq_g}
                igg = V.implied_growth(price * shares / own + (debt - cash) * fx, nopat_last * fx, roic_g, w_g, g_t_g, ronic_g,
                                       years=10, hold_years=5)
                if igg.get("ok"):
                    val_g["dcf"]["implied_growth"] = igg["growth"]
                    val_g["dcf"]["implied_growth_bound"] = igg["bound"]
        elif not financial and np.isfinite(w_g) and np.isfinite(shares) and recs:
            last = recs[-1]
            cands = [v for v in (fcff_of(len(recs) - 1), fcff0) if np.isfinite(v)]   # latest year, or the 3-year middle value
            ref = max(cands) if cands else np.nan
            cfo_l, capex_l, int_l = last.get("cfo", np.nan), last.get("capex", np.nan), last.get("interest_expense", np.nan)
            if np.isfinite(cfo_l) and np.isfinite(ref) and ref > 0:
                # operating cash flow adds back pay in shares, but also insurers' premiums, property presales, leases and
                # swings in stock and debtors: count it only up to 1.5 times the profit-based free cash flow
                cfo_fcf = cfo_l - (capex_l if np.isfinite(capex_l) else 0.0) + (int_l * (1 - tax) if np.isfinite(int_l) else 0.0)
                cands.append(min(cfo_fcf, 1.5 * ref))
            cf_g = max(cands) if cands else np.nan
            if np.isfinite(cf_g) and np.isfinite(fcff0) and fcff0 > 0:
                cf_g = min(cf_g, 2.5 * fcff0)      # one exceptional year can't push the start past 2.5x the 3-year middle
            if np.isfinite(cf_g) and cf_g > 0:
                g_t_g = max(0.0, min(g_t, w_g - MIN_DCF_SPREAD))
                dg = V.dcf_enterprise_value(cf_g * fx, w_g, g_growth, g_t_g, years=10, hold_years=5)
                if dg.get("ok"):
                    eq_g = (dg["ev"] - (debt - cash) * fx) * own / shares
                    if eq_g > 0:
                        fair_g["dcf"] = eq_g
                    val_g["dcf"] = {"cash_flow_start": cf_g * fx, "growth_start": g_growth, "years_held": 5,
                                    "growth_terminal": g_t_g, "discount_rate": w_g, "discount_rate_cautious": w,
                                    "beta_used": beta_g, "terminal_share": dg["terminal_share"],
                                    "per_share": eq_g}
        L.put(6, fair.get("dcf"), status="used" if "dcf" in fair else "not applicable",
              note=("per share, value-driver form: free cash flow = NOPAT x (1 - growth / return on new capital)"
                    if val_detail.get("dcf", {}).get("model") == "value driver" else no_value if no_value and not financial
                    else "per share; not used for banks/insurers or negative free cash flow"), **val_detail.get("dcf", {}),
              growth_friendly_per_share=fair_g.get("dcf"))
        roe_star = float(np.clip(ctx["roe_star"].get(group, ctx["roe_star"]["_market"]), 0.06, 0.15))
        ri_note = "per share; ROE fades toward the peer median (Eq 37)"
        ri_detail = {}
        if np.isfinite(eq) and eq > 0 and np.isfinite(shares) and np.isfinite(roe):
            bvps = eq * fx / shares
            if roe > 0.40 or bvps / price < 0.05:
                ri_note = "not applicable: book value too small to anchor a valuation (e.g. large buybacks)"
            else:
                ri = V.residual_income_value(bvps, float(np.clip(roe, -0.5, 0.6)), re_capm, payout, roe_star)
                if ri.get("ok"):
                    fair["residual_income"] = ri["value"]
                    # inputs, so the "Learn the math" page can redo this company's calculation step by step
                    ri_detail = {"book_per_share": bvps, "roe_now": float(np.clip(roe, -0.5, 0.6)), "roe_long_run": roe_star,
                                 "cost_equity": re_capm, "payout": float(np.clip(payout, 0.0, 1.0)), "fade": V.ROE_FADE_RHO,
                                 "pv_residual_income": ri["pv_ri"], "pv_terminal": ri["pv_terminal"]}
        elif no_value:
            ri_note = no_value
        L.put(8, fair.get("residual_income"), status="used" if "residual_income" in fair else "not applicable",
              note=ri_note, **ri_detail)
        L.put(37, roe_star, note="long-run ROE the fade model reverts to (peer median); fade speed 0.62/yr",
              roe_now=roe, roe_in_5y=V.roe_path(roe, roe_star, 5)[-1] if np.isfinite(roe) else None)
        ddm_note = "Gordon dividend discount model per share"
        payout_ok = np.isfinite(divs) and divs > 0 and np.isfinite(ni) and ni > 0 and 0.4 <= divs / ni <= 1.0
        ddm_detail = {}
        if payout_ok and np.isfinite(shares):
            dps = divs * fx / shares
            gd = min(sg if np.isfinite(sg) else g_t, g_t, re_capm - MIN_DCF_SPREAD)
            fair["ddm"] = V.ddm_value(dps, re_capm, gd)
            ddm_detail = {"dividend_per_share": dps, "cost_equity": re_capm, "growth": gd}
        elif payout_ok:
            ddm_note = no_value
        else:
            ddm_note = "not applicable: dividends are not 40-100% of earnings, so they do not represent value paid out"
        L.put(7, fair.get("ddm"), status="used" if "ddm" in fair and np.isfinite(fair["ddm"]) else "not applicable",
              note=ddm_note, **ddm_detail)
        pm = ctx["peer_multiples"].get(group) or ctx["peer_multiples"]["_market"]
        mult_vals = {}
        ebitda = np.nan
        if np.isfinite(shares):
            eps = ni * fx / shares if np.isfinite(ni) else np.nan
            mult_vals["pe"] = V.multiple_value(eps, pm.get("pe"))
            ebitda = (g("operating_income") + (g("da") if np.isfinite(g("da")) else 0)) * fx
            if np.isfinite(ebitda) and ebitda > 0 and pm.get("ev_ebitda"):
                mult_vals["ev_ebitda"] = (ebitda * pm["ev_ebitda"] - (debt - cash) * fx) / shares
            if financial and np.isfinite(eq):
                # Eq 88: the price-to-book the market pays banks and insurers with this return on equity, where a fit
                # exists; otherwise the peer group's median price-to-book
                fit = (ctx.get("pb_roe") or {}).get(group) or (ctx.get("pb_roe") or {}).get("_financial")
                if fit and np.isfinite(roe) and eq > 0:
                    w_pb = warranted_pb(fit, roe)
                    mult_vals["pb"] = eq * fx / shares * w_pb
                    mult_vals["warranted_pb"] = w_pb
                else:
                    mult_vals["pb"] = V.multiple_value(eq * fx / shares, pm.get("pb"))
        mv = [v for k, v in mult_vals.items() if k != "warranted_pb" and v is not None and np.isfinite(v) and v > 0]
        if "warranted_pb" in mult_vals:
            fit = (ctx.get("pb_roe") or {}).get(group) or (ctx.get("pb_roe") or {}).get("_financial")
            L.put(88, mult_vals["warranted_pb"], note=f"price-to-book the market pays financials with a {roe:.1%} return on "
                  f"equity (fit over {fit['n']} companies, R² {fit['r2']:.2f})", value_per_share=mult_vals.get("pb"))
        elif not financial:
            L.put(88, status="not applicable", note="used for banks and insurers, whose value is tied to their book value")
        else:
            L.na(88, "no return on equity or too few financials to fit")
        if mv:
            fair["multiples"] = float(np.median(mv))
        if np.isfinite(shares) and not financial:
            mg = []
            if np.isfinite(ni) and ni > 0 and pm.get("pe"):
                mg.append(V.multiple_value(ni * (1 + g_growth) * fx / shares, pm.get("pe")))
            if np.isfinite(ebitda) and ebitda > 0 and pm.get("ev_ebitda"):
                mg.append((ebitda * (1 + g_growth) * pm["ev_ebitda"] - (debt - cash) * fx) / shares)
            mg = [v for v in mg if v is not None and np.isfinite(v) and v > 0]
            if mg:
                fair_g["multiples"] = float(np.median(mg))
        loss_making = not (np.isfinite(ni) and ni > 0) and not (np.isfinite(ebitda) and ebitda > 0)
        L.put(10, fair.get("multiples"),
              status="used" if "multiples" in fair else ("not applicable" if loss_making and not financial else "not available"),
              note=(no_value if no_value and not (loss_making and not financial) else
                    f"median of peer-multiple values (peers: {group})" if "multiples" in fair or not (loss_making and not financial)
                    else "not applicable: the company made a loss, so profit-based comparisons with other companies don't work"),
              peer_pe=pm.get("pe"),
              peer_ev_ebitda=pm.get("ev_ebitda"), peer_pb=pm.get("pb"),
              **{k: v for k, v in mult_vals.items() if v is not None and np.isfinite(v)})
        # Eq 38 + 39
        froe1 = roe
        hvz_e = np.nan
        if ctx.get("hvz", {}).get("ok") and np.isfinite(ni):
            row = {"ev": (mcap / fx + debt - cash) if np.isfinite(mcap) else np.nan, "assets": g("total_assets"),
                   "dividends": divs if np.isfinite(divs) else 0.0, "div_payer": float(np.isfinite(divs) and divs > 0),
                   "earnings": ni, "neg_e": float(ni < 0),
                   "accruals": (ni - g("cfo")) if np.isfinite(g("cfo")) else 0.0}
            row = {k: v * (ctx["hvz_fx"] if k in ("ev", "assets", "dividends", "earnings", "accruals") else 1.0) for k, v in row.items()}
            hvz_e = Q.hvz_predict(ctx["hvz"], row) / ctx["hvz_fx"]
            if np.isfinite(hvz_e) and np.isfinite(eq) and eq > 0:
                froe1 = hvz_e / eq
        L.put(38, hvz_e * fx if np.isfinite(hvz_e) else None, status="used" if np.isfinite(hvz_e) else "not available",
              note=no_value if no_value and not np.isfinite(hvz_e) else "next-year earnings forecast from the cross-sectional model (trading currency)",
              forecast_roe=froe1)
        if np.isfinite(eq) and eq > 0 and np.isfinite(shares) and np.isfinite(froe1):
            icc = V.implied_cost_of_capital(np.array([price / fx]), eq / shares, float(np.clip(froe1, -0.5, 0.6)),
                                            roe_star, payout)[0]
            L.put(39, icc, status="used" if np.isfinite(icc) else "not available",
                  note="discount rate that makes the residual-income value equal today's price" if np.isfinite(icc)
                  else "no discount rate makes the model's value match today's price (price far from what profits imply)",
                  spread_vs_cost_of_equity=icc - re_capm if np.isfinite(icc) else None)
        elif np.isfinite(eq) and eq <= 0:
            L.put(39, status="not applicable", note="not applicable: shareholders' book value is negative (usually after large "
                  "share buybacks), so a return on book value has no meaning")
        else:
            L.na(39, no_value or "book value or earnings unavailable")
        # quality
        pf = Q.piotroski_f(cur, prev, recs[-3] if len(recs) >= 3 else None)
        L.put(11, pf["score"], note=f"{pf['score']} of {pf['n_tests']} tests passed", **pf["tests"])
        manufacturer = False
        try:
            manufacturer = bool(meta.get("sic") and 2000 <= int(meta["sic"]) <= 3999)
        except (TypeError, ValueError):
            pass
        az = Q.altman_z(cur, mcap / fx if np.isfinite(mcap) else np.nan, manufacturer)
        bm_ = Q.beneish_m(cur, prev)
        if financial:     # never: insurers and banks always look "distressed" to this formula (AIA did)
            L.put(12, status="not applicable", note="designed for non-financial companies: banks and insurers borrow and "
                  "lend as their business, so the bankruptcy formula does not fit them")
        elif lessor:      # nor for lessors: leased-out ships and lease receivables bought with debt are their business
            L.put(12, status="not applicable", note="designed for manufacturers: a leasing or financing business owns "
                  "ships, aircraft or loans paid for with borrowed money, which this formula misreads, so it is not used")
        else:
            L.put(12, az["z"], note=f"{az['variant']}: {az['zone']} zone" if az["zone"] else no_value or "not computable: key balance-sheet lines missing",
                  zone=az["zone"], status="used" if az["zone"] else "not available")
        if financial or lessor:
            L.put(13, status="not applicable", note="designed for non-financial companies (banks and insurers have no "
                  "sales, stock or factories in the usual sense)" if financial else "designed for manufacturers and "
                  "retailers: a leasing business's income is mostly lease and interest income, which its ratios misread")
        else:
            L.put(13, bm_["m"], status="used" if np.isfinite(bm_["m"]) else "not available",
                  note=("possible manipulation (M > -1.78)" if bm_.get("flag") else "no manipulation flag") if np.isfinite(bm_["m"])
                  else f"only {bm_.get('n_components', 0)} of the 8 accounting ratios could be computed (5 needed)",
                  flagged=bm_.get("flag"), components=bm_.get("components", {}))
        # Eq 83: Merton / Moody's KMV distance to default
        if financial:
            L.put(83, status="not applicable", note="banks and insurers borrow and lend as their business, so the "
                  "default model needs their regulatory capital data instead")
        elif not out["debt_known"]:
            L.na(83, "no debt figure on file for this company, so this can't be worked out")
        elif debt <= 0 or (np.isfinite(mcap) and debt * fx <= 0.02 * mcap):
            L.put(83, status="not applicable", note="almost no debt, so there is nothing meaningful to default on")
        elif no_value:
            L.na(83, no_value)
        else:
            kmv = Q.merton_distance_to_default(mcap, sigma_1y, debt * fx, rf)
            if kmv.get("ok"):
                out["kmv"] = kmv
                L.put(83, kmv["dd"], note=f"distance to default: the company's assets would have to fall {kmv['dd']:.1f} "
                      f"standard deviations to be worth less than its debt within a year ({kmv['method']})",
                      default_probability_1y=kmv["pd"], asset_value=kmv["asset_value"], asset_volatility=kmv["asset_vol"],
                      debt=debt * fx, equity_value=mcap, equity_volatility=sigma_1y)
            else:
                L.na(83, "market value or volatility unavailable")
        L.put(42, Q.sloan_accruals(ni, g("cfo"), g("total_assets"), prev.get("total_assets", np.nan)),
              note="(net income - operating cash flow) / average assets")
        L.put(43, Q.gross_profitability(g("revenue"), g("cogs"), g("gross_profit"), g("total_assets")),
              note="gross profit / total assets")
        ie = interim_eps(fund)
        sue_v = np.nan
        if len(ie) >= 6:
            lag = 4 if (ie["months"].astype(str) == "3M").mean() > 0.5 else 2
            sue_v = Q.sue(ie.sort_values("period_end")["eps"], lag, 2 * lag)
        if np.isfinite(sue_v):
            L.put(14, sue_v, note="latest EPS surprise vs the same period last year, in standard deviations")
        else:
            # annual version: the latest full-year change in earnings per share, measured against how much it
            # usually changes from year to year (Hong Kong firms report only twice a year)
            eps_fy = []
            for x in recs:
                e = x.get("eps_diluted", np.nan)
                if not np.isfinite(e):
                    e = x.get("eps_basic", np.nan)
                if not np.isfinite(e) and np.isfinite(x.get("net_income", np.nan)) and np.isfinite(x.get("shares_outstanding", np.nan)) \
                        and x.get("shares_outstanding", 0) > 0:
                    e = x["net_income"] / x["shares_outstanding"]
                eps_fy.append(e)
            sue_a = Q.sue(pd.Series(eps_fy, dtype=float), 1, 8)
            if np.isfinite(sue_a):
                L.put(14, sue_a, note="latest full-year change in earnings per share, in standard deviations of past yearly "
                      "changes (half-year history too short for the usual version)", years_used=int(np.isfinite(eps_fy).sum()))
            else:
                L.na(14, "fewer than 5 years of earnings per share")
    else:
        for n in REPORT_EQS:
            if is_etf:
                L.put(n, status="not applicable", note=ETF_NA)
            else:
                L.na(n, "no financial statements available")

    fv = None
    if fair:
        wts = ({"residual_income": 0.5, "ddm": 0.25, "multiples": 0.25, "dcf": 0.0} if financial else
               {"dcf": 0.35, "residual_income": 0.30, "multiples": 0.25, "ddm": 0.10})
        good = {k: v for k, v in fair.items() if v is not None and np.isfinite(v) and 0.05 * price < v < 20 * price}
        good, outliers = drop_outlier_models(good)
        tot = sum(wts[k] for k in good)
        if tot > 0:
            fv = sum(wts[k] * v for k, v in good.items()) / tot
        out["fair_value"] = {"value": _f(fv), "models": {k: _f(v) for k, v in fair.items()},
                             "excluded_as_implausible": [k for k in fair if k not in good and k not in outliers],
                             "excluded_as_outlier": outliers,
                             "weights": {k: wts[k] / tot for k in good} if tot > 0 else {},
                             "upside": _f(fv / price - 1) if fv else None, "details": val_detail, "method": "cautious"}
    # growth-friendly: the growth DCF and next year's profits replace their cautious versions; residual income and
    # dividends stay as they are. Banks and insurers are valued the same way under both methods.
    both = dict(fair)
    both.update(fair_g)
    if both and not financial and not is_etf:
        wts = {"dcf": 0.5, "residual_income": 0.15, "multiples": 0.30, "ddm": 0.05}
        good = {k: v for k, v in both.items() if v is not None and np.isfinite(v) and 0.05 * price < v < 10 * price}
        good, outliers_g = drop_outlier_models(good)
        tot = sum(wts[k] for k in good)
        fvg = sum(wts[k] * v for k, v in good.items()) / tot if tot > 0 else None
        out["fair_value_growth"] = {"value": _f(fvg), "models": {k: _f(v) for k, v in both.items()},
                                    "excluded_as_implausible": [k for k in both if k not in good and k not in outliers_g],
                                    "excluded_as_outlier": outliers_g,
                                    "weights": {k: wts[k] / tot for k in good} if tot > 0 else {},
                                    "upside": _f(fvg / price - 1) if fvg else None,
                                    "details": {**val_detail, **val_g}, "method": "growth"}
    elif "fair_value" in out:
        out["fair_value_growth"] = dict(out["fair_value"], method="growth (same as cautious for banks and insurers)")

    # ---------------- Eq 49-52: information signals
    tx = bundle.get("texts", [])
    if is_etf:
        for n in (49, 50, 51):
            L.put(n, status="not applicable", note=ETF_NA)
    elif tx:
        last = sorted(tx, key=lambda x: x["date"])[-1]
        L.put(49, last["tone"], note=f"{last['lexicon']}; latest {last['kind']} report {pd.Timestamp(last['date']).date()}",
              words=last["n_words"])
        has_sim = last["similarity"] is not None and np.isfinite(last["similarity"])
        L.put(50, last["similarity"] if has_sim else None, status="used" if has_sim else "not applicable",
              note="cosine similarity with the previous report of the same kind (higher = fewer changes)" if has_sim
              else "only one report of this kind is on file so far, so there is nothing to compare it with yet")
    else:
        L.na(49, "no report text available")
        L.na(50, "no report text available")
    for n, key, why in ((51, "insider_npr", "net purchase ratio, last 6 months"), (52, "short_ratio", ctx.get("short_note", ""))):
        if is_etf and n == 51:
            continue
        v = ctx.get(key)
        if v is not None and np.isfinite(v):
            L.put(n, v, note=why)
        elif n == 51 and ctx.get("insider_data_ok"):
            # the insider filings were downloaded and this company has none: that is information too (neutral)
            L.put(51, 0.0, note="no buying or selling by directors or other insiders was reported in the last 6 months "
                  "(counted as neutral)", trades=0)
        else:
            L.na(n, "no recent data for this stock")

    # ---------------- Eq 53-56, 32: cross-sectional model
    mm = ctx["market_model"]
    live = mm.get("live", {}).get(meta["id"], {})
    alpha = live.get("alpha", 0.0) or 0.0
    ev_m = mm.get("evaluation", {})
    L.put(53, (ev_m.get("ic") or {}).get("mean_ic"), note="market-level out-of-sample information coefficient of the combined model",
          t_nw=(ev_m.get("ic") or {}).get("t_nw"))
    L.put(54, len(mm.get("selected", [])), note="signals passing t > 3 (Newey-West) in this market: " + (", ".join(mm.get("selected", [])) or "none"))
    L.put(55, alpha, note="combined model alpha for this stock (12-month, relative to the market)")
    L.put(32, ev_m.get("model_mse", {}).get("enet"), note="elastic-net out-of-sample MSE (market level)")
    L.put(56, None, note="Bates-Granger weights", **(ev_m.get("bates_granger_weights") or {}))
    if is_etf:
        alpha = 0.0
        for n in (32, 53, 54, 55, 56):
            L.put(n, status="not applicable", note="the stock-ranking model was trained on company shares, so it is not applied to ETFs")

    # ---------------- Eq 31: Bayesian combination of views
    prior_mean = math.log1p(re_capm) - 0.5 * var_1y
    prior_var = TAU * var_1y
    views = [{"name": "cross-sectional model", "value": prior_mean + alpha,
              "slope": ev_m.get("calibration_slope_ml", 0.0)}]
    c = (mm.get("ou") or {}).get("closure_1y") or 0.0
    sel = set(mm.get("selected", []))
    if fv and c > 0 and SC.value_believed(fv, price) and not ({"fv_gap", "icc_spread"} & sel):
        gap = math.log(fv / price) - ctx.get("median_fv_gap", 0.0)
        views.append({"name": "valuation (fair value x closure speed)", "value": prior_mean + c * gap,
                      "slope": ev_m.get("calibration_slope_valuation", 0.0)})
    L.put(24, c, note="share of the price-to-fair-value gap that closes in a year (market level)",
          half_life_years=(mm.get("ou") or {}).get("half_life"))
    if ar.get("ok"):
        views.append({"name": "ARIMA time series", "value": ar["mean_h"], "slope": ARIMA_SLOPE})
    bl = C.single_asset_bl(prior_mean, prior_var, views)
    L.put(31, bl["mean"], note="posterior expected 1-year log return", prior=prior_mean, **{f"w_{k}": v for k, v in bl["weights"].items()})

    # ---------------- Eq 25, 28, 29: forecast distribution
    out["dividends"] = FACTS.dividends(px, recs)          # a yield of 0 below can also mean "not known"
    divs_1y = float(px["dividend"].iloc[-252:].sum()) if "dividend" in px else 0.0
    if price > 0 and divs_1y / price > 0.15:
        errors.append(f"distributions in the last year add up to {divs_1y / price:.0%} of the price. Covered-call funds and some "
                      "high-yield funds really pay this much; otherwise the dividend data may be wrong, and the 1-year price range "
                      "(which takes payouts out of the price) would then be too low. Expected total return is not affected.")
    q = math.log1p(divs_1y / price) if price > 0 else 0.0
    mc = S.monte_carlo_1y(price, bl["mean"], var_1y, garch=gjr if gjr.get("ok") else None, jumps=jumps,
                          regimes=reg, dividend_yield=q, n_paths=config.MC_PATHS, seed=zlib.crc32(meta["id"].encode()))
    sim_year = {"mu": float(bl["mean"]), "var": float(var_1y), "q": float(q), "garch": sim_garch(gjr),
                "jumps": {k: float(jumps.get(k, 0.0)) for k in ("lambda", "mu_j", "sigma_j")} if jumps else {},
                "regimes": ({"transition": [[float(v) for v in row] for row in reg["transition"]],
                             "sigma": [float(v) for v in reg["sigma"]], "stationary_stress": float(reg.get("stationary_stress", 0.2)),
                             "p_stress_now": float(reg.get("p_stress_now", 0.0))} if reg and reg.get("ok") else None)}
    tr = mc.pop("total_return_sample")
    p_beat_cash = float(np.mean(tr > rf))
    v95 = S.var_es_from_sample(tr, 0.95)
    v99 = S.var_es_from_sample(tr, 0.99)
    L.put(28, mc["expected_total_return"], note=f"{mc['n_paths']:,} simulated 1-year paths (GJR-GARCH-t, jumps, regimes)",
          prob_price_up=mc["prob_price_up"], skew=mc["skew"], excess_kurtosis=mc["excess_kurtosis"])
    L.put(29, v99["es"], note="1-year 99% expected shortfall of total return (simulated)", var_99=v99["var"],
          var_95=v95["var"], es_95=v95["es"], normal_var_99=S.var_es_normal(math.expm1(bl["mean"]), sigma_1y)["var"])
    L.put(25, S.gbm_quantiles(price, bl["mean"] - q, sigma_1y, 1.0, [0.5])["0.5"],
          note="median price under plain geometric Brownian motion (for comparison)",
          **S.gbm_quantiles(price, bl["mean"] - q, sigma_1y, 1.0, [0.1, 0.9]))
    # evaluation (market-level) equations, referenced on each page
    for n, key in ((33, "r2_oos"), (57, "band_80"), (58, "pinball"), (59, "long_short"), (60, "ic")):
        L.put(n, None, status="market level", note="see the market's model track record")

    # ---------------- Eq 63-66: trading costs, short-horizon signals and forecasts
    spread = MS.spread_estimate(px["high"], px["low"], px["close"], meta["market"], etp=etp)
    # Eq 77: results calendar and results-day risk
    ev_dates = EV.trusted_dates(bundle.get("events"))
    evv = EV.event_variance(r, ev_dates) if ev_dates else {"ok": False}
    nxt, early = None, None                     # early: a notice before the results (only US companies' forms mix the two)
    if ev_dates and (bundle.get("events") or {}).get("source") == EV.TRUSTED_SOURCES[0]:
        filed = fund.loc[fund["source"] == "SEC EDGAR", "available"] if fund is not None and len(fund) else None      # the days of forms 10-Q and 10-K
        nxt, early = EV.next_events(ev_dates, px.index[-1], filed)
    elif ev_dates:
        nxt = EV.next_results_date(ev_dates, px.index[-1])
    tdays = trading_days(px.index[-1].date(), nxt.date(), meta["market"]) if nxt is not None else None
    # the forecast's extra variance belongs to the first of the two days: the price moves on both
    soon = trading_days(px.index[-1].date(), early.date(), meta["market"]) if early is not None else tdays
    event = {"next_date": str(nxt.date()) if nxt is not None else None, "days": soon, "results_days": tdays,
             "notice_date": str(early.date()) if early is not None else None,
             "jump_var": evv.get("jump_var") if evv.get("ok") else None, "ratio": evv.get("ratio"),
             "n_events": evv.get("n_events")}
    if is_etf:
        L.put(77, status="not applicable", note="ETFs do not announce company results")
    elif evv.get("ok") or nxt is not None:
        L.put(77, evv.get("ratio"), note=(f"results days move {evv['ratio']:.1f}x the normal variance; " if evv.get("ok") else "")
              + (f"next results expected around {nxt.date()} ({(bundle.get('events') or {}).get('source', '')})" if nxt is not None else ""),
              status="used")
    elif meta["market"] == "US" and (meta.get("reporting_currency") or "USD") != "USD" or meta.get("foreign_filer"):
        L.put(77, status="not applicable", note="foreign company listed in the US: it files its results as general "
              "reports (form 6-K), so the results dates can't be picked out reliably")
    else:
        L.na(77, "no results-announcement dates available")
    st = guard(lambda: short_term(meta["id"], meta["market"], price, rf, re_capm, var_1y, garch_t, gjr, har, ew, jumps,
                                  spread, None if is_etf else ctx.get("short_model"), n_paths=min(config.MC_PATHS, 20000), event=event,
                                  log_returns=r.values, stamp_duty=stamp, vol_weights=vol_w, backtest=backtest,
                                  iv_near=ctx.get("iv"), dip=dip, gaps=gaps,
                                  shocks=base.get("std_resid") if base.get("ok") else None,
                                  extra_vol={"vix_beta": ib["var_daily_now"]} if ib and ib.get("ok") else None), "short-term")
    if st and "sim" in st:
        st["sim"]["year"] = sim_year          # the 1-year forecast's own simulation, for the website's simulator
    rcal = (st or {}).get("range_calibration") or {}
    rc1 = ((st or {}).get("range_check") or {}).get("1") or {}
    if rcal and rc1.get("calibration_test"):
        t = rc1["calibration_test"]
        L.put(87, rcal.get("1"), note="factor applied to the next-day range (1 = no change), learned from this security's own "
              "past test windows", factor_1w=rcal.get("5"), test_windows=t["n"],
              later_half_inside_raw=t["raw"]["inside"] / t["n"] if t["n"] else None,
              later_half_inside_calibrated=t["calibrated"]["inside"] / t["n"] if t["n"] else None)
    else:
        L.na(87, "needs the out-of-sample range test (3 years of prices)")
    cost = st["round_trip_cost"] if st else MS.round_trip_cost(meta["market"], spread, stamp)
    L.put(63, cost, note=f"round-trip trading cost: spread {spread:.3%} (Corwin-Schultz, floored at one price step) + fees"
          + ("" if stamp or meta["market"] != "HK" else " (no stamp duty)"),
          spread=spread, fees_per_side=MS.fees_per_side(meta["market"], stamp))
    if base.get("ok"):
        L.put(82, len(base["std_resid"]), note="short-term paths are driven by this many of the stock's own past standardized daily shocks "
              "(filtered historical simulation), so their shape is the stock's real one", model=base.get("kind"))
    else:
        L.na(82, "no volatility model fitted, so Student-t shocks are used instead")
    mx = (st or {}).get("margin_example")
    if mx:
        L.put(79, mx["p_simulated"], note=f"chance of a margin call within {mx['days']} trading days at {mx['leverage']:g}x leverage "
              f"(maintenance margin {mx['maintenance']:.0%}), from the lowest point of each simulated path",
              closed_form_normal=mx["p_closed_form"], call_level=margin_call_level(mx["leverage"], mx["maintenance"]) - 1)
    else:
        L.na(79, "short-term simulation unavailable")
    # Eq 80: daily-reset leverage drag ("volatility decay") of leveraged and inverse funds
    if is_etf and li and lev is not None:
        drag = (1 - 1 / lev) / 2 * var_1y
        out["etf"].update(decay_1y=-math.expm1(-drag), decay_1m=-math.expm1(-drag * 21 / 252))
        L.put(80, out["etf"]["decay_1y"], note=f"{lev:+g}x daily fund: loss over a year from daily resetting alone if the index ends flat "
              "with its usual ups and downs", per_month=out["etf"]["decay_1m"], leverage=lev, volatility_1y=sigma_1y)
    elif is_etf and li:
        L.na(80, "leverage factor could not be read from the product name")
    else:
        L.put(80, status="not applicable", note="only for leveraged and inverse funds")
    # Eq 81: time-series momentum (Moskowitz, Ooi & Pedersen 2012): own 12-month excess return and its sign
    if len(adj) > 253:
        r12 = float(adj.iloc[-1] / adj.iloc[-253] - 1)
        L.put(81, r12 - rf, note="last 12 months' return minus cash" + (" (used in the ETF scorecard)" if is_etf
              else " (stocks use the cross-sectional momentum of Eq 18 instead)"), signal=1.0 if r12 > rf else -1.0,
              vol_scaled_position=min(0.40 / sigma_1y, 2.0) if sigma_1y > 0 else None)
    else:
        L.na(81, "less than a year of prices")
    L.put(64, MS.max_daily_return(r), note="largest daily return in the last month")
    L.put(65, MS.high_52w_ratio(px["close"]), note="price as a share of its 52-week high")
    # Eq 84: historical stress tests (the way regulators' bank stress tests ask about repeats of real crises)
    stress = STRESS.stress_tests(adj, ctx["index_ret"], bb.get("beta_raw"), meta["market"])
    out["stress"] = stress
    if stress:
        worst = min(stress, key=lambda x: x["this"])
        L.put(84, worst["this"], note=f"worst of {len(stress)} past crises: {worst['scenario']} ({worst['kind']}; the market "
              f"{worst['market']:+.0%})", **{x["scenario"]: x["this"] for x in stress})
    else:
        L.na(84, "no crisis window overlaps the available prices")
    # Eq 85: Basel FRTB expected shortfall (97.5%, 10 trading days) from the short-term simulation
    fr_es = (st or {}).get("frtb") or {}
    if fr_es.get("es975_10d") is not None:
        L.put(85, fr_es["es975_10d"], note="average loss in the worst 2.5% of 10-trading-day periods (the measure banks use "
              "for trading-book capital under the Basel rules)", es_975_1d=fr_es.get("es975_1d"))
    else:
        L.na(85, "short-term simulation unavailable")
    # Eq 86: how much of the risk is market-wide versus company-specific (Barra-style split)
    corr = bb.get("corr")
    sys_share = fr["r2"] if fr and fr.get("ok") and np.isfinite(fr.get("r2", np.nan)) else (corr**2 if corr is not None and np.isfinite(corr) else np.nan)
    if np.isfinite(sys_share):
        out["risk_split"] = {"systematic": float(sys_share), "market_only": float(corr**2) if corr is not None and np.isfinite(corr) else None,
                             "specific": float(1 - sys_share), "model": "factor model" if fr and fr.get("ok") else "market model"}
        L.put(86, sys_share, note=f"share of its ups and downs explained by the whole market{' and broad investing styles' if fr and fr.get('ok') else ''}; "
              f"the other {1 - sys_share:.0%} is specific to it and shrinks when money is spread over many holdings",
              market_only=out["risk_split"]["market_only"], specific=1 - sys_share)
    else:
        L.na(86, "not enough overlapping prices with the market index")
    # Eq 72-76: short-term and report signals for this stock (their predictive weight is decided in the weekly model)
    o_, c_ = px["open"] * ohlc_f, px["close"] * ohlc_f
    L.put(72, float(np.log(o_ / c_.shift(1)).iloc[-21:].sum()), note="sum of overnight returns over the last month",
          daytime=float(np.log(c_ / o_).iloc[-21:].sum()))
    L.put(73, None, status="market level", note="sector momentum and within-sector reversal are computed across all stocks in the weekly model")
    mret = adj.resample("ME").last().pct_change().dropna()
    nm = (px.index[-1] + pd.Timedelta(days=15)).month
    same = mret[(mret.index.month == nm) & (mret.index.year < px.index[-1].year)]
    L.put(74, float(same.mean()) if len(same) >= 3 else None, status="used" if len(same) >= 3 else "not applicable",
          note=f"average return in calendar month {nm} over {len(same)} past years" if len(same) >= 3
          else f"listed too recently: needs the same calendar month in at least 3 past years ({len(same)} so far)")
    gt = EV.growth_table(fund) if not is_etf else pd.DataFrame()
    if is_etf:
        L.put(75, status="not applicable", note=ETF_NA)
        L.put(76, status="not applicable", note=ETF_NA)
    elif len(gt):
        lg = gt.sort_values("available").iloc[-1]
        L.put(75, lg["net_issuance"], note="change in shares outstanding vs a year earlier (log)")
        # no percentage after a loss, and none at the limit of 300%: the page says those in words (latest_change below)
        plain_pct = lg["earn_before"] > 0 and lg["earn_growth"] < 3 and lg["earn_now"] >= 0
        L.put(76, lg["rev_growth"], note="revenue growth vs the same period last year", earnings_growth=lg["earn_growth"] if plain_pct else None,
              margin_change=lg["margin_chg"])
    else:
        L.na(75, "not enough reported periods")
        L.na(76, "not enough reported periods")
    out["financials"] = {} if is_etf else (guard(lambda: FIN.summary(fund, bundle.get("texts", []), bundle.get("events"), fx), "financials") or {})
    mlp_w = (ev_m.get("bates_granger_weights") or {}).get("mlp")
    L.put(66, mlp_w, note="weight the neural network earned in the 1-year model (out-of-sample accuracy)")
    for n in (67, 68, 69, 70, 71):
        L.put(n, None, status="portfolio level", note="used on the 'Invest my money' page")

    exp_tr = mc["expected_total_return"]
    out["sector"] = meta.get("sector")
    out["sector_source"] = meta.get("sector_source")
    out["short_term"] = st
    out["forecast"] = {
        "horizon": "1 year", "n_paths": mc["n_paths"], "expected_total_return": exp_tr, "expected_price_return": mc["expected_price_return"],
        "median_total_return": mc["median_total_return"], "expected_price": mc["expected_price"],
        "price_quantiles": mc["price_quantiles"], "prob_price_up": mc["prob_price_up"], "prob_beat_cash": p_beat_cash,
        "dividend_yield": divs_1y / price if price > 0 else 0.0, "risk_free": rf, "volatility": vol_combo,
        "var_95": v95["var"], "es_95": v95["es"], "var_99": v99["var"], "es_99": v99["es"],
        "max_drawdown_median": mc["max_drawdown_median"], "max_drawdown_p10": mc["max_drawdown_p10"],
        "fan": mc["fan"], "posterior_log_mean": bl["mean"], "posterior_var_of_mean": bl["var"],
        "prior_expected_return": re_capm, "alpha_cross_sectional": alpha, "view_weights": bl["weights"],
    }
    out["forecast"]["round_trip_cost"] = cost
    out["forecast"]["prob_net_gain"] = float(np.mean(tr > cost))  # same definition as the short horizons
    out["sizing_inputs"] = {
        "mu_excess": exp_tr - cost - rf,  # after one round trip of trading costs
        "sigma2": float(np.var(tr)),
        "param_var": float(bl["var"]),
        "es99": v99["es"],
        "adv_value": adv_value,
        "price": price,
        "lot_size": int(meta.get("board_lot") or 1),
    }
    out["sizing_by_horizon"] = {"252": {k: out["sizing_inputs"][k] for k in ("mu_excess", "sigma2", "param_var", "es99")}}
    if st:
        for hk, hv in st["horizons"].items():
            out["sizing_by_horizon"][hk] = hv["sizing"]
    out["signals"] = {"momentum_12_1": _f(mom), "beta": _f(beta_adj), "volatility_1y": sigma_1y,
                      "percentiles": live.get("percentiles", {}), **trend_signals(px)}
    out["equations"] = L.items
    out["errors"] = errors
    out["report_info"] = bundle.get("report_info", {})
    return out
