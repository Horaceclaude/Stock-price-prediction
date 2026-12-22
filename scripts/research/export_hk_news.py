"""Research data for the quick-trade score, not the website: Hong Kong companies' announcements since 2022 from HKEXnews'
title search (profit warnings, inside information, placings, convertibles, share issues, rights issues), one month and one
category at a time, at most one request a second.

    python scripts/research/export_hk_news.py --out DIR/hk_hist.json [--from 2022]
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import time
import urllib.parse
import urllib.request

KINDS = {"13500": "warn", "19750": "inside", "18480": "placing", "18300": "convertible", "18380": "genmandate", "18500": "rights"}


def search(day1: dt.date, day2: dt.date, code: str) -> tuple[dict, list[dict]]:
    q = dict(sortDir=0, sortByOptions="DateTime", category=0, market="SEHK", stockId=-1, documentType=-1, fromDate=f"{day1:%Y%m%d}", toDate=f"{day2:%Y%m%d}",
             title="", searchType=1, t1code=10000, t2Gcode=-2, t2code=code, rowRange=2000, lang="E")
    url = "https://www1.hkexnews.hk/search/titleSearchServlet.do?" + urllib.parse.urlencode(q)
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "stock-research-script/1.0"}), timeout=90) as f:
                j = json.loads(f.read())
            return j, json.loads(j["result"]) if j.get("result") else []
        except Exception as exc:
            print("retry", day1, code, exc, flush=True)
            time.sleep(10 * (k + 1))
    raise SystemExit(f"HKEXnews gave no answer for {day1} {code}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--from", dest="first", type=int, default=2022)
    a = ap.parse_args()
    today, out, cut = dt.date.today(), [], []
    for y in range(a.first, today.year + 1):
        for m in range(1, 13):
            day1, day2 = dt.date(y, m, 1), min(dt.date(y, m, calendar.monthrange(y, m)[1]), today)
            if day1 > today:
                break
            for code, kind in KINDS.items():
                j, rows = search(day1, day2, code)
                if j.get("hasNextRow"):
                    cut.append((str(day1), kind))
                out += [[r["STOCK_CODE"], r["DATE_TIME"], kind, r["LONG_TEXT"], r["TITLE"], r["FILE_LINK"]] for r in rows]
                time.sleep(1)
        with open(a.out, "w") as f:
            json.dump(out, f)
        print(y, len(out), "announcements", flush=True)
    print("lists cut short by the site:", cut or "none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
