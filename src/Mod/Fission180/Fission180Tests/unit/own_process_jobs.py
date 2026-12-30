# SPDX-License-Identifier: LGPL-2.1-or-later
"""What test_own_process.py has done in another program."""

import os
import time


class Told(ValueError):
    """An exception with a sentence for the person."""


class Odd(Exception):
    """One that cannot be pickled back: it wants two arguments."""

    def __init__(self, one, two):
        super().__init__("%s and %s" % (one, two))


def sums(count, scale=1.0, progress=None):
    """Numbers whose last digits depend on every step."""
    import numpy as np

    x = np.linspace(0.1, 1.0, count)
    for _ in range(50):
        x = np.sin(x) * scale + 1.0 / 3.0
    return {"x": x, "sum": float(x.sum()), "pid": os.getpid()}


def threads(progress=None):
    return os.environ.get("OPENBLAS_NUM_THREADS")


def slow(seconds, progress=None):
    import numpy as np

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        progress(0.5, "Half way", np.arange(4.0))
        time.sleep(0.02)
    return "done"


def silent(where, progress=None):
    """Never says anything; leaves its number where the test finds it."""
    with open(where, "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    time.sleep(60)


def fail(how, progress=None):
    if how == "told":
        raise Told("Give the chip a power.")
    if how == "odd":
        raise Odd("this", "that")
    if how == "memory":
        raise MemoryError()
    os._exit(9)  # (as the system ends a program that takes too much memory)


def start_silent(where):
    """(run by the test in a program of its own, which it then kills)"""
    from fission180 import own_process

    import sys

    own_process.COMMAND[0] = sys.executable
    own_process.run(silent, where)


def open_files(progress=None):
    """The files this program holds open (Linux)."""
    folder = "/proc/self/fd"
    return [os.readlink(os.path.join(folder, n)) for n in os.listdir(folder) if os.path.exists(os.path.join(folder, n))]
