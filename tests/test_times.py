"""The site's one rule for times, dates and money: a Hong Kong security has Hong Kong time and Hong Kong dollars, everything else New York
time, in the US order ("Thu, Dec 24, 2026"), whatever clock the reader's own device has."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1] / "site"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")

CODE = """
const s = %s, L = require(s + "/lang.js"), V = require(s + "/live.js"), C = require(s + "/pagecore.js"), N = require(s + "/news.js"), B = require(s + "/brief.js");
const t = "2026-12-24T03:05:00Z", now = new Date("2026-12-24T14:00:00Z"), sec = Date.parse(t) / 1000, two = (f) => ["HK", "US"].map(f);
const text = (m) => N.text({ r: { name: "A", symbol: "A", market: m }, items: [{ d: "2026-12-24T03:05:00+00:00", t: "T", s: "S", u: "https://x", k: "r" }], papers: null, follows: [], days: 30, now: now / 1000, checked: t, missing: [] });
console.log(JSON.stringify({
  day: [L.date("2026-12-24", { weekday: 1, year: 1 }), L.date("2026-12-24"), L.date(t, { market: "HK" }), L.date(t)],
  moment: two((m) => C.siteTime(t, m)).concat(C.siteTime(t), C.siteTime(null)),
  price: two((m) => V.when(sec, m, now)),
  open: two((m) => V.marketLine(m, null, now)),
  update: two((m) => V.whenText(m, new Date("2026-12-28T08:40:00Z"), now)),
  item: two((m) => N.itemHTML({ d: "2026-12-24T03:05:00+00:00", t: "T", s: "S", u: "https://x", k: "r" }, now / 1000 + 9e5, null, m).replace(/<[^>]*>/g, " ")),
  copy: two(text),
}));"""


def run(zone):
    out = subprocess.run(["node", "-e", CODE % json.dumps(str(SITE))], capture_output=True, text=True, env={**os.environ, "TZ": zone})
    assert out.returncode == 0, out.stderr[-800:]
    return json.loads(out.stdout)


def test_the_readers_own_clock_never_matters():
    got = run("America/New_York")
    assert got == run("Asia/Hong_Kong") == run("Europe/London")
    assert got["day"] == ["Thu, Dec 24, 2026", "Dec 24", "Dec 24", "Dec 23"]
    assert got["moment"] == ["Dec 24, 2026, 11:05 HKT", "Dec 23, 2026, 22:05 New York time", "Dec 23, 2026, 22:05 New York time", "unknown"]
    assert got["price"] == ["11:05 HKT", "Wed Dec 23, 22:05 New York time"]                           # a Hong Kong price: Hong Kong time only
    assert "on Monday at 09:30 HKT (Sun 20:30 New York time)" in got["open"][0] and "today at 09:30 New York time." in got["open"][1]
    assert got["update"][0] == "on Monday at 16:40 HKT (03:40 New York time)" and got["update"][1] == "on Monday at 03:40 New York time"
    assert "Dec 24, 11:05 HKT" in got["item"][0] and "Dec 23, 22:05 New York time" in got["item"][1]
    assert "[2026-12-24 11:05]" in got["copy"][0] and "Times are Hong Kong time." in got["copy"][0]
    assert "[2026-12-23 22:05]" in got["copy"][1] and "Times are New York time." in got["copy"][1]


def test_no_page_asks_for_the_readers_clock_or_writes_the_day_first():
    for f in sorted(SITE.glob("*.js")):
        t = f.read_text(encoding="utf8")
        assert not re.search(r"your (own |local )?time\b(?! frame|s )", re.sub(r"your goal and your time", "", t)), f.name
        assert "resolvedOptions" not in t and "toLocaleString(undefined, { timeZone" not in t, f.name
        assert len(re.findall('"en-GB"', t)) == (1 if f.name in ("live.js", "tomorrow.js") else 0), f.name       # these two: only to take a date apart


ISO = re.compile(r"(?<![\w/-])\d{4}-\d\d-\d\d(?![\w-])")                                              # "2026-12-24"; not a file name, not "2026-12-24b" (a version)


def shown(html):
    """What a reader can see of a piece of page: its text, and the texts that open over it."""
    return re.sub(r"<[^>]*>", " ", html) + " ".join(re.findall(r'(?:title|aria-label|data-pro|data-plain)="([^"]*)"', html))


def test_a_day_is_written_as_dec_24_2026_wherever_a_reader_sees_it(tmp_path):
    from tests.test_site_js import js
    fx = json.loads((Path(__file__).parent / "fixtures" / "lesson_records.json").read_text(encoding="utf-8"))
    seen = {f"lesson {x['id']}, {r['id']}": x["html"] for r in js("lessons", fx, tmp_path) for x in r["lessons"]}
    assert any("Oct 9, 2007 → Mar 9, 2009" in t for t in seen.values())                               # the crises of the stress test
    notes = ["next results expected around 2027-01-28 (SEC 8-K item 2.02)", "results days move 7.6x the normal variance; next results expected around 2027-01-28 (SEC 8-K item 2.02)",
             "price data cleaned: history before 2022-03-01 not used (data break)", "a sentence nobody knows yet, of 2026-12-24"]
    calls = [["INVEST", "shortTermCard", [r]] for r in fx["records"]] + [["WORDS", "tr", [t]] for t in notes] + [["L", "days", ["file_2026-12-24.txt, version 2026-12-24b, on 2026-12-24."]]]
    calls += [["PAGECORE", "marketWarning", [{"open": True, "missing": True}, "2026-12-24"]], ["PAGECORE", "shown", [{"price": 1, "price_date": "2026-12-24"}, None, {"open": True, "missing": True}, 1, None, 0]]]
    got = js("cards", calls, tmp_path)
    n = len(fx["records"])
    seen.update({f"card {i}": t or "" for i, t in enumerate(got[:n])})
    assert any("Results" in t or "results" in t for t in got[:n] if t) and all("Jan 28, 2027" in t for t in got[n] + got[n + 1]) and all("Mar 1, 2022" in t for t in got[n + 2])
    assert got[n + 4] == "file_2026-12-24.txt, version 2026-12-24b, on Dec 24, 2026."
    seen.update({f"note {i}": " ".join(t) for i, t in enumerate(got[n:n + 4] + [got[-2], got[-1]["warn"]])})
    assert "of Dec 24, 2026." in seen["note 4"] and "of Dec 24, 2026." in seen["note 5"]
    assert {k: ISO.search(shown(t)).group() for k, t in seen.items() if ISO.search(shown(t))} == {}


def test_no_page_prints_a_day_of_the_data_as_it_is_stored():
    days = r"(published|price_date|next_results_date|fiscal_year_end|archive_since|first_archive|last_results|worst_date|since|start|end)"
    for f in sorted(SITE.glob("*.js")):
        t = f.read_text(encoding="utf8")
        assert not re.findall(r"\$\{(?:esc\()?(?:\w+|\(\w+ \|\| \{\}\))(?:\[\d\])?\." + days + r"(?: \|\| \"[^\"]*\")?\)?\}", t), f.name
