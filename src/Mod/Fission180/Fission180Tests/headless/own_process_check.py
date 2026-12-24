# SPDX-License-Identifier: LGPL-2.1-or-later
"""own_process.py in real FreeCAD without a window: the air solver in a command-line FreeCAD of its own gives the numbers it
gives here, to the last digit; Cancel ends it. Run by unit/test_own_process_freecad.py. Prints "own process OK|BAD <what>",
last "own process done <n> checks, <m> bad"."""

import time

import numpy as np

from fission180 import air_grid_core as ag
from fission180 import air_heat_core, own_process

CHECKS = []


def check(ok, what):
    CHECKS.append(bool(ok))
    print("own process %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _case():
    chip = ag.Solid("Chip", boxes=[((20, 20, 10), (40, 40, 14))], conductivity=20.0, power=1.0, emissivity=0.9)
    fan = ag.Fan("Fan", (0, 20, 5), (0, 40, 25), flow=0.001)
    vent = ag.Vent("Vent", (60, 15, 5), (60, 45, 25), free=0.6)
    return ag.Case((0, 0, 0), (60, 60, 30), [chip], [fan], [vent])


def _same(a, b):
    return all(np.asarray(getattr(a, k)).tobytes() == np.asarray(getattr(b, k)).tobytes()
               for k in ("temperature", "velocity", "pressure", "turbulence", "solid"))


def main():
    try:
        options = ag.Options(cells=4000)
        said = []
        begun = time.monotonic()
        there = own_process.run(air_heat_core.solve, _case(), options, progress=lambda *a: said.append(a), stopped=ag.Stopped)
        outside = time.monotonic() - begun
        check(own_process.STATE["runs"] == 1 and own_process.STATE["here"] == 0, "it ran in a program of its own")
        begun = time.monotonic()
        here = air_heat_core.solve(_case(), options)
        inside = time.monotonic() - begun
        check(_same(there, here), "the same numbers to the last digit (%.1f s there, %.1f s here)" % (outside, inside))
        check([s.highest for s in there.solids] == [s.highest for s in here.solids] and there.words == here.words, "and the same words")
        check(any(len(a) > 1 and a[1] for a in said), "it said how far it was, %d times" % len(said))
        begun = time.monotonic()
        try:
            own_process.run(air_heat_core.solve, _case(), ag.Options(cells=60000), stopped=ag.Stopped,
                            progress=lambda *a: time.monotonic() - begun < 3.0)
            check(False, "Cancel ends it")
        except ag.Stopped:
            check(time.monotonic() - begun < 6.0 and not own_process._RUNNING, "Cancel ends it")
        try:
            own_process.run(air_heat_core.solve, ag.Case((0, 0, 0), (0, 0, 0)), options)
            check(False, "a case that cannot be solved says why")
        except ag.BadCase as exc:
            check(str(exc), "a case that cannot be solved says why: %s" % exc)
    except Exception:
        import traceback

        check(False, traceback.format_exc())
    print("own process done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
