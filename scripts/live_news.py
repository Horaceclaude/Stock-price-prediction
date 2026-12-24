"""The official company news of the day for the live quick-trade score, read again with every price refresh.

Where listed companies must publish: HKEXnews for Hong Kong (one search gives the whole market's announcements of a day)
and the SEC's list of latest filings for the US (100 per page, read back to the last ones already seen). Only what was
filed since the last full update is read; the site's own list (filings.json) has the rest.

    <out>/<market>/news.json
        {"read_utc": when it was last read completely, "tried_utc", "ok", "since", "missed": [what could not be read],
         "securities": {id: [{"d" date, "t" time, "k" kind, "u" link, ..., "seen": when this job first saw it (UTC seconds)}]}}

scripts/live_grades.js adds these to the company's filings before it works out the scores.
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.data import filings as FIL  # noqa: E402
from engine.data.http import Http, SecNotConfigured  # noqa: E402

SEC_TICKERS = "https://www.sec.gov/files/company_tickers_exchange.json"
KEEP = {"HK": ("d", "t", "k", "c", "h", "u"), "US": ("d", "t", "k", "f", "i", "u")}


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def key(row: dict) -> str:
    """One filing, whichever list it comes from: the SEC folder of its documents, or the Hong Kong document."""
    m = re.search(r"/data/\d+/(\d{18})/", str(row.get("u") or ""))
    return m[1] if m else str(row.get("u") or (row.get("d"), row.get("t"), row.get("k")))


def us_ids(http: Http, index_rows: list[dict]) -> dict[int, str]:
    """SEC company number -> id on the site, for the site's US stocks."""
    j = http.get_json(SEC_TICKERS, max_age=86400) or {}
    f = j.get("fields") or []
    if "cik" not in f or "ticker" not in f:
        return {}
    a, b, ours = f.index("cik"), f.index("ticker"), {r["id"] for r in index_rows if r.get("m") == "US" and r.get("t") != "ETF"}
    out = {}
    for x in j.get("data") or []:
        if f"US:{x[b]}" in ours:
            out.setdefault(int(x[a]), f"US:{x[b]}")
    return out


def refresh(out: Path, market: str, index_rows: list[dict], http: Http, last_read: str | None, now: datetime | None = None) -> dict:
    """Read what was filed since the last full update read the filings (last_read, UTC) and write <out>/<market>/news.json.
    When something can't be read, what is already known stays and "ok" is false."""
    now = now or datetime.now(timezone.utc)
    path = out / market / "news.json"
    old = _read(path)
    try:
        since = datetime.fromisoformat(str(last_read).replace("Z", "+00:00"))
        since = since if since.tzinfo else since.replace(tzinfo=timezone.utc)
    except ValueError:
        since = now - timedelta(days=3)
    since = max(since - timedelta(hours=1), now - timedelta(days=6))        # an hour of overlap; duplicates are dropped
    known = {i: [r for r in rows if r.get("seen", 0) >= (now - timedelta(days=6)).timestamp()] for i, rows in (old.get("securities") or {}).items()}
    keep = lambda r: {k: r[k] for k in KEEP[market] if r.get(k)}  # noqa: E731
    found: dict[str, list[dict]] = {}
    t0, missed = time.time(), []
    try:
        if market == "HK":
            zone = ZoneInfo("Asia/Hong_Kong")
            by, missed = FIL.hk_market(http, since.astimezone(zone).date(), now.astimezone(zone).date(), fresh=True)
            ids = {int(r["s"]): r["id"] for r in index_rows if r.get("m") == "HK" and r.get("t") != "ETF" and str(r.get("s")).isdigit()}
            for code, rows in by.items():
                if code in ids:
                    found[ids[code]] = [keep(r) for r in rows if r["k"] != "buyback"]     # daily buybacks change nothing in the score
        else:
            ids = us_ids(http, index_rows)
            if not ids:
                missed = ["company list"]
            else:
                seen = {r["acc"] for rows in known.values() for r in rows if r.get("acc")} | set(old.get("last") or [])
                rows, missed = FIL.us_latest(http, since, seen, timeout=12)        # the scores wait for this: a machine that can't reach the SEC must not hold them up
                for r in rows:
                    if r["cik"] in ids and r["k"] and r["role"] in ("Filer", "Subject"):
                        found.setdefault(ids[r["cik"]], []).append({**keep(r), "acc": r["acc"]})
                if not missed:                                      # after a gap the next read goes all the way back again
                    last = [r["acc"] for r in rows][:400]
                    old["last"] = (last + [a for a in old.get("last") or [] if a not in last])[:400]
    except SecNotConfigured:
        missed = ["SEC contact address not set"]
    except Exception as exc:  # noqa: BLE001  (prices and scores go on; the page says the news could not be read)
        missed = [f"{type(exc).__name__}: {str(exc)[:80]}"]
    fresh = 0
    for i, rows in found.items():
        have = {key(r) for r in known.get(i, [])}
        add = [{**r, "seen": int(now.timestamp())} for r in rows if r.get("k") and key(r) not in have]
        fresh += len(add)
        if add:
            known[i] = sorted(known.get(i, []) + add, key=lambda r: (r["d"], r.get("t") or ""), reverse=True)
    ok, stamp = not missed, now.strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {"read_utc": stamp if ok else old.get("read_utc"), "tried_utc": stamp, "ok": ok, "since": since.strftime("%Y-%m-%dT%H:%M:%SZ"), "missed": missed,
           "securities": {i: v for i, v in known.items() if v}, **({"last": old["last"]} if old.get("last") else {})}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    return {"market": market, "news_ok": ok, "news_new": fresh, "missed": missed, "news_seconds": round(time.time() - t0, 1)}
