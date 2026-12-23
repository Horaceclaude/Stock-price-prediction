"""The same work for many items on all processor cores. The worker processes inherit the items (fork) and are told only which one is
next, so nothing big is copied to them; the results come back in the order of the items."""
from __future__ import annotations

import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor

_job = None


def _alone():
    """One thread of the maths libraries per worker: several workers with several threads each only get in each other's way (measured
    on 4 cores: 2.5 times slower)."""
    from threadpoolctl import threadpool_limits
    threadpool_limits(1)


def _one(i: int):
    return _job[0](_job[1][i])


def spread(f, items: list, workers: int) -> list:
    global _job
    if workers <= 1 or len(items) < 2 or "fork" not in mp.get_all_start_methods():
        return [f(x) for x in items]
    _job = (f, items)
    try:
        with ProcessPoolExecutor(max_workers=min(workers, len(items)), mp_context=mp.get_context("fork"), initializer=_alone) as ex:
            return list(ex.map(_one, range(len(items)), chunksize=max(1, min(8, len(items) // (workers * 8)))))
    finally:
        _job = None
