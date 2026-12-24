# SPDX-License-Identifier: LGPL-2.1-or-later
"""More parts for hard_edits.py, made with the tools hard_parts.py leaves out: Loft, Emboss, Split Face,
a lip, hems, bends and corner closures, patterns on a path, a gear, a coil, a Revolve of a face of the
part and one up to a corner of it, flush faces that are merged, an Extrude that goes to one side and then to two.
"""

import math

import FreeCAD as App

from Fission180Tests.headless.edits_kept_check import (
    BACK, DOWN, UP, X, Y, chamfer, circle, disc, edit_extrude, extrude, face, fillet, line, rect, sketch,
)  # fmt: skip
from Fission180Tests.headless.hard_edits import Part
from Fission180Tests.headless.hard_parts import (
    FRONT, Z, cylinder, deep, drawn, each, edit, near, of, outline, poly, size,
)  # fmt: skip


def lift(target, value):
    """The offset plane a sketch lies on moved."""

    def change(b, p):
        there = b.objects[target].AttachmentOffset
        b.objects[target].AttachmentOffset = App.Placement(
            App.Vector(0, 0, value(p) if callable(value) else p[value]), there.Rotation
        )

    return change


def _square(side, shift=0.0):
    s = side / 2.0
    return [("front", (shift - s, -s)), ("right", (shift + s, -s)), ("back", (shift + s, s)),
            ("left", (shift - s, s))]  # fmt: skip


# ---- a lofted duct with a flange
def duct(p):
    """A square duct that narrows upwards, open at both ends, on a flange with four screw holes; half of
    one side of the flange pushed out, a mark sunk into the sloped front."""
    a, b, h = p["a"], p["b"], p["h"]
    w = a / 2.0 + 14
    slope = [0, -h, (a - b) / 2.0]
    slope = [v / math.hypot(*slope) for v in slope]
    return [
        sketch("s1", "XY", [poly("low", _square(a))]),
        drawn("s1", _square(a)),
        sketch("s2", "XY", [poly("high", _square(b))], h),
        drawn("s2", _square(b)),
        {"op": "sf_loft", "id": "l1", "profiles": [{"profile": "s1"}, {"profile": "s2"}],
         "operation": "new_body"},
        {"op": "sf_shell", "id": "sh", "inside": 2,
         "faces": {"any_of": [face(UP, z=h), face(DOWN, z=0)]}},
        sketch("s5", "XZ", [disc("mark", 0, h / 2.0, 5)]),
        {"op": "emboss", "id": "em", "sketch": "s5", "depth": 0.8, "effect": "deboss",
         "faces": face(slope)},
        sketch("s3", "XY", [{"center_rect": [0, 0, 2 * w, 2 * w], "name": "plate"}, disc("bore", 0, 0, 10)], 0, face(DOWN, z=0)),
        extrude("e1", "s3", 6, flip=True),
        fillet("f1", line(UP, 4, z=-3), 4),
        {"op": "split_face", "id": "sf", "faces": face(X, x=w), "tool": "XZ"},
        {"op": "press_pull", "id": "pp", "distance": 2, "faces": near(face(X, x=w), w, w / 2.0, -3)},
        sketch("s4", "XY", [disc("screw", w - 7, w - 7, 2.5)], -6, face(DOWN, z=-6)),
        extrude("e2", "s4", 30, "cut"),
        {"op": "circular_pattern", "id": "p1", "features": ["e2"], "axis": "Z", "quantity": 4},
        chamfer("c1", {"any_of": [line(X, y=b / 2.0, z=h), line(X, y=-b / 2.0, z=h)]}, 0.5),
        fillet("f2", circle(10, z=-6), 1),
        chamfer("c2", circle(2.5, 4, z=-6), 0.6),
    ]  # fmt: skip


DUCT = Part(
    "duct", duct, {"a": 60, "b": 34, "h": 50},
    {"a": each(outline("s1", lambda p: _square(p["a"])),
               size("s3", plate_width=lambda p: p["a"] + 28, plate_height=lambda p: p["a"] + 28),
               size("s4", screw_x=lambda p: p["a"] / 2.0 + 7, screw_y=lambda p: p["a"] / 2.0 + 7)),
     "b": outline("s2", lambda p: _square(p["b"])),
     "h": each(lift("s2", "h"), size("s5", mark_y=lambda p: p["h"] / 2.0))},
    [
        ("wide", {"a": 110}), ("narrow", {"a": 44}), ("top_wider", {"b": 74}), ("top_small", {"b": 20}),
        ("high", {"h": 120}), ("low", {"h": 20}), ("no_shell", {"off": ("sh",)}),
        ("no_mark", {"off": ("em",)}), ("no_split", {"off": ("sf", "pp")}),
        ("all", {"a": 90, "b": 60, "h": 30}), ("no_flange_round", {"off": ("f1",)}),
        ("mark_late", {"moved": (("em", "after", "p1"), ("s5", "before", "em"))}),
    ],
)  # fmt: skip


# ---- two halves of a plastic case
def case(p):
    """A case of two shelled halves: rounded corners, a lip along the rim, slots in the floor, a cable
    hole in the front and one for a light in the lid."""
    w, d, h, up = p["w"], p["d"], p["h"], p["up"]
    rim = [line(X, z=h, y=2), line(X, z=h, y=d - 2), line(Y, z=h, x=2), line(Y, z=h, x=w - 2)]
    return [
        sketch("s1", "XY", [rect("low", 0, 0, w, d)]),
        extrude("e1", "s1", h),
        {"op": "sf_shell", "id": "h1", "inside": 2, "faces": face(UP, z=h)},
        sketch("s2", "XY", [rect("top", 0, 0, w, d)], h, face(UP, z=h)),
        extrude("e2", "s2", up, "new_body"),
        {"op": "sf_shell", "id": "h2", "inside": 2, "faces": face(DOWN, z=h)},
        {"op": "use_body", "id": "u1", "step": "e1"},
        sketch("s3", "XY", [rect("slot", 30, 12, 33, 28)], 2, face(UP, z=2)),
        extrude("e3", "s3", 6, "cut", flip=True),
        {"op": "rectangular_pattern", "id": "p1", "features": ["e3"], "direction": "X", "quantity": 3,
         "distance": 7, "distance_type": "spacing"},
        fillet("f1", {"any_of": [line(Z, 2, x=0, z=h / 2.0), line(Z, 2, x=w, z=h / 2.0)]}, 1.5),
        {"op": "sf_lip", "id": "l1", "of": "p1" if "f1" in p.get("off", ()) else "f1",
         "edges": {"any_of": rim}},
        {"op": "use_body", "id": "u2", "step": "e1"},
        sketch("s4", "XZ", [disc("cable", 45, 9, 3)], 0, face(FRONT, y=0)),
        extrude("e4", "s4", 4, "cut", flip=True),
        chamfer("c1", circle(3, y="min"), 0.5),
        {"op": "use_body", "id": "u3", "step": "e2"},
        fillet("f2", {"any_of": [line(X, 2, z=h + up)]}, 1.5),
        sketch("s5", "XY", [disc("light", 12, d - 12, 2.5)], h + up, face(UP, z=h + up)),
        extrude("e5", "s5", 8, "cut", flip=True),
        chamfer("c2", circle(2.5, z=h + up), 0.4),
    ]  # fmt: skip


CASE = Part(
    "case", case, {"w": 80, "d": 50, "h": 20, "up": 12},
    {"w": each(size("s1", low_width="w"), size("s2", top_width="w")),
     "d": each(size("s1", low_height="d"), size("s2", top_height="d"),
               size("s5", light_y=lambda p: p["d"] - 12)),
     "h": deep("e1", "h"), "up": deep("e2", "up")},
    [
        ("wide", {"w": 160}), ("narrow", {"w": 60}), ("deep", {"d": 100}), ("high", {"h": 40}),
        ("low", {"h": 14}), ("high_lid", {"up": 30}), ("flat_lid", {"up": 6}),
        ("all", {"w": 120, "d": 70, "h": 28, "up": 16}), ("no_slots", {"off": ("e3", "p1")}),
        ("no_rounds", {"off": ("f1", "f2")}), ("no_lip", {"off": ("l1",)}),
        ("cable_early", {"moved": (("s4", "before", "s3"), ("e4", "after", "s4"))}),
    ],
)  # fmt: skip


# ---- a folded bracket with hems and a closed corner
def _floor(p):
    w, d = p["w"], p["d"]
    return [("front", (0, 0)), ("right", (w, 0)), ("back", (w, d)), ("notch", (30, d)),
            ("step", (30, d - 20)), ("left", (0, d - 20))]  # fmt: skip


def tray(p):
    """A sheet floor with walls on two sides that meet in a closed corner, an open hem on one, a tongue
    bent down along a line, rounded corners, holes in the floor and in the hemmed wall."""
    w, d, wall = p["w"], p["d"], p["wall"]
    return [
        sketch("s1", "XY", [poly("floor", _floor(p))]),
        drawn("s1", _floor(p)),
        {"op": "sf_flange", "id": "f1", "kind": "base", "profile": "s1"},
        {"op": "sf_flange", "id": "f2", "kind": "edge",
         "edges": [[w, d / 2.0, 1], [w / 2.0 + 15, d, 1]], "options": {"height": wall}},
        {"op": "sf_sm_corner_closure", "id": "c1", "dominant": [w - 0.7071068, d, 1 + wall / 2.0],
         "submissive": [w, d - 0.7071068, 1 + wall / 2.0],
         "options": {"alignment": "symmetric", "gap": 0.2, "relief": "square", "placement": "vertex"}},
        {"op": "sf_sm_hem", "id": "h1", "edges": [[w, d / 2.0, 1 + wall]], "options": {"type": "open"}},
        sketch("s2", "XY", [disc("vent", 40, 25, 4)], 1, face(UP, z=1)),
        extrude("e1", "s2", 10, "cut", flip=True),
        sketch("s3", "XY", [{"line": [16, -5, 16, 65]}], 1, face(UP, z=1)),
        {"op": "sf_sm_bend", "id": "b1", "face": [60, 10, 1], "lines": "s3",
         "options": {"angle": 45, "position": "start", "flip": True}},
        sketch("s4", "YZ", [disc("jack", 20, 9, 2)], w, face(X, x=w)),
        extrude("e2", "s4", 3, "cut", flip=True),
        chamfer("k1", circle(4, z=1), 0.2),
    ]  # fmt: skip


TRAY = Part(
    "tray", tray, {"w": 100, "d": 60, "wall": 20},
    {"w": outline("s1", _floor), "d": outline("s1", _floor),
     "wall": edit("sf_flange_edit", "f2", height="wall")},
    [
        ("wide", {"w": 200}), ("narrow", {"w": 80}), ("shallow", {"d": 50}), ("high", {"wall": 45}),
        ("low", {"wall": 16}), ("both", {"w": 150, "wall": 30}), ("no_corner", {"off": ("c1",)}),
        ("no_hem", {"off": ("h1",)}), ("no_vent", {"off": ("e1", "k1")}), ("no_bend", {"off": ("b1",)}),
        ("vent_early", {"moved": (("s2", "before", "f2"), ("e1", "after", "s2"))}),
    ],
)  # fmt: skip


# ---- a gear, a coil round its hub, pins along a path
def sprocket(p):
    """A gear with a hub on it, a coil wound round the hub, pins along a circle drawn on its side, a
    keyway, rounds and a screw hole into the hub."""
    n, wide, hub = p["n"], p["wide"], p["hub"]
    return [
        {"op": "sf_gear", "id": "g1", "plane": "XY", "type": "spur", "module": 2, "teeth": n,
         "pressure_angle": 20, "fillet": 0.5, "thickness": wide, "hole": 10},
        sketch("s1", "XY", [disc("hub", 0, 0, 9), disc("bore", 0, 0, 5)], wide, face(UP, z=wide)),
        extrude("e1", "s1", hub),
        fillet("f1", circle(9, z=wide), 1),
        {"op": "sf_coil", "id": "co", "plane": {"face": face(UP, z=wide + hub)}, "diameter": 14,
         "type": "rev_height", "revolutions": 2, "height": 6, "section_size": 1.5, "operation": "join"},
        sketch("s2", "XY", [disc("pin", 14, 0, 1.5)], wide, face(UP, z=wide)),
        extrude("e2", "s2", 3),
        sketch("s3", "XY", [disc("path", 0, 0, 14)], wide, face(UP, z=wide)),
        {"op": "path_pattern", "id": "p1", "features": ["e2"], "path": {"sketch": "s3"}, "quantity": 6,
         "distance": 2 * math.pi * 14, "orientation": "path"},
        sketch("s4", "XY", [rect("key", 4, -1.5, 6.5, 1.5)], 0, face(DOWN, z=0)),
        extrude("e3", "s4", 60, "cut"),
        dict(chamfer("c1", circle(1.5, 6, z=wide + 3), 0.3), needs=["p1"]),
        {"op": "hole_at", "id": "o1", "face": cylinder(9), "at": [0, 9, wide + hub / 2.0],
         "extent": "distance", "depth": 3.5, "diameter": 2, "tap_type": "simple",
         "drill_point": "flat"},
    ]  # fmt: skip


SPROCKET = Part(
    "sprocket", sprocket, {"n": 24, "wide": 8, "hub": 14},
    {"n": edit("sf_gear_edit", "g1", teeth="n"), "wide": edit("sf_gear_edit", "g1", thickness="wide"),
     "hub": deep("e1", "hub")},
    [
        ("more_teeth", {"n": 40}), ("fewer", {"n": 21}), ("thick", {"wide": 20}), ("thin", {"wide": 4}),
        ("no_coil", {"off": ("co",)}), ("no_round", {"off": ("f1",)}), ("no_pins", {"off": ("e2", "p1")}),
        ("all_wide", {"n": 30, "wide": 14}), ("no_key", {"off": ("e3",)}),
        ("key_early", {"moved": (("s4", "before", "s1"), ("e3", "after", "s4"))}),
    ],
)  # fmt: skip


# ---- faces of the part turned about its edges, and turned to its corners
def _wedge_outline(p):
    w, d = p["w"], p["d"]
    corners = [("front", (0, 0)), ("right", (w, 0)), ("back", (w, d)), ("left", (0, d))]
    if p["cut"]:
        corners = [("bevel", (0, 12)), ("front", (12, 0))] + corners[1:]
    if p["step"]:
        i = next(i for i, (n, _at) in enumerate(corners) if n == "back")
        corners[i : i + 1] = [("back", (w, d)), ("in", (w - 20, d)), ("deep", (w - 20, d - 10))]
        corners[-1] = ("left", (0, d - 10))
    return corners


def wedge(p):
    """A plate with a side turned out about its lower edge, a rib whose end is turned to a corner of
    the plate, a hole, rounds: faces and edges of the part as profile, axis and end of a Revolve."""
    w, d, h = p["w"], p["d"], p["h"]
    return [
        sketch("s1", "XY", [poly("plate", _wedge_outline(p))]),
        drawn("s1", _wedge_outline(p)),
        extrude("e1", "s1", h),
        sketch("s2", "XY", [disc("hole", 25, 14, 4)], h, face(UP, z=h)),
        extrude("e2", "s2", 40, "cut", flip=True),
        {"op": "sf_revolve", "id": "r1", "face": near(face(X, x=w), w, 5, h / 2.0),
         "axis": {"edge": line(Y, x=w, z=0)}, "angle": 30, "operation": "join"},
        sketch("s3", "XY", [rect("rib", 35, 10, 40, 24)], h, face(UP, z=h)),
        extrude("e3", "s3", 6),
        {"op": "sf_revolve", "id": "r2", "face": face([0, -1, 0], y=10, z=h + 3),
         "axis": {"edge": line(Z, x=40, y=10, z=h + 3)}, "type": "to", "to": {"vertex": [w, 0, h]},
         "operation": "join"},
        fillet("f1", circle(4, z=h), 1),
        chamfer("c1", line(X, y=24, z=h + 6), 0.8),
        sketch("s4", "XY", [disc("pin", 25, 30, 3)], h, face(UP, z=h)),
        extrude("e4", "s4", 5),
        chamfer("c2", circle(3, z=h + 5), 0.5),
    ]  # fmt: skip


WEDGE = Part(
    "wedge", wedge, {"w": 80, "d": 50, "h": 10, "cut": False, "step": False},
    {"w": outline("s1", _wedge_outline), "d": outline("s1", _wedge_outline),
     "cut": outline("s1", _wedge_outline), "step": outline("s1", _wedge_outline), "h": deep("e1", "h")},
    [
        ("wide", {"w": 160}), ("narrow", {"w": 62}), ("deep", {"d": 100}), ("thick", {"h": 20}),
        ("corner_cut", {"cut": True}), ("ell", {"step": True}), ("no_hole", {"off": ("e2", "f1")}),
        ("both_cut", {"cut": True, "step": True, "w": 120}), ("all", {"w": 100, "d": 70, "h": 14}),
        ("no_turn", {"off": ("r1",)}),
        ("hole_late", {"moved": (("f1", "after", "e4"), ("e2", "before", "f1"), ("s2", "before", "e2"))}),
        ("rib_early", {"moved": (("s3", "before", "s2"), ("e3", "after", "s3"))}),
    ],
)  # fmt: skip


def flush(p):
    """A plate with two pads flush with it, above and below: one top, one bottom, on which all the rest
    stands."""
    w, d, h, u = p["w"], p["d"], p["h"], p["u"]
    return [
        sketch("s1", "XY", [rect("plate", 0, 0, w, d)]),
        extrude("e1", "s1", h),
        sketch("s2", "XY", [rect("pad", w - 5, 8, w + 25, d - 8)]),
        extrude("e2", "s2", u),
        sketch("s3", "XY", [rect("ear", -18, 5, 4, 20)]),
        extrude("e3", "s3", u),
        fillet("f1", line(UP, 2, x=w + 25, z=u / 2.0), 4),
        sketch("s4", "XY", [disc("boss", 24, 25, 7)], h, near(face(UP, z=h), w / 2.0, d / 2.0, h)),
        extrude("e4", "s4", 6),
        sketch("s5", "XY", [disc("bore", 24, 25, 3)], 0, face(DOWN, z=0)),
        extrude("e5", "s5", 60, "cut"),
        fillet("f2", circle(7, z=h), 1.5),
        chamfer("c1", circle(3, z=0), 0.6),
        chamfer("c2", line(X, y=d, z=0), 1),
        {"op": "press_pull", "id": "pp", "distance": 1.5, "faces": face(DOWN, z=0)},
        chamfer("c3", circle(7, z=h + 6), 0.5),
    ]


FLUSH = Part(
    "flush", flush, {"w": 60, "d": 50, "h": 10, "u": 10},
    {"w": each(size("s1", plate_width=lambda p: p["w"]), size("s2", pad_x=lambda p: p["w"] - 5)),
     "d": each(size("s1", plate_height=lambda p: p["d"]), size("s2", pad_height=lambda p: p["d"] - 16)),
     "h": deep("e1", "h"), "u": each(deep("e2", "u"), deep("e3", "u"))},
    [
        ("wide", {"w": 130}), ("deep", {"d": 110}), ("thick", {"h": 24, "u": 24}),
        ("thin", {"h": 4, "u": 4}), ("pads_lower", {"u": 6}), ("pads_higher", {"u": 17}),
        ("no_pad", {"off": ("e2", "f1")}), ("no_ear", {"off": ("e3",)}),
        ("no_pads", {"off": ("e2", "e3", "f1")}), ("no_round", {"off": ("f1",)}),
        ("thick_no_ear", {"h": 24, "u": 24, "off": ("e3",)}),
        ("all", {"w": 110, "d": 80, "h": 22, "u": 22}), ("all_lower", {"w": 110, "h": 22, "u": 12}),
        ("ear_late", {"moved": (("e3", "after", "f1"), ("s3", "before", "e3"))}),
    ],
)  # fmt: skip


# ---- a plate whose first Extrude goes the other way
WAYS = {  # (where it begins and ends, what is set in the dialog)
    "one": (lambda h: (0, h), {"direction": "one_side"}),
    "two": (lambda h: (-5, h), {"direction": "two_sides", "distance2": 5}),
    "both": (lambda h: (-h, h), {"direction": "symmetric", "measurement": "half"}),
    "whole": (lambda h: (-h / 2.0, h / 2.0), {"direction": "symmetric", "measurement": "whole"}),
    "from_1": (
        lambda h: (1, h + 1),
        {"direction": "one_side", "start": "offset", "start_offset": 1},
    ),
}


def _way(b, p):
    options = {"start": "profile", "start_offset": 0.0, "distance": p["h"]}
    edit_extrude("e1", **dict(options, **WAYS[p["way"]][1]))(b, p)


def plate(p):
    """A plate with something on its top, its bottom, a side, and more behind a Press Pull."""
    w, h, (z0, z1) = p["w"], p["h"], WAYS[p["way"]][0](p["h"])
    knob = (
        4.5 if p["way"] == "from_1" else 3.5
    )  # (a sketch on a side goes along when the start moves)
    return [
        sketch("s1", "XY", [rect("plate", 0, 0, w, 50)]),
        dict(extrude("e1", "s1", h, "new_body"), **WAYS[p["way"]][1]),
        fillet("f1", line(X, y=0, z=z1), 1.5),
        chamfer("c1", line(Y, x=w, z=z0), 1),
        sketch("s2", "XY", [disc("dent", 20, 25, 4)], z1, face(UP, z=z1)),
        extrude("e2", "s2", 3, "cut", flip=True),
        chamfer("c2", circle(4, z=z1), 0.5),
        sketch("s3", "XY", [disc("foot", 60, 25, 5)], z0, face(DOWN, z=z0)),
        extrude("e3", "s3", 4, flip=True),
        fillet("f2", circle(5, z=z0 - 4), 1),
        sketch("s4", "YZ", [disc("knob", 25, knob, 1.5)], w, face(X, x=w)),
        extrude("e4", "s4", 3),
        fillet("f3", circle(1.5, x=w + 3), 0.4),
        {"op": "hole_at", "id": "h1", "face": face(UP, z=z1), "at": [40, 40, z1], "extent": "all",
         "diameter": 4},
        dict(chamfer("c3", circle(2, z=z0), 0.4), needs=["h1"]),
        {"op": "press_pull", "id": "pp", "distance": 2, "faces": face(Y, y=50)},
        sketch("s5", "XY", [disc("eye", 60, 12, 3)], z1, face(UP, z=z1)),
        extrude("e5", "s5", 2, "cut", flip=True),
        chamfer("c4", circle(3, z=z1), 0.4),
        chamfer("c5", line(Y, x=0, z=z0), 0.8),
    ]  # fmt: skip


PLATE = Part(
    "plate", plate, {"w": 80, "h": 12, "way": "one"},
    {"way": of("e1", _way), "h": of("e1", _way), "w": size("s1", plate_width="w")},
    [(way, {"way": way}) for way in WAYS if way != "one"]
    + [("two_thick", {"way": "two", "h": 30}), ("two_wide", {"way": "two", "w": 150}),
       ("two_no_pull", {"way": "two", "off": ("pp",)}), ("both_thin", {"way": "both", "h": 7}),
       ("thick", {"h": 40}), ("wide_no_round", {"w": 150, "off": ("f1",)}),
       ("whole_no_hole", {"way": "whole", "off": ("h1",)})],
)  # fmt: skip


# ---- a base whose steps get other options: the kind of a hole, a taper, "All", the plane it stands on
def _hole_kind(b, p):
    from fission180 import hole

    drilled = b.objects["h1"]
    hole.apply(drilled, dict(hole.read(drilled), **HOLES[p["hole"]]))


HOLES = {
    "simple": {"hole_type": "simple"},
    "counterbore": {"hole_type": "counterbore", "cbore_diameter": 9, "cbore_depth": 3},
    "countersink": {"hole_type": "countersink", "csink_diameter": 10, "csink_angle": 90},
}


def base(p):
    """A base on a plane that can be lifted: a hole, a boss that can taper, a bore in the boss that can go
    right through, ribs beside it, a groove below, something behind a Press Pull."""
    z, h, w = p["lift"], p["h"], 90
    top, up, far = z + h, z + h + 12, w + (0 if "pp" in p.get("off", ()) else 3)
    return [
        sketch("s1", "XY", [rect("base", 0, 0, w, 60)], z),
        extrude("e1", "s1", h, "new_body"),
        fillet("f0", {"any_of": [line(UP, x=0, y=0), line(UP, x=w, y=0)]}, 6),
        dict({"op": "hole_at", "id": "h1", "face": face(UP, z=top), "at": [18, 30, top],
              "extent": "all", "diameter": 5}, **HOLES[p["hole"]]),
        chamfer("c1", circle(2.5, z=z), 0.5),
        sketch("s2", "XY", [disc("boss", 58, 30, 11)], top, face(UP, z=top)),
        extrude("e2", "s2", 12, taper=p["taper"]),
        fillet("f1", circle(11, z=top), 2),
        sketch("s3", "XY", [disc("bore", 58, 30, 4)], up, near(face(UP, z=up), 58, 30, up)),
        extrude("e3", "s3", 60 if p["through"] else 5, "cut", flip=True),
        chamfer("c2", circle(4, z=up), 0.8),
        sketch("s4", "XY", [rect("rib", 30, 27, 40, 33)], top, face(UP, z=top)),
        extrude("e4", "s4", 5),
        chamfer("c3", line(X, 2, z=top + 5), 0.6),
        {"op": "press_pull", "id": "pp", "distance": 3, "faces": face(X, x=w)},
        sketch("s5", "YZ", [disc("eye", 30, z + 6, 2.5)], far, face(X, x=far)),
        extrude("e5", "s5", 4, "cut", flip=True),
        chamfer("c4", circle(2.5, x=far), 0.5),
        sketch("s6", "XY", [rect("groove", 30, 0, 34, 60)], z, face(DOWN, z=z)),
        extrude("e6", "s6", 2, "cut"),
        fillet("f2", line(X, y=60, z=top), 1),
    ]  # fmt: skip


def _tapers(b, p):
    edit_extrude("e2", taper=p["taper"])(b, p)


def _through(b, p):
    edit_extrude("e3", distance=-60.0 if p["through"] else -5.0)(b, p)


BASE = Part(
    "base", base, {"h": 14, "lift": 0, "hole": "simple", "taper": 0, "through": False},
    {"h": deep("e1", "h"), "hole": of("h1", _hole_kind),
     "lift": each(lift("s1", "lift"), size("s5", eye_y=lambda p: p["lift"] + 6)),
     "taper": of("e2", _tapers), "through": of("e3", _through)},
    [
        ("counterbore", {"hole": "counterbore"}), ("countersink", {"hole": "countersink"}),
        ("lifted", {"lift": 25}), ("lowered", {"lift": -4}), ("tapered", {"taper": -8}),
        ("through", {"through": True}), ("thick", {"h": 35}), ("thin", {"h": 9}),
        ("lifted_thick", {"lift": 25, "h": 30}), ("tapered_through", {"taper": -5, "through": True}),
        ("all", {"h": 25, "lift": 10, "hole": "counterbore", "taper": -6, "through": True}),
        ("sink_no_round", {"hole": "countersink", "off": ("f0",)}), ("no_pull", {"off": ("pp",)}),
    ],
)  # fmt: skip


# ---- a turned cap that is a part turn sometimes
def _cap_profile(p):
    r, h = p["r"], p["h"]
    return [("low", (5, 0)), ("rim", (r, 0)), ("step", (r, 6)), ("neck", (r - 8, 6)), ("top", (r - 8, h)),
            ("bore", (5, h))]  # fmt: skip


def cap(p):
    """A cap turned from its half outline, whole or as a part turn: bevels on its rims, holes, a mark, a
    collar, and a flat filed on."""
    r, h, a = p["r"], p["h"], p["angle"]
    return [
        sketch("s1", "XZ", [poly("half", _cap_profile(p))]),
        drawn("s1", _cap_profile(p)),
        {"op": "sf_revolve", "id": "r1", "profile": "s1", "axis": "Z", "type": "angle", "angle": a},
        chamfer("c1", circle(r, z=0), 1),
        fillet("f1", circle(r - 8, z=6), 1.5),
        chamfer("c2", circle(5, z=h), 0.7),
        sketch("s2", "XY", [disc("hole", 0, r - 3.5, 1.5)], 6, face(UP, z=6)),
        extrude("e2", "s2", 20, "cut", flip=True),
        chamfer("c3", circle(1.5, z=6), 0.4),
        sketch("s3", "XY", [disc("pin", 0, r - 11, 1.2)], h, face(UP, z=h)),
        extrude("e3", "s3", 3),
        fillet("f2", circle(1.2, z=h + 3), 0.3),
        fillet("f3", circle(r - 8, z=h), 0.8),
        sketch("s4", "XY", [disc("dent", 0, 7, 1)], 0, face(DOWN, z=0)),
        extrude("e4", "s4", 1.5, "cut"),
        chamfer("c4", circle(1, z=0), 0.2),
    ]


CAP = Part(
    "cap", cap, {"r": 24, "h": 16, "angle": 360},
    {"r": outline("s1", _cap_profile), "h": outline("s1", _cap_profile),
     "angle": edit("sf_revolve_edit", "r1", angle="angle")},
    [
        ("most", {"angle": 300}), ("half", {"angle": 180}), ("third", {"angle": 120}),
        ("high", {"h": 40}), ("low", {"h": 11}), ("half_high", {"angle": 180, "h": 34}),
        ("no_bevel", {"off": ("c1",)}), ("most_no_neck", {"angle": 300, "off": ("f1",)}),
    ],
)  # fmt: skip


PARTS = [DUCT, CASE, TRAY, SPROCKET, WEDGE, FLUSH, PLATE, BASE, CAP]
# Parts that turn as a whole when their first sketch goes to another origin plane, and to which: every
# later step stands on the part. (In the others a sketch lies on an origin plane, a pattern runs along
# an origin axis or a face is moved along one: those stay where they are, as they should.)
TURNED = {
    "box": ("XZ",), "heatsink": ("XZ",), "clamp": ("YZ",), "chassis": ("XZ",), "bottle": ("XZ", "YZ"),
    "vise": ("XZ", "YZ"), "framed": ("XZ", "YZ"), "case": ("XZ",), "tray": ("XZ", "YZ"),
    "wedge": ("XZ", "YZ"), "plate": ("XZ", "YZ"), "base": ("XZ", "YZ"), "cap": ("YZ",),
}  # fmt: skip
QUICK = {
    "duct": ("all", "wide"), "case": ("all",), "tray": ("both",), "sprocket": ("all_wide", "thick"),
    "wedge": ("both_cut", "hole_late"), "flush": ("all", "no_pads"), "plate": ("two_wide", "whole"),
    "base": ("all", "lifted"), "cap": ("half_high",),
}  # fmt: skip
