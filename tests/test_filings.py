"""Official company news (engine/data/filings.py): what each SEC filing and HKEXnews announcement is taken for, the
results calendar kept current by it, and what happens when a list can't be read. No network: every row below is real,
copied from the SEC's filing lists and from HKEXnews in December 2026."""
import json
from datetime import date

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
    def __init__(self, sec=None, hk_rows=None, refuse=()):
        self.sec, self.hk, self.refuse, self.ages = sec or {}, hk_rows, set(refuse), []

    def get_json(self, url, params=None, max_age=None, **k):
        if "sec.gov" in url:
            cik = int(url.split("CIK")[1].split(".")[0])
            return {"filings": {"recent": self.sec[cik]}} if cik in self.sec else None
        s = params["fromDate"]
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
