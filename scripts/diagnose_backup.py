"""Can the backup price source (Tencent's public quote address) stand in for Yahoo? Run by hand from the "Diagnose data" workflow
(what: backup). It asks for a few names first and, when those are answered, once for every name of the site (about 20 requests, one a
second), then compares price, previous close and trade time with the site's own live files. It prints numbers and changes nothing."""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_prices as LP  # noqa: E402

URL = "https://qt.gtimg.cn/q="
H = {"User-Agent": "stock-price-reader/1.0", "Accept": "*/*"}          # honest and general: no name, address or project


def ask(codes):
    t = time.time()
    r = requests.get(URL + ",".join(codes), headers=H, timeout=20)
    text = r.content.decode("gbk", "replace")
    rows = {}
    for line in text.split(";"):
        k, _, v = line.strip().partition("=")
        if k.startswith("v_"):
            rows[k[2:]] = v.strip('"').split("~")
    print(f"HTTP {r.status_code}, {len(r.content)} bytes, {len(codes)} asked, {len(rows)} answered, {time.time() - t:.2f} s")
    time.sleep(1)
    return r.status_code, rows, text


def main():
    now = datetime.now(timezone.utc)
    print("now", now.isoformat(timespec="seconds"))
    code, rows, text = ask(["r_hk00700", "hk00700", "r_hk02800", "usAAPL", "usSPY", "usBRK.B", "usBRK-B", "usBRKB", "usINX", "r_hkHSI", "hkHSI"])
    for k, v in rows.items():
        print(k, len(v), " | ".join(f"{i}:{x}" for i, x in enumerate(v)))
    if code != 200 or not rows:
        print(text[:500])
        return
    index = LP.load_index(LP.site_data_url())
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    for m in ("US", "HK"):
        live = requests.get(f"https://raw.githubusercontent.com/{owner}/{repo}/live/{m}/quotes.json", timeout=30)
        q = live.json() if live.ok else {"q": {}}
        want = {(f"r_hk{int(r['s']):05d}" if m == "HK" else "us" + r["s"]): r["id"] for r in index if r["m"] == m and str(r.get("s") or "")}
        codes, got = list(want), {}
        for i in range(0, len(codes), 60):
            code, rows, text = ask(codes[i:i + 60])
            got.update(rows)
            if code != 200:
                print(text[:300])
                return
        miss = [want[c] for c in codes if c not in got or len(got[c]) < 31 or not LP._num(got[c][3])]
        print(m, "names", len(codes), "answered with a price", len(codes) - len(miss), "missing", miss[:80])
        table = []
        for c in codes:
            y, v = q["q"].get(want[c]), got.get(c)
            if y and v and len(v) > 30 and LP._num(v[3]):
                table.append([want[c], y[0], v[3], y[1], v[4], y[2], v[30], y[8], v[6], y[6], v[33] if len(v) > 33 else None, y[7], v[34] if len(v) > 34 else None])
        print(m, "live file made", q.get("generated"), "session", q.get("session"))
        print("@@" + m + " " + json.dumps(table, separators=(",", ":")))


if __name__ == "__main__":
    main()
