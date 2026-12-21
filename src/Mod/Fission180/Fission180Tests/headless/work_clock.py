# SPDX-License-Identifier: LGPL-2.1-or-later
"""A clock for the checks with a time limit: how long the work itself took. Other tests running
beside it make the wall clock run on (Press Pull's 2 s limit read 2.06 s that way, 2026-12-21);
the processor time of this process does not grow with them. The smaller of the two counts, for
work that OpenCASCADE spreads over several cores adds up more processor time than it takes.

    start = work_clock.start()
    ...
    took = work_clock.since(start)  # seconds
"""

import time


def start():
    return time.perf_counter(), time.process_time()


def since(began):
    return min(time.perf_counter() - began[0], time.process_time() - began[1])
