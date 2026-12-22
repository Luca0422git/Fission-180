# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE's Machining Boundary and Rest Machining in real FreeCAD without a window (run by
Fission180Tests/unit/test_manufacture_limits_freecad.py): the 3D strategies and 2D Adaptive, each
toolpath compared with the same one without a limit, and simulated against part and stock. Prints
"limits check BAD <what>" for every failed check and "limits check done <n>".
FISSION180_LIMITS_FILTER=boundary,rest,... runs only those groups."""

import math
import os
import time
import traceback

import FreeCAD as App

from Fission180Tests.headless.manufacture_hunt_check import faces, make_doc, simulate

V = App.Vector
KINDS = ("parallel", "contour3d", "adaptive3d")
_count = [0]
_bad = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        _bad[0] += 1
    print(
        "limits check %s %s%s"
        % ("ok" if ok else "BAD", what, (" (%s)" % (detail,)) if not ok and detail != "" else ""),
        flush=True,
    )


def main():
    chosen = [w for w in os.environ.get("FISSION180_LIMITS_FILTER", "").split(",") if w]
    for name, check in GROUPS:
        if chosen and name not in chosen:
            continue
        start = time.time()
        try:
            check()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s raised %s" % (name, exc))
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
        print("limits check time %s %.0f s" % (name, time.time() - start), flush=True)
    print("limits check done %d" % _count[0], flush=True)


# -- helpers ------------------------------------------------------------------------------------
def hills():
    """80 x 60 x 10 with a dome (radius 14, 10 high) at (22, 30) and a block 20 x 30 x 10 at
    (50, 15) whose foot has a 2 mm round; its upright corners are sharp."""
    import Part

    s = Part.makeBox(80, 60, 10)
    dome = Part.makeSphere(14.8, V(22, 30, 5.2)).common(Part.makeBox(80, 60, 10, V(0, 0, 10)))
    s = s.fuse(dome).fuse(Part.makeBox(20, 30, 10, V(50, 15, 10))).removeSplitter()
    foot = [
        e
        for e in s.Edges
        if abs(e.BoundBox.ZMax - 10) < 1e-6
        and e.BoundBox.ZLength < 1e-6
        and e.BoundBox.XMin > 45
        and e.BoundBox.XMax < 75
        and e.BoundBox.YMin > 10
        and e.BoundBox.YMax < 50
    ]
    return s.makeFillet(2.0, foot)


def cuts(cam, op):
    """Every place the tool's tip passes while it cuts sideways."""
    out = []
    for seg in cam.segments(op):
        if seg["kind"] in ("cut", "lead"):
            out.append(seg["points"])
    return out


def length(cam, op):
    total = 0.0
    for points in cuts(cam, op):
        total += sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:]))
    return total


def make(cam, setup, kind, options, what, refs=()):
    op = cam.add_operation(setup, kind, list(refs), options)
    start = time.time()
    errors = cam.generate([op])
    if errors:
        _print(False, what + ": made", errors)
        return None
    print("limits check time %s %.1f s" % (what, time.time() - start), flush=True)
    return op


def safe(cam, setup, ops, what, gouge=0.05):
    stats, play, compared = simulate(cam, setup, ops)
    _print(stats["collisions"] == 0, what + ": no rapid move through material", play.collisions[:2])
    gouges = compared["gouges"]
    _print(
        gouges["cells"] == 0 or gouges["deepest_mm"] <= gouge,
        what + ": nothing cut into the part",
        gouges,
    )
    return play


def farthest(cam, op, area):
    """How far outside a flat area (FreeCAD's own geometry) the tool's middle ever cuts."""
    import Part

    worst = 0.0
    for points in cuts(cam, op):
        for a, b in zip(points, points[1:]):
            n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 2.0))
            for k in range(n + 1):
                p = V(*[a[i] + (b[i] - a[i]) * k / float(n) for i in range(2)], 0)
                if not area.isInside(p, 1e-4, True):
                    worst = max(worst, area.distToShape(Part.Vertex(p))[0])
    return worst


def higher(play, other, area=None, ignore=0.0):
    """How much more material stands in one simulation than in another: (mm3, highest mm), over
    `area` (x0, y0, x1, y1) only."""
    import numpy

    a = numpy.array(play.stock.heights).reshape(play.stock.ny, play.stock.nx)
    b = numpy.array(other.stock.heights).reshape(play.stock.ny, play.stock.nx)
    more = (a - b).clip(0)
    if area is not None:
        x0, y0, x1, y1 = area
        c, box = play.stock.cell, play.stock.box
        some = numpy.zeros_like(more)
        some[
            int((y0 - box[1]) / c) : int((y1 - box[1]) / c),
            int((x0 - box[0]) / c) : int((x1 - box[0]) / c),
        ] = 1.0
        more = more * some
    more = numpy.where(more > ignore, more, 0.0)
    return float(more.sum() * play.stock.cell**2), float(more.max())


def options_of(core, kind, tool, geometry=None, **passes):
    return {"tool": tool, "geometry": geometry or {}, "passes": passes}


# -- the boundary -------------------------------------------------------------------------------
def check_boundary():
    """Each 3D strategy inside a box, the part's outline, picked edges, a face and a sketch's
    circle; the tool's middle never cuts further out than its containment says, and inside the
    boundary as much is taken as without one."""
    import Part

    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc, body = make_doc(hills(), "LimitsBoundary")
    shape = body.Shape
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(V(22, 30, 0), V(0, 0, 1), 18.0), False)
    doc.recompute()
    setup = cam.create_setup(doc, {"stock": {"side": 5, "top": 1, "bottom": 0}})
    fr = cam.frame(setup)
    at = fr.placement.inverse().multVec(V(0, 0, 0))
    ball = core.make_tool("ball", 6)
    flat = core.make_tool("flat", 6)
    roof = faces(
        shape, lambda f: abs(f.BoundBox.ZMin - 20) < 1e-6 and f.BoundBox.XMin > 45
    )
    _print(len(roof) == 1, "the block's roof", roof)
    disc = Part.Face(Part.Wire(Part.makeCircle(18.0, V(at.x + 22, at.y + 30, 0))))
    block = Part.makePlane(20, 30, V(at.x + 50, at.y + 15, 0))
    whole = Part.makePlane(80, 60, V(at.x, at.y, 0))
    bottom = {"heights": {"bottom": {"from": "model_top", "offset": -10.0}}}
    for kind in KINDS:
        tool = flat if kind == "adaptive3d" else ball
        base = core.merge(options_of(core, kind, tool), bottom)
        free = make(cam, setup, kind, base, kind + " everywhere")
        if free is None:
            continue
        all_of_it = length(cam, free)
        before = safe(cam, setup, [free], kind + " everywhere")
        for name, geometry, refs, area, grow in (
            ("box", {"boundary": "box"}, [], whole, 0.0),
            ("silhouette", {"boundary": "silhouette", "containment": "outside"}, [], whole, 3.0),
            (
                "silhouette inside",
                {"boundary": "silhouette", "containment": "inside"},
                [],
                whole,
                -3.0,
            ),
            (
                "face, 4 mm more",
                {"boundary": "selection", "boundary_offset": 4.0},
                [(body, roof[0])],
                block,
                4.0,
            ),
            ("sketch circle", {"boundary": "selection"}, [(sketch, "Edge1")], disc, 0.0),
            (
                "sketch circle inside",
                {"boundary": "selection", "containment": "inside"},
                [(sketch, "Edge1")],
                disc,
                -3.0,
            ),
        ):
            what = "%s, boundary %s" % (kind, name)
            op = make(cam, setup, kind, core.merge(base, {"geometry": geometry}), what, refs)
            if op is None:
                continue
            bigger = area.makeOffset2D(grow) if abs(grow) > 1e-9 else area
            out = farthest(cam, op, bigger)
            _print(out <= 0.05, what + ": the tool stays in it", "%.3f mm out" % out)
            size = length(cam, op)
            _print(size < all_of_it, what + ": shorter", (size, all_of_it))
            print("limits check size %s: %.0f of %.0f mm" % (what, size, all_of_it), flush=True)
            play = safe(cam, setup, [op], what)
            # (inside: what the tool covers wherever it may go, one tool in from the edge)
            deep = area.makeOffset2D(grow - 3.5)
            b = deep.BoundBox
            if name.startswith("sketch"):
                r = (18.0 + grow - 3.5) / math.sqrt(2.0)
                c = b.Center
                inner = (c.x - r, c.y - r, c.x + r, c.y + r)
            else:
                inner = (b.XMin, b.YMin, b.XMax, b.YMax)
            more, high = higher(play, before, inner, 0.05)
            _print(high <= 0.35, what + ": as much taken inside", (more, high))
            cam.delete_operation(op)
    for name, geometry, refs, words in (
        ("nothing picked", {"boundary": "selection"}, [], "Machining Boundary"),
        (
            "an upright face",
            {"boundary": "selection"},
            [(body, faces(shape, lambda f: f.BoundBox.XLength < 1e-6)[0])],
            "upright",
        ),
        (
            "an open edge",
            {"boundary": "selection"},
            [
                (
                    body,
                    [
                        "Edge%d" % i
                        for i, e in enumerate(shape.Edges, 1)
                        if e.BoundBox.ZMin > 19.9 and e.BoundBox.XMin > 45
                    ][0],
                )
            ],
            "close",
        ),
    ):
        op = cam.add_operation(
            setup, "parallel", refs, core.merge(options_of(core, "parallel", ball), {"geometry": geometry})
        )
        errors = cam.generate([op])
        text = " ".join(str(v) for v in dict(errors).values()) if errors else ""
        _print(words in text, "refused, " + name, text or "made")


# -- rest machining -----------------------------------------------------------------------------
def check_rest():
    """A 10 mm end mill, then a 4 mm one only where that left something: as good as the 4 mm one
    everywhere, much shorter. From Tool and From Operations Before."""
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc, body = make_doc(hills(), "LimitsRest")
    setup = cam.create_setup(doc, {"stock": {"side": 5, "top": 1, "bottom": 0}})
    big, small = core.make_tool("flat", 10), core.make_tool("flat", 4)
    ball8, ball4 = core.make_tool("ball", 8), core.make_tool("ball", 4)
    bottom = {"heights": {"bottom": {"from": "model_top", "offset": -10.0}}}
    first = make(
        cam, setup, "adaptive3d", core.merge(options_of(core, "adaptive3d", big), bottom), "rough"
    )
    second = make(
        cam, setup, "parallel", core.merge(options_of(core, "parallel", ball8), bottom), "finish 8"
    )
    if first is None or second is None:
        return
    safe(cam, setup, [first, second], "rough and finish")
    for kind, tool, source, before in (
        ("parallel", ball4, "tool", (8.0, 4.0)),
        ("parallel", ball4, "operations", None),
        ("contour3d", ball4, "tool", (8.0, 4.0)),
        ("contour3d", ball4, "operations", None),
        ("adaptive3d", small, "tool", (10.0, 0.0)),
        ("adaptive3d", small, "operations", None),
    ):
        what = "%s rest from %s" % (kind, source)
        base = core.merge(options_of(core, kind, tool), bottom)
        full = make(cam, setup, kind, base, what + ", everywhere")
        rest = {"rest": True, "rest_source": source}
        if before:
            rest.update(rest_diameter=before[0], rest_corner=before[1])
        ahead = [first, second] if kind != "adaptive3d" or source == "operations" else [first]
        whole = safe(cam, setup, ahead + [full], what + ", everywhere")
        all_of_it = length(cam, full)
        cam.delete_operation(full)
        op = make(cam, setup, kind, core.merge(base, {"geometry": rest}), what)
        if op is None:
            continue
        size = length(cam, op)
        print("limits check size %s: %.0f of %.0f mm" % (what, size, all_of_it), flush=True)
        _print(0 < size < 0.6 * all_of_it, what + ": much shorter", (size, all_of_it))
        play = safe(cam, setup, ahead + [op], what)
        more, high = higher(play, whole, None, 0.1)
        _print(high <= 0.3, what + ": nothing left that it could take", (more, high))
        cam.delete_operation(op)


GROUPS = (("boundary", check_boundary), ("rest", check_rest))
