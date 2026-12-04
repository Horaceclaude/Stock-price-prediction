"""Factor returns, risk-free rates, country risk premiums and FX."""
from __future__ import annotations

import io
import logging
import zipfile
from datetime import date

import numpy as np
import pandas as pd

from .http import Http
from .prices import price_history

log = logging.getLogger(__name__)
KF = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"


def ken_french(http: Http, filename: str) -> pd.DataFrame | None:
    """Parse the first table of a Kenneth French Data Library CSV zip (returns in decimals)."""
    raw = http.get(KF + filename, max_age=7 * 86400)
    if raw is None:
        return None
    zf = zipfile.ZipFile(io.BytesIO(raw))
    text = zf.read(zf.namelist()[0]).decode("latin1")
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().startswith(",")), None)  # column header row
    if start is None:
        return None
    cols = [c.strip() for c in lines[start].split(",")[1:]]
    rows = []
    for ln in lines[start + 1:]:
        parts = [p.strip() for p in ln.split(",")]
        if len(parts) < 2 or not parts[0].isdigit():
            break
        rows.append(parts[: len(cols) + 1])
    df = pd.DataFrame(rows, columns=["date"] + cols)
    fmt = "%Y%m%d" if len(df["date"].iloc[0]) == 8 else "%Y%m"
    df["date"] = pd.to_datetime(df["date"], format=fmt)
    if fmt == "%Y%m":
        df["date"] = df["date"] + pd.offsets.MonthEnd(0)
    df = df.set_index("date").apply(pd.to_numeric, errors="coerce") / 100.0
    df = df.replace(-0.9999, np.nan)
    return df


def factors_us_daily(http: Http) -> pd.DataFrame | None:
    ff = ken_french(http, "F-F_Research_Data_5_Factors_2x3_daily_CSV.zip")
    mom = ken_french(http, "F-F_Momentum_Factor_daily_CSV.zip")
    if ff is None:
        return None
    if mom is not None:
        ff = ff.join(mom.rename(columns={mom.columns[0]: "WML"}), how="left")
    return ff.rename(columns={"Mkt-RF": "MKT"})


def factors_apxj_monthly(http: Http) -> pd.DataFrame | None:
    ff = ken_french(http, "Asia_Pacific_ex_Japan_5_Factors_CSV.zip")
    mom = ken_french(http, "Asia_Pacific_ex_Japan_MOM_Factor_CSV.zip")
    if ff is None:
        return None
    if mom is not None:
        ff = ff.join(mom.rename(columns={mom.columns[0]: "WML"}), how="left")
    return ff.rename(columns={"Mkt-RF": "MKT"})


def us_treasury_yields(http: Http) -> pd.DataFrame | None:
    frames = []
    this_year = date.today().year
    for yr in (this_year - 1, this_year):
        url = f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{yr}/all"
        txt = http.get_text(url, {"type": "daily_treasury_yield_curve", "field_tdr_date_value": str(yr),
                                  "page": "", "_format": "csv"}, max_age=12 * 3600)
        if txt and txt.startswith("Date"):
            frames.append(pd.read_csv(io.StringIO(txt), parse_dates=["Date"]))
    if not frames:
        return None
    df = pd.concat(frames).set_index("Date").sort_index() / 100.0
    return df


def hkma_rates(http: Http, pages: int = 6) -> pd.DataFrame | None:
    """HIBOR and Exchange Fund Bill yields (daily) from the HKMA open API (no key)."""
    out = {}
    for name, url in [("hibor", "https://api.hkma.gov.hk/public/market-data-and-statistics/monthly-statistical-bulletin/er-ir/hk-interbank-ir-daily"),
                      ("efbn", "https://api.hkma.gov.hk/public/market-data-and-statistics/monthly-statistical-bulletin/efbn/efbn-yield-daily")]:
        recs = []
        for p in range(pages):
            j = http.get_json(url, {"pagesize": "1000", "offset": str(p * 1000), "sortby": "end_of_day",
                                    "sortorder": "desc"}, max_age=12 * 3600)
            batch = (j or {}).get("result", {}).get("records", [])
            recs += batch
            if len(batch) < 1000:
                break
        if recs:
            d = pd.DataFrame(recs)
            d["end_of_day"] = pd.to_datetime(d["end_of_day"])
            out[name] = d.set_index("end_of_day").sort_index().apply(pd.to_numeric, errors="coerce") / 100.0
    if not out:
        return None
    return pd.concat(out, axis=1)


def risk_free(http: Http) -> dict:
    """Latest 1-year risk-free rates (US Treasury 1Y, HK Exchange Fund Bill 364-day or 12M HIBOR)."""
    rf = {"US": 0.04, "HK": 0.035, "source": {}}
    t = us_treasury_yields(http)
    if t is not None and "1 Yr" in t:
        rf["US"] = float(t["1 Yr"].dropna().iloc[-1])
        rf["source"]["US"] = f"US Treasury 1-year, {t['1 Yr'].dropna().index[-1].date()}"
    h = hkma_rates(http, pages=1)
    if h is not None:
        for col in [("efbn", "efb_364d"), ("hibor", "ir_12m")]:
            if col in h and h[col].notna().any():
                s = h[col].dropna()
                rf["HK"] = float(s.iloc[-1])
                rf["source"]["HK"] = f"{'Exchange Fund Bill 364-day' if col[1] == 'efb_364d' else 'HIBOR 12M'}, {s.index[-1].date()}"
                break
    return rf


def damodaran_country_risk(http: Http) -> dict:
    """Country risk premiums (Eq 41 inputs) from Damodaran's ctryprem.xlsx."""
    raw = http.get("https://pages.stern.nyu.edu/~adamodar/pc/datasets/ctryprem.xlsx", max_age=30 * 86400)
    if raw is None:
        return {}
    try:
        df = pd.read_excel(io.BytesIO(raw), sheet_name="ERPs by country", header=None)
    except Exception:
        return {}
    hdr = None
    for i in range(min(40, len(df))):
        row = [str(x) for x in df.iloc[i].tolist()]
        if any("Country Risk Premium" in x for x in row) and any(x.strip() == "Country" for x in row):
            hdr = i
            break
    if hdr is None:
        return {}
    cols = [str(c).strip() for c in df.iloc[hdr].tolist()]
    ci = cols.index("Country")
    crp_i = next(i for i, c in enumerate(cols) if c.startswith("Country Risk Premium"))
    erp_i = next((i for i, c in enumerate(cols) if c.startswith("Total Equity Risk Premium")), None)
    out = {}
    for _, r in df.iloc[hdr + 1:].iterrows():
        name = str(r.iloc[ci]).strip()
        try:
            crp = float(r.iloc[crp_i])
            erp = float(r.iloc[erp_i]) if erp_i is not None else None
        except (TypeError, ValueError):
            continue
        if name and name != "nan" and np.isfinite(crp):
            out[name] = {"crp": crp, "erp": erp}
    return out


def fx_rate(http: Http, from_ccy: str, to_ccy: str) -> float:
    """Latest FX rate (units of to_ccy per 1 from_ccy) from Yahoo's chart endpoint."""
    if not from_ccy or not to_ccy or from_ccy == to_ccy:
        return 1.0
    pegs = {("USD", "HKD"): 7.8, ("HKD", "USD"): 1 / 7.8}
    df = price_history(http, f"{from_ccy}{to_ccy}=X")
    if df is not None and len(df):
        return float(df["close"].iloc[-1])
    if (from_ccy, to_ccy) in pegs:  # HKD is pegged to USD (7.75-7.85 band)
        return pegs[(from_ccy, to_ccy)]
    df = price_history(http, f"{to_ccy}{from_ccy}=X")
    if df is not None and len(df):
        return 1.0 / float(df["close"].iloc[-1])
    return np.nan
