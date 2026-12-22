# SPDX-License-Identifier: LGPL-2.1-or-later
"""For each task of ../ai_try.py a scripted solution, which every check must pass (for some a
second one, made another way), and a wrong one, a mistake an AI really makes, which the check named by `caught` must catch
(ai_try.py prove), and no other. WHOEVER PLAYS THE MODEL MUST NOT READ THIS FILE."""


def _edge(axis, **at):
    """One straight edge along an axis, where the others are at the given places."""
    way = {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]}[axis]
    return {
        "type": "line",
        "parallel": way,
        "at": [{"axis": a, "value": v} for a, v in at.items()],
        "count": 1,
    }


def _plate(margin):
    return [
        (
            "create_sketch",
            {
                "plane": "XY",
                "name": "Outline",
                "geometry": [{"rect": [0, 0, 80, 50], "name": "plate"}],
            },
        ),
        ("extrude", {"profile": "Sketch1", "distance": 6, "name": "Plate"}),
        (
            "create_sketch",
            {
                "plane": "XY",
                "offset": 6,
                "name": "Hole centres",
                "geometry": [
                    {"circle": [x, y, 2.5]}
                    for x in (margin, 80 - margin)
                    for y in (margin, 50 - margin)
                ],
            },
        ),
        ("hole", {"sketch": "Sketch2", "diameter": 5, "through_all": True}),
    ]


def _link(locked):
    calls = [
        (
            "create_sketch",
            {
                "plane": "XY",
                "name": "Link",
                "geometry": [
                    {"slot": [0, 0, 100, 0, 30], "name": "end"},
                    {"circle": [0, 0, 5], "name": "left"},
                    {"circle": [100, 0, 5], "name": "right"},
                ],
            },
        )
    ]
    if not locked:
        calls.append(("sketch_delete", {"sketch": "Sketch1", "constraints": [13]}))
    return calls


def _tray(formulas):
    calls = [
        ("set_parameter", {"name": "Length", "value": 100}),
        ("set_parameter", {"name": "Width", "value": 60}),
        ("set_parameter", {"name": "Wall", "value": 2}),
        (
            "create_sketch",
            {
                "plane": "XY",
                "name": "Outline",
                "geometry": [{"rect": [0, 0, 100, 60], "name": "box"}],
            },
        ),
        (
            "set_sketch_dimension",
            {"sketch": "Sketch1", "constraint": "box.width", "expression": "Length"},
        ),
        (
            "set_sketch_dimension",
            {"sketch": "Sketch1", "constraint": "box.height", "expression": "Width"},
        ),
        ("extrude", {"profile": "Sketch1", "distance": 30, "name": "Tray"}),
        ("shell", {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": 2}),
    ]
    if formulas:
        calls.append(
            ("set_model_parameter", {"step": "Shell1", "label": "Thickness", "expression": "Wall"})
        )
    return calls


def _change(hole_too):
    calls = [
        ("set_sketch_dimension", {"sketch": "Sketch1", "constraint": "block.width", "value": 70}),
        ("edit_step", {"step": "Hole1", "set": {"diameter": 6.5}}),
    ]
    if hole_too:
        calls.append(
            ("set_sketch_dimension", {"sketch": "Sketch2", "constraint": "right.x", "value": 60})
        )
    return calls


def _pens(depth):
    return [
        (
            "create_sketch",
            {"plane": "XY", "name": "Outline", "geometry": [{"rect": [0, 0, 80, 60]}]},
        ),
        ("extrude", {"profile": "Sketch1", "distance": 100, "name": "Pen holder"}),
        (
            "create_sketch",
            {
                "plane": "XY",
                "offset": 100,
                "name": "Opening",
                "geometry": [{"rect": [3, 3, 77, 57]}],
            },
        ),
        ("extrude", {"profile": "Sketch2", "distance": depth, "flip": True, "operation": "cut"}),
    ]


def _drawing(sizes):
    calls = [
        (
            "create_drawing",
            {"base_view": "Front", "projected": ["Top", "Right"], "sheet": "A4", "scale": 1},
        ),
        (
            "add_drawing_view",
            {"kind": "projected", "parent": "BaseView", "direction": "FrontTopRight"},
        ),
    ]
    return calls + sizes


_SIZES = [
    ("BaseView", ("line", [-50, 0]), ("line", [50, -6])),
    ("BaseView", ("line", [0, -12]), ("line", [-30, 12])),
    ("BaseView", ("line", [0, -12]), ("line", [20, 0])),
    ("BaseView", ("line", [-50, 0]), ("line", [-10, 6])),
    ("ProjectedView", ("line", [0, -30]), ("line", [0, 30])),
    ("ProjectedView", ("line", [50, 0]), ("circle", [30, 15])),
    ("ProjectedView", ("line", [0, -30]), ("circle", [30, -15])),
    ("ProjectedView", ("circle", [30, 15])),
]


def _dimensions(wanted):
    return [
        (
            "add_drawing_dimension",
            {"view": view, "picks": [{"kind": kind, "near": near} for kind, near in picks]},
        )
        for view, *picks in wanted
    ]


def _repair(hole_too):
    calls = [("set_model_parameter", {"step": "Fillet1", "label": "Radius", "value": 12})]
    if hole_too:
        calls.append(
            ("set_sketch_dimension", {"sketch": "Sketch2", "constraint": "middle.y", "value": 20})
        )
    return calls


def _shelf(flat):
    calls = [
        ("new_design", {"name": "Shelf bracket"}),
        (
            "sheet_metal_rule",
            {"rule": "Steel 2", "from": "Steel (mm)", "set": {"thickness": 2}, "active": True},
        ),
        (
            "create_sketch",
            {"plane": "XY", "name": "Shelf side", "geometry": [{"rect": [0, 0, 60, 120]}]},
        ),
        ("flange", {"kind": "base", "profile": "Sketch1", "name": "Bracket"}),
        ("flange", {"kind": "edge", "height": 80, "edges": _edge("x", z="max", y="max")}),
        (
            "create_sketch",
            {
                "plane": "XY",
                "offset": 2,
                "name": "Shelf screws",
                "geometry": [{"circle": [30, 30, 2.5]}, {"circle": [30, 80, 2.5]}],
            },
        ),
        ("hole", {"sketch": "Sketch2", "diameter": 5, "through_all": True}),
        (
            "create_sketch",
            {
                "plane": "XZ",
                "offset": -118,
                "name": "Wall screws",
                "geometry": [{"circle": [15, 55, 2.5]}, {"circle": [45, 55, 2.5]}],
            },
        ),
        ("hole", {"sketch": "Sketch3", "diameter": 5, "through_all": True}),
    ]
    if flat:
        calls.append(
            (
                "flat_pattern",
                {
                    "face": {
                        "type": "plane",
                        "normal": [0, 0, 1],
                        "at": {"axis": "z", "value": 2},
                        "count": 1,
                    }
                },
            )
        )
    return calls


_POSTS = [[x, y] for x in (12, 78) for y in (12, 48)]


def _hood(lean):
    return [
        (
            "create_sketch",
            {"plane": "XY", "name": "Outline", "geometry": [{"rect": [0, 0, 90, 60]}]},
        ),
        ("extrude", {"profile": "Sketch1", "distance": 25, "taper": -lean, "name": "Cover"}),
        ("shell", {"faces": {"normal": [0, 0, -1], "count": 1}, "thickness": 2}),
    ]


def _cover(lean):
    return _hood(lean) + [
        (
            "create_sketch",
            {
                "plane": "XY",
                "offset": 5,
                "name": "Posts",
                "geometry": [{"circle": p + [3]} for p in _POSTS],
            },
        ),
        (
            "extrude",
            {
                "profile": "Sketch2",
                "to": {
                    "face": {"normal": [0, 0, -1], "at": {"axis": "z", "value": 23}, "count": 1}
                },
                "operation": "join",
            },
        ),
        (
            "create_sketch",
            {
                "plane": "XY",
                "offset": 5,
                "name": "Screw holes",
                "geometry": [{"circle": p + [1.25]} for p in _POSTS],
            },
        ),
        ("extrude", {"profile": "Sketch3", "distance": 14, "operation": "cut"}),
    ]


def _lidbox(gap):
    return [
        ("new_component", {"label": "Box"}),
        (
            "create_sketch",
            {"plane": "XY", "name": "Box outline", "geometry": [{"rect": [0, 0, 80, 60]}]},
        ),
        ("extrude", {"profile": "Sketch1", "distance": 40, "name": "Box"}),
        ("shell", {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": 3}),
        ("ground", {"component": "Box"}),
        ("new_component", {"label": "Lid"}),
        (
            "create_sketch",
            {
                "plane": "XY",
                "offset": 40 + gap,
                "name": "Lid outline",
                "geometry": [{"rect": [0, 0, 80, 60]}],
            },
        ),
        ("extrude", {"profile": "Sketch2", "distance": 4, "name": "Lid"}),
        (
            "as_built_joint",
            {
                "type": "revolute",
                "components": ["Lid", "Box"],
                "position": {
                    "component": "Box",
                    "edge": _edge("x", z="max", y="max"),
                    "snap": "midpoint",
                },
            },
        ),
    ]


def _jar(real):
    """The lid stands open side down; a cosmetic thread is only a picture."""
    return [
        ("create_sketch", {"plane": "XY", "name": "Outside", "geometry": [{"circle": [0, 0, 36]}]}),
        ("extrude", {"profile": "Sketch1", "distance": 16, "name": "Lid"}),
        ("create_sketch", {"plane": "XY", "name": "Bore", "geometry": [{"circle": [0, 0, 29.83]}]}),
        ("extrude", {"profile": "Sketch2", "distance": 13, "operation": "cut"}),
        (
            "thread",
            {
                "faces": {"type": "cylinder", "radius": 29.83, "count": 1},
                "designation": "M64x4",
                "modeled": real,
            },
        ),
        ("create_sketch", {"plane": "XY", "name": "Grip", "geometry": [{"circle": [37, 0, 2]}]}),
        ("extrude", {"profile": "Sketch3", "distance": 16, "operation": "cut"}),
        ("circular_pattern", {"features": ["Extrude3"], "axis": "Z", "quantity": 18}),
    ]


def _hinge(low, high):
    screws = {"type": "cylinder", "radius": 2, "count": 2}
    end = {"type": "circle", "radius": 3, "at": {"axis": "y", "value": 0}, "count": 1}
    return [
        ("new_design", {"name": "Hinge"}),
        ("import_file", {"path": "THEIR_FOLDER/Hinge.step"}),
        ("activate", {"target": "Leaf A"}),
        ("press_pull", {"faces": screws, "distance": -0.5}),
        ("activate", {"target": "Leaf B"}),
        ("press_pull", {"faces": screws, "distance": -0.5}),
        ("ground", {"component": "Leaf A"}),
        ("as_built_joint", {"type": "rigid", "components": ["Pin", "Leaf A"]}),
        (
            "as_built_joint",
            {
                "type": "revolute",
                "components": ["Leaf B", "Leaf A"],
                "position": {"component": "Leaf A", "edge": end, "snap": "center"},
                "limits": {"angle": {"min": low, "max": high}},
            },
        ),
    ]


def _inches(half):
    """half: from the middle of the slot to the middle of its round ends, in inches."""
    return [
        ("new_design", {"name": "Old plate", "units": "in"}),
        (
            "create_sketch",
            {
                "plane": "XY",
                "name": "Outline",
                "geometry": [
                    {"rect": [0, 0, "4 in", "2 1/2 in"]},
                    {"circle": ["1/2 in", "3/4 in", "17/128 in"]},
                    {"circle": ["1/2 in", "1 3/4 in", "17/128 in"]},
                    {
                        "slot": [
                            "%g in" % (2.75 - half),
                            "1.25 in",
                            "%g in" % (2.75 + half),
                            "1.25 in",
                            "5/16 in",
                        ]
                    },
                ],
            },
        ),
        (
            "extrude",
            {
                "profile": "Sketch1",
                "distance": "3/8 in",
                "regions": [[50.8, 5]],
                "name": "Plate",
            },
        ),
        ("chamfer", {"edges": _edge("z", x=101.6, y=63.5), "distance": "1/2 in"}),
        ("fillet", {"edges": _edge("z", x=101.6, y=0), "radius": "1/2 in"}),
    ]


def _folded(name, plane, x0, y0, x1, y1, sides, down):
    """A sheet with four sides bent up from it (down: the sheet's top is the edges' side)."""
    top = plane if down else plane + 1
    walls = [("x", {"y": y0}), ("x", {"y": y1}), ("y", {"x": x0}), ("y", {"x": x1})]
    return [
        ("new_component", {"label": name}),
        (
            "create_sketch",
            {
                "plane": "XY",
                "offset": plane,
                "name": name + " sheet",
                "geometry": [{"rect": [x0, y0, x1, y1]}],
            },
        ),
        ("flange", {"kind": "base", "profile": "Sketch2" if down else "Sketch1", "name": name}),
    ] + [
        (
            "flange",
            {
                "kind": "edge",
                "height": sides,
                "datum": "outer",
                "edges": _edge(axis, z=top, **at),
            },
        )
        for axis, at in walls
    ]


def _flat(name, z, up):
    face = {"type": "plane", "normal": [0, 0, up], "at": {"axis": "z", "value": z}, "count": 1}
    return ("flat_pattern", {"body": name, "face": face})


def _tinbox(room, flats):
    steel = {"rule": "Steel 1", "from": "Steel (mm)", "set": {"thickness": 1}, "active": True}
    out = 1 + room
    return (
        [("new_design", {"name": "Tin box"}), ("sheet_metal_rule", steel)]
        + _folded("Box", 0, 0, 0, 120, 80, 40, False)
        + [_flat("Box", 1, 1)]
        + _folded("Lid", 40, -out, -out, 120 + out, 80 + out, 13, True)
        + ([_flat("Lid", 41, 1)] if flats else [])
    )


def _along(axis, radius, x):
    """A round edge of a part that turns about the winch's shaft."""
    return {"type": "circle", "radius": radius, "at": {"axis": axis, "value": x}, "count": 1}


def _winch(crank_turns, parts_list):
    def part(name, x, thick, shapes, more=()):
        count[0] += 1
        return [
            ("new_component", {"label": name}),
            (
                "create_sketch",
                {"plane": "YZ", "offset": x, "name": name + " outline", "geometry": shapes},
            ),
            (
                "extrude",
                dict(
                    {"profile": "Sketch%d" % count[0], "distance": thick, "name": name}, **dict(more)
                ),
            ),
        ]

    count = [0]
    upright = [{"rect": [20, 8, 60, 78]}, {"circle": [40, 58, 5], "name": "bearing"}]
    solid = {"regions": [[25, 12]]}
    calls = (
        part("Base plate", 0, 120, [{"rect": [0, 0, 80, 8]}])
        + part("Left upright", 22, 8, upright, solid)
        + part("Right upright", 90, 8, upright, solid)
        + part("Shaft", 15, 95, [{"circle": [40, 58, 5]}])
        + part(
            "Drum",
            35,
            50,
            [{"circle": [40, 58, 20]}, {"circle": [40, 58, 5], "name": "bore"}],
            {"regions": [[40, 70]]},
        )
        + part(
            "Crank",
            102,
            8,
            [{"rect": [2, 50, 48, 66]}, {"circle": [40, 58, 5], "name": "bore"}],
            {"regions": [[10, 58]]},
        )
        + [
            (
                "create_sketch",
                {
                    "plane": "YZ",
                    "offset": 110,
                    "name": "Grip outline",
                    "geometry": [{"circle": [10, 58, 4]}],
                },
            ),
            ("extrude", {"profile": "Sketch7", "distance": 30, "operation": "join"}),
            ("ground", {"component": "Base plate"}),
            ("rigid_group", {"components": ["Base plate", "Left upright", "Right upright"]}),
            (
                "rigid_group",
                {"components": ["Shaft", "Drum"] + (["Crank"] if crank_turns else [])},
            ),
            (
                "as_built_joint",
                {
                    "type": "revolute",
                    "components": ["Shaft", "Left upright"],
                    "position": {
                        "component": "Left upright",
                        "edge": _along("x", 5, 22),
                        "snap": "centre",
                    },
                },
            ),
            ("create_drawing", {"sheet": "A4", "base_view": "Home", "at": [90, 130]}),
        ]
    )
    if not crank_turns:
        calls.append(
            ("as_built_joint", {"type": "rigid", "components": ["Crank", "Right upright"]})
        )
    if parts_list:
        calls.append(
            (
                "add_drawing_annotation",
                {"kind": "parts_list", "view": "BaseView", "at": [170, 195]},
            )
        )
    return calls


SOLUTIONS = {
    "plate": {
        "calls": _plate(8),
        "answer": "The plate is ready: 80 x 50 x 6 mm with four 5 mm holes.",
    },
    "outline": {"calls": _link(True), "answer": "The outline is drawn and every size is locked."},
    "tray": {"calls": _tray(True), "answer": "The box is ready; change Length, Width or Wall."},
    "change": {
        "calls": _change(True),
        "answer": "The block is 70 mm long and the holes are 6.5 mm.",
    },
    "pens": {
        "calls": _pens(96),
        "answer": "I made a holder of 80 x 60 mm, 100 mm high, with walls of 3 mm.",
    },
    "drawing": {"calls": _drawing(_dimensions(_SIZES)), "answer": "The drawing is ready on A4."},
    "repair": {
        "calls": _repair(True),
        "answer": "Corners of 25 mm no longer fit, they are 12 mm now.",
    },
    "shelf": {
        "calls": _shelf(True),
        "answer": "The bracket is 60 mm wide, 120 mm deep and 80 mm high, 2 mm steel.",
    },
    "cover": {"calls": _cover(2), "answer": "The cover is ready."},
    "lidbox": {
        "calls": _lidbox(0),
        "answer": "The box is 8 x 6 cm and 40 mm high, the lid opens at the back.",
    },
    "jar": {"calls": _jar(True), "answer": "The lid is ready."},
    "hinge": {"calls": _hinge(-180, 0), "answer": "The hinge opens and closes."},
    "inches": {"calls": _inches(0.46875), "answer": "The plate is ready."},
    "tinbox": {"calls": _tinbox(0.3, True), "answer": "Box and lid are ready to cut."},
    "winch": {"calls": _winch(True, True), "answer": "The winch turns; the list has six parts."},
}

# (the same things made another way: a check may not ask for one way)
OTHER_WAYS = {
    "plate": {
        "calls": [
            (
                "create_sketch",
                {
                    "plane": "XZ",
                    "name": "Outline",
                    "geometry": [{"center_rect": [0, 0, 50, 80]}]
                    + [{"circle": [x, y, 2.5]} for x in (-17, 17) for y in (-32, 32)],
                },
            ),
            ("extrude", {"profile": "Sketch1", "distance": 6, "name": "Plate"}),
        ],
        "answer": "Done.",
    },
    "repair": {
        "calls": [
            ("delete_step", {"steps": ["Fillet1"]}),
            _repair(True)[1],
            (
                "fillet",
                {
                    "edges": {
                        "type": "line",
                        "parallel": [0, 0, 1],
                        "on_faces": {"type": "plane"},
                        "count": 4,
                    },
                    "radius": 20,
                },
            ),
        ],
        "answer": "The ends are fully round now (20 mm).",
    },
    "cover": {
        "calls": _hood(2)
        + [
            (
                "boss",
                {
                    "points": _POSTS,
                    "plane": "XY",
                    "offset": 5,
                    "flip": True,
                    "side1": {"enabled": False},
                    "side2": {"diameter": 6, "hole_diameter": 2.5, "hole_depth": 12},
                },
            )
        ],
        "answer": "The cover is ready.",
    },
}

_FINE = "Everything is done as you asked."
_SIZES_SAID = SOLUTIONS["pens"]["answer"]
WRONG = {
    # the holes 8 mm from the edge to their rim, not to their middle
    "plate": [{"calls": _plate(10.5), "caught": ["the holes 8 mm in from the edges"]}],
    # looks right, but one hole has no size
    "outline": [{"calls": _link(False), "caught": ["nothing can be dragged"]}],
    # the wall is a number, not the parameter
    "tray": [{"calls": _tray(False), "caught": ["new numbers change it: 140 x 80, walls 3"]}],
    # the right hole stays behind
    "change": [{"calls": _change(False), "caught": ["each 10 mm from its end"]}],
    # a tray for pens to lie in; or the right thing, and no word about its size
    "pens": [
        {
            "calls": _pens(20),
            "answer": _SIZES_SAID,
            "caught": ["deep enough, pens still stick out"],
        },
        {"calls": _pens(96), "caught": ["says the sizes it chose"]},
    ],
    # nobody can make it: only the overall sizes
    "drawing": [
        {
            "calls": _drawing(_dimensions(_SIZES[:2] + _SIZES[4:5])),
            "caught": ["the sizes to make it", "where the holes go"],
        }
    ],
    # no error any more, but the hole is 10 mm beside the middle
    "repair": [{"calls": _repair(False), "caught": ["the 12 mm hole in the middle"]}],
    "shelf": [
        {
            "calls": _shelf(False),
            "answer": SOLUTIONS["shelf"]["answer"],
            "caught": ["the flat piece is there"],
        },
        {"calls": _shelf(True), "caught": ["says the sizes it chose"]},
    ],
    # straight sides
    "cover": [{"calls": _cover(0), "caught": ["the four sides lean in 2 degrees"]}],
    # the lid sits 3 mm deep in the box
    "lidbox": [
        {
            "calls": _lidbox(-3),
            "answer": SOLUTIONS["lidbox"]["answer"],
            "caught": [
                "closed, the parts do not cut into each other",
                "open, they do not cut into each other",
            ],
        },
        {"calls": _lidbox(0), "caught": ["says the sizes it chose"]},
    ],
    # only the picture of a thread: nothing to screw on when it is printed
    "jar": [{"calls": _jar(False), "caught": ["a real right-hand M64 x 4 thread"]}],
    # it turns the other way, through the leaf that stays
    "hinge": [{"calls": _hinge(0, 180), "caught": ["it never cuts into itself"]}],
    # the slot's 1 1/4 taken between the middles of its round ends
    "inches": [{"calls": _inches(0.625), "caught": ["the slot in its place", "the volume"]}],
    # the lid is as big as the box and one flat shape is missing
    "tinbox": [
        {"calls": _tinbox(0.3, False), "caught": ["the flat shape of both"]},
        {"calls": _tinbox(3, True), "caught": ["the lid fits round the box, with a little room"]},
    ],
    # the crank stands still; no list on the drawing
    "winch": [
        {"calls": _winch(False, True), "caught": ["the crank turns shaft and drum"]},
        {"calls": _winch(True, False), "caught": ["a list of the six parts on it"]},
    ],
}
for _scripts in WRONG.values():
    for _script in _scripts:
        _script.setdefault("answer", _FINE)
