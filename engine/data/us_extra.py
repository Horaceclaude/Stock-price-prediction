"""US information signals: FINRA daily short volume, SEC insider transactions and 10-K text."""
from __future__ import annotations

import io
import logging
import re
import zipfile
from datetime import date, timedelta
from html import unescape
from pathlib import Path

import pandas as pd

from .. import config
from .http import Http, SecNotConfigured

log = logging.getLogger(__name__)


def finra_short_volume(http: Http, day: date) -> pd.DataFrame:
    """FINRA Reg SHO consolidated daily short-sale volume (all US-listed symbols, one file per day)."""
    txt = http.get_text(f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{day:%Y%m%d}.txt",
                        max_age=None if day < date.today() - timedelta(days=2) else 12 * 3600)
    if not txt or not txt.startswith("Date|"):
        return pd.DataFrame()
    df = pd.read_csv(io.StringIO(txt), sep="|")
    df = df[df["Date"].astype(str).str.fullmatch(r"\d{8}")]  # drop the trailer (record count) line
    return pd.DataFrame({"date": pd.to_datetime(df["Date"].astype(int).astype(str)), "symbol": df["Symbol"],
                         "short_volume": pd.to_numeric(df["ShortVolume"], errors="coerce"),
                         "total_volume": pd.to_numeric(df["TotalVolume"], errors="coerce")})


def finra_recent(http: Http, n_days: int = 25) -> pd.DataFrame:
    frames, d = [], date.today()
    tries = 0
    while len(frames) < n_days and tries < n_days * 2:
        if d.weekday() < 5:
            f = finra_short_volume(http, d)
            if len(f):
                frames.append(f)
        d -= timedelta(days=1)
        tries += 1
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def sec_insider_quarter(http: Http, year: int, quarter: int) -> pd.DataFrame:
    """Open-market purchases (code P) and sales (code S) from the SEC Form 3/4/5 quarterly data sets,
    aggregated per issuer and month. Cached as a compact parquet (the raw zip is not kept)."""
    path = Path(config.CACHE) / "sec_insider" / f"{year}q{quarter}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    url = f"https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{year}q{quarter}_form345.zip"
    try:
        raw = http.get(url, cache=False, timeout=300)
    except SecNotConfigured:
        return pd.DataFrame()
    if raw is None:
        return pd.DataFrame()
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
        sub = pd.read_csv(zf.open(next(n for n in zf.namelist() if n.upper().endswith("SUBMISSION.TSV"))), sep="\t",
                          dtype=str, usecols=lambda c: c.upper() in {"ACCESSION_NUMBER", "ISSUERCIK", "ISSUERTRADINGSYMBOL"})
        tr = pd.read_csv(zf.open(next(n for n in zf.namelist() if n.upper().endswith("NONDERIV_TRANS.TSV"))), sep="\t",
                         dtype=str, usecols=lambda c: c.upper() in {"ACCESSION_NUMBER", "TRANS_DATE", "TRANS_CODE",
                                                                   "TRANS_SHARES"})
    except Exception as exc:
        log.warning("insider dataset %sq%s unreadable: %s", year, quarter, exc)
        return pd.DataFrame()
    sub.columns = [c.upper() for c in sub.columns]
    tr.columns = [c.upper() for c in tr.columns]
    tr = tr[tr["TRANS_CODE"].isin(["P", "S"])].merge(sub, on="ACCESSION_NUMBER", how="left")
    tr["shares"] = pd.to_numeric(tr["TRANS_SHARES"], errors="coerce")
    when = pd.to_datetime(tr["TRANS_DATE"], errors="coerce", format="mixed")
    when = when.where(when.between(pd.Timestamp("1990-01-01"), pd.Timestamp.now() + pd.Timedelta(days=31)))  # typos: year 0025
    tr["month"] = when.dt.to_period("M").dt.to_timestamp() + pd.offsets.MonthEnd(0)
    tr["cik"] = pd.to_numeric(tr["ISSUERCIK"], errors="coerce")
    agg = tr.dropna(subset=["cik", "month", "shares"]).pivot_table(index=["cik", "month"], columns="TRANS_CODE",
                                                                   values="shares", aggfunc="sum", fill_value=0.0)
    agg = agg.rename(columns={"P": "buy_shares", "S": "sell_shares"}).reset_index()
    for c in ("buy_shares", "sell_shares"):
        if c not in agg:
            agg[c] = 0.0
    path.parent.mkdir(parents=True, exist_ok=True)
    agg.to_parquet(path)
    return agg


def sec_annual_report_texts(http: Http, cik: int, filings: dict, n: int = 2) -> list[dict]:
    """Word counts of the last `n` 10-K / 20-F primary documents (for tone and Lazy Prices similarity).
    Only the compact counts are cached, not the multi-megabyte filings."""
    import gzip
    import json
    from collections import Counter

    from ..equations.text_signals import word_counts

    if not filings:
        return []
    out = []
    for form, acc, doc, filed in zip(filings.get("form", []), filings.get("accessionNumber", []),
                                     filings.get("primaryDocument", []), filings.get("filingDate", [])):
        if form not in ("10-K", "20-F", "40-F") or not doc:
            continue
        path = Path(config.CACHE) / "sec_tf" / f"{acc}.json.gz"
        if path.exists():
            with gzip.open(path, "rt") as fh:
                counts = Counter(json.load(fh))
        else:
            url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"
            try:
                raw = http.get(url, cache=False, timeout=120)
            except SecNotConfigured:
                return []
            if not raw:
                continue
            html = raw.decode("utf-8", errors="replace")
            text = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", html))
            counts = word_counts(re.sub(r"\s+", " ", unescape(text)))
            path.parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(path, "wt") as fh:
                json.dump(dict(counts), fh)
        out.append({"filed": filed, "form": form, "text": counts})
        if len(out) >= n:
            break
    return out
