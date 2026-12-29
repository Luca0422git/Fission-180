# SPDX-License-Identifier: LGPL-2.1-or-later
"""The parts hard_edits.py changes: 15 to 40 steps each, as people build them, every pick worked out
from the part's values, so that the same steps build the part with other values from the start.

A step may say "needs": [ids]: it stands on something those steps made (switched off with them)."""

import FreeCAD as App
import Part as P

from Fission180Tests.headless.edits_kept_check import (
    BACK, DOWN, UP, X, Y, at, chamfer, circle, disc, edit_extrude, extrude, face, fillet, line,
    rect, sketch,
)  # fmt: skip
from Fission180Tests.headless.hard_edits import Part

V = App.Vector
Z = UP
LEFT, FRONT = [-1, 0, 0], BACK
FULL = {"distribution": "spacing"}


def cylinder(r, count=1, **where):
    spec = {"type": "cylinder", "radius": r, "count": count}
    if where:
        spec["at"] = at(**where)
    return spec


def near(spec, *point):
    """The one of `spec` nearest to a point."""
    return {k: v for k, v in spec.items() if k != "count"} | {"near": list(point), "count": 1}


def poly(name, corners):
    """An outline: `corners` [(name of the line that starts there, (x, y))]."""
    return {"polyline": [list(at_) for _name, at_ in corners]}


# -- how a person changes a value ------------------------------------------------------------------
def of(target, change):
    """`change`, marked with the step it is made in (hard_edits' marker is dragged there: ROLLED)."""
    change.target = target
    return change


def size(target, **values):
    """Dimensions of a sketch typed anew: base_width=lambda p: p["w"]."""

    def change(b, p):
        for name, value in values.items():
            number = value(p) if callable(value) else p[value]
            text = "%r mm" % float(number)
            b.objects[target].setDatum(name.replace("_", ".", 1), App.Units.Quantity(text))

    return of(target, change)


def deep(target, value, sign=1):
    """The distance of an Extrude typed anew."""

    def change(b, p):
        number = value(p) if callable(value) else p[value]
        edit_extrude(target, distance=sign * float(number))(b, p)

    return of(target, change)


def edit(op, target, **values):
    def change(b, p):
        now = {k: v(p) if callable(v) else p[v] for k, v in values.items()}
        b.run({"op": op, "target": target, "set": now})

    return of(target, change)


def props(target, **values):
    def change(b, p):
        for name, value in values.items():
            setattr(b.objects[target], name, value(p) if callable(value) else p[value])

    return of(target, change)


def each(*changes):
    def change(b, p):
        for one in changes:
            one(b, p)

    return change


def _ids(sketch_):
    import Sketcher

    return [Sketcher.GeometryFacade(g).Id for g in sketch_.Geometry]


def outline(target, corners, again=None):
    """The outline drawn as `corners(p)` says: lines of the same name are dragged, new ones drawn,
    lines that are not there any more deleted. `again(p)`: names of lines deleted and drawn anew."""

    def change(b, p):
        s = b.objects[target]
        lines = b.__dict__.setdefault("lines", {}).get(target)
        if lines is None:
            ids = _ids(s)
            lines = {name: ids[i] for i, (name, _at) in enumerate(b.__dict__["first"][target])}
        for i in reversed(range(len(s.Constraints))):
            s.delConstraint(i)
        want = corners(p)
        ends = {n: (at_, want[(i + 1) % len(want)][1]) for i, (n, at_) in enumerate(want)}
        for name in [n for n in lines if n not in ends or (again and n in again(p))]:
            s.delGeometry(_ids(s).index(lines.pop(name)))
        geos = list(s.Geometry)
        ids = _ids(s)
        for name, id_ in lines.items():
            a, z = ends[name]
            geo = geos[ids.index(id_)]
            geo.StartPoint, geo.EndPoint = V(-9e3, -9e3, 0), V(z[0], z[1], 0)
            geo.StartPoint = V(a[0], a[1], 0)
        s.Geometry = geos
        for name, (a, z) in ends.items():
            if name not in lines:
                i = s.addGeometry(P.LineSegment(V(a[0], a[1], 0), V(z[0], z[1], 0)), False)
                lines[name] = _ids(s)[i]
        b.__dict__["lines"][target] = lines

    return of(target, change)


def drawn(name, corners):
    """A step of its own that only notes which line of the outline is which (outline())."""

    def run(b, _step):
        b.__dict__.setdefault("first", {})[name] = corners

    return {"id": name + "_lines", "op": "note", "run": run, "profile": name}


# -- the parts -------------------------------------------------------------------------------------
def _bracket_profile(p):
    a, b, t = p["a"], p["b"], p["t"]
    return [("low", (0, 0)), ("toe", (a, 0)), ("shelf", (a, t)), ("wall", (t, t)),
            ("top", (t, b)), ("back", (0, b))]  # fmt: skip


def bracket(p):
    """A motor bracket: an L with a gusset, a bore with a ring of bolt holes in the wall, two slots
    and a counterbored hole in the foot."""
    a, b, t, d, r = p["a"], p["b"], p["t"], p["d"], p["r"]
    return [
        sketch("s1", "XZ", [poly("L", _bracket_profile(p))]),
        drawn("s1", _bracket_profile(p)),
        extrude("e1", "s1", d, "new_body", flip=True),
        sketch("s2", "XZ", [{"polyline": [[2, 2], [27, 2], [2, 27]]}], -28),
        extrude("e2", "s2", 4, flip=True),
        fillet("f1", line(UP, 2, x=a, z=t / 2.0), 8),
        fillet("f2", line(X, 2, z=b), 5),
        sketch("s3", "YZ", [disc("bore", 30, 54, r)], t, face(X, x=t)),
        extrude("e3", "s3", 50, "cut", flip=True),
        sketch("s4", "YZ", [disc("bolt", 30 + p["pcd"], 54, 1.6)], t, face(X, x=t)),
        extrude("e4", "s4", 50, "cut", flip=True),
        {"op": "circular_pattern", "id": "p1", "features": ["e4"], "needs": ["e3"],
         "axis": {"face": cylinder(r)}, "quantity": p["n"]},
        dict(chamfer("c1", circle(r, x=t), 1), needs=["e3"]),
        {"op": "construct", "id": "mid", "preset": "Midplane",
         "refs": [{"face": face(FRONT, y=0)}, {"face": face(Y, y=d)}]},
        sketch("s5", "XY", [{"slot": [46, 10, 56, 10, 4]}], t, face(UP, z=t)),
        extrude("e5", "s5", 30, "cut", flip=True),
        {"op": "sf_mirror_on", "id": "m1", "run": _mirror("m1", "e5", "mid"),
         "features": ["e5"], "needs": ["mid"]},
        chamfer("c2", line(Y, x=a, z=0), 1),
        {"op": "hole_at", "id": "h1", "face": face(UP, z=t), "at": [33, 30, t],
         "extent": "all", "diameter": 4, "hole_type": "counterbore", "cbore_diameter": 7,
         "cbore_depth": 1.5},
        dict(fillet("f3", line([1, 0, -1], 2), 0.8), needs=["e2"]),
        chamfer("c3", circle(1.6, x=0, z=54, y=30 + p["pcd"]), 0.4),
    ]  # fmt: skip


def _mirror(name, feature, plane):
    """Mirror about a construction plane (the golden steps only know the origin's planes and faces)."""

    def run(b, _step):
        from fission180 import pattern

        options = {"pattern_type": "features", "objects": [(b.objects[feature], "")],
                   "plane": (b.objects[plane], "")}  # fmt: skip
        b.objects[name] = pattern.build("mirror", options, name=name)
        b.ops[name] = "fusion_pattern"
        b.doc.recompute()

    return run


BRACKET = Part(
    "bracket", bracket,
    {"a": 70, "b": 80, "t": 6, "d": 60, "r": 11, "pcd": 17, "n": 4, "again": ()},
    {
        "a": outline("s1", _bracket_profile), "b": outline("s1", _bracket_profile),
        "t": outline("s1", _bracket_profile),
        "again": outline("s1", _bracket_profile, lambda p: p["again"]),
        "d": deep("e1", "d", -1), "r": size("s3", bore_diameter=lambda p: 2 * p["r"]),
        "pcd": size("s4", bolt_x=lambda p: 30 + p["pcd"]),
        "n": edit("pattern_edit", "p1", quantity="n"),
    },
    [
        ("long", {"a": 150}), ("short", {"a": 66}), ("high", {"b": 170}), ("deep", {"d": 130}), ("thick", {"t": 13}),
        ("thin", {"t": 3}), ("fat_bore", {"r": 14}), ("small_bore", {"r": 5.5}), ("wide_ring", {"pcd": 21}),
        ("more_bolts", {"n": 8}), ("two_bolts", {"n": 2}), ("all", {"a": 140, "b": 160, "t": 12, "d": 110}),
        ("no_rounds", {"off": ("f1",)}), ("no_gusset", {"off": ("e2",)}),
        ("no_ring", {"off": ("p1",)}), ("no_bore", {"off": ("e3",)}),
        ("toe_again", {"again": ("toe",)}), ("wall_again", {"again": ("wall", "shelf")}),
        ("bevel_early", {"moved": (("c2", "before", "s3"),)}),
        ("round_late", {"moved": (("f2", "after", "c2"),)}),
    ],
)  # fmt: skip


# ---- a box for electronics
def _box_outline(p):
    w, d = p["w"], p["d"]
    if p["shape"] == "cut":  # a corner cut off
        return [("front", (0, 0)), ("right", (w, 0)), ("slant", (w, d - 22)), ("back", (w - 22, d)),
                ("left", (0, d))]  # fmt: skip
    if p["shape"] == "L":
        return [("front", (0, 0)), ("right", (w, 0)), ("in1", (w, d - 25)), ("in2", (w - 40, d - 25)),
                ("back", (w - 40, d)), ("left", (0, d))]  # fmt: skip
    return [("front", (0, 0)), ("right", (w, 0)), ("back", (w, d)), ("left", (0, d))]


def box(p):
    """An electronics box: rounded, shelled, posts with screw holes, vents, a plug's window, feet, a
    rounded rim."""
    w, d, h, t = p["w"], p["d"], p["h"], p["t"]
    corners = [(0, 0), (w, 0), (0, d)] + ([(w, d)] if p["shape"] == "" else [])
    posts = [(16, 16), (50, 16), (16, 40)]
    feet = [(15, 12), (50, 12), (15, 40)]
    return [
        sketch("s1", "XY", [poly("base", _box_outline(p))]),
        drawn("s1", _box_outline(p)),
        extrude("e1", "s1", h, "new_body"),
        fillet("f1", {"any_of": [line(UP, x=a, y=b) for a, b in corners]}, p["r"]),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=h), "inside": t},
        sketch("s2", "XY", [disc("p%d" % i, x, y, 4) for i, (x, y) in enumerate(posts)], t,
               face(UP, z=t)),
        extrude("e2", "s2", 9),
        dict(chamfer("c1", circle(4, len(posts), z=t + 9), 0.6), needs=["e2"]),
        dict(sketch("s3", "XY", [disc("q%d" % i, x, y, 1.4) for i, (x, y) in enumerate(posts)],
                    t + 9, near(face(UP, z=t + 9), posts[0][0], posts[0][1], t + 9)), needs=["e2"]),
        extrude("e3", "s3", 7, "cut", flip=True),
        sketch("s4", "XZ", [rect("vent", 14, 14, 17, 22)], 0, face(FRONT, y=0)),
        extrude("e4", "s4", t + 4, "cut", flip=True),
        dict({"op": "rectangular_pattern", "id": "p1", "features": ["e4"], "direction": "X",
              "quantity": p["n"], "distance": 6}, **FULL),
        sketch("s5", "YZ", [rect("plug", 14, 8, 28, 17)], w, face(X, x=w)),
        extrude("e5", "s5", t + 4, "cut", flip=True),
        fillet("f2", {"any_of": [line(X, y=y, z=z, x="max") for y in (14, 28) for z in (8, 17)]}, 2),
        sketch("s6", "XY", [disc("foot%d" % i, x, y, 5) for i, (x, y) in enumerate(feet)], 0,
               face(DOWN, z=0)),
        extrude("e6", "s6", 2, flip=True),
        chamfer("c2", circle(5, len(feet), z=-2), 0.5),
        fillet("f3", line(X, y=0, z=h), 0.8),
        {"op": "hole_at", "id": "h1", "face": face(LEFT, x=0), "at": [0, 27, 16],
         "depth": t + 3, "diameter": 5},
        chamfer("c3", circle(2.5, x=0), 0.5),
    ]  # fmt: skip


BOX = Part(
    "box", box, {"w": 100, "d": 70, "h": 32, "t": 2, "r": 5, "n": 6, "shape": "", "again": ()},
    {
        "w": outline("s1", _box_outline), "d": outline("s1", _box_outline),
        "shape": outline("s1", _box_outline),
        "again": outline("s1", _box_outline, lambda p: p["again"]),
        "h": deep("e1", "h"), "t": edit("sf_shell_edit", "sh", inside="t"),
        "r": edit("blend_edit", "f1", radius="r"), "n": edit("pattern_edit", "p1", quantity="n"),
    },
    [
        ("wide", {"w": 210}), ("deep", {"d": 160}), ("high", {"h": 75}), ("low", {"h": 24}),
        ("small", {"w": 85, "d": 58}), ("thick", {"t": 4}), ("rounder", {"r": 11}),
        ("corner_cut", {"shape": "cut"}), ("ell", {"shape": "L"}),
        ("wide_ell", {"shape": "L", "w": 160, "d": 120}), ("more_vents", {"n": 11}),
        ("no_rounds", {"off": ("f1",)}), ("no_vents", {"off": ("p1",)}),
        ("no_posts", {"off": ("e2",)}), ("front_again", {"again": ("front",)}),
        ("all_again", {"again": ("front", "right", "back", "left")}),
        ("vents_late", {"moved": (("f3", "before", "s4"),)}),
        ("feet_early", {"moved": (("f2", "after", "c2"),)}),
    ],
)  # fmt: skip


# ---- a pulley, turned
def _pulley_profile(p):
    rb, rh, ro, ri, hh, hr, web = (p[k] for k in ("rb", "rh", "ro", "ri", "hh", "hr", "web"))
    if p["shape"] == "flat":  # no rim: the web runs out to the edge
        return [("under", (rb, 0)), ("rim", (ro, 0)), ("web", (ro, web)), ("hub", (rh, web)),
                ("end", (rh, hh)), ("bore", (rb, hh))]  # fmt: skip
    return [("under", (rb, 0)), ("rim", (ro, 0)), ("crown", (ro, hr)), ("inner", (ri, hr)),
            ("web", (ri, web)), ("hub", (rh, web)), ("end", (rh, hh)), ("bore", (rb, hh))]  # fmt: skip


def pulley(p):
    """A turned pulley: rounds at the web, lightening holes, a keyway, a groove, a set screw."""
    rb, rh, ro, ri, hh, hr, web = (p[k] for k in ("rb", "rh", "ro", "ri", "hh", "hr", "web"))
    flat = p["shape"] == "flat"
    mid, ring = 6, p["ring"]
    steps = [
        sketch("s1", "XZ", [poly("half", _pulley_profile(p))]),
        drawn("s1", _pulley_profile(p)),
        {
            "op": "sf_revolve",
            "id": "r1",
            "profile": "s1",
            "axis": "Z",
            "type": "full",
            "operation": "new_body",
        },
        fillet("f1", circle(rh, z=web), 3),
        dict(fillet("f2", circle(ri, z=web), 2), needs=["crown"]),
        chamfer("c1", circle(rh, z=hh), 1),
        chamfer("c2", circle(rb, z=0), 0.5),
        sketch("s2", "XY", [disc("light", 23, 0, 3.5)], web, face(UP, z=web)),
        extrude("e2", "s2", 40, "cut", flip=True),
        {"op": "circular_pattern", "id": "p1", "features": ["e2"], "axis": "Z", "quantity": p["n"]},
        sketch("s3", "XY", [rect("key", -1.5, 0, 1.5, 10.5)], hh, face(UP, z=hh)),
        extrude("e3", "s3", 90, "cut", flip=True),
        sketch("s4", "XZ", [{"polyline": [[ring + 9, mid - 3], [ring, mid], [ring + 9, mid + 3]]}]),
        {
            "op": "sf_revolve",
            "id": "r2",
            "profile": "s4",
            "axis": "Z",
            "type": "full",
            "operation": "cut",
        },
        dict(fillet("f3", circle(ring, z=mid), 0.8), needs=["r2"]),
        chamfer("c3", near(circle(3.5, z=web), 23, 0, web), 0.7),
        sketch("s5", "XZ", [disc("screw", 0, 23, 1.2)]),
        extrude("e5", "s5", 60, "cut"),
        chamfer("c4", circle(ro, z=0), 0.6),
        {"op": "thread", "id": "t1", "faces": cylinder(rh), "modeled": False},
    ]
    return [s for s in steps if not (flat and s["id"] == "f2")]


def _groove(b, p):
    s = b.objects["s4"]
    geos = list(s.Geometry)
    pts = [V(p["ring"] + 9, 3, 0), V(p["ring"], 6, 0), V(p["ring"] + 9, 9, 0)]
    for geo, a, z in zip(geos, pts, pts[1:] + pts[:1]):
        geo.StartPoint, geo.EndPoint = V(-9e3, -9e3, 0), z
        geo.StartPoint = a
    s.Geometry = geos


_half = outline("s1", _pulley_profile)
PULLEY = Part(
    "pulley", pulley,
    {"rb": 5, "rh": 12, "ro": 40, "ri": 34, "hh": 30, "hr": 16, "web": 6, "n": 6, "ring": 36, "shape": "",
     "again": ()},
    dict({k: _half for k in ("rb", "rh", "ro", "ri", "hh", "hr", "web", "shape")},
         again=outline("s1", _pulley_profile, lambda p: p["again"]),
         n=edit("pattern_edit", "p1", quantity="n"),
         ring=_groove),
    [
        ("big", {"ro": 42, "ri": 32}), ("slim_rim", {"ro": 39, "ri": 31}), ("thick_web", {"web": 11}),
        ("high_hub", {"hh": 75}), ("fat_hub", {"rh": 15, "rb": 9}), ("high_rim", {"hr": 45}),
        ("no_rim", {"shape": "flat"}), ("more_holes", {"n": 8}), ("three_holes", {"n": 3}),
        ("everything", {"ro": 43, "ri": 33.5, "rh": 14, "rb": 8, "hh": 60, "web": 13, "hr": 40}),
        ("deep_groove", {"ring": 37.5}),
        ("no_key", {"off": ("e3",)}), ("no_holes", {"off": ("p1",)}), ("no_groove", {"off": ("r2",)}),
        ("web_again", {"again": ("web",)}), ("hub_again", {"again": ("hub", "end")}),
        ("key_early", {"moved": (("s3", "before", "s2"), ("e3", "after", "s3"))}),
        ("bevel_early", {"moved": (("c4", "before", "f1"),)}),
    ],
)  # fmt: skip


# ---- a heat sink
def heatsink(p):
    """A heat sink: a fin and its row, a channel milled across them, screw holes mirrored, one fin's
    rim rounded, a sensor pocket under it."""
    w, d, h, n, tall, gap = (p[k] for k in ("w", "d", "h", "n", "tall", "gap"))
    top = h + tall
    eighth = 10 + 7 * gap
    return [
        sketch("s1", "XY", [rect("base", 0, 0, w, d)]),
        extrude("e1", "s1", h, "new_body"),
        fillet("f1", line(UP, 4), 3),
        sketch("s2", "XY", [rect("fin", 8, 4, 10, 44)], h, face(UP, z=h)),
        extrude("e2", "s2", tall),
        dict({"op": "rectangular_pattern", "id": "p1", "features": ["e2"], "direction": "X",
              "quantity": n, "distance": gap}, **FULL),
        fillet("f2", {"any_of": [line(Y, x=8, z=top), line(Y, x=10, z=top)]}, 0.6),
        sketch("s3", "XY", [rect("mill", -2, 20, 300, 26)], top,
               near(face(UP, z=top), 8 + gap, 24, top)),
        extrude("e3", "s3", 9, "cut", flip=True),
        # (on both pieces of an edge the channel cuts: on the whole of it without the channel)
        dict(chamfer("c1", line(Y, 1 if "e3" in p.get("off", ()) else 2, x=8 + gap, z=top), 0.4),
             needs=["p1"]),
        sketch("s4", "XY", [disc("screw", 4, 24, 1.5)], h, near(face(UP, z=h), 4, 24, h)),
        extrude("e4", "s4", 30, "cut", flip=True),
        {"op": "construct", "id": "mid", "preset": "Midplane",
         "refs": [{"face": face(LEFT, x=0)}, {"face": face(X, x=w)}]},
        {"op": "sf_mirror_on", "id": "m1", "run": _mirror("m1", "e4", "mid"), "features": ["e4"],
         "needs": ["mid"]},
        dict(chamfer("c2", circle(1.5, x=w - 4, z=0), 0.5), needs=["m1"]),
        sketch("s5", "XY", [rect("sensor", 20, 16, 34, 30)], 0, face(DOWN, z=0)),
        extrude("e5", "s5", 2, "cut"),
        fillet("f3", {"type": "line", "parallel": UP, "count": 4,
                      "at": at(z=1)}, 1.5),
        {"op": "hole_at", "id": "h1", "face": face(X, x=w), "at": [w, 24, h / 2.0], "depth": 5,
         "diameter": 2},
        chamfer("c3", line(X, y=0, z=0), 0.5),
    ] + ([
        dict(sketch("s6", "YZ", [disc("eye", 10, 9, 1)], eighth, face(X, x=eighth)), needs=["p1"]),
        extrude("e6", "s6", 300, "cut", flip=True),
    ] if n > 7 else [])  # fmt: skip


HEATSINK = Part(
    "heatsink", heatsink, {"w": 80, "d": 48, "h": 5, "n": 8, "tall": 18, "gap": 8},
    {
        "w": size("s1", base_width="w"), "d": size("s1", base_height="d"), "h": deep("e1", "h"),
        "tall": deep("e2", "tall"), "n": edit("pattern_edit", "p1", quantity="n"),
        "gap": edit("pattern_edit", "p1", distance="gap"),
    },
    [
        ("wide", {"w": 170}), ("deep", {"d": 90}), ("thick", {"h": 10}), ("thin", {"h": 3.6}),
        ("tall_fins", {"tall": 18.5}), ("more_fins", {"n": 9}), ("few_fins", {"n": 4}),
        ("wide_gap", {"gap": 9.5}), ("two_fins", {"n": 2}),
        ("big", {"w": 160, "d": 100, "h": 9, "n": 14}), ("no_mill", {"off": ("e3",)}),
        ("no_rounds", {"off": ("f1",)}), ("no_sensor", {"off": ("f3",)}),
        ("no_mirror", {"off": ("m1",)}), ("no_mirror_wide", {"w": 170, "off": ("m1",)}),
        ("bevel_early", {"moved": (("c3", "before", "s2"),)}),
    ],
)  # fmt: skip


# ---- a valve block: three bodies made one
def block(p):
    """A block, a round tower made as a body of its own and joined, a third body cut out of both."""
    w, h, r, tall = p["w"], p["h"], p["r"], p["tall"]
    top, left = h + tall, 0 if "pp" in p.get("off", ()) else -2
    return [
        sketch("s1", "XY", [rect("base", 0, 0, w, 50)]),
        extrude("e1", "s1", h, "new_body"),
        fillet("f1", line(UP, 4), 4),
        sketch("s2", "XY", [disc("tower", 30, 25, r)], h, face(UP, z=h)),
        extrude("e2", "s2", tall, "new_body"),
        fillet("f2", circle(r, z=top), 2),
        sketch("s3", "XY", [disc("bore", 30, 25, 5)], top, face(UP, z=top)),
        extrude("e3", "s3", 36, "cut", flip=True),
        {"op": "combine", "id": "k1", "target": "e1", "tools": ["e2"], "operation": "join"},
        fillet("f3", circle(r, z=h), 3),
        {"op": "sf_primitive", "id": "pipe", "kind": "cylinder", "plane": "XZ", "x": 30, "y": 32,
         "diameter": 6, "height": 60, "operation": "new_body"},
        {"op": "combine", "id": "k2", "target": "e1", "tools": ["pipe"], "operation": "cut"},
        sketch("s4", "XY", [disc("screw", 58, 12, 2), disc("other", 58, 38, 2)], h,
               near(face(UP, z=h), 60, 40, h)),
        extrude("e4", "s4", 80, "cut", flip=True),
        chamfer("c1", circle(2, 2, z=h), 0.7),
        chamfer("c2", circle(5, z=top), 0.6),
        {"op": "hole_at", "id": "h1", "face": face(X, x=w), "at": [w, 25, 8], "depth": 12,
         "diameter": 5, "hole_type": "countersink", "csink_diameter": 9, "csink_angle": 90},
        {"op": "press_pull", "id": "pp", "distance": 2, "faces": face(LEFT, x=0)},
        chamfer("c3", line(Y, x=left, z=0), 1),
        sketch("s5", "XY", [rect("groove", 8, 8, 12, 42)], h, near(face(UP, z=h), 60, 40, h)),
        extrude("e5", "s5", 2, "cut", flip=True),
        fillet("f4", line(UP, 4, z=h - 1), 1),
    ]  # fmt: skip


BLOCK = Part(
    "block", block, {"w": 80, "h": 20, "r": 12, "tall": 30},
    {
        "w": size("s1", base_width="w"), "h": deep("e1", "h"), "tall": deep("e2", "tall"),
        "r": size("s2", tower_diameter=lambda p: 2 * p["r"]),
    },
    [
        ("wide", {"w": 180}), ("short", {"w": 68}), ("thick", {"h": 45}), ("thin", {"h": 16}),
        ("tall", {"tall": 80}), ("low", {"tall": 24}), ("fat", {"r": 15}), ("slim", {"r": 8.5}),
        ("all", {"w": 150, "h": 40, "tall": 70, "r": 15}), ("no_rounds", {"off": ("f1",)}),
        ("no_tower_round", {"off": ("f2",)}), ("no_seam", {"off": ("f3",)}),
        ("no_cross", {"off": ("k2", "pipe")}), ("no_press", {"off": ("pp",)}),
        ("groove_early", {"moved": (("s5", "before", "s4"), ("e5", "after", "s5"))}),
    ],
)  # fmt: skip


# ---- a flanged elbow, swept
def elbow(p):
    """A bent pipe with a flange at each end, bolt holes, a rounded neck, a tapping on top."""
    r, thick, leg = p["r"], p["thick"], p["leg"]
    out = r + 3
    bend = 25.0
    path = [{"line": [0, 0, leg, 0]}, {"arc": [leg, bend, bend, -90, 0]},
            {"line": [leg + bend, bend, leg + bend, bend + 40]}]  # fmt: skip
    end = bend + 40
    return [
        {"op": "sf_curves", "id": "path", "plane": "XZ", "curves": path},
        sketch("s1", "YZ", [disc("out", 0, 0, out)]),
        {"op": "sf_sweep", "id": "w1", "profile": "s1", "path": "path", "operation": "new_body"},
        sketch("s2", "YZ", [disc("f1", 0, 0, 24)], 0, face(LEFT, x=0)),
        extrude("e1", "s2", thick),
        sketch("s3", "XY", [disc("f2", leg + bend, 0, 24)], end, face(UP, z=end)),
        extrude("e2", "s3", thick, flip=True),
        sketch("s4", "YZ", [disc("in", 0, 0, r)]),
        {"op": "sf_sweep", "id": "w2", "profile": "s4", "path": "path", "operation": "cut"},
        sketch("s5", "YZ", [disc("bolt", 19, 0, 2)], 0, face(LEFT, x=0)),
        extrude("e3", "s5", 12, "cut"),
        {"op": "circular_pattern", "id": "p1", "features": ["e3"], "axis": "X", "quantity": p["n"]},
        fillet("f1", circle(out, x=thick), 1.5),
        fillet("f2", circle(24, x=0), 1),
        dict(chamfer("c1", circle(r, x=0), 0.8), needs=["w2"]),
        dict(chamfer("c2", circle(r, z=end), 0.8), needs=["w2"]),
        sketch("s6", "XY", [disc("tap", leg + bend + 19, 0, 2)], end, face(UP, z=end)),
        extrude("e4", "s6", 12, "cut", flip=True),
        {"op": "circular_pattern", "id": "p2", "features": ["e4"], "quantity": 3, "needs": ["w2"],
         "axis": {"face": {"type": "cylinder", "radius": r, "at": at(z="max"), "count": 1}}},
        chamfer("c3", circle(24, z=end), 1),
    ]  # fmt: skip


def _leg(b, p):
    s = b.objects["path"]
    leg = p["leg"]
    geos = list(s.Geometry)
    for i in reversed(range(len(s.Constraints))):
        s.delConstraint(i)
    geos[0].EndPoint = V(leg, 0, 0)
    geos[1].Center = V(leg, 25, 0)
    geos[2].StartPoint, geos[2].EndPoint = V(-9e3, 0, 0), V(leg + 25, 65, 0)
    geos[2].StartPoint = V(leg + 25, 25, 0)
    s.Geometry = geos


ELBOW = Part(
    "elbow", elbow, {"r": 10, "thick": 5, "leg": 40, "n": 4},
    {"r": each(size("s1", out_diameter=lambda p: 2 * p["r"] + 6),
               size("s4", in_diameter=lambda p: 2 * p["r"])),
     "thick": each(deep("e1", lambda p: p["thick"]), deep("e2", lambda p: -p["thick"])),
     "leg": _leg, "n": edit("pattern_edit", "p1", quantity="n")},
    [
        ("fat", {"r": 12}), ("slim", {"r": 5}), ("thick", {"thick": 9}), ("thin", {"thick": 3}),
        ("more", {"n": 7}), ("no_ring", {"off": ("p1",)}), ("no_bore", {"off": ("w2",)}),
        ("no_neck", {"off": ("f1",)}), ("bore_late", {"moved": (("c3", "before", "f1"),)}),
        ("both", {"r": 12, "thick": 8, "n": 6}),
    ],
)  # fmt: skip


# ---- a housing with drafted walls
def cover(p):
    """A drafted, rounded and shelled cover with bosses, a rib, a window and a rim."""
    w, d, h, t, a = p["w"], p["d"], p["h"], p["t"], p["a"]
    walls = {"type": "plane", "along": UP, "count": 4}
    return [
        sketch("s1", "XY", [rect("base", 0, 0, w, d)]),
        extrude("e1", "s1", h, "new_body"),
        {"op": "sf_draft", "id": "d1", "plane": "XY", "faces": walls, "angle": a},
        fillet("f1", {"type": "line", "not_on_faces": {"any_of": [face(UP, z=h), face(DOWN, z=0)]},
                      "count": 4}, p["r"]),
        fillet("f2", line(X, y="min", z=0), 2),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=h), "inside": t},
        sketch("s2", "XY", [disc("b0", 20, 15, 4), disc("b1", 55, 15, 4), disc("b2", 20, 35, 4)], t,
               face(UP, z=t)),
        extrude("e2", "s2", 12),
        dict(fillet("f3", circle(4, 3, z=t), 1), needs=["e2"]),
        dict(sketch("s3", "XY", [disc("h0", 20, 15, 1.5), disc("h1", 55, 15, 1.5),
                                 disc("h2", 20, 35, 1.5)],
                    t + 12, near(face(UP, z=t + 12), 55, 15, t + 12)), needs=["e2"]),
        extrude("e3", "s3", 9, "cut", flip=True),
        {"op": "sf_curves", "id": "rl", "plane": "XZ", "offset": -15,
         "curves": [{"line": [20, 10, 55, 10]}]},
        {"op": "sf_rib", "id": "rib", "kind": "rib", "curves": "rl", "thickness": 1.5,
         "needs": ["e2"]},
        sketch("s4", "XZ", [rect("window", 30, 14, 45, 20)]),
        extrude("e4", "s4", 8, "cut", flip=True),
        chamfer("c1", dict(circle(1.5, 3, z=t + 12)), 0.4),
        {"op": "hole_at", "id": "h1", "face": face(DOWN, z=0), "at": [40, 25, 0], "extent": "all",
         "diameter": 6},
        chamfer("c2", circle(3, z=0), 1),
    ]  # fmt: skip


COVER = Part(
    "cover", cover, {"w": 80, "d": 50, "h": 26, "t": 2, "a": 2, "r": 5},
    {
        "w": size("s1", base_width="w"), "d": size("s1", base_height="d"), "h": deep("e1", "h"),
        "t": edit("sf_shell_edit", "sh", inside="t"), "a": edit("sf_draft_edit", "d1", angle="a"),
        "r": edit("blend_edit", "f1", radius="r"),
    },
    [
        ("wide", {"w": 170}), ("deep", {"d": 110}), ("high", {"h": 60}), ("low", {"h": 23}),
        ("thick", {"t": 3.5}), ("steep", {"a": 8}), ("rounder", {"r": 9}),
        ("no_rounds", {"off": ("f1",)}), ("no_window", {"off": ("e4",)}), ("no_rib", {"off": ("rib",)}),
        ("no_boss_rounds", {"off": ("f3",)}), ("all", {"w": 160, "d": 100, "h": 50, "t": 3, "a": 5}),
        ("hole_early", {"moved": (("h1", "before", "s4"),)}),
    ],
)  # fmt: skip


# ---- a clamp cut in two
def clamp(p):
    """A shaft clamp: bored, split in two bodies, one half's face pushed, screws through both."""
    w, h, d, r = p["w"], p["h"], p["d"], p["r"]
    mid, low = 20, 0 if "mf" in p.get("off", ()) else -5
    return [
        sketch("s1", "XZ", [rect("base", 0, 0, w, h)]),
        extrude("e1", "s1", d, "new_body", flip=True),
        sketch("s2", "XZ", [disc("shaft", 30, mid, r)], 0, face(FRONT, y=0)),
        extrude("e2", "s2", 300, "cut", flip=True),
        chamfer("c1", circle(r, y=0), 1),
        fillet("f1", line(Y, 2, z=h), 4),
        sketch("s3", "XY", [disc("m1", 9, 12, 2.2), disc("m2", 51, 12, 2.2)], h, face(UP, z=h)),
        extrude("e3", "s3", 300, "cut", flip=True),
        sketch("s4", "XY", [disc("n1", 9, 12, 4), disc("n2", 51, 12, 4)], h, face(UP, z=h)),
        extrude("e4", "s4", 4, "cut", flip=True),
        dict(chamfer("c2", circle(4, 2, z=h), 0.5), needs=["e4"]),
        {"op": "construct", "id": "cutter", "preset": "OffsetPlane",
         "refs": [{"face": face(DOWN, z=0)}], "values": {"distance": -mid}},
        {"op": "split_on", "id": "x1", "run": _split("x1", "e1", "cutter"), "needs": ["cutter"]},
        {"op": "move_face", "id": "mf", "faces": face(DOWN, z=0), "move": [0, 0, -5]},
        dict(chamfer("c3", line(X, y=0, z=-5), 1), needs=["mf"]),
        fillet("f2", line(UP, 1, x=0, y=d, z=(mid + low) / 2.0), 2),
        {"op": "hole_at", "id": "h1", "face": face(LEFT, x=0), "at": [0, d / 2.0, 6], "depth": 6,
         "diameter": 3},
    ]  # fmt: skip


def _split(name, body, plane):
    def run(b, _step):
        from fission180 import bodies, split

        b.objects[name] = split.build({"body": bodies.body_of(b.objects[body]),
                                       "tools": [(b.objects[plane], "")], "extend": True})  # fmt: skip
        b.ops[name] = "split_body"
        b.doc.recompute()
        # (the body that was split keeps the bigger piece: here it goes on with the lower one)
        b.body = min((o for o in b.doc.Objects if o.isDerivedFrom("PartDesign::Body")),
                     key=lambda body: bodies.global_shape(body).BoundBox.ZMin)  # fmt: skip

    return run


CLAMP = Part(
    "clamp", clamp, {"w": 60, "h": 40, "d": 24, "r": 10},
    {"w": size("s1", base_width="w"), "h": size("s1", base_height="h"), "d": deep("e1", "d", -1),
     "r": size("s2", shaft_diameter=lambda p: 2 * p["r"])},
    [
        ("wide", {"w": 130}), ("high", {"h": 90}), ("deep", {"d": 60}), ("fat", {"r": 13}),
        ("slim", {"r": 4}), ("all", {"w": 100, "h": 70, "d": 50, "r": 13}),
        ("no_rounds", {"off": ("f1",)}), ("no_sinks", {"off": ("e4",)}), ("no_push", {"off": ("mf",)}),
        ("bevel_late", {"moved": (("c1", "after", "c2"),)}),
    ],
)  # fmt: skip


# ---- a knob: polygon, text, curved faces
def _knob_outline(p):
    import math

    n, r = p["n"], p["r"]
    return [("side%d" % i, (r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)))
            for i in range(n)]  # fmt: skip


def knob(p):
    """A six-sided knob: rounded corners, a turned cap, a stem with a flat, a pointer."""
    n, r, h, stem = p["n"], p["r"], p["h"], p["stem"]
    return [
        sketch("s1", "XY", [poly("hex", _knob_outline(p))]),
        drawn("s1", _knob_outline(p)),
        extrude("e1", "s1", h, "new_body"),
        fillet("f1", {"type": "line", "parallel": UP, "count": n}, 2),
        sketch("s2", "XY", [disc("cap", 0, 0, 8)], h, face(UP, z=h)),
        extrude("e2", "s2", 4),
        fillet("f2", circle(8, z=h + 4), 1.5),
        fillet("f3", circle(8, z=h), 1),
        sketch("s3", "XY", [disc("stem", 0, 0, stem)], 0, face(DOWN, z=0)),
        extrude("e3", "s3", 10, flip=True),
        chamfer("c1", circle(stem, z=-10), 0.5),
        sketch("s4", "XY", [rect("flat", 3, -9, 12, 9)], -10, face(DOWN, z=-10)),
        extrude("e4", "s4", 6, "cut"),
        sketch("s5", "XY", [disc("bore", 0, 0, 1.5)], -10, face(DOWN, z=-10)),
        extrude("e5", "s5", 9, "cut"),
        sketch("s6", "XY", [rect("mark", 3, -0.5, 6, 0.5)], h + 4, face(UP, z=h + 4)),
        extrude("e6", "s6", 0.5, "cut", flip=True),
        chamfer("c2", circle(1.5, z=-10), 0.3),
        {"op": "circular_pattern", "id": "p1", "features": ["e6"], "axis": "Z", "quantity": 3},
    ]  # fmt: skip


KNOB = Part(
    "knob", knob, {"n": 6, "r": 18, "h": 12, "stem": 5},
    {"n": outline("s1", _knob_outline), "r": outline("s1", _knob_outline), "h": deep("e1", "h"),
     "stem": size("s3", stem_diameter=lambda p: 2 * p["stem"])},
    [
        ("big", {"r": 45}), ("high", {"h": 40}), ("low", {"h": 4}), ("eight", {"n": 8, "off": ("f1",)}),
        ("five", {"n": 5, "off": ("f1",)}), ("three", {"n": 3, "r": 30, "off": ("f1",)}), ("fat_stem", {"stem": 8}),
        ("slim_stem", {"stem": 4}), ("all", {"r": 40, "h": 30, "stem": 9}),
        ("no_rounds", {"off": ("f1",)}), ("no_flat", {"off": ("e4",)}), ("no_neck", {"off": ("f3",)}),
        ("bevel_early", {"moved": (("f2", "after", "e5"),)}),
    ],
)  # fmt: skip


# ---- sheet metal
def chassis(p):
    """A folded chassis: a floor, two walls, a lip at the front, a hem on it, cut-outs in the floor
    and in a wall, rounded corners."""
    w, d, wall = p["w"], p["d"], p["wall"]
    return [
        sketch("s1", "XY", [rect("floor", 0, 0, w, d)]),
        {"op": "sf_flange", "id": "f1", "kind": "base", "profile": "s1"},
        {"op": "sf_flange", "id": "f2", "kind": "edge", "edges": [[w, d / 2.0, 1]],
         "options": {"height": wall}},
        {"op": "sf_flange", "id": "f3", "kind": "edge", "edges": [[0, d / 2.0, 1]],
         "options": {"height": wall}},
        sketch("s2", "XY", [disc("vent", 30, 20, 4)], 1, face(UP, z=1)),
        extrude("e1", "s2", 10, "cut", flip=True),
        dict({"op": "rectangular_pattern", "id": "p1", "features": ["e1"], "direction": "X",
              "quantity": p["n"], "distance": 12}, **FULL),
        {"op": "sf_flange", "id": "f4", "kind": "edge", "edges": [[w / 2.0, 0, 1]],
         "options": {"height": 12}},
        sketch("s3", "YZ", [rect("window", 15, 8, 35, 14)], w, face(X, x=w)),
        extrude("e2", "s3", 8, "cut", flip=True),
        sketch("s4", "XY", [rect("slot", 24, 34, 60, 38)], 1, face(UP, z=1)),
        extrude("e3", "s4", 10, "cut", flip=True),
        sketch("s5", "YZ", [disc("jack", 45, 10, 2)], 0, face(LEFT, x=0)),
        extrude("e4", "s5", 8, "cut"),
        chamfer("c1", circle(4, z=1, x=30), 0.2),
        chamfer("c2", circle(2, x="min"), 0.2),
    ]  # fmt: skip


CHASSIS = Part(
    "chassis", chassis, {"w": 100, "d": 60, "wall": 25, "n": 3},
    {"w": size("s1", floor_width="w"), "d": size("s1", floor_height="d"),
     "wall": each(edit("sf_flange_edit", "f2", height="wall"),
                  edit("sf_flange_edit", "f3", height="wall")),
     "n": edit("pattern_edit", "p1", quantity="n")},
    [
        ("wide", {"w": 200}), ("narrow", {"w": 75}), ("deep", {"d": 120}), ("high", {"wall": 50}),
        ("low", {"wall": 18}), ("more", {"n": 4}), ("one_less", {"n": 2}),
        ("no_lip", {"off": ("f4",)}), ("no_window", {"off": ("e2",)}), ("no_slot", {"off": ("e3",)}),
        ("no_vents", {"off": ("p1",)}), ("both", {"w": 150, "d": 90, "wall": 35}),
        ("slot_early", {"moved": (("s4", "before", "s2"), ("e3", "after", "s4"))}),
    ],
)  # fmt: skip


# ---- a body that was imported (STEP), and worked on
def imported(p):
    """A bracket somebody else made, read from a STEP file; a hole taken out, a side pushed, moved
    and scaled, then built on."""
    off = p.get("off", ())
    push = 0 if "pp" in off else p["push"]
    dx = 0 if "mv" in off else p["dx"]
    k = 1.0 if "sc" in off else p["k"]
    top, w = 12 * k, 80 + push

    def over(x):
        return k * (x + dx)

    return [
        {"op": "import", "id": "imp", "run": _import_bracket},
        {"op": "delete_face", "id": "dl", "faces": cylinder(3, x=60, y=38)},
        {"op": "press_pull", "id": "pp", "distance": p["push"], "faces": face(X, x=80)},
        {"op": "move_bodies", "id": "mv", "bodies": ["imp"], "move_type": "translate", "dx": p["dx"]},
        {"op": "sf_scale", "id": "sc", "factor": p["k"]},
        fillet("f1", line(UP, 4, z=6 * k), 4),
        chamfer("c1", circle(12 * k, z=26 * k), 1),
        fillet("f2", circle(12 * k, z=top), 0.8),
        sketch("s1", "XY", [disc("through", 70, 6, 2.5)], top, face(UP, z=top)),
        extrude("e1", "s1", 80, "cut", flip=True),
        chamfer("c2", circle(2.5, z=top), 0.5),
        {"op": "hole_at", "id": "h1", "face": face(FRONT, y=0), "at": [30, 0, 5], "depth": 6,
         "diameter": 3},
        sketch("s2", "YZ", [rect("pad", 12, 2, 24, 8)], over(w), face(X, x=over(w))),
        extrude("e2", "s2", 5),
        fillet("f3", line(Y, 2, x=over(w) + 5), 1),
        sketch("s3", "XY", [rect("mark", 30, 1, 40, 4)], 0, face(DOWN, z=0)),
        extrude("e3", "s3", 1, "cut"),
        chamfer("c3", circle(5 * k, z=26 * k), 0.6),
    ]  # fmt: skip


def _import_bracket(b, _step):
    import os
    import tempfile

    from fission180 import step_import

    shape = P.makeBox(80, 50, 12).fuse(P.makeCylinder(12, 14, V(25, 25, 12)))
    for x, y, r in ((25, 25, 5), (60, 12, 3), (60, 38, 3)):
        shape = shape.cut(P.makeCylinder(r, 60, V(x, y, -5)))
    shape = shape.cut(P.makeBox(10, 10, 10, V(65, 18, 7))).removeSplitter()
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "bracket.step")
    shape.exportStep(path)
    made = step_import.import_file(b.doc, path)
    os.remove(path)
    os.rmdir(folder)
    b.body = made.bodies[0]
    b.objects["imp"] = b.body.Tip
    b.ops["imp"] = "import"


IMPORTED = Part(
    "imported", imported, {"push": 5, "dx": 4, "k": 1.1},
    {"push": props("pp", Distance="push"), "dx": edit("body_tool_edit", "mv", dx="dx"),
     "k": edit("sf_scale_edit", "sc", factor="k")},
    [
        ("push_more", {"push": 30}), ("push_in", {"push": -3}), ("away", {"dx": 9}),
        ("other_way", {"dx": 1}), ("bigger", {"k": 1.25}), ("smaller", {"k": 0.95}),
        ("no_push", {"off": ("pp",)}), ("no_scale", {"off": ("sc",)}), ("no_move", {"off": ("mv",)}),
        ("hole_again", {"off": ("dl",)}), ("all", {"push": 20, "dx": 2, "k": 1.2}),
        ("no_rounds", {"off": ("f1",)}), ("pushed_late", {"moved": (("dl", "after", "pp"),)}),
        ("nothing_before", {"off": ("dl", "pp", "mv", "sc")}),
    ],
)  # fmt: skip


# ---- a form body, built on
def formed(p):
    """A form (a rounded block with a flat top held sharp): a knob on its top, bored, cut open at the
    bottom, a slot through its side."""
    top, r = p["top"], p["r"]
    return [
        {"op": "form", "id": "fm", "run": _form(p)},
        sketch("s1", "XY", [disc("boss", 0, 0, r)], top, face(UP, z=top)),
        extrude("e1", "s1", 8),
        fillet("f1", circle(r, z=top), 1),
        chamfer("c1", circle(r, z=top + 8), 0.8),
        sketch("s2", "XY", [disc("bore", 0, 0, 3)], top + 8, face(UP, z=top + 8)),
        extrude("e2", "s2", 6, "cut", flip=True),
        dict(chamfer("c2", circle(3, z=top + 8), 0.5), needs=["e2"]),
        sketch("s3", "XZ", [rect("under", -200, -200, 200, p["cut"])], -200),
        extrude("e3", "s3", 400, "cut"),
        sketch("s4", "XY", [rect("pocket", -4, -4, 4, 4)], p["cut"], face(DOWN, z=p["cut"])),
        extrude("e4", "s4", 5, "cut"),
        fillet("f2", line(UP, 4), 1),
        {"op": "hole_at", "id": "h1", "face": face(DOWN, z=p["cut"]), "at": [0, 8, p["cut"]],
         "depth": 4, "diameter": 2},
        {"op": "circular_pattern", "id": "p1", "features": ["h1"], "axis": "Z", "quantity": 4},
        sketch("s5", "XY", [disc("dot", 0, 14, 1)], top, face(UP, z=top)),
        extrude("e5", "s5", 2, "cut", flip=True),
    ]  # fmt: skip


def _cage(p):
    from Fission180Tests import form_shapes

    cage = form_shapes.creased_top(4, 40.0)
    points = cage.points.copy()
    points[:, 0] *= p["wide"]
    high = points[:, 2] > 20 - 1e-9
    points[high, 2] = p["top"]
    return cage.copy(points)


def _form(p):
    def run(b, _step):
        from fission180 import bodies, form

        b.objects["fm"] = form.make(b.doc, [("Body1", None, _cage(p))])[0]
        b.ops["fm"] = "form"
        b.doc.recompute()
        b.body = bodies.body_of(b.objects["fm"])

    return run


def _edit_form(b, p):
    from fission180 import form

    form.make(b.doc, [("Body1", b.objects["fm"], _cage(p))])


FORMED = Part(
    "formed", formed, {"top": 20, "wide": 1.0, "r": 8, "cut": -14},
    {"top": _edit_form, "wide": _edit_form, "r": size("s1", boss_diameter=lambda p: 2 * p["r"]),
     "cut": size("s3", under_height=lambda p: 200 + p["cut"])},
    [
        ("high", {"top": 40}), ("low", {"top": 12}), ("wide", {"wide": 2.0}), ("slim", {"wide": 0.8}),
        ("fat", {"r": 11}), ("thin", {"r": 5}), ("cut_more", {"cut": -8}), ("cut_less", {"cut": -17}),
        ("all", {"top": 30, "wide": 1.5, "r": 10, "cut": -10}), ("no_foot", {"off": ("f1",)}),
        ("no_bore", {"off": ("e2",)}), ("dot_early", {"moved": (("s5", "before", "s2"), ("e5", "after", "s5"))}),
    ],
)  # fmt: skip


# ---- a bottle
def bottle(p):
    """A bottle: lofted from a square to a circle, a neck, rounded, shelled, a thread."""
    a, h, r = p["a"], p["h"], p["r"]
    return [
        sketch("s1", "XY", [rect("foot", -a / 2.0, -a / 2.0, a / 2.0, a / 2.0)]),
        extrude("e1", "s1", h, "new_body"),
        fillet("f1", line(UP, 4), 6),
        sketch("s2", "XY", [disc("neck", 0, 0, r)], h, face(UP, z=h)),
        extrude("e2", "s2", 16),
        fillet("f2", {"any_of": [{"type": "line", "at": at(z=h), "count": 4},
                                 {"type": "circle", "radius": 6, "at": at(z=h), "count": 4}]}, 3),
        fillet("f3", circle(r, z=h), 2),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=h + 16), "inside": p["t"]},
        {"op": "thread", "id": "t1", "faces": cylinder(r), "modeled": False},
        chamfer("c1", circle(r, z=h + 16), 0.5),
        sketch("s3", "XZ", [rect("label", -8, 10, 8, 24)], a / 2.0, face(FRONT, y=-a / 2.0)),
        extrude("e3", "s3", 0.4, "cut", flip=True),
        dict(fillet("f4", line(Y, 4, y=-a / 2.0 + 0.2), 1), needs=["e3"]),
        sketch("s4", "XY", [disc("dimple", 0, 0, 7)], 0, face(DOWN, z=0)),
        extrude("e4", "s4", 0.8, "cut"),
        chamfer("c2", circle(7, z=0), 0.4),
    ]  # fmt: skip


def _square_foot(b, p):
    s, a = b.objects["s1"], p["a"] / 2.0
    pts = [V(-a, -a, 0), V(a, -a, 0), V(a, a, 0), V(-a, a, 0)]
    for i in reversed(range(len(s.Constraints))):
        s.delConstraint(i)
    geos = list(s.Geometry)
    for i, geo in enumerate(geos):
        geo.StartPoint, geo.EndPoint = V(-9e3, -9e3, 0), pts[(i + 1) % 4]
        geo.StartPoint = pts[i]
    s.Geometry = geos


BOTTLE = Part(
    "bottle", bottle, {"a": 40, "h": 60, "r": 10, "t": 1.5},
    {"a": _square_foot, "h": deep("e1", "h"), "r": size("s2", neck_diameter=lambda p: 2 * p["r"]),
     "t": edit("sf_shell_edit", "sh", inside="t")},
    [
        ("fat", {"a": 80}), ("slim", {"a": 34}), ("tall", {"h": 120}), ("short", {"h": 32}),
        ("big_neck", {"r": 13}), ("small_neck", {"r": 7}), ("thick", {"t": 2.5}), ("thin", {"t": 0.9}),
        ("no_label", {"off": ("e3",)}), ("all", {"a": 60, "h": 100, "r": 13, "t": 2}),
        ("no_seam", {"off": ("f3",)}), ("dimple_early", {"moved": (("s4", "before", "s3"), ("e4", "after", "s4"))}),
    ],
)  # fmt: skip


# ---- parts made in place, in three components
def vise(p):
    """A base; a cover made in place on it (its outline, its bore and its screw holes projected from
    the base), a pin made in the bore. Everything is changed in the base."""
    w, h, r = p["w"], p["h"], p["r"]
    return [
        {"op": "comp", "id": "ca", "run": _component("A")},
        sketch("s1", "XY", [rect("base", 0, 0, w, 40)]),
        extrude("e1", "s1", h, "new_body"),
        fillet("f1", line(UP, 4), 4),
        sketch("s2", "XY", [disc("bore", 24, 20, r)], h, face(UP, z=h)),
        extrude("e2", "s2", 300, "cut", flip=True),
        sketch("s3", "XY", [disc("m1", 8, 8, 1.5), disc("m2", 40, 32, 1.5)], h, face(UP, z=h)),
        extrude("e3", "s3", 8, "cut", flip=True),
        chamfer("c1", circle(1.5, 2, z=h), 0.4),
        {"op": "comp", "id": "cb", "run": _component("B")},
        {"op": "place", "id": "s4", "run": _on_other("s4", "e3", h, None)},
        extrude("e4", "s4", p["cover"], "new_body"),
        chamfer("c2", circle(r, z=h + p["cover"]), 0.5),
        chamfer("c3", line(X, y=0, z=h + p["cover"]), 0.5),
        sketch("s5", "XY", [disc("knob", 24, 8, 2)], h + p["cover"], face(UP, z=h + p["cover"])),
        extrude("e5", "s5", 3),
        {"op": "comp", "id": "cc", "run": _component("C")},
        {"op": "place", "id": "s6", "run": _on_other("s6", "e3", h, r)},
        extrude("e6", "s6", 20, "new_body"),
        chamfer("c4", circle(r, z=h + 20), 0.8),
        sketch("s7", "XY", [disc("eye", 24, 20, 1.5)], h + 20, face(UP, z=h + 20)),
        extrude("e7", "s7", 15, "cut", flip=True),
    ]  # fmt: skip


def _component(label):
    def run(b, step):
        from fission180 import components

        part = components.new_component(b.doc, label)
        b.objects[step["id"]] = part
        b.ops[step["id"]] = "component"
        b.body = components.new_body_in(b.doc, part)
        b.doc.recompute()

    return run


def _on_other(name, other, h, radius):
    """A sketch on the top face of another component's body, its rims projected onto it: all of
    them, or only the one with that radius."""

    def run(b, _step):
        from fission180 import components, sketch_external

        owner = b.objects.get(other) or b.objects["e1"]  # (switched off: it is not built)
        tip = components.body_of(owner).Tip
        top = next(
            i
            for i, f in enumerate(tip.Shape.Faces, 1)
            if f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.z - h) < 1e-6
        )
        s = b.body.newObject("Sketcher::SketchObject", name)
        ref = components.reference_binder(b.body, tip, ["Face%d" % top], before=s)
        b.doc.recompute()
        s.AttachmentSupport, s.MapMode = [(ref, "Face1")], "FlatFace"
        b.doc.recompute()
        if radius is None:
            sketch_external.project_across(s, tip, "Face%d" % top)
        else:
            rim = next(
                i
                for i, e in enumerate(tip.Shape.Edges, 1)
                if e.Curve.TypeId == "Part::GeomCircle"
                and abs(e.Curve.Radius - radius) < 1e-6
                and abs(e.CenterOfMass.z - h) < 1e-6
            )
            sketch_external.project_across(s, tip, "Edge%d" % rim)
        b.objects[name] = s
        b.ops[name] = "sketch"
        b.doc.recompute()

    return run


VISE = Part(
    "vise", vise, {"w": 60, "h": 15, "r": 6, "cover": 4},
    {"w": size("s1", base_width="w"), "h": deep("e1", "h"), "cover": deep("e4", "cover"),
     "r": size("s2", bore_diameter=lambda p: 2 * p["r"])},
    [
        ("wide", {"w": 140}), ("short", {"w": 48}), ("high", {"h": 40}), ("low", {"h": 10}),
        ("big_bore", {"r": 9}), ("small_bore", {"r": 3.5}), ("thick_cover", {"cover": 9}),
        ("no_rounds", {"off": ("f1",)}), ("all", {"w": 100, "h": 30, "r": 8, "cover": 6}),
        ("no_bevels", {"off": ("c1",)}),
    ],
)  # fmt: skip


# ---- sizes to projected and intersected edges (G-02)
def projected(p):
    """A plate whose later holes are placed by sizes from its projected edges, its projected bore, a
    projected corner, and from where its faces cut the plane of a sketch through its middle."""
    a, b, h = p["a"], p["b"], p["h"]
    cx, cy, r = p["cx"], p["cy"], p["r"]
    return [
        sketch("s1", "XY", [rect("base", 0, 0, a, b)]),
        extrude("e1", "s1", h, "new_body"),
        sketch("s2", "XY", [disc("bore", cx, cy, r)], h, face(UP, z=h)),
        extrude("e2", "s2", 300, "cut", flip=True),
        fillet("f1", line(UP, 1, x=0, y=0), 4),
        {"op": "sketch", "id": "s3", "needs": ["e2"], "run": _with_projections(
            "s3", h, "XY",
            [line(Y, 1, x=a, z=h), line(X, 1, y=b, z=h), circle(r, z=h)],
            [(3, ("to", 0, 12), ("to", 1, 9)), (2, ("x", 2, 15), ("y", 2, 0))])},
        extrude("e3", "s3", 300, "cut", flip=True),
        dict(chamfer("c1", near(circle(3, z=h), a - 12, b - 9, h), 0.5), needs=["e3"]),
        {"op": "sketch", "id": "s4", "run": _with_projections(
            "s4", 0, "YZ",
            [("cut", face(UP, z=h)), ("cut", face(Y, y=b))],
            [(1.5, ("to", 0, h0(p)), ("to", 1, 7))])},
        extrude("e4", "s4", 6, "cut", flip=False),
        {"op": "sketch", "id": "s5", "run": _with_projections(
            "s5", h, "XY", [("corner", [a, 0, h])], [(1.2, ("x", 0, -6), ("y", 0, 5))])},
        extrude("e5", "s5", 300, "cut", flip=True),
        chamfer("c2", line(X, 1, y=b, z=0), 0.6),
        sketch("s6", "XY", [rect("slot", 14, 3, 24, 6)], h, face(UP, z=h)),
        extrude("e6", "s6", 3, "cut", flip=True),
    ]  # fmt: skip


def h0(_p):
    return 5  # (below the top)


def _with_projections(name, level, plane, elements, circles):
    """A sketch on the top (or on the YZ plane), `elements` of the part projected onto it or cut by
    it, and circles whose centres are placed by sizes to them: ("to", which, distance) to a line,
    ("x" | "y", which, distance) from a point or a circle's centre."""

    def run(b, _step):
        import Sketcher

        from fission180.ai.ops import selectors

        tip = b._tip()
        s = b.body.newObject("Sketcher::SketchObject", name)
        if plane == "XY":
            top = selectors.select(tip.Shape, face(UP, z=level), "faces")[0]
            s.AttachmentSupport = [(tip, top)]
        else:
            s.AttachmentSupport = [(b._origin("YZ_Plane"), "")]
        s.MapMode = "FlatFace"
        b.doc.recompute()
        curves = []
        for one in elements:
            cut = isinstance(one, tuple) and one[0] == "cut"
            before = len(s.ExternalGeo)
            if isinstance(one, tuple) and one[0] == "corner":
                spot = V(*one[1])
                sub = next(
                    "Vertex%d" % i
                    for i, v in enumerate(tip.Shape.Vertexes, 1)
                    if v.Point.isEqual(spot, 1e-6)
                )
            else:
                sub = selectors.select(
                    tip.Shape, one[1] if cut else one, "faces" if cut else "edges"
                )[0]
            s.addExternal(tip.Name, sub, False, cut)
            curves.append(-(before + 1))
        b.doc.recompute()
        for k, (radius, first, second) in enumerate(circles):
            geo = s.addGeometry(P.Circle(_guess(s, curves, (first, second)), UP_, radius), False)
            s.addConstraint(Sketcher.Constraint("Radius", geo, float(radius)))
            for way, which, distance in (first, second):
                ref = curves[which]
                if way == "to":
                    c = Sketcher.Constraint("Distance", geo, 3, ref, float(distance))
                else:
                    pos = 3 if hasattr(s.ExternalGeo[-ref - 1], "Radius") else 1
                    kind = "DistanceX" if way == "x" else "DistanceY"
                    if abs(distance) < 1e-9:
                        c = Sketcher.Constraint(
                            "Horizontal" if way == "y" else "Vertical", ref, pos, geo, 3
                        )
                    elif distance < 0:
                        c = Sketcher.Constraint(kind, geo, 3, ref, pos, float(-distance))
                    else:
                        c = Sketcher.Constraint(kind, ref, pos, geo, 3, float(distance))
                s.addConstraint(c)
        b.objects[name] = s
        b.ops[name] = "sketch"
        b.doc.recompute()
        if s.solve() != 0:
            raise ValueError("%s does not solve" % name)

    return run


UP_ = V(0, 0, 1)


def _guess(s, curves, rules):
    """Where the centre of a circle starts: about where its two sizes put it, inside the part."""
    at_ = V()
    for (way, which, distance), axis in zip(rules, ("x", "y")):
        geo = s.ExternalGeo[-curves[which] - 1]
        if way == "to":
            start, end = geo.StartPoint, geo.EndPoint
            if abs(start.x - end.x) < 1e-6:
                at_.x = start.x - distance
            else:
                at_.y = start.y - distance
        else:
            point = geo.Center if hasattr(geo, "Center") else V(geo.X, geo.Y, 0)
            setattr(at_, axis, getattr(point, axis) + distance)
    return at_


PROJECTED = Part(
    "projected", projected, {"a": 80, "b": 50, "h": 12, "cx": 25, "cy": 25, "r": 6},
    {"a": size("s1", base_width="a"), "b": size("s1", base_height="b"), "h": deep("e1", "h"),
     "cx": size("s2", bore_x="cx"), "cy": size("s2", bore_y="cy"),
     "r": size("s2", bore_diameter=lambda p: 2 * p["r"])},
    [
        ("wide", {"a": 160}), ("narrow", {"a": 56}), ("deep", {"b": 100}), ("shallow", {"b": 38}),
        ("thick", {"h": 24}), ("thin", {"h": 9}), ("bore_moved", {"cx": 32, "cy": 20}),
        ("bore_fat", {"r": 9}), ("bore_slim", {"r": 3.5}), ("no_round", {"off": ("f1",)}),
        ("no_bore", {"off": ("e2",)}), ("all", {"a": 120, "b": 80, "h": 18, "cx": 40, "cy": 45, "r": 8}),
        ("slot_early", {"moved": (("s6", "before", "s2"), ("e6", "after", "s6"))}),
        ("no_bevel", {"off": ("c1",)}),
    ],
)  # fmt: skip


# ---- sizes to the edges of a whole projected face (Auto project: what Create Sketch does)
def _frame(p):
    a, b = p["a"], p["b"]
    if p["shape"] == "cut":
        return [("low", (0, 0)), ("right", (a, 0)), ("bevel", (a, b - 10)), ("back", (a - 10, b)),
                ("left", (0, b))]  # fmt: skip
    if p["shape"] == "ell":
        return [("low", (0, 0)), ("right", (a, 0)), ("step", (a, b / 2.0)), ("rise", (a / 2.0, b / 2.0)),
                ("back", (a / 2.0, b)), ("left", (0, b))]  # fmt: skip
    return [("low", (0, 0)), ("right", (a, 0)), ("back", (a, b)), ("left", (0, b))]


def framed(p):
    """A lid: its holes are placed from the edges of its top, projected as Create Sketch does; on a
    lid of its own from the edges of the first one's top."""
    a, h = p["a"], p["h"]
    right = line(Y, 1, x=a, z=h)
    return [
        sketch("s1", "XY", [poly("base", _frame(p))]),
        drawn("s1", _frame(p)),
        extrude("e1", "s1", h, "new_body"),
        fillet("f1", line(UP, 1, x=0, y=0), p["r"]),
        {"op": "sketch", "id": "s2", "run": _on_whole_face("s2", h, right, line(X, 1, y=0, z=h), 9, 8)},
        dict(extrude("e2", "s2", 300, "cut", flip=True), regions=[[a - 9, 8]]),
        dict(chamfer("c1", near(circle(3, z=h), a - 9, 8, h), 0.5), needs=["e2"]),
        {"op": "sketch", "id": "s3", "run": _on_whole_face("s3", h, line(Y, 1, x=0, z=h),
                                                          line(X, 1, y=0, z=h), 14, 12)},
        dict(extrude("e3", "s3", 3, "cut", flip=True), regions=[[14, 12]]),
        sketch("s4", "XY", [rect("groove", 20, 3, 30, 5)], h, face(UP, z=h)),
        extrude("e4", "s4", 2, "cut", flip=True),
        {"op": "comp", "id": "cb", "run": _component("B")},
        {"op": "place", "id": "s5", "run": _on_other("s5", "e2", h, None)},
        {"op": "place", "id": "s6", "run": _sized_across("s6", "e2", h, right, 16, 20)},
        extrude("e5", "s6", 6, "new_body"),
        chamfer("c2", circle(3, z=h + 6), 0.6),
    ]  # fmt: skip


def _on_whole_face(name, level, one, two, dx, dy):
    """A sketch on the top with the face's edges projected (Auto project), a circle of radius 3 placed
    `dx` from edge `one` and `dy` from edge `two`."""

    def run(b, step):
        from fission180 import sketch_auto_project
        from fission180.ai.ops import selectors

        tip = b._tip()
        s = b.body.newObject("Sketcher::SketchObject", name)
        top = selectors.select(tip.Shape, face(UP, z=level), "faces")[0]
        s.AttachmentSupport, s.MapMode = [(tip, top)], "FlatFace"
        b.doc.recompute()
        spot = V(tip.Shape.getElement(top).CenterOfMass)
        if not sketch_auto_project.auto_project(s, (tip, top), at=spot):
            raise ValueError("%s: nothing projected" % name)
        edges = [
            tip.Shape.getElement(selectors.select(tip.Shape, e, "edges")[0]) for e in (one, two)
        ]
        _placed_from(b, s, name, edges, (dx, dy))

    return run


def _sized_across(name, other, level, one, dx, dy):
    """The same in another component: the first one's top projected across, the hole placed from its
    right edge and its front edge."""

    def run(b, step):
        from fission180.ai.ops import selectors

        _on_other(name, other, level, None)(b, step)
        tip = b.objects["e1"].getParentGeoFeatureGroup().Tip
        two = line(X, 1, y=0, z=level)
        edges = [
            tip.Shape.getElement(selectors.select(tip.Shape, e, "edges")[0]) for e in (one, two)
        ]
        s = b.objects[name]
        for i in range(len(s.ExternalGeo) - 2):  # (they place the disc, they are no part of it)
            s.toggleConstruction(-(i + 3))
        _placed_from(b, s, name, edges, (dx, dy))

    return run


def _placed_from(b, s, name, edges, sizes):
    import Sketcher

    refs = []
    for edge in edges:
        line_ = next(i for i, g in enumerate(s.ExternalGeo) if i > 1 and _lies_on(g, edge))
        refs.append(-(line_ + 1))
    x, y = edges[0].CenterOfMass.x, edges[1].CenterOfMass.y
    at_ = V(x - sizes[0] if x > 1 else x + sizes[0], y + sizes[1], 0)
    geo = s.addGeometry(P.Circle(at_, UP_, 3), False)
    s.addConstraint(Sketcher.Constraint("Radius", geo, 3.0))
    for ref, value in zip(refs, sizes):
        s.addConstraint(Sketcher.Constraint("Distance", geo, 3, ref, float(value)))
    b.objects[name] = s
    b.ops[name] = "sketch"
    b.doc.recompute()
    if s.solve() != 0:
        raise ValueError("%s does not solve" % name)


def _lies_on(geo, edge):
    if geo.TypeId != "Part::GeomLineSegment":
        return False
    ends = [v.Point for v in edge.Vertexes]
    mine = [geo.StartPoint, geo.EndPoint]
    return all(min((V(p.x, p.y, 0) - q).Length for q in mine) < 1e-6 for p in ends)


FRAMED = Part(
    "framed", framed, {"a": 80, "b": 50, "h": 10, "r": 5, "shape": ""},
    {"a": outline("s1", _frame), "b": outline("s1", _frame), "shape": outline("s1", _frame),
     "h": deep("e1", "h"), "r": edit("blend_edit", "f1", radius="r")},
    [
        ("wide", {"a": 160}), ("narrow", {"a": 60}), ("deep", {"b": 100}), ("thick", {"h": 25}),
        ("corner_cut", {"shape": "cut"}), ("ell", {"shape": "ell"}), ("no_round", {"off": ("f1",)}),
        ("big_round", {"r": 11}), ("wide_ell", {"shape": "ell", "a": 150, "b": 90}),
        ("no_hole", {"off": ("e2",)}), ("all", {"a": 130, "b": 80, "h": 20, "shape": "cut"}),
        ("groove_early", {"moved": (("s4", "before", "c1"), ("e4", "after", "s4"))}),
    ],
)  # fmt: skip


# ---- an imported body cut, joined and hollowed out (G-04)
def machined(p):
    """The bracket from a file: a post joined to it, its end sawn off, then hollowed from below, and
    worked on from every side."""
    w, top = p["saw"], 12
    x = p["post"]
    return [
        {"op": "import", "id": "imp", "run": _import_bracket},
        sketch("s0", "XY", [disc("post", x, 25, 4)], top),
        dict(extrude("e0", "s0", p["tall"], "new_body")),
        {"op": "combine", "id": "cb", "target": "imp", "tools": ["e0"], "operation": "join"},
        sketch("s9", "XY", [rect("saw", p["saw"], -20, p["saw"] + 130, 90)], 0),
        {"op": "split_body", "id": "sp", "body": "imp", "tool": {"sketch": "s9", "edge": 4}},
        {"op": "sf_shell", "id": "sh", "faces": face(DOWN, z=0), "inside": p["t"]},
        dict(fillet("f1", circle(4, z=top), 1), needs=["cb"]),
        chamfer("c1", circle(12, z=26), 1),
        dict(chamfer("c3", circle(4, z=top + p["tall"]), 0.5), needs=["cb"]),
        fillet("f2", circle(12, z=top), 0.8),
        sketch("s1", "XY", [rect("slot", 8, 42, 30, 46)], top, face(UP, z=top)),
        extrude("e1", "s1", 1, "cut", flip=True),
        dict(sketch("s2", "YZ", [rect("pad", 32, 3, 44, 9)], w, face(X, x=w)), needs=["sp"]),
        extrude("e2", "s2", 4),
        dict(fillet("f3", line(Y, 2, x=w + 4), 0.8), needs=["e2"]),
        sketch("s3", "XZ", [disc("screw", -20, 6, 2)], 0, face(FRONT, y=0)),
        extrude("e3", "s3", 5, "cut", flip=True),
    ]  # fmt: skip


MACHINED = Part(
    "machined", machined, {"post": 52, "tall": 9, "saw": 70, "t": 1.8},
    {"post": size("s0", post_x="post"), "tall": deep("e0", "tall"),
     "t": edit("sf_shell_edit", "sh", inside="t"), "saw": size("s9", saw_x="saw")},
    [
        ("tall", {"tall": 25}), ("low", {"tall": 4}), ("post_away", {"post": 47}),
        ("post_far", {"post": 54, "saw": 71}), ("saw_less", {"saw": 72}), ("saw_more", {"saw": 68}),
        ("thin", {"t": 1.2}), ("thick", {"t": 1.98}), ("no_post", {"off": ("cb",)}),
        ("no_saw", {"off": ("sp",)}), ("no_shell", {"off": ("sh",)}),
        ("all", {"tall": 14, "post": 50, "saw": 69, "t": 1.5}),
        ("saw_early", {"moved": (("s9", "before", "s0"), ("sp", "after", "s9"))}),
    ],
)  # fmt: skip


# ---- a body from another saved design, which is changed there and saved (Derive, then Update)
def derived(p):
    """A bracket drawn in a design of its own and worked on here."""
    w, h, r = p["w"], p["h"], p["r"]
    return [
        {"op": "derive", "id": "imp", "run": _derive(p)},
        fillet("f1", line(UP, 2, x=w), 3),
        chamfer("c1", circle(r, z=h + 14), 1),
        fillet("f2", circle(r, z=h), 0.8),
        sketch("s1", "XY", [disc("through", 70, 6, 2.5)], h, face(UP, z=h)),
        extrude("e1", "s1", 80, "cut", flip=True),
        chamfer("c2", circle(2.5, z=h), 0.5),
        {"op": "hole_at", "id": "h1", "face": face(FRONT, y=0), "at": [30, 0, 5], "depth": 6,
         "diameter": 3},
        sketch("s2", "YZ", [rect("pad", 12, 2, 24, 8)], w, face(X, x=w)),
        extrude("e2", "s2", 5),
        fillet("f3", line(Y, 2, x=w + 5), 1),
        sketch("s3", "XY", [rect("mark", 30, 1, 40, 4)], 0, face(DOWN, z=0)),
        extrude("e3", "s3", 1, "cut"),
        chamfer("c3", circle(5, z=h + 14), 0.6),
    ]  # fmt: skip


def _drawn_there(p):
    """The design the bracket is drawn in. "anew": the same bracket drawn another way."""
    w, h = p["w"], p["h"]
    corner = [("a", (0, 50)), ("b", (0, 38)), ("c", (12, 50))]
    boss = [sketch("s1", "XY", [disc("boss", 25, 25, p["r"])], h, face(UP, z=h)),
            extrude("e1", "s1", 14)]  # fmt: skip
    cut = [sketch("s3", "XY", [poly("cut", corner)]), extrude("e3", "s3", 80, "cut")]
    slot = [sketch("s4", "XY", [rect("slot", 40, 20, 50, 30)]),
            extrude("e4", "s4", 80, "cut")]  # fmt: skip
    if p.get("anew"):
        around = [("n", (w, 50)), ("w", (0, 50)), ("s", (0, 0)), ("e", (w, 0))]
        plate = sketch(
            "s0", "XY", [poly("plate", around), disc("b", 60, 38, 3), disc("a", 60, 12, 3)]
        )
        bore = sketch("s2", "XY", [disc("bore", 25, 25, 5)])
        return [plate, extrude("e0", "s0", h), *slot, *boss, *cut, bore,
                extrude("e2", "s2", 80, "cut")]  # fmt: skip
    bore = sketch("s2", "XY", [disc("bore", 25, 25, 5)])
    holes = sketch("s5", "XY", [disc("a", 60, 12, 3), disc("b", 60, 38, 3)])
    return [sketch("s0", "XY", [rect("plate", 0, 0, w, 50)]), extrude("e0", "s0", h), *boss,
            bore, extrude("e2", "s2", 80, "cut"), *cut, *slot,
            holes, extrude("e5", "s5", 80, "cut")]  # fmt: skip


DRAWN_THERE = Part("there", _drawn_there, {}, {
    "w": size("s0", plate_width="w"), "h": deep("e0", "h"), "r": size("s1", boss_diameter=lambda p: 2 * p["r"]),
}, [])  # fmt: skip


def _save_there(bench, p):
    """Bring the other design to the values `p` and save it."""
    mine = {k: p[k] for k in ("w", "h", "r")} | {"off": p["there"]}
    if p["anew"]:
        bench.start(dict(mine, anew=True, off=()))  # (e3 and e4 are in it either way)
    elif bench.b is None or bench.p.get("anew"):
        bench.start(mine)
    else:
        bench.edit(mine, "changed there")
    if not bench.path:
        import tempfile

        bench.path = tempfile.mkdtemp() + "/Bracket.FCStd"
    bench.b.doc.saveAs(bench.path)


def _derive(p):
    def run(b, _step):
        from fission180 import derive
        from Fission180Tests.headless.hard_edits import Bench

        b.there = Bench(DRAWN_THERE)
        b.there.path = ""
        _save_there(b.there, p)
        data = derive.read_source(b.there.path)
        keys = [k for k in data["items"] if k.startswith("body:")]
        b.derive = derive.derive(b.doc, data, keys)
        b.doc.recompute()
        b.body = derive.result_bodies(b.derive)[0]
        b.objects["imp"], b.ops["imp"] = b.body.Tip, "import"

    return run


def _update_from_there(b, p):
    from fission180 import derive

    derive.update(derive.masters(b.doc)[0])


_update_from_there.before = lambda b, p: _save_there(b.there, p)


DERIVED = Part(
    "derived", derived, {"w": 80, "h": 12, "r": 12, "there": ("e4",), "anew": False},
    dict.fromkeys(("w", "h", "r", "there", "anew"), _update_from_there),
    [
        ("longer", {"w": 160}), ("a_bit_shorter", {"w": 76}), ("thick", {"h": 30}),
        ("thin", {"h": 9}), ("big_boss", {"r": 18}), ("small_boss", {"r": 8}),
        ("slot", {"there": ()}), ("no_corner", {"there": ("e4", "e3")}),
        ("no_small_holes", {"there": ("e4", "e5")}),
        ("all", {"w": 120, "h": 20, "r": 10, "there": ("e3",)}),
        ("drawn_anew", {"anew": True}), ("drawn_anew_thicker", {"anew": True, "h": 18}),
        ("foot_off", {"off": ("f2",)}),
    ],
)  # fmt: skip


PARTS = [BRACKET, BOX, PULLEY, HEATSINK, BLOCK, ELBOW, COVER, CLAMP, KNOB, CHASSIS, IMPORTED, FORMED,
         BOTTLE, VISE, PROJECTED, FRAMED, MACHINED, DERIVED]  # fmt: skip

# What the tests run on every push (test_hard_edits_freecad.py): of each part a few of its edits, the
# ones that broke something before 2026-12-23 first.
QUICK = {
    "bracket": ("all", "toe_again", "no_ring", "bevel_early", "empty_s5"),
    "box": ("ell", "corner_cut", "no_rounds", "vents_late"),
    "pulley": ("everything", "no_holes", "key_early"),
    "heatsink": ("big", "no_mill", "no_rounds", "no_mirror", "bevel_early"),
    "block": ("all", "no_press", "groove_early"),
    "elbow": ("both", "no_ring", "bore_late"),
    "cover": ("no_rounds",),
    "clamp": ("all", "no_sinks", "bevel_late"),
    "knob": ("all", "no_rounds", "bevel_early"),
    "chassis": ("both", "no_lip", "slot_early"),
    "imported": ("all", "no_scale", "no_move", "nothing_before"),
    "formed": ("all", "no_foot", "dot_early"),
    "bottle": ("all", "no_label", "dimple_early"),
    "vise": ("all", "no_rounds"),
    "projected": ("all", "bore_moved", "no_bore", "slot_early"),
    "framed": ("corner_cut", "ell", "no_hole", "groove_early"),
    "machined": ("all", "no_saw", "no_post", "saw_early"),
    "derived": ("all", "slot", "no_corner", "drawn_anew"),
}
