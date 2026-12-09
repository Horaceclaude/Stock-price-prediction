"""YouTube's public channel feeds (Atom/RSS): each channel's latest ~15 videos with title, description, date and
view count. No API key, no login, and no video, audio or transcript is downloaded: only the feed YouTube publishes
for feed readers."""
from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .. import config
from .http import Http

log = logging.getLogger(__name__)
FEED = "https://www.youtube.com/feeds/videos.xml"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "m": "http://search.yahoo.com/mrss/"}
CHANNELS_FILE = Path(config.ROOT) / "expert_channels.json"


def load_channels(path: Path | None = None) -> dict:
    with open(path or CHANNELS_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def parse_feed(xml: str | bytes) -> list[dict]:
    """Videos in a channel feed, newest first."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return []
    out = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", namespaces=NS) or ""
        if not re.fullmatch(r"[\w-]{6,20}", vid):   # only well-formed ids are turned into links
            continue
        g = e.find("m:group", NS)
        desc = (g.findtext("m:description", default="", namespaces=NS) if g is not None else "") or ""
        stats = g.find("m:community/m:statistics", NS) if g is not None else None
        views = stats.attrib.get("views") if stats is not None else None
        out.append({"video_id": vid, "title": (e.findtext("a:title", default="", namespaces=NS) or "").strip(),
                    "published": e.findtext("a:published", default="", namespaces=NS),
                    "url": f"https://www.youtube.com/watch?v={vid}", "description": desc,
                    "views": int(views) if views and views.isdigit() else None})
    out.sort(key=lambda v: v["published"], reverse=True)
    return out


def fetch_channel(http: Http, channel_id: str) -> list[dict]:
    """Latest videos of one channel (cached for a few hours; an unreachable feed gives an empty list)."""
    raw = http.get(FEED, params={"channel_id": channel_id}, max_age=6 * 3600, timeout=20, retries=1)
    if raw is None:
        log.warning("YouTube feed unavailable for channel %s", channel_id)
        return []
    return parse_feed(raw)
