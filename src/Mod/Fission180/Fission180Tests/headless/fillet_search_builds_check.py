# SPDX-License-Identifier: LGPL-2.1-or-later
"""How many OpenCASCADE builds the Fillet dialog's previews and its searches for the largest
size that fits take, counted (not timed: the same on any computer), on the part where they are
slowest: the Tesla Turbine's housing, the round where its inlet tube leaves it
(replay_13_tesla_turbine's fillet_size). Run in real FreeCAD without a window
(Fission180Tests/unit/test_fillet_search_builds_freecad.py runs it).

The part is Fission180Tests/fixtures/tesla_housing_inlet.brep: the housing as the replay leaves
it just before its fillet (its last step, the bore cut again), written with exportBrep. It is
not clean (an earlier boolean left edges off their faces), and OpenCASCADE's one run builds the
junction round only at 0.1585 to 0.2, 1.13 to 2.68, 10 and 12 mm of the sizes tried (the edge
ends on the tube's end face, which the round runs past); a refused size takes it up to 5
seconds. Since 0.1.0-beta.4.5.x Fission 180 builds the other sizes too (fission180/
fillet_runout.py: the book's 0.25 in was refused, and its search for a limit took 13 builds and
27 s). The dialog's steps, as the replay takes them (the default 1 mm on the click, then 0.25 in
typed), with the dialog's own check of a size (blend.check_build, as fillet_ui.check_blend calls
it for FreeCAD's own Fillet) and its Limiter, and a size too big typed:

  A  the default 1 mm builds: the kernel's one run (refused) and the route's one run, nothing
     more; its preview then builds nothing (built a moment ago).
  B  0.25 in typed builds the same way, and is not held anywhere.
  C  20 mm typed (more than the tube's radius, 13.8 mm, allows) is refused in one build; the
     search for the largest size that fits finds one between 12 and 13.8 mm, asking the
     kernel about each size on the part once, in at most SEARCH_MOST builds in all (the
     route's own runs counted); its preview builds nothing more;
     20 mm is held there.

Prints "[Fission 180] fillet search builds OK|BAD <what>" per check, and "... done <n>".
"""

import os

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from fission180 import blend, fillet_robust, fillet_sets, value_limits

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixtures", "tesla_housing_inlet.brep")
IN = 25.4
R_OUT, ROD = 9 * 1.02 / 2.0, 1.09 / 2.0  # inches: the housing's outside, the inlet tube
SEARCH_MOST = 26  # builds: 19 to 20 measured (the route's own runs: one or two a size)
BUILD_S = 0.25  # seconds the search's clock moves for each build it makes (_search_clock)
_checks = {"n": 0}
_COUNT = {"builds": [], "sizes": [], "all": 0}


def _search_clock():
    """The Limiter's clock here: BUILD_S a build the check has counted, not the computer's
    time. Its 30 s guard (value_limits.BUDGET) is for a part on which one build takes
    seconds; on a busy computer the real clock ran it out on this part (refused sizes take up
    to 5 s here) and the search answered another limit (2026-12-18, 0.1585 for 12.x)."""
    return BUILD_S * _COUNT["all"]


def _print(ok, what):
    _checks["n"] += 1
    print("[Fission 180] fillet search builds %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _counting():
    """Count every OpenCASCADE fillet build: the routes' one run (fillet_sets.kernel_once) and
    blend.trial's own (blend._build). Returns a function that puts the originals back."""
    once, build = fillet_sets.kernel_once, blend._build

    def counted_once(kind, shape, items, tag=None):
        _COUNT["builds"].append(("once", round(max(max(a, b) for _i, a, b in items), 6)))
        _COUNT["all"] += 1
        return once(kind, shape, items, tag)

    def counted_build(kind, shape, edges, options):
        _COUNT["builds"].append(("build", round(float(options.get("radius", 0.0)), 6)))
        _COUNT["all"] += 1
        return build(kind, shape, edges, options)

    fillet_sets.kernel_once = counted_once
    blend._build = counted_build

    def restore():
        fillet_sets.kernel_once = once
        blend._build = build

    return restore


def _junction(shape):
    """The edge where the inlet tube's outside meets the housing's outside (the longest)."""
    found = []
    for i, edge in enumerate(shape.Edges, start=1):
        faces = list(shape.ancestorsOfType(edge, Part.Face))
        if sorted(type(f.Surface).__name__ for f in faces) != ["Cylinder", "Cylinder"]:
            continue
        radii = sorted(round(f.Surface.Radius / IN, 3) for f in faces)
        if radii == [round(ROD, 3), round(R_OUT, 3)]:
            found.append((edge.Length, i))
    return "Edge%d" % max(found)[1] if found else None


def _measured(what, run):
    """run() with the builds it makes counted: (its answer, [(route, size)], seconds)."""
    _COUNT["builds"] = []
    start = work_clock.start()
    out = run()
    took = work_clock.since(start)
    builds = list(_COUNT["builds"])
    print(
        "[Fission 180] fillet search builds: %s -> %r, %d builds in %.1f s %s"
        % (what, out, len(builds), took, builds),
        flush=True,
    )
    return out, builds


def case_tesla_inlet():
    shape = Part.Shape()
    shape.importBrep(FIXTURE)
    if not _print(shape.isValid() and len(shape.Faces) == 11, "the housing fixture loads"):
        return
    name = _junction(shape)
    if not _print(name is not None, "the inlet's junction edge is found (%s)" % name):
        return
    info = blend.ShapeInfo(shape)

    def works(value):
        blend.check_build("fillet", info, [name], {"radius": value})
        return True

    def trial(value):
        try:
            works(value)
            return True
        except blend.BlendError:
            return False

    # the dialog's Limiter (fillet_ui.BlendPanel)
    limits = value_limits.Limiter()
    limits.search_clock = _search_clock  # (a clock the check drives: the same on any computer)
    limits.build_typed_past = True
    limits.gap_refusals = value_limits.GAP_REFUSALS
    key = value_limits.make_key("tesla inlet", name)
    fillet_robust.reset()

    # A: the default 1 mm builds; its preview again builds nothing
    built, builds = _measured("1 mm", lambda: trial(1.0))
    _print(built, "the default 1 mm builds (%s)" % fillet_robust.used())
    _print(len(builds) <= 2, "in at most 2 builds: the kernel's and the route's (%d)" % len(builds))
    built, builds = _measured("1 mm again", lambda: trial(1.0))
    _print(built and not builds, "its preview builds nothing more (%d)" % len(builds))

    # B: 0.25 in typed
    typed = 0.25 * IN
    _print(limits.clamp(key, typed, typed=True) == typed, "0.25 in typed is not held")
    built, builds = _measured("0.25 in", lambda: trial(typed))
    _print(built, "0.25 in builds (%s)" % fillet_robust.used())
    _print(len(builds) <= 2, "in at most 2 builds (%d)" % len(builds))

    # C: 20 mm typed: refused, searched
    big = 20.0
    built, builds = _measured("20 mm", lambda: trial(big))
    _print(not built and len(builds) <= 1, "20 mm is refused in one build (%d)" % len(builds))
    limit, builds = _measured("search 20 mm", lambda: limits.find(key, works, big, 0.1))
    _print(
        limit is not None and 12.0 < limit < ROD * IN,
        "its limit is between 12 mm and the tube's radius (%r)" % limit,
    )
    own = [b for b in builds if b[0] == "build"]  # (the kernel on the part itself)
    _print(
        len(own) == len(set(own)),
        "the part itself is asked each size once (%d sizes, %d distinct)"
        % (len(own), len(set(own))),
    )
    _print(
        len(builds) <= SEARCH_MOST,
        "its search builds at most %d times (%d)" % (SEARCH_MOST, len(builds)),
    )
    if limit is None:
        return
    built, builds = _measured("the limit", lambda: trial(limit))
    _print(built and not builds, "the limit's preview builds nothing more (%d)" % len(builds))
    limits.limited(key, big, limit, True)
    _print(
        limits.clamp(key, big, typed=True) == limit, "20 mm is held there now (%r)" % limits.note
    )


def main():
    restore = _counting()
    try:
        case_tesla_inlet()
    except Exception as exc:  # a case that breaks is a failed check, not a crash
        import traceback

        traceback.print_exc()
        _print(False, "case_tesla_inlet raised %r" % exc)
    finally:
        restore()
    print("[Fission 180] fillet search builds done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
