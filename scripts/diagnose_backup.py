"""Can the backup price source (Tencent's public quote address) stand in for Yahoo? Run by hand from the "Diagnose data" workflow
(what: backup). It asks for three names, then once for every name of a market (about 10 requests, one a second), and compares price,
previous close and trade time with the site's own live files. It prints numbers and changes nothing."""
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
from engine.data.http import Http  # noqa: E402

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
    """One full round with the backup source alone, through the same code as the live job, compared with the site's own live prices."""
    now = datetime.now(timezone.utc)
    print("now", now.isoformat(timespec="seconds"))
    for k, v in ask(["r_hk00700", "hk00700", "usAAPL"])[1].items():                    # is "hk" later than "r_hk"? what does the US price say after the close?
        print(k, "price", v[3], "previous close", v[4], "time", v[30], "volume", v[6], "| other fields that aren't empty:", {i: x for i, x in enumerate(v) if x not in ("", "0", "0.00") and i > 34})
    index, (owner, repo) = LP.load_index(LP.site_data_url()), os.environ["GITHUB_REPOSITORY"].split("/")
    http, out = Http(cache_dir=Path("/tmp/none")), Path("/tmp/round")
    for m in sys.argv[1:] or [m for m in LP.ZONES if LP.phase(m, now)[0] == "regular"] or ["US"]:
        live = requests.get(f"https://raw.githubusercontent.com/{owner}/{repo}/live/{m}/quotes.json", timeout=30).json()
        res = LP.run(out, m, index, http, now=datetime.now(timezone.utc), sess="regular", backup=http, main=False, jumps={})
        print(m, json.dumps(res), "answers", http.stats)
        mine, both = json.loads((out / m / "quotes.json").read_text())["q"], []
        for i, q in mine.items():
            y = live["q"].get(i)
            if y and len(y) > 8 and y[0] and y[1]:
                both.append([i, q[0], y[0], q[1], y[1], q[2], y[2], q[8], y[8], q[5], y[5]])
        print(m, "live file made", live.get("generated"), "from", live.get("by"), "| compared", len(both))
        d = sorted(abs(a[1] / a[2] - 1) for a in both)
        print("price differs by: middle", f"{d[len(d) // 2]:.5f}", "largest", f"{d[-1]:.5f}", "| seconds later than ours: middle", sorted(a[5] - a[6] for a in both)[len(both) // 2])
        print("previous close differs by more than 0.1%:", [a for a in both if abs(a[3] / a[4] - 1) > 0.001][:20])
        print("first price differs by more than 0.2%:", len([a for a in both if a[9] and a[10] and abs(a[9] / a[10] - 1) > 0.002]), [a for a in both if a[9] and a[10] and abs(a[9] / a[10] - 1) > 0.002][:8])
        print("age of the newest trades in seconds: middle", sorted(time.time() - a[5] for a in both)[len(both) // 2])


if __name__ == "__main__":
    main()
