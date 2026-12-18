# SPDX-License-Identifier: LGPL-2.1-or-later
"""Faces merged after a boolean (fission180/merge_faces.py), in real FreeCAD without a window
(Fission180Tests/unit/test_merge_faces_freecad.py runs it).

  bad     the Tesla Turbine's housing built clean, its inlet round built on the part with the
          tube made longer and cut back (fillet_runout's second way): the cut back leaves the
          housing's face split, and FreeCAD's removeSplitter merges it with a new edge
          0.000035 mm long marked degenerated, which OpenCASCADE's check of booleans calls an
          edge off its face (and the next boolean with the part finds no overlap). refined()
          does not keep that merge, and its result passes the check. And removeSplitter changes
          its input: the part it was run on fails the check afterwards (merge_faces.splitter
          runs it on a copy).
  normal  parts where removeSplitter is right (two boxes side by side, two cylinders end to
          end, a plate with a pocket cut and filled again, a sphere and a box): refined() gives
          removeSplitter's very result.
  creases a "merge" that took away an edge between two different surfaces is not kept.

Prints "[Fission 180] merge faces OK|BAD <what>" per check, and "... done <n>".
"""

import FreeCAD as App
import Part

from fission180 import blend, fillet_robust, fillet_sets, merge_faces

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("[Fission 180] merge faces %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _clean(shape):
    try:
        shape.check(True)
        return True
    except Exception:
        return False


def _slivers(shape):
    out = []
    for edge in shape.Edges:
        try:
            if edge.Length < merge_faces.MICRO:
                out.append(edge.Length)
        except Exception:
            out.append(-1.0)
    return out


def _tesla_round_cut_back():
    """The clean housing's inlet round (0.25 in) on the part with the tube made longer, cut
    back to the end face's plane, before any merge (fillet_runout._by_longer's steps)."""
    from Fission180Tests.headless import fillet_runout_check as c
    from fission180 import fillet_runout as fr

    shape = c._clean(0.0)
    index = int(c._junction(shape)[4:])
    size = c.BOOK
    tube, _end, normal, point = fr._ends_of(shape, [(index, size, size)])[0]
    reach = shape.BoundBox.DiagonalLength + 10 * size + 10
    longer, on_plane, out = fr._longer(tube, normal, point, reach)
    wider = shape.fuse(longer).Solids[0]
    carried = fillet_robust._carry_item(shape, (index, size, size), wider, 1e-5)
    keys = sorted(str(fr._key(f)) for f in blend.faces_of(shape, shape.Edges[index - 1]))
    chain = fr._goes_on(wider, [carried[0]], keys)
    built = fillet_sets.kernel_once("fillet", wider, [(i, size, size) for i in chain])
    radius = tube.Surface.Radius + 2 * size + 1
    near = fr._near_tube(tube, on_plane, out, normal, point, radius, reach)
    return built.cut(near).fuse(shape.common(near)).Solids[0]


def case_bad():
    # removeSplitter changes its input: run on the part itself, the part fails the check
    victim = _tesla_round_cut_back()
    _print(_clean(victim), "the cut back part passes OpenCASCADE's check")
    victim.removeSplitter()
    _print(not _clean(victim), "removeSplitter run on the part itself leaves the part failing it")

    split = _tesla_round_cut_back()
    _print(
        _clean(split), "the cut back part passes OpenCASCADE's check (%d faces)" % len(split.Faces)
    )
    plain = merge_faces.splitter(split)
    _print(_clean(split), "removeSplitter run on a copy leaves the part as it was")
    sliver = [length for length in _slivers(plain) if length not in _slivers(split)]
    _print(
        bool(sliver) and not _clean(plain),
        "removeSplitter makes a sliver edge (%r) and an edge off its face" % sliver,
    )
    _print(not merge_faces._kept(split, plain), "that merge is not kept")
    merged = merge_faces.refined(split)
    _print(merged is not plain, "refined() does not give removeSplitter's result")
    _print(_clean(split), "refined() leaves the part it was given as it was")
    _print(
        len(merged.Faces) < len(split.Faces),
        "it merges the split faces by UnifySameDomain (%d faces, %d before; %r)"
        % (len(merged.Faces), len(split.Faces), merge_faces._COUNTS),
    )
    _print(_clean(merged), "refined()'s result passes OpenCASCADE's check")
    _print(not _slivers(merged), "and has no sliver edge (%r)" % _slivers(merged))
    _print(
        merged.isValid() and len(merged.Solids) == 1,
        "one valid solid (%d faces)" % len(merged.Faces),
    )
    probe = Part.makeBox(5, 5, 5, V(-2.5, -2.5, 110.0))
    common = merged.common(probe)
    _print(
        not common.isNull() and common.Volume > 1.0,
        "a boolean with it finds the part (%.1f mm3 in common)" % common.Volume,
    )


def _normal_parts():
    a = Part.makeBox(10, 10, 10).fuse(Part.makeBox(10, 10, 10, V(10, 0, 0)))
    b = Part.makeCylinder(5, 10).fuse(Part.makeCylinder(5, 10, V(0, 0, 10)))
    plate = Part.makeBox(60, 40, 8)
    pocket = Part.makeBox(20, 10, 4, V(10, 10, 4))
    c = plate.cut(pocket).fuse(pocket)
    d = Part.makeSphere(6, V(0, 0, 10)).fuse(Part.makeBox(20, 20, 10, V(-10, -10, 0)))
    e = (
        Part.makeBox(30, 30, 5)
        .cut(Part.makeCylinder(4, 5, V(15, 15, 0)))
        .fuse(Part.makeCylinder(4, 5, V(15, 15, 0)))
    )
    return [
        ("two boxes", a),
        ("two cylinders", b),
        ("a pocket filled", c),
        ("a sphere on a box", d),
    ] + [("a hole filled", e)]


def case_normal():
    for what, shape in _normal_parts():
        plain = shape.removeSplitter()
        merged = merge_faces.refined(shape)
        _print(
            len(merged.Faces) == len(plain.Faces)
            and len(merged.Edges) == len(plain.Edges)
            and abs(merged.Volume - plain.Volume) < 1e-9,
            "%s: removeSplitter's merge kept (%d faces -> %d)"
            % (what, len(shape.Faces), len(merged.Faces)),
        )


def case_creases():
    # an L of two boxes; a "merge" that is a plain box (the inside corner's creases gone)
    ell = Part.makeBox(20, 10, 10).fuse(Part.makeBox(10, 10, 20))
    _print(not merge_faces._kept(ell, Part.makeBox(20, 10, 20)), "a merge that drops creases")
    _print(merge_faces._kept(ell, ell.removeSplitter()), "the L's own merge is kept")
    _print(len(merge_faces.creases(ell.removeSplitter())) == 18, "an L has 18 creases")


def main():
    for case in (case_bad, case_normal, case_creases):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
    print("[Fission 180] merge faces done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
