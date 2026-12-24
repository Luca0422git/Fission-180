# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sixty big changes to an early step, and what the later steps keep (gap G-04; real FreeCAD,
no window; run by Fission180Tests/unit/test_edits_kept_freecad.py).

    freecadcmd -c "from Fission180Tests.headless import edits_kept_check as c; c.main()"
    FISSION180_EDITS=plate_wide,shaft_thick   only these

Every case builds a part (`build(p)`: the steps for the values p), makes one change the way a
dialog or the sketch does, and is compared with the same part built from the start with the new
values: no red step, the same volume, area and middle. So what is expected comes from building the
part, not from the code that finds elements again. CASES came first (5 of 30 lost something before
lineage.py and some_picks.py); SECOND was written once they passed, to see that the rule holds
for parts it was not made on (7 of 30 before, none after). Prints "edits kept BAD <case>: <why>" for every
case that lost something and "edits kept done <n> lost <k>" at the end.
"""

import itertools
import math
import os
import tempfile
import traceback

import FreeCAD as App
import Part

V = App.Vector
UP, X, Y = [0, 0, 1], [1, 0, 0], [0, 1, 0]
DOWN, BACK = [0, 0, -1], [0, -1, 0]


# -- the clicks -----------------------------------------------------------------------------------
def at(**where):
    return [{"axis": a, "value": v} for a, v in where.items()]


def edge(count=1, **where):
    return {"at": at(**where), "count": count}


def line(parallel, count=1, **where):
    spec = {"type": "line", "parallel": parallel, "count": count}
    if where:
        spec["at"] = at(**where)
    return spec


def circle(r, count=1, **where):
    spec = {"type": "circle", "radius": r, "count": count}
    if where:
        spec["at"] = at(**where)
    return spec


def face(normal, count=1, **where):
    spec = {"type": "plane", "normal": normal, "count": count}
    if where:
        spec["at"] = at(**where)
    return spec


def sketch(name, plane, geometry, offset=0, on=None):
    step = {"op": "sketch", "id": name, "plane": plane, "geometry": geometry}
    if offset:
        step["offset"] = offset
    if on:
        step["face"] = on
    return step


def rect(name, *corners):
    return {"rect": list(corners), "name": name}


def disc(name, x, y, r):
    return {"circle": [x, y, r], "name": name}


def extrude(name, profile, distance, operation="join", **more):
    return dict(
        {"op": "extrude", "id": name, "profile": profile, "distance": distance,
         "operation": operation}, **more
    )  # fmt: skip


def fillet(name, edges, r):
    return {"op": "blend_fillet", "id": name, "edges": edges, "radius": r}


def chamfer(name, edges, d):
    return {"op": "blend_chamfer", "id": name, "edges": edges, "distance": d}


# -- the changes ----------------------------------------------------------------------------------
def dims(target, **values):
    """Dimensions of a sketch typed anew ("base_width": base.width)."""

    def change(b, _p):
        for name, value in values.items():
            value = "%r mm" % float(value)
            b.objects[target].setDatum(name.replace("_", ".", 1), App.Units.Quantity(value))

    return change


def edit_extrude(target, **options):
    """What OK in the Extrude dialog does."""

    def change(b, _p):
        from fission180 import extrude as ex

        feature = b.objects[target]
        profile, now = ex.read(feature)
        now.update(options)
        b.objects[target] = ex.update(feature, profile, now) or feature

    return change


def prop(target, **values):
    def change(b, _p):
        for name, value in values.items():
            setattr(b.objects[target], name, value)

    return change


def step(**what):
    return lambda b, _p: b.run(dict(what))


def move_corners(target, moves):
    """Corners of a polyline dragged: {(x, y): (x, y)}."""

    def change(b, _p):
        s = b.objects[target]
        geos = list(s.Geometry)

        def moved(point):
            for old, new in moves.items():
                if (point - V(old[0], old[1], 0)).Length < 1e-6:
                    return V(new[0], new[1], 0)
            return point

        for geo in geos:
            a, z = moved(geo.StartPoint), moved(geo.EndPoint)
            geo.StartPoint, geo.EndPoint = V(-1e4, -1e4, 0), z
            geo.StartPoint = a
        s.Geometry = geos

    return change


def redraw_line(target, a, z, *between):
    """The straight line from `a` to `z` made to run through `between` (a notch), as drawing the
    new lines and trimming the old one does: the old line is its first piece."""

    def change(b, _p):
        s = b.objects[target]
        ends = [V(a[0], a[1], 0), V(z[0], z[1], 0)]
        for i in reversed(range(len(s.Constraints))):
            s.delConstraint(i)
        geos = list(s.Geometry)
        points = [ends[0]] + [V(x, y, 0) for x, y in between] + [ends[1]]
        for geo in geos:
            if all(min((e - q).Length for q in (geo.StartPoint, geo.EndPoint)) < 1e-6 for e in ends):
                geo.StartPoint, geo.EndPoint = points[0], points[1]
                break
        else:
            raise ValueError("no line there")
        s.Geometry = geos
        for p, q in zip(points[1:], points[2:]):
            s.addGeometry(Part.LineSegment(p, q), False)

    return change


def draw_circle(target, x, y, r):
    def change(b, _p):
        b.objects[target].addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), r), False)

    return change


def erase_circle(target, x, y):
    def change(b, _p):
        s = b.objects[target]
        for i, geo in enumerate(s.Geometry):
            if hasattr(geo, "Center") and (geo.Center - V(x, y, 0)).Length < 1e-6:
                s.delGeometry(i)
                return
        raise ValueError("no circle there")

    return change


# -- the parts ------------------------------------------------------------------------------------
def plate(p):
    """A mounting plate: rounded, a boss with a rounded rim, a countersunk hole, a pin on the
    side, a bevel along the front."""
    w, d, h = p.get("w", 80), p.get("d", 50), p.get("h", 12)
    x, r = p.get("x", 20), p.get("r", 6)
    z0 = p.get("z0", 0)
    top = z0 + h
    outline = [rect("base", 0, 0, w, d)]
    if "outline" in p:
        outline = [{"polyline": p["outline"]}]
    if "bore" in p:
        outline.append({"circle": p["bore"]})
    first = extrude("e1", "s1", h, "new_body", taper=p.get("taper", 0.0))
    if z0:
        first["direction"] = "symmetric"
    corners = p.get("corners", [(0, 0), (w, 0), (w, d), (0, d)])
    return [
        sketch("s1", "XY", outline),
        first,
        fillet("f1", {"any_of": [line(UP, x=a, y=b) for a, b in corners]}, 4),
        sketch("s2", "XY", [disc("b", x, 25, r)], top, face(UP, z=top)),
        extrude("e2", "s2", 15),
        fillet("f2", circle(r, z=top + 15), 1.5),
        {"op": "hole_at", "id": "h1", "face": face(UP, z=top), "at": [60, 25, top],
         "extent": "all", "diameter": 7},
        chamfer("c1", circle(3.5, z=top), 0.5),
        sketch("s3", "YZ", [disc("p", 25, 6, 2)], w, face(X, x=w)),
        extrude("e3", "s3", 5),
        chamfer("c2", line(X, p.get("fronts", 1), y=0, z=top), 1),
    ]  # fmt: skip


def box(p):
    """An electronics box: rounded, shelled, a standoff on the floor, a slot in the front wall, a
    rounded mouth."""
    w, d, h, t = p.get("w", 100), p.get("d", 60), p.get("h", 30), p.get("t", 2)
    steps = [
        sketch("s1", "XY", [rect("base", 0, 0, w, d)]),
        extrude("e1", "s1", h, "new_body"),
    ]
    if p.get("rounds", True):
        steps.append(fillet("f1", line(UP, 4), p.get("r", 5)))
    steps += [
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=h), "inside": t},
        sketch("s2", "XY", [disc("post", 30, 30, 4)], t, face(UP, z=t)),
        extrude("e2", "s2", 10),
        chamfer("c1", circle(4, z=t + 10), 0.5),
        sketch("s3", "XZ", [rect("slot", 40, 12, 60, 18)], 0, face(BACK, y=0)),
        extrude("e3", "s3", 8, "cut", flip=True),
        fillet("f2", line(BACK, 4, y=t / 2.0), 1.5),
    ]
    return steps


def bracket(p):
    """An L bracket: the inner corner rounded, a hole in each leg, the ends rounded."""
    a, b, t, d = p.get("a", 60), p.get("b", 50), p.get("t", 5), p.get("d", 40)
    pts = [[0, 0], [a, 0], [a, t], [t, t], [t, b], [0, b]]
    return [
        sketch("s1", "XZ", [{"polyline": pts}]),
        extrude("e1", "s1", d, "new_body", flip=True),
        fillet("f1", line(Y, x=t, z=t), 4),
        fillet("f2", line(UP, 2, x=a, z=t / 2.0), 6),
        sketch("s2", "XY", [disc("m", 35, 20, 3)], t, face(UP, z=t)),
        extrude("e2", "s2", 40, "cut", flip=True),
        sketch("s3", "YZ", [disc("n", 20, 35, 3)], t, face(X, x=t)),
        extrude("e3", "s3", 40, "cut", flip=True),
        chamfer("c1", circle(3, x=t), 1),
        chamfer("c2", circle(3, z=t), 1),
        fillet("f3", line(X, 2, z=b), 6),
    ]


def shaft(p):
    """A stepped shaft: rounded shoulder, bevelled ends, a flat with a blind hole in it."""
    r1, r2, l1, l2 = p.get("r1", 15), p.get("r2", 9), p.get("l1", 30), p.get("l2", 40)
    pts = [[0, 0], [r1, 0], [r1, l1], [r2, l1], [r2, l1 + l2], [0, l1 + l2]]
    end = l1 + l2
    return [
        sketch("s1", "XZ", [{"polyline": pts}]),
        {"op": "sf_revolve", "id": "r1", "profile": "s1", "axis": "Z", "type": "full",
         "operation": "new_body"},
        fillet("f1", circle(r2, z=l1), 2),
        chamfer("c1", circle(r2, z=end), 1),
        chamfer("c2", circle(r1, z=0), 1),
        sketch("s2", "XY", [disc("bore", 0, 0, 4)], end, face(UP, z=end)),
        extrude("e2", "s2", 20, "cut", flip=True),
        fillet("f2", circle(4, z=end), 0.5),
    ]  # fmt: skip


def rail(p):
    """A rail with a row of pins; the first pin's rim is rounded, a plate end bevelled, and a hole
    drilled in the last wall."""
    n, gap, w = p.get("n", 4), p.get("gap", 20), p.get("w", 160)
    return [
        sketch("s1", "XY", [rect("base", 0, 0, w, 30)]),
        extrude("e1", "s1", 8, "new_body"),
        sketch("s2", "XY", [disc("pin", 10, 15, 4)], 8, face(UP, z=8)),
        extrude("e2", "s2", 10),
        {"op": "rectangular_pattern", "id": "p1", "features": ["e2"], "direction": "X",
         "quantity": n, "distance": gap, "distribution": "spacing"},
        fillet("f1", circle(4, x=10, z=18), 1),
        chamfer("c1", line(Y, x=w, z=8), 2),
        fillet("f2", circle(4, x=10 + gap, z=18), 1),
        sketch("s3", "XZ", [disc("h", 10, 4, 2)], 0, face(BACK, y=0)),
        extrude("e3", "s3", 100, "cut", flip=True),
    ]  # fmt: skip


def wheel(p):
    """A flange with a ring of holes, one of them bevelled, a hub and its rounds."""
    n, r = p.get("n", 6), p.get("r", 40)
    return [
        sketch("s1", "XY", [disc("rim", 0, 0, r)]),
        extrude("e1", "s1", p.get("h", 8), "new_body"),
        sketch("s2", "XY", [disc("bolt", 28, 0, 3)]),
        extrude("e2", "s2", 100, "cut"),
        {"op": "circular_pattern", "id": "p1", "features": ["e2"], "axis": "Z", "quantity": n},
        sketch("s3", "XY", [disc("hub", 0, 0, 12)], p.get("h", 8), face(UP, z=p.get("h", 8))),
        extrude("e3", "s3", 20),
        fillet("f1", circle(12, z=p.get("h", 8)), 3),
        chamfer("c1", circle(3, x=28, z=p.get("h", 8)), 1),
        fillet("f2", circle(r, 2), 1),
    ]


def posts(p):
    """Four posts from one sketch on a plate, each rim rounded by itself; the plate is bevelled."""
    places = p.get("places", [(15, 15), (65, 15), (15, 45), (65, 45)])
    d = p.get("d", 60)
    more = [q for q in places if q not in ((15, 15), (65, 15), (15, 45), (65, 45))]
    steps = [
        sketch("s1", "XY", [rect("base", 0, 0, 80, d)]),
        extrude("e1", "s1", 6, "new_body"),
        sketch("s2", "XY", [disc("p%d" % i, x, y, p.get("r", 5)) for i, (x, y) in
                            enumerate(places)], 6, face(UP, z=6)),
        extrude("e2", "s2", 20),
    ]  # fmt: skip
    for i, (x, y) in enumerate(places):
        if (x, y) not in more:
            steps.append(fillet("f%d" % i, circle(p.get("r", 5), x=x, y=y, z=26), 1 + x / 65.0 / 4 + y / 45.0 / 2))
    return steps + [
        sketch("s3", "XY", [disc("bore", 65, 45, 2)], 26, face(UP, x=65, y=45, z=26)),
        extrude("e3", "s3", 50, "cut", flip=True),
    ]


def funnel(p):
    """A loft between two rectangles, its uprights rounded, a neck on its top."""
    a, b, h = p.get("a", 40), p.get("b", 24), p.get("h", 30)
    return [
        sketch("s1", "XY", [{"center_rect": [0, 0, a, a], "name": "low"}]),
        sketch("s2", "XY", [{"center_rect": [0, 0, b, b], "name": "high"}], h),
        {"op": "sf_loft", "id": "l1", "profiles": [{"profile": "s1"}, {"profile": "s2"}],
         "operation": "new_body"},
        sketch("s3", "XY", [disc("neck", 0, 0, 6)], h, face(UP, z=h)),
        extrude("e1", "s3", 12),
        chamfer("c1", circle(6, z=h + 12), 1),
        fillet("f1", circle(6, z=h), 1.5),
        fillet("f2", line(X, 2, z=0), 1),
    ]  # fmt: skip


def _cut_slot(b, _p):
    """A slot milled across the plate with the marker rolled back behind the first extrude."""
    from fission180 import timeline_ops

    b.run({"op": "roll", "after": "e1"})
    for one in SLOT:
        b.run(one)
    b.run({"op": "roll", "end": True})
    timeline_ops.recompute(b.doc)


SLOT = [
    sketch("sx", "XY", [rect("slot", 38, -5, 46, 55)], 12),
    extrude("ex", "sx", 5, "cut", flip=True),
]


def slotted(p):
    steps = plate(p)
    return steps[:2] + SLOT + steps[2:]


def _slot_fresh(p):
    steps = slotted(dict(p, fronts=2))
    # the plate's top is two faces there and its front edge two edges: the ones clicked
    for s in steps:
        if s.get("id") == "s2":
            s.pop("face")
        if s.get("id") == "h1":
            s["face"] = face(UP, x="max", z=12)
    return steps


CORNER = [[0, 0], [80, 0], [80, 30], [60, 50], [0, 50]]
NOTCH = [[0, 0], [30, 0], [30, 8], [45, 8], [45, 0], [80, 0], [80, 50], [0, 50]]

# (name, the part, its values, the change, the values it has then[, the fresh part if another])
CASES = [
    ("plate_wide", plate, {}, dims("s1", base_width=200), {"w": 200}),
    ("plate_deep", plate, {}, dims("s1", base_height=150), {"d": 150}),
    ("plate_thick", plate, {}, edit_extrude("e1", distance=60.0), {"h": 60}),
    ("plate_thin", plate, {"h": 40}, edit_extrude("e1", distance=10.0), {"h": 10}),
    ("plate_symmetric", plate, {}, edit_extrude("e1", direction="symmetric", distance=40.0), {"z0": -20, "h": 40}),
    ("plate_corner_cut", plate, {"outline": [[0, 0], [80, 0], [80, 50], [0, 50]]},
     None, {"outline": CORNER, "corners": [(0, 0), (80, 0), (0, 50)]}),
    ("plate_notch", plate, {"outline": [[0, 0], [80, 0], [80, 50], [0, 50]]},
     redraw_line("s1", (0, 0), (80, 0), *NOTCH[1:5]), {"outline": NOTCH, "fronts": 2}),
    ("plate_bore", plate, {}, draw_circle("s1", 42, 38, 5), {"bore": [42, 38, 5]}),
    ("plate_boss_moved", plate, {}, dims("s2", b_x=42), {"x": 42}),
    ("plate_boss_big", plate, {}, dims("s2", b_diameter=36), {"r": 18}),
    ("plate_all_sizes", plate, {}, dims("s1", base_width=240, base_height=130),
     {"w": 240, "d": 130}),
    ("plate_slot_before", plate, {}, _cut_slot, {}, _slot_fresh),
    ("box_wide", box, {}, dims("s1", base_width=220), {"w": 220}),
    ("box_tall", box, {}, edit_extrude("e1", distance=90.0), {"h": 90}),
    ("box_thick_walls", box, {}, step(op="sf_shell_edit", target="sh", set={"inside": 6}),
     {"t": 6}),
    ("box_rounder", box, {}, step(op="blend_edit", target="f1", set={"radius": 20}), {"r": 20}),
    ("box_rounds_deleted", box, {}, step(op="delete", target="f1"), {"rounds": False}),
    ("bracket_long", bracket, {},
     move_corners("s1", {(60, 0): (150, 0), (60, 5): (150, 5), (5, 50): (5, 125),
                         (0, 50): (0, 125)}), {"a": 150, "b": 125}),
    ("bracket_thick", bracket, {},
     move_corners("s1", {(60, 5): (60, 15), (5, 5): (15, 15), (5, 50): (15, 50)}), {"t": 15}),
    ("bracket_deep", bracket, {}, edit_extrude("e1", distance=-130.0), {"d": 130}),
    ("shaft_thick", shaft, {},
     move_corners("s1", {(15, 0): (45, 0), (15, 30): (45, 30), (9, 30): (30, 30),
                         (9, 70): (30, 70)}), {"r1": 45, "r2": 30}),
    ("shaft_long", shaft, {},
     move_corners("s1", {(15, 30): (15, 100), (9, 30): (9, 100), (9, 70): (9, 250),
                         (0, 70): (0, 250)}), {"l1": 100, "l2": 150}),
    ("rail_more_pins", rail, {}, step(op="pattern_edit", target="p1", set={"quantity": 7}),
     {"n": 7}),
    ("rail_wider_gap", rail, {}, step(op="pattern_edit", target="p1", set={"distance": 45}),
     {"gap": 45}),
    ("wheel_more_holes", wheel, {}, step(op="pattern_edit", target="p1", set={"quantity": 9}),
     {"n": 9}),
    ("wheel_big", wheel, {}, dims("s1", rim_diameter=260), {"r": 130}),
    ("posts_one_gone", posts, {}, erase_circle("s2", 65, 15),
     {"places": [(15, 15), (15, 45), (65, 45)]}),
    ("posts_fat", posts, {}, None, {"r": 11}),
    ("funnel_wide", funnel, {}, None, {"a": 110, "b": 60}),
    ("funnel_tall", funnel, {}, None, {"h": 100}),
]  # fmt: skip


def _corner_cut(b, _p):
    """The corner at (80, 50) cut off: both lines drawn shorter, a new one between them."""
    s = b.objects["s1"]
    for i in reversed(range(len(s.Constraints))):
        s.delConstraint(i)
    corner, geos = V(80, 50, 0), list(s.Geometry)
    for geo in geos:
        upright = abs(geo.StartPoint.x - geo.EndPoint.x) < 1e-6
        there = V(80, 30, 0) if upright else V(60, 50, 0)
        if (geo.StartPoint - corner).Length < 1e-6:
            geo.StartPoint = there
        elif (geo.EndPoint - corner).Length < 1e-6:
            geo.EndPoint = there
    s.Geometry = geos
    s.addGeometry(Part.LineSegment(V(80, 30, 0), V(60, 50, 0)), False)


def _posts_fat(b, _p):
    dims("s2", **{"p%d_diameter" % i: 22 for i in range(4)})(b, _p)


def _funnel_wide(b, p):
    dims("s1", low_width=110, low_height=110)(b, p)
    dims("s2", high_width=60, high_height=60)(b, p)


def _funnel_tall(b, _p):
    b.objects["s2"].AttachmentOffset = App.Placement(V(0, 0, 100), App.Rotation())


OWN = {
    "plate_corner_cut": _corner_cut,
    "posts_fat": _posts_fat,
    "funnel_wide": _funnel_wide,
    "funnel_tall": _funnel_tall,
}


# -- a second set, written after the code that passes the first --------------------------------------
def pocket(p):
    """A block with a rounded pocket: bevelled mouth, rounded floor, a hole in the floor, a slot in
    the pocket's wall."""
    w, h, deep = p.get("w", 80), p.get("h", 20), p.get("deep", 8)
    x0, y0, x1, y1 = p.get("pocket", (15, 10, 65, 40))
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    low = h - deep
    steps = [
        sketch("s1", "XY", [rect("base", 0, 0, w, 50)]),
        extrude("e1", "s1", h, "new_body"),
        sketch("s2", "XY", [rect("pit", x0, y0, x1, y1)], h, face(UP, z=h)),
        extrude("e2", "s2", deep, "cut", flip=True, taper=p.get("taper", 0.0)),
    ]
    if p.get("rounds", True):
        steps.append(fillet("f1", {"any_of": [line(UP, x=a, y=b) for a, b in corners]}, 4))
    return steps + [
        chamfer("c1", line(X, y=y0, z=h), 1),
        fillet("f2", line(X, y=y1, z=low), 1.5),
        sketch("s3", "XY", [disc("bore", 40, 25, 4)], low, face(UP, z=low)),
        extrude("e3", "s3", 100, "cut", flip=True),
        chamfer("c2", circle(4, z=low), 0.75),
        sketch("s4", "XZ", [disc("side", 10, 5, 2)], 0, face(BACK, y=0)),
        extrude("e4", "s4", 4, "cut", flip=True),
        chamfer("c3", line(Y, x=w, z=h), 1),
    ]


def handle(p):
    """A slot-shaped handle with rounded rims and a hole at each end."""
    b, h, r = p.get("b", 60), p.get("h", 10), p.get("r", 8)
    arcs = [
        {"line": [0, -r, b, -r]},
        {"arc": [b, 0, r, -90, 90]},
        {"line": [b, r, 0, r]},
        {"arc": [0, 0, r, 90, 270]},
    ]
    return [
        sketch("s1", "XY", [{"segments": arcs}]),
        extrude("e1", "s1", h, "new_body"),
        fillet("f1", line(X, y=-r, z=h), 2),
        chamfer("c1", line(X, y=r, z=0), 1),
        sketch("s2", "XY", [disc("one", 0, 0, 3)], h, face(UP, z=h)),
        extrude("e2", "s2", 50, "cut", flip=True),
        chamfer("c2", circle(3, z=h), 0.5),
        chamfer("c3", circle(3, z=0), 0.5),
    ]


def cup(p):
    """A drafted tub: draft, rounded uprights, shell, a hole through a wall, a rounded mouth."""
    w, h, angle = p.get("w", 60), p.get("h", 30), p.get("angle", 2)
    walls = {"type": "plane", "along": UP, "count": 4}
    return [
        sketch("s1", "XY", [rect("base", 0, 0, w, 40)]),
        extrude("e1", "s1", h, "new_body"),
        {"op": "sf_draft", "id": "d1", "plane": "XY", "faces": walls, "angle": angle},
        fillet("f1", {"at": at(z="min"), "type": "line", "parallel": X, "count": 2}, 2),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=h), "inside": 2},
        sketch("s2", "XY", [disc("foot", 30, 20, 3)], 2, face(UP, z=2)),
        extrude("e2", "s2", 6),
        chamfer("c1", circle(3, z=8), 0.5),
    ]


def twin(p):
    """Half a part, mirrored: the mirrored boss rounded, the seam side bevelled."""
    w, h = p.get("w", 40), p.get("h", 8)
    return [
        sketch("s1", "XY", [rect("base", -w, 0, w, 30)]),
        extrude("e1", "s1", h, "new_body"),
        sketch("s2", "XY", [disc("boss", 25, 15, 5)], h, face(UP, z=h)),
        extrude("e2", "s2", 12),
        {"op": "fusion_mirror", "id": "m1", "features": ["e2"], "plane": "YZ"},
        fillet("f1", circle(5, x=-25, z=h + 12), 1),
        fillet("f2", circle(5, x=25, z=h), 1.5),
        chamfer("c1", line(Y, x=-w, z=h), 1.5),
        sketch("s3", "XY", [disc("bore", -25, 15, 2)], h + 12, face(UP, x=-25, z=h + 12)),
        extrude("e3", "s3", 50, "cut", flip=True),
    ]


def sector(p):
    """A ring turned part of the way round, its first end drilled, its rim bevelled."""
    r, h, turn = p.get("r", 40), p.get("h", 10), p.get("turn", 250)
    pts = [[20, 0], [r, 0], [r, h], [20, h]]
    return [
        sketch("s1", "XZ", [{"polyline": pts}]),
        {"op": "sf_revolve", "id": "r1", "profile": "s1", "axis": "Z", "type": "angle",
         "angle": turn, "operation": "new_body"},
        fillet("f1", circle(r, z=h), 1.5),
        chamfer("c1", circle(20, z=0), 1),
        sketch("s2", "XZ", [disc("pin", 30, 5, 2)], 0, face(p.get("way", BACK), y=0)),
        extrude("e1", "s2", 6),
        chamfer("c2", circle(2, y="min"), 0.5),
    ]  # fmt: skip


def stairs(p):
    """Two blocks on each other, the step between them rounded, each front edge bevelled, a hole
    down through both."""
    h1, h2, w2 = p.get("h1", 10), p.get("h2", 12), p.get("w2", 30)
    return [
        sketch("s1", "XY", [rect("low", 0, 0, 80, 40)]),
        extrude("e1", "s1", h1, "new_body"),
        sketch("s2", "XY", [rect("high", 0, 0, w2, 40)], h1, face(UP, z=h1)),
        extrude("e2", "s2", h2),
        fillet("f1", line(Y, x=w2, z=h1), 3),
        chamfer("c1", line(X, y=0, z=h1 + h2), 1),
        chamfer("c2", line(Y, x=80, z=h1), 1),
        sketch("s3", "XY", [disc("bore", 15, 20, 3)], h1 + h2, face(UP, z=h1 + h2)),
        extrude("e3", "s3", 100, "cut", flip=True),
        fillet("f2", circle(3, z=0), 1),
        sketch("s4", "YZ", [disc("peg", 20, 17, 2)], w2, face(X, x=w2)),
        extrude("e4", "s4", 5),
    ]


def _off_and_on(target):
    def change(b, p):
        b.run({"op": "suppress", "target": target})
        b.run({"op": "unsuppress", "target": target})

    return change


def _reopened(change):
    def both(b, p):
        b.run({"op": "reopen"})
        change(b, p)

    return both


def _both(*changes):
    def change(b, p):
        for one in changes:
            one(b, p)

    return change


SECOND = [
    ("pocket_deeper", pocket, {}, edit_extrude("e2", distance=-16.0), {"deep": 16}),
    ("pocket_wider", pocket, {}, dims("s2", pit_width=30, pit_x=30), {"pocket": (30, 10, 60, 40)}),
    ("pocket_block_tall", pocket, {}, edit_extrude("e1", distance=70.0), {"h": 70}),
    ("pocket_block_wide", pocket, {}, dims("s1", base_width=260), {"w": 260}),
    ("pocket_rounds_deleted", pocket, {}, step(op="delete", target="f1"), {"rounds": False}),
    ("pocket_rounds_off_on", pocket, {}, _off_and_on("f1"), {}),
    ("pocket_cut_off_on", pocket, {}, _off_and_on("e2"), {}),
    ("pocket_reopened", pocket, {}, _reopened(edit_extrude("e1", distance=70.0)), {"h": 70}),
    ("handle_thick", handle, {}, edit_extrude("e1", distance=45.0), {"h": 45}),
    ("handle_long", handle, {},
     lambda b, p: _handle(b, 200, 8), {"b": 200}),
    ("handle_fat", handle, {}, lambda b, p: _handle(b, 60, 30), {"r": 30}),
    ("cup_tall", cup, {}, edit_extrude("e1", distance=100.0), {"h": 100}),
    ("cup_steep", cup, {}, step(op="sf_draft_edit", target="d1", set={"angle": 12}),
     {"angle": 12}),
    ("cup_wide", cup, {}, dims("s1", base_width=180), {"w": 180}),
    ("twin_wide", twin, {}, dims("s1", base_width=160, base_x=-80), {"w": 80}),
    ("twin_thick", twin, {}, edit_extrude("e1", distance=40.0), {"h": 40}),
    ("sector_less", sector, {}, step(op="sf_revolve_edit", target="r1", set={"angle": 100}),
     {"turn": 100}),
    ("sector_big", sector, {}, move_corners("s1", {(40, 0): (110, 0), (40, 10): (110, 10)}),
     {"r": 110}),
    ("sector_high", sector, {}, move_corners("s1", {(40, 10): (40, 45), (20, 10): (20, 45)}),
     {"h": 45}),
    ("stairs_low_thick", stairs, {}, edit_extrude("e1", distance=50.0), {"h1": 50}),
    ("stairs_high_tall", stairs, {}, edit_extrude("e2", distance=60.0), {"h2": 60}),
    ("stairs_high_wide", stairs, {}, dims("s2", high_width=65), {"w2": 65}),
    ("stairs_both", stairs, {}, _both(edit_extrude("e1", distance=30.0), dims("s2", high_width=60)),
     {"h1": 30, "w2": 60}),
    ("stairs_reopened", stairs, {}, _reopened(dims("s2", high_width=65)), {"w2": 65}),
    ("bracket_short_reopened", bracket, {},
     _reopened(move_corners("s1", {(60, 0): (150, 0), (60, 5): (150, 5)})), {"a": 150}),
    ("shaft_reopened", shaft, {},
     _reopened(move_corners("s1", {(15, 0): (45, 0), (15, 30): (45, 30), (9, 30): (30, 30),
                                   (9, 70): (30, 70)})), {"r1": 45, "r2": 30}),
    ("rail_fewer_pins", rail, {}, step(op="pattern_edit", target="p1", set={"quantity": 2}),
     {"n": 2}),
    ("rail_long", rail, {}, dims("s1", base_width=400), {"w": 400}),
    ("wheel_thick", wheel, {}, edit_extrude("e1", distance=45.0), {"h": 45}),
    ("posts_deep_plate", posts, {}, dims("s1", base_height=200), {"d": 200}),
]  # fmt: skip


def _handle(b, long, r):
    s = b.objects["s1"]
    for i in reversed(range(len(s.Constraints))):
        s.delConstraint(i)
    geos = list(s.Geometry)
    fresh = b.__class__(App.newDocument("Drawn"))
    fresh.run(handle({"b": long, "r": r})[0])
    want = list(fresh.objects["s1"].Geometry)
    for geo, to in zip(geos, want):
        if hasattr(geo, "Radius"):
            geo.Center, geo.Radius = to.Center, to.Radius
            geo.setParameterRange(to.FirstParameter, to.LastParameter)
        else:
            geo.StartPoint, geo.EndPoint = to.StartPoint, to.EndPoint
    s.Geometry = geos


GONE = {"posts_one_gone": "f1"}  # the post under this fillet is no longer drawn


# -- running --------------------------------------------------------------------------------------
def _build(name, steps):
    from fission180.ai import ops  # noqa: F401  (every step kind registered)
    from Fission180Tests.golden.builder import Builder

    builder = Builder(App.newDocument(name))
    for one in steps:
        try:
            builder.run(one)
        except Exception as exc:
            raise RuntimeError("step %s of %s: %s" % (one.get("id"), name, exc))
    return builder


def _red(doc):
    out = []
    for obj in doc.Objects:
        if "Invalid" in obj.State or "Error" in obj.State:
            out.append("%s (%s)" % (obj.Label, obj.getStatusString()[:90]))
    return out


def _numbers(builder):
    shape = builder.body.Shape
    return shape.Volume, shape.Area, shape.CenterOfGravity


def run_case(case):
    """(why it lost something or "", the numbers after the change)."""
    from fission180 import timeline_ops

    name, part, before, change, after = case[:5]
    fresh_part = case[5] if len(case) > 5 else part
    try:
        want = _numbers(_build("Fresh", fresh_part(dict(after))))
    except Exception as exc:
        return "TEST: the part cannot be built fresh: %s" % exc
    try:
        built = _build("Edited", part(dict(before)))
    except Exception as exc:
        return "TEST: the part cannot be built: %s" % exc
    (change or OWN[name])(built, before)
    timeline_ops.recompute(built.doc)
    # (the step whose own edge went with the change is red, alone: Fusion warns there too)
    gone = GONE.get(name)
    red = [text for text in _red(built.doc) if text.split(" ")[0] != gone]
    got = _numbers(built)
    why = []
    if red:
        why.append("red: " + "; ".join(red))
    if abs(got[0] - want[0]) > 1e-5 * want[0] or abs(got[1] - want[1]) > 1e-5 * want[1]:
        why.append("volume %.3f, fresh %.3f; area %.3f, fresh %.3f"
                   % (got[0], want[0], got[1], want[1]))  # fmt: skip
    elif (got[2] - want[2]).Length > 1e-3:
        why.append("its middle is %.4f mm off" % (got[2] - want[2]).Length)
    return "; ".join(why)


def check_gone_and_back():
    """A corner cut off under a fillet of four edges: the step warns and rounds three; the corner
    drawn again, all four are round and nothing warns; Undo and Redo walk through both."""
    from fission180 import picks, some_picks, timeline_ops

    picks.install()
    p = {"outline": [[0, 0], [80, 0], [80, 50], [0, 50]]}
    b = _build("Gone", plate(p)[:3])
    doc, blend = b.doc, b.objects["f1"]
    doc.UndoMode = 1
    whole, sketch_of = b.body.Shape.Volume, b.objects["s1"]
    before = list(sketch_of.Geometry)
    bad = []

    def expect(ok, what):
        if not ok:
            bad.append(what)

    def state(count, warns, volume, what):
        kind, said = timeline_ops.problem(blend)
        expect(len(blend.Base[1]) == count, "%s: %d edges" % (what, len(blend.Base[1])))
        expect(kind == ("warning" if warns else ""), "%s: %s %s" % (what, kind, said))
        expect(abs(b.body.Shape.Volume - volume) < 1e-3, "%s: %.3f" % (what, b.body.Shape.Volume))

    # 80 x 50 x 12 less the triangle 20 x 20 / 2, three corners of radius 4: 4 * 4 * (1 - pi / 4)
    # each; whole: four of them
    corner = 16 * (1 - 3.141592653589793 / 4)
    expect(abs(whole - 12 * (4000 - 4 * corner)) < 1e-3, "whole: %.3f" % whole)
    cut = 12 * (4000 - 200 - 3 * corner)
    doc.openTransaction("Cut the corner")
    _corner_cut(b, p)
    timeline_ops.recompute(doc)
    doc.commitTransaction()
    state(3, True, cut, "cut off")
    expect("1 of its 4 edges is no longer there" in timeline_ops.problem(blend)[1], "its words")
    doc.undo()
    timeline_ops.recompute(doc)
    state(4, False, whole, "undone")
    doc.redo()
    timeline_ops.recompute(doc)
    state(3, True, cut, "redone")
    sketch_of.delGeometry(len(sketch_of.Geometry) - 1)
    sketch_of.Geometry = before
    timeline_ops.recompute(doc)
    state(4, False, whole, "drawn again")
    expect(not getattr(blend, some_picks.MISSING), "nothing is missing any more")
    return "; ".join(bad)


def _with_sets(kind, *sets):
    """A plate 80 x 50 x 12 and one Fillet or Chamfer with these sets: [(its corners, its sizes)]."""
    return [
        sketch("s1", "XY", [{"polyline": [[0, 0], [80, 0], [80, 50], [0, 50]]}]),
        extrude("e1", "s1", 12, "new_body"),
        {"op": "fillet_sets", "id": "b1", "kind": kind,
         "sets": [dict(edges={"any_of": [line(UP, x=x, y=y) for x, y in at]}, **sizes)
                  for at, sizes in sets]},
    ]  # fmt: skip


def check_sets_gone_and_back():
    """The same for a step with several sets: the edge goes from its own set, an empty set stays with
    its size, and the corner drawn again is in the set it was in. Sizes from the formula."""
    import tempfile

    from fission180 import picks, timeline_ops

    picks.install()
    bad = []

    def expect(ok, what):
        if not ok:
            bad.append(what)

    # what a corner of 90 degrees loses: r * r * (1 - pi / 4) round, d * d / 2 bevelled
    def round_(r):
        return r * r * (1 - 3.141592653589793 / 4)

    def bevel(d):
        return d * d / 2.0

    r4, r3 = {"radius": 4}, {"radius": 3}
    r6 = {"radius_type": "chord", "chord": 6 * 2**0.5}  # (the chord of a radius of 6 there)
    d4, d3 = {"distance": 4}, {"chamfer_type": "two", "distance": 3, "distance2": 3}
    three = [[(0, 0), (80, 0)], [(80, 50)], [(0, 50)]]
    cases = [
        ("one of a set", "fillet", [([(0, 0), (80, 50), (80, 0)], r4), ([(0, 50)], r3)],
         (2, 1), 2 * round_(4) + round_(3), round_(4)),
        ("a whole set", "fillet", list(zip(three, (r4, r6, r3))),
         (2, 0, 1), 2 * round_(4) + round_(3), round_(6)),
        ("a bevel's", "chamfer", [([(80, 50), (0, 0)], d4), ([(80, 0), (0, 50)], d3)],
         (1, 2), bevel(4) + 2 * bevel(3), bevel(4)),
    ]  # fmt: skip
    for told, kind, sets, left, lost, corner in cases:
        b = _build("Sets", _with_sets(kind, *sets))
        doc, blend, sketch_of = b.doc, b.objects["b1"], b.objects["s1"]
        doc.UndoMode = 1
        geometry, full = list(sketch_of.Geometry), tuple(len(at) for at, _sizes in sets)

        def state(body, counts, warns, area, what):
            from fission180 import fillet_sets

            step_ = [o for o in body.Group if fillet_sets.is_sets(o)][0]
            kind_, said = timeline_ops.problem(step_)
            have = tuple(row["count"] for row in fillet_sets.read_spec(step_)["sets"])
            expect(have == counts, "%s, %s: sets of %s" % (told, what, have))
            expect(len(step_.Picks[1]) == sum(counts), "%s, %s: picks" % (told, what))
            expect(kind_ == ("warning" if warns else ""), "%s, %s: %s %s" % (told, what, kind_, said))
            expect(not warns or "1 of its 4 edges is no longer there" in said, told + " words: " + said)
            expect(abs(body.Shape.Volume - 12 * area) < 1e-3,
                   "%s, %s: %.3f, not %.3f" % (told, what, body.Shape.Volume, 12 * area))  # fmt: skip

        state(b.body, full, False, 4000 - lost - corner, "made")
        doc.openTransaction("Cut the corner")
        _corner_cut(b, {})
        timeline_ops.recompute(doc)
        doc.commitTransaction()
        state(b.body, left, True, 4000 - 200 - lost, "cut off")
        doc.undo()
        timeline_ops.recompute(doc)
        state(b.body, full, False, 4000 - lost - corner, "undone")
        doc.redo()
        timeline_ops.recompute(doc)
        state(b.body, left, True, 4000 - 200 - lost, "redone")
        with tempfile.TemporaryDirectory() as folder:
            doc.saveAs(os.path.join(folder, "sets.FCStd"))
            again = App.openDocument(doc.FileName)
            body = again.getObject(b.body.Name)
            state(body, left, True, 4000 - 200 - lost, "opened again")
            shape = again.getObject(sketch_of.Name)
            shape.delGeometry(len(shape.Geometry) - 1)
            shape.Geometry = geometry
            timeline_ops.recompute(again)
            state(body, full, False, 4000 - lost - corner, "drawn again")
    return "; ".join(bad)


TOPS = {
    "front": line(X, y=0, z=12), "right": line(Y, x=80, z=12),
    "back": line(X, y=50, z=12), "left": line(Y, x=0, z=12),
}  # fmt: skip
PLATE = [("front", (0, 0), (80, 0)), ("right", (80, 0), (80, 50)),
         ("back", (80, 50), (0, 50)), ("left", (0, 50), (0, 0))]  # fmt: skip
OUTSIDE = {"front": V(40, -10, 0), "right": V(90, 25, 0), "back": V(40, 60, 0), "left": V(-10, 25, 0)}


def _side_broken(sketch_of, side):
    """That side of the plate drawn as two lines that meet 10 mm further out: its edge is gone."""
    for i in reversed(range(len(sketch_of.Constraints))):
        sketch_of.delConstraint(i)
    geos, ends = list(sketch_of.Geometry), dict((n, (V(*a, 0), V(*b, 0))) for n, a, b in PLATE)[side]
    out = []
    for geo in geos:
        at_ends = [any((p - e).Length < 1e-6 for e in ends) for p in (geo.StartPoint, geo.EndPoint)]
        if all(at_ends):
            out += [Part.LineSegment(geo.StartPoint, OUTSIDE[side])]
            out += [Part.LineSegment(OUTSIDE[side], geo.EndPoint)]
        else:
            out.append(geo)
    sketch_of.Geometry = out


def _across(axis, at_):
    """A 400 mm square across `axis` at `at_`: it cuts the whole plate."""
    rows = [(-200, -200), (200, -200), (200, 200), (-200, 200), (-200, -200)]
    corners = [V(at_, a, b) if axis == X else V(a, at_, b) for a, b in rows]
    return Part.Face(Part.makePolygon(corners))


def _bands(shape, sides, spots=(12, 38, 60)):
    """How wide the round of each of these top edges is, on top and down the side, at places along it:
    read off the part cut through there, not from the step."""
    out = {}
    for side in sides:
        along = side in ("front", "back")
        for at_ in spots:
            if at_ >= (80 if along else 50):
                continue
            axis = X if along else Y
            cut = shape.section(_across(axis, at_)).Edges
            across = (lambda p: p.y) if along else (lambda p: p.x)
            wall = {"front": 0, "back": 50, "right": 80, "left": 0}[side]
            top = [across(v.Point) for e in cut for v in e.Vertexes
                   if all(abs(q.Point.z - 12) < 1e-5 for q in e.Vertexes)]  # fmt: skip
            down = [v.Point.z for e in cut for v in e.Vertexes
                    if all(abs(across(q.Point) - wall) < 1e-5 for q in e.Vertexes)]  # fmt: skip
            out[side, at_] = (min(abs(a - wall) for a in top), 12 - max(down))
    return out


def _apart(was, now, sides, near):
    """The places of `sides` where two readings of _bands differ by more than `near`."""
    return ["%s at %s: %.4f x %.4f, not %.4f x %.4f" % (key + now[key] + was[key]) for key in was
            if key[0] in sides and max(abs(a - b) for a, b in zip(was[key], now[key])) > near]  # fmt: skip


def check_running_sets(part):
    """A Variable or Asymmetric set that loses an edge: the others keep the radii (and the side of
    Distance 1) they had, measured on the part; the edge drawn again has its own again. Undo, redo,
    saved and opened, the dialog opened then, and a size changed while the edge is gone."""
    import tempfile

    from fission180 import blend, fillet_core, fillet_sets, picks, timeline_ops

    picks.install()
    bad = []
    varied = {"radius_type": "variable", "start": 1, "end": 4}
    sided = {"radius_type": "asymmetric", "distance": 1.5, "distance2": 3}
    three, four = ("front", "right", "back"), ("front", "right", "back", "left")
    cases = [
        ("the middle one", three, varied, "right"),
        ("the first one", three, dict(varied, points=[[0.7, 2.0]]), "front"),
        ("the last one", three, varied, "back"),
        ("one of a ring", four, dict(varied, points=[[0.3, 2.5]]), "right"),
        ("the first of a ring", four, varied, "front"),
        ("the first of two apart", ("back", "front"), dict(varied, points=[[0.5, 1.2, 1]]), "back"),
        ("sided", four, sided, "front"),
        ("sided the other way", four, dict(sided, flip=True), "front"),
        ("sided, two apart", ("front", "back"), dict(sided, flip=True), "front"),
        ("sided, the last one", three, dict(sided, flip=True), "back"),
    ]
    for told, sides, sizes, gone in cases[part::3]:

        def expect(ok, what, said=""):
            if not ok:
                bad.append("%s, %s%s" % (told, what, said and ": %s" % (said,)))

        def steps(row, sides=sides):
            return [
                sketch("s1", "XY", [{"polyline": [[0, 0], [80, 0], [80, 50], [0, 50]]}]),
                extrude("e1", "s1", 12, "new_body"),
                {"op": "fillet_sets", "id": "b1", "kind": "fillet",
                 "sets": [dict(row, edges={"any_of": [TOPS[s] for s in sides]}),
                          {"radius": 1, "edges": line(UP, x=0, y=0)}]},
            ]  # fmt: skip

        b = _build("Running", steps(sizes))
        doc, sketch_of, step_ = b.doc, b.objects["s1"], b.objects["b1"]
        doc.UndoMode = 1
        geometry, stay = list(sketch_of.Geometry), [s for s in sides if s != gone]
        whole, volume = _bands(b.body.Shape, sides), b.body.Shape.Volume
        # (edges in a row: the kernel runs one smooth curve through the radii at the corners, so between
        # them the radius depends a little on the edges beyond: 0.023 mm at most here)
        near = 1e-4 if "apart" in told or "sided" in told else 0.03

        def state(body, missing, what):
            step_now = [o for o in body.Group if fillet_sets.is_sets(o)][0]
            kind, said = timeline_ops.problem(step_now)
            expect(kind == ("warning" if missing else ""), what, (kind, said))
            expect(not missing or "1 of its %d edges is no longer" % (len(sides) + 1) in said, what, said)
            expect(body.Shape.isValid() and len(body.Shape.Solids) == 1, what, "not one good solid")
            if what in ("undone", "redone"):  # (as it was read before: the same volume)
                was = volume if what == "undone" else without
                expect(abs(body.Shape.Volume - was) < 1e-3, what, (body.Shape.Volume, was))
                return
            keep = stay if missing else sides
            apart = _apart(whole, _bands(body.Shape, keep), keep, near) if what != "made" else []
            expect(not apart, what, apart)
            expect(missing or abs(body.Shape.Volume - volume) < 1e-3, what, body.Shape.Volume)

        state(b.body, False, "made")
        doc.openTransaction("Break a side")
        _side_broken(sketch_of, gone)
        timeline_ops.recompute(doc)
        doc.commitTransaction()
        state(b.body, True, "gone")
        without = b.body.Shape.Volume
        if told == "the middle one":  # 80 + 50 + 80 long, from 1 to 4 mm: what its corners had
            r1, r2 = 1 + 3 * 80 / 210.0, 1 + 3 * 130 / 210.0
            for (side, at_), r in {("front", 79.95): r1, ("back", 79.95): r2, ("back", 0.05): 4}.items():
                wide = _bands(b.body.Shape, [side], [at_])[side, at_][0]
                expect(abs(wide - r) < 5e-3, "radius of the %s at %s" % (side, at_), (wide, r))
            # and the same part with a set for each of the two (which end of a lone edge is its start is
            # not known here: one of the ways round)
            volumes = []
            for one, two in itertools.product(((1, r1), (r1, 1)), ((r2, 4), (4, r2))):
                fresh = steps({})
                fresh[0] = sketch("s1", "XY", [{"polyline": [[0, 0], [80, 0], [90, 25], [80, 50], [0, 50]]}])
                sets = [{"radius_type": "variable", "start": a, "end": z, "edges": TOPS[side]}
                        for side, (a, z) in (("front", one), ("back", two))]  # fmt: skip
                fresh[2]["sets"][:1] = sets
                volumes.append(_build("Fresh", fresh).body.Shape.Volume)
            off = sorted(abs(v - without) for v in volumes)
            expect(off[0] < 1e-3 and off[1] > 0.5, "as two sets", (without, volumes))
        doc.undo()
        timeline_ops.recompute(doc)
        state(b.body, False, "undone")
        doc.redo()
        timeline_ops.recompute(doc)
        state(b.body, True, "redone")

        # its dialog opened now: the set is one of the edges that are left, on the same part
        base, spec, flat, *_rest = fillet_sets.read(step_)
        info, groups = blend.ShapeInfo(base.Shape), fillet_core.split_refs(spec, flat)
        fillet_sets.set_anew(info, spec, groups, {})
        expect(not any("was" in row or "here" in row for row in spec["sets"]), "dialog", spec)
        shape = fillet_sets.compute(base.Shape, spec, fillet_core.join_refs(groups)[0])
        # (the corner between two sets is patched a hair differently: 0.045 of 50,606 at most here)
        expect(abs(shape.Volume - without) < 0.1, "dialog", (shape.Volume, without, spec["sets"]))
        apart = _apart(whole, _bands(shape, stay), stay, near)
        expect(not apart, "dialog", apart)
        expect(shape.isValid(), "dialog", "not a good solid")

        with tempfile.TemporaryDirectory() as folder:
            doc.saveAs(os.path.join(folder, "running.FCStd"))
            again = App.openDocument(doc.FileName)
            body, shape = again.getObject(b.body.Name), again.getObject(sketch_of.Name)
            again.getObject(step_.Name).touch()
            timeline_ops.recompute(again)
            state(body, True, "opened again")
            sizes_now = dict(sizes)
            if "the first" in told:
                sizes_now["end"] = 3
                again.getObject(step_.Name).EndRadius1 = 3
                timeline_ops.recompute(again)
                expect(abs(body.Shape.Volume - without) > 0.1, "another size", "nothing changed")
            shape.Geometry = geometry
            timeline_ops.recompute(again)
            if sizes_now != sizes:
                whole, volume = _bands(body.Shape, sides), body.Shape.Volume
                fresh = _build("Fresh", steps(sizes_now)).body.Shape
                expect(abs(fresh.Volume - volume) < 1e-3, "another size", (volume, fresh.Volume))
            state(body, False, "drawn again")
        for one in list(App.listDocuments()):
            App.closeDocument(one)
    return "; ".join(bad)


def bevelled(p):
    """A plate whose front and back edges are bevelled by one step, each in a set of its own (or the
    front one by FreeCAD's Chamfer), with nothing between that step and the first."""
    front, back = line(X, p.get("fronts", 1), y=0, z=12), line(X, p.get("fronts", 1), y=50, z=12)
    if p.get("kind") == "plain":
        return bevelled(dict(p, kind="chamfer"))[:2] + [chamfer("b1", front, 2)]
    return [
        sketch("s1", "XY", [rect("base", 0, 0, 80, 50)]),
        extrude("e1", "s1", 12, "new_body"),
        {"op": "fillet_sets", "id": "b1", "kind": p.get("kind", "chamfer"),
         "sets": [dict(p.get("one", {"distance": 2}), edges=front), dict(p.get("two", {"distance": 1}), edges=back)]},
    ]  # fmt: skip


def _bevelled_fresh(p):
    steps = bevelled(dict(p, fronts=2))
    return steps[:2] + SLOT + steps[2:]


def check_history_ends():
    """A mixed-up name never sends the reading of a face's history round for ever."""
    from fission180 import lineage

    class Loop:
        class Hasher:
            @staticmethod
            def getID(number, _index):
                class Text:
                    IsHashed = IsBinary = False
                    Data = "#%x;:M;CUT;:H5:7,F" % (3 - number)  # 1 is made from 2 and 2 from 1

                return Text

        @staticmethod
        def getElementMappedName(_name):
            return "#1;:H4,F"

    return "" if lineage.history(Loop, "Face1") == ([], "") else "it told something"


def check_history_shared():
    """The names of one recompute read with what they share read once: the same answers."""
    from fission180 import lineage

    doc, bad, told = App.newDocument("shared"), [], 0
    body = doc.addObject("PartDesign::Body", "Body")
    for k in range(6):
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        circle = Part.Circle(App.Vector(12 * k, 0, 0), App.Vector(0, 0, 1), 10)
        sketch.addGeometry(circle, False)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile, pad.Length = sketch, 10 + k
        doc.recompute()
    longest = lineage.LONGEST
    try:
        for lineage.LONGEST in (longest, 14, 5):
            tails = lineage.Tails()
            for pad in doc.findObjects("PartDesign::Pad"):
                for i in range(1, len(pad.Shape.Faces) + 1):
                    alone = lineage.history(pad.Shape, "Face%d" % i)
                    if lineage.history(pad.Shape, "Face%d" % i, tails) != alone:
                        bad.append("%s Face%d" % (pad.Name, i))
                    told += bool(alone[1])
    finally:
        lineage.LONGEST = longest
        App.closeDocument(doc.Name)
    if told < 30:
        bad.append("only %d faces told" % told)
    if lineage._tails:
        bad.append("still held: %s" % list(lineage._tails))
    return "; ".join(bad)


def check_variable_edge_cut():
    """A slot across an edge of a Variable set: only one of the two pieces is round, and the step says so
    until the slot is gone or it is edited."""
    from fission180 import fillet_sets, picks, timeline_ops

    picks.install()
    varied = {"kind": "fillet", "one": {"radius_type": "variable", "start": 1, "end": 3}, "two": {"radius": 1.5}}
    b, bad = _build("Cut", bevelled(varied)), []
    step_, whole = b.objects["b1"], b.body.Shape.Volume

    def expect(warns, what):
        kind, said = timeline_ops.problem(step_)
        if kind != ("warning" if warns else "") or ("cut in pieces" in said) != warns:
            bad.append("%s: %s %s" % (what, kind, said))

    expect(False, "made")
    _cut_slot(b, varied)
    timeline_ops.recompute(b.doc)
    expect(True, "cut")
    b.objects["e1"].touch()
    timeline_ops.recompute(b.doc)
    expect(True, "computed again")
    drawn = b.doc.getObject(step_.Picks[0].Profile[0].Name)  # (the slot's sketch)
    for y0, y1, warns in ((10, 40, False), (-5, 55, True)):  # (a pocket inside the plate; a slot again)
        geos = list(drawn.Geometry)
        for i in reversed(range(len(drawn.Constraints))):
            drawn.delConstraint(i)
        for geo in geos:
            for end in ("StartPoint", "EndPoint"):
                was = getattr(geo, end)
                setattr(geo, end, V(was.x, y0 if was.y < 25 else y1, 0))
        drawn.Geometry = geos
        timeline_ops.recompute(b.doc)
        what = "the slot from %s to %s" % (y0, y1)
        expect(warns, what)
        volume = whole - (8 * 30 * 5 if not warns else 0)
        if not warns and abs(b.body.Shape.Volume - volume) > 1e-3:
            bad.append("%s: %.3f, not %.3f" % (what, b.body.Shape.Volume, volume))
    base, spec, refs, *_rest = fillet_sets.read(step_)
    fillet_sets.update(step_, base, spec, refs)  # (its dialog's OK, as it is: those are the picks)
    timeline_ops.recompute(b.doc)
    expect(False, "edited")
    b.objects["e1"].touch()
    timeline_ops.recompute(b.doc)
    expect(False, "edited, computed again")
    return "; ".join(bad)


def check_half_an_edge(how, which):
    """A slot cuts a plate's edge in two; `how` stands on the `which` piece(s). The slot is moved off the
    edge and back. A step on one of the two is red with the reason meanwhile and on that same piece
    afterwards (it took the whole edge without a word, and came back on the other piece: 2026-12-23); one on
    both is on the whole edge, then on both again. Put back by hand, by Undo, and in the file saved while
    the slot was away."""
    from fission180 import picks, timeline_ops

    picks.install()
    steps = [
        sketch("s0", "XY", [rect("o", 0, 0, 100, 40)]),
        extrude("e0", "s0", 20, "new_body"),
        sketch("s1", "XY", [rect("k", 30, -5, 50, 15)], 20, face(UP, z=20)),
        extrude("e1", "s1", -6, "cut"),
    ]
    b, bad = _build("Half", steps), []
    cut, slot = b.objects["e1"], b.objects["s1"]

    def pieces():
        found = []
        for i, edge in enumerate(cut.Shape.Edges):
            box = edge.BoundBox
            if max(abs(box.YMin), abs(box.YMax), abs(box.ZMin - 20), abs(box.ZMax - 20)) < 1e-6:
                found.append((round(box.XMin, 6), round(box.XMax, 6), "Edge%d" % (i + 1)))
        return sorted(found)

    there = pieces()
    if [row[:2] for row in there] != [(0, 30), (50, 100)]:
        return "the slot leaves %s" % (there,)
    mine = {"left": there[:1], "right": there[1:], "both": there}[which]
    step_ = b.body.newObject("PartDesign::" + how, how)
    step_.Base = (cut, [name for _x0, _x1, name in mine])
    setattr(step_, "Radius" if how == "Fillet" else "Size", 2)
    timeline_ops.recompute(b.doc)
    # what 2 mm off a square edge takes away, for each mm of it
    each = 4 - math.pi if how == "Fillet" else 2.0
    long = sum(x1 - x0 for x0, x1, _name in mine)
    want = 80000 - 20 * 15 * 6 - each * long

    def expect(what, volume, red=False):
        kind, said = timeline_ops.problem(step_)
        on = [row[:2] for row in pieces() if row[2] in step_.Base[1]]
        if red:
            if kind != "error" or "gone" not in said:
                bad.append("%s: not red with the reason, but %r %r on %s" % (what, kind, said, on))
        elif kind or abs(step_.Shape.Volume - volume) > 1e-6:
            bad.append("%s: %.6f, not %.6f, %r %r on %s" % (what, step_.Shape.Volume, volume, kind, said, on))
        elif len(pieces()) == 2 and on != [row[:2] for row in mine]:
            bad.append("%s: on %s, not on %s" % (what, on, mine))

    expect("made", want)
    was = App.Placement(slot.AttachmentOffset)
    off = App.Placement(V(0, 10, 0), App.Rotation()).multiply(was)
    away, doc = (80000 - 20 * 20 * 6 - each * 100, which != "both"), b.doc
    for turn in ("back", "undone", "reopened"):
        doc.UndoMode = 1
        doc.openTransaction("Move the slot")
        slot.AttachmentOffset = off
        timeline_ops.recompute(doc)
        doc.commitTransaction()
        expect("away, to be " + turn, *away)
        if turn == "undone":
            doc.undo()
        elif turn == "reopened":
            names = [obj.Name for obj in (cut, slot, step_)]
            with tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "half.FCStd")
                doc.saveAs(path)
                App.closeDocument(doc.Name)
                doc = App.openDocument(path)
            cut, slot, step_ = (doc.getObject(name) for name in names)
        if turn != "undone":
            slot.AttachmentOffset = was
        timeline_ops.recompute(doc)
        expect(turn, want)
    return "; ".join(bad)


def pins(p):
    """Low pins on a plate, repeated in two directions, their upper rims bevelled: the lower rims are
    circles of the same size between a flat face and the pin too."""
    h, tall, r = p.get("h", 10), p.get("tall", 3), p.get("r", 3)
    return [
        sketch("s1", "XY", [rect("base", 0, 0, 100, 50)]),
        extrude("e1", "s1", h, "new_body"),
        sketch("s2", "XY", [disc("pin", 15, 12, r)], h, face(UP, z=h)),
        extrude("e2", "s2", tall),
        {"op": "rectangular_pattern", "id": "p1", "features": ["e2"], "direction": "X", "quantity": 4,
         "distance": 22, "direction2": "Y", "quantity2": 2, "distance2": 25, "distribution": "spacing"},
        chamfer("c1", circle(r, 8, z=h + tall), 0.4),
    ]  # fmt: skip


def _slot_shorter(b, _p):
    """The slot drawn as a pocket inside the plate: the edges it cut are whole again."""
    drawn = b.objects["sx"]
    for i in reversed(range(len(drawn.Constraints))):
        drawn.delConstraint(i)
    geos = list(drawn.Geometry)
    for geo in geos:
        for end in ("StartPoint", "EndPoint"):
            was = getattr(geo, end)
            setattr(geo, end, V(was.x, 10 if was.y < 25 else 40, 0))
    drawn.Geometry = geos


def _bevelled_in(p):
    """The bevelled plate with a pocket inside."""
    steps = bevelled(p)
    pocket_ = [sketch("sx", "XY", [rect("slot", 38, 10, 46, 40)], 12)] + SLOT[1:]
    return steps[:2] + pocket_ + steps[2:]


def on_top(p):
    """A post on the top of a plate that a slot cuts in two faces."""
    steps = [
        sketch("s1", "XY", [rect("base", 0, 0, 80, 50)]),
        extrude("e1", "s1", 12, "new_body"),
        sketch("s2", "XY", [disc("post", 15, 25, 6)], 12, face(UP, z=12)),
        extrude("e2", "s2", 9),
        fillet("f1", circle(6, z=21), 1),
    ]
    return steps[:2] + p.get("slot", []) + steps[2:]


ROUNDS = {
    "kind": "fillet",
    "one": {"radius_type": "asymmetric", "distance": 2, "distance2": 4},
    "two": {"radius": 1.5},
}
CHECKS = [
    ("gone_and_back", check_gone_and_back),
    ("sets_gone_and_back", check_sets_gone_and_back),
    ("running_sets", lambda: check_running_sets(0)),
    ("running_sets_2", lambda: check_running_sets(1)),
    ("running_sets_3", lambda: check_running_sets(2)),
    ("slot_right_before", bevelled, {"kind": "plain"}, _cut_slot, {"kind": "plain"}, _bevelled_fresh),
    ("sets_slot_bevel", bevelled, {}, _cut_slot, {}, _bevelled_fresh),
    ("sets_slot_round", bevelled, ROUNDS, _cut_slot, ROUNDS, _bevelled_fresh),
    ("variable_edge_cut", check_variable_edge_cut),
    ("half_left_fillet", lambda: check_half_an_edge("Fillet", "left")),
    ("half_left_chamfer", lambda: check_half_an_edge("Chamfer", "left")),
    ("half_right_fillet", lambda: check_half_an_edge("Fillet", "right")),
    ("half_right_chamfer", lambda: check_half_an_edge("Chamfer", "right")),
    ("half_both_fillet", lambda: check_half_an_edge("Fillet", "both")),
    ("half_both_chamfer", lambda: check_half_an_edge("Chamfer", "both")),
    ("slot_there_and_shorter", bevelled, {"kind": "plain"}, _both(_cut_slot, _slot_shorter),
     {"kind": "plain"}, _bevelled_in),
    ("sets_slot_and_shorter", bevelled, ROUNDS, _both(_cut_slot, _slot_shorter), ROUNDS, _bevelled_in),
    ("top_cut_and_whole", on_top, {}, _both(_cut_slot, _slot_shorter), {},
     lambda p: on_top({"slot": _bevelled_in({"kind": "plain"})[2:4]})),
    ("pins_higher", pins, {}, edit_extrude("e1", distance=14.0), {"h": 14}),
    ("pins_on_where_they_ended", pins, {}, edit_extrude("e1", distance=13.0), {"h": 13}),
    ("pins_lower", pins, {}, edit_extrude("e1", distance=4.0), {"h": 4}),
    ("pins_taller", pins, {}, edit_extrude("e2", distance=5.0), {"tall": 5}),
    ("pins_higher_and_taller", pins, {}, _both(edit_extrude("e1", distance=13.0), edit_extrude("e2", distance=6.0)), {"h": 13, "tall": 6}),
    ("history_ends", check_history_ends),
    ("history_shared", check_history_shared),
]


def main():
    from fission180 import picks

    picks.install()
    only = [n for n in os.environ.get("FISSION180_EDITS", "").split(",") if n]
    lost = done = 0
    part, parts = (int(x) for x in os.environ.get("FISSION180_EDITS_PART", "1/1").split("/"))
    for case in (CASES + SECOND + CHECKS)[part - 1 :: parts]:
        if only and case[0] not in only:
            continue
        done += 1
        try:
            why = case[1]() if len(case) == 2 else run_case(case)
        except Exception as exc:
            traceback.print_exc()
            why = "%s: %s" % (type(exc).__name__, exc)
        lost += bool(why)
        print("\nedits kept %s %s%s" % ("BAD" if why else "ok", case[0], why and ": " + why),
              flush=True)  # fmt: skip
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
    print("\nedits kept done %d lost %d" % (done, lost), flush=True)
