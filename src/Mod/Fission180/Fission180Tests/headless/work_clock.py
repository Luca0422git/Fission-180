# SPDX-License-Identifier: LGPL-2.1-or-later
"""A clock for the checks with a time limit: how long the work itself took. Other tests running
beside it make the wall clock run on (Press Pull's 2 s limit read 2.06 s that way, 2026-12-21);
the processor time of this process does not grow with them. The smaller of the two counts, for
work that OpenCASCADE spreads over several cores adds up more processor time than it takes.

    start = work_clock.start()
    ...
    took = work_clock.since(start)  # seconds

A busy machine slows the processor itself too (programs share its cores and caches: the same
work read 0.65 to 0.98 s). best() does work that was over its limit again: slow code is slow
every time.
"""

import time


def start():
    return time.perf_counter(), time.process_time()


def since(began):
    return min(time.perf_counter() - began[0], time.process_time() - began[1])


def processor(work):
    """(what work() gave, the processor seconds it took on all cores together): for a check that
    compares two ways of doing the same. since() gives the wall clock's time for a way that spreads
    over the cores and the processor's for one that cannot, so what it says of the two depends on
    how many cores are free (an M10 thread's two builds: 4.4 s to 1.7 s with eight free cores,
    3.1 s to 1.9 s on a busy machine, 2026-12-29)."""
    began = time.process_time()
    result = work()
    return result, time.process_time() - began


def best(work, limit, again=None, tries=3):
    """(what work() gave first, its seconds): over `limit` it is done again, up to `tries` times
    in all, and the quickest counts. again(): puts things back as they were before the first
    time (what the code remembers), not timed."""
    began = start()
    result = work()
    took = since(began)
    for _i in range(tries - 1):
        if limit is None or took < limit:
            break
        if again is not None:
            again()
        began = start()
        work()
        took = min(took, since(began))
    return result, took
