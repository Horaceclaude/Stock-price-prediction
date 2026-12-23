"""A test on GitHub's computers (temporary branch): the live job's own steps for one market, a few updates in a row, without
publishing anything on the website's live branch."""
import json
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_keeper as LK          # noqa: E402

market, rounds = sys.argv[1], int(sys.argv[2])
import os                         # noqa: E402
LP, LN = LK.LP, LK.LN
out, dips = Path("live"), Path("dips")
out.mkdir(exist_ok=True); dips.mkdir(exist_ok=True)
rows, http, news_http = LP.load_index(LP.site_data_url()), LK.Http(cache_dir=Path("cache_live")), LK.Http(cache_dir=Path("cache_live"))
site = LK.SiteData(Path("live_site_data"), os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"])
pool = ThreadPoolExecutor(1)
for i in range(rounds):
    now = datetime.now(timezone.utc)
    sess, every = LP.phase(market, now)
    print(f"--- update {i + 1} at {now:%H:%M:%S} UTC, session {sess}", flush=True)
    t0 = time.time()
    reading = pool.submit(LK.read_news, out, market, rows, news_http, site, now)
    res = LP.run(out, market, rows, http, budget_s=240, now=now, sess=sess if sess != "closed" else "regular")
    print(json.dumps(res), f"prices {time.time() - t0:.1f}s", flush=True)
    s = LK.score(out, market, reading, now)
    print(json.dumps(s), f"total {time.time() - t0:.1f}s", flush=True)
    for f in ("grades.json", "quotes.json", "news.json"):
        p = out / market / f
        if p.exists():
            shutil.copy(p, dips / f"{i}_{f}")
    if i == 0:                    # the other market's official news, once
        other = "US" if market == "HK" else "HK"
        t1 = time.time()
        print(json.dumps(LN.refresh(out, other, rows, news_http, site.read_utc, now)), f"{other} news {time.time() - t1:.1f}s", flush=True)
        shutil.copy(out / other / "news.json", dips / f"other_news.json")
    if i < rounds - 1:
        nxt = LP.next_fetch(now.timestamp(), 300) if hasattr(LP, "next_fetch") else LK.next_fetch(now.timestamp(), 300)
        time.sleep(max(5, nxt - time.time()))
