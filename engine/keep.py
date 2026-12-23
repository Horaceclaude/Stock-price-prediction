"""Work once, use again: keeps the results of slow calculations on disk, so that nothing is worked out twice from the same input.

After each market close only that market has new prices; for the other half of the securities the slow models (GARCH, regimes,
simulation ...) would get exactly the same numbers and give exactly the same answer. A result is used again only when every
number that goes in, the code of the formulas and the versions of the maths packages are the same (a fingerprint of all of them is the
key), so the outcome is what working it out again would give. Anything else is worked out anew.

    @kept                      # a pure function: its result depends on its arguments only
    def fit(returns): ...

    with Kept("US:AAPL"):      # inside, results are looked up and kept in cache/results/US_AAPL.pkl; outside, the function just runs
        fit(r)
"""
from __future__ import annotations

import functools
import hashlib
import os
import pickle
import platform
import struct
from datetime import date
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

FOLDER = Path(config.CACHE) / "results"
_now: "Kept | None" = None                                          # the store in use, one per process


@functools.lru_cache(maxsize=1)
def edition() -> str:
    """The fingerprint of the formulas' code and of the packages they use: a change to any of them makes every kept result void."""
    h = hashlib.blake2b(platform.python_version().encode(), digest_size=16)
    for p in ("numpy", "pandas", "scipy", "statsmodels", "arch", "scikit-learn"):
        try:
            h.update(f"{p} {version(p)}".encode())
        except PackageNotFoundError:
            h.update(f"{p} none".encode())
    here = Path(__file__).parent
    for f in sorted([*here.glob("equations/*.py"), here / "pipeline" / "models.py", here / "pipeline" / "panel.py", here / "config.py", Path(__file__)]):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


class Unknown(TypeError):
    """An argument of a kind that has no fingerprint: the function then just runs."""


def _feed(h, x) -> None:
    if x is None or isinstance(x, (bool, np.bool_)):
        h.update(b"n" if x is None else b"T" if x else b"F")
    elif isinstance(x, (int, np.integer)):
        h.update(b"i" + str(int(x)).encode() + b";")
    elif isinstance(x, (float, np.floating)):
        h.update(b"f" + struct.pack("<d", float(x)))
    elif isinstance(x, (str, bytes)):
        b = x.encode("utf-8", "surrogatepass") if isinstance(x, str) else x
        h.update(b"s" + str(len(b)).encode() + b":" + b)
    elif isinstance(x, (pd.Timestamp, date)):
        h.update(b"d" + x.isoformat().encode() + b";")
    elif isinstance(x, np.ndarray):
        if x.dtype == object:
            h.update(b"O" + str(x.shape).encode())
            for v in x.ravel():
                _feed(h, v)
        else:
            h.update(b"a" + x.dtype.str.encode() + str(x.shape).encode())
            h.update(np.ascontiguousarray(x).tobytes())
    elif isinstance(x, pd.Series):
        h.update(b"S")
        _feed(h, x.index)
        _feed(h, x.to_numpy())
    elif isinstance(x, pd.DataFrame):
        h.update(b"D")
        _feed(h, x.index)
        for c in x.columns:
            _feed(h, c)
            _feed(h, x[c].to_numpy())
    elif isinstance(x, pd.RangeIndex):
        h.update(b"R" + f"{x.start},{x.stop},{x.step};".encode())
    elif isinstance(x, pd.Index):
        h.update(b"I" + str(x.dtype).encode() + str(getattr(x, "freqstr", None)).encode())
        _feed(h, x.asi8 if hasattr(x, "asi8") else x.to_numpy())
    elif isinstance(x, (list, tuple)):
        h.update(b"(" + str(len(x)).encode())
        for v in x:
            _feed(h, v)
    elif isinstance(x, dict):
        h.update(b"{" + str(len(x)).encode())
        for k, v in x.items():
            _feed(h, k)
            _feed(h, v)
    else:
        raise Unknown(type(x).__name__)


def fingerprint(*x) -> str:
    h = hashlib.blake2b(digest_size=16)
    _feed(h, x)
    return h.hexdigest()


class Kept:
    """The kept results of one security (or of one market's models). What wasn't used this time is dropped when it is saved."""

    def __init__(self, name: str, folder: Path | None = None):
        self.path = Path(folder or FOLDER) / (name.replace(":", "_").replace("/", "_") + ".pkl")
        self.rows, self.used, self.hits, self.misses, self.busy = {}, {}, 0, 0, False

    def __enter__(self):
        global _now
        self.before, _now = _now, self
        try:
            d = pickle.loads(self.path.read_bytes())
            self.rows = d["rows"] if d.get("edition") == edition() else {}
        except Exception:  # noqa: BLE001 - no file yet, or not readable: everything is worked out
            self.rows = {}
        return self

    def __exit__(self, *exc):
        global _now
        _now = self.before
        if exc[0] is None and self.used.keys() != self.rows.keys():
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(f".{os.getpid()}.tmp")
                tmp.write_bytes(pickle.dumps({"edition": edition(), "rows": self.used}, protocol=5))
                tmp.replace(self.path)
            except OSError:
                pass                                                # a full disk costs time next time, never the result
        return False

    def get(self, f, args, kw):
        try:
            key = fingerprint(f.__module__, f.__qualname__, args, kw)
        except Unknown:
            return f(*args, **kw)
        have = self.used.get(key) or self.rows.get(key)
        if have is not None:
            self.used[key], self.hits = have, self.hits + 1
            return pickle.loads(have)
        self.busy = True                                            # what it calls itself isn't kept a second time
        try:
            out = f(*args, **kw)
        finally:
            self.busy = False
        self.misses += 1
        self.used[key] = pickle.dumps(out, protocol=5)              # as it is now: the caller may change it afterwards
        return out


def kept(f):
    @functools.wraps(f)
    def g(*args, **kw):
        return f(*args, **kw) if _now is None or _now.busy else _now.get(f, args, kw)
    return g
