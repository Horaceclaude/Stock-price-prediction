"""Nightly pipeline: download -> panel -> cross-sectional models -> per-stock forecasts -> website data.

    python -m engine.run --phase phase1 --budget-minutes 300

No AI service is called anywhere: this is plain numerical Python that runs on GitHub Actions.
"""
from __future__ import annotations

import argparse
import gzip
import json
import logging
import math
import os
import shutil
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .data import filings as FIL
from .data import fundamentals as F
from .data import macro
from .data.http import Http
from .data.prices import clean_prices, price_history
from .data.universe import build_universe
from .keep import Kept, kept
from .equations import quality as Q
from .equations import valuation as V
from .data import sectors
from .equations import microstructure as MS
from .pipeline import allocate
from .pipeline import analyze as A
from .pipeline import charts as CH
from .pipeline import collect as COL
from .pipeline import experts as EXP
from .pipeline import facts as FACTS
from .pipeline import quick as QK
from .pipeline import quickscore as QS
from .pipeline import scoreboard as SB
from .pipeline import models as M
from .pipeline import panel as P
from .pipeline import score as SC
from .spread import spread

log = logging.getLogger("engine")
INDEX = {"US": ("^GSPC", "S&P 500"), "HK": ("^HSI", "Hang Seng Index")}
VOL_INDEX = {"US": ("^VIX", "VIX"), "HK": ("^VHSI", "VHSI")}
HOME = {"US": "United States", "HK": "Hong Kong"}


def jdump(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)

    def default(o):
        if isinstance(o, (np.floating,)):
            return None if not np.isfinite(o) else float(o)
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        if isinstance(o, (pd.Timestamp, datetime, date)):
            return str(o)[:10]
        if isinstance(o, np.ndarray):
            return o.tolist()
        return str(o)

    def clean(o):
        if isinstance(o, float):
            return o if math.isfinite(o) else None
        if isinstance(o, dict):
            return {str(k): clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        return o

    with open(path, "w") as fh:
        json.dump(clean(obj), fh, default=default, separators=(",", ":"))


# ------------------------------------------------------------------ market context
def monthly_rf(http: Http, us_factors: pd.DataFrame | None) -> dict:
    out = {}
    if us_factors is not None and "RF" in us_factors:
        rf_m = (1 + us_factors["RF"]).groupby(us_factors.index.to_period("M")).prod() - 1
        rf_a = (1 + rf_m) ** 12 - 1
        rf_a.index = rf_a.index.to_timestamp() + pd.offsets.MonthEnd(0)
        out["US"] = rf_a
    h = macro.hkma_rates(http, pages=6)
    if h is not None and ("hibor", "ir_1m") in h:
        s = h[("hibor", "ir_1m")].dropna()
        hk = s.groupby(s.index.to_period("M")).last()
        hk.index = hk.index.to_timestamp() + pd.offsets.MonthEnd(0)
        out["HK"] = hk
    return out


def fx_series(http: Http, frm: str, to: str) -> pd.Series | None:
    if not frm or not to or frm == to:
        return None
    df = price_history(http, f"{frm}{to}=X")
    if df is not None and len(df):
        return df["close"]
    if (frm, to) == ("USD", "HKD"):
        return pd.Series(7.8, index=pd.date_range("2000-01-01", periods=2, freq="D"))
    return None


def market_aggregates(bundles: list[dict], fx_now: dict, market: str, rf: float, damo: dict) -> dict:
    """Implied ERP (Eq 40), peer multiples (Eq 10), peer ROE (Eq 37), median fair-value gap."""
    rows = []
    for b in bundles:
        cur, prev, _ = A.latest_fy(b["fund"])
        if not cur:
            continue
        fx = fx_now.get(b["meta"]["id"], 1.0)
        px = float(b["prices"]["close"].iloc[-1])
        sh = b["fund"]["shares_outstanding"].dropna()
        if sh.empty:
            continue
        mcap = px * float(sh.iloc[-1])
        fin = A.is_financial(b["meta"], cur)
        g = lambda k: cur.get(k, np.nan) * fx  # noqa: E731
        eq_avg = np.nanmean([cur.get("equity", np.nan), prev.get("equity", np.nan)]) * fx
        ebitda = g("operating_income") + (g("da") if np.isfinite(g("da")) else 0)
        rows.append({"group": A.peer_group(b["meta"], fin), "financial": fin, "mcap": mcap, "ni": g("net_income"),
                     "equity": g("equity"), "eq_avg": eq_avg, "divs": g("dividends_paid"), "buybacks": g("buybacks"),
                     "ev": mcap + (np.nan_to_num(g("total_debt")) - np.nan_to_num(g("cash"))), "ebitda": ebitda})
    df = pd.DataFrame(rows)
    out = {"peer_multiples": {}, "roe_star": {}}
    if df.empty:
        out["peer_multiples"]["_market"] = {}
        out["roe_star"]["_market"] = 0.10
        out["erp"] = damo.get(HOME[market], {}).get("erp") or 0.05
        out["erp_note"] = "Damodaran (fallback: no fundamentals)"
        return out
    df["pe"] = np.where(df["ni"] > 0, df["mcap"] / df["ni"], np.nan)
    df["ev_ebitda"] = np.where(df["ebitda"] > 0, df["ev"] / df["ebitda"], np.nan)
    df["pb"] = np.where(df["equity"] > 0, df["mcap"] / df["equity"], np.nan)
    df["roe"] = np.where(df["eq_avg"] > 0, df["ni"] / df["eq_avg"], np.nan)
    for name, g in list(df.groupby("group")) + [("_market", df)]:
        if len(g) < 8 and name != "_market":
            continue
        out["peer_multiples"][name] = {k: float(g[k].clip(upper=g[k].quantile(0.95)).median())
                                       for k in ("pe", "ev_ebitda", "pb") if g[k].notna().sum() >= 5}
        out["roe_star"][name] = float(g["roe"].clip(-0.5, 0.6).median())
    out["pb_roe"] = warranted_pb_fits(df)
    # Eq 40: implied ERP from the aggregate cash yield of the covered market
    cap = df["mcap"].sum()
    cash_yield = (df["divs"].clip(lower=0).fillna(0).sum() + df["buybacks"].clip(lower=0).fillna(0).sum()) / cap
    ni = df["ni"].sum()
    payout = min(1.0, (df["divs"].clip(lower=0).fillna(0).sum() + df["buybacks"].clip(lower=0).fillna(0).sum()) / ni) if ni > 0 else 1.0
    g_hi = float(np.clip(ni / df["equity"].clip(lower=0).sum() * (1 - payout), 0.0, 0.10)) if df["equity"].sum() > 0 else 0.03
    res = V.implied_erp(cash_yield, g_hi, min(rf, config.TERMINAL_GROWTH_CAP), rf)
    damo_erp = damo.get(HOME[market], {}).get("erp")
    if res.get("ok") and 0.03 <= res["erp"] <= 0.09:
        out["erp"] = float(res["erp"])
        out["erp_note"] = (f"implied from {len(df)} covered companies: cash yield {cash_yield:.2%}, "
                           f"growth {g_hi:.1%} for 5 years then {min(rf, config.TERMINAL_GROWTH_CAP):.1%}")
    else:
        out["erp"] = float(damo_erp or 0.05)
        out["erp_note"] = "Damodaran's published estimate (own implied ERP out of plausible range)"
    out["erp_damodaran"] = damo_erp
    out["n_companies"] = int(len(df))
    return out


def hvz_panel(bundles: list[dict], fx_now: dict) -> dict:
    rows = []
    for b in bundles:
        fund = b["fund"]
        fy = fund[fund["ptype"] == "FY"].sort_values("period_end") if len(fund) else fund
        if len(fy) < 2:
            continue
        fx = fx_now.get(b["meta"]["id"], 1.0)
        close = b["prices"]["close"]
        for _, r in fy.iterrows():
            pxe = close.asof(r["period_end"]) if len(close) else np.nan
            sh = r.get("shares_outstanding", np.nan)
            ev = pxe * sh / fx + np.nan_to_num(r.get("total_debt", 0)) - np.nan_to_num(r.get("cash", 0)) if np.isfinite(pxe) and np.isfinite(sh) else np.nan
            e = r.get("net_income", np.nan)
            d = r.get("dividends_paid", np.nan)
            rows.append({"id": b["meta"]["id"], "year": r["period_end"].year, "ev": ev * fx,
                         "assets": r.get("total_assets", np.nan) * fx, "dividends": np.nan_to_num(d) * fx,
                         "div_payer": float(np.isfinite(d) and d > 0), "earnings": e * fx,
                         "neg_e": float(e < 0) if np.isfinite(e) else np.nan,
                         "accruals": (e - r.get("cfo", np.nan)) * fx})
    df = pd.DataFrame(rows)
    if df.empty:
        return {"ok": False}
    df = df.drop_duplicates(["id", "year"], keep="last")
    return Q.hvz_fit(df)


# ------------------------------------------------------------------ worker
def _analyze_one(args):
    """One security's analysis. Its slow models are used again when their input hasn't changed (engine/keep.py)."""
    with Kept(args[0]["meta"]["id"]) as store:
        res = _analyze(args)
    return res, store.hits, store.misses


def _analyze(args):
    bundle, ctx, mm = args
    ctx = dict(ctx)
    ctx["market_model"] = mm
    try:
        res = A.analyze(bundle, ctx)
        res["scorecard"] = SC.scorecard(res, mm)
        return res
    except Exception as exc:  # pragma: no cover
        import traceback
        return {"id": bundle["meta"]["id"], "failed": f"{exc}\n{traceback.format_exc()[-1500:]}"}


def panel_rows(f, todo: list[tuple], workers: int, what: str) -> list[pd.DataFrame]:
    """f(bundle, ...) for every security on all cores, in their order; one that fails is reported and left out."""
    def one(x):
        try:
            return f(*x)
        except Exception as exc:  # noqa: BLE001
            return f"{exc}"
    out = spread(one, todo, workers)
    for x, r in zip(todo, out):
        if isinstance(r, str):
            log.warning("%s %s failed: %s", what, x[0]["meta"]["id"], r)
    return [r for r in out if not isinstance(r, str)]


def market_model(f, panel: pd.DataFrame, m: str, x) -> dict:
    """One market's model from its own rows. When they are the same as last time (the other market closed), so is the result."""
    with Kept(f"{f.__name__} {m}") as store:
        out = kept(f)(panel[panel["market"] == m].reset_index(drop=True), m, x)
        log.info("%s %s: %s", m, f.__name__, "same input as before, result used again" if store.hits else "worked out")
    return out


# ------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default=config.PHASE, choices=list(config.PHASE_SIZES))
    ap.add_argument("--markets", default="US,HK")
    ap.add_argument("--budget-minutes", type=float, default=300)
    ap.add_argument("--collect-share", type=float, default=0.55, help="share of the budget for downloading")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2)))
    ap.add_argument("--max-new-pdfs", type=int, default=4)
    ap.add_argument("--collect-markets", default="",
                    help="re-collect company data only for these markets (e.g. HK after the Hong Kong close); every "
                         "market's prices are still brought up to its latest close")
    ap.add_argument("--max-age", type=float, default=18, help="read a company's data again when it is older than this many hours; 0: all of it")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    t0 = time.time()
    budget = a.budget_minutes * 60
    markets = tuple(m.strip() for m in a.markets.split(",") if m.strip())
    http = Http()
    log.info("phase=%s markets=%s SEC configured=%s", a.phase, markets, bool(config.SEC_CONTACT_EMAIL))

    rf = macro.risk_free(http)
    damo = macro.damodaran_country_risk(http)
    us_f = macro.factors_us_daily(http) if "US" in markets else None
    ap_f = macro.factors_apxj_monthly(http) if "HK" in markets else None
    rf_m = monthly_rf(http, us_f)
    idx_ret = {}
    implied = {}   # the options market's 30-day volatility forecast for the whole market (Eq 27 per stock)
    for m in markets:
        ix = price_history(http, INDEX[m][0])
        idx_ret[m] = np.log(ix["adjclose"] / ix["adjclose"].shift(1)).dropna() if ix is not None else pd.Series(dtype=float)
        vsym, vname = VOL_INDEX[m]
        vx = price_history(http, vsym)
        if vx is not None and len(vx) > 250:
            implied[m] = (vx["close"] / 100.0).rename(vname)
        log.info("%s volatility index %s: %s", m, vsym, "ok" if m in implied else "not available")

    uni = build_universe(http, a.phase, markets)
    uni = uni.drop_duplicates("id").reset_index(drop=True) if len(uni) else uni
    log.info("universe candidates: %d", len(uni))
    mw = COL.market_wide(http, markets)

    # ---------------- 1. collect (oldest bundles first, within the time budget)
    uni["age"] = [0 if COL.bundle_is_fresh(i, a.max_age) else 1 for i in uni["id"]]
    collected = skipped = 0
    only = {m.strip() for m in a.collect_markets.split(",") if m.strip()}
    for row in uni.sort_values("age", ascending=False).to_dict("records"):
        if COL.bundle_is_fresh(row["id"], a.max_age):
            continue
        if only and row.get("market") not in only and COL.bundle_path(row["id"]).exists():
            continue   # its own market's update re-collects it; its prices are refreshed below
        if time.time() - t0 > budget * a.collect_share:
            skipped += 1
            continue
        try:
            if COL.collect_stock(http, row, a.max_new_pdfs) is not None:
                collected += 1
        except Exception as exc:
            log.warning("collect %s failed: %s", row["id"], exc)
    log.info("collected %d bundles (%d left for the next run) in %.0fs", collected, skipped, time.time() - t0)
    empties = {k: v for k, v in F._DIAG.items() if k.endswith("_empty")}
    if empties:
        log.info("Yahoo statements with no figures at all (not cached; retried next run): %s", empties)

    bundles = [b for b in (COL.load_bundle(i) for i in uni["id"]) if b is not None]
    late = set(uni.loc[uni["late"], "id"])
    place = {i: k for k, i in enumerate(uni.loc[(uni["market"] == "US") & ~uni["is_etf"] & ~uni["late"] & uni["cik"].notna(), "id"], 1)}
    for b in bundles:
        b["meta"]["sec_place"], b["meta"]["late"] = place.get(b["meta"]["id"]), b["meta"]["id"] in late
    COL.by_order(bundles)
    # prices up to each market's latest close, however recent the rest of a bundle is (runs follow each close)
    far = COL.out_of_reach(bundles, {m: config.PHASE_SIZES[a.phase][m] for m in markets})
    px_stats = COL.refresh_prices(http, bundles, deadline=t0 + budget * 0.75, skip=far)
    log.info("daily prices after the latest close: %s", px_stats)
    try:
        log.info("days without trading taken out, and volumes that aren't known (names per day; single: all other days): %s", COL.settle_prices(bundles))
    except Exception as exc:  # noqa: BLE001  (the prices as downloaded stay)
        log.warning("volumes not checked: %s", exc)
    # Hong Kong: the exchange's own prices, as far as they can be read; missing or wrong days are repaired
    if "HK" in markets:
        try:
            prev = Path(config.STORE) / "site_data" / "filings.json"
            chk = COL.check_hk_prices(http, bundles, announced=(json.loads(prev.read_text()).get("changes") or {}) if prev.exists() else None)
            log.info("Hong Kong prices checked against the exchange's own (%d days, %d of them kept with the code; last %s; %d days asked "
                     "for): %d days equal, %d corrected, %d added in %d securities; not comparable: %s", len(chk["days"]), chk["saved"],
                     (chk["days"] or ["none"])[-1], chk["asked"], chk["equal"], chk["corrected"], chk["added"], len(chk["repaired"]),
                     chk["unclear"][:20])
            log.info("older prices brought to the scale after a rights issue or a gift, or a dividend added that the price source missed: %s", chk["scaled"])
        except Exception as exc:  # noqa: BLE001  (the prices as downloaded stay)
            log.warning("Hong Kong prices not checked: %s", exc)
    # tonight's universe decides what each security is (a cached bundle may predate a change, e.g. ETF tags)
    rowmap = uni.set_index("id").to_dict("index")
    for b in bundles:
        row = rowmap.get(b["meta"]["id"], {})
        for k in ("is_etf", "etf_category", "leverage", "leveraged_inverse", "covered_call", "stamp_duty", "board_lot"):
            v = row.get(k)
            if v is not None and not (isinstance(v, float) and np.isnan(v)):
                b["meta"][k] = v
        b["meta"]["is_etf"] = bool(b["meta"].get("is_etf"))
        # remove obvious data errors (mixed-in prices of another trading counter, unadjusted splits)
        kind = ("li" if b["meta"].get("leveraged_inverse") else "etf") if b["meta"]["is_etf"] else "stock"
        b["prices"], b["meta"]["price_cleaning"] = clean_prices(b["prices"], kind)
    changed = {b["meta"]["id"]: q for b in bundles if (q := b["meta"]["price_cleaning"]).get("splits") or q.get("broken") or q.get("history_cut")}
    if changed:
        log.info("price histories with a break: %s", changed)
    bundles = [b for b in bundles if not b["meta"]["price_cleaning"].get("broken")]

    # phase cut: keep the largest companies by market value, and the most traded ETFs; a name on the site doesn't leave for a small difference
    def adv_of(b):
        px = b["prices"]
        v = float((px["close"] * px["volume"]).iloc[-20:].mean())
        return v if np.isfinite(v) else 0.0
    log.info("company values against the SEC's order by size (billion US$): %s", COL.by_order(bundles))
    now, held = COL.on_site(config.STORE)
    keep = []
    for m in markets:
        mb = [b for b in bundles if b["meta"]["market"] == m]
        keep += COL.pick([b for b in mb if not b["meta"]["is_etf"]], config.PHASE_SIZES[a.phase][m], COL.rank_value, now, held)
        keep += COL.pick([b for b in mb if b["meta"]["is_etf"] and adv_of(b) > 0], config.ETF_SIZES[a.phase][m], adv_of, now, held)
    chosen, here = {b["meta"]["id"] for b in keep}, {i for i in now if i[:2] in markets}
    log.info("names new on the site: %s; gone: %s; Buys of the last weeks that aren't there: %s", sorted(chosen - now), sorted(here - chosen), sorted(i for i in held if i[:2] in markets and i not in chosen))
    bundles = keep
    stocks_only = [b for b in bundles if not b["meta"]["is_etf"]]
    log.info("analyzing %d securities (%d ETFs)", len(bundles), len(bundles) - len(stocks_only))
    lost_days = COL.price_gaps(bundles)
    if lost_days:
        log.warning("trading days that many price histories lack: %s", lost_days)

    # official company news of the last weeks (SEC filings, HKEXnews announcements): keeps the results calendar current
    # and tells the quick-trade score whether a fall came with company news. It never stops the run.
    filings: dict = {}
    try:
        prev = Path(config.STORE) / "site_data" / "filings.json"
        filings = FIL.collect(http, [{k: b["meta"].get(k) for k in ("id", "market", "is_etf", "cik", "hk_code")} for b in bundles],
                              old=json.loads(prev.read_text()) if prev.exists() else None)
        for b in bundles:                         # announced changes that the older prices are corrected for: the quick-trade score needs to know
            done = {d: f for d, f, what in b["meta"].get("price_changes") or [] if what in ("scaled", "done")}
            for q in (filings.get("changes") or {}).get(b["meta"]["id"], []):
                if q["x"] in done:
                    q["f"] = done[q["x"]]
                if q["x"] > str(b["prices"].index[-1].date()) and np.isfinite(count := FACTS.share_count(b.get("fund"))):
                    q["s"] = count                # the share count before it: facts.old_count
        days = filings.pop("results", {})
        for b in stocks_only:
            b["events"] = FIL.merge_results(b.get("events"), days.get(b["meta"]["id"], []), b["meta"]["market"])
        log.info("official company news read for %s stocks, %d with news in the last %d days; not read: %s (%.0fs)",
                 filings["read"], len(filings["securities"]), filings["window_days"],
                 {k: len(v) for k, v in filings["missed"].items()}, time.time() - t0)
    except Exception as exc:
        log.warning("official company news not read: %s", exc)

    # FX: reporting currency -> trading currency
    fx_hist, fx_now = {}, {}
    for b in bundles:
        rep = b["fund"]["currency"].dropna().iloc[-1] if len(b.get("fund", [])) and b["fund"]["currency"].notna().any() else None
        trd = b["meta"].get("price_currency") or b["meta"].get("trading_currency")
        key = (rep, trd)
        if key not in fx_hist:
            fx_hist[key] = fx_series(http, rep, trd)
        s = fx_hist[key]
        b["meta"]["reporting_currency"] = rep
        fx_now[b["meta"]["id"]] = float(s.iloc[-1]) if s is not None and len(s) else 1.0
        if b["meta"]["is_etf"]:
            b["meta"]["sector"] = "ETF: " + str(b["meta"].get("etf_category") or "other")
            b["meta"]["sector_source"] = "fund category"
            b["meta"]["country_of_risk"] = HOME[b["meta"]["market"]]
            continue
        if b["meta"]["market"] == "HK":
            b["meta"]["country_of_risk"] = "China" if rep == "CNY" else "Hong Kong"
        else:
            c = (b["meta"].get("country") or "").strip()
            b["meta"]["country_of_risk"] = "United States" if not c or len(c) == 2 or c in ("DE", "NY", "CA") else c
        # sector labels: official SIC code for US; estimated from the results announcement for HK
        if b["meta"]["market"] == "US":
            sec, b["meta"]["sector_source"] = sectors.us_sector(b["meta"].get("sic"), b["meta"].get("symbol", ""))
            b["meta"]["sector"] = sec or "Mixed / unclear"
        else:
            ri = b.get("report_info") or {}
            if ri.get("sector"):
                b["meta"]["sector"], b["meta"]["sector_source"] = ri["sector"], "estimated from results announcement"
            else:
                sec, _ = sectors.hk_sector(b["meta"].get("name", ""), None, bool(b["meta"].get("is_reit")))
                b["meta"]["sector"], b["meta"]["sector_source"] = sec or "Mixed / unclear", "estimated from company name"
            A.accounts_decide_sector(b["meta"], A.latest_fy(b["fund"])[0])

    # a share count that can't be right, or a US receipt that stands for an unknown number of shares: no company value tonight. Before
    # everything that compares companies, so a wrong value can't reach its peers either
    for b in stocks_only:
        FACTS.check_share_count(b, A.latest_fy(b["fund"])[0], fx_now[b["meta"]["id"]], (filings.get("changes") or {}).get(b["meta"]["id"]))
    log.info("company value not known (reason: companies): %s", {w: [b["meta"]["id"] for b in stocks_only if b["meta"]["value_unknown"] == w]
                                                                 for w in ("receipt", "absurd", "order", "change")})

    # the charts' 5-minute bars need one paced request per name (10 minutes in all); they arrive while the models work
    ahead = CH.fetch_ahead([b["meta"].get("yahoo") for b in bundles], until=t0 + budget - 10 * 60)

    # per-stock information series
    def insider_for(b):
        if b["meta"]["is_etf"]:
            return None
        if b["meta"]["market"] == "US":
            ins = mw.get("us_insider", pd.DataFrame())
            if len(ins) and b["meta"].get("cik"):
                g = ins[ins["cik"] == int(b["meta"]["cik"])]
                return g.groupby("month")[["buy_shares", "sell_shares"]].sum().reset_index()
            return None
        ins = mw.get("hk_insider", pd.DataFrame())
        if len(ins):
            g = ins[ins["code"] == int(b["meta"]["hk_code"])].copy()
            if len(g):
                g["month"] = pd.to_datetime(g["date"]).dt.to_period("M").dt.to_timestamp() + pd.offsets.MonthEnd(0)
                piv = g.pivot_table(index="month", columns="side", values="shares", aggfunc="sum", fill_value=0)
                return pd.DataFrame({"month": piv.index, "buy_shares": piv.get("buy", 0.0),
                                     "sell_shares": piv.get("sell", 0.0)}).reset_index(drop=True)
        return None

    def short_for(b):
        if b["meta"]["market"] == "US":
            sv = mw.get("us_short_volume", pd.DataFrame())
            g = sv[sv["symbol"] == b["meta"]["symbol"]] if len(sv) else sv
            if len(g):
                return pd.Series([g["short_volume"].sum() / g["total_volume"].sum()], index=[g["date"].max()])
            return None
        adv = b["prices"]["volume"].rolling(20, min_periods=10).mean()
        return P.hk_short_series(int(b["meta"]["hk_code"]), mw.get("hk_short_positions"), adv)

    # ---------------- 2. panel
    ins_now, short_now, todo = {}, {}, []
    for b in bundles:
        ins, sh = insider_for(b), short_for(b)
        if b["meta"]["is_etf"]:  # ETFs are not part of the cross-sectional stock models
            if sh is not None and len(sh) and sh.notna().any():
                short_now[b["meta"]["id"]] = float(sh.dropna().iloc[-1])
            continue
        if ins is not None and len(ins):
            last = ins.set_index("month").sort_index()
            recent = last[last.index >= last.index.max() - pd.DateOffset(months=6)]
            from .equations import text_signals as TXT
            ins_now[b["meta"]["id"]] = TXT.net_purchase_ratio(recent["buy_shares"].sum(), recent["sell_shares"].sum())
        if sh is not None and len(sh):
            short_now[b["meta"]["id"]] = float(sh.dropna().iloc[-1]) if sh.notna().any() else np.nan
        rep = b["meta"].get("reporting_currency")
        trd = b["meta"].get("price_currency") or b["meta"].get("trading_currency")
        todo.append((b, idx_ret[b["meta"]["market"]], rf_m.get(b["meta"]["market"], pd.Series(dtype=float)), fx_hist.get((rep, trd)), ins, sh))
    frames = panel_rows(P.stock_panel, todo, a.workers, "panel")
    panel = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    log.info("panel rows: %d (%.0fs)", len(panel), time.time() - t0)
    # weekly panel for 1-day ... 1-month horizons, and each stock's round-trip trading cost (Eq 63)
    costs = {}
    for b in bundles:
        px = b["prices"]
        etp, stamp = MS.cost_flags(b["meta"])
        costs[b["meta"]["id"]] = MS.round_trip_cost(b["meta"]["market"], MS.spread_estimate(
            px["high"], px["low"], px["close"], b["meta"]["market"], etp=etp), stamp)
    sframes = panel_rows(P.short_panel, [(b, idx_ret[b["meta"]["market"]]) for b in stocks_only], a.workers, "short panel")
    spanel = pd.concat(sframes, ignore_index=True) if sframes else pd.DataFrame()
    log.info("weekly panel rows: %d (%.0fs)", len(spanel), time.time() - t0)

    # ---------------- 3. market models
    ctx_m, models, quick_inputs = {}, {}, {}
    for m in markets:
        mb = [b for b in stocks_only if b["meta"]["market"] == m]
        agg = market_aggregates(mb, fx_now, m, rf[m], damo)
        models[m] = market_model(M.run_market, panel, m, agg["erp"]) if len(panel) else {"status": "no data", "live": {}, "selected": []}
        hvz = hvz_panel(mb, fx_now)
        latest = panel[(panel["market"] == m)]
        med_gap = float(latest[latest["date"] == latest["date"].max()]["fv_gap"].median()) if len(latest) else 0.0
        if m == "US" and us_f is not None:
            fac, freq, cols, src = us_f, 252, ["MKT", "SMB", "HML", "RMW", "CMA", "WML"], "Fama-French 5 factors + momentum, US daily"
        else:
            fac, freq, cols, src = ap_f, 12, ["MKT", "SMB", "HML", "RMW", "CMA", "WML"], "Fama-French Asia Pacific ex Japan 5 factors + momentum, monthly"
        cols = [c for c in cols if fac is not None and c in fac.columns]
        premia = {c: float(fac[c].mean() * freq) for c in cols} if fac is not None else {}
        ctx_m[m] = {"rf": rf[m], "erp": agg["erp"], "erp_note": agg["erp_note"],
                    "crp": {k: v["crp"] for k, v in damo.items()}, "home_country": HOME[m],
                    "home_crp": damo.get(HOME[m], {}).get("crp", 0.0), "index_ret": idx_ret[m],
                    "index_name": INDEX[m][1], "factors": fac, "factor_freq": freq, "factor_cols": cols,
                    "factor_premia": premia, "factor_source": src, "roe_star": agg["roe_star"] or {"_market": 0.10},
                    "peer_multiples": agg["peer_multiples"] or {"_market": {}}, "pb_roe": agg.get("pb_roe") or {},
                    "hvz": hvz, "median_fv_gap": med_gap,
                    "short_note": ("FINRA short volume / total volume, last 20 days" if m == "US"
                                   else "days to cover: SFC short position / 20-day average volume"),
                    "implied_index": implied.get(m),
                    "insider_data_ok": bool(len(mw.get("us_insider" if m == "US" else "hk_insider", pd.DataFrame())))}
        models[m]["erp"] = agg["erp"]
        models[m]["erp_note"] = agg["erp_note"]
        models[m]["rf"] = rf[m]
        models[m]["rf_source"] = rf["source"].get(m)
        models[m]["hvz_r2"] = hvz.get("r2")
        log.info("%s model: %s, selected=%s", m, models[m].get("status"), models[m].get("selected"))
        sm = market_model(M.run_short_market, spanel, m, {k: v for k, v in costs.items() if k.startswith(m + ":")}) if len(spanel) else {"status": "no data", "horizons": {}}
        # today's signal values feed only the Quick score (Eq 90): keep them out of what every analysis worker gets
        quick_inputs[m] = {h: {"selected": hv.get("selected") or [], "live_z": hv.pop("live_z", {}),
                               "live_raw": hv.pop("live_raw", {}), "signs": hv.pop("signs", {})}
                           for h, hv in sm.get("horizons", {}).items()}
        ctx_m[m]["short_model"] = sm
        models[m]["short"] = {"status": sm.get("status"), "live_date": sm.get("live_date"),
                              "horizons": {h: {k: v for k, v in hv.items() if k != "live"} for h, hv in sm.get("horizons", {}).items()}}
        log.info("%s short-horizon models done (%.0fs)", m, time.time() - t0)

    iv_map = option_map(mw.get("hk_option_iv"))
    has_options = {f"HK:{c:04d}" for c in mw.get("hk_option_codes") or []}
    if any(b["meta"]["market"] == "HK" for b in bundles):
        log.info("HK option prices for %d of the %d securities on the site that have listed options",
                 sum(b["meta"]["id"] in iv_map for b in bundles), sum(b["meta"]["id"] in has_options for b in bundles))

    # ---------------- 4. per-stock analysis (parallel)
    jobs = []
    for b in bundles:
        m = b["meta"]["market"]
        ctx = dict(ctx_m[m])
        ctx.update({"fx": fx_now.get(b["meta"]["id"], 1.0), "hvz_fx": fx_now.get(b["meta"]["id"], 1.0),
                    "iv": iv_map.get(b["meta"]["id"]), "options_listed": b["meta"]["id"] in has_options, "insider_npr": ins_now.get(b["meta"]["id"]),
                    "short_ratio": short_now.get(b["meta"]["id"])})
        jobs.append((b, ctx, {k: v for k, v in models[m].items() if k not in ("ic_table",)}))
    done = spread(_analyze_one, jobs, a.workers)
    results = [r for r, _, _ in done]
    log.info("slow models: %d results used again because their input is the same as before, %d worked out", sum(x[1] for x in done), sum(x[2] for x in done))
    ok = [r for r in results if "failed" not in r]
    failed = [r for r in results if "failed" in r]
    for r in failed[:10]:
        log.warning("analysis failed %s: %s", r["id"], r["failed"][:500])
    log.info("analyzed %d ok, %d failed (%.0fs)", len(ok), len(failed), time.time() - t0)

    # Score fair value relative to each market's median gap, so a market-wide bias (e.g. persistent
    # holding-company discounts in Hong Kong) cannot earn valuation points on its own. Done for both value
    # methods: "cautious" (the default) and "growth-friendly", which visitors can choose on the site.
    for m in markets:
        for key, label in (("fair_value", "median_fair_value_gap"), ("fair_value_growth", "median_fair_value_gap_growth")):
            to_price = [math.log(r[key]["value"] / r["price"]) for r in ok
                        if r["market"] == m and (r.get(key) or {}).get("value") and r["price"] > 0]
            med = float(np.median(to_price)) if len(to_price) >= 10 else 0.0
            models[m][label] = med
            for r in ok:
                if r["market"] == m and (r.get(key) or {}).get("value"):
                    r[key]["upside_vs_market"] = math.exp(math.log(r[key]["value"] / r["price"]) - med) - 1
                    r[key]["market_median_gap"] = med
        for r in ok:
            if r["market"] == m:
                if (r.get("fair_value") or {}).get("value"):
                    r["scorecard"] = SC.scorecard(r, models[m])
                u = (r.get("scorecard") or {}).get("uncertainty") or {}
                if isinstance(r.get("equations"), dict) and u:
                    what = (" (an ETF has no value estimate: its yearly volatility)" if r.get("is_etf") else
                            " (no fair value: the two value parts counted as typical)" if u.get("parts", {}).get("market") is None else "")
                    r["equations"]["89"] = {"status": "used", "value": u.get("value"),
                                            "note": f"uncertainty rating: {u.get('level')}{what}", "detail": u.get("parts")}
                if not r.get("is_etf") and (r.get("fair_value_growth") or {}).get("value"):
                    r["scorecard_growth"] = SC.scorecard(r, models[m], "fair_value_growth")
        # "what growth does the price already assume?" is judged against the typical stock in the same way
        models[m]["median_implied_growth_excess"] = A.implied_growth_vs_market(ok, m)
    for m in markets:
        models[m]["range_accuracy"] = range_accuracy([r for r in ok if r["market"] == m])
    adj = {b["meta"]["id"]: b["prices"]["adjclose"] for b in bundles}
    # Eq 90: the Quick score, recalculated from today's data every night (never stops the run)
    for m in markets:
        try:
            models[m]["quick_score"] = quick_scores(ok, m, ctx_m[m].get("short_model") or {}, quick_inputs.get(m) or {},
                                                    adj, costs)
        except Exception as exc:  # noqa: BLE001
            log.warning("%s quick score failed: %s", m, exc)
    alloc = {}
    for m in markets:
        alloc[m] = allocate.build(ok, adj, m)
        # the same plans with the growth-friendly ratings
        alloc[m + "_growth"] = allocate.build([dict(r, scorecard=r.get("scorecard_growth") or r["scorecard"]) for r in ok], adj, m)
        log.info("%s portfolios built", m)
    try:
        board = SB.build(Path(config.STORE), adj, {r["id"]: (r.get("short_term") or {}).get("round_trip_cost") for r in ok})
    except Exception as exc:  # noqa: BLE001
        log.warning("live scoreboard failed: %s", exc)
        board = None
    export(ok, models, rf, http, markets, a.phase, t0, alloc, lost_days, board)
    # the official news list for the website (the last good copy when tonight's could not be read)
    if filings:
        jdump(filings, Path(config.BUILD) / "data" / "filings.json")
    else:
        prev = Path(config.STORE) / "site_data" / "filings.json"
        if prev.exists():
            shutil.copy(prev, Path(config.BUILD) / "data" / "filings.json")
    # chart data: daily bars from tonight's prices, then the last five days of 5-minute bars while time allows
    try:
        idx_px = {name: price_history(http, sym) for name, sym, m in (("_GSPC", "^GSPC", "US"), ("_HSI", "^HSI", "HK")) if m in markets}
        CH.write_chart_data(bundles, ok, Path(config.BUILD) / "data", http, t0 + budget - 10 * 60, idx_px, ahead)
    except Exception as exc:  # noqa: BLE001
        log.warning("chart data step failed: %s", exc)
    # expert videos: what professional YouTube channels said about these securities (never stops the run)
    try:
        ex = EXP.run(http, ok, adj, idx_ret, config.STORE)
    except Exception as exc:  # noqa: BLE001
        log.warning("expert videos step failed: %s", exc)
        ex = {"status": f"not available tonight ({type(exc).__name__})", "channels": [], "securities": {}, "lists": {}}
    jdump(ex, Path(config.BUILD) / "data" / "experts.json")
    archive(ok, mw)
    log.info("done in %.0fs", time.time() - t0)


def warranted_pb_fits(df: pd.DataFrame, min_n: int = 15) -> dict:
    """Eq 88 (warranted price-to-book, Wilcox 1984; Damodaran, "Investment Valuation", ch. 20): across the market's banks
    and insurers, how much more the market pays per unit of book value for each extra point of return on equity:
    log(P/B) = a + b x ROE, fitted with the Theil-Sen estimator (median of pairwise slopes), so a few banks priced for
    distress or a few unusual business models cannot tilt the line. One fit for all financials, plus one per peer group
    with at least `min_n` members. Each fit also keeps the 5th-95th percentile range of the ROEs and price-to-books it was
    fitted on: the line is only used inside that range, never extended past it (on December 2026 data, extending the
    Hong Kong line to insurers with a one-off 26-35% ROE gave price-to-books of 4 to 10, against 0.5 to 0.9 paid)."""
    from scipy import stats as sst
    fin = df[df["financial"] & (df["pb"] > 0.02) & (df["pb"] < 20) & df["roe"].between(-0.2, 0.4)]
    out = {}
    for name, g in [("_financial", fin)] + list(fin.groupby("group")):
        if len(g) < min_n:
            continue
        y, x = np.log(g["pb"].values), g["roe"].values
        slope, inter, _, _ = sst.theilslopes(y, x)
        if not (np.isfinite(slope) and slope > 0):
            continue
        r2 = 1 - np.var(y - (inter + slope * x)) / np.var(y) if np.var(y) > 0 else 0.0
        roe_lo, roe_hi = np.percentile(x, [5, 95])
        pb_lo, pb_hi = np.percentile(g["pb"].values, [5, 95])
        out[name] = {"a": float(inter), "b": float(slope), "n": int(len(g)), "r2": float(r2),
                     "roe_range": [float(roe_lo), float(roe_hi)], "pb_range": [float(pb_lo), float(pb_hi)]}
    return out


def quick_scores(ok: list[dict], m: str, sm: dict, inputs: dict, adj: dict, costs: dict) -> dict:
    """Eq 90 for one market: score every security, attach score / change / history / drivers to its short-term
    numbers, archive today's scores (store/quick_scores) and measure the score's live track record."""
    day = sm.get("live_date")
    res = [r for r in ok if r["market"] == m]
    q = QS.compute(sm, inputs, [r["id"] for r in res])
    out = {"weights": q["weights"], "day": day,
           "tests": {h: {k: (sm.get("horizons") or {}).get(h, {}).get(k) for k in ("test_years", "top_decile", "direction_hit_rate")}
                     for h in QS.QUICK_HORIZONS},
           "n_scored": len(q["scores"])}
    if not q["scores"] or not day:
        out["status"] = "no short-term signal passed its out-of-sample test in this market tonight"
        for r in res:
            if isinstance(r.get("equations"), dict):
                r["equations"]["90"] = {"status": "not available", "note": out["status"]}
        return out
    folder = Path(config.STORE) / "quick_scores"
    ch = QS.change_and_history(folder, m, day, q["scores"])
    for r in res:
        v = q["scores"].get(r["id"])
        if v and isinstance(r.get("short_term"), dict):
            r["short_term"]["quick_score"] = {**v, **ch.get(r["id"], {}), "day": day}
            if isinstance(r.get("equations"), dict):
                r["equations"]["90"] = {"status": "used", "value": v["score"],
                                        "note": "Quick score: today's short-term signals vs the rest of the market (50 = average)",
                                        "detail": {"by_horizon": v["by_h"], "weights": q["weights"]}}
        elif isinstance(r.get("equations"), dict):
            r["equations"]["90"] = {"status": "not available", "note": "no short-term forecast for this security tonight"}
    alphas = {h: (sm.get("horizons") or {}).get(h, {}).get("live") or {} for h in QS.QUICK_HORIZONS}
    try:
        QS.write_archive(folder, m, day, q["scores"], alphas)
    except OSError as exc:
        log.warning("quick score archive not written: %s", exc)
    out["live"] = QS.live_record(folder, m, {r["id"]: adj.get(r["id"]) for r in res if adj.get(r["id"]) is not None}, costs)
    out["status"] = "ok"
    log.info("%s quick score: %d scored, weights %s, live record %s", m, len(q["scores"]), q["weights"],
             {h: v.get("days") for h, v in out["live"].get("horizons", {}).items()})
    return out


def range_accuracy(results: list[dict]) -> dict:
    """Market-level, out-of-sample accuracy of the short-term ranges: every stock's held-back test days
    pooled (stocks and ETFs separately). 80% ranges should contain the move 80% of the time; the 1-in-20
    and 1-in-100 loss levels should be exceeded 5% and 1% of the time."""
    out = {}
    for kind, sel in (("stocks", lambda r: not r.get("is_etf")), ("etfs", lambda r: r.get("is_etf"))):
        res = {}
        for h in ("1", "5"):
            n = inside = b05 = b01 = k = 0
            ct = {"n": 0, "raw": {"inside": 0, "breach_05": 0, "breach_01": 0}, "calibrated": {"inside": 0, "breach_05": 0, "breach_01": 0}}
            for r in results:
                if not sel(r):
                    continue
                x = ((r.get("short_term") or {}).get("range_check") or {}).get(h) or {}
                if x.get("ok") and x.get("method") == "out-of-sample combined model":
                    n += x["n"]
                    inside += x["inside"]
                    b05 += x["breach_05"]
                    b01 += x["breach_01"]
                    k += 1
                    t = x.get("calibration_test")
                    if t and t.get("n"):
                        ct["n"] += t["n"]
                        for w in ("raw", "calibrated"):
                            for kk in ct[w]:
                                ct[w][kk] += t[w][kk]
            if n:
                res[h] = {"n": n, "n_securities": k, "inside_rate": inside / n, "breach_05_rate": b05 / n,
                          "breach_01_rate": b01 / n}
                if ct["n"]:
                    # Eq 87 scored on the later half of the test windows (factors learned on the earlier half)
                    res[h]["calibration_test"] = {"n": ct["n"], **{w: {kk + "_rate": v / ct["n"] for kk, v in ct[w].items()}
                                                               for w in ("raw", "calibrated")}}
        if res:
            out[kind] = res
    return out


def export(results: list[dict], models: dict, rf: dict, http: Http, markets, phase: str, t0: float,
           alloc: dict | None = None, lost_days: dict | None = None, board: dict | None = None):
    build = Path(config.BUILD)
    if build.exists():
        shutil.rmtree(build)
    shutil.copytree(config.SITE_SRC, build)
    index = []
    for r in results:
        sc, fc = r["scorecard"], r["forecast"]
        index.append({"id": r["id"], "s": r["symbol"], "y": r.get("yahoo"), "n": r["name"], "m": r["market"], "c": r["currency"],
                      "p": r["price"], "ps": r.get("price_step"), "pd": r.get("price_date"), "pc": r.get("prev_close"), "td": r.get("traded_60"), **({"idle": r["idle"]} if r.get("idle") else {}), "sc": sc["score"], "rt": sc["rating"], "cf": sc["confidence"],
                      "er": fc["expected_total_return"], "pu": fc["prob_price_up"],
                      "up": (r.get("fair_value") or {}).get("upside"), "mc": r.get("market_cap"),
                      "sc2": (r.get("scorecard_growth") or sc)["score"], "rt2": (r.get("scorecard_growth") or sc)["rating"],
                      "up2": (r.get("fair_value_growth") or {}).get("upside"),
                      "sec": r.get("sector"),
                      "w1": ((r.get("short_term") or {}).get("horizons", {}).get("5") or {}).get("expected_net"),
                      "d1": ((r.get("short_term") or {}).get("horizons", {}).get("1") or {}).get("expected_net"),
                      "s1": ((r.get("short_term") or {}).get("horizons", {}).get("1") or {}).get("sigma"),
                      "s5": ((r.get("short_term") or {}).get("horizons", {}).get("5") or {}).get("sigma"),
                      "t": "ETF" if r.get("is_etf") else "S",
                      "li": bool((r.get("etf") or {}).get("leveraged_inverse")),
                      "lv": (r.get("etf") or {}).get("leverage") if (r.get("etf") or {}).get("leveraged_inverse") else None})
        jdump(r, build / "data" / "stocks" / (r["id"].replace(":", "_") + ".json"))
    index.sort(key=lambda x: -(x["sc"] or 0))
    jdump(index, build / "data" / "index.json")
    jdump(QK.build(results, {m: models.get(m, {}) for m in markets}, datetime.now(timezone.utc).isoformat(timespec="minutes")),
          build / "data" / "quick.json")
    for m in markets:
        mm = dict(models.get(m, {}))
        mm.pop("live", None)
        jdump(mm, build / "data" / "markets" / f"{m}.json")
        if alloc and m in alloc:
            jdump(alloc[m], build / "data" / "portfolios" / f"{m}.json")
        if alloc and m + "_growth" in alloc:
            jdump(alloc[m + "_growth"], build / "data" / "portfolios" / f"{m}_growth.json")
    jdump({"generated_utc": datetime.now(timezone.utc).isoformat(timespec="minutes"), "phase": phase,
           "n_stocks": len(results), "risk_free": rf, "runtime_seconds": round(time.time() - t0),
           "sec_configured": bool(config.SEC_CONTACT_EMAIL), "http": http.stats,
           "repo": config.REPO_URL.split("github.com/")[-1],          # where the website finds the live-price branch
           "price_dates": {m: max((str(r.get("price_date")) for r in results if r.get("market") == m and r.get("price_date")), default=None)
                           for m in markets},
           "price_gaps": lost_days or {},                                  # days that many price histories lack (collect.price_gaps)
           "scoreboard": board,                                             # what happened after each label (engine/pipeline/scoreboard.py)
           "live_track_record": live_track_record(results)}, build / "data" / "meta.json")


def option_map(ivdf: pd.DataFrame | None) -> dict:
    """{security id: its row of the option table}, by the stock code from the exchange's own list of option classes."""
    if ivdf is None or not len(ivdf) or "code" not in ivdf:
        return {}
    return {f"HK:{int(r['code']):04d}": r.to_dict() for _, r in ivdf.dropna(subset=["code"]).iterrows()}


def archive(results: list[dict], mw: dict):
    """Irreplaceable data kept on the `data` branch: today's forecasts (the future live track record),
    HKEX option IVs and short-selling turnover (HKEX only keeps a few weeks online)."""
    store = Path(config.STORE)
    today = date.today().isoformat()
    rows = [{"date": today, "id": r["id"], "price": r["price"], "expected_total_return": r["forecast"]["expected_total_return"],
             "q10": r["forecast"]["price_quantiles"]["0.1"], "q50": r["forecast"]["price_quantiles"]["0.5"],
             "q90": r["forecast"]["price_quantiles"]["0.9"], "score": r["scorecard"]["score"],
             "rating": r["scorecard"]["rating"]} for r in results]
    if rows:
        p = store / "predictions" / f"{today}.csv.gz"
        p.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(p, index=False, compression="gzip")
    for key, folder in (("hk_option_iv", "hk_option_iv"), ("hk_short_turnover", "hk_short_turnover")):
        df = mw.get(key)
        if df is not None and len(df):
            p = store / folder / f"{today}.csv.gz"
            p.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(p, index=False, compression="gzip")


def live_track_record(results: list[dict]) -> dict:
    """Score forecasts made ~1 year ago against today's prices (grows as the archive accumulates)."""
    folder = Path(config.STORE) / "predictions"
    if not folder.exists():
        return {"status": "no archived forecasts yet"}
    now = {r["id"]: r["price"] for r in results}
    old = []
    for f in sorted(folder.glob("*.csv.gz")):
        d = date.fromisoformat(f.name[:10])
        if 360 <= (date.today() - d).days <= 380:
            old.append(pd.read_csv(f))
    if not old:
        return {"status": "Forecasts start being scored one year after the first nightly run",
                "first_archive": min((f.name[:10] for f in folder.glob("*.csv.gz")), default=None)}
    df = pd.concat(old)
    df["now"] = df["id"].map(now)
    df = df.dropna(subset=["now"])
    inside = ((df["now"] >= df["q10"]) & (df["now"] <= df["q90"])).mean()
    direction = ((df["now"] > df["price"]) == (df["q50"] > df["price"])).mean()
    return {"status": "ok", "n": int(len(df)), "inside_80pct_band": float(inside), "direction_hit_rate": float(direction)}


if __name__ == "__main__":
    main()
