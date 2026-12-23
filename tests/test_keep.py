"""Work once, use again (engine/keep.py) and on all cores (engine/spread.py): the numbers must be those of the plain calculation."""
import os
import pickle

import numpy as np
import pandas as pd
import pytest

from engine import keep as K
from engine.equations import timeseries as TS
from engine.equations import volatility as VOL
from engine.spread import spread

calls = []


@K.kept
def slow(x, k=1.0, extra=None):
    calls.append(k)
    return {"sum": float(np.sum(x)) * k, "list": [1, 2], "arr": np.asarray(x) * k}


def test_a_result_is_used_again_only_for_exactly_the_same_input(tmp_path):
    x = pd.Series([1.0, 2.0, np.nan], index=pd.date_range("2026-12-21", periods=3))
    calls.clear()
    a = slow(x)                                                    # no store open: it just runs
    with K.Kept("US:BRK/B", tmp_path) as s:
        b = slow(x)
        b["list"].append(3)                                        # the caller may change what it got
        c = slow(x)
        assert (s.hits, s.misses) == (1, 1) and c["list"] == [1, 2] and c["sum"] == a["sum"] == 3.0
    assert [f.name for f in tmp_path.iterdir()] == ["US_BRK_B.pkl"] and calls == [1.0, 1.0]
    with K.Kept("US:BRK/B", tmp_path) as s:                        # the next run
        assert slow(x)["list"] == [1, 2] and s.hits == 1
        for other in (x.shift(1, freq="D"), x + 1e-16 * np.array([4, 0, 0]), x.iloc[:2], x.astype("float32")):      # one day, one last digit, one value less, another precision
            slow(other)
        slow(x, 2.0)
        slow(x, extra={"vix": x.to_numpy()})
        assert s.hits == 1 and s.misses == 6
    with K.Kept("US:BRK/B", tmp_path) as s:                        # what wasn't used in the last run is gone only after a run without it
        slow(x, 2.0)
    with K.Kept("US:BRK/B", tmp_path) as s:
        slow(x)
        assert (s.hits, s.misses) == (0, 1)


def test_new_code_or_packages_a_broken_file_and_unknown_arguments_mean_working_it_out(tmp_path, monkeypatch):
    x = np.arange(4.0)
    with K.Kept("A", tmp_path):
        slow(x)
    monkeypatch.setattr(K, "edition", lambda: "another version")
    with K.Kept("A", tmp_path) as s:
        slow(x)
        assert s.misses == 1
    (tmp_path / "A.pkl").write_bytes(b"cut off")
    with K.Kept("A", tmp_path) as s:
        slow(x)
        slow(x, extra=object())                                    # no fingerprint: it runs and isn't kept
        assert (s.hits, s.misses) == (0, 1)
    with pytest.raises(ZeroDivisionError):
        with K.Kept("A", tmp_path):
            slow(x)
            1 / 0
    with K.Kept("A", tmp_path) as s:                               # the store survives an error
        assert slow(x)["sum"] == 6.0 and s.hits == 1


def test_the_real_models_give_the_same_numbers_from_the_store(tmp_path):
    rng = np.random.default_rng(4)
    r = pd.Series(rng.standard_t(6, 900) * .012, index=pd.bdate_range("2023-01-02", periods=900))
    m = pd.Series(rng.normal(0, .01, 900), index=r.index)
    plain = VOL.fit_garch(r.values, "gjr", "t"), TS.kalman_beta(r, m), VOL.har_forecast((r ** 2).to_numpy())
    for _ in range(2):
        with K.Kept("X", tmp_path) as s:
            got = VOL.fit_garch(r.values, "gjr", "t"), TS.kalman_beta(r, m), VOL.har_forecast((r ** 2).to_numpy())
        for a, b in zip(plain, got):
            assert a.keys() == b.keys()
            for k in a:
                assert type(a[k]) is type(b[k]) and pickle.dumps(a[k]) == pickle.dumps(b[k]), k
    assert s.hits == 3 and s.misses == 0


def test_all_cores_keep_the_order_and_inherit_the_items():
    big = {"table": np.arange(1000.0)}
    f = lambda i: (i, os.getpid(), float(big["table"][i]))          # noqa: E731 - a function that can't be copied to another process
    out = spread(f, list(range(60)), 3)
    assert [(a, c) for a, _, c in out] == [(i, float(i)) for i in range(60)] and os.getpid() not in {b for _, b, _ in out}
    assert spread(f, [5], 3)[0][:2] == (5, os.getpid())             # one item: no other process needed
    with pytest.raises(ValueError):
        spread(lambda i: int("x"), [1, 2, 3], 2)
