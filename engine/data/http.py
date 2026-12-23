"""A polite HTTP client: honest User-Agent, per-host pacing, disk cache, backoff on 429/5xx,
and a circuit breaker that stops calling a host for the rest of the run after repeated refusals.

It never disguises itself: if a site refuses automated access, the data is marked unavailable.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
import threading
import time
from pathlib import Path
from urllib.parse import urlencode, urlparse

import requests

from .. import config

log = logging.getLogger(__name__)
# Static file hosts (S3 / CloudFront) answer 403 for files that do not exist yet: treat as "not found".
MISSING_IS_403 = {"cdn.finra.org"}


class SecNotConfigured(RuntimeError):
    pass


class Http:
    def __init__(self, cache_dir: Path | None = None, gaps: dict[str, float] | None = None):
        self.cache_dir = Path(cache_dir or config.CACHE) / "http"
        self.session = requests.Session()
        self.gaps = gaps or {}                      # seconds between two requests to a host, when not the usual ones
        self.lock = threading.Lock()                # several threads may ask: each start gets its own moment
        self.last_call: dict[str, float] = {}
        self.failures: dict[str, int] = {}
        self.open_circuit: set[str] = set()
        self.stats: dict[str, dict] = {}
        self.refusals: dict[str, int] = {}          # the last refusal of a host: its HTTP status

    # ------------------------------------------------------------------ helpers
    def _key(self, url: str, params: dict | None) -> Path:
        full = url + ("?" + urlencode(sorted((params or {}).items())) if params else "")
        h = hashlib.sha1(full.encode()).hexdigest()
        host = urlparse(url).netloc
        return self.cache_dir / host / h[:2] / (h + ".gz")

    def _headers(self, host: str) -> dict:
        if host.endswith("sec.gov"):
            if not config.SEC_CONTACT_EMAIL:
                raise SecNotConfigured("Set SEC_CONTACT_EMAIL to use SEC data (SEC fair-access policy).")
            return {"User-Agent": f"StockPricePrediction/1.0 {config.SEC_CONTACT_EMAIL}",
                    "Accept-Encoding": "gzip, deflate"}
        return {"User-Agent": config.PLAIN_AGENT if host in config.PLAIN_HOSTS else config.USER_AGENT, "Accept": "*/*"}

    def _pace(self, host: str):
        gap = self.gaps.get(host) or config.HOST_INTERVAL.get(host, config.DEFAULT_INTERVAL)
        with self.lock:
            now = time.time()
            at = self.last_call[host] = max(now, self.last_call.get(host, 0) + gap)
        if at > now:
            time.sleep(at - now)

    def _stat(self, host: str, key: str):
        s = self.stats.setdefault(host, {"ok": 0, "cached": 0, "fail": 0, "refused": 0})
        s[key] += 1

    # ------------------------------------------------------------------ main
    def get(self, url: str, params: dict | None = None, max_age: float | None = 86400,
            cache: bool = True, timeout: float = 60, retries: int = 3, keep=None, waits: tuple | None = None) -> bytes | None:
        """Return the response body, using the disk cache when younger than `max_age` seconds
        (max_age=None means cached forever). Returns None when unavailable.
        keep(body) says whether an answer is worth storing. One that isn't (a "not ready yet" page sent with HTTP 200)
        is never stored, and returned only when there is no older good answer; a stored one is asked for again.
        waits: for a source that has a stand-in. A silent or broken answer is asked for again after these seconds; a refusal (403
        or 429) ends all requests to that host at once until open_circuit is cleared, and so do three answers in a row that never came."""
        if waits is not None:
            retries = len(waits)
        host = urlparse(url).netloc
        path = self._key(url, params)
        if cache and path.exists():
            age = time.time() - path.stat().st_mtime
            if max_age is None or age < max_age:
                with gzip.open(path, "rb") as fh:
                    body = fh.read()
                if keep is None or keep(body):
                    self._stat(host, "cached")
                    return body
        if host in self.open_circuit:
            return self._stale(path)
        headers = self._headers(host)
        backoff = 20.0
        for attempt in range(retries + 1):
            self._pace(host)
            if waits is not None and host in self.open_circuit:             # refused while this one waited for its turn
                return self._stale(path)
            try:
                r = self.session.get(url, params=params, headers=headers, timeout=timeout)
            except requests.RequestException as exc:
                log.warning("GET %s failed: %s", url, exc)
                self._stat(host, "fail")
                if waits is not None:
                    if self._give_up(host, attempt, waits):
                        return self._stale(path)
                    continue
                time.sleep(min(backoff, 60))
                backoff *= 2
                continue
            if r.status_code == 200:
                self.failures[host] = 0
                self._stat(host, "ok")
                if keep is not None and not keep(r.content):
                    old = self._stale(path) if cache else None
                    return old if old is not None and keep(old) else r.content
                if cache:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with gzip.open(path, "wb") as fh:
                        fh.write(r.content)
                return r.content
            if r.status_code in (404, 410) or (r.status_code == 403 and host in MISSING_IS_403):
                self._stat(host, "fail")
                return None
            if r.status_code in (403, 429, 500, 502, 503, 504):
                self._stat(host, "refused")
                self.refusals[host] = r.status_code
                if waits is not None:
                    if r.status_code in (403, 429):
                        self.open_circuit.add(host)
                        return self._stale(path)
                    if self._give_up(host, attempt, waits):
                        return self._stale(path)
                    continue
                self.failures[host] = self.failures.get(host, 0) + 1
                if self.failures[host] >= 8:
                    log.warning("Too many refusals from %s (HTTP %d); not calling it again this run.", host, r.status_code)
                    self.open_circuit.add(host)
                    return self._stale(path)
                retry_after = r.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else backoff
                time.sleep(min(wait, 120))
                backoff *= 2
                continue
            self._stat(host, "fail")
            return None
        return self._stale(path)

    def _give_up(self, host: str, attempt: int, waits: tuple) -> bool:
        """After an answer that didn't come: wait and say False (ask again), or True when the tries are used up."""
        if host in self.open_circuit:
            return True
        if attempt < len(waits):
            time.sleep(waits[attempt])
            return host in self.open_circuit
        self.failures[host] = self.failures.get(host, 0) + 1
        if self.failures[host] >= 3:
            self.open_circuit.add(host)
        return True

    def forget(self, url: str, params: dict | None = None):
        """Drop a cached answer (e.g. an empty one) so the next run asks again instead of reusing it for days."""
        path = self._key(url, params)
        if path.exists():
            path.unlink()

    @staticmethod
    def _stale(path: Path) -> bytes | None:
        if path.exists():
            with gzip.open(path, "rb") as fh:
                return fh.read()
        return None

    def get_json(self, url: str, params: dict | None = None, **kw):
        raw = self.get(url, params, **kw)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return None

    def get_text(self, url: str, params: dict | None = None, encoding: str = "utf-8", **kw) -> str | None:
        raw = self.get(url, params, **kw)
        return raw.decode(encoding, errors="replace") if raw is not None else None
