"""Keeps the website's live prices and quick-trade scores fresh all trading day, and starts the full update right after
each market closes.

Why a long-running job instead of a timer: GitHub's scheduler starts this repository's timed jobs late, by 1 to 7
hours, and sometimes not at all (measured in December 2026: the YouTube & news refresh set for 05:41 UTC ran at
10:59; the nightly update set for 22:17 UTC starts about 23:30). Runs started by a workflow_dispatch event begin
within seconds, so one run of .github/workflows/live.yml loops for up to about 5 h 45 min, refreshing whichever
market is trading, and before it stops it starts its successor. A refresh has three steps: the prices
(scripts/live_prices.py), the day's official company news (scripts/live_news.py) and the quick-trade scores from both
(scripts/live_grades.js); one commit publishes them together, so a page never mixes two updates. Timed runs remain only as a
watchdog: one that finds a live run already working ends at once.

What it does, every few minutes on weekdays:
  * Hong Kong 09:35-12:25 and 13:10-16:35 HKT (prices delayed 15 minutes): every 5 minutes;
  * US pre-market 04:00-09:30 and after hours 16:00-20:15 New York time: every 10 minutes; regular session every 5;
  * every 10 minutes: the two public news feeds with analysts' actions and bad news (engine/headlines.py), judged by fixed rules
    (scripts/news_rules.js); no AI is asked anywhere;
  * every 10 minutes: news articles and videos for every stock and fund (engine/newsfeed.py, a process of its own beside the prices);
  * what Yahoo refuses or doesn't answer comes from the backup source in the same round (scripts/live_backup.py);
  * the scores move with the prices of the regular session only; the refreshes at the Hong Kong lunch break (the last one
    before 13:00) and at noon in New York are kept as marked updates of the day;
  * pushes the files to the branch "live" (one commit, replaced each time), which the website reads;
  * at 16:40 HKT and 16:25 New York time (on half days 12:40 and 13:25) starts the full update (nightly.yml) for the
    market that has just closed, once per market and day (begun), in two steps: prices, scores and charts first (ready about an hour after the close), then that market's
    company data (accounts, filings, results), queued behind it.

    python scripts/live_keeper.py --out live [--minutes 345] [--after RUN_ID]

Environment: GH_TOKEN (the workflow's GITHUB_TOKEN), GITHUB_REPOSITORY, GITHUB_RUN_ID, SPP_PHASE (coverage passed to
the full update), SEC_CONTACT_EMAIL (the SEC asks automated readers for a contact address).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine.data.http import Http  # noqa: E402
import live_news as LN  # noqa: E402
from engine import headlines as HL  # noqa: E402
import live_backup as LB  # noqa: E402
import live_prices as LP  # noqa: E402

API = "https://api.github.com"
WORKFLOW = "live.yml"
AFTER_CLOSE = {"HK": (16, 40), "US": (16, 25)}     # local time at which the full update starts: 40 and 25 minutes after the close
EARLIER_H = {"HK": 4, "US": 3}                       # hours earlier on a half day (12:40 and 13:25): Hong Kong closes at 12:00, New York at 13:00
CATCH_UP_HOURS = 3                                   # a keeper started later still starts a missed update
STEP_GAP_S = 120                                     # the second full update of a day starts this long after the first
SUCCESSOR_WITHIN_H = 12                              # keep the chain going if a market trades within this time
ALIGN_S = 20                                         # fetch 20 s after each 5- or 10-minute mark
NEWS_S = 240                                         # the official company news is asked for at most this often
FEED_S = 600                                         # the two news feeds with analysts' actions and bad news: at most this often
FEED_ALARM_H = 96                                    # the owner is told when a feed has been silent for this long (longer than a weekend)
FEED_GAP_S, FEED_PAGES, FEED_FIRST = 1.5, HL.PAGES, 130     # seconds between two pages; pages at one visit; pages when the list starts anew
COLLECT_S, COLLECT_FOR_S, COLLECT_MAX_S = 590, 420, 1200     # news and videos: seconds between two readings; how long one may fill gaps; when it is stopped
OVERLAP_S = 150                                      # the next run is started this long before the end, so it is ready to take over
NAMES = {"HK": "Hong Kong", "US": "United States"}
ALARM, ALARM_MIN, ALARM_CHECK_S = "The website gets no fresh data", 60, 1800      # the title of the alarm; after how many minutes; how often it is checked
CALLS = "abcd"                                       # an open page may ask this often for one update (see Branch.publish)
SIGNS = 40                                           # how many of the latest updates keep their signpost


# ------------------------------------------------------------------ GitHub
def gh(method: str, path: str, token: str, body: dict | None = None, timeout: float = 30):
    r = requests.request(method, API + path, json=body, timeout=timeout,
                         headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                  "X-GitHub-Api-Version": "2022-11-28"})
    if r.status_code >= 400:
        raise RuntimeError(f"GitHub API {method} {path}: {r.status_code} {r.text[:200]}")
    return r.json() if r.content else None


def patiently(what: str, f, tries: int = 4, wait_s: float = 15):
    """The answer of f(). A short trouble of the network must not end a run, so it is asked a few times before giving up."""
    for i in range(1, tries + 1):
        try:
            return f()
        except (RuntimeError, OSError, ValueError) as exc:       # an error of requests is an OSError
            if i == tries:
                raise
            print(f"{what}: {type(exc).__name__} {exc}; trying again", flush=True)
            time.sleep(wait_s * i)


def keep_timers(repo: str, token: str) -> int:
    """GitHub switches a public repository's timers off after 60 days without a change to the code. Switching each one on again,
    as this does once per run, starts the 60 days anew. How many were done; a refusal changes nothing else."""
    n = 0
    try:
        for w in (gh("GET", f"/repos/{repo}/actions/workflows?per_page=50", token) or {}).get("workflows") or []:
            if w.get("state") in ("active", "disabled_inactivity") and str(w.get("path")).startswith(".github/"):
                gh("PUT", f"/repos/{repo}/actions/workflows/{w['id']}/enable", token)
                n += 1
    except (RuntimeError, OSError) as exc:
        print("keeping the timers on:", exc, flush=True)
    return n


SCORE_WHY = {"failed": "the program that works them out stopped with an error", "source": "too many securities have no usable price", "history": "the site's own daily prices are missing a day",
             "index": "the fund that stands for the whole market has no price", "check": "a second program worked them out again and got other numbers for too many names"}


def minutes_since(t: str | None, now: datetime) -> float:
    """Minutes since a time of status.json; 999 when it isn't known."""
    try:
        return (now - datetime.fromisoformat(t.replace("Z", "+00:00"))).total_seconds() / 60
    except (AttributeError, TypeError, ValueError):
        return 999


def since_text(minutes: float) -> str:
    return f"more than {ALARM_MIN} minutes" if minutes > 900 else f"{round(minutes)} minutes"


def trouble(now: datetime, markets: dict, closing: dict, feeds_read: str | None = None, news_read: str | None = None, gaps: dict | None = None, unsaved: float = 0, check: dict | None = None) -> list[str]:
    """What the owner should know, in simple words: no new prices or no new scores for an hour while a market trades, updates that can't be
    saved, or closing prices that are a trading day behind. closing: {market: day of the closing prices the scores are built on}, looked at
    while that market trades. feeds_read: when the news feed with analysts' actions was last read; news_read: when the open list of news
    articles was. gaps: {market: {day: names without a closing price that day}} (engine/pipeline/collect.py, price_gaps).
    check: what the second calculation of the scores found in the last full update (scripts/check_quick.py).
    unsaved: for how many minutes nothing could be saved on the branch the website reads. (What this job can't see, because it doesn't run
    or because it is about another job: scripts/check_site.py.)"""
    out = []
    if unsaved >= ALARM_MIN:
        out.append(f"The new prices and scores could not be saved for {round(unsaved)} minutes: GitHub does not take the updates of the branch “live”. The website shows the last ones it has.")
    for m, days in (gaps or {}).items():
        out += [f"{NAMES[m]}: the price source left out {d} for {n} names. Their day's change and scores are a little off until the next full update brings the day back."
                for d, n in days.items()]
    for m, q in ((check or {}).get("markets") or {}).items():
        names = [i.split(":")[1] for i in (check.get("wrong") or {}) if i.startswith(m)]
        if m in (check.get("held") or []):
            out.append(f"{NAMES[m]}: no quick-trade scores are shown, because a second program worked them out again and got other numbers for {q['wrong']} of {q['names']} names.")
        elif names:
            out.append(f"{NAMES[m]}: {len(names)} of {q['names']} names have no quick-trade score since the last full update, because a price or a number didn't pass the check: {', '.join(names[:8])}{' ...' if len(names) > 8 else ''}.")
    if news_read and (now - datetime.fromisoformat(news_read.replace("Z", "+00:00"))).total_seconds() > FEED_ALARM_H * 3600:
        out.append(f"News articles: the open list of GDELT (https://www.gdeltproject.org) could not be read since {news_read}. The lists of news stay as they were.")
    if feeds_read and (now - datetime.fromisoformat(feeds_read.replace("Z", "+00:00"))).total_seconds() > FEED_ALARM_H * 3600:
        out.append(f"Analysts' actions and news articles: the feed ({HL.FEED}) could not be read since {feeds_read}. They count as neutral until it works again.")
    for m, name in NAMES.items():
        x, lt = markets.get(m) or {}, LP.local(m, now)
        if not judged(m, x, now):
            continue
        quiet, s = minutes_since(x.get("good"), now), x.get("scores") or {}
        if quiet < ALARM_MIN and s.get("failing_since") and minutes_since(s["failing_since"], now) >= ALARM_MIN:
            out.append(f"{name}: new prices come in, but the quick-trade scores could not be worked out for {since_text(minutes_since(s['failing_since'], now))}: {SCORE_WHY.get(s.get('why'), s.get('why'))}. "
                       "The website shows the last good scores and says so.")
        if quiet >= ALARM_MIN:
            out.append(f"{name}: no new prices for {since_text(quiet)}, although the market is open. "
                       "Neither price source (Yahoo Finance, then Tencent) gives usable prices: they are down or have changed.")
        day = lt.date() - timedelta(days=1)
        while not trades_on(m, day) or day.isoformat() in (x.get("days_off") or []):
            day -= timedelta(days=1)
        if closing.get(m) and closing[m] < day.isoformat():
            out.append(f"{name}: the update after the close has not come through. The newest closing prices are of {closing[m]}, they should be "
                       f"of {day.isoformat()}.")
    return out


def judged(m: str, x: dict, now: datetime) -> bool:
    """Can this market's prices be judged now? Not while it is closed, not in the first hour after the opening."""
    lt = LP.local(m, now)
    return LP.phase(m, now)[0] == "regular" and not x.get("no_trading_today") and lt.hour * 60 + lt.minute >= LP.regular(m, lt.date().isoformat())[0] + 60


def health(repo: str, token: str, *facts) -> str:
    """The check of the website's data, and the owner's alarm. Only a check: whatever goes wrong in it, the prices go on (on December 24
    2026 an error here stopped the live job four times in a row at the opening of the US market). The alarm then stays as it was."""
    try:
        bad = trouble(*facts)
        unseen = [name for m, name in NAMES.items() if not judged(m, facts[1].get(m) or {}, facts[0])]
        said = f"check of the website's data: {bad or 'all well'} | alarm: {alarm(repo, token, bad, unseen=unseen)}{' | not judged now: ' + ', '.join(unseen) if unseen else ''}"
    except Exception as exc:  # noqa: BLE001
        said = f"the check of the website's data failed ({type(exc).__name__}: {exc}); the prices go on"
    print(said, flush=True)
    return said


def sections(body: str | None) -> dict[str, str]:
    """What each of the two checks has written into the open issue: {"live": ..., "check": ...}. Without a mark it is from the live job."""
    return dict(re.findall(r"<!-- (\w+) -->\n(.*?)\n<!-- end -->", body or "", re.S)) or {"live": ""}


def issue_text(parts: dict[str, str]) -> str:
    return ("The website's own check found:\n\n" + "\n\n".join(f"<!-- {k} -->\n{v}\n<!-- end -->" for k, v in sorted(parts.items(), reverse=True))
            + "\n\nThe website shows the age of its prices and never shows old ones as new. The jobs keep trying by themselves, and this message is "
              "closed by itself when all is well again. If it stays open for more than two trading days, the program needs a repair.")


LATER = " (Seen while that market was open. It is checked again an hour after its next opening.)"


def alarm(repo: str, token: str, bad: list[str], who: str = "live", unseen=()) -> str:
    """One open issue in the repository while something is wrong (GitHub e-mails its owner), closed when all is well again. Two checks share
    it: this job ("live") and the small timed one ("check", scripts/check_site.py). Each writes and clears only its own part, and the
    issue is closed when both parts are empty, so the two never close and open it against each other.
    unseen: the names of the markets that could not be judged this time. What was said about them stays, and nothing is closed before at least
    one market has been judged: "nothing was looked at" is not "all is well"."""
    mine = "\n".join(f"- {b}" for b in bad)
    try:
        have = [x for x in gh("GET", f"/repos/{repo}/issues?state=open&per_page=50", token) or [] if isinstance(x, dict) and x.get("title") == ALARM and "pull_request" not in x]
        if not have:
            if not bad:
                return "none"
            gh("POST", f"/repos/{repo}/issues", token, {"title": ALARM, "body": issue_text({who: mine})})
            return "opened"
        path, parts = f"/repos/{repo}/issues/{have[0]['number']}", sections(have[0].get("body"))
        kept = [x if x.endswith(LATER) else x + LATER for x in parts.get(who, "").split("\n") if x.startswith(tuple(f"- {n}: " for n in unseen))]
        if not bad and len(unseen) == len(NAMES):
            return "open"
        if not bad and not kept and set(parts) <= {who}:
            for x in have:
                gh("POST", f"/repos/{repo}/issues/{x['number']}/comments", token, {"body": "All is well again: new prices and closing data have arrived."})
                gh("PATCH", f"/repos/{repo}/issues/{x['number']}", token, {"state": "closed"})
            return "closed"
        new = {k: v for k, v in parts.items() if k != who}
        if bad or kept:
            new[who] = "\n".join(([mine] if bad else []) + kept)
        if new != parts:                                               # the text is kept up to date; only a new kind of trouble sends another e-mail
            gh("PATCH", path, token, {"body": issue_text(new)})
            if bad and who not in parts:
                gh("POST", path + "/comments", token, {"body": "One more thing was found:\n\n" + mine})
    except (RuntimeError, OSError) as exc:
        print("the alarm could not be written:", exc, flush=True)
        return "failed"
    return "open"


def active_runs(repo: str, token: str) -> list[dict]:
    j = gh("GET", f"/repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page=30", token) or {}
    return [{"id": int(r["id"]), "status": r["status"], "created_at": r["created_at"]}
            for r in j.get("workflow_runs") or [] if r.get("status") != "completed"]


def older_keeper(runs: list[dict], me: int, predecessor: int | None) -> int | None:
    """The id of an older run that is still working (it is in charge), ignoring the predecessor that handed over."""
    older = [r["id"] for r in runs if r["id"] < me and r["id"] != predecessor]
    return min(older) if older else None


# the files that make a score. A run reads them once, when it starts; when they change on main, it ends early and the next run starts with the new ones
RULE_FILES = {"site": ("quickgrade.js", "movepace.js", "newsmath.js", "metrics.js", "calendar.js"), "scripts": ("quick_stats.json", "quick_grades.js", "live_grades.js", "news_rules.js")}
RULES_CHECK_S = 600


def rules_changed(repo: str, token: str) -> list[str]:
    """The files of RULE_FILES that are different on main now. Unknown (GitHub doesn't answer, a file is missing): not changed."""
    out = []
    try:
        for folder, names in RULE_FILES.items():
            now = {x["name"]: x["sha"] for x in gh("GET", f"/repos/{repo}/contents/{folder}?ref=main", token) or []}
            for n in names:
                own = (Path(__file__).resolve().parent.parent / folder / n).read_bytes()
                if n in now and now[n] != hashlib.sha1(b"blob %d\0" % len(own) + own).hexdigest():          # the name git gives a file's content
                    out.append(f"{folder}/{n}")
    except (RuntimeError, requests.RequestException, OSError, KeyError, TypeError) as exc:
        print("the rules on main could not be compared:", exc, flush=True)
        return []
    return out


def wait_until_done(repo: str, token: str, run_id: int, timeout_s: float = 900) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            if (gh("GET", f"/repos/{repo}/actions/runs/{run_id}", token) or {}).get("status") == "completed":
                return True
        except (RuntimeError, OSError) as exc:
            print("checking the previous run:", exc, flush=True)
        time.sleep(10)
    return False


def dispatch(repo: str, token: str, workflow: str, inputs: dict) -> None:
    gh("POST", f"/repos/{repo}/actions/workflows/{workflow}/dispatches", token, {"ref": "main", "inputs": inputs})


# ------------------------------------------------------------------ schedule
def trades_on(m: str, day) -> bool:
    """Is it a trading day of this market? (the exchanges' own holiday lists; a day they don't know counts as one)"""
    return day.weekday() < 5 and day.isoformat() not in LP.DAYS["HOLIDAYS"][m]


def update_at(m: str, day) -> datetime:
    """When the full update of a trading day starts, on the exchange's clock. A half day that the calendar doesn't know (or no calendar
    at all) gives the time of a full day, as before."""
    h, mi = AFTER_CLOSE[m]
    return datetime(day.year, day.month, day.day, h - (EARLIER_H[m] if day.isoformat() in LP.DAYS["HALF"][m] else 0), mi, tzinfo=ZoneInfo(LP.ZONES[m]))


def last_call(m: str, day) -> datetime:
    """Until when a missed update is still started: CATCH_UP_HOURS after the time of a full day, on a half day too."""
    h, mi = AFTER_CLOSE[m]
    return datetime(day.year, day.month, day.day, h, mi, tzinfo=ZoneInfo(LP.ZONES[m])) + timedelta(hours=CATCH_UP_HOURS)


def second_step_at(done: dict, m: str, day: str) -> datetime | None:
    """When the day's second full update may start: STEP_GAP_S after the first, so that it really queues behind it (started one
    second apart on December 23, 2026, they swapped places and the closing scores came two hours late). None: not before the first."""
    v = done.get(f"update-{m}-{day}")
    if v in (None, "retry"):
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00")) + timedelta(seconds=STEP_GAP_S)
    except ValueError:                                   # "failed": it won't come, so nothing to wait for
        return datetime.min.replace(tzinfo=timezone.utc)


def due_updates(now: datetime, done: dict, phase_name: str) -> list[tuple[str, dict]]:
    """Full updates to start now, per market and trading day, from update_at() to last_call(), in two
    steps: first prices, scores and charts from the company data already saved (about an hour), then the market's
    company data again (accounts, filings, results: about 1.5 hours more), queued behind the first."""
    out = []
    for m in AFTER_CLOSE:
        lt = LP.local(m, now)
        if not trades_on(m, lt.date()) or not update_at(m, lt.date()) <= lt < last_call(m, lt.date()):
            continue
        name, day = ("Hong Kong" if m == "HK" else "US"), lt.date().isoformat()
        if f"update-{m}-{day}" not in done:
            out.append((f"update-{m}-{day}", {"phase": phase_name, "reason": f"after the {name} close: prices, scores and charts (update-{m}-{day})",
                                              "collect": "none"}))
        second = second_step_at(done, m, day)
        if f"data-{m}-{day}" not in done and second and now >= second:
            out.append((f"data-{m}-{day}", {"phase": phase_name, "reason": f"after the {name} close: company data (data-{m}-{day})", "collect": m}))
    return out


def next_updates(now: datetime, done: dict) -> dict[str, str]:
    """For the website (status.json, "next_update"): when each market's next full update starts. The page works it out itself only when
    this is missing or over (nextUpdate in site/live.js)."""
    out = {}
    for m in AFTER_CLOSE:
        day = LP.local(m, now).date()
        for k in range(15):
            d = day + timedelta(days=k)
            if trades_on(m, d) and update_at(m, d) > now and f"update-{m}-{d.isoformat()}" not in done:
                out[m] = update_at(m, d).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                break
    return out


def begun(runs: list[dict], key: str, now: datetime) -> str | None:
    """When a full update was started already, or None: by an earlier keeper that stopped before it could write that down (the key is
    in the run's title, see run-name in nightly.yml), by hand after the close, or by the backup timer. runs: GitHub's list, newest first."""
    step, m, day = key.split("-", 2)
    at = update_at(m, datetime.fromisoformat(day).date())
    for r in runs:
        title, t = str(r.get("display_title") or ""), datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
        if f"({key})" in title:
            return r["created_at"]
        # any other one counts when it began after the close, still works or has worked, and (second step) reads this market's company
        # data. A timed run that wasn't needed ends within a minute or two, so a timed one counts only after ten
        if t < at or r.get("conclusion") not in (None, "success") or re.search(r"\((update|data)-|\(test\)", title):
            continue
        end = now if r.get("conclusion") is None else datetime.fromisoformat(r["updated_at"].replace("Z", "+00:00"))
        if r.get("event") == "schedule" and (end - t).total_seconds() < 600:
            continue
        if step == "update" or title.endswith(("company data: all", f"company data: {m}")):
            return r["created_at"]
    return None


def begun_already(repo: str, token: str, key: str, now: datetime) -> str | None:
    """begun() with GitHub's list. When it can't be read, the update starts as before: twice is better than not at all."""
    try:
        return begun((gh("GET", f"/repos/{repo}/actions/workflows/nightly.yml/runs?per_page=30", token) or {}).get("workflow_runs") or [], key, now)
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"could not look for earlier starts of {key}: {exc}", flush=True)
        return None


def next_update_time(now: datetime, done: dict) -> datetime:
    best = now + timedelta(days=7)
    for m in AFTER_CLOSE:
        lt = LP.local(m, now)
        for k in range(8):
            d = lt.date() + timedelta(days=k)
            if not trades_on(m, d):
                continue
            at, day = update_at(m, d), d.isoformat()
            if (f"update-{m}-{day}" in done and f"data-{m}-{day}" in done) or last_call(m, d) <= lt:
                continue
            t = max(at, lt).astimezone(timezone.utc)
            if f"update-{m}-{day}" in done:              # only the second step is left, or the first one's next try
                t = max(t, second_step_at(done, m, day) or now + timedelta(minutes=1))
            best = min(best, t)
            break
    return best


def held(done: dict, tried: dict, now: datetime, retry_s: float = 300) -> dict:
    """Updates already started, plus those whose start failed less than retry_s ago (tried again after that)."""
    out = dict(done)
    out.update({k: "retry" for k, (n, t) in tried.items() if now.timestamp() - t < retry_s})
    return out


def signpost(m: str, x: dict | None) -> list[str]:
    """The name an open page works out for a market's update from the time the update before promised it for."""
    try:
        return [f"{m}-{int(datetime.fromisoformat(x['next'].replace('Z', '+00:00')).timestamp())}"]
    except (KeyError, TypeError, ValueError):
        return []


def stamp(t) -> str:
    return (t if hasattr(t, "strftime") else datetime.fromtimestamp(t, timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def pace(market: str, now: datetime, sess: str, every: int, was: int, res: dict) -> tuple[int, bool]:
    """(a slower rhythm in seconds or 0, no trading today), decided after each refresh. When the source refuses most requests,
    the next refresh comes as usual; refused again, it is asked half as often each time, down to every 30 minutes. As soon as it
    answers, the normal rhythm is back. An exchange that is closed though the calendar doesn't know it: an hour after the opening a source
    has answered for most names, and none of their last trades is from today. Without an answer nobody knows, so it is no holiday."""
    lt = LP.local(market, now)
    day = lt.date().isoformat()
    refused = res["kept"] + res["failed"]
    idle = sess != "pre" and res["ok"] > refused and res["day"] != day and lt.hour * 60 + lt.minute > LP.regular(market, day)[0] + 60
    if idle:
        return 1800, True
    return (0 if refused <= res["ok"] else min(1800, was * 2) if was else every), False


def still_known(started: dict | None, now: datetime) -> dict:
    """The full updates started in the last four days, by the day in their name ("update-HK-2026-12-23": when, or "failed")."""
    first = (now - timedelta(days=4)).strftime("%Y-%m-%d")
    return {k: v for k, v in (started if isinstance(started, dict) else {}).items() if k[-10:] >= first}


def asked_so_far(http: Http) -> int:
    """The requests this run has sent to the price source."""
    s = http.stats.get(LP.HOST) or {}
    return s.get("ok", 0) + s.get("refused", 0) + s.get("fail", 0)


def next_fetch(t_last: float, every: int, base: int | None = None) -> float:
    """When the next refresh is due after one at t_last (UTC seconds), with `every` seconds between them: ALIGN_S seconds after a
    multiple of `base`, the normal rhythm (so the last 5-minute bar is complete), and at least half of that earlier or later."""
    base = base or every
    earliest = t_last + every - base / 2
    nxt = int(earliest) // base * base + ALIGN_S
    return nxt if nxt >= earliest else nxt + base


def first_work(now: datetime, done: dict) -> datetime:
    """The next moment this keeper has something to do: a market window opening or a full update to start."""
    return min([LP.next_window(m, now) for m in ("HK", "US")] + [next_update_time(now, done)])


# ------------------------------------------------------------------ git
class Branch:
    def __init__(self, folder: Path, repo: str, token: str):
        self.folder, self.url = folder, f"https://x-access-token:{token}@github.com/{repo}.git"

    def git(self, *args, check=True, timeout=300):
        try:
            return subprocess.run(["git", "-C", str(self.folder), *args], check=check, capture_output=True, text=True, timeout=timeout,
                                  env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        except subprocess.TimeoutExpired:                                     # its own text would show the address with the token
            raise RuntimeError(f"git {args[0]}: no answer within {timeout} s") from None

    def open(self):
        if self.folder.exists() and (self.folder / ".git").exists():
            return
        def clone() -> bool:
            try:
                r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "live", self.url, str(self.folder)], timeout=300,
                                   capture_output=True, text=True, env=dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C"))
            except subprocess.TimeoutExpired:
                shutil.rmtree(self.folder, ignore_errors=True)                # half a copy is in the way of the next try
                raise RuntimeError("git clone: no answer within 300 s") from None
            if r.returncode and "not found in upstream" not in r.stderr:      # no answer is not "there is no such branch": the day's
                raise RuntimeError(f"git clone: {r.stderr[-300:]}".replace(self.url, "<repo>"))   # scores must not be replaced by nothing
            return r.returncode == 0
        if not patiently("reading the branch live", clone):
            self.folder.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "init", "-q", "-b", "live", str(self.folder)], check=True)
        self.git("config", "user.name", "github-actions[bot]")
        self.git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")

    def publish(self, msg: str, promised: list[str] | None = None) -> bool:
        """Two commits, replaced each time (a snapshot; history is not needed): the files, and on top of them the signposts.

        GitHub keeps every file of a branch for up to 5 minutes, but a name nobody has asked for yet is read afresh. So each
        update leaves a small file under a name an open page can work out: next/<market>-<time it was promised for>-<call>.json,
        which holds the status and the version (commit) of the files. A name asked for too early stays "not found" for a minute,
        hence several calls: a page asks for the first a few seconds after the promised time, then for the next one."""
        signs = self.folder / "next"
        self.git("add", "-A", "--", ".", ":(exclude)next", ":(exclude)*.tmp")
        tree = self.git("write-tree").stdout.strip()
        v = self.git("commit-tree", tree, "-m", msg).stdout.strip()
        status = {}
        try:
            status = json.loads((self.folder / "status.json").read_text())
        except (OSError, ValueError):
            pass
        status = status if isinstance(status, dict) else {}
        signs.mkdir(exist_ok=True)
        for name in promised or []:
            for c in CALLS:
                (signs / f"{name}-{c}.json").write_text(json.dumps(dict(status, v=v), separators=(",", ":")))
        old = sorted(signs.glob("*.json"), key=lambda p: p.name.split("-")[1])[:-SIGNS * len(CALLS)]
        for p in old:
            p.unlink()
        self.git("add", "-A", "--", ".", ":(exclude)*.tmp")
        top = self.git("commit-tree", self.git("write-tree").stdout.strip(), "-p", v, "-m", msg).stdout.strip()
        self.git("update-ref", "refs/heads/live", top)
        for i in range(3):
            r = self.git("push", "-q", "-f", self.url, "HEAD:live", check=False)
            if r.returncode == 0:
                return True
            time.sleep(5 * (i + 1))
        print("push failed:", r.stderr[-300:].replace(self.url, "<repo>"), flush=True)
        return False


class SiteData:
    """The closing data the scores are built on: the parts of the branch "data" that scripts/live_grades.js reads, fetched
    again when that branch has changed (after each full update)."""
    PARTS = ("/site_data/index.json", "/site_data/filings.json", "/site_data/experts.json", "/site_data/meta.json", "/site_data/stocks/", "/site_data/prices/", "/site_data/tomorrow/", "/site_data/quick_grades.json", "/site_data/quick_check.json")

    def __init__(self, folder: Path, repo: str, token: str):
        self.folder, self.url, self.sha, self.read_utc, self.gaps, self.check = folder, f"https://x-access-token:{token}@github.com/{repo}.git", "", None, {}, {}

    def git(self, *args, timeout=300):
        r = subprocess.run(["git", "-C", str(self.folder), *args], capture_output=True, text=True, timeout=timeout,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        if r.returncode != 0:
            raise RuntimeError(f"git {args[0]}: {r.stderr[-300:]}".replace(self.url, "<repo>"))
        return r.stdout

    def refresh(self) -> Path:
        """The folder with the site's data. Raises when there is none; an older copy is used when only the check fails."""
        site = self.folder / "site_data"
        try:
            if not (self.folder / ".git").exists():
                self.folder.mkdir(parents=True, exist_ok=True)
                self.git("init", "-q")
                self.git("remote", "add", "origin", self.url)
                self.git("config", "remote.origin.promisor", "true")               # only these files are downloaded, in one go
                self.git("config", "remote.origin.partialclonefilter", "blob:none")
                self.git("sparse-checkout", "set", "--no-cone", *self.PARTS)
            head = self.git("ls-remote", "origin", "refs/heads/data", timeout=60).split("\t")[0].strip()
            if head and head != self.sha:
                self.git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", "data")
                self.git("checkout", "-q", "--detach", "FETCH_HEAD")
                head = self.git("rev-parse", "HEAD").strip()
                self.sha = head
                try:
                    self.read_utc = json.loads((site / "filings.json").read_text()).get("generated_utc")
                except (OSError, ValueError):
                    self.read_utc = None
                try:
                    g = json.loads((site / "meta.json").read_text()).get("price_gaps")
                    self.gaps = {m: d for m, d in g.items() if m in NAMES and isinstance(d, dict)} if isinstance(g, dict) else {}
                except (OSError, ValueError):
                    self.gaps = {}
                try:
                    self.check = json.loads((site / "quick_check.json").read_text())
                except (OSError, ValueError):
                    self.check = {}
                print(f"closing data of the site: {head[:9]}, official news read until {self.read_utc}", flush=True)
        except (RuntimeError, subprocess.SubprocessError) as exc:
            if not self.sha:
                raise
            print("checking the site's data:", exc, flush=True)
        return site


def read_news(out: Path, market: str, index_rows: list[dict], http: Http, site: SiteData, now: datetime) -> Path:
    """The site's closing data (fetched again when it changed) and the day's official company news. Runs while the prices are
    downloaded, so it doesn't delay them."""
    http.open_circuit.clear()
    http.failures.clear()
    data = site.refresh()
    print(json.dumps(LN.refresh(out, market, index_rows, http, site.read_utc, now)), flush=True)
    return data


def read_feeds(out: Path, index_rows: list[dict], http: Http, now: datetime) -> dict:
    """The two public news feeds (engine/headlines.py), kept in <out>/headlines.json. Runs beside everything else: what it finds
    counts from the next update of the scores. A feed that can't be read leaves the list as it is, with the time of the last reading."""
    http.open_circuit.clear()
    http.failures.clear()
    path = out / "headlines.json"
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        state = None
    known, t0 = len((state or {}).get("names") or {}), time.time()
    state = HL.refresh(state, http, index_rows, now, pages=FEED_PAGES if state else FEED_FIRST)
    temp = path.with_suffix(".tmp")                      # never published: a half-written file must not go out
    temp.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")))
    os.replace(temp, path)
    res = {"feeds": state["read"], "failed": state["failed"], "names": len(state["names"]), "before": known, "gap": state.get("gap"), "seconds": round(time.time() - t0)}
    print(json.dumps(res), flush=True)
    return res


class Collector:
    """News articles and videos (engine/newsfeed.py), in a process of its own: whatever happens there, the prices go on. It replaces each
    file in one step, so a round may publish while it works."""

    def __init__(self, out: Path, site: SiteData):
        self.out, self.site, self.job, self.at = out, site, None, 0.0

    def tend(self) -> bool:
        """Looks after it, once in every round. True: it has just finished, so there may be something to publish."""
        done = False
        if self.job is not None:
            code = self.job.poll()
            if code is None and time.time() - self.at > COLLECT_MAX_S:
                self.stop()
                print("news and videos: stopped after", COLLECT_MAX_S, "s", flush=True)
            elif code is not None:
                self.job, done = None, code == 0
                if code:
                    print("news and videos: ended with code", code, flush=True)
        if self.job is None and self.site.sha and time.time() - self.at >= COLLECT_S:
            self.at = time.time()
            try:
                self.job = subprocess.Popen(["nice", "-n", "10", sys.executable, "-m", "engine.newsfeed", "--data", str((self.site.folder / "site_data").resolve()),
                                             "--out", str(self.out.resolve()), "--seconds", str(COLLECT_FOR_S)], cwd=Path(__file__).resolve().parents[1])
            except OSError as exc:
                print("news and videos not started:", exc, flush=True)
        return done

    def stop(self):
        if self.job is not None:
            self.job.terminate()
            try:
                self.job.wait(10)
            except subprocess.TimeoutExpired:
                self.job.kill()
            self.job = None


def keep_forecasts(data: Path, out: Path, now: datetime) -> None:
    """The predicted next closing prices as they stand now (scripts/tomorrow.js), for the record: the last ones before the opening count.
    A failure costs one entry of that record and nothing else."""
    try:
        r = subprocess.run(["node", str(Path(__file__).with_name("tomorrow.js")), "last", str(data), str(out), str(int(now.timestamp()))], capture_output=True, text=True, timeout=60)
        print((r.stdout.strip() or r.stderr[-300:]) if r.returncode == 0 else f"forecasts not kept: {r.stderr[-300:]}", flush=True)
        if r.returncode == 0:                                       # and a second time, by a program of its own: a wrong one is not kept
            r = subprocess.run([sys.executable, str(Path(__file__).with_name("check_tomorrow.py")), str(data), str(out), str(int(now.timestamp()))], capture_output=True, text=True, timeout=60)
            print((r.stdout.strip() if r.returncode == 0 else f"forecasts not checked: {r.stderr[-300:]}")[-1500:], flush=True)
    except (OSError, subprocess.SubprocessError) as exc:
        print("forecasts not kept:", exc, flush=True)


def check_scores(data: Path, out: Path, market: str) -> dict | str | None:
    """Every number of the scores just made, worked out a second time (scripts/check_quick.py), before they are published. "wrong": too many
    differ, so the program itself is wrong; None: the check could not run (the scores go out, and the pages say that they are unchecked)."""
    try:
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("check_quick.py")), str(data), str(out), market], capture_output=True, text=True, timeout=90)
        print(r.stdout.strip()[-1500:] or r.stderr[-300:], flush=True)
        if r.returncode == 3:
            return "wrong"
        res = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else None
        return {k: res[k] for k in ("checked", "numbers", "n_wrong")} if res else None
    except (OSError, ValueError, IndexError, KeyError, subprocess.SubprocessError) as exc:
        print("scores not checked:", type(exc).__name__, exc, flush=True)
        return None


def score(out: Path, market: str, reading: Future, now: datetime) -> dict:
    """The quick-trade scores of one market from the prices just fetched and the news just read. A failure leaves the last
    scores as they are (the website shows their age) and is written to status.json."""
    t0, stamp, file = time.time(), now.strftime("%Y-%m-%dT%H:%M:%SZ"), out / market / "grades.json"
    before = file.read_bytes() if file.exists() else None
    try:
        data = reading.result(timeout=120)
        r = subprocess.run(["node", str(Path(__file__).with_name("live_grades.js")), str(data), str(out), market, str(int(now.timestamp()))],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"live_grades.js: {(r.stderr or r.stdout)[-300:]}")
        res = json.loads(r.stdout.strip().splitlines()[-1])
        print(json.dumps(res), flush=True)
        keep_forecasts(data, out, now)
        checked = check_scores(data, out, market)
        if checked == "wrong":                                       # not a single name, the program: the last good scores stay
            file.write_bytes(before) if before else file.unlink(missing_ok=True)
            return {"ok": False, "updated": stamp, "why": "check"}
        return {"ok": not res["off"], "updated": stamp, "why": res["off"], "live": res["live"], "waiting": res["waiting"], "done": res["done"],
                "not_updated": res["not_updated"], "counts": res["counts"], "from": res.get("from"), "news_ok": res["news_ok"], "checked": checked, "seconds": round(time.time() - t0)}
    except Exception as exc:  # noqa: BLE001  (whatever went wrong with the scores, the prices go out)
        print(f"scores of {market} not updated: {type(exc).__name__} {exc}", flush=True)
        return {"ok": False, "updated": stamp, "why": "failed"}


def hand_over(repo: str, token: str, me: int, now: datetime, done: dict) -> bool:
    """Starts the next run if there is work within SUCCESSOR_WITHIN_H (it waits until this one has ended); otherwise the watchdog
    timer starts one. False: it could not be started, so it is tried again."""
    soon = first_work(now, done)
    if soon - now >= timedelta(hours=SUCCESSOR_WITHIN_H):
        print(f"nothing to do before {soon:%a %H:%M} UTC; the watchdog timer starts the next run", flush=True)
        return True
    try:
        dispatch(repo, token, WORKFLOW, {"after": str(me)})
        print("started the next live run", flush=True)
        return True
    except (RuntimeError, requests.RequestException) as exc:
        print("could not start the next live run:", exc, flush=True)
        return False


# ------------------------------------------------------------------ main loop
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="live")
    ap.add_argument("--minutes", type=float, default=345)
    ap.add_argument("--after", default="")
    ap.add_argument("--index", default="", help="site data URL or folder with index.json (default: the Pages site)")
    a = ap.parse_args(argv)
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]
    me = int(os.environ.get("GITHUB_RUN_ID") or 0)
    phase_name = os.environ.get("SPP_PHASE") or "phase1"
    t_start = time.time()
    deadline = t_start + min(max(a.minutes, 1), 345) * 60
    predecessor = int(a.after) if str(a.after).strip().isdigit() else None

    if predecessor:
        print(f"waiting for run {predecessor} to finish", flush=True)
        wait_until_done(repo, token, predecessor)
    other = older_keeper(patiently("looking for other live runs", lambda: active_runs(repo, token)), me, predecessor)
    if other:
        print(f"run {other} is already keeping the live prices; this one stops", flush=True)
        return

    branch = Branch(Path(a.out), repo, token)
    branch.open()
    status_path = Path(a.out) / "status.json"
    try:
        status = json.loads(status_path.read_text())
    except (OSError, ValueError):
        status = {}
    status = status if isinstance(status, dict) else {}
    done = still_known(status.get("updates_started"), datetime.now(timezone.utc))
    markets = status.get("markets") if isinstance(status.get("markets"), dict) else {}
    src = a.index or LP.site_data_url()
    index_rows, index_at = patiently("reading the list of securities", lambda: LP.load_index(src)), time.time()
    temp = Path(os.environ.get("RUNNER_TEMP", "/tmp"))
    http, news_http = Http(cache_dir=temp / "live_cache", gaps={LP.HOST: LP.GAP_S}), Http(cache_dir=temp / "live_cache")
    backup_http = Http(cache_dir=temp / "live_cache")
    first, second = LB.Switch(status.get("price_source")), LB.Switch(status.get("backup_source"))      # which of the two sources rests after a refusal
    site = SiteData(temp / "live_site_data", repo, token)
    collector = Collector(Path(a.out), site)
    feed_http = Http(cache_dir=temp / "live_cache", gaps={"www.defenseworld.net": FEED_GAP_S})
    pool, feed_pool = ThreadPoolExecutor(1), ThreadPoolExecutor(1)      # read the official news and the news feeds while the prices are downloaded
    feeds: tuple[float, Future | None] = (0, None)
    due: dict[str, float] = {}
    slow: dict[str, int] = {}
    tried: dict[str, tuple[int, float]] = {}
    news: dict[str, tuple[float, Future]] = {}           # when the news of a market was last asked for, and the answer
    handed, closing, checked, compared = False, {}, 0.0, time.time()
    lost = None                                          # since when the branch takes no updates
    now = datetime.now(timezone.utc)
    if first_work(now, done) - now > timedelta(hours=SUCCESSOR_WITHIN_H):
        print(f"nothing to do before {first_work(now, done):%a %H:%M} UTC; the watchdog timer starts a run later", flush=True)
        return
    print(f"keeping live prices until {datetime.fromtimestamp(deadline, timezone.utc):%H:%M} UTC; timers switched on: {keep_timers(repo, token)}", flush=True)

    while time.time() < deadline - 20:
        now = datetime.now(timezone.utc)
        changed, promised = [], []
        if collector.tend():
            changed.append("news")
        if not handed and time.time() > deadline - OVERLAP_S:
            handed = hand_over(repo, token, me, now, done)
        if not handed and time.time() - compared >= RULES_CHECK_S:
            compared, new = time.time(), rules_changed(repo, token)
            if new and hand_over(repo, token, me, now, done):
                print(f"the rules of the scores have changed ({', '.join(new)}): the next run goes on with the new ones", flush=True)
                handed = True
                break
        if time.time() - index_at > 2 * 3600:
            try:
                index_rows, index_at = LP.load_index(src), time.time()
            except (requests.RequestException, ValueError) as exc:
                print("index reload failed:", exc, flush=True)
        for m in ("HK", "US"):
            sess, every = LP.phase(m, now)
            if asked_so_far(http) >= LP.TRIED:                             # more than ever went well: less often from now on
                every = max(every, LP.THIN)
            if sess == "closed":
                due.pop(m, None)
                opens = stamp(LP.next_window(m, now))
                if (markets.get(m) or {}).get("session", "closed") != "closed" or (markets.get(m) or {}).get("next", opens) != opens:
                    promised += signpost(m, markets.get(m))
                    markets[m] = dict(markets.get(m) or {}, session="closed", next=opens)
                    changed.append(m)
                continue
            if now.timestamp() < due.get(m, 0) - 1:
                continue
            for h, host in ((http, LP.HOST), (backup_http, LB.HOST)):
                h.open_circuit.clear()
                h.failures.clear()
                h.refusals.pop(host, None)
            gently, resting, spare = bool(slow.get(m)) or first.gently(), first.rests(now.timestamp()), not second.rests(now.timestamp())
            http.gaps[LP.HOST] = 1.2 if gently else LP.GAP_S              # after refusals: gently
            asked, reading = news.get(m, (0, None))
            if not reading or now.timestamp() - asked >= NEWS_S - 10 or (reading.done() and reading.exception()):
                reading = pool.submit(read_news, Path(a.out), m, index_rows, news_http, site, now)
                news[m] = (now.timestamp(), reading)
            if now.timestamp() - feeds[0] >= FEED_S - 10 and (feeds[1] is None or feeds[1].done()):
                if feeds[1] is not None and feeds[1].exception():
                    print("reading the news feeds:", type(feeds[1].exception()).__name__, feeds[1].exception(), flush=True)
                feeds = (now.timestamp(), feed_pool.submit(read_feeds, Path(a.out), index_rows, feed_http, now))
            try:
                res = LP.run(Path(a.out), m, index_rows, http, budget_s=240, now=now, sess=sess, gently=gently, backup=backup_http if spare else None,
                             main=not resting, jumps=second.jumps, delay=max(0.0, time.time() - now.timestamp()))
            except Exception as exc:  # noqa: BLE001  (the website shows the age of the last prices; the next round tries again)
                print(f"prices of {m} not updated: {type(exc).__name__} {exc}", flush=True)
                due[m] = next_fetch(now.timestamp(), every)
                continue
            first.told(now.timestamp(), not resting, res["refused"], res["share"], http.refusals.get(LP.HOST) or "no answer")
            second.told(now.timestamp(), bool(res["asked_backup"]), LB.HOST in backup_http.open_circuit, 1, backup_http.refusals.get(LB.HOST) or "no answer")
            slow[m], no_trading = pace(m, now, sess, every, slow.get(m, 0), res)
            due[m] = next_fetch(now.timestamp(), max(every, slow[m]), every)
            every = max(every, slow[m])
            promised += signpost(m, markets.get(m))
            before, today = markets.get(m) or {}, LP.local(m, now).date().isoformat()
            off = [d for d in before.get("days_off") or [] if d != today][-5:] + ([today] if no_trading else [])      # closed though the calendar says open
            markets[m] = {"session": sess, "updated": stamp(now), "day": res["day"],
                          "ok": res["ok"], "failed": res["kept"] + res["failed"], "every_s": every, "next": stamp(due[m]),
                          "by": res["by"], "no_trading_today": no_trading, "good": stamp(now) if res["ok"] > res["kept"] + res["failed"] else before.get("good"), **({"days_off": off} if off else {})}
            print(json.dumps(dict(res, asked=asked_so_far(http), refused=http.refusals.get(LP.HOST), first=first.state(), second=second.state())), flush=True)
            markets[m]["scores"] = score(Path(a.out), m, reading, now)
            if not markets[m]["scores"]["ok"]:
                markets[m]["scores"]["failing_since"] = (before.get("scores") or {}).get("failing_since") or stamp(now)
            changed.append(m)
            if markets[m]["scores"].get("from"):
                closing[m] = markets[m]["scores"]["from"]
        if time.time() - checked >= ALARM_CHECK_S and any(LP.phase(m, now)[0] == "regular" for m in NAMES):
            try:
                feeds_read = json.loads((Path(a.out) / "headlines.json").read_text())["read"].get("us")
            except (OSError, ValueError, KeyError, TypeError, AttributeError):       # a file of another form is as good as none
                feeds_read = None
            try:
                news_read = json.loads((Path(a.out) / "news" / "state.json").read_text())["gdelt"].get("read")
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                news_read = None
            checked = time.time()
            health(repo, token, now, markets, closing, feeds_read, news_read, site.gaps, (time.time() - lost) / 60 if lost else 0, site.check)
        for key, inputs in due_updates(now, held(done, tried, now), phase_name):
            try:
                before = begun_already(repo, token, key, now)
                if not before:
                    dispatch(repo, token, "nightly.yml", inputs)
                done[key] = before or now.strftime("%Y-%m-%dT%H:%M:%SZ")
                print(f"{'found' if before else 'started'} the full update: {key}", flush=True)
                changed.append(key)
            except (RuntimeError, requests.RequestException) as exc:
                n = tried.get(key, (0, 0))[0] + 1
                tried[key] = (n, now.timestamp())
                print(f"could not start {key} (try {n}): {exc}", flush=True)
                if n >= 5:
                    done[key] = "failed"
        if changed:
            status = {"generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "run": me, "markets": markets,
                      "updates_started": done, "next_update": next_updates(now, done), "price_source": first.state(), "backup_source": second.state(),
                      "note": "Prices from Yahoo Finance (Hong Kong delayed by at least 15 minutes), what it doesn't answer from Tencent, and the quick-trade scores "
                              f"worked out from them, every {LP.REG // 60} minutes in regular trading and every {LP.THIN // 60} in the "
                              "US pre-market and after hours."}
            status_path.write_text(json.dumps(status, separators=(",", ":")))
            lost = lost or time.time()
            try:
                if branch.publish(f"Live prices {now:%Y-%m-%dT%H:%MZ}", promised) is not False:
                    lost = None
                print(f"round finished {time.time() - now.timestamp():.0f} s after it started", flush=True)
            except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
                print("publishing failed, the next round tries again:", exc, flush=True)
        # sleep until the next refresh, window, full update or the end of this run
        now = datetime.now(timezone.utc)
        wake = [first_work(now, held(done, tried, now)).timestamp()] + [due[m] for m in due]
        nxt = min(min(wake), deadline - 20)
        time.sleep(min(max(nxt - time.time(), 5), 600))

    collector.stop()
    if not handed:
        hand_over(repo, token, me, datetime.now(timezone.utc), done)


if __name__ == "__main__":
    main()
