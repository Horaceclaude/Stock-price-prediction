"""Hong Kong option prices (Eq 27): the "not ready yet" answer of the exchange is never stored, every option class goes to the
share the exchange's own list gives it, and the page says honestly whether options are listed at all."""
import io
import time
import zipfile
from datetime import date

import pytest

from engine import run
from engine.data import hkex
from engine.data import http as HT

DAY = date(2026, 12, 22)
ZIP = "https://www.hkex.com.hk/eng/market/rm/rm_dcrm/riskdata/srprices/RP006_261222.zip"


def packed(name, text):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(name, text)
    return b.getvalue()


NOT_READY = packed("rp006.txt", '"No File Available Yet"\r\n')      # what the exchange sent before the file was out (Dec 23, 2026), with HTTP 200


def line(ser, group, cls, name, price, iv=None):
    return f'"01","{ser}","SOM","{group}","{cls}","{name}","HKD",{price},{price},0.000,{"" if iv is None else iv}'


def option_file(rows):
    out = ['"H","RP006-FINAL","DCASS","20261222","20261222203530","SEOCH",01']
    for cls, name, spot, iv, group in rows:
        out.append(line(f"{cls}SP", group, cls, name, spot))
        for k, step in ((.9, 3), (1.0, 0), (1.1, -2)):
            for month in ("A7", "L7"):                             # January and December 2027
                out.append(line(f"{cls}{spot * k:.2f}{month}", group, cls, name, 1.5, iv + step))
    return packed("20261222_1_rp006-final_o.raw", "\r\n".join(out))


READY = option_file([("TCH", "TENCENT HOLDINGS", 344.6, 31.8, "STOCK OPTIONS"), ("CLI", "CHINA LIFE INSURANCE CO. LTD.", 22.26, 38.0, "STOCK OPTIONS"),
                     ("ZTE", "ZTE", 19.97, 52.0, "STOCK OPTIONS 2"), ("TCA", "TCH CAP. ADJ.", 344.6, 99.0, "STOCK OPTIONS"), ("RKB", "RMB HKB", 75.0, 20.0, "RMB STOCK OPTIONS")])


class Web:
    """stands in for the internet: {url: [answers, the last one repeated]}; counts the questions"""
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.asked.append(url)
        a = self.answers.get(url) or [None]
        body = a.pop(0) if len(a) > 1 else a[0]
        return type("Answer", (), {"status_code": 404 if body is None else 200, "content": body, "headers": {}})()


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setattr(HT.Http, "_pace", lambda self, host: None)

    def make(answers, cache="cache"):
        h = HT.Http(cache_dir=tmp_path / cache)
        h.session = Web(answers)
        return h
    return make


def test_the_not_ready_answer_is_not_stored(web):
    http = web({ZIP: [NOT_READY, READY]})
    assert hkex.option_iv(http, DAY).empty                         # 16:40 in Hong Kong: the file comes out in the evening
    iv = hkex.option_iv(http, DAY)
    assert set(iv.cls) == {"TCH", "CLI", "ZTE", "TCA"}
    asked = http.session.asked.count(ZIP)
    assert len(hkex.option_iv(http, DAY)) == 4 and http.session.asked.count(ZIP) == asked == 2       # the real file is stored


def test_a_not_ready_answer_from_before_is_asked_for_again(web):
    http = web({ZIP: [NOT_READY, READY]})
    http.get(ZIP, max_age=None)                                    # stored by the old code
    assert http.get(ZIP, max_age=None) == NOT_READY
    assert len(hkex.option_iv(http, DAY)) == 4


def test_every_class_goes_to_its_own_share(web):
    iv = hkex.option_iv(web({ZIP: [READY]}), DAY)
    m = run.option_map(iv)
    # by name and price China Resources Beer (HK$23.34) used to get China Life's options (HK$22.26)
    assert set(m) == {"HK:0700", "HK:2628", "HK:0763"} and m["HK:0700"]["atm_iv"] == pytest.approx(.318) and m["HK:2628"]["cls"] == "CLI"
    assert m["HK:0700"]["days"] == 371 and m["HK:0700"]["days_near"] == 37 and m["HK:0700"]["date"] == DAY
    assert run.option_map(None) == {} == run.option_map(iv.iloc[:0])


def test_the_list_of_classes_comes_from_the_exchange_and_has_a_copy(web, monkeypatch):
    NOW = time.time()
    rows = "".join(f"<tr><td>{i}</td><td>{100 + i}</td><td>Company&nbsp;{i}</td><td>{chr(65 + i // 26)}{chr(65 + i % 26)}X</td><td>1,000</td></tr>" for i in range(1, 121))
    got = hkex.option_classes(web({hkex.OPTION_LIST: [f"<table><tr><th>No.</th></tr>{rows}</table>".encode()]}))
    assert len(got) == 120 and got["ABX"] == 101
    for i, broken in enumerate((None, b"<html>we are busy</html>")):      # no list, none stored: our own copy of December 9, 2026
        own = hkex.option_classes(web({hkex.OPTION_LIST: [broken]}, f"empty{i}"))
        assert len(own) == 166 and own["TCH"] == 700 and own["CLI"] == 2628 and own["COL"] == 688
    monkeypatch.setattr(HT.time, "time", lambda: NOW + 30 * 86400)        # a month later the page is broken: the older good list wins
    assert hkex.option_classes(web({hkex.OPTION_LIST: [b"<html>we are busy</html>"]})) == got
