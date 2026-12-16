# SPDX-License-Identifier: LGPL-2.1-or-later
"""A fillet / chamfer result that leaves the room a blend of its edges has is refused
(fission180/fillet_robust.strays, asked by sound() and blend.trial), in real FreeCAD without a
window (Fission180Tests/unit/test_blend_outside_freecad.py runs it).

The independent check of 2026-12-16 (also on develop 0f927c4700): a plate 100 x 100 x 5, the
AI's fillet_sets on its front top edge, Radius Type Variable, start 10, end 1: built and
reported valid, and the dialog's search for the largest size that fits offered 10.00 (it
bisects on "the build succeeds"); the constant 6 mm round there is refused (5.00). The
check read FreeCAD's quick bounding box, which went down to z = -5.236: that box encloses the
B-spline round's control points, not the solid (its exact box stays inside the plate). What
is wrong with the solid: the round runs off the 5 mm front face and cuts 33 mm2 out of the
plate's bottom face, which touches no picked edge.

Checks (each "blend outside OK|BAD <what>", then "blend outside done <n>"):
  * the plate: Variable start 10 / 5.5 / 5.01 refused, 5 / 4.9 / 4 built, nothing added, the
    bottom whole, the exact box inside the plate; the kernel's own one run at 10 still cuts
    the bottom (so this case keeps testing the rule);
  * the largest size that fits (value_limits.search over fillet_sets.compute, as the dialog
    and the AI search): Variable start 5.00 (was 10 / 9.99); a radius point in the middle
    4.99, Chord Length 7.07 and Constant 5.00, as before;
  * the AI tool: start 10 refused with "Largest start radius that fits here: 5.00 mm", start 5
    built;
  * results the rule must keep, the same solid with and without it: tangent chains, corners,
    inside corners (bug 5's rounds cut flush past a ledge, a Variable inside corner the kernel
    cuts flush itself), faces left split, slanted ends, Asymmetric, chamfers, the chamfer on a
    modeled thread's end (judged on the part under the thread);
  * a round that ends on a narrow face and runs on past it (book_params_units: the fillet
    0.05 in on the upright edge under a 0.02 in chamfer cuts the top face's corner): built,
    as without the rule; the largest that fits 29.74 (was held at 0.51 mm: past 29.74 the
    round runs off the side face beside the edge); a nick elsewhere on that top face still
    runs off;
  * strays() on made-up results: a far face cut into ("runs off"), a block added on top
    ("too far");
  * what the rule costs on a plate with 144 holes (printed, not checked: a timing).
"""

import math
import os
import time

import FreeCAD as App
import MeshPart
import Part

from fission180 import blend, fillet_core, fillet_robust, fillet_sets, value_limits

V = App.Vector
_checks = {"n": 0}
REAL_STRAYS = fillet_robust.strays


def _print(ok, what):
    _checks["n"] += 1
    print("blend outside %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _info(what):
    print("blend outside INFO %s" % what, flush=True)


def _forget():
    """Nothing remembered from an earlier build of the same blend (each mode builds)."""
    fillet_robust._STATE["memo"] = []
    fillet_sets._RESULTS[:] = []


class _RuleOff:
    """The rule switched off (strays always ""), as before this fix."""

    def __enter__(self):
        fillet_robust.strays = lambda *a, **k: ""
        _forget()

    def __exit__(self, *exc):
        fillet_robust.strays = REAL_STRAYS
        _forget()


# -- parts ---------------------------------------------------------------------------------------
def plate():
    return Part.makeBox(100, 100, 5)


def edges_where(shape, test):
    return ["Edge%d" % i for i, e in enumerate(shape.Edges, start=1) if test(e)]


def along(edge, **at):
    """True when both ends of `edge` have these coordinates (x=..., y=..., z=...)."""
    return all(
        abs(getattr(v.Point, axis) - value) < 1e-6
        for v in edge.Vertexes
        for axis, value in at.items()
    )


def at_point(edge, point):
    return any((v.Point - point).Length < 1e-6 for v in edge.Vertexes)


def front_edge(shape):
    return edges_where(shape, lambda e: along(e, y=0, z=5))


def spec_of(rows, groups, kind="fillet"):
    spec = fillet_core.default_spec(kind)
    spec["sets"] = []
    for row in rows:
        one = fillet_core.new_set(kind)
        one.update(row)
        spec["sets"].append(one)
    flat, counts = fillet_core.join_refs(groups)
    for one, count in zip(spec["sets"], counts):
        one["count"] = count
    return spec, flat


def compute(shape, row, refs, kind="fillet"):
    spec, flat = spec_of([row], [refs], kind)
    return fillet_sets.compute(shape, spec, flat)


def exact_box(shape):
    """The solid's box from its edges' curves and its vertices (FreeCAD's BoundBox encloses a
    B-spline face's control points; a face's optimalBoundingBox its parameter rectangle)."""
    box = App.BoundBox()
    for edge in shape.Edges:
        box.add(edge.optimalBoundingBox(False, False))
    for vertex in shape.Vertexes:
        box.add(vertex.Point)
    return box


def inside(box, outer, tol=1e-6):
    return (
        box.XMin >= outer.XMin - tol
        and box.YMin >= outer.YMin - tol
        and box.ZMin >= outer.ZMin - tol
        and box.XMax <= outer.XMax + tol
        and box.YMax <= outer.YMax + tol
        and box.ZMax <= outer.ZMax + tol
    )


def area_on_plane_z(shape, z):
    return sum(
        f.Area
        for f in shape.Faces
        if type(f.Surface).__name__ == "Plane"
        and abs(abs(f.Surface.Axis.z) - 1.0) < 1e-9
        and abs(f.Surface.Position.z - z) < 1e-9
    )


# -- the plate -----------------------------------------------------------------------------------
def case_plate_variable():
    shape = plate()
    refs = front_edge(shape)
    if not _print(len(refs) == 1, "the plate's front top edge found (%s)" % refs):
        return
    for start in (10.0, 5.5, 5.01):
        _forget()
        try:
            compute(shape, {"radius_type": "variable", "start": start, "end": 1.0}, refs)
            _print(False, "Variable start %g on the 5 mm plate: refused (it was built)" % start)
        except blend.BlendError as exc:
            _print(
                "too big" in str(exc),
                "Variable start %g on the 5 mm plate: refused as too big (%s)" % (start, exc),
            )
    for start in (5.0, 4.9, 4.0):
        _forget()
        try:
            result = compute(shape, {"radius_type": "variable", "start": start, "end": 1.0}, refs)
        except blend.BlendError as exc:
            _print(False, "Variable start %g on the 5 mm plate: built (refused: %s)" % (start, exc))
            continue
        added = result.cut(shape).Volume
        bottom = area_on_plane_z(result, 0.0)
        box = exact_box(result)
        _print(
            result.isValid()
            and len(result.Solids) == 1
            and added < 1e-6
            and abs(bottom - 10000.0) < 1e-6
            and inside(box, shape.BoundBox)
            and result.Volume < shape.Volume,
            "Variable start %g: built, nothing added (%.2g mm3), the bottom whole (%.9f mm2), "
            "its exact box inside the plate (%s)" % (start, added, bottom, box),
        )
    # the kernel's own one run at start 10 still runs off the front face into the bottom: the
    # case keeps testing the rule (it is not refused by the kernel itself)
    index = int(refs[0][4:])
    items = [(index, 10.0, 1.0)]
    try:
        raw = fillet_sets.kernel_once("fillet", shape, items)
        lost = 10000.0 - area_on_plane_z(raw, 0.0)
        _print(
            raw.isValid()
            and lost > 1.0
            and fillet_robust.strays("fillet", raw, shape, items) == "runs off",
            "the kernel's own Variable 10 -> 1: valid, but %.3f mm2 cut out of the bottom: "
            "strays() says %r" % (lost, fillet_robust.strays("fillet", raw, shape, items)),
        )
    except Exception as exc:
        _info("the kernel no longer builds Variable 10 -> 1 itself (%s)" % exc)


def _search(works, good, bad, step=0.01):
    _forget()
    limit, _exact = value_limits.search(works, good, bad, step, budget=300.0)
    return limit


def case_plate_limits():
    shape = plate()
    refs = front_edge(shape)

    def row_works(make):
        def works(value):
            _forget()
            compute(shape, make(value), refs)
            return True

        return works

    found = _search(
        row_works(lambda v: {"radius_type": "variable", "start": v, "end": 1.0}), 1.0, 10.0
    )
    _print(
        found is not None and abs(found - 5.0) < 1e-9,
        "the largest Variable start that fits on the 5 mm plate: %s (was 10 / 9.99)" % found,
    )
    with _RuleOff():
        before = _search(
            row_works(lambda v: {"radius_type": "variable", "start": v, "end": 1.0}), 1.0, 10.0
        )
    _info("without the rule the same search finds %s" % before)
    point = row_works(
        lambda v: {"radius_type": "variable", "start": 1.0, "end": 1.0, "points": [[0.5, v]]}
    )
    found = _search(point, 1.0, 10.0)
    with _RuleOff():
        before = _search(point, 1.0, 10.0)
    # (the kernel itself refuses 5.00 there: its radius law, smoothed through the point, runs a
    # hair past it)
    _print(
        found is not None and 4.98 < found <= 5.0 and found == before,
        "the largest Variable radius point (in the middle) that fits: %s, as without the rule "
        "(%s)" % (found, before),
    )
    found = _search(row_works(lambda v: {"radius_type": "chord", "chord": v}), 1.0, 12.0)
    _print(
        found is not None and abs(found - 7.07) < 1e-9,
        "the largest Chord Length that fits: %s (5 mm round: 7.07)" % found,
    )
    found = _search(row_works(lambda v: {"radius_type": "constant", "radius": v}), 1.0, 10.0)
    _print(
        found is not None and abs(found - 5.0) < 1e-9,
        "the largest Constant radius that fits: %s (as before)" % found,
    )
    info = blend.ShapeInfo(shape)

    def plain(value):
        _forget()
        blend.check_build("fillet", info, refs, {"radius": value})
        return True

    found = _search(plain, 1.0, 10.0)
    _print(
        found is not None and abs(found - 5.0) < 1e-9,
        "FreeCAD's own Fillet's largest radius (blend.check_build): %s" % found,
    )


def case_ai():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, args):
        answer = headless.call(tool, args, host)
        return answer["is_error"], answer["text"]

    for tool, args in (
        ("new_design", {"name": "BlendOutside"}),
        (
            "create_sketch",
            {
                "plane": "XY",
                "geometry": [{"rect": [0, 0, 100, 100], "name": "base"}],
                "name": "Outline",
            },
        ),
        ("extrude", {"profile": "Outline", "distance": 5, "name": "Plate"}),
        ("rename", {"target": "Body", "name": "Plate"}),
    ):
        error, text = call(tool, args)
        if error:
            _print(False, "AI setup %s: %s" % (tool, text))
            return
    edge = {
        "type": "line",
        "parallel": [1, 0, 0],
        "at": [{"axis": "z", "value": "max"}, {"axis": "y", "value": "min"}],
        "count": 1,
    }
    _forget()
    error, text = call(
        "fillet_sets",
        {"sets": [{"edges": edge, "radius_type": "variable", "start": 10, "end": 1}]},
    )
    _print(
        error and "Largest start radius that fits here: 5.00 mm" in text,
        "AI fillet_sets Variable start 10 on the 5 mm plate: refused with the largest that fits "
        "(%s)" % text[:300],
    )
    _forget()
    error, text = call(
        "fillet_sets",
        {"sets": [{"edges": edge, "radius_type": "variable", "start": 5, "end": 1}]},
    )
    doc = App.ActiveDocument
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    shape = bodies[0].Shape if bodies else None
    _print(
        not error
        and shape is not None
        and shape.isValid()
        and inside(exact_box(shape), plate().BoundBox),
        "AI fillet_sets Variable start 5: built, inside the plate (%s)" % text[:160],
    )
    App.closeDocument(doc.Name)


# -- what the rule must keep ---------------------------------------------------------------------
def _both(build):
    """(without the rule, with it): ("built", volume, route) or ("refused", text)."""
    out = []
    for off in (True, False):
        if off:
            fillet_robust.strays = lambda *a, **k: ""
        _forget()
        try:
            result = build()
            out.append(("built", result.Volume, fillet_robust.used()))
        except Exception as exc:
            out.append(("refused", str(exc)[:120]))
        finally:
            fillet_robust.strays = REAL_STRAYS
    _forget()
    return out


def _same(before, after):
    if before[0] != after[0]:
        return False
    if before[0] == "refused":
        return before[1] == after[1]
    return abs(before[1] - after[1]) < 1e-9 * max(1.0, abs(before[1])) and before[2] == after[2]


def _trial(shape, refs, options, kind="fillet"):
    return lambda: blend.trial(kind, blend.ShapeInfo(shape), refs, options)


def _sets(shape, row, refs, kind="fillet"):
    return lambda: compute(shape, row, refs, kind)


def kept_cases():
    from Fission180Tests.headless import fillet_overhang_check as overhang

    cases = []
    box = Part.makeBox(40, 30, 20)
    corner = edges_where(box, lambda e: at_point(e, V(40, 30, 20)))
    cases += [
        ("box corner, three edges r5", _trial(box, corner, {"radius": 5})),
        ("box corner, three edges chamfer 5", _trial(box, corner, {"distance": 5}, "chamfer")),
    ]
    rounded = Part.makeBox(80, 50, 10)
    rounded = rounded.makeFillet(
        8, [e for e in rounded.Edges if abs(e.BoundBox.ZMax - e.BoundBox.ZMin - 10) < 1e-6]
    )
    top = edges_where(rounded, lambda e: along(e, y=0, z=10))
    cases += [
        (
            "a rounded box's top edge r6 (the kernel rounds its tangent chain)",
            _trial(rounded, top, {"radius": 6}),
        ),
        ("a rounded box's top edge r9.9", _trial(rounded, top, {"radius": 9.9})),
    ]
    step = Part.makeBox(40, 30, 10).fuse(Part.makeBox(40, 15, 10, V(0, 15, 10))).removeSplitter()
    foot = edges_where(step, lambda e: along(e, y=15, z=10))
    cases += [
        ("a step's inside corner r5", _trial(step, foot, {"radius": 5})),
        (
            "a step's inside corner r12 (cut flush past the ledge: bug 5)",
            _trial(step, foot, {"radius": 12}),
        ),
        ("a step's inside corner chamfer 5", _trial(step, foot, {"distance": 5}, "chamfer")),
        (
            "a step's inside corner Variable 16 -> 2 (the kernel cuts it flush itself)",
            _sets(step, {"radius_type": "variable", "start": 16, "end": 2}, foot),
        ),
        (
            "a step's inside corner Asymmetric 4 / 8",
            _sets(step, {"radius_type": "asymmetric", "distance": 4, "distance2": 8}, foot),
        ),
    ]
    split = Part.makeBox(100, 3, 10).fuse(Part.makeBox(100, 37, 10, V(0, 3, 0)))
    cases.append(
        (
            "a top left split 3 mm from the edge, r5 (built on the part refined)",
            _trial(split, edges_where(split, lambda e: along(e, y=0, z=10)), {"radius": 5}),
        )
    )
    points = [V(0, 0, 0), V(60, 0, 0), V(90, 30, 0), V(30, 30, 0)]
    slanted = Part.Face(Part.makePolygon(points + [points[0]])).extrude(V(0, 0, 10))
    cases += [
        (
            "a slanted prism's top edge Variable 8 -> 2",
            _sets(
                slanted,
                {"radius_type": "variable", "start": 8, "end": 2},
                edges_where(slanted, lambda e: along(e, y=0, z=10)),
            ),
        ),
        (
            "a slanted prism's acute corner, two edges r4",
            _trial(
                slanted,
                edges_where(slanted, lambda e: along(e, z=10) and at_point(e, V(60, 0, 10))),
                {"radius": 4},
            ),
        ),
    ]
    boss = Part.makeBox(60, 60, 5).fuse(Part.makeCylinder(10, 15, V(30, 30, 5))).removeSplitter()
    circles = [
        (i, e) for i, e in enumerate(boss.Edges, start=1) if type(e.Curve).__name__ == "Circle"
    ]
    foot_c = ["Edge%d" % i for i, e in circles if abs(e.BoundBox.ZMin - 5) < 1e-6]
    top_c = ["Edge%d" % i for i, e in circles if abs(e.BoundBox.ZMin - 20) < 1e-6]
    cases += [
        ("a boss's foot and top r3", _trial(boss, foot_c + top_c, {"radius": 3})),
        ("a boss's foot r12", _trial(boss, foot_c, {"radius": 12})),
    ]
    flat = plate()
    tops = edges_where(flat, lambda e: along(e, z=5))
    cases += [
        (
            "the plate's top loop Variable 4 -> 2",
            _sets(flat, {"radius_type": "variable", "start": 4, "end": 2}, tops),
        ),
        (
            "the plate's front edge Asymmetric 3 / 6",
            _sets(
                flat, {"radius_type": "asymmetric", "distance": 3, "distance2": 6}, front_edge(flat)
            ),
        ),
        (
            "the plate's front edge chamfer 2 / 6",
            _trial(
                flat,
                front_edge(flat),
                {"chamfer_type": "two", "distance": 2, "distance2": 6},
                "chamfer",
            ),
        ),
        (
            "the plate's front edge chamfer 5.5 (refused by the kernel as before)",
            _trial(flat, front_edge(flat), {"distance": 5.5}, "chamfer"),
        ),
    ]
    body1 = overhang.body1()
    feet, upright = overhang.body1_edges(body1)
    for size in (3.59, 7.5):
        cases += [
            (
                "Body1 one foot %g (bug 5)" % size,
                _trial(body1, ["Edge%d" % feet[0]], {"radius": size}),
            ),
            (
                "Body1 all feet %g (bug 5)" % size,
                _trial(body1, ["Edge%d" % i for i in feet], {"radius": size}),
            ),
        ]
    cases.append(
        (
            "Body1 a foot and the upright edge 3.59",
            _trial(body1, ["Edge%d" % feet[0], "Edge%d" % upright], {"radius": 3.59}),
        )
    )
    body2 = overhang.body2()
    cases.append(
        (
            "Body2's chevron tip 3.59 (bug 5)",
            _trial(body2, ["Edge%d" % overhang.body2_tip(body2)], {"radius": 3.59}),
        )
    )
    return cases


def case_kept():
    for what, build in kept_cases():
        before, after = _both(build)
        _print(
            _same(before, after),
            "kept: %s (without the rule %s, with it %s)" % (what, before, after),
        )


def case_thread():
    """The chamfer on a modeled thread's end (built on the part under the thread, the grooves
    cut again: fillet_robust._through_thread) is judged on the part under the thread: cut
    again, the turns of the grooves 1 to 5 mm up the shaft lose area though no picked edge
    touches them (golden model book_chamfer_after_modeled_thread: 29457.434 mm3)."""
    from Fission180Tests.headless import blend_benchmark as bench

    doc, thread = bench._threaded_shaft()
    shape = thread.Shape
    info = blend.ShapeInfo(shape)
    ends = [
        "Face%d" % i
        for i, f in enumerate(shape.Faces, start=1)
        if type(f.Surface).__name__ == "Plane" and abs(f.BoundBox.ZMax) < 1e-6
    ]

    def build():
        with fillet_robust.source(thread):
            return blend.trial("chamfer", info, ends[:1], {"distance": 3.0})

    before, after = _both(build)
    _print(
        _same(before, after)
        and after[0] == "built"
        and after[2] == "thread"
        and abs(after[1] - 29457.43351) < 2e-5 * 29457.43351,
        "kept: chamfer 3 on a modeled M33 thread's end (without the rule %s, with it %s)"
        % (before, after),
    )
    App.closeDocument(doc.Name)


# -- a round that ends past a narrow face --------------------------------------------------------
IN = 25.4


def inch_part():
    """Scenario book_params_units' part: a box 40 x 30 x 0.5 in, its top front edge chamfered
    0.02 in (0.508 mm) and its top back edge 0.03 in, one Chamfer with two sets."""
    box = Part.makeBox(40, 30, 0.5 * IN)
    sets = [{"distance": 0.02 * IN}, {"distance": 0.03 * IN}]
    groups = [
        edges_where(box, lambda e: along(e, y=0, z=0.5 * IN)),
        edges_where(box, lambda e: along(e, y=30, z=0.5 * IN)),
    ]
    spec, flat = spec_of(sets, groups, "chamfer")
    return fillet_sets.compute(box, spec, flat)


def case_round_end():
    """A round that ends on a narrow face runs on past it and cuts the corner of the face
    beyond (as in Fusion): book_params_units' fillet 0.05 in (1.27 mm) on the upright edge
    under the 0.508 mm chamfer cuts the top face's corner, which touches no blended edge. The
    first rule refused it ("runs off") and the dialog's search held the fillet at 0.51 mm
    (4.4.1 built 1.27). What the top face loses lies above the upright edge's end, within the
    round: kept. A cut elsewhere on the top face is still refused (the plate above too)."""
    part = inch_part()
    upright = edges_where(part, lambda e: along(e, x=40, y=0))
    if not _print(len(upright) == 1, "the inch part's upright front right edge (%s)" % upright):
        return
    for size in (0.52, 1.27, 3.0):
        before, after = _both(_trial(part, upright, {"radius": size}))
        _print(
            after[0] == "built" and _same(before, after),
            "the upright edge under the 0.508 mm chamfer r%g: built, as without the rule "
            "(without %s, with it %s)" % (size, before, after),
        )
    info = blend.ShapeInfo(part)

    def works(value):
        _forget()
        blend.trial("fillet", info, upright, {"radius": value})
        return True

    # (past 29.746 the round lands beyond the right face, on the back chamfer, lower than the
    # upright edge's top end, 12.7 - (r - 29.238) < 12.192 mm: beside the edge, as the plate's
    # round off its front face; the kernel builds it up to 29.99)
    found = _search(works, 0.1, 40.0)
    with _RuleOff():
        before = _search(works, 0.1, 40.0)
    _print(
        found is not None and abs(found - 29.74) < 1e-9,
        "the largest radius that fits on the upright edge: %s (was 0.51; without the rule %s)"
        % (found, before),
    )
    index = int(upright[0][4:])
    items = [(index, 1.27, 1.27)]
    rounded = part.makeFillet(1.27, [part.Edges[index - 1]])
    top = area_on_plane_z(part, 0.5 * IN) - area_on_plane_z(rounded, 0.5 * IN)
    _print(
        top > 0.01 and fillet_robust.strays("fillet", rounded, part, items) == "",
        "the kernel's r1.27 cuts %.4f mm2 off the top face's corner: nothing wrong (%r)"
        % (top, fillet_robust.strays("fillet", rounded, part, items)),
    )
    for what, cut in (
        ("far back on the top", Part.makeBox(4, 4, 0.5, V(2, 20, 0.5 * IN - 0.5))),
        ("on the top 2 mm from the corner", Part.makeBox(0.3, 0.3, 0.3, V(39, 2, 0.5 * IN - 0.3))),
    ):
        nicked = rounded.cut(cut)
        why = fillet_robust.strays("fillet", nicked, part, items)
        _print(why == "runs off", "and a nick %s: runs off (%r)" % (what, why))
    box = Part.makeBox(40, 30, 0.5 * IN)
    chamfered = box.makeChamfer(0.508, [e for e in box.Edges if along(e, y=0, z=0.5 * IN)])
    up = edges_where(chamfered, lambda e: along(e, x=40, y=0))
    ups = edges_where(
        chamfered,
        lambda e: along(e, y=0) and abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > 5,
    )
    variable = {"radius_type": "variable", "start": 2, "end": 1}
    for what, build in (
        ("chamfer 1.27", _trial(chamfered, up, {"distance": 1.27}, "chamfer")),
        ("Variable 2 -> 1", _sets(chamfered, variable, up)),
        ("both front uprights r1.27", _trial(chamfered, ups, {"radius": 1.27})),
    ):
        before, after = _both(build)
        _print(
            after[0] == "built" and _same(before, after),
            "under a 0.508 mm chamfer, the upright edges' %s: built, as without the rule "
            "(without %s, with it %s)" % (what, before, after),
        )


# -- a part FreeCAD has shown -------------------------------------------------------------------
def slot():
    """A slot 30 x 10 (two half circles of radius 5), 3.5 high: scenario fillet_limit_ok's."""
    r, up = 5.0, V(0, 0, 1)
    edges = [
        Part.LineSegment(V(10, 10, 0), V(30, 10, 0)).toShape(),
        Part.ArcOfCircle(Part.Circle(V(30, 15, 0), up, r), -math.pi / 2, math.pi / 2).toShape(),
        Part.LineSegment(V(30, 20, 0), V(10, 20, 0)).toShape(),
        Part.ArcOfCircle(Part.Circle(V(10, 15, 0), up, r), math.pi / 2, 3 * math.pi / 2).toShape(),
    ]
    return Part.Face(Part.Wire(Part.__sortEdges__(edges))).extrude(V(0, 0, 3.5))


def case_shown():
    """A part FreeCAD has shown carries its display mesh, and its BoundBox is then the mesh's,
    short of the round faces' real extent: the slot's 0.036 mm short at the window's coarsest.
    The first rule measured against it and refused the slot's loop and a boss's foot in the
    window (scenarios fillet_limit_ok, fillet_qa_part, chamfer_limit_ok)."""
    for what, shape, test, size, kind in (
        ("a slot's top loop", slot(), lambda e: along(e, y=10, z=3.5), 1.0, "fillet"),
        ("a slot's top loop", slot(), lambda e: along(e, y=10, z=3.5), 3.4, "chamfer"),
        (
            "a boss's foot",
            Part.makeBox(60, 60, 5).fuse(Part.makeCylinder(10, 15, V(30, 30, 5))).removeSplitter(),
            lambda e: type(e.Curve).__name__ == "Circle" and abs(e.BoundBox.ZMin - 5) < 1e-6,
            1.0,
            "fillet",
        ),
    ):
        refs = edges_where(shape, test)
        before = shape.BoundBox
        # (as the window meshes it: 28.6 degrees a facet at most; the mesh stays on the shape)
        MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.5, AngularDeflection=0.5)
        after = shape.BoundBox
        options = {"radius": size} if kind == "fillet" else {"distance": size}
        _forget()
        try:
            result = blend.trial(kind, blend.ShapeInfo(shape), refs, options)
            built = result is not None and result.isValid()
        except blend.BlendError as exc:
            built = False
            options["refused"] = str(exc)
        _print(
            built,
            "%s %s %g with a coarse display mesh (box %s, the mesh's %s): built %s"
            % (what, kind, size, before, after, options),
        )


# -- strays() on made-up results ----------------------------------------------------------------
def case_made_up():
    shape = plate()
    index = int(front_edge(shape)[0][4:])
    items = [(index, 2.0, 2.0)]
    rounded = shape.makeFillet(2.0, [shape.Edges[index - 1]])
    _print(
        fillet_robust.strays("fillet", rounded, shape, items) == "",
        "the plate's front edge r2 (the kernel's): nothing wrong",
    )
    nicked = rounded.cut(Part.makeBox(5, 5, 1, V(90, 90, 0)))
    _print(
        fillet_robust.strays("fillet", nicked, shape, items) == "runs off",
        "and a nick in the back of the bottom: runs off (%r)"
        % fillet_robust.strays("fillet", nicked, shape, items),
    )
    bump = rounded.fuse(Part.makeBox(10, 10, 1, V(40, 40, 5)))
    _print(
        fillet_robust.strays("fillet", bump, shape, items) == "too far",
        "and a block on top: too far (%r)" % fillet_robust.strays("fillet", bump, shape, items),
    )


# -- cost -----------------------------------------------------------------------------------------
def case_cost():
    """What strays() takes next to the kernel's build and FreeCAD's validity check, on a plate
    with 144 holes (150 faces). Printed only."""
    outer = Part.makePolygon([V(0, 0, 0), V(52, 0, 0), V(52, 58, 0), V(0, 58, 0), V(0, 0, 0)])
    holes = [
        Part.Wire(Part.makeCircle(1.0, V(4 + 4 * i, 10 + 4 * j, 0)))
        for i in range(12)
        for j in range(12)
    ]
    shape = Part.makeFace([outer] + holes, "Part::FaceMakerBullseye").extrude(V(0, 0, 5))
    front = int(front_edge(shape)[0][4:])
    tops = [
        i
        for i, e in enumerate(shape.Edges, start=1)
        if type(e.Curve).__name__ == "Circle" and abs(e.BoundBox.ZMin - 5) < 1e-6
    ]
    for what, items in (
        ("the front edge r2", [(front, 2.0, 2.0)]),
        ("the front edge Variable 4 -> 1", [(front, 4.0, 1.0)]),
        ("50 holes' top edges r0.5", [(i, 0.5, 0.5) for i in tops[:50]]),
    ):
        t = time.perf_counter()
        result = fillet_sets.kernel_once("fillet", shape, items)
        built = time.perf_counter() - t
        t = time.perf_counter()
        valid = result.isValid()
        checked = time.perf_counter() - t
        t = time.perf_counter()
        why = fillet_robust.strays("fillet", result, shape, items)
        rule = time.perf_counter() - t
        _print(valid and why == "", "the holed plate, %s: built, nothing wrong (%r)" % (what, why))
        _info(
            "cost on %d faces, %s: kernel %.3f s, isValid %.3f s, strays %.3f s"
            % (len(shape.Faces), what, built, checked, rule)
        )


def main():
    for case in (
        case_plate_variable,
        case_plate_limits,
        case_ai,
        case_kept,
        case_thread,
        case_round_end,
        case_shown,
        case_made_up,
        case_cost,
    ):
        try:
            case()
        except Exception as exc:  # a case that breaks is a failed check, not a crash
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
            fillet_robust.strays = REAL_STRAYS
            for doc in list(App.listDocuments().values()):
                App.closeDocument(doc.Name)
    print("blend outside done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
