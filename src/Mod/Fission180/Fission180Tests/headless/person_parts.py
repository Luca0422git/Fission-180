# SPDX-License-Identifier: LGPL-2.1-or-later
"""The things person_edits.py changes, as people make them (an enclosure and its lid, a bracket, half a
gearbox, a phone stand, a hinge, a pipe clamp, a folded box, a plastic shell with bosses...). `o` is the outline
of the first sketch as it is for the values p (person_edits.Outline)."""

from Fission180Tests.headless.edits_kept_check import (
    BACK, DOWN, UP, X, Y, chamfer, circle, disc, extrude, face, fillet, line, rect, sketch,
)  # fmt: skip
from Fission180Tests.headless.hard_parts import FULL, cylinder, deep, edit, near
from Fission180Tests.headless.person_edits import Thing

LEFT, FRONT = [-1, 0, 0], BACK


def uprights(o, *names, z=None):
    """The upright edges at the named corners of the outline that are there."""
    more = {} if z is None else {"z": z}
    return {"any_of": [line(UP, x=x, y=y, **more) for x, y in o.sharp(*names)]}


def box4(w, d, x=0, y=0):
    return [("front", x, y), ("right", x + w, y), ("back", x + w, y + d), ("left", x, y + d)]


def pattern(name, of, n, step, way="X", **more):
    return dict({"op": "rectangular_pattern", "id": name, "features": [of], "direction": way,
                 "quantity": n, "distance": step}, **dict(FULL, **more))  # fmt: skip


def hole(name, on, at, d, depth=None, **more):
    step = {"op": "hole_at", "id": name, "face": on, "at": at, "diameter": d}
    step.update({"extent": "all"} if depth is None else {"depth": depth})
    return dict(step, **more)


# 1 ---- an enclosure and its lid
def _enclosure(p, o):
    h = p["h"]
    posts = [(12, 12), (12, 48), (60, 12)]
    return [
        extrude("e1", "s1", h, "new_body"),
        fillet("f1", uprights(o, "front", "right", "back", "left"), 5),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=h), "inside": 2},
        sketch("s2", "XY", [disc("p%d" % i, x, y, 3.5) for i, (x, y) in enumerate(posts)], 2, near(face(UP, z=2), 30, 30, 2)),
        extrude("e2", "s2", 8),
        fillet("f2", circle(3.5, 3, z=2), 1),
        sketch("s3", "XY", [disc("q%d" % i, x, y, 1.25) for i, (x, y) in enumerate(posts)], 10,
               near(face(UP, z=10), 12, 12, 10)),
        extrude("e3", "s3", 6, "cut", flip=True),
        sketch("s4", "XZ", [rect("vent", 20, 8, 22, 20)], 0, face(FRONT, y=0)),
        extrude("e4", "s4", 5, "cut", flip=True),
        pattern("p1", "e4", p["n"], 5),
        sketch("s5", "YZ", [rect("usb", 22, 10, 34, 16)], 0, face(LEFT, x=0)),
        extrude("e5", "s5", 5, "cut"),
        fillet("f3", line(X, 4, x=1), 1),
        chamfer("c1", line(X, y=0, z=h), 0.8),
    ]  # fmt: skip


ENCLOSURE = Thing(
    "enclosure", lambda p: box4(90, 60), _enclosure, {"h": 30, "n": 5},
    [("drag", {"s1": (("drag", "right", 45, 0),)}), ("corner_cut", {"s1": (("cut", "back", 15),)}),
     ("hole", {"s1": (("hole", 72, 30, 4),)}), ("arc", {"s1": (("arc", "right", 12),)}),
     ("arc_back", {"s1": (("arc", "back", 9),)}), ("count", {"n": 8}),
     ("two", {"s1": (("drag", "right", 30, 0), ("arc", "back", 8), ("hole", 80, 20, 3)), "n": 3})],
    mid=("sh", chamfer("m1", line(X, y=0, z=0), 1)),
    also={"h": deep("e1", "h"), "n": edit("pattern_edit", "p1", quantity="n")}, turn=("XZ", "YZ"),
)  # fmt: skip


def _lid(p, o):
    return [
        extrude("e1", "s1", 3, "new_body"),
        fillet("f1", uprights(o, "front", "right", "back", "left"), 5),
        sketch("s2", "XY", [rect("lip", 2.2, 2.2, 60, 57.8)], 0, face(DOWN, z=0)),
        extrude("e2", "s2", 3, flip=True),
        {"op": "sf_shell", "id": "sh", "faces": face(DOWN, z=-3), "inside": 1.2},
        hole("h1", face(UP, z=3), [12, 12, 3], 3, hole_type="countersink", csink_diameter=6, csink_angle=90),
        sketch("s3", "XY", [rect("slot", 25, 15, 27, 45)], 3, face(UP, z=3)),
        extrude("e3", "s3", 10, "cut", flip=True),
        pattern("p1", "e3", p["n"], 5),
        fillet("f2", line(X, y=0, z=3), 1),
    ]  # fmt: skip


LID = Thing(
    "lid", lambda p: box4(90, 60), _lid, {"n": 4},
    [("drag", {"s1": (("drag", "right", 50, 0),)}), ("drag_in", {"s1": (("drag", "right", -20, 0),)}),
     ("corner_cut", {"s1": (("cut", "right", 14),)}), ("hole", {"s1": (("hole", 80, 30, 3),)}),
     ("arc", {"s1": (("arc", "right", 10),)}), ("count", {"n": 6})],
    mid=("f1", hole("m1", face(UP, z=3), [75, 48, 3], 4)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("XZ", "YZ"),
)  # fmt: skip


# 2 ---- a shelf bracket
def _bracket(p, o):
    return [
        extrude("e1", "s1", 40, "new_body", flip=True),
        fillet("f1", line(Y, x=5, z=5), 6),
        sketch("s2", "XZ", [{"polyline": [[4, 4], [35, 4], [4, 40]]}], -18),
        extrude("e2", "s2", 4, flip=True),
        sketch("s3", "XY", [{"slot": [45, 10, 55, 10, 5]}], 5, face(UP, z=5)),
        extrude("e3", "s3", 20, "cut", flip=True),
        pattern("p1", "e3", 2, 20, "Y"),
        hole("h1", face(X, x=5), [5, 8, 50], 5, hole_type="counterbore", cbore_diameter=8, cbore_depth=1.5),
        hole("h2", face(X, x=5), [5, 32, 50], 5, hole_type="counterbore", cbore_diameter=8, cbore_depth=1.5),
        chamfer("c1", circle(2.5, 2, x=0), 0.5),
        fillet("f2", line(Y, x=0, z=0), 2),
        fillet("f3", line(X, y=0, z=0), 1),
    ]  # fmt: skip


def _ell(p):
    return [("low", 0, 0), ("toe", 70, 0), ("shelf", 70, 5), ("wall", 5, 5), ("top", 5, 60), ("back", 0, 60)]


BRACKET = Thing(
    "shelf_bracket", _ell, _bracket, {},
    [("drag", {"s1": (("drag", "toe", 60, 0),)}), ("drag_top", {"s1": (("drag", "top", 0, 45),)}),
     ("corner_cut", {"s1": (("cut", "toe", 3),)}), ("corner_gone", {"s1": (("drop", "shelf"),)}),
     ("hole", {"s1": (("hole", 62, 2.5, 1),)}), ("arc", {"s1": (("arc", "toe", 4),)}),
     ("arc_top", {"s1": (("arc", "top", 2),)})],
    plane="XZ", mid=("e2", hole("m1", face(UP, z=5), [64, 20, 5], 4)), turn=("XY", "YZ"),
)  # fmt: skip


# 3 ---- half a gearbox
def _gearbox(p, o):
    return [
        extrude("e1", "s1", 25, "new_body"),
        fillet("f1", uprights(o, "front", "right", "back", "left"), 8),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=25), "inside": 4},
        sketch("s2", "XY", [disc("seat1", 35, 40, 14), disc("seat2", 80, 40, 18)], 0, face(DOWN, z=0)),
        extrude("e2", "s2", 5, flip=True),
        sketch("s3", "XY", [disc("bore1", 35, 40, 8), disc("bore2", 80, 40, 11)], -5, near(face(DOWN, z=-5), 35, 40, -5)),
        extrude("e3", "s3", 60, "cut"),
        chamfer("c1", circle(8, z=-5), 1),
        chamfer("c2", circle(11, z=-5), 1),
        sketch("s4", "XY", [disc("bolt", 35, 51, 1.5)], -5, near(face(DOWN, z=-5), 35, 40, -5)),
        extrude("e4", "s4", 4, "cut"),
        {"op": "circular_pattern", "id": "p1", "features": ["e4"], "axis": {"face": cylinder(8, x=35, y=40)}, "quantity": p["n"]},
        fillet("f2", circle(14, z=0), 1.5),
        fillet("f3", circle(18, z=0), 1.5),
        {"op": "sf_curves", "id": "r0", "plane": "YZ", "offset": 57, "curves": [{"line": [4, 14, 76, 14]}]},
        {"op": "sf_rib", "id": "rb", "curves": "r0", "thickness": 3},
        sketch("s5", "XZ", [disc("drain", 57, 9, 3)], 0, face(FRONT, y=0)),
        extrude("e5", "s5", 6, "cut", flip=True),
        chamfer("c3", circle(3, y=0), 0.8),
    ]  # fmt: skip


GEARBOX = Thing(
    "gearbox", lambda p: box4(120, 80), _gearbox, {"n": 4},
    [("drag", {"s1": (("drag", "right", 40, 0),)}), ("drag_left", {"s1": (("drag", "left", -20, 0),)}),
     ("corner_cut", {"s1": (("cut", "back", 20),)}), ("hole", {"s1": (("hole", 104, 15, 4),)}),
     ("arc", {"s1": (("arc", "right", 25),)}), ("arc_both", {"s1": (("arc", "right", 20), ("arc", "left", 20))}),
     ("count", {"n": 6})],
    mid=("e2", chamfer("m1", line(X, y=0, z=0), 1.5)),
    also={"n": edit("pattern_edit", "p1", quantity="n")},
)  # fmt: skip


# 4 ---- a phone stand
def _stand(p, o):
    return [
        extrude("e1", "s1", 70, "new_body", flip=True),
        fillet("f1", line(Y, x=70, z=14), 2),
        chamfer("c1", line(X, y=0, z=0), 1),
        sketch("s3", "XY", [rect("pocket", 12, 15, 62, 55)], 0, face(DOWN, z=0)),
        extrude("e3", "s3", 5, "cut"),
        fillet("f3", line(UP, 4, z=2.5), 4),
        sketch("s4", "XZ", [disc("side", 22, 14, 4)], 0, face(FRONT, y=0)),
        extrude("e4", "s4", 90, "cut", flip=True),
        chamfer("c2", circle(4, y=0), 0.6),
        chamfer("c3", circle(4, y=70), 0.6),
        hole("h1", face(DOWN, z=0), [6, 7, 0], 3, 2),
        hole("h2", face(DOWN, z=0), [6, 63, 0], 3, 2),
    ]  # fmt: skip


def _stand_corners(p):
    return [("under", 0, 0), ("toe", 78, 0), ("lip", 78, 14), ("in", 70, 14), ("rest", 70, 8), ("lean", 50, 8),
            ("top", 18, 56), ("back", 8, 56)]  # fmt: skip


STAND = Thing(
    "phone_stand", _stand_corners, _stand, {},
    [("drag", {"s1": (("drag", "toe", 25, 0),)}), ("higher", {"s1": (("drag", "top", 0, 30),)}),
     ("corner_cut", {"s1": (("cut", "under", 4),)}), ("corner_gone", {"s1": (("drop", "back"),)}),
     ("hole", {"s1": (("hole", 30, 24, 3),)}), ("arc", {"s1": (("arc", "lean", -5),)}),
     ("arc_top", {"s1": (("arc", "top", 5),)})],
    plane="XZ", mid=("c1", hole("m1", face(UP, z=8), [60, 5, 8], 3)), turn=("XY",),
)  # fmt: skip


# 5 ---- a leaf of a hinge
def _hinge(p, o):
    return [
        extrude("e1", "s1", 3, "new_body"),
        sketch("s2", "XZ", [disc("knuckle", 0, 3, 5)]),
        extrude("e2", "s2", 60, flip=True),
        sketch("s3", "XZ", [disc("pin", 0, 3, 2.5)], 0, near(face(FRONT, y=0), 0, 0, 3)),
        extrude("e3", "s3", 200, "cut", flip=True),
        sketch("s4", "XY", [rect("gap", -8, 12, 5.5, 24)], -4),
        extrude("e4", "s4", 20, "cut"),
        pattern("p1", "e4", p["n"], 24, "Y"),
        hole("h1", face(UP, z=3), [22, 10, 3], 4, hole_type="countersink", csink_diameter=7.5, csink_angle=90),
        hole("h2", face(UP, z=3), [22, 50, 3], 4, hole_type="countersink", csink_diameter=7.5, csink_angle=90),
        fillet("f1", uprights(o, "right", "back"), 6),
        chamfer("c1", circle(2.5, y=0), 0.5),
    ]  # fmt: skip


HINGE = Thing(
    "hinge", lambda p: box4(40, 60), _hinge, {"n": 2},
    [("drag", {"s1": (("drag", "right", 25, 0),)}), ("corner_cut", {"s1": (("cut", "back", 9),)}),
     ("hole", {"s1": (("hole", 30, 30, 3),)}), ("arc", {"s1": (("arc", "right", 12),)})],
    mid=("p1", chamfer("m1", line(X, y=0, z=0), 0.5)),
    also={"n": edit("pattern_edit", "p1", quantity="n")},
)  # fmt: skip


# 6 ---- a pipe clamp
def _clamp(p, o):
    return [
        extrude("e1", "s1", 20, "new_body", flip=True),
        sketch("s2", "XZ", [disc("pipe", 0, 0, 12)], 0, face(FRONT, y=0)),
        extrude("e2", "s2", 60, "cut", flip=True),
        chamfer("c1", circle(12, y=0), 1),
        chamfer("c2", circle(12, y=20), 1),
        sketch("s3", "XY", [disc("bolt1", -26, 10, 2.5), disc("bolt2", 26, 10, 2.5)], 6, near(face(UP, z=6), -26, 10, 6)),
        extrude("e3", "s3", 60, "cut", flip=True),
        chamfer("c3", circle(2.5, x=-26, z=6), 0.6),
        chamfer("c4", circle(2.5, x=26, z=6), 0.6),
        fillet("f1", {"any_of": [line(UP, x=-34, y=0), line(UP, x=-34, y=20)]}, 3),
        {"op": "split_body", "id": "sp", "body": "e1", "tool": "XY"},
        {"op": "use_body", "id": "u1", "step": "e1"},
        chamfer("c5", near(line(Y, z=0), -34, 10, 0), 1),
    ]  # fmt: skip


def _clamp_corners(p):
    return [("under", -34, -18), ("right", 34, -18), ("ear_r", 34, 6), ("neck_r", 15, 6), ("top", 15, 18),
            ("neck_l", -15, 18), ("ear_l", -15, 6), ("left", -34, 6)]  # fmt: skip


CLAMP = Thing(
    "pipe_clamp", _clamp_corners, _clamp, {},
    [("drag", {"s1": (("drag", "right", 10, 0),)}), ("lower", {"s1": (("drag", "under", 0, -10),)}),
     ("higher", {"s1": (("drag", "top", 0, 8),)}), ("corner_cut", {"s1": (("cut", "right", 6),)}),
     ("hole", {"s1": (("hole", 22, -12, 2),)}), ("arc", {"s1": (("arc", "top", 5),)}),
     ("arc_under", {"s1": (("arc", "under", 6),)})],
    plane="XZ", mid=("e2", hole("m1", face(UP, z=18), [0, 10, 18], 3, 5)), turn=("XY",),
)  # fmt: skip


# 7 ---- a folded box
def _folded(p, o):
    out = _right_at(p)
    return [
        {"op": "sf_flange", "id": "f1", "kind": "base", "profile": "s1"},
        {"op": "sf_flange", "id": "f2", "kind": "edge", "edges": [[out / 2.0, 0, 1]], "options": {"height": 20}},
        {"op": "sf_flange", "id": "f3", "kind": "edge", "edges": [[0, 30, 1]], "options": {"height": 20}},
        sketch("s2", "XY", [disc("foot", 20, 20, 3)], 1, face(UP, z=1)),
        extrude("e1", "s2", 10, "cut", flip=True),
        pattern("p1", "e1", p["n"], 14),
        sketch("s3", "XZ", [rect("window", 30, 8, 50, 14)], 0, face(FRONT, y="min")),
        extrude("e2", "s3", 8, "cut", flip=True),
        sketch("s4", "XY", [rect("slot", 20, 40, 50, 44)], 1, face(UP, z=1)),
        extrude("e3", "s4", 10, "cut", flip=True),
    ]  # fmt: skip


def _right_at(p):
    return 80 + sum(one[2] for one in p["s1"] if one[0] == "drag" and one[1] == "right")


FOLDED = Thing(
    "folded_box", lambda p: box4(80, 60), _folded, {"n": 3},
    [("drag", {"s1": (("drag", "right", 60, 0),)}), ("deeper", {"s1": (("drag", "back", 0, 40),)}),
     ("corner_cut", {"s1": (("cut", "back", 12),)}), ("hole", {"s1": (("hole", 68, 50, 3),)}),
     ("arc", {"s1": (("arc", "back", 10),)}), ("count", {"n": 4})],
    mid=("f2", hole("m1", face(UP, z=1), [70, 30, 1], 4)),
    also={"n": edit("pattern_edit", "p1", quantity="n")},
)  # fmt: skip


# 8 ---- a plastic shell with bosses
def _plastic(p, o):
    return [
        extrude("e1", "s1", 22, "new_body"),
        fillet("f1", uprights(o, "front", "right", "back", "left"), 6),
        fillet("f2", line(X, y=0, z=0), 2),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=22), "inside": 2},
        sketch("s2", "XY", [disc("b%d" % i, x, y, 4) for i, (x, y) in enumerate([(15, 15), (15, 45), (60, 15)])], 2,
               near(face(UP, z=2), 40, 30, 2)),
        extrude("e2", "s2", 12),
        fillet("f3", {"any_of": [circle(4, x=x, y=y, z=2) for x, y in ((15, 15), (15, 45), (60, 15))]}, 1),
        sketch("s3", "XY", [disc("c%d" % i, x, y, 1.25) for i, (x, y) in enumerate([(15, 15), (15, 45), (60, 15)])], 14,
               near(face(UP, z=14), 15, 15, 14)),
        extrude("e3", "s3", 9, "cut", flip=True),
        sketch("s4", "XY", [rect("rib", 14, 19, 16, 41)], 2, near(face(UP, z=2), 40, 30, 2)),
        extrude("e4", "s4", 7),
        chamfer("c1", line(Y, x=14, z=9), 0.4),
        sketch("s5", "XY", [rect("window", 30, 25, 50, 40)], 0, face(DOWN, z=0)),
        extrude("e5", "s5", 6, "cut"),
        fillet("f4", {"any_of": [line(UP, x=x, y=y, z=1) for x in (30, 50) for y in (25, 40)]}, 2),
    ]  # fmt: skip


PLASTIC = Thing(
    "plastic_shell", lambda p: box4(100, 60), _plastic, {},
    [("drag", {"s1": (("drag", "right", 40, 0),)}), ("corner_cut", {"s1": (("cut", "back", 18),)}),
     ("hole", {"s1": (("hole", 80, 45, 5),)}), ("arc", {"s1": (("arc", "right", 14),)}),
     ("arc_back", {"s1": (("arc", "back", 10),)}),
     ("ell", {"s1": (("drag", "right", 40, 0), ("cut", "back", 30), ("hole", 90, 14, 4))})],
    mid=("f3", hole("m1", near(face(UP, z=2), 40, 30, 2), [75, 15, 2], 4)), turn=("XZ", "YZ"),
)  # fmt: skip


# 9 ---- a wall hook
def _hook(p, o):
    return [
        extrude("e1", "s1", 16, "new_body", flip=True),
        fillet("f1", line(Y, x=5, z=12), 4),
        chamfer("c0", line(Y, x=0, z=60), 1),
        hole("h1", face(X, x=5), [5, 8, 50], 4.5, hole_type="countersink", csink_diameter=8, csink_angle=90),
        hole("h2", face(X, x=5), [5, 8, 30], 4.5, hole_type="countersink", csink_diameter=8, csink_angle=90),
        chamfer("c1", line(Y, x=0, z=0), 1.5),
        sketch("s2", "XY", [rect("groove", 14, 6, 30, 10)], 0, face(DOWN, z=0)),
        extrude("e2", "s2", 2, "cut"),
    ]  # fmt: skip


def _hook_corners(p):
    return [("under", 0, 0), ("nose", 42, 0), ("tip", 42, 26), ("inner", 35, 26), ("seat", 35, 12), ("wall", 5, 12),
            ("top", 5, 60), ("back", 0, 60)]  # fmt: skip


HOOK = Thing(
    "hook", _hook_corners, _hook, {},
    [("drag", {"s1": (("drag", "nose", 20, 0),)}), ("tip_up", {"s1": (("drag", "tip", 0, 20),)}),
     ("corner_cut", {"s1": (("cut", "nose", 8),)}), ("corner_gone", {"s1": (("drop", "tip"),)}),
     ("hole", {"s1": (("hole", 38.5, 6, 1.5),)}), ("arc", {"s1": (("arc", "nose", 6),)}),
     ("arc_tip", {"s1": (("arc", "tip", 3),)})],
    plane="XZ", mid=("f1", chamfer("m1", line(X, y=16, z=0), 1)), turn=("XY",),
)  # fmt: skip


# 10 ---- a drawer knob, turned
def _knob(p, o):
    return [
        {"op": "sf_revolve", "id": "r1", "profile": "s1", "axis": "Z", "type": "full", "operation": "new_body"},
        fillet("f1", circle(6, z=12), 2),
        hole("h1", face(DOWN, z=0), [0, 0, 0], 4, 14),
        chamfer("c1", circle(2, z=0), 0.5),
        sketch("s2", "XY", [disc("dimple", 6, 0, 1.2)], 0, face(DOWN, z=0)),
        extrude("e2", "s2", 1.5, "cut"),
        {"op": "circular_pattern", "id": "p1", "features": ["e2"], "axis": "Z", "quantity": p["n"]},
    ]  # fmt: skip


def _knob_corners(p):
    return [("under", 0, 0), ("foot", 9, 0), ("shelf", 9, 4), ("stem", 6, 4), ("belly", 6, 12), ("side", 15, 12),
            ("top", 15, 24), ("axis", 0, 24)]  # fmt: skip


KNOB = Thing(
    "drawer_knob", _knob_corners, _knob, {"n": 3},
    [("drag", {"s1": (("drag", "side", 8, 0),)}), ("higher", {"s1": (("drag", "top", 0, 10),)}),
     ("corner_cut", {"s1": (("cut", "top", 4),)}), ("corner_gone", {"s1": (("drop", "shelf"),)}),
     ("arc", {"s1": (("arc", "side", 4),)}), ("arc_top", {"s1": (("arc", "belly", -1.5),)}), ("count", {"n": 6})],
    plane="XZ", mid=("f1", chamfer("m1", circle(9, z=0), 0.6)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("YZ",),
)  # fmt: skip


# 11 ---- a flange for a pipe
def _flange(p, o):
    return [
        extrude("e1", "s1", 8, "new_body"),
        fillet("f1", uprights(o, "front", "right", "back", "left"), 10),
        sketch("s2", "XY", [disc("neck", 40, 40, 16)], 8, face(UP, z=8)),
        extrude("e2", "s2", 22),
        sketch("s3", "XY", [disc("bore", 40, 40, 12)], 30, face(UP, z=30)),
        extrude("e3", "s3", 60, "cut", flip=True),
        fillet("f2", circle(16, z=8), 4),
        chamfer("c1", circle(16, z=30), 1),
        sketch("s4", "XY", [disc("bolt", 40, 12, 3.3)], 8, face(UP, z=8)),
        extrude("e4", "s4", 20, "cut", flip=True),
        {"op": "circular_pattern", "id": "p1", "features": ["e4"], "axis": {"face": cylinder(12)}, "quantity": p["n"]},
        chamfer("c2", circle(3.3, z=8, y=12), 0.6),
        sketch("s5", "XY", [disc("ring1", 40, 40, 18), disc("ring2", 40, 40, 20)], 0, face(DOWN, z=0)),
        extrude("e5", "s5", 2, "cut"),
        fillet("f3", circle(20, z=2), 0.4),
    ]  # fmt: skip


FLANGE = Thing(
    "pipe_flange", lambda p: box4(80, 80), _flange, {"n": 4},
    [("drag", {"s1": (("drag", "right", 30, 0),)}), ("corner_cut", {"s1": (("cut", "back", 14),)}),
     ("corner_gone", {"s1": (("drag", "right", 40, 0), ("cut", "right", 20))}),
     ("hole", {"s1": (("hole", 66, 66, 3),)}), ("arc", {"s1": (("arc", "right", 14),)}),
     ("round", {"s1": tuple(("arc", s, 8) for s in ("front", "right", "back", "left"))}),
     ("count", {"n": 8}), ("fewer", {"n": 2})],
    mid=("f2", chamfer("m1", line(X, y=0, z=0), 1)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("XZ", "YZ"),
)  # fmt: skip


# 12 ---- a carriage plate with a grid of holes
def _carriage(p, o):
    return [
        extrude("e1", "s1", 10, "new_body"),
        hole("h1", face(UP, z=10), [15, 15, 10], 5.5, hole_type="counterbore", cbore_diameter=9.5, cbore_depth=5),
        {"op": "rectangular_pattern", "id": "p1", "features": ["h1"], "direction": "X", "quantity": p["n"], "distance": 20,
         "direction2": "Y", "quantity2": 2, "distance2": 50, "distribution": "spacing", "distribution2": "spacing"},
        sketch("s2", "XY", [rect("pocket", 20, 28, 70, 52)], 10, face(UP, z=10)),
        extrude("e2", "s2", 6, "cut", flip=True),
        fillet("f1", {"any_of": [line(UP, x=x, y=y) for x in (20, 70) for y in (28, 52)]}, 5),
        sketch("s3", "XY", [disc("eye", 45, 40, 8)], 4, face(UP, z=4)),
        extrude("e3", "s3", 20, "cut", flip=True),
        chamfer("c1", circle(8, z=4), 1),
        chamfer("c2", {"any_of": [line(X, y=0, z=10), line(X, y=0, z=0)]}, 1),
        sketch("s4", "XZ", [disc("side", 45, 5, 2)], 0, face(FRONT, y=0)),
        extrude("e4", "s4", 12, "cut", flip=True),
        fillet("f2", line(Y, x=0, z=10), 1),
    ]  # fmt: skip


CARRIAGE = Thing(
    "carriage", lambda p: box4(100, 80), _carriage, {"n": 3},
    [("drag", {"s1": (("drag", "right", 50, 0),)}), ("corner_cut", {"s1": (("cut", "right", 12),)}),
     ("hole", {"s1": (("hole", 88, 40, 4),)}), ("arc", {"s1": (("arc", "right", 10),)}), ("count", {"n": 4}),
     ("more", {"s1": (("drag", "right", 60, 0), ("hole", 140, 40, 5)), "n": 6})],
    mid=("p1", chamfer("m1", line(UP, x=0, y=80), 6)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("XZ", "YZ"),
)  # fmt: skip


# 13 ---- a motor mount
def _motor(p, o):
    return [
        extrude("e1", "s1", 5, "new_body"),
        sketch("s2", "XY", [disc("pilot", 21, 21, 11.2)], 5, face(UP, z=5)),
        extrude("e2", "s2", 20, "cut", flip=True),
        sketch("s3", "XY", [disc("screw", 7, 7, 1.6)], 5, face(UP, z=5)),
        extrude("e3", "s3", 20, "cut", flip=True),
        {"op": "circular_pattern", "id": "p1", "features": ["e3"], "axis": {"face": cylinder(11.2)}, "quantity": p["n"]},
        sketch("s4", "XY", [rect("wall", 0, 38, 42, 42)], 5, face(UP, z=5)),
        extrude("e4", "s4", 35),
        fillet("f1", line(X, y=38, z=5, x=21), 3),
        hole("h1", face(FRONT, y=38), [10, 38, 30], 4.2),
        hole("h2", face(FRONT, y=38), [32, 38, 30], 4.2),
        fillet("f2", line(Y, 2, z=40), 6),
        chamfer("c1", circle(11.2, z=0), 0.8),
        chamfer("c2", line(X, y=o.corner("front")[1], z=0), 0.8),
    ]  # fmt: skip


MOTOR = Thing(
    "motor_mount", lambda p: box4(42, 42), _motor, {"n": 4},
    [("drag", {"s1": (("drag", "right", 20, 0),)}), ("drag_front", {"s1": (("drag", "front", 0, -20),)}),
     ("corner_cut", {"s1": (("cut", "front", 4),)}), ("hole", {"s1": (("hole", 38, 21, 1.5),)}),
     ("arc", {"s1": (("arc", "right", 6),)}), ("count", {"n": 2})],
    mid=("p1", hole("m1", face(UP, z=5), [38, 21, 5], 2.5)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("XZ", "YZ"),
)  # fmt: skip


# 14 ---- the jaw of a vise
def _jaw(p, o):
    return [
        extrude("e1", "s1", 80, "new_body", flip=True),
        chamfer("c0", line(Y, x=o.corner("under")[0], z=0), 1),
        sketch("s2", "YZ", [{"polyline": [[30, 30], [40, 20], [50, 30]]}], 30, face(X, x=30)),
        extrude("e2", "s2", 100, "cut", flip=True),
        hole("h1", face(X, x=30), [30, 15, 12], 7, hole_type="counterbore", cbore_diameter=12, cbore_depth=6),
        hole("h2", face(X, x=30), [30, 65, 12], 7, hole_type="counterbore", cbore_diameter=12, cbore_depth=6),
        chamfer("c1", circle(6, 2, x=30), 0.8),
        chamfer("c2", line(UP, x=o.corner("under")[0], y=0), 2),
        sketch("s3", "XY", [rect("key", 8, 0, 14, 80)], 0, face(DOWN, z=0)),
        extrude("e3", "s3", 3, "cut"),
        fillet("f2", line(Y, 2, z=3), 0.5),
    ]  # fmt: skip


JAW = Thing(
    "vise_jaw", lambda p: [("under", 0, 0), ("face", 30, 0), ("top", 30, 30), ("step", 18, 30), ("ledge", 18, 24), ("back", 0, 24)],
    _jaw, {},
    [("drag_back", {"s1": (("drag", "back", -15, 0),)}), ("corner_gone", {"s1": (("drop", "ledge"),)}),
     ("hole", {"s1": (("hole", 5, 14, 2),)}), ("arc", {"s1": (("arc", "ledge", 2),)}), ("arc_step", {"s1": (("arc", "step", -2),)}),
     ("corner_cut", {"s1": (("cut", "back", 5),)})],
    plane="XZ", mid=("e2", chamfer("m1", line(Y, x=30, z=0), 1)), turn=("XY",),
)  # fmt: skip


# 15 ---- a pulley wheel
def _wheel(p, o):
    return [
        {"op": "sf_revolve", "id": "r1", "profile": "s1", "axis": "Z", "type": "full", "operation": "new_body"},
        fillet("f1", circle(12, z=6), 2),
        chamfer("c1", circle(12, z=16), 1),
        chamfer("c2", circle(4, z=0), 0.5),
        sketch("s2", "XY", [disc("light", 21, 0, 4)], 6, face(UP, z=6)),
        extrude("e2", "s2", 20, "cut", flip=True),
        {"op": "circular_pattern", "id": "p1", "features": ["e2"], "axis": "Z", "quantity": p["n"]},
        chamfer("c3", circle(4, z=6, x=21), 0.6),
        sketch("s3", "XY", [rect("key", -1, 0, 1, 5.5)], 16, near(face(UP, z=16), 8, 0, 16)),
        extrude("e3", "s3", 60, "cut", flip=True),
        hole("h1", face(DOWN, z=0), [8, 0, 0], 2, 4),
    ]  # fmt: skip


WHEEL = Thing(
    "wheel", lambda p: [("under", 4, 0), ("rim", 30, 0), ("crown", 30, 10), ("inside", 27, 10), ("web", 27, 6),
                        ("hub", 12, 6), ("end", 12, 16), ("bore", 4, 16)],
    _wheel, {"n": 5},
    [("drag", {"s1": (("drag", "rim", 15, 0),)}), ("crown_up", {"s1": (("drag", "crown", 0, 6),)}),
     ("corner_gone", {"s1": (("drop", "inside"),)}), ("corner_cut", {"s1": (("cut", "crown", 2),)}),
     ("arc", {"s1": (("arc", "rim", -2),)}), ("arc_out", {"s1": (("arc", "rim", 3),)}), ("count", {"n": 7})],
    plane="XZ", mid=("f1", hole("m1", near(face(UP, z=16), 8, 0, 16), [8, 0, 16], 2, 5)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("YZ",),
)  # fmt: skip


# 16 ---- a key pad with a sloped top
def _keypad(p, o):
    k = (100**2 + 15**2) ** 0.5
    up = [-15 / k, 0, 100 / k]
    return [
        extrude("e1", "s1", 60, "new_body", flip=True),
        {"op": "sf_shell", "id": "sh", "faces": face(DOWN, z=0), "inside": 2},
        {"op": "sketch", "id": "s2", "face": face(up), "geometry": [rect("key", 12, 12, 24, 24)]},
        extrude("e2", "s2", 6, "cut", flip=True),
        sketch("s3", "XZ", [disc("jack", 30, 9, 3)], 0, face(FRONT, y=0)),
        extrude("e3", "s3", 5, "cut", flip=True),
        chamfer("c1", near(circle(3, y=0), 30, 0, 9), 0.5),
        sketch("s4", "YZ", [rect("port", 24, 5, 36, 9)], 0, face(LEFT, x=0)),
        extrude("e4", "s4", 6, "cut"),
    ]  # fmt: skip


KEYPAD = Thing(
    "keypad", lambda p: [("under", 0, 0), ("back", 100, 0), ("slope", 100, 30), ("front", 0, 15)],
    _keypad, {},
    [("hole", {"s1": (("hole", 70, 12, 3),)}), ("arc", {"s1": (("arc", "back", 8),)}), ("corner_cut", {"s1": (("cut", "back", 4),)}),
     ("cut_top", {"s1": (("cut", "slope", 6),)})],
    plane="XZ", mid=("e3", chamfer("m1", line(UP, x=0, y=0), 0.8)), turn=("XY",),
)  # fmt: skip


# 17 ---- a rack for tools
def _rack(p, o):
    return [
        extrude("e1", "s1", 12, "new_body"),
        sketch("s2", "XY", [disc("tool", 15, 14, 5)], 12, face(UP, z=12)),
        extrude("e2", "s2", 30, "cut", flip=True),
        pattern("p1", "e2", p["n"], 18),
        chamfer("c1", circle(5, x=15, z=12), 1),
        sketch("s3", "XY", [rect("ledge", 0, 28, 150, 34)], 12, face(UP, z=12)),
        extrude("e3", "s3", 25),
        fillet("f1", line(X, y=28, z=12), 3),
        hole("h1", face(FRONT, y=28), [20, 28, 28], 4, hole_type="countersink", csink_diameter=8, csink_angle=90),
        hole("h2", face(FRONT, y=28), [120, 28, 28], 4, hole_type="countersink", csink_diameter=8, csink_angle=90),
        fillet("f2", line(X, y=0, z=12), 2),
    ]  # fmt: skip


RACK = Thing(
    "tool_rack", lambda p: box4(150, 34), _rack, {"n": 7},
    [("drag", {"s1": (("drag", "right", 40, 0),)}), ("corner_cut", {"s1": (("cut", "right", 8),)}),
     ("hole", {"s1": (("hole", 142, 14, 2),)}), ("arc", {"s1": (("arc", "right", 9),)}), ("count", {"n": 5}),
     ("both", {"s1": (("drag", "right", 40, 0),), "n": 9})],
    mid=("p1", chamfer("m1", line(X, y=0, z=0), 1)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("XZ", "YZ"),
)  # fmt: skip


# 18 ---- a holder for batteries
def _battery(p, o):
    return [
        extrude("e1", "s1", 24, "new_body"),
        fillet("f1", uprights(o, "front", "right", "back", "left"), 4),
        sketch("s2", "YZ", [disc("cell", 13, 24, 9.5)], 6),
        extrude("e2", "s2", 66, "cut"),
        pattern("p1", "e2", p["n"], 22, "Y"),
        sketch("s3", "XY", [rect("finger", 30, -5, 50, 75)], 24, near(face(UP, z=24), 1, 30, 24)),
        extrude("e3", "s3", 8, "cut", flip=True),
        sketch("s4", "XY", [disc("m1", 20, 24, 1.6), disc("m2", 60, 24, 1.6)], 0, face(DOWN, z=0)),
        extrude("e4", "s4", 40, "cut"),
        chamfer("c1", circle(1.6, 2, z=0), 0.5),
        sketch("s5", "YZ", [rect("wire", 11, 8, 15, 12)], 0, face(LEFT, x=0)),
        extrude("e5", "s5", 10, "cut"),
    ]  # fmt: skip


BATTERY = Thing(
    "battery_holder", lambda p: box4(78, 70), _battery, {"n": 3},
    [("drag", {"s1": (("drag", "right", 14, 0),)}), ("corner_cut", {"s1": (("cut", "right", 5),)}),
     ("hole", {"s1": (("hole", 40, 46, 2),)}), ("arc", {"s1": (("arc", "right", 6),)}), ("count", {"n": 2})],
    mid=("p1", chamfer("m1", line(X, y=0, z=0), 1)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("XZ",),
)  # fmt: skip


# 19 ---- a U shaped lamp bracket
def _lamp(p, o):
    return [
        extrude("e1", "s1", 30, "new_body", flip=True),
        fillet("f1", {"any_of": [line(Y, x=4, z=4), line(Y, x=46, z=4)]}, 3),
        fillet("f2", {"any_of": [line(Y, x=0, z=0), line(Y, x=50, z=0)]}, 6),
        sketch("s2", "YZ", [disc("axle", 15, 38, 4)], 0, face(LEFT, x=0)),
        extrude("e2", "s2", 200, "cut"),
        chamfer("c1", circle(4, x=0), 0.8),
        sketch("s3", "XY", [{"slot": [20, 15, 30, 15, 6]}], 4, face(UP, z=4)),
        extrude("e3", "s3", 20, "cut", flip=True),
        fillet("f3", {"any_of": [line(X, x=2, y=y, z=52) for y in (0, 30)]}, 8),
        chamfer("c2", circle(4, x=4), 0.4),
    ]  # fmt: skip


LAMP = Thing(
    "lamp_bracket", lambda p: [("under", 0, 0), ("right", 50, 0), ("end_r", 50, 52), ("in_r", 46, 52), ("floor", 46, 4),
                               ("in_l", 4, 4), ("end_l", 4, 52), ("left", 0, 52)],
    _lamp, {},
    [("higher", {"s1": (("drag", "end_r", 0, 20),)}), ("lower", {"s1": (("drag", "end_r", 0, -6),)}),
     ("arc", {"s1": (("arc", "end_r", 2),)}), ("hole", {"s1": (("hole", 48, 15, 1),)}),
     ("corner_cut", {"s1": (("cut", "end_r", 2),)}), ("arc_floor", {"s1": (("arc", "right", 4),)})],
    plane="XZ", mid=("e2", hole("m1", face(UP, z=4), [38, 15, 4], 4)), turn=("XY",),
)  # fmt: skip


# 20 ---- a cup with a handle
def _cup(p, o):
    return [
        {"op": "sf_revolve", "id": "r1", "profile": "s1", "axis": "Z", "type": "full", "operation": "new_body"},
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=80), "inside": 3},
        {"op": "sf_curves", "id": "path", "plane": "XZ", "curves": [{"arc": [38, 45, 18, -90, 90]}]},
        sketch("s3", "YZ", [disc("grip", 0, 27, 4)], 38),
        {"op": "sf_sweep", "id": "sw", "profile": "s3", "path": "path", "operation": "join"},
        fillet("f1", circle(40, z=80), 1),
        chamfer("c1", circle(34, z=0), 1),
        sketch("s4", "XY", [disc("ring", 0, 0, 26)], 0, face(DOWN, z=0)),
        extrude("e4", "s4", 1, "cut"),
        fillet("f2", circle(26, z=1), 0.5),
    ]  # fmt: skip


CUP = Thing(
    "cup", lambda p: [("under", 0, 0), ("foot", 34, 0), ("bevel", 34, 4), ("side", 40, 10), ("rim", 40, 80), ("axis", 0, 80)],
    _cup, {},
    [("arc", {"s1": (("arc", "bevel", 1.0),)}), ("corner_gone", {"s1": (("drop", "bevel"),)}), ("arc_belly", {"s1": (("arc", "side", 3),)})],
    plane="XZ", mid=("sh", chamfer("m1", circle(40, z=10), 0.5)), turn=("YZ",),
)  # fmt: skip


# 21 ---- a book end
def _bookend(p, o):
    return [
        extrude("e1", "s1", 90, "new_body", flip=True),
        fillet("f1", line(Y, x=3, z=3), 2),
        sketch("s2", "YZ", [rect("open", 20, 25, 70, 80)], 0, face(LEFT, x=0)),
        extrude("e2", "s2", 10, "cut"),
        fillet("f2", {"any_of": [line(X, y=y, z=z) for y in (20, 70) for z in (25, 80)]}, 8),
        fillet("f3", {"any_of": [line(X, y=y, z=110) for y in (0, 90)]}, 15),
        sketch("s3", "XY", [disc("pad", 15, 15, 5)], 0, face(DOWN, z=0)),
        extrude("e3", "s3", 1, "cut"),
        pattern("p1", "e3", 2, 60, "Y"),
        chamfer("c1", {"any_of": [line(Y, x=0, z=0)]}, 0.8),
        chamfer("c2", line(UP, x=0, y=20), 0.6),
    ]  # fmt: skip


BOOKEND = Thing(
    "bookend", lambda p: [("under", 0, 0), ("toe", 80, 0), ("shelf", 80, 3), ("wall", 3, 3), ("top", 3, 110), ("back", 0, 110)],
    _bookend, {},
    [("drag", {"s1": (("drag", "toe", 50, 0),)}), ("corner_gone", {"s1": (("drop", "shelf"),)}),
     ("corner_cut", {"s1": (("cut", "toe", 2),)}), ("hole", {"s1": (("hole", 70, 1.5, 0.6),)}), ("arc", {"s1": (("arc", "toe", 2),)})],
    plane="XZ", mid=("e2", hole("m1", face(UP, z=3), [60, 45, 3], 6)), turn=("XY",),
)  # fmt: skip


# 22 ---- a cover with vents and a name on it
def _vent_cover(p, o):
    return [
        extrude("e1", "s1", 6, "new_body"),
        fillet("f1", uprights(o, "front", "right", "back", "left"), 7),
        chamfer("c1", line(X, y=0, z=6), 1.5),
        {"op": "sf_shell", "id": "sh", "faces": face(DOWN, z=0), "inside": 2},
        sketch("s2", "XY", [{"slot": [15, 20, 15, 45, 3]}], 6, face(UP, z=6)),
        extrude("e2", "s2", 10, "cut", flip=True),
        pattern("p1", "e2", p["n"], 7),
        sketch("s3", "XY", [rect("name", 15, 52, 45, 60)], 6, face(UP, z=6)),
        extrude("e3", "s3", 0.8),
        fillet("f2", {"any_of": [line(UP, x=x, y=y, z=6.4) for x in (15, 45) for y in (52, 60)]}, 1),
        sketch("s4", "XY", [disc("clip", 10, 10, 2)], 4, face(DOWN, z=4)),
        extrude("e4", "s4", 6, flip=True),
        chamfer("c2", circle(2, z=-2), 0.4),
    ]  # fmt: skip


VENTS = Thing(
    "vent_cover", lambda p: box4(80, 70), _vent_cover, {"n": 5},
    [("drag", {"s1": (("drag", "right", 40, 0),)}), ("corner_cut", {"s1": (("cut", "right", 16),)}),
     ("hole", {"s1": (("hole", 65, 55, 4),)}), ("arc", {"s1": (("arc", "right", 9),)}), ("count", {"n": 7}),
     ("all", {"s1": (("drag", "right", 30, 0), ("arc", "back", 8), ("hole", 95, 30, 4)), "n": 9})],
    mid=("sh", hole("m1", face(UP, z=6), [68, 14, 6], 3)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("XZ", "YZ"),
)  # fmt: skip


# 23 ---- the ear of a rack
def _ear(p, o):
    return [
        extrude("e1", "s1", 44, "new_body", flip=True),
        fillet("f1", line(Y, x=3, z=3), 2),
        fillet("f2", line(Y, x=0, z=0), 5),
        sketch("s2", "YZ", [{"slot": [8, 12, 8, 18, 6]}], 0, face(LEFT, x=0)),
        extrude("e2", "s2", 10, "cut"),
        pattern("p1", "e2", 2, 28, "Y"),
        sketch("s3", "XY", [disc("m4", 30, 10, 2.2), disc("m4b", 30, 34, 2.2)], 0, face(DOWN, z=0)),
        extrude("e3", "s3", 10, "cut"),
        chamfer("c1", circle(2.2, 2, z=0), 1),
        chamfer("c2", {"any_of": [line(X, x=1.5, y=y, z=30) for y in (0, 44)]}, 4),
    ]  # fmt: skip


EAR = Thing(
    "rack_ear", lambda p: [("under", 0, 0), ("toe", 50, 0), ("shelf", 50, 3), ("wall", 3, 3), ("top", 3, 30), ("back", 0, 30)],
    _ear, {},
    [("drag", {"s1": (("drag", "toe", 60, 0),)}), ("corner_gone", {"s1": (("drop", "shelf"),)}),
     ("hole", {"s1": (("hole", 42, 1.5, 0.5),)}), ("arc", {"s1": (("arc", "toe", 2),)}), ("corner_cut", {"s1": (("cut", "toe", 1.5),)})],
    plane="XZ", mid=("e2", chamfer("m1", line(Y, x=50, z=0), 0.6)), turn=("XY",),
)  # fmt: skip


# 24 ---- the body of a valve
def _valve(p, o):
    return [
        extrude("e1", "s1", 40, "new_body"),
        fillet("f1", uprights(o, "front", "right", "back", "left"), 5),
        sketch("s2", "YZ", [disc("flow", 20, 20, 7)], 0, face(LEFT, x=0)),
        extrude("e2", "s2", 200, "cut"),
        sketch("s3", "XY", [disc("stem", 30, 20, 5)], 40, face(UP, z=40)),
        extrude("e3", "s3", 20, "cut", flip=True),
        sketch("s4", "XY", [disc("bonnet", 30, 20, 10), disc("inside", 30, 20, 7)], 40, face(UP, z=40)),
        extrude("e4", "s4", 8),
        fillet("f2", circle(10, z=40), 2),
        chamfer("c1", circle(7, z=48), 0.8),
        chamfer("c2", circle(7, x=0), 1),
        sketch("s5", "XZ", [disc("tap", 12, 30, 2)], 0, face(FRONT, y=0)),
        extrude("e5", "s5", 6, "cut", flip=True),
        pattern("p1", "e5", p["n"], 18),
        fillet("f3", line(X, y=0, z=40), 1.5),
    ]  # fmt: skip


VALVE = Thing(
    "valve_body", lambda p: box4(60, 40), _valve, {"n": 3},
    [("drag", {"s1": (("drag", "right", 35, 0),)}), ("corner_cut", {"s1": (("cut", "back", 10),)}),
     ("hole", {"s1": (("hole", 52, 32, 2),)}), ("arc", {"s1": (("arc", "right", 8),)}), ("arc_back", {"s1": (("arc", "back", 7),)}),
     ("count", {"n": 2})],
    mid=("e3", chamfer("m1", line(X, y=0, z=0), 1.5)),
    also={"n": edit("pattern_edit", "p1", quantity="n")}, turn=("XZ", "YZ"),
)  # fmt: skip


# 25 ---- a cable tray corner with a T outline
def _tee(p, o):
    return [
        extrude("e1", "s1", 14, "new_body"),
        fillet("f1", uprights(o, "in_r", "in_l"), 6),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=14), "inside": 2},
        sketch("s2", "XY", [disc("a", 20, 48, 2.5), disc("b", 45, 48, 2.5)], 2, face(UP, z=2)),
        extrude("e2", "s2", 10, "cut", flip=True),
        chamfer("c1", circle(2.5, 2, z=2), 0.4),
        sketch("s3", "XZ", [rect("out", 38, 5, 52, 11)], 0, near(face(FRONT, y=0), 45, 0, 7)),
        extrude("e3", "s3", 5, "cut", flip=True),
        fillet("f2", {"any_of": [line(Y, x=x, z=z, y=1) for x in (38, 52) for z in (5, 11)]}, 1.5),
        {"op": "press_pull", "id": "pp", "distance": 1, "faces": face(DOWN, z=0)},
        chamfer("c2", line(X, y=0, z=-1), 0.6),
    ]  # fmt: skip


TEE = Thing(
    "tee_tray", lambda p: [("stem", 30, 0), ("stem_r", 60, 0), ("in_r", 60, 35), ("end_r", 90, 35), ("top", 90, 60),
                           ("end_l", 0, 60), ("in_l", 0, 35), ("stem_l", 30, 35)],
    _tee, {},
    [("drag", {"s1": (("drag", "end_r", 30, 0),)}), ("corner_cut", {"s1": (("cut", "top", 10),)}),
     ("hole", {"s1": (("hole", 75, 48, 4),)}), ("arc", {"s1": (("arc", "end_r", 7),)}), ("arc_top", {"s1": (("arc", "top", 6),)})],
    mid=("e2", hole("m1", face(UP, z=2), [70, 48, 2], 4)), turn=("XZ",),
)  # fmt: skip


# 27 ---- a bracket for a gadget: a drafted front, a threaded post, a rounded rib, a sunk label
def _gadget(p, o):
    top = near(face(UP, z=10), 50, 50, 10)
    post = cylinder(8, x=30, y=30)
    return [
        extrude("e1", "s1", 10, "new_body"),
        {"op": "sf_draft", "id": "dr", "plane": {"face": face(DOWN, z=0)}, "angle": 4,
         "faces": face(FRONT, y=o.corner("front")[1])},
        fillet("f1", uprights(o, "back"), 6),
        sketch("s2", "XY", [disc("post", 30, 30, 8)], 10, top),
        extrude("e2", "s2", 20),
        {"op": "thread", "id": "t1", "faces": post, "modeled": False},
        {"op": "construct", "id": "ax", "preset": "AxisCylinder", "refs": [{"face": post}]},
        sketch("s3", "XY", [rect("rib", 55, 20, 58, 50)], 10, top),
        extrude("e3", "s3", 8),
        {"op": "full_round", "id": "fr", "faces": [face(UP, z=18)]},
        sketch("s4", "XZ", [rect("label", 60, 2, 80, 7)]),
        {"op": "emboss", "id": "em", "sketch": "s4", "faces": near(face(Y, y=60), 50, 60, 5), "depth": 0.6,
         "effect": "deboss"},
        hole("h1", top, [80, 45, 10], 5),
        chamfer("c1", circle(8, z=30), 1),
        chamfer("c2", circle(2.5, z=0), 0.5),
    ]  # fmt: skip


GADGET = Thing(
    "gadget", lambda p: box4(100, 60), _gadget, {},
    [("drag", {"s1": (("drag", "right", 40, 0),)}), ("arc", {"s1": (("arc", "right", 10),)}),
     ("hole", {"s1": (("hole", 90, 12, 3),)}), ("corner_cut", {"s1": (("cut", "right", 12),)}),
     ("deeper", {"s1": (("drag", "front", 0, -15),)})],
)  # fmt: skip


# 28 ---- half a case with a lip and a rest for a button
def _lipped(p, o):
    rim = [line(X, z=20, y=2), line(X, z=20, y=38), line(Y, z=20, x=2)]
    lip = {"type": "lip", "lip_width": 1, "lip_height": 1, "inner_draft": 0, "outer_draft": 0}
    return [
        extrude("e1", "s1", 20, "new_body"),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=20), "inside": 2},
        {"op": "sf_lip", "id": "l1", "of": "sh", "options": lip, "edges": {"any_of": rim}},
        {"op": "sf_rest", "id": "rs", "plane": "XY", "offset": -3, "rect": [20, 10, 40, 30], "thickness": 2, "draft": 0},
        sketch("s2", "XZ", [rect("jack", 10, 5, 16, 10)], 0, face(FRONT, y=0)),
        extrude("e2", "s2", 4, "cut", flip=True),
        fillet("f1", {"any_of": [line(BACK, x=x, z=z, y=1) for x in (10, 16) for z in (5, 10)]}, 1),
    ]  # fmt: skip


LIPPED = Thing(
    "lipped_case", lambda p: box4(70, 40), _lipped, {},
    [("drag", {"s1": (("drag", "right", 30, 0),)}), ("arc", {"s1": (("arc", "right", 8),)}),
     ("hole", {"s1": (("hole", 60, 20, 3),)})],
)  # fmt: skip


# 29 ---- a bar mirrored about its end
def _bar(p, o):
    return [
        extrude("e1", "s1", 12, "new_body"),
        sketch("s2", "XY", [disc("knob", 20, 20, 6)], 12, face(UP, z=12)),
        extrude("e2", "s2", 8),
        {"op": "move_face", "id": "mf", "faces": face(UP, z=20), "move": [0, 0, 3]},
        fillet("f1", circle(6, z=12), 1),
        chamfer("c1", circle(6, z=23), 1),
        {"op": "fusion_mirror", "id": "mb", "body": True, "plane": {"face": face(LEFT, x=0)}, "operation": "join"},
        hole("h1", near(face(UP, z=12), -40, 30, 12), [-40, 30, 12], 4),
        chamfer("c2", circle(2, z=12), 0.4),
        fillet("f2", line(UP, x=-o.corner("right")[0], y=0, z=6), 4),
    ]


BAR = Thing(
    "mirrored_bar", lambda p: box4(60, 40), _bar, {},
    [("drag", {"s1": (("drag", "right", 25, 0),)}), ("hole", {"s1": (("hole", 50, 30, 3),)}),
     ("arc_back", {"s1": (("arc", "back", 6),)}), ("corner_cut", {"s1": (("cut", "back", 8),)})],
)  # fmt: skip


PARTS = [ENCLOSURE, LID, BRACKET, GEARBOX, STAND, HINGE, CLAMP, FOLDED, PLASTIC, HOOK, KNOB, FLANGE, CARRIAGE, MOTOR, JAW,
         WHEEL, KEYPAD, RACK, BATTERY, LAMP, CUP, BOOKEND, VENTS, EAR, VALVE, TEE, GADGET, LIPPED, BAR]  # fmt: skip

# A step of these is tied to the origin (a pattern along X, a sketch on an origin plane, a Mirror): with the first
# sketch on another plane they are another part, as in Fusion.
TIED = {
    "enclosure", "lid", "shelf_bracket", "gearbox", "hinge", "pipe_clamp", "carriage", "tool_rack", "battery_holder",
    "cup", "bookend", "vent_cover", "rack_ear", "valve_body", "gadget", "lipped_case", "mirrored_bar",
}  # fmt: skip

# What the tests run on every push (test_person_edits_freecad.py): what broke something first.
QUICK = {
    "shelf_bracket": ("corner_gone", "arc"), "vent_cover": ("all",), "phone_stand": ("corner_gone", "middle"),
    "pipe_clamp": ("arc", "higher"), "wheel": ("corner_gone", "count"), "folded_box": ("arc", "count"),
}  # fmt: skip
