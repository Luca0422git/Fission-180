# SPDX-License-Identifier: LGPL-2.1-or-later
"""Faces merged after a boolean (fission180/merge_faces.py), in real FreeCAD without a window
(Fission180Tests/unit/test_merge_faces_freecad.py runs it).

  bad     the Tesla Turbine's housing built clean, its inlet round built on the part with the
          tube made longer and cut back (fillet_runout's second way): the cut back leaves the
          housing's face split, and FreeCAD's removeSplitter merges it with a new edge
          0.000035 mm long marked degenerated, which OpenCASCADE's check of booleans calls an
          edge off its face (and the next boolean with the part finds no overlap); run as
          splitter() runs it, and with core patch 81, there is no such edge, but the round's
          own edge lies 0.000077 mm off the tube. refined() keeps neither of these merges, and
          its result passes the check. And removeSplitter changes
          its input: the part it was run on fails the check afterwards (merge_faces.splitter
          runs it on a copy).
  normal  parts where removeSplitter is right (two boxes side by side, two cylinders end to
          end, a plate with a pocket cut and filled again, a sphere and a box): refined() gives
          removeSplitter's very result.
  walls   a thread on a rod and a groove in it: the rod's wall comes in pieces with curves in them, and removeSplitter
          made a wrong wall of them (a part smaller than the bare rod, not valid) in our own FreeCAD, with core patch 29
          and without its cure in patch 81: refined() and splitter() give the part as it is.
  hollow  a closed hollow whose own wall is merged is not filled (removeSplitter does it; core patch 86 cures that).
  creases a "merge" that took away an edge between two different surfaces is not kept.
  cones   pieces of a cone that count the turn round it from different places, which OpenCASCADE's UnifySameDomain never
          came back from (fixtures/least_cones.brep: a made-up drafted boss that a drafted free-form wall runs into):
          SURFACE > Merge, a full round, a round's cut back, a thread's crest and a Draft come back.

Prints "[Fission 180] merge faces OK|BAD <what>" per check, and "... done <n>".
"""

import math
import os
import time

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
    # removeSplitter changes its input: run on the part itself, the part fails the check (not since core patch 81)
    victim = _tesla_round_cut_back()
    _print(_clean(victim), "the cut back part passes OpenCASCADE's check")
    victim.removeSplitter()
    told = "passing" if _clean(victim) else "failing"
    _print(True, "removeSplitter run on the part itself leaves the part %s it" % told)

    split = _tesla_round_cut_back()
    _print(
        _clean(split), "the cut back part passes OpenCASCADE's check (%d faces)" % len(split.Faces)
    )
    plain = split.copy(False).removeSplitter()
    _print(_clean(split), "removeSplitter run on a copy leaves the part as it was")
    sliver = [length for length in _slivers(plain) if length not in _slivers(split)]
    placed = merge_faces.splitter(split)
    walls = merge_faces._walls_in_pieces(split)
    off = merge_faces._off_wall(merge_faces._walls_in_pieces(placed, walls))
    # (our own program merges this part soundly since core patches 81 to 89, plain FreeCAD does not: one or the other, never a
    # fault that only one of the two looks sees)
    faulty = bool(sliver) or bool(merge_faces._off_wall(merge_faces._walls_in_pieces(plain, walls)))
    _print(
        faulty != _clean(plain),
        "removeSplitter makes a sliver edge (%r) or an edge off its face, or a sound part: %s"
        % (sliver, "faulty" if faulty else "sound"),
    )
    _print(not merge_faces._off_wall(merge_faces._walls_in_pieces(split, walls)), "before it, every edge lies on its wall")
    _print(
        bool(off) == faulty and bool(off) != _clean(placed),
        "run as splitter() does, an edge off its wall by more than its tolerance, or a sound part: %r" % off,
    )
    _print(not sliver or not merge_faces._kept(split, plain), "the merge with a sliver is not kept")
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


def _wound(kind):
    """A rod (radius 10, 8 high) with a square of 1 mm wound on it or cut into it, 2.5 turns, its faces not merged."""
    doc = App.newDocument("Wound")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    body.addObject(sketch)
    x = 10.0 if kind == "Additive" else 9.0
    corners = [V(x, 0, 0), V(x + 1, 0, 0), V(x + 1, 1, 0), V(x, 1, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]), False)
    sketch.AttachmentSupport = [o for o in body.Origin.OriginFeatures if o.Name.startswith("XZ")][0]
    sketch.MapMode = "FlatFace"
    doc.recompute()
    rod = doc.addObject("PartDesign::AdditiveCylinder", "Rod")
    rod.Radius, rod.Height = 10, 8
    body.addObject(rod)
    doc.recompute()
    step = doc.addObject("PartDesign::%sHelix" % kind, "Step")
    body.addObject(step)
    step.Profile, step.ReferenceAxis = sketch, (sketch, "V_Axis")
    step.Pitch, step.Turns, step.Height, step.Angle, step.Mode = 2, 2.5, 5, 0, 0
    step.Refine = False
    doc.recompute()
    shape = step.Shape.copy(False)
    App.closeDocument(doc.Name)
    return shape


def case_walls():
    for kind in ("Additive", "Subtractive"):
        apart = _wound(kind)
        _print(apart.isValid(), "%s: the part before its faces are merged" % kind)
        for name, way in (("refined", merge_faces.refined), ("splitter", merge_faces.splitter)):
            one = way(apart)
            _print(
                one.isValid() and abs(one.Volume - apart.Volume) < 1e-3 and abs(one.Area - apart.Area) < 1e-3,
                "%s, %s: valid %s, volume %.4f of %.4f, area %.4f of %.4f"
                % (kind, name, one.isValid(), one.Volume, apart.Volume, one.Area, apart.Area),
            )
            _print(one.Placement.isIdentity() and one.ShapeType == apart.ShapeType, "%s, %s: in its place" % (kind, name))


def _bend(low, high):
    """A quarter of a round bend, inner radius 1, 1 thick, along Z."""
    def arc(r):
        return Part.Arc(V(r, 0, 0), V(r * math.sqrt(0.5), r * math.sqrt(0.5), 0), V(0, r, 0)).toShape()

    ends = (Part.makeLine(V(0, 1, 0), V(0, 2, 0)), Part.makeLine(V(2, 0, 0), V(1, 0, 0)))
    solid = Part.Face(Part.Wire([arc(1), ends[0], arc(2), ends[1]])).extrude(V(0, 0, high - low))
    solid.translate(V(0, 0, low))
    return solid


def case_mitred():
    """A bend of two pieces, mitred at 45 degrees (a sheet metal corner): the edge that removeSplitter makes of two lies a
    hair off the wall, further than the tolerance it is given."""
    wedge = Part.makeBox(20, 20, 20, V(-10, -10, 0))
    wedge.rotate(V(0, 0, 0), V(1, 0, 0), 45)
    wedge.translate(V(0, 0, 0.4))
    split = _bend(0, 1.3).fuse([_bend(1.3, 2.6)], 1e-5).cut(wedge)
    _print(_clean(split) and split.isValid(), "a mitred bend in pieces passes OpenCASCADE's check")
    one = merge_faces.splitter(split)
    off = merge_faces._off_wall(merge_faces._walls_in_pieces(one, merge_faces._walls_in_pieces(split)))
    # (with core patch 81's second part removeSplitter gives such edges the tolerance they need itself: none is off)
    _print(
        max(far for _edge, far in off) < merge_faces.ON if off else one.getTolerance(1) > 1.01 * split.getTolerance(1),
        "merged, edges lie a hair off its walls, or say so themselves (%d; tolerance %.1e of %.1e mm)"
        % (len(off), one.getTolerance(1), split.getTolerance(1)),
    )
    before = split.getTolerance(1)
    merged = merge_faces.refined(split)
    _print(len(merged.Faces) == 6 and merged.isValid(), "refined() makes one bend of it (%d faces)" % len(merged.Faces))
    _print(_clean(merged), "...that passes OpenCASCADE's check: the edges have the tolerance they need")
    _print(merged.getTolerance(1) < merge_faces.ON, "...and no more than that (%.1e mm)" % merged.getTolerance(1))
    _print(abs(merged.Volume - split.Volume) < 1e-6, "...as large as the pieces")
    _print(split.getTolerance(1) == before and _clean(split), "the part it was given is left as it was")
    # the second way gives a broken solid (UnifySameDomain on the bends of a real mitred corner): not kept
    real, asked = (merge_faces._filled, merge_faces._on_wall, merge_faces._unify), []
    try:
        merge_faces._filled = lambda *_shapes: True
        merge_faces._unify = lambda shape: asked.append(1) or Part.Solid(Part.Shell(shape.Faces[1:]))
        _print(not merge_faces._unify(split).isValid(), "a second way that breaks the part")
        left = merge_faces.refined(split)
        _print(left.isValid() and len(left.Faces) == len(split.Faces), "...is not taken: the part stays in pieces")
        # the first way leaves an edge far off its wall: UnifySameDomain hung on such a part for good
        merge_faces._filled, merge_faces._on_wall, asked[:] = real[0], lambda *_shapes: False, []
        left = merge_faces.refined(split)
        _print(not asked and len(left.Faces) == len(split.Faces), "an edge far off its wall: no second way is tried")
    finally:
        merge_faces._filled, merge_faces._on_wall, merge_faces._unify = real


def case_hollow():
    # a cube with a closed hollow in it whose wall comes in pieces: removeSplitter filled it (28000, not valid)
    room = Part.makeBox(5, 10, 10, V(10, 10, 10)).fuse(Part.makeBox(5, 10, 10, V(15, 10, 10)))
    cut = Part.makeBox(30, 30, 30).cut(room)
    for words, part in (("a solid", cut.Solids[0]), ("a cut's own result", cut)):
        for name, how in (("splitter()", merge_faces.splitter), ("refined()", merge_faces.refined)):
            merged = how(part)
            _print(
                abs(merged.Volume - 26000) < 1e-3 and merged.isValid() and len(merged.Faces) == 12,
                "%s keeps the hollow of %s (%.0f, %d faces)" % (name, words, merged.Volume, len(merged.Faces)),
            )
    lone = Part.makeBox(5, 10, 10).fuse(Part.makeBox(5, 10, 10, V(5, 0, 0)))
    pair = Part.Compound([cut.Solids[0], lone.translated(V(50, 0, 0))])
    merged = merge_faces.refined(pair)
    _print(abs(merged.Volume - 27000) < 1e-3 and merged.isValid(), "...and beside another part (%.0f)" % merged.Volume)


def case_creases():
    # an L of two boxes; a "merge" that is a plain box (the inside corner's creases gone)
    ell = Part.makeBox(20, 10, 10).fuse(Part.makeBox(10, 10, 20))
    _print(not merge_faces._kept(ell, Part.makeBox(20, 10, 20)), "a merge that drops creases")
    _print(merge_faces._kept(ell, ell.removeSplitter()), "the L's own merge is kept")
    _print(len(merge_faces.creases(ell.removeSplitter())) == 18, "an L has 18 creases")


def case_cones():
    from fission180 import surfmod, thread, tries_outside

    cone = Part.makeCone(8, 5, 10)
    half = Part.makeBox(20, 40, 20, V(0, -20, -5))
    other = cone.cut(half)
    other.rotate(V(), V(0, 0, 1), 180)  # (the same cone, its other half, counted from the other side)
    one, two = Part.makeCompound([cone.cut(half), cone.common(half)]), Part.makeCompound([cone.cut(half), other])
    said = [merge_faces.cones_apart(shape) for shape in (cone, one, two)]
    _print(said == [None, False, True], "a cone, two halves of it, two that count from two places: %s" % said)
    boss = Part.Shape()
    here = os.path.dirname(os.path.dirname(os.path.abspath(merge_faces.__file__)))
    boss.importBrep(os.path.join(here, "Fission180Tests", "fixtures", "least_cones.brep"))
    _print(len(boss.Faces) == 5 and merge_faces.cones_apart(boss), "and the five pieces of the boss")
    if not tries_outside.there_is():
        _print(False, "no command-line FreeCAD found beside this one")
        return
    kept, tries_outside.RISK_S[0] = tries_outside.RISK_S[0], 1.5
    try:
        try:
            surfmod.merge_faces(boss, ["Face1", "Face2"])
            words = ""
        except surfmod.SurfaceModifyError as exc:
            words = str(exc)
        _print("Merge fewer faces" in words, "Merge of two that hung: says so in words (%s)" % words[:50])
        made = surfmod.merge_faces(boss, ["Face3", "Face4"])[0]
        _print(len(made.Faces) == 4, "Merge of two others: one face (%d)" % len(made.Faces))
        began = time.monotonic()
        made = merge_faces.refined(boss, order=("unify", "splitter"))
        ok = abs(made.Area - boss.Area) < 1e-3 * boss.Area
        _print(ok, "the full round's and the cut back's merge: back after %.1f s" % (time.monotonic() - began))
        try:
            thread._join(boss)
            refused = ""
        except tries_outside.Fatal as exc:
            refused = str(exc)
        _print("join_made" in refused, "a thread's: refused (%s)" % refused[:20])
        asked = tries_outside.STATE["asked"]
        merged = merge_faces._unify(one)
        _print(tries_outside.STATE["asked"] == asked and len(merged.Faces) < len(one.Faces) + 1, "two halves: made here at once")
    finally:
        tries_outside.RISK_S[0] = kept
        tries_outside.close()


def main():
    for case in (case_cones, case_bad, case_normal, case_walls, case_mitred, case_hollow, case_creases):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
    print("[Fission 180] merge faces done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
