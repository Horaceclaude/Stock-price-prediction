# News and videos for every stock and fund

Every stock page has a card "News and videos of the last 30 days": headline, source, time and link of each article; title, channel, date, link and the channel's own description of each video; the company's
official papers. "Copy all" puts the whole list on the clipboard as plain text, "Copy only the newest 100" a shorter one, "Save as a text file" a file; the button then says what it did. No AI is used and nothing is
summed up. Times are Hong Kong time for Hong Kong names and New York time for all others, and the zone is written down.

If a list can't be loaded, the page says so (that is not the same as "no news"), offers "Try again", and the copied text carries the same warning. The list of what a fund follows holds the newest 150 headlines of
each topic; when it is full, the page and the copied text say how far back it goes.

## Who does what

| Part | File |
|---|---|
| Collector: reads the sources, removes doubles, writes one list per name | `engine/newsfeed.py` |
| Which stock is a headline about: fixed names and exceptions | `engine/newsnames.py`, `site/news_names.txt` |
| List of sources and channels | `site/news_sources.json`, `expert_channels.json` |
| The card and the text of "Copy all" | `site/news.js` |
| What experts say (page "What the experts recommend") | `engine/pipeline/experts.py`, `site/experts.js` |
| News in the score: formula, word lists, explanation on the page | `site/newsmath.js`, `site/news_words.json`, `site/newsbox.js`; `docs/QUICK_TRADE_GRADE.md` ("News points") |

The live job (`scripts/live_keeper.py`) starts the collector every 10 minutes or so, beside the prices, at a lower priority, so it never holds up a price. The lists go to the branch `live`, folder `news/`:
`US_NVDA.json` (newest first), `US_NVDA-2.json` (the older ones when there are many), `topic/<name>.json` (what funds follow: gold, the S&P 500 …), `state.json` (when each source was last read).
Nothing is kept for more than 30 days.

## Sources

| Source | What | May a program read it? |
|---|---|---|
| [GDELT](https://www.gdeltproject.org/) | an open list, made every 15 minutes, of articles that news sites all over the world have just published. Only sites on the fixed list in `site/news_sources.json` are used | yes: [free for any use with a link to the project](https://www.gdeltproject.org/about.html) |
| Business Wire, PR Newswire | press releases, written by the companies | they offer public feeds; Business Wire's terms allow reading them |
| US Federal Reserve, US Justice Department, Hong Kong government | official news | public feeds of official bodies |
| MarketWatch, Wall Street Journal, Bloomberg, Financial Times, South China Morning Post, BBC | headlines | public feeds made for readers; their terms are personal use, old, or could not be read. The site shows headline, source, time and link only |
| YouTube channel feeds | title, time, link and the channel's description | public feeds, but YouTube's general terms ask for permission for automated reading; the official way is a free key (below) |

Sources the owner should know about, because their terms don't clearly allow this use: **HKEXnews** (forbids automated reading without written consent; without it Hong Kong loses its official papers), **RTHK**
(asks for permission for links), **Investing.com** (offers feeds, but forbids automated extraction), **Defense World/MarketBeat** (personal use), **Financial Times** (an old policy forbids keeping an archive; the
lists here go back 30 days), and **Yahoo** and **Tencent** for prices (Yahoo forbids automated collection; Tencent's terms are unknown). This is a layman's reading of public pages, not legal advice.
The honest way is a short e-mail to each of them.

## What is not possible

- **Every article.** No free source has it. Many publishers block programs, and small companies are rarely in the papers.
- **Full texts.** They belong to the publishers. The link opens them; some want money.
- **Transcripts of videos.** YouTube gives them only to the owner of a video, and tools that take them anyway break its terms and are blocked on GitHub's machines. On YouTube, open the description and press "Show transcript".
- **Every video.** Only the channels on the list are followed. A channel's feed holds its 15 newest videos, and YouTube refuses some requests (HTTP 503); a feed that failed is asked again 10 minutes later. With busy
  channels a video can be missed.
- **A Chinese news list per Hong Kong stock** from AAStocks, etnet or the Hong Kong Economic Journal: their terms forbid it or there is no feed.
- **Understanding.** A headline that doesn't name the company is missed, and now and then one is filed under the wrong company. Check of
  December 24, 2026: of about 1,175 headlines of some 630 names read by hand, 9 were clearly wrong; their causes are repaired too.

## Which company is a headline about?

The rules are in `engine/newsnames.py`; `site/news_names.txt` adds names and exceptions. A name inside another name is not the company: Cathay (國泰) the airline is not the insurer or the fund house of the same name,
"SPY" is not a spy, and a broker that rates a share is not what the article is about. The same holds for listed subsidiaries, for sponsors of a share sale, and for "listed on Hong Kong Exchanges and Clearing".
When the rules change, the collector reads its stored lists once more with the new rules (about half a minute, once), so old mistakes leave the lists too.

**Automatic notices** (kind `m`) are written by programs: "Acme crosses above 200-day moving average", "Acme stake raised by First LLC", 获融资净买入2.3亿元, 大宗交易成交3000万元, 证券变动月报表. They are shown in their own group and are not counted as
stories. The patterns are `AUTOMATIC` (English) and `AUTOMATIC_ZH` (Chinese, simplified and traditional) in the same file. In doubt a line stays an article.

## What counts as an expert's call

Only an explicit rating or plain advice on that very share, or a price target at least 10% away from the price (`call_on` and `expert_value` in `engine/pipeline/experts.py`). Orders and purchases by a company, price moves,
"bullish", watch lists, credit ratings, and values of a part of a company don't count. In doubt a mention is left out of the buy and sell lists; it stays on the page as "mentioned, no call". Older calls are read again every night.

**A price condition.** "Buy below $430" and "待突破82.5元買入" (buy once it breaks above 82.5) are no advice to buy today unless the price is there. The page shows the stated price, the last close and whether the condition is
met. Until then the call has its own list ("buy at a stated price only") and counts neither as positive nor as negative (`only_if`, `condition_met`). Price targets and stop-loss prices are not conditions.

**The record keeps the first reading** (since December 29, 2026). When the rules for reading a sentence get better, the page shows the new reading, but the record of what happened afterward still counts the call as it was
read on its first night (`first_reading`, column `tone0`). Calls from before that day start with the reading they had on it. A call with a price condition enters the record at the first close that meets it, within 21 trading
days; otherwise it is no case.

## Doubles

Articles with the same headline, or at least 80% the same words and the same numbers, within three days are one entry; the others are listed behind it.
Word-for-word the same headline comes first, then the similar ones. An address with a needless port (`:443`) is the same address.

## Hours

The live job works from Monday morning in Hong Kong until Friday's US after hours. What came out at the weekend is added on Monday. After a longer pause the collector reads the missed quarter hours again (up to 30 days back).

## Changing things

- **Words that count in the score:** edit `site/news_words.json` (one phrase per line; the rules are at the top of the file). `tests/test_news_math.py` checks the file. A phrase that can't be read is left out and named in the log.
- **A name is found wrongly or not at all:** `site/news_names.txt` (explained at its top).
- **A source or channel:** `site/news_sources.json`. The number of articles per day (V in the score) is compared with the last 30 days, so a new source looks like a burst of news for a while.

## Optional: a free YouTube key

It would give complete channel lists instead of the 15 newest videos. The site works without it and has no place for it yet. Google's steps: open `console.cloud.google.com`, create a project, enable "YouTube Data
API v3", create an API key and restrict it to that API ([guide](https://developers.google.com/youtube/registering_an_application)). Never put a key into a page, a file or a chat; it belongs in the repository's secrets.
