"""US receipts (ADS): shares per receipt from the annual report's cover page, and the share counts that follow from it."""
import json

import numpy as np
import pandas as pd
import pytest

from engine import config
from engine.data import receipts as R
from engine.pipeline import collect as COL

COVER = "Securities registered pursuant to Section 12(b) of the Act: Title of each class Trading Symbol Name of each exchange "


@pytest.mark.parametrize("said, want", [
    ("American Depositary Shares, each representing 20 Series B Shares, without par value", 20),
    ("American Depositary Shares, each representing two ordinary shares of US$0.0001 each", 2),
    ("American Depositary Shares (as evidenced by American Depositary Receipts), each representing 2,000 shares of common stock", 2000),
    ("American Depositary Shares, each representing one-half of one share of common stock", 0.5),
    ("American depositary shares, each representing one-fifth of one Class A ordinary share", 0.2),
    ("American Depositary Shares, each of which represents five (5) ordinary shares", 5),
    ("American Depositary Receipts (ADRs), each representing the right to receive 1/2 of one Ordinary Share", 0.5),
    ("American Depositary Shares, each ADS representing eight Class A ordinary shares, par value US$0.00001 per share", 8),
    ("American Depositary Shares, every two representing one ordinary share", 0.5),
    ("American Depositary Shares, each representing ownership of one Ordinary Share, nominal value 0.10", 1),
    ("American depositary shares (one American depositary share representing three Class A ordinary shares, par value US$0.00002 per share)", 3),
    ("Ordinary shares FER Nasdaq. Contents: C. Other Securities 124 D. American Depositary Shares 124 Part II", 1),      # only a heading of the form
    ("Common shares, no par value", 1),                                           # no receipts: the shares themselves trade
    ("Depositary Shares, each representing a 1/1,000th interest in a share of Preferred Stock", 1),   # a US bank's preferred stock
    ("American Depositary Shares, each representing 10 BD Units, and each BD Unit representing one Series B Share", None),
    ("American Depositary Shares, each representing one unit, composed of 1 common share and 1 preferred share", None),
    ("American Depositary Shares New York Stock Exchange", None),                   # receipts, but no ratio: unknown, not 1
    ("American Depositary Shares, each representing two ordinary shares. American Depositary Shares, each representing five shares", None),
])
def test_ratio_on_the_cover(said, want):
    assert R.ratio(COVER + said + " Indicate by check mark whether the registrant is a well-known seasoned issuer") == want


def test_hidden_header_and_tags_are_left_out():
    html = "<html><head><title>x</title></head><ix:header>American Depositary Shares, each representing 9 shares</ix:header><p>American&nbsp;Depositary Shares, each representing <b>three</b> equity shares</p>"
    assert R.ratio(R.plain(html)) == 3


def frame(**k):
    n = len(k["shares_outstanding"])
    base = {"period_end": pd.date_range("2024-12-31", periods=n, freq="YE"), "net_income": [np.nan] * n, "eps_diluted": [np.nan] * n, "eps_basic": [np.nan] * n}
    return pd.DataFrame({**base, **k})


def test_counts_per_receipt():
    f = R.per_receipt(frame(shares_outstanding=[61e9], net_income=[23e9], eps_diluted=[0.38]), 20.0)
    assert f["shares_outstanding"].iloc[0] == 61e9 / 20 and f["eps_diluted"].iloc[0] == pytest.approx(7.6)
    assert np.isnan(R.per_receipt(frame(shares_outstanding=[61e9]), None)["shares_outstanding"].iloc[0])      # unknown stays unknown


def test_a_count_filed_in_thousands_is_put_right():
    # the profit per share says about 443 million shares; the second report has no profit per share: compared with the first
    f = R.fix_counts(frame(shares_outstanding=[443e9, 445e9], net_income=[1.15e9, np.nan], eps_diluted=[2.6, np.nan]))
    assert list(f["shares_outstanding"]) == [443e6, 445e6]
    # a split of 25 to 1 between two reports is real and stays; so does a normal count
    f = R.fix_counts(frame(shares_outstanding=[32e6, 744e6], net_income=[5e9, 5e9], eps_diluted=[156.0, 6.7]))
    assert list(f["shares_outstanding"]) == [32e6, 744e6]


def test_a_count_ten_times_too_low_is_put_right_only_with_two_witnesses():
    ok = dict(net_income=[80e9, 104e9], eps_diluted=[4.3, 5.42])                      # both reports say about 19 billion shares
    f = R.fix_counts(frame(shares_outstanding=[18.5e9, 1.858e9], **ok))
    assert list(f["shares_outstanding"]) == [18.5e9, pytest.approx(18.58e9)]
    f = R.fix_counts(frame(shares_outstanding=[1.85e9, 1.858e9], **ok))               # the report before says the same: left alone
    assert list(f["shares_outstanding"]) == [1.85e9, 1.858e9]


def test_ratio_from_the_reports_text():
    cover = COVER + "American Depositary Shares SHEL New York Stock Exchange. "
    say = "Each ADS represents two ordinary shares. "
    assert R.ratio(cover + say * 0) is None and R.ratio_in_text(cover + "x " * 9000 + say * 3) == 2
    assert R.ratio_in_text(cover + "Nokia's ADSs, each representing one share, are traded there.") == 1
    assert R.ratio_in_text(cover + "Each ADS represents one share of our common stock effective October 15, 2012, prior to which each ADS represented two common shares.") == 1
    assert R.ratio_in_text(cover + "Diageo ADSs, representing four Diageo ordinary shares each, are listed. " + "registration of American Depositary Shares representing such ordinary shares") == 4
    assert R.ratio_in_text(cover + "ADSs, representing an equal number of Ordinary Shares, are traded on the New York Stock Exchange") == 1
    assert R.ratio_in_text(cover + "He holds 500 ADSs representing 1,000 ordinary shares. No ratio here.") is None
    assert R.ratio_in_text(cover + say * 2 + "Each ADS represents four ordinary shares. " * 2) is None      # two answers
    assert R.ratio_in_text(cover + "Each ADS represents 0.5 of one share of common stock. " * 2) == 0.5
    assert R.ratio_in_text(cover + "Each ADS represents one unit. " * 5) is None


def test_each_report_is_read_once(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CACHE", tmp_path)
    asked = []

    class Web:
        body = b"<p>American Depositary Shares, each representing four ordinary shares</p>"

        def get(self, url, **k):
            asked.append(url)
            return self.body
    fl = {"form": ["6-K", "20-F"], "accessionNumber": ["1", "0001-26-000002"], "primaryDocument": ["a.htm", "b.htm"]}
    assert R.of_company(Web(), 7, fl) == 4 and R.of_company(Web(), 7, fl) == 4
    assert asked == ["https://www.sec.gov/Archives/edgar/data/7/000126000002/b.htm"]
    assert json.loads((tmp_path / "sec_receipts" / "0001-26-000002.json").read_text()) == {"shares_per_receipt": 4.0, "rules": R.RULES}
    # a report that hardly names receipts isn't downloaded; one that can't be read is an error, not "1 share"
    other = {"form": ["10-K"], "accessionNumber": ["9"], "primaryDocument": ["c.htm"]}
    assert R.of_company(Web(), 8, other, {"depositary": 1}) == 1 and len(asked) == 1
    Web.body = None
    with pytest.raises(LookupError):
        R.of_company(Web(), 8, other, {"depositary": 30})


def _night(monkeypatch, *, profile, ratio, before, sec=None, yahoo=None, price=35.0):
    """One night's download of a US name with made-up sources. sec, yahoo: the number of ordinary shares in their accounts."""
    from engine.data import fundamentals as F
    from engine.data import us_extra
    from engine.pipeline import collect as COL
    days = pd.bdate_range(end="2026-12-24", periods=300)
    px = pd.DataFrame({k: 1.0 * price for k in ("open", "high", "low", "close", "adjclose")} | {"volume": 1e6, "dividend": 0.0}, index=days)
    book = lambda n: pd.DataFrame() if n is None else pd.DataFrame([{"period_end": pd.Timestamp("2025-12-31"), "available": pd.Timestamp("2026-03-01"),  # noqa: E731
                                                                   "shares_outstanding": n, "net_income": 1e10, "eps_diluted": float("nan"), "eps_basic": float("nan")}])
    saved = []
    for mod, name, f in ((COL, "price_history", lambda *a, **k: px), (COL, "load_bundle", lambda i: before), (COL, "save_bundle", saved.append), (COL, "_text_features", lambda t: []),
                         (F, "sec_companyfacts", lambda *a, **k: {"x": 1}), (F, "sec_fundamentals", lambda f: book(sec)), (F, "sec_profile", lambda *a, **k: profile),
                         (F, "yahoo_fundamentals", lambda *a, **k: book(yahoo)), (us_extra, "sec_annual_report_texts", lambda *a, **k: []),
                         (COL.receipts, "of_company", lambda *a, **k: ratio)):
        monkeypatch.setattr(mod, name, f)
    b = COL.collect_stock(None, {"id": "US:X", "market": "US", "symbol": "X", "yahoo": "X", "cik": 1, "name": "X", "is_etf": False, "trading_currency": "USD", "price_currency": "USD"})
    return b, COL.market_value(b), COL.rank_value(b)


FORMS = {"filings": {"form": ["20-F"], "items": [""], "filingDate": ["2026-03-01"], "accessionNumber": ["1"], "primaryDocument": ["d"]}}


def test_the_ratio_counts_for_yahoos_accounts_too(monkeypatch):
    """ICICI Bank, Dec 24, 2026: no accounts at the SEC, 7.2 billion ordinary shares from Yahoo, 2 for one receipt."""
    b, value, _ = _night(monkeypatch, profile=FORMS, ratio=2.0, before=None, yahoo=7.18e9, price=37.1)
    assert value == pytest.approx(37.1 * 7.18e9 / 2)
    assert _night(monkeypatch, profile=FORMS, ratio=2.0, before=None, sec=7.18e9, price=37.1)[1] == pytest.approx(value)


def test_a_night_without_the_sec_keeps_what_was_known(monkeypatch):
    known = {"meta": {"foreign_filer": True, "shares_per_receipt": 6.0}, "fund": pd.DataFrame()}
    b, value, _ = _night(monkeypatch, profile={}, ratio=None, before=known, yahoo=15.8e9)
    assert b["meta"]["foreign_filer"] is True and value == pytest.approx(35.0 * 15.8e9 / 6)
    # never read before: no value, but the company keeps its place in the list
    unknown = {"meta": {"foreign_filer": True, "shares_per_receipt": None, "shares_on_file": 5e9}, "fund": pd.DataFrame()}
    b, value, rank = _night(monkeypatch, profile={}, ratio=None, before=unknown)
    assert value == 0 and rank == pytest.approx(35.0 * 5e9)
    # a new company of which nothing is known yet has no value either; an ordinary US company keeps its own count
    assert _night(monkeypatch, profile={}, ratio=None, before=None, yahoo=1e9)[1] == 0
    assert _night(monkeypatch, profile={}, ratio=None, before={"meta": {"foreign_filer": False}, "fund": pd.DataFrame()}, yahoo=1e9)[1] == pytest.approx(35e9)


def test_a_profit_per_receipt_is_not_multiplied_again():
    f = pd.DataFrame([{"shares_outstanding": 1000.0, "net_income": 500.0, "eps_diluted": 0.5, "eps_basic": 5.0}])      # basic: already for 10 shares
    out = R.per_receipt(f, 10.0).iloc[0]
    assert out["shares_outstanding"] == 100 and out["eps_diluted"] == 5 and out["eps_basic"] == 5


GOES_ON = " Securities registered or to be registered pursuant to Section 12(g) of the Act: None. "


@pytest.mark.parametrize("listed, later, want", [
    ("Class A common stock - $0.0001 par value per share HOOD The Nasdaq Stock Market LLC", "We also offer trading in American Depositary Receipts.", 1),        # Robinhood
    ("Ordinary Shares AU New York Stock Exchange 3.375% Notes due 2028 AU/28", "12C. Other securities 244 12D. American Depositary Shares 244", 1),           # AngloGold
    ("Common Stock * American Depositary Shares ** HMC New York Stock Exchange", "* Not for trading. ** American Depositary Shares, each representing three shares of Common Stock", 3),
    ("Ordinary Shares* XYZ New York Stock Exchange", "* Not for trading, but only in connection with the listing of the American Depositary Shares", None),     # the receipts trade, their ratio is unknown
    ("American Depositary Shares XYZ New York Stock Exchange Ordinary Shares", "", None),
])
def test_only_the_paper_that_trades_counts(listed, later, want):
    assert R.ratio(COVER + listed + GOES_ON + later) == want


def test_an_unknown_ratio_is_read_again_by_newer_rules(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CACHE", str(tmp_path))
    (tmp_path / "sec_receipts").mkdir()
    page = "<p>" + COVER + "Class A common stock HOOD Nasdaq" + GOES_ON + "American Depositary Receipts</p>"
    asked = []
    http = type("H", (), {"get": lambda self, url, **k: asked.append(url) or page.encode()})()
    rep = {"form": ["10-K"], "accessionNumber": ["0-1"], "primaryDocument": ["a.htm"]}
    f = tmp_path / "sec_receipts" / "0-1.json"
    f.write_text('{"shares_per_receipt": null}')                                    # the answer of the old rules
    assert R.of_company(http, 1, rep) == 1.0 and len(asked) == 1 and R.of_company(http, 1, rep) == 1.0 and len(asked) == 1
    f.write_text(json.dumps({"shares_per_receipt": None, "rules": R.RULES}))        # these rules can't read it either: not asked every night
    assert R.of_company(http, 1, rep) is None and len(asked) == 1
    f.write_text('{"shares_per_receipt": 8.0}')
    assert R.of_company(http, 1, rep) == 8.0 and len(asked) == 1


def test_a_company_without_a_share_count_stays_among_the_largest():
    """Dec 24, 2026: Honda fell off the site; the SEC data holds no share count of it after 2020."""
    b = lambda **f: {"meta": {}, "prices": pd.DataFrame({"close": [35.0]}), "fund": pd.DataFrame({"shares_outstanding": [np.nan, np.nan], **f})}  # noqa: E731
    assert COL.rank_value(b(net_income=[9e11, 8e11], eps_diluted=[np.nan, 500.0])) == pytest.approx(35 * 1.6e9)
    assert COL.rank_value(b(net_income=[9e11, -8e11], eps_diluted=[np.nan, np.nan], eps_basic=[600.0, -400.0])) == pytest.approx(35 * 2e9)
    assert COL.rank_value(b(net_income=[9e11, 8e11], eps_diluted=[0.0, 0.0])) == 0 and COL.rank_value(b()) == 0 and COL.market_value(b(net_income=[9e11, 8e11], eps_diluted=[1.0, 500.0])) == 0
