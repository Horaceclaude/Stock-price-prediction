"""Public RSS/Atom feeds of major financial newsrooms: headline, the newsroom's own short summary, link and date.
Like the YouTube feeds, only what the publisher offers to feed readers is read: no article pages are downloaded."""
from __future__ import annotations

import hashlib
import html
import json
import logging
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlparse

from .. import config
from .http import Http

log = logging.getLogger(__name__)
FEEDS_FILE = Path(config.ROOT) / "news_feeds.json"
ATOM = "{http://www.w3.org/2005/Atom}"
TAG = re.compile(r"<[^>]+>")


def load_feeds(path: Path | None = None) -> dict:
    with open(path or FEEDS_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def _text(x: str | None) -> str:
    """Plain text of a feed field: tags removed, entities decoded, spaces collapsed (the words are kept as written)."""
    x = html.unescape(TAG.sub(" ", html.unescape(x or "")))
    return re.sub(r"\s+", " ", x).strip()


def _date(x: str | None) -> str:
    x = (x or "").strip()
    if not x:
        return ""
    if re.match(r"\d{4}-\d{2}-\d{2}", x):
        return x[:10]
    try:
        return parsedate_to_datetime(x).date().isoformat()
    except (TypeError, ValueError, IndexError):
        return ""


def item_id(link: str) -> str:
    return "n" + hashlib.sha1(link.encode()).hexdigest()[:15]


def parse_feed(xml: str | bytes, domains: list[str] | tuple = ()) -> list[dict]:
    """Items newest first, as {video_id, title, description, url, published} (the same fields as a video, so the same
    rules read them). Links outside the newsroom's own domains are dropped."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return []
    out = []
    items = root.findall(".//item") or root.findall(f".//{ATOM}entry")
    for e in items:
        title = _text(e.findtext("title") or e.findtext(f"{ATOM}title"))
        link = (e.findtext("link") or "").strip()
        if not link:
            le = e.find(f"{ATOM}link")
            link = (le.attrib.get("href", "") if le is not None else "").strip()
        desc = _text(e.findtext("description") or e.findtext(f"{ATOM}summary") or e.findtext(f"{ATOM}content"))
        pub = _date(e.findtext("pubDate") or e.findtext(f"{ATOM}published") or e.findtext(f"{ATOM}updated")
                    or e.findtext("{http://purl.org/dc/elements/1.1/}date"))
        host = urlparse(link).netloc.lower()
        if not title or not link.startswith("https://") or not pub:
            continue
        if domains and not any(host == d or host.endswith("." + d) for d in domains):
            continue
        out.append({"video_id": item_id(link), "title": title[:300], "description": desc[:1500], "url": link,
                    "published": pub, "views": None})
    out.sort(key=lambda v: v["published"], reverse=True)
    return out


def fetch_feed(http: Http, feed: dict) -> list[dict]:
    """Latest items of one feed (cached for a few hours; an unreachable feed gives an empty list)."""
    raw = http.get(feed["url"], max_age=3 * 3600, timeout=20, retries=1)
    if raw is None:
        log.warning("news feed unavailable: %s", feed.get("name"))
        return []
    return parse_feed(raw, feed.get("domains", []))
