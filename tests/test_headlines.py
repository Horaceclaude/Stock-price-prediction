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


def test_an_old_event_told_again_is_no_news():
    d = date(2026, 12, 18)
    assert H.danger("The company lowered its full-year earnings outlook in October, adding to concerns about demand", d) is None
    assert H.danger("The company lowered its full-year earnings outlook on Friday, adding to concerns about demand", d) == "outlook"
    assert H.danger("The FTC sued the company in 2024 over its fees", d) is None and H.danger("The FTC sued the company over its fees", d) == "probe"
    assert "previously" not in H.new_part("the platform was previously fined 550 million euros", d)
    assert H.new_part("a hearing in January", d) == "a hearing in January" and H.new_part("a case from December", d) == "a case from December"      # ahead, and this month
    assert H.new_part("cut in December", date(2027, 1, 5)) == "cut in December"                       # a few days ago


def test_what_an_analyst_or_the_page_says_is_no_danger():
    assert H.danger("UBS cited higher component costs and lowered its gross-margin forecasts, which could constrain profitability") is None
    assert H.danger("NetApp lowered its gross-margin forecasts, which could constrain profitability") == "outlook"
    assert H.danger("Reports say the company shut down systems but did not explain whether a cyberattack occurred, leaving its owners seeking answers") is None
    for x in ("About NetApp ( Get Free Report ) NetApp, Inc. develops data storage", "Atlassian Price Performance The company has a market capitalization of $30 billion", "Wall Street Analyst Weigh In A number of analysts have issued reports",
              "Article DTE Energy Company Profile ( Get Free Report ) DTE Energy is"):
        assert H.PAGE.split("The penalty remains a risk " + x)[0] == "The penalty remains a risk", x


def test_analysts_in_free_words():
    read = lambda t: [{k: v for k, v in e.items() if k != "d"} for e in H.said(t, date(2026, 12, 18))]      # noqa: E731
    one = read("Citi lowered its price target to $650 from $680 but kept a Buy rating")
    assert len(one) == 1 and one[0]["firm"] == "Citi" and (one[0]["k"], one[0]["from"], one[0]["to"]) == ("cut", 680.0, 650.0)
    two = read("Mizuho downgraded the stock from Outperform to Neutral and cut its price target from $40 to $31")
    assert len(two) == 1 and (two[0]["k"], two[0]["was"].lower(), two[0]["now"].lower(), two[0]["to"]) == ("down", "outperform", "neutral", 31.0)
    three = read("KKR had its price target trimmed by RBC from $134 to $122")
    assert len(three) == 1 and three[0]["firm"] == "RBC" and (three[0]["k"], three[0]["from"], three[0]["to"]) == ("cut", 134.0, 122.0)
    both = read("TD Cowen and TD Securities both cut the stock from Buy to Hold and lowered their price targets from $136 to $123")
    assert {e["k"] for e in both} == {"down"} and all(e["to"] == 123.0 for e in both)
    assert read("The bank lowered its price target to $650 from $680") == []                          # nobody named: nothing counted


def test_the_same_action_told_twice_counts_once():
    known = {}
    a = {"d": "2026-12-17", "firm": "KeyBanc", "k": "down", "was": "sector weight", "now": "underweight", "u": "x"}
    b = {"d": "2026-12-18", "firm": "KeyBanc", "k": "cut", "from": 250.0, "to": 200.0, "u": "y"}
    H.merge(known, "US:CRM", [a], date(2026, 12, 18))
    H.merge(known, "US:CRM", [b], date(2026, 12, 18))
    assert len(known["US:CRM"]) == 1 and known["US:CRM"][0]["k"] == "down" and known["US:CRM"][0]["to"] == 200.0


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


def test_one_firm_under_two_names_counts_once():
    for a, b in (("TD", "TD Cowen"), ("TD Securities", "TD Cowen"), ("Ladenburg Thalmann & Co. Inc.", "Ladenburg"), ("KeyCorp", "KeyBanc"), ("Needham & Company LLC", "Needham"),
                 ("The Goldman Sachs Group", "Goldman"), ("Wells Fargo & Company", "Wells Fargo"), ("Keefe, Bruyette & Woods", "KBW"), ("Sanford C. Bernstein", "Bernstein")):
        assert H.firm_key(a) == H.firm_key(b), (a, b)
    assert H.firm_key("Citi") != H.firm_key("Citizens") and H.firm_key("Bank of America") != H.firm_key("National Bank Financial")
    known = {}
    for d, firm in (("2026-12-15", "TD Cowen"), ("2026-12-15", "TD Securities")):
        H.merge(known, "US:X", [{"d": d, "firm": firm, "k": "down", "was": "buy", "now": "hold", "from": 136.0, "to": 123.0, "u": "x"}], date(2026, 12, 16))
    assert len(known["US:X"]) == 1
