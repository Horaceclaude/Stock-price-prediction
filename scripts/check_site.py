"""A small check from outside, a few times a day (.github/workflows/check.yml): does the live job run, is the published website up to
date, and do the other jobs work? The live job checks its own prices and scores (live_keeper.trouble), but it can't report that it
doesn't run at all, and it doesn't see the publishing of the website. Both checks write into the same one alarm, an issue in the
repository, and it is closed by itself.

It only looks at ages, counted in trading time, so weekends, holidays, half days (site/calendar.js) and a job that GitHub starts late
raise no alarm:
  * the live prices of a market are LIVE_MIN minutes of its reading time old (status.json on the branch "live");
  * the published website can't be read, or its closing prices lack a trading day that ended more than CLOSE_H hours ago;
  * the news update has not succeeded for NEWS_H hours (it is due three times a day);
  * the last publishing of a new design failed, and nothing has published the website since.
What GitHub doesn't answer is unknown: then no alarm is opened or closed.

    python scripts/check_site.py            (GH_TOKEN, GITHUB_REPOSITORY)"""
from __future__ import annotations

import base64
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_keeper as LK  # noqa: E402
import live_prices as LP  # noqa: E402

LIVE_MIN, CLOSE_H, NEWS_H = 150, 20, 36


def reading_minutes(m: str, since: datetime, now: datetime) -> float:
    """The minutes between two times in which the live job reads this market's prices; at most the last seven days."""
    a, b, total = LP.local(m, max(since, now - timedelta(days=7))), LP.local(m, now), 0.0
    for k in range((b.date() - a.date()).days + 1):
        day = a.date() + timedelta(days=k)
        if day.weekday() < 5:
            for x, y, _name, _every in LP.windows(m, day.isoformat()):
                lo, hi = (max(x, a.hour * 60 + a.minute) if k == 0 else x), (min(y, b.hour * 60 + b.minute) if day == b.date() else y)
                total += max(0, hi - lo)
    return total


def last_close(m: str, now: datetime, days_off=()) -> str:
    """The newest trading day that ended more than CLOSE_H hours ago."""
    t = LP.local(m, now)
    for k in range(20):
        day = (t - timedelta(days=k)).date()
        name = day.isoformat()
        if day.weekday() < 5 and name not in LP.DAYS["HOLIDAYS"][m] and name not in days_off:
            end = LP.regular(m, name)[1]
            if datetime(day.year, day.month, day.day, end // 60, end % 60, tzinfo=t.tzinfo) + timedelta(hours=CLOSE_H) <= t:
                return name
    return ""


def published_since(github, then: str) -> bool:
    """Has another job put the website online after `then`? Only its own publishing step counts: a timed run that had nothing to do ends well too."""
    for w in ("news.yml", "nightly.yml"):
        for r in github(f"/actions/workflows/{w}/runs?per_page=5&status=success")["workflow_runs"] or []:
            if r["updated_at"] > then and any(j["name"].split(" / ")[0] == "deploy" and j.get("conclusion") == "success" for j in github(f"/actions/runs/{r['id']}/jobs?per_page=50")["jobs"]):
                return True
    return False


def look(now: datetime, github, site) -> tuple[list[str], list[str]]:
    """(what is wrong, what could not be found out). github(path): an answer of GitHub's API; site(): the published meta.json."""
    bad, unknown, status, ran = [], [], {}, {}
    try:
        status = json.loads(base64.b64decode(github("/contents/status.json?ref=live")["content"]))
        for m, name in LK.NAMES.items():
            t = ((status.get("markets") or {}).get(m) or {}).get("updated")
            quiet = reading_minutes(m, now - timedelta(minutes=LK.minutes_since(t, now) if t else 10080), now)
            if quiet >= LIVE_MIN:
                bad.append(f"{name}: the live prices and scores have had no update {'since ' + t.replace('T', ' ')[:16] + ' UTC' if t else 'at all'}, although the market was open. "
                           "The job “Live prices and scores” does not run, or it can't save its work.")
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        unknown.append(f"status.json: {type(exc).__name__} {exc}")
    for w, only in (("news.yml", "success"), ("nightly.yml", "success"), ("site.yml", "completed")):
        try:
            ran[w] = (github(f"/actions/workflows/{w}/runs?per_page=1&status={only}")["workflow_runs"] or [{}])[0]
        except (RuntimeError, OSError, ValueError, KeyError, TypeError) as exc:
            unknown.append(f"{w}: {type(exc).__name__} {exc}")
    age = lambda w: LK.minutes_since(ran[w].get("updated_at"), now) / 60    # noqa: E731
    if ran.get("news.yml") and age("news.yml") > NEWS_H:
        bad.append(f"The news and videos have not been updated since {ran['news.yml']['updated_at'].replace('T', ' ')[:16]} UTC: the job “Update YouTube & news” fails or does not run.")
    s = ran.get("site.yml") or {}
    if s.get("conclusion") in ("failure", "timed_out", "startup_failure"):
        try:
            if not published_since(github, s["updated_at"]):
                bad.append("The last change of the website's design could not be published (the job “Update website design” failed). The website still shows the version before it.")
        except (RuntimeError, OSError, ValueError, KeyError, TypeError) as exc:
            unknown.append(f"publishing after site.yml: {type(exc).__name__} {exc}")
    try:
        dates = site().get("price_dates") or {}
        for m, name in LK.NAMES.items():
            want = last_close(m, now, ((status.get("markets") or {}).get(m) or {}).get("days_off") or [])
            if str(dates.get(m) or "") < want:
                bad.append(f"{name}: the published website has closing prices up to {dates.get(m) or 'no day'}, and those of {want} are missing. The job “Full update” or the publishing after it fails.")
    except (RuntimeError, OSError, ValueError, AttributeError) as exc:
        if len(ran) == 0 and len(unknown) == 4:                                    # nothing at all could be read: this machine has no network
            unknown.append(f"website: {type(exc).__name__}")
        else:
            bad.append("The website could not be read: its data file gave no answer three times. If the page does not open for you either, GitHub's pages are down or the last publishing went wrong.")
    return bad, unknown


def main() -> None:
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]

    def site() -> dict:
        r = requests.get(LP.site_data_url() + "/meta.json", timeout=60)
        r.raise_for_status()
        return r.json()
    bad, unknown = look(datetime.now(timezone.utc), lambda path: LK.patiently("GitHub", lambda: LK.gh("GET", f"/repos/{repo}{path}", token), 3),
                        lambda: LK.patiently("the website", site, 3))
    print("check:", bad or "all well", "| not known:", unknown or "nothing",
          "| alarm:", LK.alarm(repo, token, bad, "check") if bad or not unknown else "left as it is")


if __name__ == "__main__":
    main()
