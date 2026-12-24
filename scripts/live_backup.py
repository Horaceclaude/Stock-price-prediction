"""The backup price source, and the switch between the two.

Yahoo Finance is asked first. When it refuses (HTTP 429 or 403), stays silent or leaves securities out, the same round asks Tencent's
public quote address for the missing ones, so the page doesn't wait. One request there names up to 60 securities, so a whole market
takes 10 requests. Tested on December 23, 2026 from GitHub's servers: all 584 US and all 560 Hong Kong securities were answered; the
previous closes of all US ones were the same as Yahoo's within 0.03%.

Every price of either source is checked before it is used, because a wrong price is worse than an old one. The rule:
  * never used: another currency than ours, a trade time in the future (FUTURE_S), a trade older than the one we have; from the
    backup also a price that is not from today;
  * doubtful: more than 20% (JUMP) away from the last price we believed (the first one of a day: from the last close), or a previous
    close more than 10% away from ours. In regular trading the other source is asked in the same round;
  * both sources agree within 10% (AGREE): believed at once, whatever the size, so a real crash or a share split waits for nothing;
  * the other one gives a price that fits ours: that one is used, the doubtful one is thrown away;
  * the other one is silent: the doubtful price counts when the same source says it again in a later round with a newer trade, and only
    up to five times or a fifth of our price (MOST). A slip of the unit (x100, x7.8 = HKD for USD) lies beyond that and waits for the
    other source, or for the next closing price. Of 1.35 million days in this site's price files (December 24, 2026), 1,363 moved by
    more than 20%, 18 more than doubled or halved, and 4 went beyond five times.
What is refused leaves the last good price with its own time, and the job's log counts it. The source of every price is kept with it,
and the page shows it.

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
SAME_CLOSE, OTHER_CLOSE, JUMP, AGREE, MOST = 0.001, 0.10, 0.20, 0.10, 5
FUTURE_S, OLD_S = 120, 300                                 # clocks may differ by this much; an answer older than ours by more than this is an old copy
NO_TRADE, FUTURE, OLDER, CURRENCY = "no trade today", "a trade time in the future", "older than ours", "another currency"      # never used
CLOSE, LARGE, POINT = "another previous close", "a large jump", "a single wrong price in the day"                              # doubtful
EMPTY = "no usable answer"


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


def stop(http, host: str, why) -> None:
    """Nothing more is asked of this source in this round, and it gets its rest, as after a refusal (a web page or HTTP 999 is one too)."""
    if hasattr(http, "open_circuit"):
        http.open_circuit.add(host)
        if hasattr(http, "refusals"):
            http.refusals.setdefault(host, why)


def fetch(http, rows: list[dict], late=lambda: False) -> dict[str, dict]:
    """id -> answer for these index rows. Asks one list after the other and stops when the source refuses."""
    want = {code(r): r["id"] for r in rows if code(r)}
    codes, out, silent = list(want), {}, 0
    for i in range(0, len(codes), BATCH):
        if late() or HOST in http.open_circuit:
            break
        raw = http.get(URL + ",".join(codes[i:i + BATCH]), max_age=0, cache=False, timeout=15, waits=WAITS)
        silent = 0 if raw else silent + 1
        if raw:
            out.update({want[k]: d for k, d in parse(raw.decode("gbk", "replace")).items() if k in want})
        if silent > 1 or (raw and b"v_" not in raw):
            stop(http, HOST, EMPTY)
    return out


def near(x: float, refs: list, by: float) -> bool:
    return any(r and abs(x / r - 1) <= by for r in refs)


def within(x: float, refs: list) -> bool:
    """Not further from one of these prices than MOST: the most that one source alone can say."""
    return any(r and 1 / MOST <= x / r <= MOST for r in refs)


def doubt(p: float, prev: float | None, refs: list, ours: float | None) -> str:
    """"" or why a price must be confirmed. refs: prices of this security that we believe; prev, ours: the previous close as the source
    and as we know it."""
    if ours and prev and abs(prev / ours - 1) > OTHER_CLOSE:
        return CLOSE
    return LARGE if any(refs) and not near(p, refs, JUMP) else ""


def agree(p: float, prev: float | None, other: dict, why: str) -> bool:
    """Does the other source say the same? (the price, and the previous close, which must be there when that one is in doubt)"""
    if abs(p / other["c"][-1] - 1) > AGREE:
        return False
    return abs(prev / other["prev"] - 1) <= AGREE if prev and other.get("prev") else why != CLOSE


def again(jumps: dict, key: str, src: int, p: float, t: int, prev: float | None, refs: list, ours: float | None) -> bool:
    """May a doubtful price count although no other source confirms it now? jumps remembers: key -> {source: [price, time of the trade]}."""
    seen = jumps.setdefault(key, {})
    mine, other = seen.get(src), seen.get(1 - src)
    fits = within(p, refs) and (doubt(p, prev, [], ours) != CLOSE or (abs(p / prev - 1) <= JUMP and within(prev, [ours])))      # a split moves both alike
    if (other and abs(p / other[0] - 1) <= AGREE) or (mine and t > mine[1] and abs(p / mine[0] - 1) <= JUMP and fits):      # said by the other one in a round before, or twice by this one
        jumps.pop(key)
        return True
    if not mine or abs(p / mine[0] - 1) > JUMP:
        seen[src] = [p, t]
    return False


def believable(d: dict, day: str, today: str, latest: float, known_prev: float | None, refs: list, last_t: int | None) -> str:
    """"" when a backup price fits what we know, else the reason why not. day: of its last trade; latest: no trade can be later than this;
    known_prev: the previous close as we know it; refs: prices we believe; last_t: the time of our newest price."""
    t = d["t"][0]
    if t > latest:
        return FUTURE
    if day != today or not d.get("traded"):
        return NO_TRADE
    if last_t and t < last_t <= latest:
        return OLDER
    return doubt(d["c"][0], d.get("prev"), refs, known_prev)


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
