"""Newsroom RSS/Atom feeds: headline, summary, link and date only; links outside the newsroom are dropped."""
from engine.data import news

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Markets</title>
<item><title>Morgan Stanley upgrades Nvidia to overweight, sets $250 price target</title>
<link>https://www.cnbc.com/2026/12/10/morgan-stanley-upgrades-nvidia.html</link>
<description>&lt;p&gt;The firm said the &lt;b&gt;sell-off&lt;/b&gt; is overdone.&lt;/p&gt;</description>
<pubDate>Thu, 10 Dec 2026 14:05:00 GMT</pubDate></item>
<item><title>Off-site link</title><link>https://evil.example.com/x</link><description>x</description>
<pubDate>Thu, 10 Dec 2026 14:05:00 GMT</pubDate></item>
<item><title>No date</title><link>https://www.cnbc.com/a</link></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>FT</title>
<entry><title>Broadcom cut to underweight at Barclays</title><link href="https://www.ft.com/content/abc"/>
<summary>Analysts &amp; investors react.</summary><updated>2026-12-09T08:00:00Z</updated></entry></feed>"""


def test_rss_items_keep_the_exact_words_and_only_the_newsrooms_links():
    items = news.parse_feed(RSS, ["cnbc.com"])
    assert len(items) == 1
    it = items[0]
    assert it["title"] == "Morgan Stanley upgrades Nvidia to overweight, sets $250 price target"
    assert it["description"] == "The firm said the sell-off is overdone."      # tags removed, words unchanged
    assert it["published"] == "2026-12-10" and it["url"].startswith("https://www.cnbc.com/")
    assert it["video_id"] == news.item_id(it["url"]) and it["video_id"].startswith("n")


def test_atom_entries():
    items = news.parse_feed(ATOM, ["ft.com"])
    assert items == [{"video_id": news.item_id("https://www.ft.com/content/abc"), "title": "Broadcom cut to underweight at Barclays",
                      "description": "Analysts & investors react.", "url": "https://www.ft.com/content/abc",
                      "published": "2026-12-09", "views": None}]


def test_feed_list_is_well_formed():
    cfg = news.load_feeds()
    assert len(cfg["feeds"]) >= 8
    for f in cfg["feeds"]:
        assert f["url"].startswith("https://") and f["domains"] and f["name"] and f["home"].startswith("https://")
