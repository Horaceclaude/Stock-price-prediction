"""News articles and YouTube videos of the last 30 days for every stock and fund, collected by fixed rules, no AI.

    python -m engine.newsfeed --data <site_data> --out <live folder> [--seconds 240]

Sources: site/news_sources.json (which may be read and why: docs/NEWS_AND_VIDEOS.md). Read are only public lists made for programs:
  * GDELT, an open list of the articles that news sites have just published, one or two files every 15 minutes: headline, link, time;
  * the RSS feeds of newsrooms, press-release services and official bodies;
  * the public feed of each YouTube channel: title, link, time, the channel's own description (never a transcript: YouTube gives
    programs none).
Articles themselves are never opened. Which stock a headline is about: engine/newsnames.py.

Files in <out>/news:
  <US_NVDA>.json     {id, made, cut, hr, nm, items}: newest first; hr = [[hour number, stories first seen in that hour], …] of the last 30 days;
                     nm = the words by which headlines name it, for the word counting (site/newsmath.js)
  <US_NVDA>-2.json   {id, items}: the older ones, when there are more than MAIN_MAX
  topic/<key>.json   news about what funds follow (gold, the S&P 500 …)
  state.json         when each source was last read or failed, which quarter hours of GDELT are in, what each fund follows
An item: t title, s source, d time (UTC), u link, k kind (a article, r press release, o official body, v video, m written by a program or
sent out in bulk), l language, w 1 = the headline is about it, 0 = only mentioned; g 1 = in GDELT's list (these are counted in
the news volume); x a video's description; o [[source, link], …] other sites with the same story, n how many; e 1 = only the day is known.

Several articles about one story (the same headline, or at least 80% the same words and the same numbers, within three days) are one
item: the first one, with the others behind it. Standard library and "requests" only."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import json
import os
import re
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

from . import headlines as HL
from . import newsnames as NN

SOURCES, CHANNELS = NN.SITE / "news_sources.json", NN.SITE.parent / "expert_channels.json"
AGENT = {"User-Agent": "news-headline-reader/1.0", "Accept": "*/*"}          # honest and general: no name, address or project
GAL = "https://data.gdeltproject.org/gdeltv3/gal/{:%Y%m%d%H%M}00.gal.json.gz"
MINUTES = (1, 2, 3)                              # a quarter hour's files carry one of these minutes after it
DAYS, STORY_H = 30, 72                           # how far back; articles at most this many hours apart can be one story
MAIN_MIN, MAIN_MAX, TOPIC_MAX, OTHERS, SAID_MAX = 150, 250, 150, 12, 40
REFUSED = ("HTTP 401", "HTTP 403", "HTTP 429", "HTTP 999")          # the source says no: it is asked less and less often, down to every 6 hours
FEED_S, BUSY_S, QUIET_S = 540, 1500, 7000        # the least time between two readings of a feed (or of anything that failed), of a busy and of a quiet channel
AGAIN_S = 3                                      # wait before the one repeat of a failed request
LATE_H = 3                                       # a missing file is asked for again this long
AT_ONCE = 4
UTC = timezone.utc
RULES = hashlib.sha1(b"".join(p.read_bytes() for p in (Path(__file__), Path(NN.__file__), NN.SITE / "news_names.txt"))).hexdigest()[:12]          # another value: the stored lists are read again


# ------------------------------------------------------------------ small things
def stamp(d: datetime) -> str:
    return d.astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")


def moment(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def hour(s: str) -> int:
    return int(moment(s).timestamp()) // 3600


def usable(url) -> bool:
    """Is this a web address at all? Lists of articles hold broken ones ("https://[bad/x"), and one of them must not stop the others."""
    try:
        return isinstance(url, str) and bool(urlsplit(html.unescape(url.strip())).netloc)
    except ValueError:
        return False


def host(url: str) -> str:
    return re.sub(r"^www\.", "", urlsplit(url).netloc.lower().split(":")[0])


PORT = re.compile(r":(?:443|80)$")               # the usual doors of a site: with or without them it is the same page


def clean_link(url: str) -> str:
    """The same article under one address: https, no usual port, tracking words or place in the page."""
    p = urlsplit(html.unescape(url.strip()))
    q = [(k, v) for k, v in parse_qsl(p.query) if not re.match(r"utm_|fbclid|gclid|cmp|ref$|source$|src$|from$|mod$|spm|tag$|feature", k, re.I)]
    return urlunsplit(("https", PORT.sub("", p.netloc.lower()), p.path.rstrip("/") or "/", urlencode(q), ""))


def key_of(link: str) -> str:
    p = urlsplit(link)
    return re.sub(r"^(?:www|m|amp|mobile)\.", "", PORT.sub("", p.netloc)) + re.sub(r"/amp$", "", p.path) + "?" + p.query


STOP = set("a an the of to in on for and or as at by with from is are be it its this that after over into amid s".split())


def rest(x: dict, usual: float) -> float:
    """Seconds until a feed is asked again. After a refusal twice as long as usual, then 4 times ..., at most 6 hours; after another failure
    soon again (it may be a hiccup), from the third one on as usual."""
    n = x.get("fails", 1)
    if x.get("why") in REFUSED:
        return min(max(usual, BUSY_S) * 2 ** min(n, 8), 6 * 3600)
    return FEED_S if x.get("why") and n < 3 else usual


def words(title: str) -> frozenset[str]:
    """The words of a headline without the smallest ones; for Chinese every pair of neighboring characters."""
    t = NN.fold(NN.plain(title)).lower()
    latin = {w.strip(".,'-") for w in re.findall(r"[a-z0-9][a-z0-9.,&'-]*", t)} - STOP
    zh = "".join(NN.CJK.findall(t)) if NN.CJK.search(t) else ""
    return frozenset(latin | {zh[i:i + 2] for i in range(len(zh) - 1)})


def same_story(a: frozenset[str], b: frozenset[str]) -> bool:
    if a == b:
        return len(a) >= 2
    if min(len(a), len(b)) < 5 or len(a & b) < 0.8 * max(len(a), len(b)):
        return False
    return {w for w in a if w[0].isdigit()} == {w for w in b if w[0].isdigit()}


def old_page(url: str, now: datetime) -> bool:
    """A link with a date more than four days before it was seen: an old article found again."""
    m = re.search(r"(?<!\d)(20[12]\d)[/_-]?(0[1-9]|1[0-2])(?:[/_-]?([0-3]\d))?(?=[/_-]|t\d|\d{0,8}\.|$)", urlsplit(url).path)
    if not m:
        return False
    try:
        d = datetime(int(m[1]), int(m[2]), int(m[3]) if m[3] and 1 <= int(m[3]) <= 31 else 28, tzinfo=UTC)
    except ValueError:
        return False
    return d < now - timedelta(days=4)


# ------------------------------------------------------------------ the sources
class Sources:
    def __init__(self, path: Path = SOURCES):
        d = json.loads(path.read_text(encoding="utf-8"))
        self.version, self.feeds, self.channels = d["since"], d["feeds"], d["channels"]
        self.sites = {**{k: (v, 1) for k, v in d["general"].items()}, **{k: (v, 2) for k, v in d["finance"].items()}}
        self.wires = {"prnewswire.com", "prnasia.com", "businesswire.com", "globenewswire.com", "accesswire.com", "newswire.ca", "investegate.co.uk"}

    def site(self, domain: str) -> tuple[str, int] | None:
        """(name, 2 finance or 1 general) of a site on the list; a part of a site counts as the site."""
        d = re.sub(r"^www\.", "", (domain or "").lower())
        while "." in d:
            if d in self.sites:
                return self.sites[d]
            d = d.split(".", 1)[1]
        return None

    def wire(self, domain: str) -> bool:
        d = re.sub(r"^www\.", "", (domain or "").lower())
        return any(d == w or d.endswith("." + w) for w in self.wires)


def judge(title: str, link: str, tier: int, zh: bool) -> str | None:
    """"m": written by a program or sent out in bulk; "": news; None: not news, or nothing about business in a general paper."""
    if NN.too_short(title) or NN.NOT_NEWS.search(title) or NN.NOT_NEWS_LINK.search(urlsplit(link).path + "/"):
        return None
    if NN.automatic(title):
        return "m"
    if tier == 1 and not (NN.BUSINESS_ZH.search(NN.fold(NN.plain(title))) if zh else NN.BUSINESS.search(NN.plain(title))):
        return None
    return ""


# ------------------------------------------------------------------ the list of one stock, fund or topic
class Book:
    def __init__(self, folder: Path, key: str, topic: bool = False):
        self.key, self.topic, self.dirty = key, topic, False
        self.path = folder / "topic" / f"{key}.json" if topic else folder / f"{key.replace(':', '_')}.json"
        self.more = self.path.with_name(self.path.stem + "-2.json")
        main, rest = self._read(self.path), {} if topic else self._read(self.more)
        self.cut = main.get("cut") or ""
        self.said: set[str] = set(main.get("nm") or [])
        self.links: dict[str, dict] = {}
        self.items: list[dict] = []
        self.words: dict[int, frozenset] = {}
        self.by_day: dict[str, list[dict]] = {}
        for x in reversed((main.get("items") or []) + (rest.get("items") or [])):                    # the oldest first: of two with one address the earlier stays
            if key_of(x["u"]) not in self.links:
                self._keep(x)
            else:
                self.dirty = True

    @staticmethod
    def _read(p: Path) -> dict:
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def name(self, said: str | None):
        """The words that name this company in headlines: the news formulas must not count them (Best Buy, 理想汽车)."""
        if said and said not in self.said and len(self.said) < SAID_MAX:
            self.said.add(said)
            self.dirty = True

    def _keep(self, x: dict):
        self.items.append(x)
        self.words[id(x)] = words(x["t"])
        self.by_day.setdefault(x["d"][:10], []).append(x)
        for u in [x["u"]] + [o[1] for o in x.get("o") or []]:
            self.links[key_of(u)] = x

    def add(self, x: dict) -> bool:
        """Puts an article in. False: it was there already."""
        have = self.links.get(key_of(x["u"]))
        if have is not None:
            if x.get("g") and not have.get("g"):
                have["g"], self.dirty = 1, True
            if have.get("e") and not x.get("e"):                                    # only the day was known, now the time is
                self._move(have, x["d"])
                have.pop("e")
                self.dirty = True
            if x.get("x") and not have.get("x"):
                have["x"], self.dirty = x["x"], True
            return False
        self.dirty = True
        w = words(x["t"])
        if x["k"] != "v":
            at = moment(x["d"])
            same = [y for k in range(-3, 4) for y in self.by_day.get((at + timedelta(days=k)).strftime("%Y-%m-%d"), ())
                    if y["k"] != "v" and y["l"] == x["l"] and abs((moment(y["d"]) - at).total_seconds()) <= STORY_H * 3600 and same_story(w, self.words[id(y)])]
            if same:                                                                    # word for word comes first, or that one would stand there twice
                self._join(next((y for y in same if self.words[id(y)] == w), same[0]), x)
                return True
        self._keep(x)
        return True

    def _move(self, x: dict, d: str):
        self.by_day[x["d"][:10]].remove(x)
        x["d"] = d
        self.by_day.setdefault(d[:10], []).append(x)

    def _join(self, y: dict, x: dict):
        """x tells the same story as y: the earlier of the two stands in front."""
        others = y.setdefault("o", [])
        y["n"] = y.get("n", 0) + 1 + x.get("n", 0)
        front = (x["d"], x["u"]) < (y["d"], y["u"])
        s, u = (y["s"], y["u"]) if front else (x["s"], x["u"])
        if s != (x["s"] if front else y["s"]) and s not in [o[0] for o in others] and len(others) < OTHERS:
            others.append([s, u])
        for s, u in x.get("o") or []:                                                    # x had others behind it (only when a list is read again)
            if s != y["s"] and s not in [o[0] for o in others] and len(others) < OTHERS:
                others.append([s, u])
            self.links[key_of(u)] = y
        self.links[key_of(x["u"])] = y
        if front:
            self._move(y, x["d"])
            y.update(t=x["t"], s=x["s"], u=x["u"])
            self.words[id(y)] = words(x["t"])
        if x.get("g"):
            y["g"] = 1
        y["w"] = max(y["w"], x["w"])
        if y["k"] == "m" and x["k"] != "m":
            y["k"] = x["k"]

    def again(self, look):
        """The stored articles once more, after a change of the rules: look gives an article as it is now, or None when it doesn't belong
        here any more. Doubles become one."""
        old, self.items, self.links, self.words, self.by_day, dirty = self.items, [], {}, {}, {}, self.dirty
        for x in sorted(old, key=lambda x: (x["d"], x["u"])):
            was = json.dumps(x)
            x["u"] = clean_link(x["u"])
            if x.get("o"):
                x["o"] = [[s, clean_link(u)] for s, u in x["o"]]
            y = look(x)
            dirty = dirty or y is None or json.dumps(y) != was
            if y is not None:
                self.add(y)
        self.dirty = dirty or len(self.items) != len(old)

    def save(self, now: datetime) -> bool:
        first = stamp(now - timedelta(days=DAYS))
        keep = sorted((x for x in self.items if x["d"] >= first), key=lambda x: (x["d"], x["u"]), reverse=True)
        if not self.dirty and len(keep) == len(self.items):
            return False
        doc = {"id": self.key, "made": stamp(now)}
        if self.topic:
            doc["items"] = keep[:TOPIC_MAX]
        else:
            if sum(x["d"] > self.cut for x in keep) > MAIN_MAX or not self.cut:
                self.cut = keep[MAIN_MIN]["d"] if len(keep) > MAIN_MAX else ""
            hours: dict[int, int] = {}
            for x in keep:
                if x.get("g") and x["k"] in "aro":
                    hours[hour(x["d"])] = hours.get(hour(x["d"]), 0) + 1
            doc["hr"] = sorted(hours.items())
            doc["nm"] = sorted(self.said)
            doc["cut"], doc["items"] = self.cut, [x for x in keep if x["d"] > self.cut]
            older = [x for x in keep if x["d"] <= self.cut]
            doc["older"] = len(older)
            if older:
                write(self.more, {"id": self.key, "made": stamp(now), "items": older})
            elif self.more.exists():
                self.more.unlink()
        write(self.path, doc)
        self.dirty = False
        return True


def write(path: Path, doc: dict):
    """A half-written file must never go out: the finished one takes its place in one step."""
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


# ------------------------------------------------------------------ the collector
class Collector:
    def __init__(self, data: Path, out: Path, now: datetime, session=None, sources: Sources | None = None):
        self.now, self.folder, self.src = now, out / "news", sources or Sources()
        self.session = session or requests.Session()
        index = json.loads((data / "index.json").read_text(encoding="utf-8"))
        self.experts = Book._read(data / "experts.json")
        zh = self.experts.get("zh") or {}
        rows = [{"id": r["id"], "s": r["s"], "n": r["n"], "m": r["m"], "etf": r.get("t") == "ETF", "zh": zh.get(r["id"], ""), "sec": r.get("sec") or ""} for r in index]
        self.names, self.ids = NN.Names(rows), {r["id"] for r in rows}
        self.follows = {r["id"]: f for r in rows if r["etf"] and (f := NN.follows(r["sec"], r["n"]))}
        self.topics = {k for f in self.follows.values() for k in f if not k.startswith("=")}
        self.books: dict[str, Book] = {}
        self.state = Book._read(self.folder / "state.json")
        self.notes: dict[str, int] = {}
        if self.state.get("version") != self.src.version:                              # another list of sources: the days are read again, or V would jump
            self.state["days"] = {}
        self.state["version"] = self.src.version
        self.seen: set[str] = set()

    def book(self, key: str, topic: bool = False) -> Book:
        k = ("topic/" if topic else "") + key
        if k not in self.books:
            self.books[k] = Book(self.folder, key, topic)
        return self.books[k]

    def note(self, what: str, n: int = 1):
        self.notes[what] = self.notes.get(what, 0) + n

    def put(self, title: str, source: str, at: datetime, link: str, kind: str, lang: str, tier: int, desc: str = "", video: str = "", gdelt=False, topics=True, own=frozenset()):
        """One article or video: to every stock and fund it is about."""
        if not self.now - timedelta(days=DAYS) <= at <= self.now + timedelta(minutes=10) or not title:
            return
        verdict = judge(title, link, tier, lang == "zh") if kind != "v" else ""
        if verdict is None:
            return self.note("not news")
        said: dict[str, str] = {}
        found = self.names.find(title, desc, said)
        x = {"t": title[:300], "s": source, "d": stamp(at), "u": clean_link(link), "k": verdict or kind, "l": lang}
        for sid, about in found.items():
            if sid in own:
                continue
            y = dict(x, w=about)
            if gdelt:
                y["g"] = 1
            if video:
                y["x"] = video
            book = self.book(sid)
            self.note("new" if book.add(y) else "known")
            if about and kind != "v":
                book.name(said.get(sid))
        if topics and tier == 2 and x["k"] != "m":
            for k in self._topics(title, found):
                self.book(k, True).add(dict(x, w=1))

    def _topics(self, title: str, found: dict[str, int]) -> list[str]:
        one = len({min([i, *NN.TWIN.get(i, [])]) for i, about in found.items() if about and i not in self.follows}) == 1
        return [k for k in NN.topics(title) if k in self.topics and not (one and k in NN.INDEXES)]          # "Micron falls before the US opening" is no news about the index

    def again(self):
        """The rules for names, kinds or doubles have changed: every stored list is read once more with the new ones (some seconds)."""
        known: dict[str, tuple] = {}

        def find(title: str):
            if title not in known:
                said: dict[str, str] = {}
                known[title] = self.names.find(title, "", said), said
            return known[title]

        def look(key: str, topic: bool, x: dict):
            if x["k"] == "v":
                return x
            verdict = judge(x["t"], x["u"], 2, x["l"] == "zh")
            found = find(x["t"])[0]
            if verdict is None or topic and (verdict or key not in self._topics(x["t"], found)):
                return None
            if verdict or x["k"] == "m":
                x["k"] = verdict or ("r" if self.src.wire(host(x["u"])) else "a")
            if not topic:
                if key not in found and not x.get("e"):                                  # "e": from the site's own archive, which has its own rules
                    return None
                x["w"] = found.get(key, 0)
            return x

        for p in [*self.folder.glob("*.json"), *(self.folder / "topic").glob("*.json")]:
            topic = p.parent != self.folder
            key = p.stem if topic else p.stem.replace("_", ":", 1)
            if topic and key in self.topics or key in self.ids and p.stem != "state":
                b = self.book(key, topic)
                n, names = len(b.items), b.said
                b.again(lambda x: look(key, topic, x))
                if not topic:
                    b.said, dirty = set(), b.dirty
                    for x in b.items:
                        if x["k"] != "v" and x["w"]:
                            b.name(find(x["t"])[1].get(key))
                    b.dirty = dirty or b.said != names
                self.note("gone with the new rules", n - len(b.items))

    # -------------------------------------------------------------- GDELT
    def _file(self, at: datetime):
        """(time, its articles in English and Chinese from sites on the list) or (time, None: no such file, or "error")."""
        url = GAL.format(at)
        try:
            r = self.session.get(url, headers=AGENT, timeout=40)
            if r.status_code in (403, 404):
                return at, None
            if r.status_code != 200:
                return at, "error"
            out = []
            try:
                text = gzip.decompress(r.content)
            except (OSError, EOFError, zlib.error):
                return at, "damaged"
            for line in text.decode("utf-8", "replace").splitlines():
                if '"lang":"en' not in line.replace(" ", "")[:20000] and '"lang":"zh' not in line.replace(" ", "")[:20000]:
                    continue
                try:
                    a = json.loads(line)
                except ValueError:
                    continue
                if not (isinstance(a, dict) and usable(a.get("url")) and isinstance(a.get("title"), str) and a["title"] and isinstance(a.get("lang"), str)):
                    continue
                site = self.src.site(a.get("domain") or host(a["url"]))
                if site:
                    out.append((a, site))
            return at, out
        except (requests.RequestException, OSError):
            return at, "error"

    def _articles(self, rows, at: datetime):
        for a, (source, tier) in rows:
            url, domain = a["url"], a.get("domain") or host(a["url"])
            if url in self.seen or old_page(url, at):
                continue
            self.seen.add(url)
            try:
                d = moment(a.get("date") or "")
                d = d if d.tzinfo else d.replace(tzinfo=UTC)
            except ValueError:
                d = at
            if abs((d - at).total_seconds()) > 86400:
                d = at
            lang = "zh" if a["lang"][:2].lower() == "zh" else "en"
            title = NN.headline(NN.headline(html.unescape(a["title"]), a.get("outletName") or "", domain), source, domain)
            self.put(title, source, d, url, "r" if self.src.wire(domain) else "a", lang, tier, gdelt=True)

    def missing(self) -> list[datetime]:
        """The quarter hours of the last 30 days that haven't been read, newest first."""
        days, out = self.state.setdefault("days", {}), []
        first = (self.now - timedelta(days=DAYS)).strftime("%Y-%m-%d")
        for d in [d for d in days if d < first]:
            del days[d]
        q = self.now.replace(minute=self.now.minute // 15 * 15, second=0, microsecond=0)
        if self.now - q < timedelta(minutes=max(MINUTES) + 1):
            q -= timedelta(minutes=15)
        while q >= self.now - timedelta(days=DAYS):
            have = days.setdefault(q.strftime("%Y-%m-%d"), "." * 96)
            if have[(q.hour * 60 + q.minute) // 15] == ".":
                out.append(q)
            q -= timedelta(minutes=15)
        return out

    def _mark(self, q: datetime, sign: str):
        d, i = q.strftime("%Y-%m-%d"), (q.hour * 60 + q.minute) // 15
        s = self.state["days"][d]
        self.state["days"][d] = s[:i] + sign + s[i + 1:]

    def gdelt(self, until: float) -> int:
        """Reads what is missing, newest first, until the time is over. How many quarter hours are still missing."""
        todo, failed, saved = self.missing(), 0, time.time()
        g = self.state.setdefault("gdelt", {})
        with ThreadPoolExecutor(AT_ONCE) as pool:
            for i in range(0, len(todo), 4):
                if i and time.time() > until or failed >= 3:
                    break
                part = todo[i:i + 4]
                got: dict[datetime, list] = {q: [] for q in part}
                for at, rows in pool.map(self._file, [q + timedelta(minutes=k) for q in part for k in MINUTES]):
                    got[at.replace(minute=at.minute // 15 * 15)].append((at, rows))
                for q in part:
                    late = self.now - q > timedelta(hours=LATE_H)              # a file still damaged then stays so: it counts as missing, not as an error
                    parts = [(at, (None if late else "error") if r == "damaged" else r) for at, r in got[q]]
                    if any(r == "error" for _, r in parts):
                        failed += 1
                        g["failed"] = stamp(self.now)
                        continue
                    n = 0
                    for at, rows in parts:
                        if rows is not None:
                            n += 1
                            self._articles(rows, at)
                    self.note("GDELT files", n)
                    if n:
                        g["read"], g["last"] = stamp(self.now), max(g.get("last") or "", stamp(q))
                    if n or self.now - q > timedelta(hours=LATE_H):
                        self._mark(q, "1" if n else "x")
                if time.time() - saved > 60:                                     # what is read so far is safe if the run is stopped
                    self.save()
                    saved = time.time()
        return len(self.missing())

    # -------------------------------------------------------------- feeds
    def _feed(self, url: str):
        """The entries of a feed; None when it hasn't changed; a text when it can't be read."""
        was = self.state.setdefault("feeds", {}).setdefault(url, {})
        h = dict(AGENT)
        if was.get("etag"):
            h["If-None-Match"] = was["etag"]
        if was.get("mod"):
            h["If-Modified-Since"] = was["mod"]
        for again in (True, False):                                           # one more try after a short wait
            try:
                r = self.session.get(url, headers=h, timeout=25)
                why = None if r.status_code < 500 else f"HTTP {r.status_code}"
            except requests.RequestException as exc:
                why = type(exc).__name__
            if not why:
                break
            if not again:
                return url, why
            time.sleep(AGAIN_S)
        if r.status_code == 304:
            return url, None
        if r.status_code != 200:
            return url, f"HTTP {r.status_code}"
        if r.encoding is None or r.encoding.lower() == "iso-8859-1":
            r.encoding = "utf-8"
        rows = entries(r.text)
        if not rows and "<rss" not in r.text[:2000] and "<feed" not in r.text[:2000]:
            return url, "no feed"
        was.update({k: v for k, v in (("etag", r.headers.get("ETag")), ("mod", r.headers.get("Last-Modified"))) if v})
        return url, rows

    def feeds(self):
        """The RSS feeds and YouTube channels whose time has come."""
        st, t = self.state.setdefault("feeds", {}), int(self.now.timestamp())
        todo = {}
        for f in self.src.feeds:
            if t - st.get(f["url"], {}).get("tried", 0) >= rest(st.get(f["url"], {}), FEED_S):
                todo[f["url"]] = ("feed", f)
        for c in self.channels():
            url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + c["id"]
            if t - st.get(url, {}).get("tried", 0) >= rest(st.get(url, {}), BUSY_S if st.get(url, {}).get("busy", True) else QUIET_S):
                todo[url] = ("video", c)
        for url in [u for u in st if u not in {f["url"] for f in self.src.feeds} and "youtube.com" not in u]:
            del st[url]
        with ThreadPoolExecutor(2) as pool:
            for url, rows in pool.map(self._feed, todo):
                kind, f = todo[url]
                x = st[url]
                x["name"], x["tried"] = f["name"], t
                if isinstance(rows, str):
                    x["failed"], x["why"], x["fails"] = stamp(self.now), rows, x.get("fails", 0) + 1
                    self.note("feeds failed")
                    continue
                x["read"] = stamp(self.now)
                x.pop("why", None), x.pop("fails", None)
                self.note("feeds read")
                for e in rows or []:
                    if not e["at"]:
                        continue
                    lang = "zh" if len(NN.CJK.findall(e["title"])) >= 1 else "en"
                    if kind == "video":
                        self.put(e["title"], f["name"], e["at"], e["link"], "v", lang, 2, desc=e["text"], video=tidy(e["text"]), topics=False, own=f["own"])
                    else:
                        self.put(NN.headline(e["title"], f["name"], host(e["link"])), f["name"], e["at"], e["link"], f["kind"], lang, 2 if f["kind"] != "o" else 1)
                if kind == "video" and rows:
                    times = sorted((e["at"] for e in rows if e["at"]), reverse=True)
                    x["busy"] = len(times) >= 2 and (times[0] - times[-1]) < timedelta(days=3)

    def channels(self) -> list[dict]:
        """The channels of the page "YouTube & news" and the additional ones; own: the bank or firm behind the channel, whose name in a
        title is no news about it."""
        ours = [{"name": c["name"], "id": c["id"], "own": {f"US:{t}" for t in c.get("self") or []}} for c in Book._read(CHANNELS).get("channels") or []]
        have = {c["id"] for c in ours}
        return ours + [dict(c, own=set()) for c in self.src.channels if c["id"] not in have]

    # -------------------------------------------------------------- what the site has already collected
    def seed(self):
        """The videos and newsroom articles of the site's own archive (page "YouTube & news"), once after each of its updates. An
        entry there has a day, no time of day."""
        made = str(self.experts.get("generated") or "")
        if not made or self.state.get("seed") == made:
            return
        for sid, e in (self.experts.get("securities") or {}).items():
            for v in e.get("videos") or []:
                if sid not in self.ids or not v.get("url") or not v.get("published") or (v.get("kind") or "video") == "video" and "youtube.com/watch" not in v["url"]:
                    continue
                d = v["published"][:10]
                if d < (self.now - timedelta(days=DAYS)).strftime("%Y-%m-%d"):
                    continue
                video = (v.get("kind") or "video") == "video"
                if "rthk.hk" in v["url"]:
                    continue
                self.book(sid).add({"t": html.unescape(v["title"])[:300], "s": v.get("channel") or host(v["url"]), "d": d + "T00:00Z", "u": clean_link(v["url"]), "k": "v" if video else "a",
                                    "l": "zh" if NN.CJK.search(v["title"]) else "en", "w": 1 if self.names.find(v["title"]).get(sid) else 0, "e": 1})
        self.state["seed"] = made

    # -------------------------------------------------------------- the end
    def save(self) -> int:
        n = sum(b.save(self.now) for b in self.books.values())
        days = self.state.get("days") or {}
        have = sum(s.count("1") for s in days.values())                          # "x": there was no file, so those hours count as unknown
        self.state.update(made=stamp(self.now), since=self.src.version, full=round(min(1, have / (DAYS * 96)), 4), follows=self.follows,
                          topics={k: NN.TOPICS[k][0] for k in sorted(self.topics)})
        write(self.folder / "state.json", self.state)
        return n

    def tidy_up(self):
        """Once a day every list loses what is older than 30 days, also those without news; lists of names that left the site go."""
        day = self.now.strftime("%Y-%m-%d")
        if self.state.get("rules") != RULES:
            self.again()
            self.state["rules"] = RULES
        if self.state.get("tidied") == day:
            return
        for p in self.folder.glob("*.json"):
            if p.stem == "state" or p.stem.endswith("-2"):
                continue
            sid = p.stem.replace("_", ":", 1)
            if sid in self.ids:
                self.book(sid)
            else:
                p.unlink()
                p.with_name(p.stem + "-2.json").unlink(missing_ok=True)
        self.state["tidied"] = day


def tidy(text: str) -> str:
    """A video's description without its links, hashtags and adverts at the end; at most 700 characters."""
    out = []
    for line in html.unescape(text or "").splitlines():
        s = re.sub(r"\s+", " ", line).strip()
        if re.search(r"https?://|www\.|\bsubscribe\b|follow us|#\w+ #\w+|copyright|©", s, re.I):
            if sum(map(len, out)) > 40:
                break
            continue
        if s:
            out.append(s)
    t = " ".join(out)
    return t if len(t) <= 700 else t[:700].rsplit(" ", 1)[0] + " …"


def entries(xml: str) -> list[dict]:
    """The entries of an RSS or Atom feed: title, link, text, at (time, or None)."""
    out = []
    for m in re.finditer(r"(?s)<(item|entry)[ >].*?</\1>", xml):
        x = m.group(0)
        link = HL._tag(x, "link") or (re.search(r"<link[^>]*href=\"([^\"]+)\"", x) or [None, ""])[1]
        at = HL.when(HL._tag(x, "pubDate") or HL._tag(x, "dc:date") or HL._tag(x, "published") or HL._tag(x, "updated"))
        title, text = HL.text_of(HL._tag(x, "title")), HL._tag(x, "media:description") or HL.text_of(HL._tag(x, "description"))
        if title and usable(link):
            out.append({"title": title, "link": html.unescape(link).strip(), "text": text, "at": at})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=float, default=240)
    a = ap.parse_args(argv)
    t0 = time.time()
    c = Collector(Path(a.data), Path(a.out), datetime.now(UTC))
    c.seed()
    c.tidy_up()
    c.feeds()
    left = c.gdelt(t0 + a.seconds)
    n = c.save()
    print(json.dumps({"news": c.notes, "files": n, "quarters_left": left, "full": c.state["full"], "last": (c.state.get("gdelt") or {}).get("last"),
                      "failed": sorted(x["name"] for x in c.state["feeds"].values() if x.get("why")), "seconds": round(time.time() - t0)}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
