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
    """110 x 60 x 10 with a dome (radius 14, 10 high) at (22, 30) and a block 20 x 30 x 10 at
    (50, 15) whose foot has a 2 mm round; its upright corners are sharp. At the right a pocket
    22 x 40 x 6 with corners of 2.1 mm."""
    import Part

    s = Part.makeBox(110, 60, 10)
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
    s = s.makeFillet(2.0, foot)
    hole = Part.makeBox(22, 40, 6, V(82, 10, 4))
    upright = [e for e in hole.Edges if e.BoundBox.ZLength > 5]
    return s.cut(hole.makeFillet(2.1, upright))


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
    # (a single cell at a cut's edge is the grid's, not the toolpath's: three by three count)
    whole = more[1:-1, 1:-1].copy()
    for dy in range(3):
        for dx in range(3):
            view = more[dy : dy + whole.shape[0], dx : dx + whole.shape[1]]
            numpy.minimum(whole, view, out=whole)
    return float(numpy.where(more > ignore, more, 0.0).sum() * play.stock.cell**2), float(
        whole.max()
    )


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
    sketch.addGeometry(Part.Circle(V(22, 30, 0), V(0, 0, 1), 21.0), False)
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
    disc = Part.Face(Part.Wire(Part.makeCircle(21.0, V(at.x + 22, at.y + 30, 0))))
    block = Part.makePlane(20, 30, V(at.x + 50, at.y + 15, 0))
    whole = Part.makePlane(110, 60, V(at.x, at.y, 0))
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
                "face, 8 mm more",
                {"boundary": "selection", "boundary_offset": 8.0},
                [(body, roof[0])],
                block,
                8.0,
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
            # (3D Adaptive goes down inside its area, not in from the stock's side: a little more)
            most = 1.35 if kind == "adaptive3d" else 1.001
            _print(size <= most * all_of_it, what + ": not longer", (size, all_of_it))
            if area is not whole or (grow < 0.0 and kind == "parallel"):
                _print(size < 0.95 * all_of_it, what + ": shorter", (size, all_of_it))
            print("limits check size %s: %.0f of %.0f mm" % (what, size, all_of_it), flush=True)
            play = safe(cam, setup, [op], what)
            # (inside: what the tool covers wherever it may go, one tool in from the edge)
            deep = area.makeOffset2D(grow - 3.5)
            b = deep.BoundBox
            if name.startswith("sketch"):
                r = (21.0 + grow - 3.5) / math.sqrt(2.0)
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
    bottom = {"heights": {"bottom": {"from": "model_top", "offset": -16.0}}}
    first = make(
        cam, setup, "adaptive3d", core.merge(options_of(core, "adaptive3d", big), bottom), "rough"
    )
    second = make(
        cam, setup, "parallel", core.merge(options_of(core, "parallel", ball8), bottom), "finish 8"
    )
    if first is None or second is None:
        return
    safe(cam, setup, [first, second], "rough and finish")
    floor = faces(
        body.Shape, lambda f: abs(f.BoundBox.ZMin - 4) < 1e-6 and f.BoundBox.ZLength < 1e-6
    )
    _print(len(floor) == 1, "the pocket's floor", floor)
    at = cam.frame(setup).placement.inverse().multVec(V(0, 0, 0))
    pocket = (at.x + 81, at.y + 9, at.x + 105, at.y + 51)
    in_pocket = {
        "heights": {"top": {"from": "model_top", "offset": -10.0}},
        "passes": {"multiple_depths": True, "stepdown": 3.0},
    }
    for kind, tool, source, before in (
        ("parallel", ball4, "tool", (8.0, 4.0)),
        ("parallel", ball4, "operations", None),
        ("contour3d", ball4, "tool", (8.0, 4.0)),
        ("contour3d", ball4, "operations", None),
        ("adaptive3d", small, "tool", (10.0, 0.0)),
        ("adaptive3d", small, "operations", None),
        ("pocket3d", small, "tool", (10.0, 0.0)),
        ("pocket3d", small, "operations", None),
        ("adaptive2d", small, "tool", (10.0, 0.0)),
    ):
        picks = kind in ("pocket3d", "adaptive2d")
        refs = [(body, floor[0])] if picks else []
        what = "%s rest from %s" % (kind, source)
        base = core.merge(options_of(core, kind, tool), in_pocket if picks else bottom)
        full = make(cam, setup, kind, base, what + ", everywhere", refs)
        rest = {"rest": True, "rest_source": source}
        if before:
            rest.update(rest_diameter=before[0], rest_corner=before[1])
        # (a flat tool's steps on the dome are no rest of an ideal one: From Tool in the pocket)
        flat = tool is small and source == "tool"
        ahead = [first] if flat else [first, second]
        whole = safe(cam, setup, ahead + [full], what + ", everywhere")
        all_of_it = length(cam, full)
        cam.delete_operation(full)
        op = make(cam, setup, kind, core.merge(base, {"geometry": rest}), what, refs)
        if op is None:
            for left_over in cam.operations(setup)[2:]:
                cam.delete_operation(left_over)
            continue
        size = length(cam, op)
        print("limits check size %s: %.0f of %.0f mm" % (what, size, all_of_it), flush=True)
        # (3D Contour before: the ball's rows left the walls that run along them)
        most = 0.9 if kind == "contour3d" and source == "operations" else 0.6
        _print(0 < size < most * all_of_it, what + ": shorter", (size, all_of_it))
        play = safe(cam, setup, ahead + [op], what)
        more, high = higher(play, whole, pocket if flat or picks else None, 0.1)
        # (as much as the ridges the bigger tool leaves between its passes)
        _print(high <= 0.6, what + ": nothing left that it could take", (more, high))
        cam.delete_operation(op)


# -- beside drawn curves -------------------------------------------------------------------------
def plate():
    """80 x 60 x 10 with a block 30 x 20 x 6 on top at (40, 30)."""
    import Part

    return Part.makeBox(80, 60, 10).fuse(Part.makeBox(30, 20, 6, V(40, 30, 10))).removeSplitter()


def sketch_of(doc, name, z, geometry):
    sketch = doc.addObject("Sketcher::SketchObject", name)
    sketch.Placement = App.Placement(V(0, 0, z), App.Rotation())
    for item in geometry:
        sketch.addGeometry(item, False)
    doc.recompute()
    return sketch


def beside(cam, op, corners, at):
    """(nearest, farthest) distance of the cuts from a line through `corners`, how much of them
    lies on its left, and whether the first long cut runs along it."""
    import Part

    line = [V(x + at.x, y + at.y, 0) for x, y in corners]
    wire = Part.makePolygon(line)
    distances, left, total = [], 0, 0
    along = None
    for points in cuts(cam, op):
        for a, b in zip(points, points[1:]):
            size = math.hypot(b[0] - a[0], b[1] - a[1])
            if size < 0.05:
                continue
            m = V((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0, 0)
            d, places, _info = wire.distToShape(Part.Vertex(m))
            distances.append(d)
            foot = places[0][0]
            for p, q in zip(line, line[1:]):
                if foot.distanceToLineSegment(p, q).Length < 1e-6:
                    t = (q - p).normalize()
                    total += 1
                    left += 1 if t.cross(m - foot).z > 0 else 0
                    if along is None and size > 5.0:
                        along = t.dot(V(b[0] - a[0], b[1] - a[1], 0)) > 0
                    break
    return min(distances), max(distances), left / float(total), along


def check_curves():
    """2D Contour along an open sketch line, Trace beside its curves, 2D Chamfer on a sketch's
    curves (the same cut as on the part's own edges)."""
    import Part

    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc, body = make_doc(plate(), "LimitsCurves")
    corners = [(8, 8), (30, 8), (30, 45)]
    line = [
        Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)) for a, b in zip(corners, corners[1:])
    ]
    bend = sketch_of(doc, "Bend", 10, line)
    refs = [(bend, "Edge1"), (bend, "Edge2")]
    setup = cam.create_setup(doc, {"stock": {"side": 2, "top": 1, "bottom": 0}})
    at = cam.frame(setup).placement.inverse().multVec(V(0, 0, 0))
    mill = core.make_tool("flat", 6)
    deep = {"heights": {"bottom": {"from": "selection", "offset": -4.0}}, "tool": mill}
    steps = {"multiple_depths": True, "stepdown": 2.0}
    bare = {"lead_in": False, "lead_out": False, "ramp": "plunge"}
    for name, more, near, left, along in (
        ("as it comes", {"linking": bare}, 3.0, True, True),
        ("other side", {"linking": bare, "geometry": {"flip_side": True}}, 3.0, False, False),
        (
            "conventional",
            {"linking": bare, "passes": {"direction": "conventional"}},
            3.0,
            True,
            False,
        ),
        (
            "1 mm left on, in steps",
            {"linking": bare, "passes": dict(steps, stock_to_leave=True, radial_stock=1.0)},
            4.0,
            True,
            True,
        ),
        ("on the line", {"linking": bare, "passes": {"compensation": "off"}}, 0.0, None, True),
    ):
        what = "contour along a line, " + name
        op = make(cam, setup, "contour2d", core.merge(deep, more), what, refs)
        if op is None:
            continue
        low, high, share, ahead = beside(cam, op, corners, at)
        _print(abs(low - near) < 0.02, what + ": touches the line", (low, near))
        _print(high < near + 0.02, what + ": all of it beside the line", high)
        if left is not None:
            _print(share == (1.0 if left else 0.0), what + ": on its side", share)
        _print(ahead == along, what + ": runs the right way", ahead)
        safe(cam, setup, [op], what, 99)
    for ramp in ("plunge", "zigzag", "profile"):
        what = "contour along a line, leads, " + ramp
        more = {"linking": {"lead_in": True, "lead_out": True, "ramp": ramp}, "passes": steps}
        op = make(cam, setup, "contour2d", core.merge(deep, more), what, refs)
        if op is None:
            continue
        low, high, _share, _ahead = beside(cam, op, corners, at)
        _print(low > 2.98, what + ": nothing over the line", low)
        _print(high > 4.0, what + ": the leads are there", high)
        down = [s for s in cam.segments(op) if s["kind"] == "plunge" and s["points"][-1][2] < -1.1]
        _print(bool(down) == (ramp == "plunge"), what + ": how it goes down", down[:2])
        safe(cam, setup, [op], what, 99)
    for name, more, words in (
        ("tabs", {"geometry": {"tabs": {"on": True}}}, "Tabs"),
        ("control", {"passes": {"compensation": "control"}}, "close"),
    ):
        op = cam.add_operation(setup, "contour2d", refs, core.merge(deep, more))
        errors = cam.generate([op])
        text = " ".join(str(v) for v in dict(errors).values()) if errors else ""
        _print(words in text, "contour along a line, refused, " + name, text or "made")
    for name, side_, near, left in (
        ("center", "center", 0.0, None),
        ("left", "left", 3.0, True),
        ("right", "right", 3.0, False),
    ):
        what = "trace, " + name
        more = {"passes": dict(steps, sideways=side_)}
        op = make(cam, setup, "trace", core.merge(deep, more), what, refs)
        if op is None:
            continue
        low, high, share, _ahead = beside(cam, op, corners, at)
        _print(abs(low - near) < 0.02 and high < near + 0.02, what + ": distance", (low, high))
        if left is not None:
            _print(share == (1.0 if left else 0.0), what + ": side", share)
        safe(cam, setup, [op], what, 99)
    # the part's own edges: beside the block's top, all round
    top = [
        "Edge%d" % i
        for i, e in enumerate(body.Shape.Edges, 1)
        if abs(e.BoundBox.ZMin - 16) < 1e-6 and e.BoundBox.ZLength < 1e-6
    ]
    _print(len(top) == 4, "the block's top edges", top)
    level = {"heights": {"bottom": {"from": "selection", "offset": -6.0}}, "tool": mill}
    op = make(
        cam,
        setup,
        "trace",
        core.merge(level, {"passes": {"sideways": "right"}}),
        "trace, right of the part's edges",
        [(body, e) for e in top],
    )
    if op is not None:
        safe(cam, setup, [op], "trace, right of the part's edges")
    # 2D Chamfer: a sketch's rectangle over the block's top edges cuts what the edges cut
    square = [(40, 30), (70, 30), (70, 50), (40, 50), (40, 30)]
    frame_ = sketch_of(
        doc,
        "Square",
        16,
        [Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)) for a, b in zip(square, square[1:])],
    )
    vee = core.make_tool("chamfer", 8)
    options = {"tool": vee, "passes": {"chamfer_width": 1.0, "chamfer_tip_offset": 0.5}}
    own = make(cam, setup, "chamfer2d", options, "chamfer, edges", [(body, e) for e in top])
    drawn = make(
        cam,
        setup,
        "chamfer2d",
        options,
        "chamfer, sketch",
        [(frame_, "Edge%d" % i) for i in range(1, 5)],
    )
    if own is not None and drawn is not None:
        a = safe(cam, setup, [own], "chamfer, edges", 1.1)
        b = safe(cam, setup, [drawn], "chamfer, sketch", 1.1)
        area = (at.x + 35, at.y + 25, at.x + 75, at.y + 55)
        more, less = higher(a, b, area, 0.05), higher(b, a, area, 0.05)
        _print(max(more[1], less[1]) < 0.15, "chamfer: sketch and edges alike", (more, less))
    op = make(
        cam,
        setup,
        "chamfer2d",
        core.merge(options, {"geometry": {"flip_side": True}}),
        "chamfer, sketch line",
        refs,
    )
    if op is not None:
        low, high, share, _ahead = beside(cam, op, corners, at)
        _print(abs(low - 0.5) < 0.1 and share == 0.0, "chamfer, sketch line: right", (low, share))


GROUPS = (("boundary", check_boundary), ("rest", check_rest), ("curves", check_curves))
