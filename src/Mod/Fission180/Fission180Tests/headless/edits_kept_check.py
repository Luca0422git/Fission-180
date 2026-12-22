# SPDX-License-Identifier: LGPL-2.1-or-later
"""Thirty big changes to an early step, and what the later steps keep (gap G-04; real FreeCAD,
no window; run by Fission180Tests/unit/test_edits_kept_freecad.py).

    freecadcmd -c "from Fission180Tests.headless import edits_kept_check as c; c.main()"
    FISSION180_EDITS=plate_wide,shaft_thick   only these

Every case builds a part (`build(p)`: the steps for the values p), makes one change the way a
dialog or the sketch does, and is compared with the same part built from the start with the new
values: no red step, the same volume, area and middle. So what is expected comes from building the
part, not from the code that finds elements again. Prints "edits kept BAD <case>: <why>" for every
case that lost something and "edits kept done <n> lost <k>" at the end.
"""

import os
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


GONE = {"posts_one_gone": "f1"}  # the post under this fillet is no longer drawn


# -- running --------------------------------------------------------------------------------------
def _build(name, steps):
    from fission180.ai import ops  # noqa: F401  (every step kind registered)
    from fission180.ai.ops import core

    builder = core.Builder(App.newDocument(name))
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


def main():
    from fission180 import picks

    picks.install()
    only = [n for n in os.environ.get("FISSION180_EDITS", "").split(",") if n]
    lost = done = 0
    part, parts = (int(x) for x in os.environ.get("FISSION180_EDITS_PART", "1/1").split("/"))
    for case in CASES[part - 1 :: parts]:
        if only and case[0] not in only:
            continue
        done += 1
        try:
            why = run_case(case)
        except Exception as exc:
            traceback.print_exc()
            why = "%s: %s" % (type(exc).__name__, exc)
        lost += bool(why)
        print("\nedits kept %s %s%s" % ("BAD" if why else "ok", case[0], why and ": " + why),
              flush=True)  # fmt: skip
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
    print("\nedits kept done %d lost %d" % (done, lost), flush=True)
