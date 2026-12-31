"""Official company news (engine/data/filings.py): what each SEC filing and HKEXnews announcement is taken for, the
results calendar kept current by it, and what happens when a list can't be read. No network: every row below is real,
copied from the SEC's filing lists and from HKEXnews in December 2026."""
import json
from datetime import date, datetime

import pytest

from engine.data import filings as FIL

CRM = {"form": ["S-3ASR", "10-Q", "8-K", "4", "8-K", "8-K"], "items": ["", "", "2.02,9.01", "", "7.01,9.01", "5.07"],
       "filingDate": ["2026-12-03", "2026-12-03", "2026-12-02", "2026-12-01", "2026-10-20", "2026-06-12"],
       "acceptanceDateTime": ["2026-12-03T23:34:00.000Z", "2026-12-03T23:25:00.000Z", "2026-12-02T21:06:00.000Z", "2026-12-01T22:00:00.000Z",
                              "2026-10-20T13:16:00.000Z", "2026-06-12T20:30:00.000Z"],
       "accessionNumber": [f"0001108524-26-00000{i}" for i in range(6)], "primaryDocument": ["a.htm"] * 6}


def hk(code, when, cat, title, link="/listedco/x.pdf"):
    return {"STOCK_CODE": code, "DATE_TIME": when, "LONG_TEXT": cat, "TITLE": title, "FILE_LINK": link}


HK_ROWS = [
    hk("03800", "16/12/2026 12:20", "Announcements and Notices - [Change in a Director&#x27;s or Supervisor&#x27;s Biographical Details]",
       "ANNOUNCEMENT PURSUANT TO RULE 13.51B(2) OF THE LISTING RULES INVESTIGATION INVOLVING A DIRECTOR"),
    hk("02076", "08/12/2026 18:38", "Announcements and Notices - [Issue of Convertible Securities &#x2f; Issue of Shares under a General Mandate]",
       "INSIDE INFORMATION PROPOSED OFFERING OF APPROXIMATELY US$480 MILLION CONVERTIBLE SENIOR NOTES"),
    hk("01088", "01/12/2026 17:03", "Announcements and Notices - [Placing &#x2f; Issue of Shares under a General Mandate]",
       "COMPLETION OF PLACING OF NEW H SHARES UNDER GENERAL MANDATE"),
    hk("09961<br/>09962", "02/12/2026 06:10", "Announcements and Notices - [Quarterly Results]", "ANNOUNCEMENT OF THE THIRD QUARTER OF 2026 RESULTS"),
    hk("01347", "01/12/2026 20:14", "Announcements and Notices - [Final Results &#x2f; Other - Miscellaneous]",
       "SUPPLEMENTAL ANNOUNCEMENT IN RELATION TO THE ANNUAL REPORT FOR THE YEAR ENDED 31 DECEMBER 2025"),
    hk("01860", "22/12/2026 19:52", "Next Day Disclosure Returns - [Share Buyback]<br/>", "Next Day Disclosure Return"),
    hk("01860", "21/12/2026 19:52", "Next Day Disclosure Returns - [Share Buyback]<br/>", "Next Day Disclosure Return"),
    hk("01860", "18/12/2026 19:52", "Next Day Disclosure Returns - [Share Buyback]<br/>", "Next Day Disclosure Return"),
    hk("00005", "02/12/2026 09:00", "Monthly Returns", "Monthly Return for Equity Issuer"),
]


class FakeHttp:
    def __init__(self, sec=None, hk_rows=None, refuse=(), dividends=()):
        self.sec, self.hk, self.refuse, self.ages, self.dividends = sec or {}, hk_rows, set(refuse), [], dividends

    def get_json(self, url, params=None, max_age=None, **k):
        if "sec.gov" in url:
            cik = int(url.split("CIK")[1].split(".")[0])
            return {"filings": {"recent": self.sec[cik]}} if cik in self.sec else None
        s = params["fromDate"]
        if params["t1code"] == "10000":                                  # the search for dividend forms, over several days
            if self.dividends is None:
                return None
            on = lambda r: "".join(reversed(r["DATE_TIME"][:10].split("/")))  # noqa: E731
            return {"result": json.dumps([r for r in self.dividends if s <= on(r) <= params["toDate"]])}
        self.ages.append((s, max_age))
        if s in self.refuse:
            return None
        day = f"{s[6:]}/{s[4:6]}/{s[:4]}"
        return {"result": json.dumps([r for r in self.hk or [] if r["DATE_TIME"].startswith(day)])}


def test_us_filing_types():
    c = FIL.classify_us
    assert c("8-K", "2.02,9.01") == "results" and c("8-K", "2.02,2.05,9.01") == "results"
    assert c("8-K", "4.02,2.02") == "restate" and c("8-K", "1.03") == "bankrupt" and c("8-K", "2.06,7.01") == "impair"
    assert c("8-K", "5.02,7.01") == "people" and c("8-K/A", "7.01") == "update" and c("8-K", "3.02,8.01") == "dilute"
    assert c("8-K", "5.07") is None and c("8-K", "9.01") is None and c("4", "") is None and c("424B2", "") is None   # votes, exhibits, bank notes
    assert c("6-K", "") == "report6k" and c("NT 10-Q", "") == "late" and c("424B5", "") == "offer"


def test_hk_announcement_types():
    c = FIL.classify_hk
    a = "Announcements and Notices - [{}]".format
    assert c(a("Profit Warning"), "PROFIT WARNING") == "warn"
    assert c(a("Inside Information"), "INSIDE INFORMATION POSITIVE PROFIT ALERT") == "good"          # good news in the same category
    assert c(a("Inside Information"), "INSIDE INFORMATION PROFIT WARNING") == "warn"
    assert c(a("Final Results"), "ANNOUNCEMENT OF FINAL RESULTS FOR THE YEAR ENDED 31 DECEMBER 2025") == "results"
    assert c(a("Change in Directors / Interim Results"), "RESIGNATION AND APPOINTMENT OF DIRECTOR") != "results"
    assert c(a("Placing"), "PLACING OF NEW SHARES UNDER GENERAL MANDATE") == "dilute"
    assert c(a("Placing"), "COMPLETION OF PLACING OF NEW SHARES") == "update"                         # a later step, not new news
    assert c("(Cancelled since Headlines Superseded and Replaced) Announcements and Notices - [Placing]", "PLACING") is None
    # the chairman of 2096 is under investigation (18 Dec 2026): the title doesn't say so, the pair of categories does
    both = a("Inside Information / Change in a Director's or Supervisor's Biographical Details")
    assert c(both, "INSIDE INFORMATION AND ANNOUNCEMENT MADE PURSUANT TO LISTING RULES 13.51(2) AND 13.51B(2)") == "legal"
    assert c(a("Inside Information"), "INSIDE INFORMATION ANNOUNCEMENT PURSUANT TO RULE 13.51B(2) OF THE LISTING RULES") == "legal"
    assert c(a("Change in a Director's or Supervisor's Biographical Details"), "CHANGE OF DIRECTOR'S INFORMATION") is None
    assert c(a("Inside Information / Other - Trading Update / Change in a Director's or Supervisor's Biographical Details"), "UPDATE") != "legal"
    assert c("Monthly Returns", "Monthly Return") is None and c("Circulars - [Rights Issue]", "RIGHTS ISSUE") is None


def test_collect_reads_both_markets_and_dates_us_news_in_new_york():
    metas = [{"id": "US:CRM", "market": "US", "cik": 1108524}, {"id": "US:XXX", "market": "US", "cik": 5}, {"id": "US:SPY", "market": "US", "is_etf": True, "cik": 1},
             {"id": "HK:3800", "market": "HK", "hk_code": 3800}, {"id": "HK:9961", "market": "HK", "hk_code": 9961}, {"id": "HK:1347", "market": "HK", "hk_code": 1347},
             {"id": "HK:1860", "market": "HK", "hk_code": 1860}, {"id": "HK:0005", "market": "HK", "hk_code": 5}, {"id": "HK:2800", "market": "HK", "is_etf": True, "hk_code": 2800}]
    http = FakeHttp({1108524: CRM}, HK_ROWS)
    out = FIL.collect(http, metas, today=date(2026, 12, 22), window=24)
    assert out["read"] == {"US": 1, "HK": 5} and out["missed"] == {"US": ["US:XXX"]}
    assert "US:XXX" not in out["checked"] and "HK:0005" in out["checked"] and "HK:0005" not in out["securities"]    # checked: nothing of note
    crm = out["securities"]["US:CRM"]
    assert [x["k"] for x in crm] == ["results"] and (crm[0]["d"], crm[0]["t"]) == ("2026-12-02", "16:06")           # 21:06 UTC
    assert crm[0]["i"] == "2.02" and crm[0]["u"].startswith("https://www.sec.gov/Archives/edgar/data/1108524/")
    assert out["results"]["US:CRM"] == ["2026-12-02"]
    assert out["securities"]["HK:3800"][0]["k"] == "legal" and "Director's" in out["securities"]["HK:3800"][0]["c"]
    assert out["results"]["HK:9961"] == ["2026-12-02"] and "HK:1347" not in out["results"]                          # a supplement is not a results day
    bb = out["securities"]["HK:1860"]
    assert [x["d"] for x in bb] == ["2026-12-22", "2026-12-21"] and bb[-1]["n"] == 2                                 # 3 buy-back days in 2 rows
    # days that can still change are read again, older ones are kept for good
    ages = dict(http.ages)
    assert ages["20261222"] == 1800 and ages["20261220"] == 1800 and ages["20261215"] is None


def test_a_market_that_cannot_be_read_is_not_reported_as_checked():
    metas = [{"id": "HK:3800", "market": "HK", "hk_code": 3800}]
    out = FIL.collect(FakeHttp({}, HK_ROWS, refuse={"20261222"}), metas, today=date(2026, 12, 22))
    assert out["read"]["HK"] == 0 and out["checked"] == [] and out["missed"]["HK"] == ["2026-12-22"]


def test_results_calendar_is_extended_not_replaced():
    ev = {"results_dates": ["2026-08-26"], "source": "SEC 8-K item 2.02"}
    assert FIL.merge_results(ev, ["2026-08-26", "2026-12-02"], "US")["results_dates"] == ["2026-08-26", "2026-12-02"]
    guess = {"results_dates": ["2026-03-01"], "source": "statement availability dates"}
    assert FIL.merge_results(guess, ["2026-12-02"], "US") == {"results_dates": ["2026-12-02"], "source": "SEC 8-K item 2.02"}
    assert FIL.merge_results(guess, ["2026-12-02"], "HK") == guess          # a few weeks of HKEX news alone is not a calendar
    assert FIL.merge_results(ev, [], "US") == ev and FIL.merge_results(None, [], "HK") is None


def test_refresh_between_full_runs(tmp_path, monkeypatch):
    pytest.importorskip("pandas")
    """the lists are read again between two full runs; a worse reading never replaces a good one"""
    import pandas as pd
    from engine.data import universe
    monkeypatch.setattr(universe, "us_universe", lambda http: pd.DataFrame({"id": ["US:CRM", "US:OTHER"], "cik": [1108524, 7]}))
    index = [{"id": "US:CRM", "m": "US", "s": "CRM", "t": "S"}, {"id": "HK:3800", "m": "HK", "s": "3800", "t": "S"}, {"id": "US:SPY", "m": "US", "s": "SPY", "t": "ETF"}]
    (tmp_path / "index.json").write_text(json.dumps(index))
    old = {"generated_utc": "2026-12-21T22:00+00:00", "read": {"US": 1, "HK": 1}, "checked": ["US:CRM", "HK:3800"], "securities": {}}
    (tmp_path / "filings.json").write_text(json.dumps(old))
    today = date(2026, 12, 22)
    assert FIL.refresh(FakeHttp({1108524: CRM}, HK_ROWS, refuse={"20261222"}), tmp_path, today) is None        # Hong Kong's list is incomplete
    assert json.loads((tmp_path / "filings.json").read_text()) == old
    assert FIL.refresh(FakeHttp({}, HK_ROWS), tmp_path, today) is None                                          # the SEC doesn't answer
    assert json.loads((tmp_path / "filings.json").read_text()) == old
    assert FIL.refresh(FakeHttp({1108524: CRM}, HK_ROWS), tmp_path, today) == {"US": 1, "HK": 1}
    new = json.loads((tmp_path / "filings.json").read_text())
    assert new["checked"] == ["US:CRM", "HK:3800"] and set(new["securities"]) == {"US:CRM", "HK:3800"} and "results" not in new


# ---------------------------------------------------------------------- ex-dividend dates (texts copied from the forms of December 2026, shortened)
def form(kind, declared, paid, ex, status="New announcement", nature="Ordinary", rate=""):
    return (f"EF001 Page 1 of 2 v 1.1.2 Cash Dividend Announcement for Equity Issuer Status {status} Information relating to the dividend Dividend type {kind}\r\n"
            f"Dividend nature {nature} For the financial year end Not applicable Dividend declared {declared} Date of shareholders' approval Not applicable "
            f"Default currency and amount in which the dividend will be paid {paid} Exchange rate {rate or 'To be announced'} Ex-dividend date {ex} "
            f"Latest time to lodge transfers of securities 28 December 2026 16:30 Record date 31 December 2026")


HH = form("Other\nSpecial Dividend", "HKD 0.44 per share", "HKD 0.44 per share", "23 December 2026", "Update to previous announcement", "Special", "HKD 1 : HKD 1")
BANK = form("Interim (Semi-annual)", "RMB 2.1575 per 10 share", "HKD amount to be announced", "29 December 2026")
RMB = form("Interim (Semi-annual)", "RMB 5.8 per 10 share", "HKD 0.67744 per share", "06 January 2027", rate="RMB 1 : HKD 1.1680")
RMB_HKD = form("Interim (Semi-annual)", "RMB 0.5 per share", "HKD 0.584 per share", "30 December 2026", rate="RMB 1 : HKD 1.1680")
QQQ1 = form("Fourth quarter", "To be announced", "To be announced", "18 December 2026")
QQQ2 = form("Fourth quarter", "USD 1.18121 per unit", "USD 1.18121 per unit", "18 December 2026", "Update to previous announcement", rate="USD 1 : USD 1")


def test_dividend_forms_are_read():
    f = FIL.parse_dividend_form
    assert f(HH) == {"x": "2026-12-23", "ccy": "HKD", "amt": 0.44, "hkd": 1.0, "rmb": None, "k": "other special dividend/special", "up": True}
    assert f(RMB)["rmb"] == 1.168
    b = f(BANK)
    assert (b["x"], b["ccy"], round(b["amt"], 5), b["hkd"], b["up"]) == ("2026-12-29", "RMB", 0.21575, None, False)      # "per 10 share"
    assert f(RMB)["ccy"] == "HKD" and f(RMB)["amt"] == 0.67744 and f(RMB_HKD)["amt"] == 0.584
    assert f(QQQ1)["amt"] is None and f(QQQ1)["x"] == "2026-12-18" and f(QQQ2)["amt"] == 1.18121
    assert f(form("Interim", "HKD 1 per share", "HKD 1 per share", "To be announced")) is None and f("") is None


def test_a_later_form_replaces_the_one_it_updates():
    def r(d, x, k="Other Monthly/Ordinary", up=False, a=0.15):
        return {"d": d, "t": "17:00", "x": x, "k": k, "up": up, "a": a, "u": f"{d}{x}"}
    cur = lambda *rows: sorted((q["d"], q["x"]) for q in FIL.current_dividends(list(rows)))      # noqa: E731
    # the ex-date moved from 24 to 23 December: only the update counts
    assert cur(r("2026-12-10", "2026-12-24"), r("2026-12-15", "2026-12-23", up=True)) == [("2026-12-15", "2026-12-23")]
    # two updates of one dividend
    assert cur(r("2026-12-04", "2026-12-18"), r("2026-12-10", "2026-12-21", up=True), r("2026-12-20", "2026-12-18", up=True)) == [("2026-12-20", "2026-12-18")]
    # a monthly payer: December's update replaces December's first form, not November's
    assert cur(r("2026-11-15", "2026-11-27"), r("2026-12-15", "2026-12-30"), r("2026-12-20", "2026-12-30", up=True)) == [("2026-11-15", "2026-11-27"), ("2026-12-20", "2026-12-30")]
    # the same form published twice on one day (3190.HK, 25 November 2026) counts once
    assert cur(r("2026-11-25", "2026-12-18", a=0.25), dict(r("2026-11-25", "2026-12-18", a=0.25), t="18:00")) == [("2026-11-25", "2026-12-18")]
    # an ordinary and a special dividend with the same ex-date both count
    assert len(cur(r("2026-12-10", "2026-12-23"), r("2026-12-10", "2026-12-23", k="Other/Special"))) == 2


def test_ex_dividend_dates_are_kept_and_extended(monkeypatch):
    pytest.importorskip("pandas")                # the forms are read by the nightly update, which has it
    from engine.data import hkex
    texts = {"hh1.pdf": HH.replace("Update to previous announcement", "New announcement").replace("23 December", "24 December"), "hh2.pdf": HH, "bank.pdf": BANK, "rmb.pdf": RMB_HKD, "q1.pdf": QQQ1, "q2.pdf": QQQ2}
    asked = []
    monkeypatch.setattr(hkex, "pdf_text", lambda http, url, news_id=None: asked.append(url) or texts.get(url.split("/")[-1]))
    row = lambda code, when, pdf: hk(code, when, "Announcements and Notices - [Dividend or Distribution (Announcement Form)]", "DIVIDEND", "/a/" + pdf)  # noqa: E731
    rows = [row("01112", "10/12/2026 17:00", "hh1.pdf"), row("01112", "15/12/2026 17:59", "hh2.pdf"), row("03618", "15/12/2026 20:51", "bank.pdf"),
            row("00005", "15/12/2026 21:00", "rmb.pdf"), row("03455<br/>83455", "04/12/2026 16:31", "q1.pdf"), row("09999", "15/12/2026 09:00", "not-ours.pdf")]
    codes = {1112: "HK:1112", 3618: "HK:3618", 5: "HK:0005", 3455: "HK:3455"}
    out = FIL.hk_dividends(FakeHttp(dividends=rows), codes, date(2026, 12, 21))
    d = out["dividends"]
    assert out["dividends_read"] == "2026-12-21" and out["rmb"] == 1.168 and len(asked) == 5                              # only our own securities
    assert [(q["x"], q["a"]) for q in d["HK:1112"]] == [("2026-12-23", 0.44)]
    assert d["HK:3618"][0]["a"] == round(0.21575 * 1.168, 4) and d["HK:3618"][0]["raw"] == "RMB 0.21575"                  # at the newest rate on a form
    assert d["HK:3455"][0]["a"] is None                                                                                   # not announced yet
    # next day: only the new form is read, and it replaces the old entry
    asked.clear()
    more = rows + [row("03455<br/>83455", "22/12/2026 12:01", "q2.pdf")]
    new = FIL.hk_dividends(FakeHttp(dividends=more), codes, date(2026, 12, 22), old=out)
    assert [u.split("/")[-1] for u in asked] == ["q2.pdf"] and [q["a"] for q in new["dividends"]["HK:3455"]] == [round(1.18121 * 7.8, 4)]
    assert new["dividends"]["HK:1112"] == d["HK:1112"] and new["dividends_read"] == "2026-12-22"
    # the list can't be read: the old one stays, and the same days are asked for again
    assert FIL.hk_dividends(FakeHttp(dividends=None), codes, date(2026, 12, 23), old=new) == new
    # a form that can't be read is tried again (the day does not count as read); dates more than 10 days old are dropped
    late = FIL.hk_dividends(FakeHttp(dividends=[row("01112", "05/01/2027 17:59", "gone.pdf")]), codes, date(2027, 1, 5), old=new)
    assert late["dividends_read"] == "2026-12-22" and set(late["dividends"]) == {"HK:3618", "HK:0005"}
    # no time left: nothing more is downloaded, and the day does not count as read either
    asked.clear()
    short = FIL.hk_dividends(FakeHttp(dividends=more), codes, date(2026, 12, 22), old=out, budget=-1)
    assert not asked and short["dividends_read"] == "2026-12-21" and short["dividends"]["HK:1112"] == d["HK:1112"]


# ---------------------------------------------------------------------- rights issues, splits, gifts of shares
NWD = """PROPOSED RIGHTS ISSUE ON THE BASIS OF ELEVEN (11) RIGHTS SHARES FOR EVERY ONE (1) SHARE HELD ON THE RECORD DATE at the Subscription Price of
HK$0.90 per Rights Share. Date of the EGM . . . . . . Wednesday, 6 January 2027 Last day of dealings in the Shares on a cum-rights basis . . . . . Thursday, 7 January
2027 First day of dealings in the Shares on an ex-rights basis . . . . . . . Friday, 8 January 2027 Record Date . . . . Thursday, 14 January 2027. a discount of approximately
26.9% to the theoretical ex-rights price of approximately HK$1.23 per Share, based on the closing price of HK$4.87 on 12 November 2026"""


def test_days_and_terms_of_new_shares_are_read_from_the_announcement():
    p = FIL.parse_change
    got = p(NWD, "rights")
    assert got == {"x": "2027-01-08", "n": 11, "per": 1, "p": 0.9}
    # as the exchange works out its previous close: 26.86 before China Resources Land's 15 new shares at HK$21.82 for every 100 became 26.203
    crl = p("basis of fifteen (15) Rights Shares for every one hundred (100) existing Shares ... Subscription Price of HK$21.82 per Rights Share ... First day of dealings in the "
            "Shares on ex-rights basis relating to the Rights Issue . . . . . Wednesday, 30 December 2026", "rights")
    assert crl == {"x": "2026-12-30", "n": 15, "per": 100, "p": 21.82} and round(26.86 * FIL.change_factor({"k": "rights", **crl}, 26.86), 3) == 26.203
    assert round(2.525 * FIL.change_factor({"k": "rights", **got}, 2.525), 4) == 1.0354
    assert FIL.change_factor({"k": "rights", **crl}, 20.0) is None                              # dearer than the market: nobody takes them
    assert FIL.change_factor({"k": "bonus", "n": 1, "per": 10}, 11.0) == pytest.approx(10 / 11) and FIL.change_factor({"k": "gift"}, 5) is None
    # a split is said to become effective; a bonus issue has an ex-dividend date; a letter lost at the end of a line
    assert p("the Share Subdivision has become effective on Friday, July 10, 2026 (the \u201cEffective Date\u201d)", "split") == {"x": "2026-07-10"}
    assert p("SHARE CONSOLIDATION BECOMING EFFECTIVE ON 14 OCTOBER 2026", "merge") == {"x": "2026-10-14"}
    assert p("Ex-dividend date 19 November 2026", "bonus") == {"x": "2026-11-19"}
    assert p("dealing in the Shares on an ex\ufffeentitlement basis Thursday, 3 December 2026", "gift") == {"x": "2026-12-03"}
    assert p("The dates will be announced in due course.", "rights") is None
    # a fund that only may consolidate its units one day (ChinaAMC, Dec 1, 2026): not a day on which it happens
    assert p("the Instrument is revised with effect from 1 December 2026 (the \u201cEffective Date\u201d) regarding consolidation of Shares", "merge") is None


def test_announced_changes_are_kept_and_replaced_by_the_newest_paper(monkeypatch):
    pytest.importorskip("pandas")                # the papers are read by the nightly update, which has it
    from engine.data import hkex
    first = NWD.replace("Friday, 8 January", "Thursday, 7 January").replace("Thursday, 7 January\n2027 First", "Wednesday, 6 January 2027 First")
    texts, asked = {"nov.pdf": first, "dec.pdf": NWD, "split.pdf": "the Share Subdivision became effective on Friday, July 10, 2026"}, []
    monkeypatch.setattr(hkex, "pdf_text", lambda http, url, news_id=None: asked.append(url.split("/")[-1]) or texts.get(url.split("/")[-1]))
    A, C = "Announcements and Notices - [Rights Issue]", "Circulars - [Rights Issue]"
    title = "PROPOSED RIGHTS ISSUE ON THE BASIS OF ELEVEN (11) RIGHTS SHARES"
    rows = [hk("00017<br/>04526", "15/11/2026 18:00", A, title, "/a/nov.pdf"), hk("00017", "11/12/2026 06:13", C, title, "/a/dec.pdf"), hk("09999", "11/12/2026 06:13", C, title, "/a/other.pdf"),
            hk("02525", "10/07/2026 08:00", "Announcements and Notices - [Capital Reorganisation]", "SHARE SUBDIVISION BECOMING EFFECTIVE", "/a/split.pdf"),
            hk("00586", "06/11/2026 08:00", A, "CONSOLIDATION OF THE FINANCIAL RESULTS", "/a/results.pdf")]
    found = [rows]
    search = lambda http, words, start, end: None if found[0] is None else [r for r in found[0] if words in r["TITLE"] and start <= datetime.strptime(r["DATE_TIME"], "%d/%m/%Y %H:%M").date() <= end]      # noqa: E731
    monkeypatch.setattr(FIL, "title_search", search)
    codes = {17: "HK:0017", 2525: "HK:2525", 586: "HK:0586"}
    early = FIL.hk_changes(None, codes, date(2026, 11, 20))
    assert [q["x"] for q in early["changes"]["HK:0017"]] == ["2027-01-07"] and set(early["changes"]) == {"HK:0017"} and asked == ["nov.pdf"]       # the split is long past
    asked.clear()
    now = FIL.hk_changes(None, codes, date(2026, 12, 12), old={**early, "changes_read": "2026-12-10"})
    q = now["changes"]["HK:0017"]
    assert asked == ["dec.pdf"] and len(q) == 1 and (q[0]["x"], q[0]["n"], q[0]["p"], q[0]["d"]) == ("2027-01-08", 11, 0.9, "2026-12-11") and now["changes_read"] == "2026-12-12"
    long = {**now, "changes": {"HK:0017": [{**q[0], "s": 2.5e9, "f": 0.41}]}}
    saved, found[0] = found[0], []
    assert FIL.hk_changes(None, codes, date(2027, 7, 20), old=long)["changes"] == long["changes"] and FIL.hk_changes(None, codes, date(2027, 8, 1), old=long)["changes"] == {}
    found[0] = saved
    found[0] = None                                                                              # the list can't be read: nothing is lost, and the same days are asked for again
    assert FIL.hk_changes(None, codes, date(2026, 12, 14), old=now) == now
    found[0] = [hk("00017", "05/01/2027 20:00", A, "LAPSE OF THE RIGHTS ISSUE", "/a/off.pdf")]
    assert FIL.hk_changes(None, codes, date(2027, 1, 5), old=now)["changes"] == {}
    found[0] = []
    assert FIL.hk_changes(None, codes, date(2027, 1, 18), old=now)["changes"] == now["changes"] and FIL.hk_changes(None, codes, date(2027, 1, 19), old=now)["changes"] == {}
