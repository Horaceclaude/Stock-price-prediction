"""The tabs Trade, 1 year, Company and Score, the Invest page and the maths page: typed values, the price a calculation
starts from, the direct answers and the sentences beside the numbers. They run in Node.js (skipped where it is missing)."""
import json
import math
import re
import subprocess

import pytest

from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


def call(tmp_path, *calls):
    return js("cards", [list(c) for c in calls], tmp_path)


def two(html):
    """(Pro, Plain) as a reader sees them: the other wording and all tags removed."""
    t = str.maketrans({"\u00a0": " "})
    pro = re.sub(r'<(span|p|li)[^>]*class="[^"]*\bln\b[^"]*"[^>]*>.*?</\1>', "", html, flags=re.S)
    plain = re.sub(r'<(span|p|li)[^>]*class="[^"]*\blp\b[^"]*"[^>]*>.*?</\1>', "", html, flags=re.S)
    return tuple(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", x)).translate(t).strip() for x in (pro, plain))


# ------------------------------------------------------------------ what a reader types
def test_a_value_outside_the_limits_is_refused_with_a_message_and_never_replaced(tmp_path):
    o = {"min": 0.1, "max": 5, "unit": "%", "keep": "1%"}
    r = call(tmp_path, ["SIMPLE", "check", ["50", o]], ["SIMPLE", "check", ["2.5", o]], ["SIMPLE", "check", ["", o]], ["SIMPLE", "check", ["", {**o, "empty": None}]],
             ["SIMPLE", "check", ["0", {"above": 0, "max": 100}]], ["SIMPLE", "check", ["abc", o]], ["SIMPLE", "check", ["", {**o, "empty": 7}, True]])
    assert not r[0]["ok"] and r[0]["v"] is None
    for text in r[0]["say"]:
        assert "from 0.1% to 5%" in text and "1%" in text
    assert r[1] == {"ok": True, "v": 2.5}
    assert not r[2]["ok"]                                  # empty where a number is needed
    assert r[3] == {"ok": True, "v": None}                 # empty where that means "none"
    assert not r[4]["ok"] and "above 0 and up to 100" in r[4]["say"][0]
    assert not r[5]["ok"]
    assert not r[6]["ok"]                                  # the browser says the text is no number


def test_costs_outside_the_limits_are_ignored_even_if_an_older_visit_saved_them(tmp_path):
    lim = js("cards", [["FEES", "get", [{"market": "HK", "currency": "HKD", "price": 100, "short_term": {}}]]], tmp_path)[0]
    assert 0 <= lim["brokerage"] <= 0.05 and lim["position"] >= 1
    code = """global.window = {}; const store = { "fees:HK": JSON.stringify({ brokerage: 5, minComm: 99999, position: -4, exchange_stamp: 0.0011 }) };
      global.localStorage = { getItem: (k) => store[k] || null, setItem() {}, removeItem() {} }; require("./site/lang.js"); window.localStorage = global.localStorage;
      const F = require("./site/fees.js"); console.log(JSON.stringify(F.get({ market: "HK", currency: "HKD", price: 100, short_term: {} })));"""
    x = json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True).stdout)
    assert x["brokerage"] == lim["brokerage"] and x["minComm"] == lim["minComm"] and x["position"] == lim["position"] and x["exchange"] == 0.0011


# ------------------------------------------------------------------ the starting price is the one in the header
def test_the_starting_price_is_the_headers_or_the_dated_close(tmp_path):
    r = {"price": 360.6, "price_date": "2026-12-23"}
    a, b, c = call(tmp_path, ["SIMPLE", "fromHeader", [r, {"price": 357.6, "kind": "live", "at": "10:40 HKT", "date": "2026-12-24"}]],
                   ["SIMPLE", "fromHeader", [r, {"price": 360.6, "kind": "close", "date": "2026-12-23"}]], ["SIMPLE", "fromHeader", [r, None]])
    assert a["price"] == 357.6 and a["live"] and all("10:40 HKT" in x for x in a["when"])
    for x in (b, c):
        assert x["price"] == 360.6 and not x["live"] and all("23 Dec 2026" in w for w in x["when"])


# ------------------------------------------------------------------ "as promised" needs both promises
def test_a_missed_bad_case_is_never_called_as_promised(tmp_path):
    ok = {"n": 250, "inside_rate": 0.8, "breach_05_rate": 0.056, "kupiec_05_pvalue": 0.66, "pass": True}
    r = call(tmp_path, ["SELLCORE", "promises", [ok]], ["SELLCORE", "promises", [{**ok, "breach_05_rate": 0.1, "kupiec_05_pvalue": 0.002}]],
             ["SELLCORE", "promises", [{"n": 50, "inside_rate": 0.74, "breach_05_rate": 0.1, "kupiec_05_pvalue": 0.16, "pass": True}]],
             ["SELLCORE", "promises", [{**ok, "inside_rate": 0.7, "pass": False}]], ["SELLCORE", "promises", [{"n": 12, "inside_rate": 0.8, "breach_05_rate": 0.0, "pass": True}]],
             ["SELLCORE", "promises", [{"n": 250, "inside_rate": 0.8, "breach_05_rate": 0.1, "pass": True}]], ["SELLCORE", "promises", [{"n": 500, "inside_rate": 0.8, "pass": True}]])
    assert r[0]["off"] == [] and not r[0]["few"]
    assert r[1]["off"] == ["often"]
    assert r[2]["off"] == [] and r[2]["few"] and r[2]["seen"] == 5 and math.isclose(r[2]["due"], 2.5)      # 10% instead of 5%, but only 50 tests: cannot tell
    assert r[3]["off"] == ["narrow"]
    assert r[4]["few"] and r[4]["fewRange"]
    assert r[5]["off"] == ["often"]                        # without the stored test the same test is done here
    assert r[6]["few"] and r[6]["seen"] is None            # the bad case was not measured: no "as promised"


# ------------------------------------------------------------------ the simulator's picture
def test_the_two_names_under_the_simulators_chart_never_touch(tmp_path):
    band = {"values": [[0.95 + 0.02 * k] * 5 for k in range(5)]}
    for width in (320, 366, 720):
        for start in ("now", "last close"):
            svg = call(tmp_path, ["SIMUI", "svgPaths", [[100 + k % 3 for k in range(20)], None, band, [], 101, None, None, "HKD", 5, None, width, start]])[0]
            assert f'viewBox="0 0 {width} ' in svg and "today" not in svg
            assert all(float(x) >= 11 for x in re.findall(r'font-size="([\d.]+)"', svg))      # one unit is one pixel, so 11 is 11 px
            x, anchor = re.search(r'<text x="([\d.]+)" y="[\d.]+" text-anchor="(\w+)"[^>]*>' + start, svg).groups()
            right = float(x) + (0 if anchor == "end" else len(start) * 3.1)
            end = float(re.search(r'<text x="([\d.]+)"[^>]*text-anchor="end"[^>]*>\+5 trading days', svg).group(1))
            assert right <= end - len("+5 trading days") * 5.6
