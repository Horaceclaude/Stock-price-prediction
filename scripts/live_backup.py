"""The backup price source, and the switch between the two.

Yahoo Finance is asked first. When it refuses (HTTP 429 or 403), stays silent or leaves securities out, the same round asks Tencent's
public quote address for the missing ones, so the page doesn't wait. One request there names up to 60 securities, so a whole market
takes 10 requests. Tested on 23 December 2026 from GitHub's servers: all 584 US and all 560 Hong Kong securities were answered; the
previous closes of all US ones were the same as Yahoo's within 0.03%.

A backup price is checked before it is used (believable()), because a wrong price is worse than an old one: its trade must be from
today and not older than ours, its previous close must fit ours, and a jump of more than 20% counts only when the next round
confirms it. The source of every price is kept with it, and the page shows it.

After a refusal Yahoo rests for 15 minutes, then 30, then 60. After the rest one request of 20 securities goes first; only when it is
answered do the others follow. Two good rounds, and everything is as before. The rest is written into status.json, so that the next
job keeps to it.

The address is public and needs no key, but it is not an official service: no terms for this use were found, and it can end any day.
Without it the site works as before: the last good price stays, with its time and a warning."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

URL = "https://qt.gtimg.cn/q="
HOST = "qt.gtimg.cn"
NAMES = ["Yahoo Finance", "Tencent"]                       # the numbers in the price rows (field 10); the page has the same list (site/live.js)
BATCH = 60
WAITS = (5, 15)                                            # seconds before the second and the third try
ZONES = {"HK": "Asia/Hong_Kong", "US": "America/New_York"}
INDEXES = {"_GSPC": "usINX", "_HSI": "hkHSI"}
REST_S = (900, 1800, 3600)                                 # how long the first source rests after its first, second, third ... refusal
SAME_CLOSE, OTHER_CLOSE, JUMP = 0.001, 0.10, 0.20
NO_TRADE = "no trade today"


def code(row: dict) -> str | None:
    """The source's name for a security: hk00700, usAAPL, usBRK.B."""
    if row.get("id") in INDEXES:
        return INDEXES[row["id"]]
    s = str(row.get("s") or "")
    if row.get("m") == "HK":
        return f"hk{int(s):05d}" if s.isdigit() else None
    return "us" + s.replace("-", ".") if s else None


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and x > 0 else None


def parse(text: str) -> dict[str, dict]:
    """v_usAAPL="200~name~AAPL.OQ~price~previous close~first price~volume~...~30 time~...~33 high~34 low~..."; -> the shape of a Yahoo
    answer (live_prices.parse_spark), so both sources go through the same steps."""
    out = {}
    for line in text.split(";"):
        k, _, v = line.strip().partition("=")
        f = v.strip().strip('"').split("~")
        if not k.startswith("v_") or len(f) < 35 or k[2:4] not in ("hk", "us"):
            continue
        market = k[2:4].upper()
        try:
            at = datetime.strptime(f[30].replace("/", "-"), "%Y-%m-%d %H:%M:%S").replace(tzinfo=ZoneInfo(ZONES[market]))
        except ValueError:
            continue
        p, t = _num(f[3]), int(at.astimezone(timezone.utc).timestamp())
        if p is None:
            continue
        first, vol = _num(f[5]), _num(f[6])
        traded = first is not None and vol is not None                 # a security nobody has traded today has no first price
        out[k[2:]] = {"t": [t], "c": [p], "prev": _num(f[4]), "src": 1, "traded": traded,
                      "meta": {"regularMarketTime": t, "regularMarketPrice": p, "regularMarketDayHigh": _num(f[33]), "regularMarketDayLow": _num(f[34]),
                               "regularMarketVolume": vol, "first": first}}
    return out


def fetch(http, rows: list[dict], late=lambda: False) -> dict[str, dict]:
    """id -> answer for these index rows. Asks one list after the other and stops when the source refuses."""
    want = {code(r): r["id"] for r in rows if code(r)}
    codes, out = list(want), {}
    for i in range(0, len(codes), BATCH):
        if late() or HOST in http.open_circuit:
            break
        raw = http.get(URL + ",".join(codes[i:i + BATCH]), max_age=0, cache=False, timeout=15, waits=WAITS)
        if raw:
            out.update({want[k]: d for k, d in parse(raw.decode("gbk", "replace")).items() if k in want})
    return out


def believable(d: dict, sid: str, day: str, today: str, known_prev: float | None, last: float | None, last_t: int | None, jumps: dict) -> str:
    """"" when a backup price may be used, else the reason why not. day: of its last trade; known_prev: the previous close as we know it;
    last and last_t: our newest price and its time; jumps: large moves waiting for a second reading."""
    p, prev, t = d["c"][0], d.get("prev"), d["t"][0]
    if day != today or not d.get("traded"):
        return NO_TRADE
    if last_t and t < last_t:
        return "older than ours"
    if known_prev and prev and abs(prev / known_prev - 1) > OTHER_CLOSE:
        return "another previous close"
    ref = last or known_prev
    if ref and abs(p / ref - 1) > JUMP:
        seen = jumps.get(sid)
        jumps[sid] = p
        if not seen or abs(p / seen - 1) > 0.05:
            return "a large jump, waiting for a second reading"
    jumps.pop(sid, None)
    return ""


class Switch:
    """Which source a round asks first, decided from how the first source has answered."""

    def __init__(self, saved: dict | None = None):
        s = saved or {}
        self.level, self.good, self.jumps = int(s.get("level") or 0), 0, {}
        try:
            self.until = datetime.fromisoformat(str(s.get("rest_until")).replace("Z", "+00:00")).timestamp()
        except ValueError:
            self.until = 0.0
        self.why = s.get("why")

    def rests(self, now: float) -> bool:
        return now < self.until

    def gently(self) -> bool:
        return self.level > 0

    def told(self, now: float, asked: bool, refused: bool, share: float, why=None) -> None:
        """After a round. asked: the first source was asked; refused: it said no (or never answered); share: how many it answered."""
        if not asked:
            return
        if refused:
            self.level, self.good, self.why = min(self.level + 1, len(REST_S)), 0, why
            self.until = now + REST_S[self.level - 1]
        elif self.level:
            self.good = self.good + 1 if share >= 0.9 else 0
            if self.good >= 2:
                self.level, self.good, self.why = 0, 0, None

    def state(self) -> dict:
        return {"level": self.level, "why": self.why,
                "rest_until": datetime.fromtimestamp(self.until, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if self.level else None}
