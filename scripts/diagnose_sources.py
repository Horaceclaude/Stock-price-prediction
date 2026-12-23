"""What the company-news rules (engine/headlines.py) find in the last days of both feeds, packed into the job's log: the events, the
results dates, and the short news of every article on one of our US stocks (to count what the rules miss). Run by hand from the
"Diagnose data" workflow (what: sources). Paced, with the honest User-Agent."""
from __future__ import annotations

import base64
import json
import sys
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_prices as LP  # noqa: E402
from engine import headlines as H  # noqa: E402
from engine.data.http import Http  # noqa: E402


def pack(name, data):
    b = base64.b64encode(zlib.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(), 9)).decode()
    for i in range(0, len(b), 4000):
        print(f"@@{name} {b[i:i + 4000]}")


def main():
    pages = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    news, seen, n = {}, set(), [0, 0]

    def each(x, sid, ev, items):
        n[0] += 1
        if sid and x["url"] not in seen:
            seen.add(x["url"])
            n[1] += 1
            for t in items:
                news.setdefault(sid, {}).setdefault(t, x["at"].date().isoformat())

    t0 = time.time()
    http = Http(gaps={"www.defenseworld.net": 1.5})
    s = H.refresh(None, http, LP.load_index(LP.site_data_url()), datetime.now(timezone.utc), pages=pages, each=each)
    print(f"{n[0]} articles, {n[1]} on our US stocks, {len(s['names'])} names with events, {len(s['results'])} results dates, {time.time() - t0:.0f} s; "
          f"gap left: {s['gap']}; top {s['top']}; read {s['read']}; failed {s['failed']}; answers {http.stats}")
    pack("state", s)
    pack("news", news)


if __name__ == "__main__":
    main()
