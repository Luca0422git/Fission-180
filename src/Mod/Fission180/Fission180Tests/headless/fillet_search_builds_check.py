# SPDX-License-Identifier: LGPL-2.1-or-later
"""How many OpenCASCADE builds the Fillet dialog's previews and its searches for the largest
size that fits take, counted (not timed: the same on any computer), on the part where they are
slowest: the Tesla Turbine's housing, the round where its inlet tube leaves it
(replay_13_tesla_turbine's fillet_size). Run in real FreeCAD without a window
(Fission180Tests/unit/test_fillet_search_builds_freecad.py runs it).

The part is Fission180Tests/fixtures/tesla_housing_inlet.brep: the housing as the replay leaves
it just before its fillet (its last step, the bore cut again), written with exportBrep. It is
not clean (an earlier boolean left edges off their faces), and OpenCASCADE builds the junction
round only at 0.1585 to 0.2 and 1.13 to 2.68 mm of the sizes tried; a refused size takes it 1.5
to 5 seconds. The dialog's steps, as the replay takes them (the default 1 mm on the click, then
0.25 in typed), with the dialog's own check of a size (blend.check_build, as
fillet_ui.check_blend calls it for FreeCAD's own Fillet) and its Limiter:

  A  the default 1 mm is refused; its search finds 0.2 mm, each size it tries built once
     (fillet_robust.first() built a size that fits and the trial built it again: 11 builds for
     8 sizes before); the preview of 0.2 mm then builds nothing (built a moment ago).
  B  0.25 in typed: past the 1 mm whose refusal found that limit, so built, not held at 0.2 mm
     (value_limits.build_typed_past, the false-limits fix); refused, the gap is searched: at
     most GAP_REFUSALS refused builds (before: 13 builds, nine refused, 27 s, CI's 30 s wait ran
     out); the limit found is larger than 0.2 mm, builds, and is said as "about".
  C  a size between that limit and the nearest refused one is built when typed (not held).

Prints "[Fission 180] fillet search builds OK|BAD <what>" per check, and "... done <n>".
"""

import os
import time

import FreeCAD as App
import Part

from fission180 import blend, fillet_robust, fillet_sets, value_limits

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixtures", "tesla_housing_inlet.brep")
IN = 25.4
R_OUT, ROD = 9 * 1.02 / 2.0, 1.09 / 2.0  # inches: the housing's outside, the inlet tube
_checks = {"n": 0}
_COUNT = {"builds": [], "sizes": []}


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
        return once(kind, shape, items, tag)

    def counted_build(kind, shape, edges, options):
        _COUNT["builds"].append(("build", round(float(options.get("radius", 0.0)), 6)))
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
    start = time.time()
    out = run()
    took = time.time() - start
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
    limits.build_typed_past = True
    limits.gap_refusals = value_limits.GAP_REFUSALS
    key = value_limits.make_key("tesla inlet", name)
    fillet_robust.reset()

    # A: the default 1 mm, refused; its search; the preview of what it found
    built, builds = _measured("1 mm", lambda: trial(1.0))
    _print(not built, "the default 1 mm is refused")
    _print(len(builds) <= 3, "its preview builds at most 3 times (%d)" % len(builds))
    limit, builds = _measured("search 1 mm", lambda: limits.find(key, works, 1.0, 0.1))
    _print(limit is not None and abs(limit - 0.2) < 1e-9, "its limit is 0.2 mm (%r)" % limit)
    sizes = [size for _route, size in builds]
    _print(
        len(sizes) == len(set(sizes)),
        "each size its search tries is built once (%d builds, %d sizes)"
        % (len(sizes), len(set(sizes))),
    )
    _print(len(builds) <= 9, "its search builds at most 9 times (%d)" % len(builds))
    built, builds = _measured("0.2 mm", lambda: trial(0.2))
    _print(built and not builds, "the preview of 0.2 mm builds nothing (%d)" % len(builds))

    # B: 0.25 in typed
    typed = 0.25 * IN
    held = limits.clamp(key, typed, typed=True)
    _print(held == typed, "0.25 in typed past the refused 1 mm is built, not held (%r)" % held)
    built, builds = _measured("0.25 in", lambda: trial(typed))
    _print(not built and len(builds) == 1, "0.25 in is refused in one build (%d)" % len(builds))
    total = len(builds)
    gap, builds = _measured(
        "search 0.25 in", lambda: limits.find(key, works, typed, 0.1, good_known=False)
    )
    refused = sorted(size for _route, size in builds if not (1.13 - 1e-9 <= size <= 2.68 + 1e-9))
    _print(
        len(refused) <= value_limits.GAP_REFUSALS,
        "its search of the gap stops at %d refused builds (%d: %r)"
        % (value_limits.GAP_REFUSALS, len(refused), refused),
    )
    _print(
        len(builds) <= value_limits.GAP_REFUSALS + 3,
        "its search of the gap builds at most %d times (%d; 13 before)"
        % (value_limits.GAP_REFUSALS + 3, len(builds)),
    )
    _print(
        gap is not None and 0.2 < gap < typed, "a larger size than 0.2 mm fits there (%r)" % gap
    )
    total += len(builds)
    built, builds = _measured("the limit", lambda: trial(gap))
    _print(built and not builds, "its preview builds nothing more (%d)" % len(builds))
    total += len(builds)
    _print(total <= value_limits.GAP_REFUSALS + 4, "0.25 in costs %d builds in all" % total)
    limits.limited(key, typed, gap, True)
    _print("about" in limits.note, "the note does not call it exact (%r)" % limits.note)
    _print(limits.clamp(key, typed, typed=True) == gap, "0.25 in is held there now")

    # C: a size between the limit and the nearest refused one is still built when typed
    wall = limits.cache.get(key, value_limits.slot_of("hi", typed))[2]
    if refused:
        _print(abs(wall - refused[0]) < 1e-9, "the wall is the nearest refusal (%r)" % wall)
        between = round((gap + wall) / 2.0, 2)
        if between > gap:
            _print(
                limits.clamp(key, between, typed=True) == between,
                "%g mm (between them) typed is built" % between,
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
