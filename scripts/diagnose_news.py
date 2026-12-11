"""Fetch every feed in news_feeds.json once and print what came back (run by the "Diagnose data" workflow)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.data import news  # noqa: E402
from engine.data.http import Http  # noqa: E402

http = Http()
for f in news.load_feeds()["feeds"]:
    raw = http.get(f["url"], max_age=0, timeout=20, retries=1)
    items = news.parse_feed(raw, f.get("domains", [])) if raw else []
    print(f"{f['name']:38s} bytes={len(raw) if raw else 0:7d} items={len(items):3d} newest={items[0]['published'] if items else '-'}")
    for it in items[:2]:
        print(f"      {it['title'][:110]} | {it['description'][:110]}")
