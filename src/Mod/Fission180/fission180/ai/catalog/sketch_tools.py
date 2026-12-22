# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools for the SKETCH tab: sketches of open curves, adding to and reading an existing
sketch, constraints and dimensions (with Fusion's names: Collinear, Concentric, Midpoint...),
Polygon, Trim, Text. Pure Python (the work is in fission180/ai/actions/sketch_actions.py and
the design steps of fission180/ai/ops/sketch_ops.py)."""

import copy
import re
import unicodedata

from . import kit
from .core_tools import GEOMETRY_ITEM, check_geometry, check_sketch_place
from .kit import UNITS, array, boolean, enum, integer, number, obj, point2, positive, schema
from .kit import string
from .registry import define, example

_CURVE_ITEM = obj(
    {
        "line": kit.lengths(4, "[x1, y1, x2, y2]"),
        "arc": kit.lengths(5, "[cx, cy, r, a0, a1]: counter-clockwise from a0 to a1 degrees"),
        "circle": kit.lengths(3, "[cx, cy, r]"),
        "point": kit.lengths(2, "[x, y]: a sketch point"),
        "polyline": array(kit.lengths(2), "[[x, y], ...] an open chain of lines", 2),
    },
    description="exactly one of line, arc, circle, point, polyline",
)
CURVE_KINDS = ("line", "arc", "circle", "point", "polyline")


def _check_curves(items, problems, path="curves"):
    for i, item in enumerate(items if isinstance(items, list) else []):
        if isinstance(item, dict) and len([k for k in CURVE_KINDS if k in item]) != 1:
            problems.append(
                "%s[%d] must have exactly one of %s" % (path, i, ", ".join(CURVE_KINDS))
            )
        elif isinstance(item, dict) and "arc" in item:
            kit.check_arc(item["arc"], "%s[%d].arc" % (path, i), problems)
        elif isinstance(item, dict) and "line" in item:
            kit.check_line(item["line"], "%s[%d].line" % (path, i), problems)
        elif isinstance(item, dict) and "circle" in item:
            circle = item["circle"]
            if kit.are_numbers(circle, 3) and circle[2] <= kit.TINY:
                problems.append("%s[%d].circle radius must be above 0" % (path, i))
        elif isinstance(item, dict) and "polyline" in item:
            kit.check_repeats(item["polyline"], "%s[%d].polyline" % (path, i), problems)


def _extra_curve_sketch(args, problems):
    check_sketch_place(args, problems)
    _check_curves(args.get("curves"), problems)


define(
    "create_curve_sketch",
    "Create sketch of curves",
    "sketch",
    "SOLID > CREATE > Create Sketch (lines, arcs, points)",
    "Create a sketch of open curves and points: the paths, rails, guide curves and rib / web "
    "curves that sweep, loft, pipe, rib, web, pattern_on_path and split_body use, and points "
    "for holes and lofts. Arcs run counter-clockwise from a0 to a1 (degrees); a polyline "
    "stays open. Closed shapes (areas) are made with create_sketch. The curves come fully "
    "defined, with named dimensions the answer lists (dimensions: none leaves them free; origin "
    "measures every point from the sketch's axes). "
    + kit.SKETCH_HELP
    + " "
    + UNITS,
    schema(
        {
            "plane": enum(["XY", "XZ", "YZ"]),
            "offset": number("mm along the plane's normal (XZ: +Y, as in Fusion)", default=0),
            "face": kit.selector(
                "Instead of plane: the flat face to sketch on (one face). With plane and "
                "offset too: on that face, in the plane's axes"
            ),
            "on": string("Instead of plane: the id of a construction plane to sketch on"),
            "curves": array(_CURVE_ITEM, "the curves and points", 1),
            "dimensions": enum(["sizes", "origin", "none"], kit.DIMENSIONS_ARG, default="sizes"),
        },
        ["curves"],
    ),
    steps=lambda a, step_id: [
        dict(copy.deepcopy(a), op="sf_curves", id=step_id, dimensions=a.get("dimensions", "sizes"))
    ],
    ops=["sf_curves"],
    extra=_extra_curve_sketch,
    needs=(),
    id_base="Sketch",
    title_fn=lambda a: "AI: Sketch of curves on %s"
    % (a.get("plane") or ("a face" if "face" in a else "") or a.get("on", "")),
    examples=[
        example(
            {"plane": "XZ", "curves": [{"line": [0, 0, 0, 40]}, {"arc": [20, 40, 20, 90, 180]}]},
            "a sweep path: a straight line up, then a quarter arc",
        ),
        example(
            {"plane": "XY", "curves": [{"point": [10, 10]}, {"point": [30, 10]}]},
            "two sketch points (hole centres)",
        ),
    ],
)


def _extra_add_to_sketch(args, problems):
    if not args.get("geometry") and not args.get("curves"):
        problems.append("give geometry (closed shapes) and / or curves (open curves, points)")
    check_geometry(args.get("geometry"), problems)
    _check_curves(args.get("curves"), problems)


define(
    "add_to_sketch",
    "Add to sketch",
    "sketch",
    "SKETCH > CREATE (Line, Rectangle, Circle, Arc, Polygon, Slot, Spline, Point)",
    "Draw more in an existing sketch (Fusion: edit the sketch and draw): closed shapes "
    "(geometry, the same items as create_sketch, with their named dimensions) and open curves "
    "or points (curves, the same items as create_curve_sketch). construction: true draws "
    "construction geometry (dashed, it makes no area: guides for constraints and axes). "
    "Coordinates are the sketch's own x / y (see get_sketch). Everything built from the "
    "sketch updates. A new line along a line already there does not lie on top of it (as the "
    "SKETCH tab's Line): lying wholly on it, it is not added (that line is the edge); running "
    "on past it, it starts at that line's end; the answer says so. "
    + kit.GEOMETRY_HELP + " " + UNITS,
    schema(
        {
            "sketch": kit.step_id("the sketch to draw in"),
            "geometry": array(GEOMETRY_ITEM, "closed shapes", 1),
            "curves": array(_CURVE_ITEM, "open curves and points", 1),
            "construction": boolean("construction geometry", default=False),
            "dimensions": enum(["sizes", "origin", "none"], kit.DIMENSIONS_ARG, default="sizes"),
        },
        ["sketch"],
    ),
    extra=_extra_add_to_sketch,
    own_id=False,
    title_fn=lambda a: "AI: Draw in %s" % a.get("sketch", "sketch"),
    examples=[
        example(
            {"sketch": "Sketch1", "geometry": [{"circle": [20, 10, 4], "name": "bore"}]},
            "a circle (bore.diameter) added to Sketch1",
        ),
        example(
            {"sketch": "Sketch1", "curves": [{"line": [0, -5, 0, 25]}], "construction": True},
            "a construction line (for example a revolve axis)",
        ),
    ],
)

define(
    "get_sketch",
    "Get sketch",
    "sketch",
    "BROWSER > Sketches (and the Sketch Palette)",
    "Read a sketch: its plane and placement (origin, x_axis, y_axis and normal: the side its "
    "offset counts, +Y for a sketch on XZ, as in Fusion; own_normal when the normal it is "
    "saved with differs, -Y on XZ; extrudes_toward: where a new extrude's positive distance "
    "goes, the normal unless an older extrude of it went the other way), every curve by "
    "index (type, points, radius, construction or not), every constraint by index (type, "
    "name, the curves it ties, its value for dimensions, driving or not, and for an unnamed "
    "dimension its parameter: the name Change Parameters and formulas use, d7), how many "
    "degrees of freedom are left (0: fully constrained, Fusion's padlock), the constraints "
    "that conflict or are redundant, and its "
    "closed areas (with a point inside each, for regions). Use the indexes in "
    "sketch_constraint, sketch_dimension, set_sketch_dimension and sketch_delete. Indexes "
    "count from 0; a sketch's message in get_timeline / get_design names its bad constraints "
    'by these same indexes, e.g. "(constraints 58 and 59)". A sketch with projected '
    "(purple) curves lists them under projected (index, type, what they come from, whether "
    "they make profiles); one with 3D curves that follow the model (Include 3D Geometry's, "
    "Project to Surface's, Isoparametric) lists them under kept_curves by name "
    '("IncludedCurves.Edge2"). sketch_delete and sketch_break_link take both.',
    schema(
        {
            "sketch": kit.step_id("the sketch to read"),
            "start": kit.integer(
                "of a big sketch: begin at this curve and constraint", default=0, minimum=0
            ),
            "limit": kit.integer("at most this many of each", default=80, minimum=1),
        },
        ["sketch"],
    ),
    changes=False,
    examples=[example({"sketch": "Sketch1"}, "curves, constraints and areas of Sketch1")],
)

CONSTRAINTS = (
    "coincident",
    "horizontal",
    "vertical",
    "parallel",
    "perpendicular",
    "tangent",
    "equal",
    "symmetric",
    "concentric",
    "collinear",
    "midpoint",
    "fix",
    "point_on",
    "smooth",
    "curvature",  # (wave 8) Fusion's Curvature: the SKETCH tab's own G2 join
    "unfix",  # (wave 8) Fix/Unfix on something fixed
)
_POINT_REF = obj(
    {
        "curve": integer(
            "the curve's index (get_sketch); -1 the sketch's x axis, -2 its y "
            "axis; the origin is curve -1 point start; -3, -4... projected curves (their as_curve)"
        ),
        "point": enum(
            ["start", "end", "center", "whole"],
            "which point of it (whole: the " "curve itself)",
            default="whole",
        ),
    },
    ["curve"],
    "a curve, or one of its points",
)


def _extra_constraint(args, problems):
    kind = args.get("kind")
    items = args.get("items") or []
    need = {
        "horizontal": (1, 2),
        "vertical": (1, 2),
        "fix": (1, 1),
        "unfix": (1, 1),
        "symmetric": (3, 3),
        "midpoint": (2, 2),
    }.get(kind, (2, 2))
    if not need[0] <= len(items) <= need[1]:
        if need[0] == need[1]:
            problems.append("%s takes %d item(s)" % (kind, need[0]))
        else:
            problems.append("%s takes %d or %d items" % (kind, need[0], need[1]))


define(
    "sketch_constraint",
    "Sketch constraint",
    "sketch",
    "SKETCH > CONSTRAINTS",
    "Add a geometric constraint to a sketch, as Fusion's Constraints panel: coincident (two "
    "points, or a point on a curve), horizontal / vertical (a line, or two points), parallel, "
    "perpendicular, tangent, equal, collinear (two lines), concentric (two circles or arcs), "
    "midpoint (a point and a line or arc), symmetric (two points or curves and the line they "
    "mirror about, third), fix / unfix (lock or free a curve or point), point_on (a point "
    "on a curve), curvature (Fusion's Curvature: a spline and a line join with matching "
    "curvature, G2; with an arc or spline G1 and the answer says so; smooth: plain tangent). "
    "items are curves by index (get_sketch) with the point that matters (whole curves for "
    "parallel, equal, collinear, concentric, tangent; tangent and perpendicular also take the "
    "ends where two curves meet). A constraint that "
    "conflicts with the sketch is not added: the answer names the constraints it fights with.",
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "kind": enum(CONSTRAINTS),
            "items": array(_POINT_REF, "the curves / points it ties, in order", 1, 3),
        },
        ["sketch", "kind", "items"],
    ),
    extra=_extra_constraint,
    own_id=False,
    title_fn=lambda a: "AI: %s constraint" % str(a.get("kind", "")).replace("_", " ").capitalize(),
    examples=[
        example(
            {"sketch": "Sketch1", "kind": "horizontal", "items": [{"curve": 0}]},
            "make line 0 horizontal",
        ),
        example(
            {
                "sketch": "Sketch1",
                "kind": "coincident",
                "items": [{"curve": 4, "point": "center"}, {"curve": -1, "point": "start"}],
            },
            "put circle 4's centre on the sketch origin",
        ),
    ],
)

define(
    "sketch_autoconstrain",
    "AutoConstrain",
    "sketch",
    "SKETCH > CONSTRAINTS > AutoConstrain",
    "Find the constraints and dimensions a sketch still misses and add them in one step: ends "
    "that meet are joined, level and upright lines, smooth joints, equal circles and rows of holes are "
    "kept, then the sizes and places that are left get dimensions, until nothing can move. "
    "What the sketch has stays, no curve moves (unless tolerance is given). result picks how it "
    "is measured: best (default: the fewest dimensions), sizes (lengths, then places), datum "
    "(every place from the datum), symmetric (halves held alike; only when the drawing is). "
    "datum: the point places are measured from (default the sketch origin). tolerance: Modify "
    "Geometry, how far (mm) curves may move so that nearly level lines become level and ends "
    "that nearly meet are joined. preview true lists the results and changes nothing. Sizes do not "
    "hold a spline's middle: the answer names it; fix_splines true fixes it in place. Use it on a sketch drawn with "
    "add_to_sketch or taken from an SVG / DXF, before extruding.",
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "result": enum(["best", "sizes", "datum", "symmetric"], "which result", default="best"),
            "datum": _POINT_REF,
            "tolerance": number("Modify Geometry's tolerance in mm (0: no curve moves)", minimum=0, maximum=5),
            "fix_splines": boolean("fix a spline that stays free where it is", default=False),
            "preview": boolean("list the results, change nothing", default=False),
        },
        ["sketch"],
    ),
    own_id=False,
    title_fn=lambda a: "AI: AutoConstrain",
    examples=[
        example({"sketch": "Sketch1", "preview": True}, "what AutoConstrain would add to Sketch1"),
        example({"sketch": "Sketch1"}, "constrain and dimension Sketch1 fully"),
    ],
)

DIMENSION_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
DIMENSIONS = ("distance", "distance_x", "distance_y", "radius", "diameter", "angle")


def _extra_dimension(args, problems):
    kind = args.get("kind")
    items = args.get("items") or []
    if kind in ("radius", "diameter") and len(items) != 1:
        problems.append("%s takes one circle or arc" % kind)
    if kind == "angle" and len(items) not in (1, 2):
        problems.append("angle takes one line (to the sketch x axis) or two lines")
    if ("value" in args) == ("expression" in args):
        problems.append("give value (a number) or expression (a formula), one of them")
    name = args.get("name")
    if isinstance(name, str) and not DIMENSION_NAME.match(name):
        problems.append(
            "name must start with a letter and use only letters, digits, _ and dots between them "
            "(slot_width, slot.width)"
        )
    if "expression" in args and not str(args["expression"]).strip():
        problems.append("expression is empty: give a formula, or value")


define(
    "sketch_dimension",
    "Sketch dimension",
    "sketch",
    "SKETCH > CREATE > Sketch Dimension (D)",
    "Add a driving dimension to a sketch, like Fusion's Sketch Dimension: distance (between "
    "two points, a point and a line, or one line's length), distance_x / distance_y "
    "(horizontal / vertical), radius, diameter, angle (between two lines, or of one line to "
    "the x axis). value in mm or degrees, or expression: a formula with parameters "
    '("width / 2"). name names it for set_sketch_dimension; a name without a dot '
    '(slot_width) can be used in other formulas too, one with a dot (slot.width) cannot: '
    "drive both from a parameter (set_parameter). An arc's angle is how far it goes round. "
    "A dimension that over-constrains the sketch is refused with the constraints it conflicts with.",
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "kind": enum(DIMENSIONS),
            "items": array(_POINT_REF, "the curves / points measured", 1, 2),
            "value": number("mm (lengths) or degrees (angles)"),
            "expression": string("a formula instead of value, e.g. width / 2"),
            "name": string("a name, e.g. slot_width (formulas cannot use one with a dot)"),
        },
        ["sketch", "kind", "items"],
    ),
    extra=_extra_dimension,
    own_id=False,
    title_fn=lambda a: "AI: %s dimension" % str(a.get("kind", "")).replace("_", " ").capitalize(),
    examples=[
        example(
            {
                "sketch": "Sketch1",
                "kind": "diameter",
                "items": [{"curve": 4}],
                "value": 8,
                "name": "bore.diameter",
            },
            "circle 4 is 8 mm across",
        ),
        example(
            {
                "sketch": "Sketch1",
                "kind": "distance_x",
                "items": [{"curve": -1, "point": "start"}, {"curve": 4, "point": "center"}],
                "expression": "width / 2",
            },
            "the circle's centre at half the width",
        ),
    ],
)


def _extra_set_dimension(args, problems):
    if "set" in args:
        if any(k in args for k in ("constraint", "index", "value", "expression")):
            problems.append("give set (several dimensions) or one dimension, not both")
        rows = args["set"] if isinstance(args["set"], list) else []
        rows = [("set[%d]: " % i, row) for i, row in enumerate(rows) if isinstance(row, dict)]
    else:
        rows = [("", args)]
    for where, row in rows:
        if ("constraint" in row) == ("index" in row):
            problems.append(where + "give constraint (its name) or index, one of them")
        if ("value" in row) == ("expression" in row):
            problems.append(where + "give value (a number) or expression (a formula), one of them")


_ONE_DIMENSION = {
    "constraint": string("the dimension's name, e.g. base.width or d7"),
    "index": integer("the constraint's index (get_sketch)", minimum=0),
    "value": number("mm or degrees"),
    "expression": string("a formula, e.g. width * 2"),
}


define(
    "set_sketch_dimension",
    "Set sketch dimension",
    "sketch",
    "SKETCH > double-click a dimension (or MODIFY > Change Parameters, Model Parameters)",
    "Change a sketch dimension: by its name (rectangles made by create_sketch with a name "
    "have <name>.width, <name>.height, <name>.x, <name>.y; circles <name>.diameter, "
    "<name>.x, <name>.y; any dimension also by the name Change Parameters gives it, d7, "
    "get_sketch's parameter) or by its index (get_sketch). value in mm / degrees, or expression "
    "(a formula with parameters; an empty expression removes the formula). Everything built "
    "from the sketch updates; steps that break are named in the answer. set: several "
    "dimensions of the sketch at once, [{constraint or index, value or expression}, ...]: one "
    "call, one rebuild, one undo step.",
    schema(
        dict(
            _ONE_DIMENSION,
            sketch=kit.step_id("the sketch"),
            keep_through=boolean("holes and cuts that went through still do", default=False),
            set=array(obj(dict(_ONE_DIMENSION)), "several dimensions at once", 1),
        ),
        ["sketch"],
    ),
    ops=["edit"],
    extra=_extra_set_dimension,
    own_id=False,
    title_fn=lambda a: "AI: %s = %s"
    % (
        ("%d dimensions" % len(a["set"]), a.get("sketch", ""))
        if isinstance(a.get("set"), list)
        else (a.get("constraint", "dimension"), a.get("value", a.get("expression", "")))
    ),
    examples=[
        example(
            {"sketch": "Sketch1", "constraint": "base.width", "value": 60},
            "make the rectangle 60 mm wide",
        ),
        example(
            {
                "sketch": "Sketch1",
                "set": [
                    {"constraint": "base.width", "value": 60},
                    {"constraint": "base.height", "value": 35},
                ],
            },
            "both sizes in one rebuild",
        ),
    ],
)


def _extra_sketch_delete(args, problems):
    if not any(args.get(k) for k in ("curves", "constraints", "projected", "kept")):
        problems.append(
            "give curves, constraints, projected and / or kept (indexes and names from "
            "get_sketch)"
        )


_PROJECTED = array(
    integer(minimum=0),
    "projected (purple) curves by their index in get_sketch's projected list; the other "
    "curves of the same face stay projected",
    1,
)
_KEPT = array(
    string("a kept 3D curve as get_sketch's kept_curves names it, e.g. IncludedCurves.Edge2"),
    "3D curves that follow the model (Include 3D Geometry's, Project to Surface's, "
    "Isoparametric), one by one",
    1,
)

define(
    "sketch_delete",
    "Delete in sketch",
    "sketch",
    "SKETCH > select > Delete",
    "Delete curves and / or constraints of a sketch by their indexes (get_sketch). Deleting "
    "a curve deletes the constraints on it too. projected and kept delete projected curves "
    "and kept 3D curves one at a time, as Delete does in the window (the others stay linked). "
    "Indexes after the deleted ones move down: call get_sketch again before the next edit.",
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "curves": array(integer(minimum=0), "curve indexes", 1),
            "constraints": array(integer(minimum=0), "constraint indexes", 1),
            "projected": _PROJECTED,
            "kept": _KEPT,
        },
        ["sketch"],
    ),
    extra=_extra_sketch_delete,
    own_id=False,
    destructive=True,
    examples=[example({"sketch": "Sketch1", "curves": [3]}, "delete curve 3")],
)


def _extra_break_link(args, problems):
    if not args.get("projected") and not args.get("kept"):
        problems.append("give projected and / or kept (indexes and names from get_sketch)")


define(
    "sketch_break_link",
    "Break Link",
    "sketch",
    "SKETCH > select projected curves > right-click > Break Link",
    "Fusion's Break Link: projected (purple) curves become the sketch's own curves where they "
    "are (with the constraints on them; a curve that made no profile becomes a construction "
    "curve), kept 3D curves (Include 3D Geometry's, Project to Surface's, Isoparametric) "
    "the sketch's own 3D curves. They no longer follow the model; the others stay linked. "
    "Indexes move: call get_sketch again before the next edit.",
    schema(
        {"sketch": kit.step_id("the sketch"), "projected": _PROJECTED, "kept": _KEPT},
        ["sketch"],
    ),
    extra=_extra_break_link,
    own_id=False,
    examples=[
        example(
            {"sketch": "Sketch2", "projected": [0]},
            "the first projected curve becomes the sketch's own line",
        )
    ],
)


_XYZ = kit.lengths(3, "[x, y, z] in the sketch's coordinates: x, y on its plane, z off it")
CURVES_3D = ("line", "arc", "circle", "spline")
KINDS_3D = (
    "coincident", "midpoint", "fix", "parallel", "perpendicular", "collinear", "tangent",
    "equal", "concentric", "symmetric", "curvature",
)
SKETCH_3D_KEYS = ("curves", "fillets", "handles", "constraints", "dimensions", "values", "move",
                  "delete")


def _extra_in_space(args, problems):
    if not any(args.get(k) for k in SKETCH_3D_KEYS):
        problems.append("give at least one of %s" % ", ".join(SKETCH_3D_KEYS))
    for i, item in enumerate(args.get("curves") or []):
        found = [k for k in CURVES_3D if isinstance(item, dict) and k in item]
        if len(found) != 1:
            problems.append("curves[%d] must have exactly one of %s" % (i, ", ".join(CURVES_3D)))
            continue
        n = len(item[found[0]]) if isinstance(item[found[0]], list) else 0
        if found[0] in ("arc", "circle") and n != 3:
            problems.append("curves[%d].%s takes three points" % (i, found[0]))


define(
    "sketch_in_space",
    "3D Sketch",
    "sketch",
    "SKETCH PALETTE > 3D Sketch, then Line, 3-Point Arc, Spline, Fillet, the constraints and "
    "Sketch Dimension",
    "Draw and hold curves of a sketch that leave its plane: paths for sweep and pipe, rails for "
    "loft (a new sketch for them: create_curve_sketch with one point). Everything given is done in this order as one undo step: curves (a line is joined "
    "end to end through all its points), fillets (round the corner two lines make at a point), "
    "handles (a spline's tangent handle at a fit point), constraints, dimensions (value: mm, "
    "degrees, a parameter or a formula), values (change a dimension by its name), move "
    "(points; what is constrained follows), delete. Things are named as the answer and "
    "get_sketch (curves_3d) list them: p0 a point, l0 a line, a0 an arc, c0 its centre, h0 a "
    "handle, s0 a spline; also O the origin, X Y Z the sketch's axes, XY YZ ZX its planes, and "
    "{\"face\" / \"edge\": selector, \"of\": body} of the model. New things get the next numbers. A dimension of "
    "two points is their distance (along: one axis only), of a line its length, of a point and "
    "a line, plane or face the distance, of two lines or a line and a plane the angle, of an "
    "arc its radius. What cannot be met is refused, naming what is in the way. Use the "
    "result as a path with the sketch's id, or {\"sketch\": id, \"at\": [x, y, z]}.",
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "curves": array(
                obj(
                    {
                        "line": array(_XYZ, "the points, joined end to end", 2),
                        "arc": array(_XYZ, "start, a point on it, end", 3, 3),
                        "circle": array(_XYZ, "three points on it", 3, 3),
                        "spline": array(_XYZ, "the points it goes through", 2),
                        "closed": boolean("spline: it closes on itself", default=False),
                    }
                ),
                "curves to draw",
            ),
            "fillets": array(
                obj(
                    {"at": _XYZ, "radius": {"type": ["number", "string"], "description": "mm"}},
                    ["at", "radius"],
                ),
                "corners to round",
            ),
            "handles": array(
                obj({"point": string("the fit point, p3"), "end": _XYZ}, ["point"]),
                "tangent handles; end: where the handle ends (its direction and length)",
            ),
            "constraints": array(
                obj(
                    {
                        "kind": enum(KINDS_3D),
                        "items": array({"type": ["string", "object"]}, "what it is on", 1, 3),
                    },
                    ["kind", "items"],
                ),
                "parallel / perpendicular also take a plane or flat face; coincident a face; "
                "symmetric: the two things, then the line or plane between them; curvature: a "
                "spline and the line, arc or spline it joins",
            ),
            "dimensions": array(
                obj(
                    {
                        "items": array({"type": ["string", "object"]}, "what is measured", 1, 2),
                        "value": {
                            "type": ["number", "string"],
                            "description": "default: the size it has",
                        },
                        "along": enum(["X", "Y", "Z"], "two points: measured along this axis"),
                    },
                    ["items"],
                )
            ),
            "values": kit.free_object("{dimension name: new value}, for example {\"Length1\": 30}"),
            "move": array(obj({"point": string(), "to": _XYZ}, ["point", "to"]), "points to move"),
            "delete": array(
                {"type": ["string", "integer"]},
                "curves (l0, a0, s0), handles (h0) or constraints by their index",
            ),
        },
        ["sketch"],
    ),
    extra=_extra_in_space,
    own_id=False,
    examples=[
        example(
            {
                "sketch": "Sketch1",
                "curves": [{"line": [[0, 0, 0], [0, 0, 30], [20, 0, 30]]}],
                "constraints": [
                    {"kind": "parallel", "items": ["l0", "Z"]},
                    {"kind": "parallel", "items": ["l1", "X"]},
                ],
                "dimensions": [{"items": ["l0"]}, {"items": ["l1"], "value": 25}],
            },
            "a pipe path: 30 up, 25 across, held by its two lengths",
        )
    ],
)


def _extra_polygon(args, problems):
    center, point = args.get("center"), args.get("point")
    if kit.are_numbers(center, 2) and kit.are_numbers(point, 2) and not kit.apart(center, point):
        problems.append("center and point are the same place: the polygon would have no size")
    if isinstance(args.get("name"), str):
        if not kit.NAME.match(args["name"]):
            problems.append("name may only use letters, digits and _")
        if "diameter" not in args:
            problems.append("name names the diameter's dimension: give diameter too")


define(
    "sketch_polygon",
    "Polygon",
    "sketch",
    "SKETCH > CREATE > Polygon > Circumscribed / Inscribed Polygon",
    "Add a regular polygon to a sketch, Fusion's way: center and point, where point is the "
    "middle of an edge (circumscribed, default) or a corner (inscribed). diameter dimensions "
    "it (across flats when circumscribed, across corners when inscribed), named "
    "<name>.diameter. " + UNITS,
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "center": point2(),
            "point": point2("the middle of an edge (circumscribed) or a corner (inscribed)"),
            "sides": integer("number of sides", minimum=3, maximum=kit.MOST_SIDES),
            "circumscribed": boolean("point is the middle of an edge", default=True),
            "diameter": positive("across flats / corners, mm"),
            "name": string("names its dimension <name>.diameter"),
        },
        ["sketch", "center", "point", "sides"],
    ),
    op="sketch_polygon",
    extra=_extra_polygon,
    own_id=False,
    title_fn=lambda a: "AI: Polygon",
    examples=[
        example(
            {
                "sketch": "Sketch1",
                "center": [0, 0],
                "point": [5, 0],
                "sides": 6,
                "diameter": 10,
                "name": "nut",
            },
            "a hexagon 10 mm across flats",
        )
    ],
)
define(
    "sketch_trim",
    "Trim",
    "sketch",
    "SKETCH > MODIFY > Trim (T)",
    "Trim sketch curves, as clicking Trim at each point in turn: the curve nearest the point "
    "loses the piece between its neighbouring intersections. Points are [x, y] in the sketch's "
    "coordinates, on the piece to remove. A curve lying along it (a twin on the same edge) "
    "loses the piece too; a new end is tied to the curve crossing there only when that adds "
    "no redundant constraint, and a trim that would leave a redundant or conflicting "
    "constraint is refused. The answer says what each curve is now (indexes can move: "
    "get_sketch again).",
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "points": array(point2(), "one Trim click each", 1),
        },
        ["sketch", "points"],
    ),
    op="sketch_trim",
    own_id=False,
    title_fn=lambda a: "AI: Trim",
    examples=[
        example(
            {"sketch": "Sketch1", "points": [[20, 0]]}, "remove the piece of curve through (20, 0)"
        )
    ],
)


def _extra_text(args, problems):
    # (characters that show nothing count as empty too: a zero-width space)
    if not any(unicodedata.category(c)[0] not in "ZC" for c in str(args.get("text", ""))):
        problems.append("text must not be empty (it has no letter that shows)")


define(
    "sketch_text",
    "Text",
    "sketch",
    "SKETCH > CREATE > Text",
    "Write text in a sketch (Fusion's sketch Text): its letters become areas you can "
    "extrude (profile: the text's id) or emboss. corner is the frame's bottom-left corner "
    "in sketch coordinates, height the font's size (mm: capitals are about 0.7 of it); font a font family installed on the "
    "computer (default: Fission 180's), bold, italic, angle (degrees), h_align left | center | "
    "right, v_align top | middle | bottom, width / frame_height: the text frame (0: fits the "
    "text), spacing (extra letter spacing in percent). path writes along a curve of the "
    "sketch (Fusion's Text on Path): curve get_sketch's index, side above | below, h_align "
    "where along it; corner and the frame are not used then. The answer says where the letters "
    "lie. A sketch with only text in it can be the profile itself.",
    schema(
        {
            "sketch": kit.step_id("the sketch to write in"),
            "text": string("the text"),
            "height": positive("the font's size (mm); capitals are about 0.7 of it", default=5),
            "corner": point2("the frame's bottom-left corner [x, y]"),
            "font": string("a font family"),
            "bold": boolean(default=False),
            "italic": boolean(default=False),
            "angle": number("degrees", default=0),
            "h_align": enum(["left", "center", "right"], default="left"),
            "v_align": enum(["top", "middle", "bottom"], default="top"),
            "width": number("frame width (mm, 0: fits the text)", minimum=0),
            "frame_height": number("frame height (mm, 0: fits the text)", minimum=0),
            "spacing": number("extra letter spacing (percent)"),
            "path": {
                "type": "object",
                "description": "write along a curve: {curve: its index, side: above | below}",
                "properties": {
                    "curve": {"type": "integer", "minimum": 0},
                    "side": enum(["above", "below"], default="above"),
                },
                "required": ["curve"],
                "additionalProperties": False,
            },
        },
        ["sketch", "text"],
    ),
    extra=_extra_text,
    id_base="Text",
    title_fn=lambda a: "AI: Text %r" % a.get("text", ""),
    examples=[
        example(
            {"sketch": "Sketch2", "text": "Fission180", "height": 6, "corner": [2, 18]},
            "a 6 mm high text; extrude it with profile = the text's id",
        )
    ],
)


# -- wave 8 (ai-design): the rest of the SKETCH tab ------------------------------------------------
DRAW_POINTS = {  # kind -> (fewest points, most points, what they are)
    "midpoint_line": (2, 2, "[middle, end]"),
    "rectangle_3point": (3, 3, "[corner, corner, a point on the far side]"),
    "circle_2point": (2, 2, "[a, b]: the ends of a diameter"),
    "circle_3point": (3, 3, "three points on it"),
    "circle_2tangent": (1, 1, "[a point on the side it goes] with lines (2)"),
    "circle_3tangent": (1, 1, "[a point near the circle wanted] with lines (3)"),
    "arc_3point": (3, 3, "[start, a point on it, end]"),
    "tangent_arc": (1, 1, "[its end] with from (the curve end it leaves)"),
    "edge_polygon": (3, 3, "[edge start, edge end, a point on its side] with sides"),
    "slot_center_to_center": (2, 2, "[centre, centre] with width"),
    "slot_overall": (2, 2, "[end, end] with width"),
    "slot_center_point": (2, 2, "[middle, an end centre] with width"),
    "arc_slot": (3, 3, "[end centre, a point on the centre arc, end centre] with width"),
    "arc_slot_center_point": (3, 3, "[arc centre, start end centre, end direction] with width"),
    "conic": (3, 3, "[start, end, apex] with rho"),
    "ellipse": (3, 3, "[centre, major axis end, minor axis end]"),
    "control_point_spline": (3, 64, "the control points"),
    "fit_point_spline": (2, 64, "the points it passes through"),
}
DRAW_KINDS = tuple(DRAW_POINTS)
DRAW_TITLES = {  # the SKETCH tab's names (the undo / timeline titles)
    "midpoint_line": "Midpoint Line",
    "rectangle_3point": "3-Point Rectangle",
    "circle_2point": "2-Point Circle",
    "circle_3point": "3-Point Circle",
    "circle_2tangent": "2-Tangent Circle",
    "circle_3tangent": "3-Tangent Circle",
    "arc_3point": "3-Point Arc",
    "tangent_arc": "Tangent Arc",
    "edge_polygon": "Edge Polygon",
    "slot_center_to_center": "Center to Center Slot",
    "slot_overall": "Overall Slot",
    "slot_center_point": "Center Point Slot",
    "arc_slot": "Three Point Arc Slot",
    "arc_slot_center_point": "Center Point Arc Slot",
    "conic": "Conic Curve",
    "ellipse": "Ellipse",
    "control_point_spline": "Control Point Spline",
    "fit_point_spline": "Fit Point Spline",
}


DRAW_USES = {  # kind -> what it takes beside points (anything else did nothing, unsaid)
    "midpoint_line": ("length", "angle"),
    "rectangle_3point": ("length", "angle", "width"),
    "circle_2point": ("diameter",),
    "circle_2tangent": ("lines", "radius"),
    "circle_3tangent": ("lines",),
    "arc_3point": ("radius",),
    "tangent_arc": ("from", "radius"),
    "edge_polygon": ("sides", "length", "angle"),
    "slot_center_to_center": ("width", "length", "angle"),
    "slot_overall": ("width", "length", "angle"),
    "slot_center_point": ("width", "length", "angle"),
    "arc_slot": ("width",),
    "arc_slot_center_point": ("width",),
    "conic": ("rho",),
}


def _extra_draw(args, problems):
    kind = args.get("kind")
    if kind not in DRAW_POINTS:
        return
    low, high, words = DRAW_POINTS[kind]
    count = len(args.get("points") or [])
    if not low <= count <= high:
        want = str(low) if low == high else "%d to %d" % (low, high)
        problems.append("%s takes %s points: %s" % (kind, want, words))
    lines = args.get("lines")
    if kind in ("circle_2tangent", "circle_3tangent"):
        need = 2 if kind == "circle_2tangent" else 3
        if not isinstance(lines, list) or len(lines) != need:
            problems.append("%s needs lines: %d line indexes (get_sketch)" % (kind, need))
    elif lines is not None:
        problems.append("lines is for circle_2tangent / circle_3tangent")
    if kind == "tangent_arc" and "from" not in args:
        problems.append('tangent_arc needs from: {"curve": index, "point": "start" | "end"}')
    if kind == "edge_polygon" and "sides" not in args:
        problems.append("edge_polygon needs sides")
    if (kind.startswith("slot_") or kind.startswith("arc_slot")) and "width" not in args:
        problems.append("%s needs width (mm)" % kind)
    kit.unused(
        args, ("points",) + DRAW_USES.get(kind, ()), kind, problems, defaults={"construction": False},
        common=("sketch", "kind", "name", "construction", "lines"),
    )
    for key in ("length", "width", "diameter", "radius"):
        if kit.is_type(args.get(key), "number") and 0 < args[key] <= kit.TINY:
            problems.append("%s is too small to be a size (mm)" % key)
    if isinstance(lines, list) and len(set(map(str, lines))) != len(lines):
        problems.append("lines must be different lines")
    if not low <= count <= high:
        return
    _check_draw_points(kind, args["points"], args, problems)


def _check_draw_points(kind, points, args, problems):
    """Clicks that make no shape (they reached the AI as "Both points are equal", "cannot
    unpack non-iterable NoneType object"; a flat conic and a spline in one spot were drawn)."""
    if not kit.are_points(points):
        return
    words = DRAW_POINTS[kind][2]
    if kind in ("midpoint_line", "circle_2point", "edge_polygon") or kind.startswith("slot_") or (
        kind == "rectangle_3point"
    ):
        if not kit.apart(points[0], points[1]):
            problems.append("%s: the first two points are the same place (%s)" % (kind, words))
            return
    if kind == "rectangle_3point" and "width" not in args and kit.in_line(points):
        problems.append(
            "rectangle_3point: the third point lies on the line through the first two, so the "
            "rectangle has no width: put it to one side, or give width"
        )
    if kind == "conic":
        if not kit.apart(points[0], points[1]):
            problems.append("conic: start and end are the same place (%s)" % words)
        elif kit.in_line(points):
            problems.append(
                "conic: the apex lies on the line from start to end, so the curve would be flat: "
                "put it to one side"
            )
    if kind == "fit_point_spline":
        kit.check_repeats(points, "points", problems)
    if kind == "control_point_spline" and not any(kit.apart(points[0], p) for p in points[1:]):
        problems.append("control_point_spline: the points are all the same place")


define(
    "sketch_draw",
    "Sketch tools",
    "sketch",
    "SKETCH > CREATE (Midpoint Line, 3-Point Rectangle, 2-Point / 3-Point / 2-Tangent / "
    "3-Tangent Circle, 3-Point / Tangent Arc, Edge Polygon, Slots, Ellipse, Conic Curve, "
    "Control / Fit Point Spline)",
    "The SKETCH tab's drawing tools beyond add_to_sketch's plain shapes, with the tools' own "
    "code and constraints (a slot stays a slot). points: the clicks in order, [x, y] in the "
    "sketch: midpoint_line [middle, end]; rectangle_3point [corner, corner, far side]; "
    "circle_2point [a, b]; circle_3point 3 points; circle_2tangent / circle_3tangent: lines "
    "(indexes) + [a point near it]; arc_3point [start, on it, end]; tangent_arc: from "
    "{curve, point} + [end]; edge_polygon [p1, p2, side] + sides; slot_* [first, second] + "
    "width; arc_slot [end, on the centre arc, end] / arc_slot_center_point [centre, start, end "
    "direction] + width; conic [start, end, apex] + rho "
    "(0..1; 0.5 a parabola); ellipse [centre, major end, minor end]; control_point_spline / "
    "fit_point_spline: the points (a fit point spline whose last point is its first is closed, "
    "smooth all round). length, angle (degrees), width, diameter, radius become "
    "dimensions, as typed in the tool. Answers the new curve indexes. A Midpoint Line, "
    "3-Point Rectangle or Edge Polygon side along a line already there gives up the stretch "
    "they share, as in add_to_sketch.",
    schema(
        {
            "sketch": kit.step_id("the sketch to draw in"),
            "kind": enum(DRAW_KINDS),
            "points": array(point2(), "the clicks, in order", 1),
            "lines": array(
                integer(minimum=-2), "tangent circles: line indexes (-1 / -2: axes)", 2, 3
            ),
            "from": obj(
                {
                    "curve": integer("the line or arc it leaves", minimum=0),
                    "point": enum(["start", "end"]),
                },
                ["curve", "point"],
                "tangent_arc: the end it starts from",
            ),
            "sides": integer("edge_polygon: sides", minimum=3, maximum=64),
            "length": positive("the line's / first side's / slot's length: a dimension (mm)"),
            "angle": number("its angle to the sketch x axis: a dimension (degrees)"),
            "width": positive("rectangle / slot width (mm)"),
            "diameter": positive("circle_2point: a diameter dimension (mm)"),
            "radius": positive("tangent circle / arc: a radius dimension (mm)"),
            "rho": number("conic: 0.01 .. 0.99 (0.5 a parabola)", minimum=0.01, maximum=0.99),
            "construction": boolean("construction geometry (dashed)", default=False),
        },
        ["sketch", "kind", "points"],
    ),
    extra=_extra_draw,
    own_id=False,
    title_fn=lambda a: "AI: %s" % DRAW_TITLES.get(a.get("kind"), "Sketch"),
    examples=[
        example(
            {
                "sketch": "Sketch1",
                "kind": "conic",
                "points": [[0, 0], [40, 0], [20, 30]],
                "rho": 0.4,
            },
            "a conic curve from (0, 0) to (40, 0) pulled towards (20, 30)",
        ),
        example(
            {
                "sketch": "Sketch1",
                "kind": "slot_center_to_center",
                "points": [[0, 0], [30, 0]],
                "width": 8,
            },
            "an 8 mm wide slot with its end centres 30 mm apart",
        ),
    ],
)

MODIFY_KINDS = ("fillet", "chamfer", "extend", "break", "offset", "toggle_construction")
KIND_TITLES = {  # the SKETCH tab's names of sketch_modify / sketch_pattern / sketch_project
    "fillet": "Sketch Fillet",
    "chamfer": "Sketch Chamfer",
    "extend": "Extend",
    "break": "Break",
    "offset": "Sketch Offset",
    "toggle_construction": "Toggle Construction",
    "mirror": "Sketch Mirror",
    "rectangular": "Sketch Rectangular Pattern",
    "circular": "Sketch Circular Pattern",
    "move_copy": "Sketch Move/Copy",
    "project": "Project",
    "include_3d": "Include 3D Geometry",
    "intersect": "Intersect",
    "project_to_surface": "Project to Surface",
    "spun_profile": "Spun Profile",
    "isoparametric": "Isoparametric Curve",
    "intersection_curve": "Intersection Curve",
}


def _kind_title(a):
    return "AI: %s" % KIND_TITLES.get(a.get("kind"), "Sketch")


MODIFY_USES = {
    "fillet": ("points", "radius"),
    "chamfer": ("points", "distance", "distance2", "angle"),
    "extend": ("points",),
    "break": ("points",),
    "offset": ("curves", "distance", "both_sides"),
    "toggle_construction": ("curves",),
}


def _extra_modify(args, problems):
    kind = args.get("kind")
    if kind in MODIFY_USES:
        kit.unused(args, MODIFY_USES[kind], kind, problems, defaults={"both_sides": False})
    if kind in ("fillet", "chamfer", "extend", "break") and not args.get("points"):
        problems.append("%s needs points" % kind)
    if kind in ("offset", "toggle_construction") and not args.get("curves"):
        problems.append("%s needs curves (indexes)" % kind)
    if kind == "fillet" and "radius" not in args:
        problems.append("fillet needs radius (mm)")
    if kind in ("chamfer", "offset") and "distance" not in args:
        problems.append("%s needs distance (mm)" % kind)
    if kind == "chamfer" and "distance2" in args and "angle" in args:
        problems.append("chamfer takes distance2 or angle, not both")


define(
    "sketch_modify",
    "Sketch modify",
    "sketch",
    "SKETCH > MODIFY (Fillet, Chamfer, Offset, Extend, Break) and FINISH SKETCH > Toggle "
    "Construction (X)",
    "The SKETCH tab's MODIFY tools by their own code: fillet / chamfer: points at corners "
    "(where two curves meet), radius (fillet) or distance (chamfer; distance2 or angle "
    "(degrees) for unequal sides), each a dimension; extend: points on curves near the end "
    "to grow until it meets another curve; break: points on the pieces to split at their "
    "nearest crossings (trim removes a piece: sketch_trim); offset: curves (a chain of "
    "indexes), distance (mm; + outside a closed chain, whichever way it was drawn; on an "
    "open chain + is on the right going along the first picked curve from its start to its "
    "end; - the other side), both_sides; the answer names the offset's dimension (its index "
    "and its name, d7); its value stays above 0: for the other side, offset again with the "
    "other sign; toggle_construction: curves become construction (or back). Indexes after "
    "the change can move: get_sketch again.",
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "kind": enum(MODIFY_KINDS),
            "points": array(point2(), "fillet / chamfer: corners; extend / break: on curves", 1),
            "curves": array(integer(minimum=0), "offset / toggle_construction: curve indexes", 1),
            "radius": positive("fillet (mm)"),
            "distance": number("chamfer setback (mm, above 0); offset (mm, signed)"),
            "distance2": positive("chamfer: the second setback (mm)"),
            "angle": number(
                "chamfer: the angle from the first line (degrees)", above=0, maximum=179
            ),
            "both_sides": boolean("offset: on both sides", default=False),
        },
        ["sketch", "kind"],
    ),
    extra=_extra_modify,
    own_id=False,
    title_fn=_kind_title,
    examples=[
        example(
            {"sketch": "Sketch1", "kind": "fillet", "points": [[0, 0]], "radius": 3},
            "round the corner at the origin with 3 mm",
        ),
        example(
            {"sketch": "Sketch1", "kind": "break", "points": [[10, 0]]},
            "split the curve through (10, 0) where it crosses the others",
        ),
    ],
)

PATTERN_KINDS = ("mirror", "rectangular", "circular", "move_copy")


PATTERN_USES = {
    "mirror": ("curves", "line"),
    "rectangular": ("curves", "quantity", "distance", "direction", "quantity2", "distance2",
                    "direction2", "distribution"),
    "circular": ("curves", "center", "quantity", "angle", "circular_type"),
    "move_copy": ("curves", "dx", "dy", "rotate", "about", "copy"),
}
PATTERN_DEFAULTS = {
    "quantity2": 1, "distance2": 20, "distribution": "extent", "angle": 360,
    "circular_type": "full", "dx": 0, "dy": 0, "rotate": 0, "copy": False,
}


def _extra_pattern(args, problems):
    kind = args.get("kind")
    if kind in PATTERN_USES:
        kit.unused(args, PATTERN_USES[kind], kind, problems, defaults=PATTERN_DEFAULTS)
    if kind == "circular" and args.get("circular_type", "full") == "full":
        if kit.is_type(args.get("angle"), "number") and args["angle"] != 360:
            problems.append(
                "angle needs circular_type angle (from the original on) or symmetric (to both "
                "sides): full goes all the way round"
            )
    if kind == "rectangular" and args.get("quantity2", 1) == 1:
        for key in ("distance2", "direction2"):
            if key in args and args[key] != PATTERN_DEFAULTS.get(key, -2):
                problems.append("%s needs quantity2 of 2 or more" % key)
    if kind == "move_copy" and all(
        kit.is_type(args.get(k, 0), "number") for k in ("dx", "dy", "rotate")
    ):
        if not args.get("dx") and not args.get("dy") and args.get("rotate", 0) % 360 == 0:
            problems.append(
                "give dx, dy (mm) or rotate (degrees): %s"
                % ("the copy would lie on the original" if args.get("copy") else
                   "nothing would move")
            )
    if kind == "mirror" and "line" not in args:
        problems.append("mirror needs line (an index; -1 the x axis, -2 the y axis)")
    if kind == "circular" and "center" not in args:
        problems.append("circular needs center: a point of the sketch {curve, point}")
    if kind in ("rectangular", "circular") and "quantity" not in args:
        problems.append("%s needs quantity" % kind)
    if kind == "rectangular" and "distance" not in args:
        problems.append("rectangular needs distance (mm)")


_CENTER = obj(
    {
        "curve": integer("its curve (index; -1 with point start: the origin)", minimum=-2),
        "point": enum(["start", "end", "center"]),
    },
    ["curve", "point"],
    "a point of the sketch",
)
define(
    "sketch_pattern",
    "Sketch mirror / pattern / move",
    "sketch",
    "SKETCH > CREATE > Mirror / Circular Pattern / Rectangular Pattern, MODIFY > Move/Copy",
    "Repeat sketch curves with the SKETCH tab's own code; the copies stay tied to the "
    "originals (change one, they follow). curves: the indexes to repeat. mirror: line (index; "
    "-1 x axis, -2 y axis); a curve whose mirror image is in the sketch already gets no copy: "
    "it is tied symmetric to that curve, and the answer says so. rectangular: quantity, "
    "distance (mm) along direction (a line index, default -1), quantity2, distance2 along "
    "direction2 (default -2), distribution extent (distance is the whole span) | spacing "
    "(between copies). circular: center "
    "{curve, point}, quantity, angle (degrees, default 360), circular_type full | angle | "
    "symmetric. move_copy: dx, dy (mm), rotate (degrees about about [x, y]), copy (keep the "
    "originals). Answers the new curve indexes.",
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "kind": enum(PATTERN_KINDS),
            "curves": array(integer(minimum=0), "the curves", 1),
            "line": integer("mirror: the mirror line", minimum=-2),
            "quantity": integer("how many in all (with the originals)", minimum=1, maximum=500),
            "distance": number("mm"),
            "direction": integer("rectangular: a line index (-1 x axis)", minimum=-2),
            "quantity2": integer("rectangular: across", minimum=1, maximum=500, default=1),
            "distance2": number("mm", default=20),
            "direction2": integer("a line index (-2 y axis)", minimum=-2),
            "distribution": enum(["extent", "spacing"], default="extent"),
            "center": _CENTER,
            "angle": number("circular: degrees", default=360),
            "circular_type": enum(["full", "angle", "symmetric"], default="full"),
            "dx": number("move_copy: mm", default=0),
            "dy": number("move_copy: mm", default=0),
            "rotate": number("move_copy: degrees", default=0),
            "about": point2("move_copy: the point it turns about"),
            "copy": boolean("move_copy: keep the originals", default=False),
        },
        ["sketch", "kind", "curves"],
    ),
    extra=_extra_pattern,
    own_id=False,
    title_fn=_kind_title,
    examples=[
        example(
            {"sketch": "Sketch1", "kind": "mirror", "curves": [0, 1], "line": -2},
            "mirror curves 0 and 1 about the sketch's y axis",
        ),
        example(
            {
                "sketch": "Sketch1",
                "kind": "circular",
                "curves": [4],
                "center": {"curve": -1, "point": "start"},
                "quantity": 6,
            },
            "six of circle 4 round the origin",
        ),
    ],
)

PROJECT_KINDS = (
    "project",
    "include_3d",
    "intersect",
    "project_to_surface",
    "isoparametric",
    "intersection_curve",
    "spun_profile",
)


PROJECT_USES = {
    "project": ("edges", "faces", "body", "of", "linked"),
    "include_3d": ("edges", "faces", "body", "of", "work"),
    "intersect": ("faces", "edges", "body", "of"),
    "project_to_surface": ("faces", "curves", "of", "along"),
    "isoparametric": ("faces", "of", "direction", "fraction", "count"),
    "spun_profile": ("of", "axis", "tolerance", "flip"),
    "intersection_curve": (
        "curves",
        "from_sketch",
        "with_sketch",
        "with_curves",
        "faces",
        "of",
    ),
}


def _extra_project(args, problems):
    kind = args.get("kind")
    if kind in PROJECT_USES:
        kit.unused(
            args, PROJECT_USES[kind], kind, problems,
            common=("sketch", "kind", "name", "work"),
            defaults={"body": False, "linked": True, "along": "closest", "direction": "U", "flip": False},
        )
    if kind == "isoparametric" and "count" in args and "fraction" in args:
        problems.append("give fraction (one curve) or count (curves spread evenly), not both")
    args = {k: v for k, v in args.items() if not (k == "body" and v is False)}
    if kind == "project" and not ({"edges", "faces", "body"} & set(args)):
        problems.append("project needs edges, faces or body")
    if kind == "include_3d" and not ({"edges", "faces", "body", "work"} & set(args)):
        problems.append("include_3d needs edges, faces, body or work")
    if "work" in args and kind != "include_3d":
        problems.append("work (construction points and axes) is for include_3d")
    if kind == "intersect" and not ({"faces", "edges", "body"} & set(args)):
        problems.append("intersect needs faces, edges or body")
    if kind == "project_to_surface" and not ("faces" in args and "curves" in args):
        problems.append("project_to_surface needs faces (to land on) and curves (indexes)")
    if kind == "spun_profile" and not ("of" in args and "axis" in args):
        problems.append("spun_profile needs of (the body that is spun) and axis")
    if kind == "isoparametric" and "faces" not in args:
        problems.append("isoparametric needs faces (one face)")
    if kind == "intersection_curve":
        if "curves" not in args:
            problems.append("intersection_curve needs curves (indexes, of from_sketch)")
        if ("with_curves" in args) != ("with_sketch" in args):
            problems.append("with_curves (indexes) and with_sketch go together")
        if not ({"with_curves", "faces"} & set(args)):
            problems.append("intersection_curve needs with_sketch and with_curves, or faces")


define(
    "sketch_project",
    "Project / Include",
    "sketch",
    "SKETCH > CREATE > Project / Include (Project, Intersect, Include 3D Geometry, Project to "
    "Surface, Isoparametric Curve, Intersection Curve, Spun Profile)",
    "Bring model geometry into a sketch; it follows the model. project: edges / faces (their "
    "outline) / body (every edge) of body of (default: the sketch's body; another body or "
    "component works too) flattened onto the sketch (purple, they make profiles); "
    "include_3d: the same as reference curves (no profiles) kept where they are in space "
    "(what leaves the sketch plane goes into the sketch's Included Curves, 3D curves that "
    "follow the model; 3D Sketch lines snap to their points), also construction points and "
    "axes (work: their ids); a sketch edited from the timeline takes its own body as it is "
    "at the sketch (later steps do not exist there yet); intersect: where the sketch "
    "plane cuts faces / edges / body; project_to_surface: the sketch's curves (indexes) "
    "landed on faces as 3D curves (along closest | normal); isoparametric: U or V curves "
    "of one face (direction, fraction 0..1 or count spread evenly); intersection_curve: the "
    "3D curve where curves of one sketch (curves, of from_sketch, default this one) meet curves of "
    "another sketch at an angle to it (with_sketch, with_curves) or faces, each stretched along its "
    "sketch's normal: a side view and a top view give the path for sweep or pipe; spun_profile: "
    "the outline body of sweeps when spun about axis, as closed purple curves. Answers what came in.",
    schema(
        {
            "sketch": kit.step_id("the sketch"),
            "kind": enum(PROJECT_KINDS),
            "of": kit.step_id("the body the selectors look at (default: the sketch's body)"),
            "edges": kit.selector("model edges", "edges"),
            "faces": kit.selector("model faces"),
            "body": boolean("every edge of the body", default=False),
            "work": kit.step_ids(
                "include_3d: ids of construction points or axes (the origin's too: X_Axis, "
                "Y_Axis, Z_Axis, Origin), included whole"
            ),
            "linked": boolean(
                "project: false copies the edges in as the sketch's own curves, exactly, that do "
                "not follow the model (Fusion's Projection Link off)",
                default=True,
            ),
            "curves": array(
                integer(minimum=0), "project_to_surface, intersection_curve: sketch curve indexes", 1
            ),
            "from_sketch": kit.step_id("intersection_curve: the sketch curves are in (default: sketch)"),
            "with_sketch": kit.step_id("intersection_curve: the other sketch"),
            "with_curves": array(
                integer(minimum=0), "intersection_curve: curve indexes of with_sketch", 1
            ),
            "axis": string(
                "spun_profile: H or V (the sketch's own horizontal or vertical axis), or the id of "
                "a construction or origin axis"
            ),
            "tolerance": number(
                "spun_profile: how far the outline may lie from the body, mm (default 0.01)",
                minimum=0.001,
                maximum=10,
            ),
            "flip": boolean("spun_profile: the other side of the axis", default=False),
            "along": enum(["closest", "normal"], "project_to_surface", default="closest"),
            "direction": enum(["U", "V"], "isoparametric", default="U"),
            "fraction": number("isoparametric: 0..1 across the face", minimum=0, maximum=1),
            "count": integer("isoparametric: curves spread evenly", minimum=1, maximum=50),
        },
        ["sketch", "kind"],
    ),
    extra=_extra_project,
    own_id=False,
    title_fn=_kind_title,
    examples=[
        example(
            {
                "sketch": "Sketch2",
                "kind": "project",
                "faces": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1},
            },
            "the top face's outline into Sketch2, to extrude from it",
        )
    ],
)
