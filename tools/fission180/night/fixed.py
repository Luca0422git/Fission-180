# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every random part that once came out wrong or was refused, and was put right (README.md): they stay right.

fixed.jsonl has one a line: {"why": what it was, "steps": ..., "edits": ...}. Run by fc.sh, and by the tests
(Fission180Tests/unit/test_random_parts_freecad.py). FIXED_ONLY: a word of the ones to play. FIXED_SHARE: "1/3" plays every third one, from the
first on (they take minutes, one after the other). FIXED_CLOCK: 2 plays them with a clock that is 2
seconds further on every time the repair of a cut looks at it: one came out right here and wrong on a busier computer, where its time was up
(2027-01-01)."""

import itertools
import json
import os
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))


class _Clock:
    """In the place of the time module: `step` seconds further on at every look."""

    def __init__(self, step):
        self.looks, self.step = itertools.count(), step

    def perf_counter(self):
        return next(self.looks) * self.step


def main():
    sys.path.insert(0, HERE)
    import one

    step = float(os.environ.get("FIXED_CLOCK", "0"))
    if step:
        from fission180 import cut_guard

        cut_guard.time = _Clock(step)

    share, shares = map(int, os.environ.get("FIXED_SHARE", "1/1").split("/"))
    played = 0
    with open(os.path.join(HERE, "fixed.jsonl"), encoding="utf-8") as file, tempfile.TemporaryDirectory() as folder:
        for number, line in enumerate(file, 1):
            recipe = dict(json.loads(line), seed=0, number=number)
            if os.environ.get("FIXED_ONLY", "") not in recipe["why"] or number % shares != share % shares:
                continue
            try:
                found = one.play(recipe, folder)
            except Exception:
                found = traceback.format_exc()
            played += 1
            print("\nfixed %s %d %s%s" % ("BAD" if found else "ok", number, recipe["why"], ": %s" % (found,) if found else ""),
                  flush=True)
    print("\nfixed done %d" % played, flush=True)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
