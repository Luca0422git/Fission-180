# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools for Shape Optimization, a study type of simulate_tools.py (create_study, add_constraint, add_load, solve_study and
study_results work on it as on every study): its criteria (study_settings' `shape`), preserve_region and
create_optimized_body. The work is in actions/shape_actions.py. Pure Python (the names below are shape_study_core's: the AI
app's extension has none of the program's modules; test_shape_study_core compares them)."""

import os

from . import kit
from .kit import array, boolean, enum, free_object, number, positive, schema, string
from .registry import define, example

KIND = "shape_optimization"
# as the study's card in simulation_core.STUDY_TYPES (which the AI app's extension does not carry; test_shape_study_core holds the two
# together); this study's own checks set the variable (Fission180Tests/headless/shape_study_check.switch_on) before the tools load
READY = False or bool(os.environ.get("FISSION180_TRY_SHAPE"))
STUDY_KINDS = (KIND,) if READY else ()
WAITING = () if READY else ("preserve_region", "create_optimized_body")  # (their handlers are there, no app is offered them)
GOALS = ("stiff", "light")
MAKES = ("any", "print", "mill", "cut")
SIDES = ("+x", "-x", "+y", "-y", "+z", "-z")
DETAILS = ("coarse", "medium", "fine")
_CREATE = (
    "shape_optimization: takes away the material a part does not need: hold and load it as in static_stress, "
    "study_settings shape (the weight wanted, symmetry, how it is made), preserve_region, solve_study (minutes), "
    "create_optimized_body. One body, one material. "
)
_SETTINGS = "shape: a shape_optimization study's criteria (it has no mesh or contacts of its own). "
_SOLVE = (
    "A shape_optimization study takes 1 to 20 minutes (give timeout): the new shape is always checked with a Static Stress "
    "solve, and the answer says how strong it is by that check. "
)
CREATE, SETTINGS, SOLVE = (text if READY else "" for text in (_CREATE, _SETTINGS, _SOLVE))


def shape():
    """study_settings' shape: what check_shape holds a call to. The tool list only has SHORT of it (one tool may not be long)."""
    return {
        "type": "object",
        "description": "shape_optimization: what the new shape shall be, with what is given of these",
        "additionalProperties": False,
        "properties": {
            "goal": enum(GOALS, "stiff: the stiffest part at the weight (default); light: the lightest that still has "
                         "`safety`"),
            "percent": number("stiff: the weight that stays, % of the part's (30)", minimum=1, maximum=100),
            "mass_g": positive("stiff: the weight wanted in grams, instead of percent"),
            "safety": positive("the safety factor the check must reach (2; 15 at most)"),
            "movement": number("the most a loaded place may move, mm (0: no limit): light aims at it, the check holds both to it", minimum=0),
            "thinnest": number("no rib or wall thinner than this, mm (0: as thin as the cubes allow)", minimum=0),
            "mirror": array({"type": "string", "enum": ["x", "y", "z"]}, "same on both sides of the middle, across these axes", 0, 3),
            "detail": enum(DETAILS, "how fine it is worked out (medium); finer is slower"),
            "cube": number("instead of detail: the size of the cubes it is worked out on, mm (0: from detail)", minimum=0),
            "make": enum(MAKES, "how it will be made: any (default), print (no supports), mill (the cutter reaches all of "
                         "it from `ways`), cut (the same all through, along `along`)"),
            "up": enum(SIDES, "print: which side is up (+z)"),
            "overhang": number("print: the flattest underside without support, degrees from the plate (45)", minimum=0, maximum=89),
            "ways": array({"type": "string", "enum": list(SIDES)}, "mill: the sides the cutter comes from", 1, 6),
            "tool": number("mill: the cutter's diameter, mm", minimum=0),
            "along": enum(("x", "y", "z"), "cut: the axis it is cut along (z)"),
            "keep_loaded": boolean("the held and loaded faces stay (true)"),
            "depth": number("how deep under those faces the material stays, mm (0: two cubes)", minimum=0),
        },
    }


SHORT = (
    "shape_optimization, any of: goal stiff (default) or light (the lightest that passes); percent that stays (30) or "
    "mass_g; what the check must show: safety (2, 15 at most), movement mm; thinnest rib mm; mirror [x, y, z]; detail coarse, medium, fine or cube "
    "mm; make any, print (up +z, overhang 45), mill (ways [+z, -z], tool mm), cut (along z); keep_loaded (true), depth mm"
)
SETTING = {"shape": free_object(SHORT)} if READY else {}


def check_shape(args, problems):
    if isinstance(args.get("shape"), dict):
        kit.check(shape(), args["shape"], "shape", problems)


def _region(args, problems):
    shape_ = args.get("shape", "faces")
    fits = {"faces": ("depth",), "box": ("sizes",), "cylinder": ("radius", "length"), "sphere": ("radius",)}[shape_]
    for key in ("depth", "sizes", "radius", "length"):
        if key in args and key not in fits:
            problems.append("%s does not belong to %s (it takes %s)" % (key, shape_, " and ".join(fits)))


if READY:
    define(
        "preserve_region",
        "Preserve region",
        "simulate",
        "SIMULATION > SETUP > SHAPE OPTIMIZATION > Preserve Region",
        "Material a shape_optimization study must leave as it is. shape faces (default): the picked faces, `depth` mm deep; "
        "box, cylinder, sphere: that volume about the one face, hole, edge or corner picked (sizes 0: from the pick). The held "
        "and loaded faces are kept anyway (shape keep_loaded). on: picks as in add_constraint. Delete: edit_study_item.",
        schema(
            {
                "study": string("the study's id or name (default: the newest study)"),
                "on": array(free_object("a pick on a body: {face | edge | vertex: selector, of: body}"), "what must stay", 1),
                "shape": enum(("faces", "box", "cylinder", "sphere"), "faces, or a volume",
                              default="faces"),
                "depth": number("faces: how deep, mm (0: two cubes)", minimum=0),
                "radius": number("mm (0: one and a half times the hole's)", minimum=0),
                "length": number("cylinder: mm (0: as long as the hole)", minimum=0),
                "sizes": array({"type": "number", "minimum": 0}, "box: its sizes along X, Y, Z, mm (0: the pick's)", 3, 3),
                "label": string("its name"),
            },
            required=("on",),
        ),
        extra=_region,
        id_base="PreserveRegion",
        title_fn=lambda a: "AI: Preserve region",
        examples=[
            example({"on": [{"face": {"type": "cylinder", "count": 1}}], "shape": "cylinder"}, "a ring round a hole stays"),
            example({"on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "depth": 3}, "the top stays, 3 mm deep"),
        ],
    )
    define(
        "create_optimized_body",
        "Create optimized body",
        "simulate",
        "SIMULATION > RESULTS > SHAPE OPTIMIZATION > Create Body",
        "Put the shape a solved shape_optimization study found into the design. as solid (default): a body with one timeline "
        "step, and the Static Stress study that checks it, solved; mesh: the fine smooth surface as a mesh body for a 3D "
        "printer. The original body is hidden, not changed. One undo step. A shape that is weaker than asked for is refused "
        "unless weak_too is true: say so to the person then.",
        schema(
            {
                "study": string("the study's id or name (default: the newest study)"),
                "as": enum(("solid", "mesh"), "what it becomes", default="solid"),
                "check": boolean("solid: solve its check (true)", default=True),
                "weak_too": boolean("also when the check says it is too weak", default=False),
            }
        ),
        id_base="OptimizedBody",
        title_fn=lambda a: "AI: Create optimized body",
        examples=[example({}, "the newest study's shape as a body, checked"), example({"as": "mesh"}, "for the 3D printer")],
    )
