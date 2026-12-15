"""Keeps the website's live prices fresh all trading day, and starts the full update right after each market closes.

Why a long-running job instead of a timer: GitHub's scheduler starts this repository's timed jobs late, by 1 to 7
hours, and sometimes not at all (measured in December 2026: the YouTube & news refresh set for 05:41 UTC ran at
10:59; the nightly update set for 22:17 UTC starts about 23:30). Runs started by a workflow_dispatch event begin
within seconds, so one run of .github/workflows/live.yml loops for up to about 5 h 45 min, refreshing whichever
market is trading (scripts/live_prices.py), and before it stops it starts its successor. Timed runs remain only as a
watchdog: one that finds a live run already working ends at once.

What it does, every few minutes on weekdays:
  * Hong Kong 09:35-12:25 and 13:10-16:35 HKT (prices delayed 15 minutes): every 5 minutes;
  * US pre-market 04:00-09:30 and after hours 16:00-20:15 New York time: every 10 minutes; regular session every 5;
  * pushes the files to the branch "live" (one commit, replaced each time), which the website reads;
  * at 16:40 HKT and 16:25 New York time starts the full update (nightly.yml) for the market that has just
    closed, in two steps: prices, scores and charts first (ready about an hour after the close), then that market's
    company data (accounts, filings, results), queued behind it.

    python scripts/live_keeper.py --out live [--minutes 345] [--after RUN_ID]

Environment: GH_TOKEN (the workflow's GITHUB_TOKEN), GITHUB_REPOSITORY, GITHUB_RUN_ID, SPP_PHASE (coverage passed to
the full update).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine.data.http import Http  # noqa: E402
import live_prices as LP  # noqa: E402

API = "https://api.github.com"
WORKFLOW = "live.yml"
AFTER_CLOSE = {"HK": (16, 40), "US": (16, 25)}     # local time at which the full update starts
CATCH_UP_HOURS = 3                                   # a keeper started later still starts a missed update
SUCCESSOR_WITHIN_H = 12                              # keep the chain going if a market trades within this time
ALIGN_S = 20                                         # fetch 20 s after each 5- or 10-minute mark (bars complete)


# ------------------------------------------------------------------ GitHub
def gh(method: str, path: str, token: str, body: dict | None = None, timeout: float = 30):
    r = requests.request(method, API + path, json=body, timeout=timeout,
                         headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                  "X-GitHub-Api-Version": "2022-11-28"})
    if r.status_code >= 400:
        raise RuntimeError(f"GitHub API {method} {path}: {r.status_code} {r.text[:200]}")
    return r.json() if r.content else None


def active_runs(repo: str, token: str) -> list[dict]:
    j = gh("GET", f"/repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page=30", token) or {}
    return [{"id": int(r["id"]), "status": r["status"], "created_at": r["created_at"]}
            for r in j.get("workflow_runs") or [] if r.get("status") != "completed"]


def older_keeper(runs: list[dict], me: int, predecessor: int | None) -> int | None:
    """The id of an older run that is still working (it is in charge), ignoring the predecessor that handed over."""
    older = [r["id"] for r in runs if r["id"] < me and r["id"] != predecessor]
    return min(older) if older else None


def wait_until_done(repo: str, token: str, run_id: int, timeout_s: float = 900) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            if (gh("GET", f"/repos/{repo}/actions/runs/{run_id}", token) or {}).get("status") == "completed":
                return True
        except RuntimeError as exc:
            print("checking the previous run:", exc, flush=True)
        time.sleep(10)
    return False


def dispatch(repo: str, token: str, workflow: str, inputs: dict) -> None:
    gh("POST", f"/repos/{repo}/actions/workflows/{workflow}/dispatches", token, {"ref": "main", "inputs": inputs})


# ------------------------------------------------------------------ schedule
def due_updates(now: datetime, done: dict, phase_name: str) -> list[tuple[str, dict]]:
    """Full updates to start now, per market and trading day, from its AFTER_CLOSE time for CATCH_UP_HOURS, in two
    steps: first prices, scores and charts from the company data already saved (about an hour), then the market's
    company data again (accounts, filings, results: about 1.5 hours more), queued behind the first."""
    out = []
    for m, (h, mi) in AFTER_CLOSE.items():
        lt = LP.local(m, now)
        if lt.weekday() >= 5:
            continue
        at = lt.replace(hour=h, minute=mi, second=0, microsecond=0)
        if not at <= lt < at + timedelta(hours=CATCH_UP_HOURS):
            continue
        name, day = ("Hong Kong" if m == "HK" else "US"), lt.date().isoformat()
        if f"update-{m}-{day}" not in done:
            out.append((f"update-{m}-{day}", {"phase": phase_name, "reason": f"after the {name} close: prices, scores and charts",
                                              "collect": "none"}))
        if f"data-{m}-{day}" not in done:
            out.append((f"data-{m}-{day}", {"phase": phase_name, "reason": f"after the {name} close: company data", "collect": m}))
    return out


def next_update_time(now: datetime, done: dict) -> datetime:
    best = now + timedelta(days=7)
    for m, (h, mi) in AFTER_CLOSE.items():
        lt = LP.local(m, now)
        for k in range(8):
            d = (lt + timedelta(days=k))
            if d.weekday() >= 5:
                continue
            at = d.replace(hour=h, minute=mi, second=0, microsecond=0)
            day = at.date().isoformat()
            if (f"update-{m}-{day}" in done and f"data-{m}-{day}" in done) or at + timedelta(hours=CATCH_UP_HOURS) <= lt:
                continue
            best = min(best, max(at, lt).astimezone(timezone.utc))
            break
    return best


def held(done: dict, tried: dict, now: datetime, retry_s: float = 300) -> dict:
    """Updates already started, plus those whose start failed less than retry_s ago (tried again after that)."""
    out = dict(done)
    out.update({k: "retry" for k, (n, t) in tried.items() if now.timestamp() - t < retry_s})
    return out


def next_fetch(t_last: float, every: int) -> float:
    """When the next refresh is due after one at t_last (UTC seconds): ALIGN_S seconds after a multiple of `every`
    (so the last 5-minute bar is complete), at least half an interval later."""
    earliest = t_last + every / 2
    nxt = int(earliest) // every * every + ALIGN_S
    return nxt if nxt >= earliest else nxt + every


def first_work(now: datetime, done: dict) -> datetime:
    """The next moment this keeper has something to do: a market window opening or a full update to start."""
    return min([LP.next_window(m, now) for m in ("HK", "US")] + [next_update_time(now, done)])


# ------------------------------------------------------------------ git
class Branch:
    def __init__(self, folder: Path, repo: str, token: str):
        self.folder, self.url = folder, f"https://x-access-token:{token}@github.com/{repo}.git"

    def git(self, *args, check=True):
        return subprocess.run(["git", "-C", str(self.folder), *args], check=check, capture_output=True, text=True,
                              env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))

    def open(self):
        if self.folder.exists() and (self.folder / ".git").exists():
            return
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "live", self.url, str(self.folder)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            self.folder.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "init", "-q", "-b", "live", str(self.folder)], check=True)
        self.git("config", "user.name", "github-actions[bot]")
        self.git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")

    def publish(self, msg: str) -> bool:
        """One commit on the branch, replaced each time (the files are a snapshot, history is not needed)."""
        self.git("add", "-A")
        has_head = self.git("rev-parse", "--verify", "-q", "HEAD", check=False).returncode == 0
        if has_head and self.git("diff", "--cached", "--quiet", check=False).returncode == 0:
            return False
        self.git("commit", "-q", *(["--amend"] if has_head else []), "-m", msg)
        for i in range(3):
            r = self.git("push", "-q", "-f", self.url, "HEAD:live", check=False)
            if r.returncode == 0:
                return True
            time.sleep(5 * (i + 1))
        print("push failed:", r.stderr[-300:].replace(self.url, "<repo>"), flush=True)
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
    other = older_keeper(active_runs(repo, token), me, predecessor)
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
    done = {k: v for k, v in (status.get("updates_started") or {}).items()
            if datetime.now(timezone.utc) - datetime.fromisoformat(v.replace("Z", "+00:00")) < timedelta(days=4)}
    markets = status.get("markets") or {}
    src = a.index or LP.site_data_url()
    index_rows, index_at = LP.load_index(src), time.time()
    http = Http(cache_dir=Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "live_cache")
    due: dict[str, float] = {}
    slow: dict[str, int] = {}
    tried: dict[str, tuple[int, float]] = {}
    now = datetime.now(timezone.utc)
    if first_work(now, done) - now > timedelta(hours=SUCCESSOR_WITHIN_H):
        print(f"nothing to do before {first_work(now, done):%a %H:%M} UTC; the watchdog timer starts a run later", flush=True)
        return
    print(f"keeping live prices until {datetime.fromtimestamp(deadline, timezone.utc):%H:%M} UTC", flush=True)

    while time.time() < deadline - 20:
        now = datetime.now(timezone.utc)
        changed = []
        if time.time() - index_at > 2 * 3600:
            try:
                index_rows, index_at = LP.load_index(src), time.time()
            except (requests.RequestException, ValueError) as exc:
                print("index reload failed:", exc, flush=True)
        for m in ("HK", "US"):
            sess, every = LP.phase(m, now)
            if sess == "closed":
                due.pop(m, None)
                if (markets.get(m) or {}).get("session") not in (None, "closed"):
                    markets[m] = dict(markets.get(m) or {}, session="closed")
                    changed.append(m)
                continue
            if now.timestamp() < due.get(m, 0) - 1:
                continue
            every = max(every, slow.get(m, 0))
            http.open_circuit.clear()
            http.failures.clear()
            res = LP.run(Path(a.out), m, index_rows, http, budget_s=240, now=now, sess=sess)
            total = res["ok"] + res["failed"]
            # Yahoo refusing most requests: ask half as often (up to every 30 minutes) until it answers again
            slow[m] = min(1800, every * 2) if total and res["ok"] < total / 2 else 0
            lt = LP.local(m, now)
            no_trading = res["day"] != lt.strftime("%Y-%m-%d") and sess != "pre" and \
                lt.hour * 60 + lt.minute > LP.WINDOWS[m][0][0] + 60
            if no_trading:
                slow[m] = 1800       # an exchange holiday: the answers stay on the last trading day
            due[m] = next_fetch(now.timestamp(), max(every, slow[m]))
            markets[m] = {"session": sess, "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "day": res["day"],
                          "ok": res["ok"], "failed": res["failed"], "every_s": max(every, slow[m]),
                          "next": datetime.fromtimestamp(due[m], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                          "no_trading_today": no_trading}
            print(json.dumps(res), flush=True)
            changed.append(m)
        for key, inputs in due_updates(now, held(done, tried, now), phase_name):
            try:
                dispatch(repo, token, "nightly.yml", inputs)
                done[key] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
                print(f"started the full update: {key}", flush=True)
                changed.append(key)
            except (RuntimeError, requests.RequestException) as exc:
                n = tried.get(key, (0, 0))[0] + 1
                tried[key] = (n, now.timestamp())
                print(f"could not start {key} (try {n}): {exc}", flush=True)
                if n >= 5:
                    done[key] = "failed"
        if changed:
            status = {"generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "run": me, "markets": markets,
                      "updates_started": done,
                      "note": "Live prices from Yahoo Finance (delayed; Hong Kong at least 15 minutes), every 5 minutes "
                              "in regular trading and every 10 in the US pre-market and after hours."}
            status_path.write_text(json.dumps(status, separators=(",", ":")))
            branch.publish(f"Live prices {now:%Y-%m-%dT%H:%MZ}")
        # sleep until the next refresh, window, full update or the end of this run
        now = datetime.now(timezone.utc)
        wake = [first_work(now, held(done, tried, now)).timestamp()] + [due[m] for m in due]
        nxt = min(min(wake), deadline - 20)
        time.sleep(min(max(nxt - time.time(), 5), 600))

    # hand over to a new run if there is work within SUCCESSOR_WITHIN_H; otherwise the watchdog timer starts one
    now = datetime.now(timezone.utc)
    soon = first_work(now, done)
    if soon - now < timedelta(hours=SUCCESSOR_WITHIN_H):
        try:
            dispatch(repo, token, WORKFLOW, {"after": str(me)})
            print("started the next live run", flush=True)
        except (RuntimeError, requests.RequestException) as exc:
            print("could not start the next live run:", exc, flush=True)
    else:
        print(f"nothing to do before {soon:%a %H:%M} UTC; the watchdog timer starts the next run", flush=True)


if __name__ == "__main__":
    main()
