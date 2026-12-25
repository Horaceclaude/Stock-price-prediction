"""scripts/check_site.py, the small timed check from outside: it finds a live job that doesn't run, a website that isn't published any
more and a news update that fails, and it says nothing on weekends, holidays, half days or while GitHub starts a job late.
Nothing is downloaded."""
import base64
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_site as CS  # noqa: E402
import live_prices as LP  # noqa: E402

utc = lambda *a: datetime(*a, tzinfo=timezone.utc)                                 # noqa: E731
iso = lambda t: t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")                                    # noqa: E731


def world(now, live_until=None, published_until=None, news=6, site=("success", 50), late=timedelta(0), broken=(), days_off=None, page_until=None, skipped=()):
    """What GitHub and the website answer at `now` when everything has worked: until live_until / published_until, if given."""
    markets = {}
    for m in ("HK", "US"):
        t = min(now, live_until or now) - timedelta(minutes=4)
        while LP.phase(m, t)[0] == "closed":
            t -= timedelta(minutes=5)
        lt = LP.local(m, t)
        opened = lt.replace(hour=0, minute=0, second=0) + timedelta(minutes=LP.windows(m, lt.date().isoformat())[0][0])
        if late and t - opened < late:                                              # GitHub started the day's first run late: nothing before that
            t = opened - timedelta(minutes=10)
            while LP.phase(m, t)[0] == "closed":
                t -= timedelta(minutes=5)
        markets[m] = {"updated": iso(t), "days_off": days_off or []}
    status, dates = {"markets": markets}, {}
    for m in ("HK", "US"):
        d = min(now, published_until or now).date()
        while not (d.weekday() < 5 and LP.windows(m, d.isoformat()) and datetime(d.year, d.month, d.day, LP.regular(m, d.isoformat())[1] // 60, tzinfo=LP.ZoneInfo(LP.ZONES[m]))
                   + timedelta(hours=18) <= min(now, published_until or now)):       # the timer's run, started late, ends within 18 hours
            d -= timedelta(days=1)
        dates[m] = d.isoformat()
    runs = {"news.yml": {"id": 1, "updated_at": iso(now - timedelta(hours=news)), "conclusion": "success"}, "nightly.yml": {"id": 2, "updated_at": iso(now - timedelta(hours=30)), "conclusion": "success"},
            "site.yml": {"updated_at": iso(now - timedelta(hours=site[1])), "conclusion": site[0]}}

    def github(path):
        if any(b in path for b in broken):
            raise RuntimeError("GitHub API GET: 502")
        if "status.json" in path:
            return {"content": base64.b64encode(json.dumps(status).encode()).decode()}
        if "/jobs" in path:                                                              # a skipped run: its publishing step has not run
            return {"jobs": [{"name": "gate", "conclusion": "success"}, {"name": "deploy", "conclusion": "success" if path.split("/")[3] not in skipped else "skipped"}]}
        return {"workflow_runs": [runs[re.search(r"workflows/(\S+?)/", path)[1]]]}

    def page():
        if "page" in broken:
            raise requests.ConnectionError("no route")
        return {"price_dates": dates}
    return CS.look(now, github, page)


def timers():
    """Every time the workflow's own timer starts the check in the last ten weeks of the year, up to seven hours late."""
    days = [re.findall(r'cron: "(\d+) ([\d,]+) \* \* ([\d,-]+)"', (ROOT / ".github" / "workflows" / "check.yml").read_text())][0]
    for k in range(75):
        day = utc(2026, 10, 25) + timedelta(days=k)
        for minute, hours, wd in days:
            if ("1-5" == wd) == (day.weekday() < 5):
                for h in hours.split(","):
                    for wait in (0, 1, 3, 7):
                        yield day + timedelta(hours=int(h) + wait, minutes=int(minute))


def test_no_false_alarm_in_ten_weeks_with_holidays_half_days_and_late_starts():
    times = list(timers())
    assert len(times) > 600 and any(t.date().isoformat() == "2026-12-25" for t in times)
    for t in times:
        assert world(t) == ([], []), t
        assert world(t, late=timedelta(hours=2)) == ([], []), t                       # the morning's first run came two hours late


def test_a_live_job_that_does_not_run_is_found_the_same_trading_day():
    dead = utc(2026, 12, 22, 9, 30)                                                   # Tuesday, before New York opens
    first = next(t for t in (utc(2026, 12, 22, 11, 23), utc(2026, 12, 22, 17, 23)) if world(t, live_until=dead)[0])
    bad, unknown = world(first, live_until=dead)
    assert first == utc(2026, 12, 22, 17, 23) and len(bad) == 1 and "United States: the live prices and scores have had no update since 2026-12-22 09:" in bad[0] and not unknown
    both = world(utc(2026, 12, 23, 11, 23), live_until=dead)[0]
    assert len(both) == 2 and "Hong Kong" in both[0]
    # dead since Christmas Eve's close: over the holidays nothing is missing; found on Monday, December 28
    eve = utc(2026, 12, 25, 1)
    assert not any(world(t, live_until=eve)[0] for t in timers() if eve < t < utc(2026, 12, 28, 1))
    assert "Hong Kong" in world(utc(2026, 12, 28, 5, 23), live_until=eve)[0][0]
    # a branch that was never written
    assert "no update at all" in CS.look(utc(2026, 12, 23, 17, 23), lambda p: {"content": base64.b64encode(b"{}").decode()} if "status" in p else {"workflow_runs": []}, lambda: {"price_dates": {"HK": "9", "US": "9"}})[0][0]


def test_a_website_that_is_not_published_any_more_is_found():
    now = utc(2026, 12, 23, 17, 23)
    bad, _ = world(now, published_until=utc(2026, 12, 22, 6))
    assert len(bad) == 2 and "Hong Kong: the published website has closing prices up to 2026-12-21, and those of 2026-12-22 are missing" in bad[0]
    assert "could not be read" in world(now, broken=("page",))[0][0]
    assert "could not be published" in world(now, site=("failure", 3), news=6)[0][0]
    assert world(now, site=("failure", 8), news=6)[0] == [] == world(now, site=("cancelled", 3))[0]           # the news update has published it since
    # an exchange that was closed though the calendar doesn't know it: no day is missing
    assert not any("Hong Kong" in x for x in world(now, published_until=utc(2026, 12, 22, 6), days_off=["2026-12-22"])[0])


def test_a_news_update_that_fails_is_found_after_a_day_and_a_half():
    now = utc(2026, 12, 26, 11, 23)
    assert world(now, news=35)[0] == [] and "news and videos have not been updated since 2026-12-24 22:23" in world(now, news=37)[0][0]


def test_what_is_not_answered_is_unknown_and_changes_no_alarm(monkeypatch, capsys):
    now = utc(2026, 12, 23, 17, 23)
    bad, unknown = world(now, broken=("status.json", "news.yml"))
    assert bad == [] and len(unknown) == 2
    bad, unknown = world(now, broken=("status.json", "news.yml", "nightly.yml", "site.yml", "page"))
    assert bad == [] and len(unknown) == 5                                          # this machine has no network: the website isn't blamed
    said = []
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GH_TOKEN", "x")
    monkeypatch.setattr(CS.LK, "alarm", lambda repo, token, bad, who: said.append((bad, who)) or "opened")
    for answer in ((["old"], ["news"]), ([], ["news"]), ([], [])):
        monkeypatch.setattr(CS, "look", lambda *a, answer=answer: answer)
        CS.main()
    assert said == [(["old"], "check"), ([], "check")] and "left as it is" in capsys.readouterr().out


def test_the_check_needs_only_what_its_workflow_installs_and_may_do():
    text = (ROOT / ".github" / "workflows" / "check.yml").read_text()
    live = (ROOT / ".github" / "workflows" / "live_run.yml").read_text()
    install = re.search(r"run: (pip install .*)", live)[1]
    assert install in text and "issues: write" in text and "actions: read" in text and "contents: read" in text and "live.yml" not in text


@pytest.mark.parametrize("m,a,b,minutes", [("HK", utc(2026, 12, 23, 4, 25), utc(2026, 12, 23, 5, 10), 0), ("HK", utc(2026, 12, 23, 4), utc(2026, 12, 23, 5, 30), 45),
                                           ("US", utc(2026, 12, 25, 1, 15), utc(2026, 12, 28, 9), 0), ("HK", utc(2026, 12, 24, 5), utc(2026, 12, 28, 1, 40), 5)])
def test_reading_minutes(m, a, b, minutes):
    assert CS.reading_minutes(m, a, b) == minutes


def test_a_design_that_was_not_published_is_not_forgotten():
    """A timed run that had nothing to do ends well too: it has published nothing, so the failed publishing still counts."""
    now = datetime(2026, 12, 23, 20, 0, tzinfo=timezone.utc)
    told = lambda **k: [b for b in world(now, site=("failure", 40), **k)[0] if "design" in b]          # noqa: E731
    assert told(skipped=("1", "2")) and not told(skipped=("1",)) and not told(skipped=("2",)) and not told()
    assert [b for b in world(now, site=("failure", 2))[0] if "design" in b]                             # nothing ran since
    bad, unknown = world(now, site=("failure", 40), broken=("/jobs",))
    assert not bad and any("publishing" in u for u in unknown)
