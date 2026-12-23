"""Company news by fixed rules (engine/headlines.py): what analysts did, dangers, results dates; and that a pause is caught up with."""
from datetime import date, datetime, timedelta, timezone

from engine import headlines as H

DAY = date(2026, 12, 20)


def act(s):
    a = H.action(s, DAY)
    return a and {k: v for k, v in a.items() if k != "d"}


def test_analyst_actions_are_read_from_the_articles_fixed_phrases():
    assert act("KeyCorp dropped their price target on shares of Constellation Energy from $321.00 to $308.00 and set an “overweight” rating for the company in a research report on Wednesday, December 9th") \
        == {"firm": "KeyCorp", "from": 321.0, "to": 308.0, "now": "overweight", "k": "cut"}
    assert act("Finally, Barclays lowered Waste Management from an “overweight” rating to an “equal weight” rating and decreased their price target for the company from $283.00 to $258.00 in a research note on Wednesday, December 16th") \
        == {"firm": "Barclays", "from": 283.0, "to": 258.0, "was": "overweight", "now": "equal weight", "k": "down"}
    assert act("Oppenheimer restated an “outperform” rating and issued a $263.00 target price (down from $264.00) on shares of Waste Management in a research report on Thursday, October 29th")["k"] == "cut"
    assert act("Stephens raised shares of First Merchants to a “hold” rating in a research report on Tuesday, September 22nd") == {"firm": "Stephens", "now": "hold", "k": "up"}
    assert act("Mizuho started coverage on shares of KKR & Co. Inc. in a report on Tuesday, November 17th")["k"] == "start"
    # nothing happened, or a computer's rating: no event
    assert act("Citigroup reiterated a “buy” rating and set a $250.00 target price on shares of KLA in a report on Friday, October 30th") is None
    assert act("Weiss Ratings cut Carvana from a “buy (b-)” rating to a “hold (c+)” rating in a research report on Wednesday, September 23rd") is None
    assert act("Wall Street Zen upgraded Aptiv from a “sell” rating to a “hold” rating in a research report on Thursday, December 10th") is None


def test_ratings_have_an_order():
    ranks = [H.rank(x) for x in ("strong sell", "underperform", "hold", "sector perform", "outperform", "strong-buy", "tender")]
    assert ranks == [0, 1, 2, 2, 3, 4, None]


def test_dangers_are_found_by_words_and_adverts_of_law_firms_are_not():
    yes = {"The Justice Department sued the company over its fees": "probe", "Ford is recalling 300,000 trucks over faulty brakes": "recall",
           "The FDA extended its review timeline for povetacicept by up to three months, delaying a potential decision": "refused",
           "The company cut its full-year guidance after a weak quarter": "outlook", "Hackers stole data of 2 million customers, the company confirmed": "breach",
           "Its late-stage trial did not meet the primary goal": "trial", "The company filed for Chapter 11 protection": "insolvent", "CEO John Smith resigned with immediate effect": "boss"}
    assert {k: H.danger(k) for k in yes} == yes
    for t in ("Pomerantz LLP announced an investigation into claims on behalf of J&J investors", "Several firms are promoting a securities class action against ServiceNow",
              "Zacks Research cut its EPS forecasts for fiscal 2027", "The court dismissed the case against the company", "The FDA approved its new drug after a delay",
              "A sector-wide selloff followed weak guidance from a rival", "The company raised its full-year outlook", "Analysts recall that the stock was cheaper"):
        assert H.danger(t) is None, t


def test_results_dates_and_years():
    assert H.results_day("WM will report fourth-quarter and full-year 2026 results after market close on February 3, 2027", DAY) == date(2027, 2, 3)
    assert H.results_day("The company is expected to be issuing its quarterly earnings data before the market opens on Thursday, January 21st", DAY) == date(2027, 1, 21)
    assert H.results_day("The company last announced its quarterly earnings on Tuesday, October 27th", DAY) is None
    assert H.day_of("December", "31", date(2027, 1, 5)) == date(2026, 12, 31)


ROWS = [{"id": "US:KKR", "s": "KKR", "m": "US", "n": "KKR & Co. Inc.", "t": "S"}, {"id": "HK:0700", "s": "0700.HK", "m": "HK", "n": "Tencent Holdings Limited", "t": "S"}]


def test_headlines_of_the_second_feed():
    by, at = H.names(ROWS), datetime(2026, 12, 20, tzinfo=timezone.utc)
    go = lambda t: H.headline({"title": t, "at": at, "url": "u"}, by)                      # noqa: E731
    assert go("Morgan Stanley cuts Tencent stock price target to HK$600 on ad weakness") == ("HK:0700", {"d": "2026-12-20", "firm": "Morgan Stanley", "to": 600.0, "k": "cut", "u": "u"})
    assert go("KKR stock price target raised to $120 by Citi on fundraising")[1]["k"] == "raise"
    assert go("UBS downgrades KKR stock to neutral on valuation")[1] == {"d": "2026-12-20", "firm": "UBS", "now": "neutral", "k": "down", "u": "u"}
    assert go("KB Home stock price target cut to $35 from $50 by Truist")[0] is None and go("Citi reiterates Buy on KKR stock")[0] is None


class Feed:
    """A feed of one article an hour, 10 to a page, newest first; it can be out of order."""
    def __init__(self):
        self.now, self.asked, self.down = datetime(2026, 12, 20, 12, tzinfo=timezone.utc), [], False

    def get(self, url, **kw):
        if "investing" in url:
            return None
        p = int(url.split("paged=")[1]) if "paged" in url else 1
        self.asked.append(p)
        if self.down:
            return None
        out = ""
        for i in range((p - 1) * 10, p * 10):
            t = self.now - timedelta(hours=i)
            say = f"UBS Group cut their target price on KKR & Co. Inc. from $130.00 to ${t.day + t.hour / 100:.2f} and set a “buy” rating on the stock in a report on {t:%A}, {t:%B} {t.day}th."
            out += f"<item><title>KKR &amp; Co. Inc. (NYSE:KKR) news</title><link>https://x/{t:%d%H}</link><pubDate>{t:%a, %d %b %Y %H:%M:%S} +0000</pubDate><content:encoded><![CDATA[<p>Several analysts commented. {say} More.</p>]]></content:encoded></item>"
        return f"<rss>{out}</rss>".encode()


def test_a_pause_is_caught_up_with_and_a_failure_changes_nothing():
    f = Feed()
    s = H.refresh(None, f, ROWS, f.now, pages=4)
    assert f.asked == [1, 2, 3, 4] and s["gap"] and s["top"] == "2026-12-20T12:00:00Z" and set(s["failed"]) == {"world"}      # the new list goes back step by step
    n = 0
    while s["gap"] and n < 20:
        s, n = H.refresh(s, f, ROWS, f.now, pages=4), n + 1
    assert s["gap"] is None and min(e["d"] for e in s["names"]["US:KKR"]) == "2026-12-05"       # 15 days
    f.asked.clear()
    s = H.refresh(s, f, ROWS, f.now, pages=4)
    assert f.asked == [1]                                                                       # nothing new: one page
    f.now += timedelta(hours=25)
    f.asked.clear()
    s = H.refresh(s, f, ROWS, f.now, pages=4)
    assert f.asked == [1, 2, 3] and s["gap"] is None
    before, f.down = dict(s), True
    s = H.refresh(s, f, ROWS, f.now + timedelta(hours=1), pages=4)
    assert s["names"] == before["names"] and s["top"] == before["top"] and s["read"]["us"] == "2026-12-21T13:00:00Z" and s["failed"]["us"] == "2026-12-21T14:00:00Z"
