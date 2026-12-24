"""Pro and Plain wording (site/lang.js, site/words.js): every text exists in both versions, both say the same thing as
far as a program can check it (the same numbers), and every sentence the nightly engine writes has a plain version.
tests/fixtures/engine_phrases.json holds one example of each engine sentence the site shows (all 1,144 securities,
Dec 21, 2026). Needs Node.js (present on GitHub's runners); skipped where it is missing."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
HERE = Path(__file__).parent


def js(mode, tmp_path, *inputs):
    out = tmp_path / f"{mode}.json"
    subprocess.run([NODE, str(HERE / "js" / "wording.js"), mode, *map(str, inputs), str(out)], check=True, timeout=120)
    return json.loads(out.read_text())


NUM = re.compile(r"(?<![\w.,#&])(\d[\d,]*(?:\.\d+)?)(?![\w]*\d)")
# the same amount said another way: number -> what may stand for it in the other version (another number or a word)
SAME = {"95": ["19", "20", "5"], "99": ["100", "1"], "80": ["8", "10", "20"], "97.5": ["2.5"], "90": ["10", "1", "0.9"], "50": ["1", "2", "half", "halved", "middle"], "100": ["doubled"],
        "30": ["3", "10"], "5": ["20", "1", "95", "week"], "10": ["90", "1", "two week", "two-week", "decile"], "1": ["100", "99", "next", "a day", "a week", "a year", "within a", "the day", "year", "one", "first", "period"],
        "12": ["year"], "52": ["year"], "252": ["year"], "14": ["typical day"], "0": ["out of 100", "no "], "0.9": ["90"], "8": ["step by step", "80"], "20": ["5", "95"], "1.96": ["2.5"], "1.645": ["20"]}
# numbers a plain text may add because they only explain a scale or a count ("0 = no skill", "3 steps", "each 1 risked")
EXPLAINS = {"0", "1", "2", "3", "10", "19", "20", "100", "2.5"}
WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10"}


def bare(t):
    """without the code inside {...}, the tags, and the examples (which have their own numbers)"""
    t = re.sub(r'<span class="eg">.*?</span>', " ", t)
    while True:
        u = re.sub(r"\{[^{}]*\}", " ", t)
        if u == t:
            break
        t = u
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s:\s*1\b(?![.,]\d)|\(1 − p\)", " ", t)          # "2 : 1" (each 1 risked) and a formula's own 1
    return re.sub(r"Examples?:.*?(?:(?<=[a-z0-9%)])\.(?= [A-Z]|$)|$)", " ", t)


def numbers(t):
    return [x.rstrip(",") for x in NUM.findall(t)]


def one_sided(pro, plain):
    a, b = bare(pro), bare(plain)
    A, B = numbers(a), numbers(b)
    la, lb = a.lower(), b.lower()
    said = lambda n, there, low: n in there or any(e in there if e[0].isdigit() else e in low for e in SAME.get(n, [])) or any(v == n and re.search(rf"\b{w}\b", low) for w, v in WORDS.items())
    lost = [n for n in dict.fromkeys(A) if not said(n, B, lb)]
    added = [n for n in dict.fromkeys(B) if n not in EXPLAINS and not said(n, A, la)]
    return lost, added


def test_every_engine_sentence_has_a_plain_version(tmp_path):
    r = js("phrases", tmp_path, HERE / "fixtures" / "engine_phrases.json")
    assert r["missing"] == []
    assert len(r["pairs"]) > 300
    for kind, src, pro, plain in r["pairs"]:
        assert pro.strip() and plain.strip(), src
        if kind == "tr":
            assert pro != plain, f"no plain wording: {src}"
            lost, _ = one_sided(pro, plain)
            assert not lost, f"number missing in the plain version: {lost} in {plain!r} (from {pro!r})"


def test_both_versions_carry_the_same_numbers(tmp_path):
    pairs = js("literals", tmp_path)
    assert len(pairs) > 900
    bad = [(f, n, *one_sided(a, b), a[:160], b[:160]) for f, n, a, b in pairs if a != b and any(one_sided(a, b))]
    assert not bad, "\n".join(map(str, bad[:20]))
    empty = [(f, n) for f, n, a, b in pairs if bool(a.strip()) != bool(b.strip()) and len(a + b) > 60]
    assert not empty, f"a longer text with one version empty: {empty}"


def test_equations_and_glossary_have_both_versions(tmp_path):
    r = js("registers", tmp_path)
    eqs = r["equations"]
    assert sorted(e["n"] for e in eqs) == list(range(1, 91))
    for e in eqs:
        for k in ("name", "np", "pro", "p", "why", "wp", "f", "src"):
            assert isinstance(e.get(k), str) and e[k].strip(), f"Eq {e['n']}: {k} is missing"
        assert e["pro"] != e["p"] and e["why"] != e["wp"], f"Eq {e['n']}"
    for k, v in r["glossary"].items():
        assert len(v) == 4 and all(isinstance(x, str) and x.strip() for x in v), k
        assert v[1] != v[3], f"glossary {k}: the plain explanation repeats the professional one"
    for k, v in r["tiers"].items():
        assert v["text"] != v["ptext"], k


def test_switch_helpers(tmp_path):
    x = js("registers", tmp_path)["lang"]
    assert x["mode"] == "plain"                                      # a new visitor gets the plain version
    assert x["same"] == "Hold"                                       # ratings are the same word in both versions
    assert x["two"] == '<span class="lp">volatility</span><span class="ln">swings</span>'
    assert x["p"] == '<p class="lp small">a</p><p class="ln small">b</p>'
    assert x["join"] == ["Pro 5%", "Plain 5%"] and x["one"] == ["Hold", "Hold"]
    assert x["dual"] == '<span class="lp">a &lt; b</span><span class="ln">a &amp; b</span>'       # escaped
    assert 'value="x&quot;y" selected' in x["opt"] and 'data-lp-text="Pro" data-ln-text="Plain">Plain</option>' in x["opt"]
    assert x["attr"] == ' title="Plain &lt;t&gt;" data-lp-title="Pro &quot;t&quot;" data-ln-title="Plain &lt;t&gt;"'


def test_the_page_has_one_switch_and_shows_one_version():
    html, css = (HERE.parent / "site" / "index.html").read_text(), (HERE.parent / "site" / "style.css").read_text()
    assert html.count('data-wording-btn="pro"') == 1 and html.count('data-wording-btn="plain"') == 1
    assert html.index('src="lang.js"') < html.index("<body")          # before anything is drawn, so the page never flickers
    assert 'html[data-wording="pro"] .ln, html[data-wording="plain"] .lp { display: none !important; }' in css
