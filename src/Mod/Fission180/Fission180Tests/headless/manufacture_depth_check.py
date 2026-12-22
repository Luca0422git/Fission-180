# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE dialog by dialog, in real FreeCAD without a window (run by
Fission180Tests/unit/test_manufacture_depth_freecad.py): every operation with the options a
person with a small router or mill sets, each toolpath simulated and compared with the part
column by column: nothing cut into the part, no rapid move through material. Prints "depth
check BAD <what>" for every failed check and "depth check done <n>".
FISSION180_DEPTH_FILTER=open,sketch,... runs only those groups."""

import os
import traceback

import FreeCAD as App

from Fission180Tests.headless.manufacture_hunt_check import faces, make_doc, simulate

V = App.Vector
_count = [0]
_bad = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        _bad[0] += 1
    print(
        "depth check %s %s%s"
        % ("ok" if ok else "BAD", what, (" (%s)" % (detail,)) if not ok and detail != "" else ""),
        flush=True,
    )


def main():
    chosen = [w for w in os.environ.get("FISSION180_DEPTH_FILTER", "").split(",") if w]
    for name, check in GROUPS:
        if chosen and name not in chosen:
            continue
        try:
            check()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s raised %s" % (name, exc))
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
    print("depth check done %d" % _count[0], flush=True)


# -- helpers ------------------------------------------------------------------------------------
def bracket():
    """80 x 60 x 12: a pocket 30 x 20 x 6, a step 40 x 8 x 4 open at the back, a 16 mm through
    hole and a 12 mm blind one."""
    import Part

    s = Part.makeBox(80, 60, 12)
    s = s.cut(Part.makeBox(30, 20, 6, V(8, 8, 6)))
    s = s.cut(Part.makeCylinder(8, 12, V(60, 42, 0)))
    s = s.cut(Part.makeCylinder(6, 7, V(60, 15, 5)))
    s = s.cut(Part.makeBox(40, 8, 4, V(0, 52, 8)))
    return s.removeSplitter()


def flat_at(shape, z):
    return faces(shape, lambda f: abs(f.BoundBox.ZMin - z) < 1e-6 and f.BoundBox.ZLength < 1e-6)


def edges_at(shape, z, inside=None):
    return [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, 1)
        if abs(e.BoundBox.ZMin - z) < 1e-6
        and e.BoundBox.ZLength < 1e-6
        and (inside is None or inside.isInside(e.BoundBox.Center))
    ]


def removed_in(play, shape, bottom, area, side=3.0):
    """How much of the material over `area` (x0, y0, x1, y1 on the part) down to `bottom` is
    still there, mm3 (the stock: `side` round the part)."""
    import numpy

    stock = play.stock
    heights = numpy.array(stock.heights).reshape(stock.ny, stock.nx)
    cell = stock.cell
    x0, y0, x1, y1 = [int(round((c + side) / cell)) for c in area]
    top = shape.BoundBox.ZMax + 1.0
    want = stock.box[5] - (top - bottom)
    return float((heights[y0:y1, x0:x1] - want).clip(0).sum() * cell * cell)


def cut(cam, setup, kind, refs, options, what, gouge=0.02):
    """Make the operation, simulate it, check it against part and stock; (op, statistics,
    playback, comparison) or None when it was not made."""
    op = cam.add_operation(setup, kind, refs, options)
    errors = cam.generate([op])
    if errors:
        _print(False, what + ": made", errors)
        return None
    stats, play, compared = simulate(cam, setup, [op])
    _print(stats["collisions"] == 0, what + ": no rapid move through material", play.collisions[:2])
    gouges = compared["gouges"]
    _print(
        gouges["cells"] == 0 or gouges["deepest_mm"] <= gouge,
        what + ": nothing cut into the part",
        gouges,
    )
    return op, stats, play, compared


def radii(cam, op, centre, tool):
    """The radius each circle of the toolpath round `centre` leaves (its own + the tool's)."""
    from math import hypot

    out = set()
    for seg in cam.segments(op):
        for x, y, _z in seg.get("points") or [seg["to"]]:
            out.add(round(hypot(x - centre[0], y - centre[1]) + tool / 2.0, 3))
    return sorted(out)


# -- floors open on a side, rims, stock to leave -------------------------------------------------
def check_open():
    """Before: 2D Contour on a step's floor ran round its outside, through the wall behind it
    (4 mm deep); 2D Adaptive and 2D Pocket (by its edges) made nothing of a step; 2D Pocket left
    its corners; a contour picked at a pocket's rim went round the outside of the rim; Bore and
    Circular with Stock to Leave cut that much INTO the wall."""
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    shape = bracket()
    doc, body = make_doc(shape, "DepthOpen")
    shape = body.Shape
    setup = cam.create_setup(doc, {"stock": {"side": 3, "top": 1, "bottom": 0}})
    mill, small = core.make_tool("flat", 6), core.make_tool("flat", 3)
    step = [(body, f) for f in flat_at(shape, 8)]
    step_edges = [(body, e) for e in edges_at(shape, 8)]
    pocket = App.BoundBox(7.9, 7.9, -1, 38.1, 28.1, 99)
    rim = [(body, e) for e in edges_at(shape, 12, pocket)]
    _print(len(step) == 1 and len(step_edges) == 4 and len(rim) == 4, "picks", (step_edges, rim))
    area = (0.5, 52.5, 36.5, 59.5)  # (the corner the round tool leaves is not in it)
    deep = {"heights": {"bottom": {"from": "selection", "offset": -6.0}}}
    steps = {"multiple_depths": True, "stepdown": 2.0}
    for kind in ("pocket2d", "adaptive2d"):
        for refs, how in ((step, "its floor"), (step_edges, "its edges")):
            made = cut(
                cam,
                setup,
                kind,
                refs,
                {"tool": mill, "passes": {"stock_to_leave": False}},
                "%s of a step open at the side, by %s" % (kind, how),
            )
            if made:
                left = removed_in(made[2], shape, 8, area)
                _print(left < 1.0, "%s: the step is clean to its open side" % kind, left)
        made = cut(
            cam,
            setup,
            kind,
            rim,
            dict(deep, tool=mill, passes=dict(steps, stock_to_leave=False)),
            "%s of a pocket picked at its rim" % kind,
        )
        if made:
            left = removed_in(made[2], shape, 6, (12, 12, 34, 24))
            _print(left < 1.0, "%s: the pocket is empty" % kind, left)
    for refs, how in ((step, "floor"), (step_edges, "edges")):
        made = cut(
            cam,
            setup,
            "contour2d",
            refs,
            {"tool": mill, "passes": steps},
            "2D Contour of a step open at the side, by its " + how,
        )
        if made:
            wall = removed_in(made[2], shape, 8, (0.5, 52.3, 39.0, 53.5))
            _print(wall < 1.0, "2D Contour: along the step's wall", wall)
    made = cut(
        cam,
        setup,
        "contour2d",
        rim,
        dict(deep, tool=small, passes=steps),
        "2D Contour of a pocket picked at its rim",
    )
    if made:
        wall = removed_in(made[2], shape, 6, (12, 8.3, 34, 9.5))
        _print(wall < 1.0, "2D Contour: along the pocket's wall", wall)
    # Bore and Circular: the wall keeps the Stock to Leave, nothing stands in the middle
    holes = [(body, f) for f in faces(shape, lambda f: type(f.Surface).__name__ == "Cylinder")]
    for kind in ("bore", "circular"):
        for stock in (0.0, 0.5):
            made = cut(
                cam,
                setup,
                kind,
                holes,
                {
                    "tool": mill,
                    "passes": {"stock_to_leave": stock > 0, "radial_stock": stock, "pitch": 2},
                },
                "%s with %.1f mm of stock to leave" % (kind, stock),
            )
            if made is None:
                continue
            found = max(r for r in radii(cam, made[0], (20.0, 12.0), 6.0) if r < 9.0)
            _print(
                abs(found - (8.0 - stock)) < 0.01,
                "%s: the 16 mm hole is cut to %.1f mm" % (kind, 2 * (8.0 - stock)),
                2 * found,
            )
            left = removed_in(made[2], shape, 0, (57, 39, 63, 45))
            _print(left < 1.0, "%s: no pin is left in the middle" % kind, left)


# -- sketch curves, texts and the V-carve ----------------------------------------------------------
def poly(points):
    import Part

    return [Part.LineSegment(V(*a, 0), V(*b, 0)) for a, b in zip(points, points[1:] + points[:1])]


def sign():
    """A board 120 x 60 x 12 with a sketch on its top: an L with strokes 4 mm wide, a ring 7 mm
    wide, an open line with a round end, and a text."""
    import Part

    from fission180 import text

    doc, body = make_doc(Part.makeBox(120, 60, 12), "DepthSign")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = App.Placement(V(0, 0, 12), App.Rotation())
    curves = poly([(6, 6), (36, 6), (36, 10), (10, 10), (10, 36), (6, 36)])
    curves += [Part.Circle(V(100, 36, 0), V(0, 0, 1), r) for r in (15, 8)]
    curves += [Part.LineSegment(V(50, 5, 0), V(90, 5, 0))]
    curves += [Part.ArcOfCircle(Part.Circle(V(90, 8, 0), V(0, 0, 1), 3), -1.5707963267949, 0.0)]
    sketch.addGeometry(curves, False)
    doc.recompute()
    spec = text.default_spec()
    spec.update(text="Ag8", height=16.0, corner=(28.0, 16.0), width=52.0, frame_height=26.0)
    letters = text.make(sketch, spec)
    doc.recompute()
    return doc, body, sketch, letters


def in_areas(cam, setup, op, faces, half_angle, tip, limit):
    """Every point of a V-carve against the picked areas: how far the V stands out over the
    outline at the worst, and how much too shallow its deepest cut is."""
    import math

    import Part

    slope = math.tan(math.radians(half_angle))
    placement = cam.frame(setup).placement
    over, points = 0.0, 0
    reached = 0.0
    for seg in cam.segments(op):
        if seg["kind"] == "rapid":
            continue
        for x, y, z in seg["points"]:
            p = placement.multVec(V(x, y, z))
            down = 12.0 - p.z
            if down < 0.02:
                continue
            points += 1
            vertex = Part.Vertex(V(p.x, p.y, 12.0))
            inside = min(f.distToShape(vertex)[0] for f in faces) < 1e-4
            away = min(e.distToShape(vertex)[0] for f in faces for e in f.Edges)
            over = max(over, down * slope + tip - (away if inside else -away))
            reached = max(reached, down)
    return over, reached, points


def check_sketch():
    """Before: no operation took a sketch's curves ("Nothing is selected"), and Engrave ran the
    tip along the lines at one depth instead of carving the letters."""
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core
    from fission180 import manufacture_curves as curves

    doc, _body, sketch, letters = sign()
    setup = cam.create_setup(doc, {"stock": {"side": 3, "top": 1, "bottom": 0}})
    _print(
        curves.chain(sketch, "Edge3") == ["Edge%d" % i for i in range(1, 7)],
        "a click on one line takes the closed loop",
        curves.chain(sketch, "Edge3"),
    )
    _print(curves.chain(sketch, "Edge10") == ["Edge9", "Edge10"], "or the open run up to its ends")
    closed = [(sketch, "Edge%d" % i) for i in range(1, 9)]
    line = [(sketch, "Edge9"), (sketch, "Edge10")]
    words = [(letters, "")]
    vee, mill = core.make_tool("chamfer", 6), core.make_tool("flat", 3)

    def depth(offset):
        return {"bottom": {"from": "selection", "offset": offset}}

    def made(kind, refs, options, what, deepest):
        """A cut the person asked for goes into the board: as deep as asked, no deeper."""
        op = cam.add_operation(setup, kind, refs, options)
        errors = cam.generate([op])
        if errors:
            _print(False, what + ": made", errors)
            return None
        stats, play, compared = simulate(cam, setup, [op])
        _print(stats["collisions"] == 0, what + ": no rapid move in material", play.collisions[:2])
        found = compared["gouges"].get("deepest_mm") or 0.0
        _print(abs(found - deepest) < 0.05, what + ": %.1f mm deep" % deepest, found)
        return op, compared["gouges"].get("volume_mm3") or 0.0

    made("trace", line, {"tool": mill}, "Trace of an open line", 1.0)
    found = made(
        "pocket2d",
        closed,
        {"tool": mill, "heights": depth(-2.0)},
        "2D Pocket of an L and a ring",
        2.0,
    )
    if found:  # (the L 224 mm2, the ring 505.8 mm2, less the corners a 3 mm mill leaves)
        _print(
            abs(found[1] - 2.0 * (224.0 + 505.8)) < 40.0,
            "2D Pocket: the ring's middle stays",
            found[1],
        )
    made(
        "contour2d",
        closed,
        {"tool": mill, "heights": depth(-4.0)},
        "2D Contour of sketch loops",
        4.0,
    )
    made("slot", line[:1], {"tool": mill, "heights": depth(-2.0)}, "Slot along a sketch line", 2.0)
    op = cam.add_operation(setup, "pocket2d", line, {"tool": mill})
    errors = cam.generate([op])
    _print("no closed loop" in str(errors), "2D Pocket of an open line: refused with why", errors)
    op = cam.add_operation(setup, "engrave", line, {"tool": vee})
    errors = cam.generate([op])
    _print("closed outlines" in str(errors), "V-Carve of an open line: refused with why", errors)
    made(
        "engrave",
        line,
        {"tool": vee, "passes": {"v_carve": False}},
        "Engrave along an open line, V-Carve off",
        2.0,
    )

    # the V-carve against the outline itself, point by point
    shapes = curves.global_shape(letters).Faces
    areas = curves.Picked(12.0)
    areas.edges = [sketch.Shape.copy().Edges[i] for i in range(8)]
    for refs, faces, tool, options, what, deepest in (
        (words, shapes, vee, {}, "a text", None),
        (
            words,
            shapes,
            core.make_tool("chamfer", 6, taper_angle=30.0, tip_diameter=0.2),
            {"passes": {"multiple_depths": True, "stepdown": 0.5}},
            "a text, 60 degree bit with a flat tip, in steps",
            None,
        ),
        (
            closed,
            areas.areas(),
            core.make_tool("chamfer", 12),
            {"heights": depth(-6.0)},
            "an L and a ring, as deep as they are wide",
            3.5,
        ),
        (closed, areas.areas(), vee, {"heights": depth(-1.0)}, "the same, 1 mm at most", 1.0),
    ):
        op = cam.add_operation(setup, "engrave", refs, dict(options, tool=tool))
        errors = cam.generate([op])
        if errors:
            _print(False, "V-Carve of %s: made" % what, errors)
            continue
        stats, play, compared = simulate(cam, setup, [op])
        _print(stats["collisions"] == 0, "V-Carve of %s: no rapid move in material" % what)
        over, reached, points = in_areas(
            cam, setup, op, faces, tool["taper_angle"], tool["tip_diameter"] / 2.0, 0.0
        )
        _print(
            points > 50 and over < 0.015,
            "V-Carve of %s: the V ends on the outline, never past it" % what,
            (over, points),
        )
        if deepest is not None:
            _print(abs(reached - deepest) < 0.01, "and %.1f mm deep at most" % deepest, reached)
        wide = any("middle is left" in w for w in cam.result(op)["warnings"])
        _print(wide == (deepest == 1.0), "says when a middle is left standing", wide)
    # all of the L is carved: the volume of a V over it (45 degrees: the distance to the outline)
    ring = 2 * 3.14159265 * 11.5 * 12.25
    op = cam.operations(setup)[-2]
    volume = simulate(cam, setup, [op])[2]["gouges"]["volume_mm3"]
    ell = _volume_over(areas.areas(), lambda f: f.Area < 300)
    _print(
        abs(volume - ring - ell) < 0.06 * volume, "the whole stroke is carved", (volume, ring, ell)
    )
    # an edited sketch makes its toolpaths out of date, a saved Engrave of before stays a line
    op = cam.operations(setup)[0]
    _print(cam.state(op) == "valid", "up to date")
    sketch.movePoint(8, 2, V(92, 5, 0), False) if hasattr(sketch, "movePoint") else None
    sketch.moveGeometry(8, 2, V(92, 5, 0), False) if hasattr(sketch, "moveGeometry") else None
    doc.recompute()
    _print(cam.state(op) == "stale", "the sketch moved: the toolpath needs making again")
    from fission180 import bodies

    meta = bodies.load_meta(op, cam.OP_PROP)
    meta["kind"] = "engrave"
    meta["options"]["passes"].pop("v_carve", None)
    bodies.save_meta(op, cam.OP_PROP, meta)
    _print(
        cam.op_data(op)["options"]["passes"]["v_carve"] is False,
        "an Engrave saved before there was a V-carve follows its lines",
    )


def _volume_over(faces, wanted, step=0.05):
    """The volume under a 45 degree V over the faces: the distance to the outline, summed."""
    import numpy

    from fission180 import manufacture_vcarve as vcarve

    total = 0.0
    for face in faces:
        if not wanted(face):
            continue
        starts, ends = vcarve._outline(face, 0.005)
        box = face.BoundBox
        for y in numpy.arange(box.YMin + step / 2, box.YMax, step):
            row = [(x, y) for x in numpy.arange(box.XMin + step / 2, box.XMax, step)]
            away = vcarve.distances(row, starts, ends)
            for (x, _y), d in zip(row, away):
                if (x < 10 and y < 36) or y < 10:  # (the L itself)
                    total += float(d) * step * step
    return total


# -- presets and the setup's machine ---------------------------------------------------------------
def check_speeds():
    """Before: one set of speeds for every stock and machine: 6 mm in aluminium figures for
    softwood too, and 24 000 rpm for a machine that turns at 10 000."""
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc, _body, sketch, _letters = sign()
    setup = cam.create_setup(doc, {"machine": {"kind": "engraver"}})
    machine = cam.setup_options(setup)["machine"]
    _print(machine["max_spindle"] == 10000.0, "the machine's usual limits", machine)
    line = [(sketch, "Edge9"), (sketch, "Edge10")]
    op = cam.add_operation(
        setup, "trace", line, {"tool": core.make_tool("flat", 3, preset="softwood")}
    )
    errors = cam.generate([op])
    speeds = core.feeds(cam.op_data(op)["options"])
    _print(not errors and not cam.result(op)["warnings"], "made without a word", errors)
    _print(
        speeds["spindle_speed"] <= 10000 and max(speeds["cutting_feed"], 0) <= 1000,
        "inside the machine's reach",
        speeds,
    )
    typed = {"feeds": {"spindle_speed": 18000.0}}
    cam.update_operation(op, options=core.merge(cam.op_data(op)["options"], typed))
    cam.generate([op])
    said = " ".join(cam.result(op)["warnings"])
    _print("18000 rpm" in said and "10000 rpm" in said, "typed beyond it: told", said)
    _print(cam.state(op) == "valid", "up to date")
    cam.update_setup(setup, {"machine": {"kind": "router"}})
    _print(cam.state(op) == "valid", "another machine moves no toolpath")
    _print(cam.setup_options(setup)["machine"]["max_spindle"] == 30000.0, "its own limits")

    # the AI's tools: a preset, a machine, a sketch
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, args):
        answer = headless.call(tool, args, host)
        return not answer["is_error"], answer["text"]

    done, text = call("cam_setup", {"machine": {"kind": "mill", "max_feed": 500}})
    _print(done, "AI: a setup with a machine", text[:300])
    fresh = cam.setups(doc)[-1]
    _print(cam.setup_options(fresh)["machine"]["max_feed"] == 500.0, "AI: its limits kept")
    done, text = call(
        "cam_operation",
        {
            "kind": "engrave",
            "sketch": sketch.Label,
            "tool": {"type": "chamfer", "diameter": 6, "preset": "hardwood"},
            "options": {"passes": {"v_carve": False}},
        },
    )
    _print(done, "AI: Engrave a sketch", text[:400])
    if done:
        tool = cam.op_data(cam.operations(fresh)[-1])["options"]["tool"]
        _print(
            tool["preset"] == "hardwood" and tool["cutting"]["spindle_speed"] <= 3000,
            "AI: preset and machine",
            tool["cutting"],
        )


# -- roughing and finishing passes, even steps, rest machining -------------------------------------
def tray():
    """80 x 60 x 12: a pocket 50 x 40 x 6 with 2 mm corners and an island 14 x 10 in it."""
    import Part

    hole = Part.makeBox(50, 40, 6, V(8, 10, 6))
    hole = hole.makeFillet(2, [e for e in hole.Edges if e.BoundBox.ZLength > 5])
    hole = hole.cut(Part.makeBox(14, 10, 6, V(20, 24, 6)))
    return Part.makeBox(80, 60, 12).cut(hole).removeSplitter()


def walls_cut(cam, setup, op, wire, tool, top=12.0):
    """[(depth, stock left on the wall)] in the order the walls of `wire` were passed: along its
    straight parts, from every cutting move that stays level."""
    import Part

    placement = cam.frame(setup).placement
    out = []
    for seg in cam.segments(op):
        if seg["kind"] != "cut" or seg["length"] < 6.0:
            continue
        a, b = (placement.multVec(V(*p)) for p in (seg["points"][0], seg["points"][-1]))
        if abs(a.z - b.z) > 1e-6:
            continue
        mid = (a + b) / 2.0
        level = wire.BoundBox.ZMin
        away = [
            wire.distToShape(Part.Vertex(V(p.x, p.y, level)))[0]
            for p in (a * 0.7 + b * 0.3, mid, a * 0.3 + b * 0.7)
        ]
        if max(away) - min(away) > 1e-3:
            continue  # (not along a wall)
        row = (round(top - mid.z, 3), round(away[1] - tool / 2.0, 3))
        if not out or out[-1] != row:
            out.append(row)
    return out


def check_passes():
    """Before: finishing passes at every step only, no roughing passes round a contour, a last
    step of any thickness, no finishing in a pocket and no way to machine only its corners."""
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc, body = make_doc(tray(), "DepthPasses")
    shape = body.Shape
    setup = cam.create_setup(doc, {"stock": {"side": 10, "top": 1, "bottom": 0}})
    six = core.make_tool("flat", 6, flute_length=20)
    floor = [(body, f) for f in flat_at(shape, 6)]
    under = [(body, f) for f in flat_at(shape, 0)]
    steps = {"multiple_depths": True, "stepdown": 5}
    outline = shape.getElement(under[0][1]).OuterWire

    passes = dict(
        steps,
        roughing_passes=True,
        roughing_stepover=2.5,
        roughing_count=2,
        finishing_passes=1,
        finishing_stepover=0.4,
        finish_final=True,
        repeat_finish=True,
        even_stepdowns=True,
    )
    found = cut(
        cam, setup, "contour2d", under, {"tool": six, "passes": passes}, "2D Contour, all passes"
    )
    if found:
        rows = walls_cut(cam, setup, found[0], outline, 6.0)
        levels = [round(13.0 * i / 3.0 - 1.0, 3) for i in (1, 2, 3)]  # (13 mm of stock, 3 steps)
        rough = [(z, off) for z in levels for off in (5.4, 2.9, 0.4)]
        near = len(rows) >= 10 and all(
            abs(a[0] - b[0]) < 0.01 and abs(a[1] - b[1]) < 0.01 for a, b in zip(rows, rough)
        )
        _print(near, "roughed from outside in, in three even steps, 0.4 mm left", rows)
        _print(
            all(abs(z - 12.0) < 1e-3 and abs(off) < 1e-3 for z, off in rows[9:]) and rows[9:],
            "then finished at the full depth only",
            rows[9:],
        )
        whole = sum(
            s["length"]
            for s in cam.segments(found[0])
            if s["kind"] == "cut"
            and abs(s["points"][0][2] - s["points"][-1][2]) < 1e-6
            and s["points"][0][2] < -12.99
        )
        # (at the last depth: three roughing rounds, the finishing one and it once more)
        _print(whole > 5 * 2 * (80 + 60), "and once more (Repeat Finishing Pass)", whole)
        _print(
            removed_in(found[2], shape, 0.5, (-6.0, 3.0, -1.0, 57.0), 10.0) < 1.0,
            "2D Contour: the slot is as wide as asked",
        )

    # the plain contour stays as it was
    found = cut(cam, setup, "contour2d", under, {"tool": six, "passes": steps}, "2D Contour, plain")
    if found:
        rows = walls_cut(cam, setup, found[0], outline, 6.0)
        _print(
            [r[0] for r in rows] == [4.0, 9.0, 12.0] and max(r[1] for r in rows) < 1e-3,
            "plain: 5, 5 and 3 mm steps on the wall",
            rows,
        )

    # a pocket with an island, its walls finished
    face = shape.getElement(floor[0][1])
    rim, island = face.OuterWire, [w for w in face.Wires if not w.isSame(face.OuterWire)][0]
    four = core.make_tool("flat", 4)
    passes = dict(
        steps, stepdown=2.5, finishing_passes=2, finishing_stepover=0.3, finish_final=True
    )
    found = cut(
        cam, setup, "pocket2d", floor, {"tool": four, "passes": passes}, "2D Pocket, finished"
    )
    if found:
        op, _stats, play, _compared = found
        for wire, what in ((rim, "walls"), (island, "the island's walls")):
            rows = [r for r in walls_cut(cam, setup, op, wire, 4.0) if r[1] < 0.65]
            near = [abs(off - 0.6) < 0.01 for _z, off in rows[:-2]]
            _print(near and all(near), "0.6 mm left on %s by the clearing" % what, rows)
            _print(
                [z for z, _o in rows[-2:]] == [6.0, 6.0]
                and [abs(o - w) < 0.01 for (_z, o), w in zip(rows[-2:], (0.3, 0.0))] == [True] * 2,
                "two passes on %s, at the full depth" % what,
                rows,
            )
        left = removed_in(play, shape, 6.0, (8.6, 10.6, 19.4, 49.4), 10.0)
        _print(left < 1.0, "2D Pocket, finished: the floor is clear", left)

    # the corners a 12 mm tool leaves, with a 4 mm one
    big = core.make_tool("flat", 12)
    first = cam.add_operation(setup, "pocket2d", floor, {"tool": big})
    options = {"tool": four, "geometry": {"rest": True, "rest_diameter": 12.0}}
    found = cut(cam, setup, "pocket2d", floor, options, "Rest Machining")
    plain = cut(cam, setup, "pocket2d", floor, {"tool": four}, "2D Pocket, all of it")
    errors = cam.generate([first])
    if found and plain and not errors:
        length = cam.result(found[0])["stats"]["cut_length"]
        whole = cam.result(plain[0])["stats"]["cut_length"]
        _print(length < 0.6 * whole, "only where the big tool did not reach", (length, whole))
        stats, play, compared = simulate(cam, setup, [first, found[0]])
        _print(
            stats["collisions"] == 0 and compared["gouges"]["cells"] == 0, "both together: clean"
        )
        left = removed_in(play, shape, 6.0, (8.0, 10.0, 58.0, 50.0), 10.0)
        alone = removed_in(plain[2], shape, 6.0, (8.0, 10.0, 58.0, 50.0), 10.0)
        _print(abs(left - alone) < 3.0, "nothing is left between the two", (left, alone))

    # the ways down: one ramp a depth, whichever kind, and none where the tool already was
    def ramps(op):
        """How many times the tool goes down on a slope."""
        kinds = [s["kind"] for s in cam.segments(op) if s["length"] > 1e-6]
        return sum(1 for a, b in zip([None] + kinds, kinds) if b == "lead" and a != "lead")

    for ramp in ("helix", "zigzag", "profile"):
        for keep in (True, False):
            what = "2D Pocket, %s, Keep Tool Down %s" % (ramp, "on" if keep else "off")
            options = {
                "tool": four,
                "passes": {"multiple_depths": True, "stepdown": 3.0, "even_stepdowns": True},
                "linking": {"ramp": ramp, "keep_down": keep, "ramp_angle": 5.0},
            }
            found = cut(cam, setup, "pocket2d", floor, options, what)
            if found:
                _print(ramps(found[0]) == 3, "one ramp for each of three depths", ramps(found[0]))
                left = removed_in(found[2], shape, 6.0, (8.0, 10.0, 58.0, 50.0), 10.0)
                _print(abs(left - alone) < 1.0, "all of the floor", (left, alone))
                if keep:
                    lifts = [s for s in cam.segments(found[0]) if s["kind"] == "rapid"]
                    _print(len(lifts) < 45, "few lifts", len(lifts))
    options = {"tool": six, "geometry": {"rest": True, "rest_diameter": 6.0}}
    errors = cam.generate([cam.add_operation(setup, "pocket2d", floor, options)])
    _print("smaller tool" in str(errors), "Rest Machining with no smaller tool: told", errors)
    check_narrow(cam, core)


def check_narrow(cam, core):
    """A slot hardly wider than the tool: no helix fits, the tool ramps along the round."""
    import Part

    long = Part.makeBox(40, 6.6, 6, V(10, 10, 6)).fuse(Part.makeBox(16, 16, 6, V(50, 5, 6)))
    doc, body = make_doc(Part.makeBox(80, 30, 12).cut(long).removeSplitter(), "DepthNarrow")
    setup = cam.create_setup(doc, {"stock": {"side": 2, "top": 1, "bottom": 0}})
    refs = [(body, f) for f in flat_at(body.Shape, 6)]
    tool = {"tool": core.make_tool("flat", 6)}
    for ramp in ("helix", "zigzag"):
        options = dict(tool, linking={"ramp": ramp, "ramp_angle": 5.0})
        found = cut(cam, setup, "pocket2d", refs, options, "a pocket with a narrow arm, " + ramp)
        if found:
            left = removed_in(found[2], body.Shape, 6.0, (14.0, 10.5, 60.0, 16.1), 2.0)
            _print(left < 1.0, "its arm is cut too", left)
            sloped = [
                abs(s["points"][0][2] - s["points"][-1][2]) / s["length"]
                for s in cam.segments(found[0])
                if s["kind"] in ("lead", "plunge")
                and s["length"] > 0.3
                and s["points"][0][2] < 1e-3
            ]
            _print(
                max(sloped or [1.0]) < 0.12, "never straight down in material", max(sloped or [0])
            )


# -- ramps along the path ---------------------------------------------------------------------------
def steepest(cam, op):
    """The steepest way down that cuts, as height over length (1.0: straight down)."""
    return max(
        [
            abs(s["points"][0][2] - s["points"][-1][2]) / s["length"]
            for s in cam.segments(op)
            if s["kind"] in ("lead", "plunge")
            and s["length"] > 1e-3
            and s["points"][-1][2] < s["points"][0][2] - 1e-6
            and s["points"][0][2] < 1e-3
        ]
        or [0.0]
    )


def check_ramps():
    """Before: FreeCAD's ramp round a cylinder went down at 45 degrees with 3 asked, Slot and
    Trace had no ramp (a flat end mill straight down into the material)."""
    import math

    import Part

    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    slope = math.tan(math.radians(3.0)) * 1.02
    doc, body = make_doc(Part.makeCylinder(20, 10, V(30, 30, 0)), "DepthRamps")
    setup = cam.create_setup(doc, {"stock": {"side": 8, "top": 1, "bottom": 0}})
    refs = [(body, f) for f in flat_at(body.Shape, 0)]
    for ramp in ("helix", "profile", "zigzag"):
        linking = {"ramp": ramp, "ramp_angle": 3.0, "lead_in": False, "lead_out": False}
        options = {
            "tool": core.make_tool("flat", 6),
            "linking": linking,
            "passes": {"multiple_depths": True, "stepdown": 4.0},
        }
        found = cut(cam, setup, "contour2d", refs, options, "a round contour, " + ramp)
        if found:
            _print(steepest(cam, found[0]) < slope, "down at 3 degrees", steepest(cam, found[0]))
    App.closeDocument(doc.Name)

    doc, _body, sketch, _letters = sign()
    setup = cam.create_setup(doc, {"stock": {"side": 3, "top": 1, "bottom": 0}})
    mill = core.make_tool("flat", 3)
    heights = {"bottom": {"from": "selection", "offset": -4.0}}
    steps = {"multiple_depths": True, "stepdown": 2.0}
    line, ring = [(sketch, "Edge9")], [(sketch, "Edge7")]
    for kind, picks, linking, what in (
        ("slot", line, None, "Slot, as it comes"),
        ("slot", line, "profile", "Slot, profile"),
        ("trace", line, "zigzag", "Trace, a line, zig-zag"),
        ("trace", ring, "zigzag", "Trace, a ring, zig-zag"),
        ("trace", ring, "profile", "Trace, a ring, profile"),
    ):
        options = {"tool": mill, "heights": heights, "passes": steps}
        options["linking"] = dict({"ramp_angle": 3.0}, **({"ramp": linking} if linking else {}))
        op = cam.add_operation(setup, kind, picks, options)
        errors = cam.generate([op])
        _print(not errors, what + ": made", errors)
        if errors:
            continue
        stats, _play, compared = simulate(cam, setup, [op])
        _print(stats["collisions"] == 0, what + ": no rapid move in material")
        deep = compared["gouges"].get("deepest_mm") or 0.0
        _print(abs(deep - 4.0) < 0.05, what + ": as deep as asked", deep)
        _print(steepest(cam, op) < slope, what + ": down at 3 degrees", steepest(cam, op))


GROUPS = (
    ("open", check_open),
    ("sketch", check_sketch),
    ("speeds", check_speeds),
    ("passes", check_passes),
    ("ramps", check_ramps),
)
