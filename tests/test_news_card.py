"""The news card (site/news.js): the text of "Copy all", the list, and the formula box (site/newsbox.js)."""
import re
import subprocess
import json
from pathlib import Path

import pytest

from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
SITE = Path(__file__).resolve().parents[1] / "site"
NOW = 1_797_811_200          # Dec 20, 2026


def item(k, t, d, **q):
    return {"t": t, "s": q.pop("s", "Reuters"), "d": d, "u": q.pop("u", "https://x/" + re.sub(r"\W", "", t)), "k": k, "l": "en", "w": 1, **q}


ITEMS = [item("a", "Acme wins", "2026-12-20T10:00Z", o=[["CNBC", "https://cnbc.com/1"]], n=3), item("v", "Acme talk", "2026-12-19T10:00Z", s="A Channel", x="What we say\nabout Acme"), item("r", "Acme reports", "2026-12-18T10:00Z", s="PR Newswire"),
         item("m", "Acme class action", "2026-12-17T10:00Z"), item("a", "Beta and Acme", "2026-12-16T00:00Z", w=0, e=1), item("a", "Old Acme story", "2026-11-01T10:00Z")]
BASE = {"r": {"name": "Acme", "symbol": "ACM", "market": "US"}, "items": ITEMS, "days": 30, "now": NOW, "checked": "2026-12-20T16:00Z", "papers": [{"d": "2026-12-15", "t": "", "what": "results", "form": "8-K", "u": "https://sec/1"}]}


def test_copy_all_has_every_headline_link_and_description(tmp_path):
    full, short, empty = js("newscard", {"text": [BASE, {**BASE, "most": 2, "follows": [{"label": "gold", "items": [item("a", "Gold rises", "2026-12-20T09:00Z")]}]}, {**BASE, "items": [], "papers": None, "checked": None}]}, tmp_path)["text"]
    for x in ITEMS[:5]:
        assert x["t"] in full and x["u"] in full and x["s"] in full
    assert "Old Acme story" not in full and "What we say\nabout Acme" in full and "Transcript: not available" in full and "Same story: CNBC https://cnbc.com/1 ; and 2 more" in full
    assert "3 news stories, 1 video, 1 automatic notice, 1 official paper." in full and "(the name is only mentioned)" in full and "[2026-12-16] Beta and Acme" in full and "results (8-K) | https://sec/1" in full
    assert full.index("Acme wins") < full.index("Acme reports") < full.index("Beta and Acme")                                  # newest first
    assert "Acme wins" in short and "Acme talk" in short and "Acme reports" not in short and "only the newest 2 of 4" in short and "Gold rises" in short and "1 news story, 1 video, automatic notices left out" in short
    assert "None in the sources this site reads." in empty and "at an unknown time" in empty and "undefined" not in full + short + empty and "null" not in full + short + empty


def test_the_copied_times_are_new_york_time_or_hong_kong_time_for_a_hong_kong_share(tmp_path):
    ny, hk = js("newscard", {"text": [BASE, {**BASE, "r": {"name": "Acme", "symbol": "0001", "market": "HK"}}]}, tmp_path)["text"]
    assert "[2026-12-20 18:00] Acme wins" in hk and "Times are Hong Kong time." in hk and "last checked 2026-12-21 00:00." in hk
    assert "[2026-12-20 05:00] Acme wins" in ny and "Times are New York time." in ny and "[2026-12-16] Beta and Acme" in ny        # only a date: stays one


def test_a_full_list_says_how_far_back_it_goes_and_a_missing_part_is_named(tmp_path):
    from engine.newsfeed import TOPIC_MAX
    gold = [item("a", f"Gold story {i}", f"2026-12-{20 - i // 10:02d}T{9 - i % 10:02d}:00Z") for i in range(TOPIC_MAX)]
    x = {**BASE, "follows": [{"label": "gold", "items": gold}, {"label": "oil", "items": gold[:3]}], "missing": ["7 older entries could not be loaded."]}
    out = js("newscard", {"text": [x, {**x, "most": 100}], "count": [x, {**x, "most": 2}]}, tmp_path)
    full, short = out["text"]
    assert out["topicMax"] == TOPIC_MAX and "FOLLOWS: GOLD, only the newest 150, back to Dec 5 (150)" in full and "FOLLOWS: OIL (3)" in full and "FOLLOWS: GOLD, only the newest 100, back to Dec 10 (100)" in short       # the oldest one is from midnight UTC: the evening before in New York
    assert full.splitlines()[1] == "WARNING, this copy is not complete: 7 older entries could not be loaded." == short.splitlines()[1]
    assert out["count"] == [{"own": 4, "auto": 1, "follows": 153}, {"own": 2, "auto": 0, "follows": 4}]
    assert len(re.findall(r"^\d+\. \[", full, re.M)) == 4 + 1 + 153 + 1                              # what the button says is what is in the text (and one paper)


def plain_strings(src):
    """the texts between plain quotes of a JavaScript file (templates `…${…}…` are walked through, comments and /patterns/ are left out)"""
    out, stack, i, last = [], ["code"], 0, "("
    while i < len(src):
        c, two = src[i], src[i:i + 2]
        if stack[-1] == "`":                                              # inside a template: only its end and ${ matter
            if two == "${":
                stack.append("${")
                i += 1
            elif c == "`":
                stack.pop()
                last = "x"
            i += 2 if c == "\\" else 1
            continue
        if two in ("//", "/*"):
            i = src.find("\n", i) if two == "//" else src.find("*/", i) + 2
            continue
        m = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[a-z]*").match(src, i) if c == "/" and last in "(,=:[!&|?{};>+" else re.compile(r"(['\"])((?:\\.|(?!\1).)*)\1").match(src, i) if c in "'\"" else None
        if m:
            out += [m[2]] if c in "'\"" else []
            i, last = m.end(), "x"
            continue
        if c == "`" or c == "{":
            stack.append(c)
        elif c == "}" and len(stack) > 1:
            stack.pop()
        last = last if c.isspace() else c
        i += 1
    assert stack == ["code"]
    return out


def test_no_program_code_in_what_the_card_says():
    """a "${…}" inside plain quotes would be shown as it stands"""
    assert plain_strings('a(`x ${b ? "only ${N}" : \'y\'} "no"`); /["`]/.test("z")') == ["only ${N}", "y", "z"]
    for name in ("news.js", "experts.js", "quick.js"):
        assert not [x for x in plain_strings((SITE / name).read_text(encoding="utf-8")) if "${" in x], name


def test_a_file_that_is_not_there_is_not_a_file_that_failed():
    """LIVE.file: null in both cases, and why[path] tells them apart; a failed file is asked for once more"""
    code = """
    const calls = {}; global.window = { addEventListener() {} }; global.document = { addEventListener() {}, hidden: false, querySelectorAll: () => [] }; global.location = { hostname: "x.github.io", pathname: "/y/" };
    global.fetch = (u) => { const p = u.split("/live/")[1] || u; calls[p] = (calls[p] || 0) + 1;
      const s = p === "news/none.json" ? 404 : p === "news/late.json" && calls[p] > 1 || p === "news/here.json" ? 200 : p === "status.json" ? 404 : 500;
      return Promise.resolve({ ok: s === 200, status: s, json: () => Promise.resolve({ id: p }) }); };
    require(%s); const F = window.LIVE.file;
    (async () => { const out = {}; for (const k of ["here", "none", "late", "bad"]) { const p = `news/${k}.json`, d = await F(p); out[k] = [!!d, F.why[p]]; } console.log(JSON.stringify(out)); process.exit(0); })();
    """ % json.dumps(str(SITE / "live.js"))
    got = json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True, timeout=60).stdout)
    assert got == {"here": [True, ""], "none": [False, "none"], "late": [True, ""], "bad": [False, "error"]}


def test_items_are_shown_safely(tmp_path):
    bad = item("a", "<img src=x onerror=alert(1)>", "2026-12-20T10:00Z", u="javascript:alert(1)", s="<b>x</b>")
    (h,) = js("newscard", {"items": [[bad, NOW]]}, tmp_path)["items"]
    assert "<img" not in h and "javascript:" not in h and "<b>x" not in h and 'href="#"' in h


def test_the_formula_box_adds_up():
    """the table of the page shows the inputs and terms of the same formula"""
    q = {"p": 5, "n": 1, "v": 2.4, "last": 12, "month": 150, "up": 2, "down": 1, "k": 1, "e": 1, "at": "2026-12-20T16:00Z"}
    code = f"const B=require({json.dumps(str(SITE / 'newsbox.js'))});console.log(JSON.stringify([B.table({json.dumps(q)}),B.table({{}})]))"
    full, empty = json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True, timeout=60).stdout)
    points = [float(x.replace("−", "-")) for x in re.findall(r'class="num"><b>([+−]?\d+\.\d\d)</b>', full)]
    assert points == [5, 2, .5, 0, 1, -1, 0, 0, 0, 7.5] and "12 ÷ (150 ÷ 30) = 2.40" in full
    assert "unavailable" in empty and re.findall(r'class="num"><b>([+−]?\d+\.\d\d)</b>', empty)[-1] == "5.00"


def test_the_daily_record_is_never_changed(tmp_path):
    import gzip
    import importlib.util
    spec = importlib.util.spec_from_file_location("news_log", SITE.parent / "scripts" / "news_log.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    row = lambda news: {"d": "2026-12-22", "g": 50, "v": "Avoid", "pts": {"news": news}, "plan": {"e": 10.5}, "nw": {"eq": {"p": 2, "at": "2026-12-22T21:00Z"}}}      # noqa: E731
    assert m.add({"rows": {"US:A": row(6)}}, tmp_path) == 1 and m.add({"rows": {"US:A": row(9), "US:B": {**row(5), "nw": {}}}}, tmp_path) == 1
    lines = gzip.decompress((tmp_path / "news_log" / "2026-12.csv.gz").read_bytes()).decode().splitlines()
    assert lines[0].split(",") == m.COLUMNS and lines[1] == "2026-12-22,US:A,2026-12-22T21:00Z,,,,2,0,0,0,0,0,0,0,0,0,0,0,6,50,Avoid,10.5" and lines[2].startswith("2026-12-22,US:B,,,,,,,,0") and len(lines) == 3


def test_a_lost_zero_comes_back_and_a_real_gap_stays(tmp_path):
    """Until December 28, 2026 the zeros of V were left out of the file: 660 of 1,144 names. A V nobody could know stays empty."""
    import gzip
    import importlib.util
    spec = importlib.util.spec_from_file_location("news_log", SITE.parent / "scripts" / "news_log.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    line = lambda sid, at, v, last, month: f"2026-12-24,{sid},{at},{v},{last},{month},0,0,3,0,0,0,0,0,0,0,0,0,5,50,Avoid,10.5"      # noqa: E731
    old = [",".join(m.COLUMNS), line("US:A", "T1", "2.0", "2", "30"), line("US:B", "T1", "", "", "9"), line("US:C", "T1", "", "", ""), line("US:D", "T2", "", "", "9"), line("US:E", "", "", "", "")]
    path = tmp_path / "news_log" / "2026-12.csv.gz"
    path.parent.mkdir()
    path.write_bytes(gzip.compress(("\n".join(old) + "\n").encode()))
    row = {"d": "2026-12-28", "g": 50, "v": "Avoid", "pts": {"news": 5}, "plan": {"e": 10.5}, "nw": {"eq": {"v": 0, "last": 0, "month": 9, "at": "T3"}}}
    assert m.add({"rows": {"US:A": row}}, tmp_path) == 1
    new = gzip.decompress(path.read_bytes()).decode().splitlines()
    assert new[2] == line("US:B", "T1", "0", "0", "9") and [new[i] for i in (0, 1, 3, 4, 5)] == [old[i] for i in (0, 1, 3, 4, 5)]
    assert new[6].startswith("2026-12-28,US:A,T3,0,0,9,") and m.mended("\n".join(new) + "\n") == "\n".join(new) + "\n"


def test_the_score_file_keeps_a_volume_of_zero():
    text = (SITE.parent / "scripts" / "quick_grades.js").read_text(encoding="utf-8")
    code = text[text.index("const VOLUME = "):text.index("// one row of quick_grades.json")]
    out = json.loads(subprocess.run([NODE, "-e", code + 'console.log(JSON.stringify([some({ v: 0, last: 0, month: 9, p: 0, n: 1, at: "" }), some({ v: null, last: 0, month: 0 })]));'], capture_output=True, text=True, check=True).stdout)
    assert out == [{"v": 0, "last": 0, "month": 9, "n": 1, "at": ""}, {"last": 0, "month": 0}]
