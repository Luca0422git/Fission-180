# SPDX-License-Identifier: LGPL-2.1-or-later
"""The building blocks of the AI tool catalogue (fission180/ai/catalog): the shared help texts an
AI model reads (selectors, picks, sketch planes, curves), small helpers that write the JSON
Schemas of the tools' arguments, and the hand-written validator that checks arguments against
them and answers in plain sentences an AI can act on.

The schemas use a small subset of JSON Schema 2020-12 (type, properties, required,
additionalProperties false, enum, items, minItems, maxItems, minimum, maximum,
exclusiveMinimum, default, description), so every AI app and provider takes them (Gemini's
translator in providers/gemini.py knows exactly these) and nothing has to be installed.
Arguments that may take two shapes (an origin plane name or a face selector, a sketch id or
a curve pick) are typed ["string", "object"] and checked further by the tool's own rules.

Pure Python: no FreeCAD, no Qt (the MCP server an AI app starts imports it).
"""

import math
import re

UNITS = (
    "All lengths are in millimetres (mm) and all angles in degrees. A length may also be "
    "given as a text with its unit, as a person types it (\"1 1/2 in\", \"3/4 in\", "
    "\"38 mm\"); a text without a unit is in the design's units (get_design: design_units)."
)
UNITS_SHORT = 'mm and degrees; a length may be a text with its unit ("3/4 in").'
LENGTH_TEXT = (
    " A text with its unit is taken too (\"1 1/2 in\", \"3/4 in\", \"38 mm\"); without a "
    "unit it is in the design's units."
)
LENGTH_ONCE = (
    "A length also takes a text with its unit (\"1 1/2 in\", \"38 mm\"; no unit: the design's "
    "units) or a parameter's name or formula."
)
_MM_WORD = re.compile(r"\bmm\b")

EDGE_TYPES = ("line", "circle", "ellipse", "bspline")
FACE_TYPES = ("plane", "cylinder", "cone", "sphere", "torus", "bspline", "extrusion")
SELECTOR_KEYS = (
    "type",
    "normal",
    "parallel",
    "along",
    "radius",
    "on_faces",
    "not_on_faces",
    "at",
    "loop",
    "near",
    "all",
    "count",
    "any_of",
    "body",
)

# Matches Fission180Tests/golden/README.md "Selectors" and fission180/ai/ops/selectors.py.
SELECTOR_HELP = "\n".join(
    [
        "A selector picks edges or faces by their geometry, the way a person would click them"
        ' (never by names like "Edge7"). It is an object; every filter is optional, they '
        "combine with AND and apply in this order:",
        "  type: for edges line, circle, ellipse or bspline; for faces plane, cylinder, cone,"
        " sphere, torus, bspline or extrusion (the side of an extruded spline or ellipse).",
        "  normal: [x, y, z] (faces only) flat faces whose outward normal points this way.",
        "  parallel: [x, y, z] straight edges parallel to this direction (either sense).",
        "  along: [x, y, z] (faces only) faces running along this direction: the side walls of"
        " a part extruded that way (flat, round or free-form).",
        "  radius: a number (mm): circles, cylinders and spheres with this radius.",
        "  on_faces: a face selector (edges only): the edges that bound the faces it picks.",
        "  not_on_faces: a face selector (edges only): the edges that do NOT bound those faces.",
        '  at: {"axis": "x" | "y" | "z", "value": "max" | "min" | a number in mm}, or a list '
        "of them: keeps the elements whose centre lies at the extreme (or at that coordinate)"
        " along the axis, among those the filters above kept; a list applies each condition "
        "in turn.",
        '  loop: "outer" or "inner" (edges, with on_faces): only the outside outline of those '
        "faces, or only the edges round the openings in them (a box's inner rim).",
        "  near: [x, y, z]: the one nearest to this point, among those the filters above kept "
        "(with count: that many).",
        "  all: true: every edge or face (combine with nothing else except count).",
        "  count: a whole number: the pick must contain exactly this many, or the tool fails "
        "instead of changing the wrong geometry. Always give it.",
        "  any_of: [selector, ...]: the union of several selectors (each may have its own "
        "count).",
        "  body: the id of the body the selector was made for (query_geometry's refs carry "
        "it): a tool that works on another body (the active one) refuses it instead of "
        "changing that body; activate this body first.",
        'Examples: the 4 top edges of a box {"type": "line", "at": {"axis": "z", "value": '
        '"max"}, "count": 4}; the top face {"normal": [0, 0, 1], "count": 1}; one specific '
        'edge {"type": "line", "parallel": [0, 1, 0], "at": [{"axis": "x", "value": 5}, '
        '{"axis": "z", "value": 5}], "count": 1}.',
        "Selectors look at the current body as it is now; call get_design first to see its "
        "size.",
        "Degenerated edges (a point kept as an edge where a revolved curve meets its axis, a "
        "sphere's pole, a cone's tip; no length) are never picked, not even by all. An edge "
        "whose curve FreeCAD cannot name gets its type from points along it (straight: line).",
    ]
)

SKETCH_HELP = (
    "Sketch planes are the origin planes, as in Fusion: XY (Top: plus is +Z, sketch x/y are "
    "X/Y), XZ (Front: plus is +Y, away from someone looking at the front, sketch x/y are X/Z) "
    "and YZ (Right: plus is +X, sketch x/y are Y/Z). offset moves the sketch that way, and a "
    "positive extrude distance, box / cylinder / coil height, gear thickness, rib One Side or "
    "plane offset goes that way too (get_sketch's extrudes_toward tells). On XZ get_sketch's "
    "own_normal (-Y) is the normal the sketch is saved with: cuts and splits with a plane and "
    "a boss's sides use that one, as their dialogs do; holes drill into the part. Instead of a "
    "plane: face, a selector of exactly one flat face of the part; x/y are then the ones "
    "Fission 180 gives that face. Sketch on the face when the sketch must follow it (holes in "
    "a top face whose height may change); a plane with an offset gives plain coordinates and "
    "stays where it is."
)

GEOMETRY_HELP = (
    "Each geometry item is an object with exactly one of: rect [x0, y0, x1, y1] (two opposite "
    "corners), center_rect [cx, cy, width, height], circle [cx, cy, radius], polyline "
    "[[x, y], ...] (at least 3 corners, always closed), polygon {center: [x, y], radius, sides, "
    "rotation} (its corners on that radius; degrees), slot [x1, y1, x2, y2, width] (the two "
    "points are the middles of its round ends), line [x0, y0, x1, y1] (one open line: it makes "
    "no area). Optional name: dimensions <name>.width, .height, .x, .y (rectangles) or "
    "<name>.diameter, .x, .y (circles). Shapes inside each other make separate areas (a circle "
    "in a rectangle: a ring and a disc); extrude and revolve without regions use the outer "
    "areas, with the shapes inside them as holes. A number may be a parameter or formula as a "
    "text (center_rect [0, 0, \"box_l\", \"box_w\"]): the dimensions of rect, center_rect, "
    "circle and slot then follow it."
)

MORE_GEOMETRY_HELP = (
    "Also: ellipse [cx, cy, major, minor] (major radius along x, the larger), spline_loop "
    "[[x, y], ...] (a closed smooth curve through at least 3 points), segments [{line: [x0, y0, "
    "x1, y1]} | {arc: [cx, cy, r, a0, a1]} | {spline: [[x, y], ...], tangents: [[tx, ty], [tx, "
    "ty]]}, ...] (a closed chain of lines, arcs counter-clockwise from a0 to a1 degrees, and "
    "open splines; each piece starts where the one before ends)."
)

DIMENSIONS_HELP = (
    "Every shape comes fully locked (rect, circle, slot; outlines: polyline, segments, line, "
    "polygon, ellipse), as a Fusion user leaves a sketch: level, square, tangent, equal and "
    "symmetric (about the sketch's axes) where drawn so, with named dimensions the answer lists: "
    "<name>.width, .height, .w1, .h1 (walls and steps, the thinnest first), .r, .x, .y; change "
    "one with set_sketch_dimension. A circle in the middle of a slot's end or of another circle "
    "sits on it: one pair of dimensions places both. A corner's coordinate may be a "
    "parameter too ([\"box_l\", 0]): that corner then follows it."
)

DIMENSIONS_ARG = (
    "how outlines are dimensioned: sizes = lengths of their sides; origin = every corner from the "
    "sketch's axes (a profile to revolve: radii and heights); none = only joined, still loose "
    "(rect, circle and slot always have theirs)"
)

PICK_HELP = (
    'A pick is one of {"plane": "XY"|"XZ"|"YZ"}, {"axis": "X"|"Y"|"Z"}, {"origin": true}, '
    '{"face": face selector}, {"edge": edge selector}, {"vertex": [x, y, z]} (a corner of the '
    'part), {"construct": id} (a construction plane, axis or point made earlier) or {"sketch": '
    'id} with "curve": i (get_sketch\'s index) or "at": [x, y] (the corner, end or point there, '
    'else the curve through it), neither for its one curve. Face and '
    "edge selectors must pick exactly one element of the current body."
)

BODY_PICK_HELP = (
    'A body pick is "XY" | "XZ" | "YZ" (an origin plane), "X" | "Y" | "Z" (an origin axis), '
    '{"face": selector, "of": step id}, {"edge": selector, "of": step id}, {"vertex": '
    '{"at": ...}, "of": step id} (a corner: the vertex selector takes only "at" conditions) or '
    '{"body": step id} (a whole body). "of" names a step whose body the selector looks at; '
    "left out, the body you are working on."
)

CURVES_HELP = (
    'Curves (paths, rails, rib curves) are given as "<sketch id>" (every curve of that sketch), '
    '{"sketch": id, "at": [x, y]} (the curve through that sketch point and the curves joined '
    'smoothly to it, like Fusion\'s chain selection; "chain": false for that curve alone; "at" '
    'may also be a list of points; [x, y, z] picks one of the sketch\'s 3D curves, sketch_in_space) '
    'or {"edge": edge selector} (edges of the part as it is now).'
)

STEP_HELP = (
    "Steps, sketches, bodies and components are named by the ids the tools report and "
    "get_design / get_timeline list (for example 'Sketch1', 'Extrude2'). A body is named by "
    "any step in it (the step that made it, usually)."
)

EXPRESSION_HELP = (
    "A length, angle or count given as a parameter's name or a formula follows it (\"distance\": "
    "\"width / 2\"). "
    "Value fields can follow a parameter: expressions {field: formula} (for example "
    '{"distance": "width / 2"}) keeps the field driven by that formula.'
)

# -- schema helpers ---------------------------------------------------------------------------
_NUMBER = {"type": "number"}


def number(description="", default=None, minimum=None, maximum=None, above=None):
    out = {"type": "number"}
    if description:
        out["description"] = description
    if above is not None:
        out["exclusiveMinimum"] = above
    if minimum is not None:
        out["minimum"] = minimum
    if maximum is not None:
        out["maximum"] = maximum
    if default is not None:
        out["default"] = default
    return out


def positive(description="", default=None, maximum=None):
    return number(description, default=default, above=0, maximum=maximum)


def length(description="", default=None):
    """A length in mm, any sign."""
    return number((description + " (mm)").strip(), default=default)


def angle(description="", default=None, minimum=None, maximum=None):
    return number(
        (description + " (degrees)").strip(), default=default, minimum=minimum, maximum=maximum
    )


def integer(description="", default=None, minimum=None, maximum=None):
    out = {"type": "integer"}
    if description:
        out["description"] = description
    if minimum is not None:
        out["minimum"] = minimum
    if maximum is not None:
        out["maximum"] = maximum
    if default is not None:
        out["default"] = default
    return out


def boolean(description="", default=None):
    out = {"type": "boolean"}
    if description:
        out["description"] = description
    if default is not None:
        out["default"] = default
    return out


def string(description="", default=None):
    out = {"type": "string"}
    if description:
        out["description"] = description
    if default is not None:
        out["default"] = default
    return out


def enum(values, description="", default=None):
    out = {"type": "string", "enum": list(values)}
    if description:
        out["description"] = description
    if default is not None:
        out["default"] = default
    return out


def array(items, description="", min_items=None, max_items=None):
    out = {"type": "array", "items": items}
    if description:
        out["description"] = description
    if min_items is not None:
        out["minItems"] = min_items
    if max_items is not None:
        out["maxItems"] = max_items
    return out


def numbers(n, description=""):
    return array(dict(_NUMBER), description, n, n)


def lengths(n, description=""):
    """n lengths, each a number of mm or a text (a parameter's name: ai/formulas.py)."""
    return array({"type": ["number", "string"], "description": "mm"}, description, n, n)


def point2(description="[x, y] in sketch coordinates (mm)"):
    return numbers(2, description)


def point3(description="[x, y, z] in design coordinates (mm)"):
    return numbers(3, description)


def vector3(description="[x, y, z] direction"):
    return numbers(3, description)


def obj(properties, required=(), description=""):
    out = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        out["required"] = list(required)
    if description:
        out["description"] = description
    return out


def free_object(description):
    """An object whose keys the tool's own rules check (a pick, a set of options)."""
    return {"type": "object", "description": description}


def either(description):
    """A string or an object (an origin name, a sketch id, or a pick)."""
    return {"type": ["string", "object"], "description": description}


def step_id(description="id of an earlier step"):
    return string(description)


def step_ids(description="ids of earlier steps", min_items=1):
    return array(string(), description, min_items)


_MARKED = {}  # id(schema node) -> "faces" | "edges": the compact selectors, checked by walk


def selector(description, element="faces"):
    """A selector in the compact form the newer tools use: the rules are in the server's
    instructions and get_help("selectors"); validate() checks it with check_selector."""
    if element == "faces":
        words = "a face selector: filters type, normal, along, radius, at, all, count, any_of"
    else:
        words = (
            "an edge selector: filters type, parallel, radius, on_faces, not_on_faces, at, "
            "all, count, any_of"
        )
    node = {
        "type": "object",
        "description": "%s (%s; see get_help topic selectors). Give count." % (description, words),
    }
    _MARKED[id(node)] = element
    return node


def check_marked(schema_obj, value, path, problems):
    """Check every value whose schema is a compact selector (anywhere in the arguments)."""
    element = _MARKED.get(id(schema_obj))
    if element is not None:
        check_selector(value, path, element, problems)
        return
    if isinstance(value, dict):
        prefix = path + "." if path else ""
        for key, sub in schema_obj.get("properties", {}).items():
            if key in value:
                check_marked(sub, value[key], prefix + key, problems)
    elif isinstance(value, list) and isinstance(schema_obj.get("items"), dict):
        for i, item in enumerate(value):
            check_marked(schema_obj["items"], item, "%s[%d]" % (path, i), problems)


def _selector_properties():
    return {
        "type": {"type": "string", "enum": sorted(set(EDGE_TYPES + FACE_TYPES))},
        "normal": dict(numbers(3), description="[x, y, z] outward normal of flat faces"),
        "parallel": dict(numbers(3), description="[x, y, z] direction of straight edges"),
        "along": dict(
            numbers(3),
            description="[x, y, z]: faces running along it (the side walls of a part "
            "extruded that way)",
        ),
        "radius": positive("radius in mm"),
        "on_faces": {"type": "object", "description": "a face selector"},
        "not_on_faces": {"type": "object", "description": "a face selector"},
        "at": {
            "description": '{"axis": "x"|"y"|"z", "value": "max"|"min"|number} or a list ' "of them"
        },
        "loop": {"type": "string", "enum": ["outer", "inner"]},
        "near": dict(numbers(3), description="[x, y, z]: the nearest to this point"),
        "all": {"type": "boolean"},
        "count": {"type": "integer", "minimum": 1},
        "any_of": {"type": "array", "items": {"type": "object"}, "minItems": 1},
        "body": {"type": "string", "description": "the body the selector was made for"},
    }


# wave 8, ai-behaviour: the first sixteen tools carried the whole SELECTOR_HELP (2,000
# characters) in each of their seven selector arguments: 14,000 characters of every
# tools/list. The full rules are in the server's instructions and get_help topic selectors;
# each argument keeps its schema (every filter, typed) and this summary.
FULL_SELECTOR_SUMMARY = (
    "A selector picks faces or edges by their geometry, never by names like \"Edge7\": type, "
    "normal [x, y, z], parallel [x, y, z], along [x, y, z], radius, on_faces / not_on_faces "
    '(a face selector), at {"axis": "x"|"y"|"z", "value": "max"|"min"|mm} (or a list), '
    "loop outer | inner (with on_faces), near [x, y, z] (the nearest one), all, "
    "any_of [selectors], count (always give it: the tool refuses a different number). Example: "
    'the 4 top edges of a box {"type": "line", "at": {"axis": "z", "value": "max"}, "count": '
    '4}. The full rules: the server\'s instructions (Selectors) or get_help topic selectors.'
)

SELECTOR_SHORT = (
    "A selector: type, normal, parallel, along, radius, on_faces, not_on_faces, at, loop, near, "
    'all, any_of, and always count, e.g. {"type": "line", "at": {"axis": "z", "value": "max"}, '
    '"count": 4} (rules: get_help selectors).'
)


def full_selector(description):
    """A selector of the first 16 tools: its whole schema, and a summary of the rules (the
    full SELECTOR_HELP is in the instructions and get_help)."""
    return {
        "type": "object",
        "description": description + " " + FULL_SELECTOR_SUMMARY,
        "properties": _selector_properties(),
        "additionalProperties": False,
    }


PLANES = ("XY", "XZ", "YZ")
AXES = ("X", "Y", "Z")


def pick(description="what is picked"):
    return {
        "type": "object",
        "description": description + ". " + PICK_HELP,
        "properties": {
            "plane": {"type": "string", "enum": list(PLANES)},
            "axis": {"type": "string", "enum": list(AXES)},
            "origin": {"type": "boolean"},
            "face": {"type": "object"},
            "edge": {"type": "object"},
            "vertex": numbers(3),
            "construct": {"type": "string"},
            "sketch": {"type": "string"},
            "curve": {"type": "integer", "minimum": 0},
            "at": numbers(2),
        },
        "additionalProperties": False,
    }


def schema(properties, required=()):
    out = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        out["required"] = list(required)
    return out


# -- validation -------------------------------------------------------------------------------
_TYPE_WORDS = {
    "number": "a number",
    "integer": "a whole number",
    "string": "text",
    "boolean": "true or false",
    "object": "an object",
    "array": "a list",
    "null": "null",
}


def is_type(value, kind):
    if kind == "number":
        return (
            isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        )
    if kind == "integer":
        if isinstance(value, bool):
            return False
        return isinstance(value, int) or (isinstance(value, float) and value.is_integer())
    if kind == "string":
        return isinstance(value, str)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "object":
        return isinstance(value, dict)
    if kind == "array":
        return isinstance(value, list)
    if kind == "null":
        return value is None
    return True


def fmt(number_value):
    return "%g" % number_value


def check(schema_obj, value, path, problems):
    """Check value against the schema subset; add a plain sentence per problem."""
    name = path or "the arguments"
    kinds = schema_obj.get("type")
    if kinds is not None:
        kinds = kinds if isinstance(kinds, list) else [kinds]
        if not any(is_type(value, kind) for kind in kinds):
            words = " or ".join(_TYPE_WORDS.get(kind, kind) for kind in kinds)
            problems.append("%s must be %s" % (name, words))
            return
    if "enum" in schema_obj and value not in schema_obj["enum"]:
        problems.append(
            "%s must be one of: %s" % (name, ", ".join(str(v) for v in schema_obj["enum"]))
        )
        return
    if is_type(value, "number"):
        if "exclusiveMinimum" in schema_obj and value <= schema_obj["exclusiveMinimum"]:
            problems.append(
                "%s must be a number above %s" % (name, fmt(schema_obj["exclusiveMinimum"]))
            )
        if "minimum" in schema_obj and value < schema_obj["minimum"]:
            problems.append("%s must be at least %s" % (name, fmt(schema_obj["minimum"])))
        if "maximum" in schema_obj and value > schema_obj["maximum"]:
            problems.append("%s must be at most %s" % (name, fmt(schema_obj["maximum"])))
    if isinstance(value, list):
        low, high = schema_obj.get("minItems"), schema_obj.get("maxItems")
        if low is not None and low == high and len(value) != low:
            problems.append("%s must have exactly %d items" % (name, low))
        elif low is not None and len(value) < low:
            problems.append(
                "%s must have at least %d item%s" % (name, low, "" if low == 1 else "s")
            )
        elif high is not None and len(value) > high:
            problems.append("%s must have at most %d items" % (name, high))
        if "items" in schema_obj:
            for i, item in enumerate(value):
                check(schema_obj["items"], item, "%s[%d]" % (path, i), problems)
    if isinstance(value, dict):
        props = schema_obj.get("properties", {})
        prefix = path + "." if path else ""
        for key in schema_obj.get("required", []):
            if key not in value:
                problems.append("%s%s is missing" % (prefix, key))
        for key, item in value.items():
            if key in props:
                check(props[key], item, prefix + key, problems)
            elif schema_obj.get("additionalProperties") is False:
                where = (" in %s" % path) if path else ""
                meant = close_name(key, props, value) or _only_missing(schema_obj, value)
                problems.append("%s is not a known argument%s%s" % (key, where, meant))


def _only_missing(schema_obj, given):
    """" (did you mean request?)" for an unknown argument when the one argument the tool needs
    is missing: {"goal": ...} for plan_approach's request."""
    missing = [k for k in schema_obj.get("required", []) if k not in given]
    unknown = [k for k in given if k not in schema_obj.get("properties", {})]
    return " (did you mean %s?)" % missing[0] if len(missing) == len(unknown) == 1 else ""


def close_name(key, props, given):
    """" (did you mean steps?)" for an argument name close to a known one (the singular for
    the plural, a typo, another word order), or "" (none is close). `given`: the arguments
    given (a known name already given is no suggestion)."""
    import difflib

    if not isinstance(key, str) or not props:
        return ""
    names = [n for n in props if n not in given]
    low = key.lower()
    found = [n for n in names if n.lower() in (low + "s", low + "es") or low in (n + "s", n + "es")]
    found = found or difflib.get_close_matches(key, names, n=1, cutoff=0.8)
    return " (did you mean %s?)" % found[0] if found else ""


def check_selector(spec, path, element, problems):
    """The selector rules of fission180/ai/ops/selectors.py, as sentences."""
    if not isinstance(spec, dict):
        problems.append("%s must be a selector object" % path)
        return
    for key in spec:
        if key not in SELECTOR_KEYS:
            problems.append(
                "%s.%s is not a selector filter (use %s)" % (path, key, ", ".join(SELECTOR_KEYS))
            )
    if "count" in spec and not (is_type(spec["count"], "integer") and spec["count"] >= 1):
        problems.append("%s.count must be a whole number of at least 1" % path)
    if "any_of" in spec:
        subs = spec["any_of"]
        if not isinstance(subs, list) or not subs:
            problems.append("%s.any_of must be a non-empty list of selectors" % path)
            return
        for i, sub in enumerate(subs):
            check_selector(sub, "%s.any_of[%d]" % (path, i), element, problems)
        return
    if spec.get("all") is not None and not isinstance(spec.get("all"), bool):
        problems.append("%s.all must be true or false" % path)
    if "body" in spec and not (isinstance(spec["body"], str) and spec["body"]):
        problems.append("%s.body must be the id of a body" % path)
    if spec.get("all") and set(spec) - {"all", "count", "body"}:
        problems.append("%s: all combines with nothing else (except count)" % path)
    if "type" in spec:
        allowed = EDGE_TYPES if element == "edges" else FACE_TYPES
        if spec["type"] not in allowed:
            problems.append(
                "%s.type must be one of %s for %s" % (path, ", ".join(allowed), element)
            )
    for key in ("normal", "along"):
        if key in spec and element != "faces":
            problems.append("%s.%s only applies to faces" % (path, key))
    for key in ("normal", "parallel", "along"):
        if key in spec:
            vec = spec[key]
            if not (
                isinstance(vec, list) and len(vec) == 3 and all(is_type(v, "number") for v in vec)
            ):
                problems.append("%s.%s must be [x, y, z]" % (path, key))
            elif all(abs(v) < 1e-12 for v in vec):
                problems.append("%s.%s must not be [0, 0, 0]" % (path, key))
    if "radius" in spec and not (is_type(spec["radius"], "number") and spec["radius"] > 0):
        problems.append("%s.radius must be a number above 0" % path)
    for key in ("on_faces", "not_on_faces"):
        if key in spec:
            if element != "edges":
                problems.append("%s.%s only applies to edges" % (path, key))
            check_selector(spec[key], "%s.%s" % (path, key), "faces", problems)
    if "loop" in spec:
        if spec["loop"] not in ("outer", "inner"):
            problems.append("%s.loop must be outer or inner" % path)
        elif element != "edges" or "on_faces" not in spec:
            problems.append("%s.loop goes with on_faces (the face whose outline it is)" % path)
    if "near" in spec and not are_numbers(spec["near"], 3):
        problems.append("%s.near must be [x, y, z]" % path)
    if "at" in spec:
        check_at(spec["at"], path, problems)


def check_at(value, path, problems):
    conditions = value if isinstance(value, list) else [value]
    for i, at in enumerate(conditions):
        where = "%s.at" % path if not isinstance(value, list) else "%s.at[%d]" % (path, i)
        if not isinstance(at, dict) or set(at) != {"axis", "value"}:
            problems.append('%s must be {"axis": "x"|"y"|"z", "value": "max"|"min"|number}' % where)
            continue
        if not isinstance(at["axis"], str) or at["axis"].lower() not in ("x", "y", "z"):
            problems.append("%s.axis must be x, y or z" % where)
        if at["value"] not in ("max", "min") and not is_type(at["value"], "number"):
            problems.append("%s.value must be max, min or a number" % where)


PICK_KINDS = ("plane", "axis", "origin", "face", "edge", "vertex", "construct", "sketch")


def check_pick(spec, path, problems, kinds=PICK_KINDS):
    """A pick of inspect_ops (plane / axis / origin / face / edge / vertex / construct)."""
    if not isinstance(spec, dict):
        problems.append("%s must be a pick object (%s)" % (path, ", ".join(kinds)))
        return
    found = [k for k in kinds if k in spec]
    where = [k for k in ("at", "curve") if k in spec and "sketch" in found]
    extra = [k for k in spec if k not in kinds and k not in where]
    if len(where) == 2:
        problems.append("%s: with sketch give curve or at, not both" % path)
        return
    if len(found) != 1 or extra:
        problems.append("%s must have exactly one of %s" % (path, ", ".join(kinds)))
        return
    kind = found[0]
    value = spec[kind]
    if kind == "face":
        check_selector(value, path + ".face", "faces", problems)
    elif kind == "edge":
        check_selector(value, path + ".edge", "edges", problems)
    elif kind == "origin" and value is not True:
        problems.append("%s.origin must be true" % path)
    elif kind == "plane" and value not in PLANES:
        problems.append("%s.plane must be XY, XZ or YZ" % path)
    elif kind == "axis" and value not in AXES:
        problems.append("%s.axis must be X, Y or Z" % path)
    elif kind == "vertex" and not (
        isinstance(value, list) and len(value) == 3 and all(is_type(v, "number") for v in value)
    ):
        problems.append("%s.vertex must be [x, y, z]" % path)
    elif kind == "construct" and not isinstance(value, str):
        problems.append("%s.construct must be the id of a construction step" % path)
    elif kind == "sketch" and not isinstance(value, str):
        problems.append("%s.sketch must be the id of a sketch" % path)


def check_body_pick(spec, path, problems):
    """A pick of direct_ops: origin name, {face|edge|vertex: sel, of}, {body: id}."""
    if isinstance(spec, str):
        if spec not in PLANES + AXES:
            problems.append("%s must be XY, XZ, YZ, X, Y, Z or a pick object" % path)
        return
    if not isinstance(spec, dict):
        problems.append("%s must be an origin name or a pick object" % path)
        return
    kinds = [k for k in ("face", "edge", "vertex", "body") if k in spec]
    if len(kinds) != 1 or set(spec) - {"face", "edge", "vertex", "body", "of"}:
        problems.append(
            "%s must have exactly one of face, edge, vertex, body (and maybe of)" % path
        )
        return
    kind = kinds[0]
    if kind == "body":
        if not isinstance(spec["body"], str):
            problems.append("%s.body must be a step id" % path)
        if "of" in spec:
            problems.append("%s: a body pick takes no of" % path)
        return
    if kind == "vertex":
        if not isinstance(spec["vertex"], dict) or set(spec["vertex"]) - {"at"}:
            problems.append('%s.vertex takes only "at" conditions' % path)
        elif "at" in spec["vertex"]:
            check_at(spec["vertex"]["at"], path + ".vertex", problems)
    else:
        check_selector(spec[kind], "%s.%s" % (path, kind), kind + "s", problems)
    if "of" in spec and not isinstance(spec["of"], str):
        problems.append("%s.of must be a step id" % path)


def check_curves(spec, path, problems):
    """A curves spec (sweep_loft_ops.curves_of)."""
    if isinstance(spec, str):
        if not spec.strip():
            problems.append("%s must not be empty" % path)
        return
    if not isinstance(spec, dict):
        problems.append("%s must be a sketch id or a curve pick object" % path)
        return
    if "edge" in spec:
        if set(spec) != {"edge"}:
            problems.append('%s: an edge pick is {"edge": selector} alone' % path)
        check_selector(spec["edge"], path + ".edge", "edges", problems)
        return
    if "sketch" not in spec or "at" not in spec:
        problems.append('%s must be {"sketch": id, "at": [x, y]} or {"edge": selector}' % path)
        return
    if set(spec) - {"sketch", "at", "chain"}:
        problems.append("%s takes only sketch, at and chain" % path)
    at = spec["at"]
    points = at if (isinstance(at, list) and at and isinstance(at[0], list)) else [at]
    for point in points:
        if not (
            isinstance(point, list)
            and len(point) in (2, 3)
            and all(is_type(v, "number") for v in point)
        ):
            problems.append(
                "%s.at must be [x, y] or a list of [x, y] points ([x, y, z]: a 3D curve)" % path
            )
            break
    if "chain" in spec and not isinstance(spec["chain"], bool):
        problems.append("%s.chain must be true or false" % path)


def check_plane_or_face(spec, path, problems, allow_construct=False):
    """ "XY" / "XZ" / "YZ" or {"face": selector}; allow_construct: or {"construct": id}."""
    ways = "%s must be XY, XZ, YZ%s" % (
        path,
        ', {"face": selector} or {"construct": id}' if allow_construct else ' or {"face": selector}',
    )
    if isinstance(spec, str):
        if spec not in PLANES:
            problems.append(ways)
        return
    if allow_construct and isinstance(spec, dict) and set(spec) == {"construct"}:
        if not isinstance(spec["construct"], str):
            problems.append("%s.construct must be the id of a construction plane" % path)
        return
    if not isinstance(spec, dict) or set(spec) != {"face"}:
        problems.append(ways)
        return
    check_selector(spec["face"], path + ".face", "faces", problems)


def check_axis_or_pick(spec, path, problems, keys=("edge", "face")):
    """ "X" / "Y" / "Z" or {"edge": sel} / {"face": sel} (pattern directions and axes)."""
    if isinstance(spec, str):
        if spec not in AXES:
            problems.append("%s must be X, Y, Z or a pick object" % path)
        return
    if not isinstance(spec, dict) or len(spec) != 1 or list(spec)[0] not in keys:
        problems.append(
            "%s must be X, Y, Z or one of %s"
            % (path, ", ".join('{"%s": selector}' % k for k in keys))
        )
        return
    key = list(spec)[0]
    check_selector(spec[key], "%s.%s" % (path, key), key + "s", problems)


NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


# -- shapes that are none (the sketch tools; the AI sketch hunt, 2026-12-21) -------------------
TINY = 1e-6  # mm: a length or a radius below this is none
MOST_SIDES = 360  # (a polygon of 5000 sides kept the solver busy for more than ten minutes)


def are_numbers(value, n):
    return isinstance(value, list) and len(value) == n and all(is_type(v, "number") for v in value)


def are_points(value):
    return isinstance(value, list) and all(are_numbers(p, 2) for p in value)


def apart(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1]) > TINY


def check_repeats(points, path, problems, closed=False):
    """Points that follow each other must differ (`closed`: the first one may be given again at
    the end)."""
    if not are_points(points):
        return
    for i in range(len(points) - 1):
        if not apart(points[i], points[i + 1]):
            problems.append(
                "%s: points %d and %d are the same place ([%g, %g]): give each point once"
                % (path, i + 1, i + 2, points[i][0], points[i][1])
            )
            return


def in_line(points):
    """All the points on one straight line (or in one place)."""
    a = points[0]
    b = max(points, key=lambda p: math.hypot(p[0] - a[0], p[1] - a[1]))
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    if length <= TINY:
        return True
    return all(
        abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / length <= TINY
        for p in points
    )


def check_line(value, path, problems):
    if are_numbers(value, 4) and not apart(value[:2], value[2:]):
        problems.append("%s has no length: its two ends are the same place" % path)


def check_arc(value, path, problems):
    """[cx, cy, r, a0, a1]"""
    if not are_numbers(value, 5):
        return
    if value[2] <= TINY:
        problems.append("%s radius must be above 0" % path)
    turn = abs(value[4] - value[3])
    if turn <= 1e-9:
        problems.append("%s has no length: a0 and a1 are the same angle" % path)
    elif abs(turn - 360.0) <= 1e-9:
        problems.append("%s goes all the way round: draw a circle [cx, cy, r] instead" % path)
    elif turn > 360.0:
        problems.append(
            "%s: a0 and a1 are %g degrees apart, more than one turn (at most 360)" % (path, turn)
        )


def unused(args, uses, what, problems, common=("sketch", "kind", "name"), defaults=None):
    """A problem for every argument given that this kind of the tool does not use: it was
    taken without a word and did nothing. `defaults`: {argument: the value that says nothing}."""
    defaults = defaults or {}
    for key, value in args.items():
        if key in uses or key in common:
            continue
        if key in defaults and value == defaults[key]:
            continue
        problems.append(
            "%s does not use %s (it takes %s)" % (what, key, ", ".join(uses) or "nothing more")
        )


def exactly_one(args, keys, problems, what=None):
    found = [k for k in keys if k in args]
    if len(found) != 1:
        problems.append(
            "give exactly one of %s%s" % (", ".join(keys), (" (%s)" % what) if what else "")
        )
    return found[0] if len(found) == 1 else None


def at_most_one(args, keys, problems):
    found = [k for k in keys if k in args]
    if len(found) > 1:
        problems.append("give only one of %s" % ", ".join(keys))


# Lengths whose schema has no description to say "mm" (one number each, never a point)
LENGTH_NAMES = frozenset(
    (
        "distance", "distance2", "depth", "diameter", "offset", "radius", "thickness",
        "spacing", "spacing2", "pull", "miter_gap", "bend_radius", "bend_relief_depth",
        "bend_relief_width", "bend_relief_remnant", "corner_relief_2bend_size",
        "corner_relief_3bend_radius", "mesh_size", "min_size",
    )
)


RULE_VALUE_WORDS = "expression in Thickness"


def is_length(schema_obj, name=None):
    """A number the catalogue counts in millimetres (its description says mm, or it is one
    of LENGTH_NAMES). A field of a sheet metal or plastic rule is not: it is in the rule's own
    units or an expression in Thickness (sheetmetal_core.rule_text reads it)."""
    if RULE_VALUE_WORDS in (schema_obj.get("description") or ""):
        return False
    kinds = schema_obj.get("type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    if "number" not in kinds:
        return False
    return name in LENGTH_NAMES or bool(_MM_WORD.search(schema_obj.get("description") or ""))


# Lists of coordinates (mm) whose description does not say so
POINT_NAMES = frozenset(
    (
        "center", "ellipse", "circle", "spline_loop", "at", "near", "vertex", "point", "points",
        "corner", "about", "pivot", "inside", "start_points", "align_point", "stationary",
        "regions", "boundary", "line", "start", "end",
    )
)


def item_schema(schema_obj, name=None, index=0):
    """The schema of an array's items. Those of a point ([x, y, z] in mm) are lengths, so a
    point may be given as texts too (["1 1/2", "3/4", "0"] in an inch design); the schema
    itself does not say it for each (it would grow every tool's description)."""
    items = schema_obj["items"]
    kinds = items.get("type")
    if kinds not in ("number", ["number"], ["number", "null"]) or is_length(items):
        return items
    said = schema_obj.get("description") or ""
    if name == "arc":  # ([cx, cy, r, a0, a1])
        return dict(items, description="mm" if index < 3 else "degrees")
    if (name in POINT_NAMES or _MM_WORD.search(said)) and not _ANGLE_WORD.search(said):
        return dict(items, description="mm")
    return items


def without_unit_text(text):
    """An argument's description without the sentence about units every length carries: a page on
    a tool says it once (flange's help said it 15 times)."""
    return (text or "").replace(LENGTH_TEXT, "").replace(LENGTH_TEXT.strip(), "").strip()


def lengths_take_text(schema_obj, name=None):
    """Every length of a tool's schema also takes a text with its unit (in place)."""
    if not isinstance(schema_obj, dict):
        return
    kinds = schema_obj.get("type")
    kinds = list(kinds) if isinstance(kinds, list) else [kinds]
    if is_length(schema_obj, name) and "string" not in kinds:
        schema_obj["type"] = kinds + ["string"]  # (the types it took before, and a text)
        if LENGTH_TEXT not in schema_obj.get("description", ""):
            schema_obj["description"] = (schema_obj.get("description", "") + LENGTH_TEXT).strip()
    for key, item in (schema_obj.get("properties") or {}).items():
        lengths_take_text(item, key)
    if isinstance(schema_obj.get("items"), dict):
        lengths_take_text(schema_obj["items"])


_ANGLE_WORD = re.compile(r"\bdegrees?\b")


def other_kind(schema_obj, name=None):
    """"angle" or "count" for a number that is one of those (a parameter's name is taken for it
    too: ai/formulas.py), else None."""
    kinds = schema_obj.get("type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    if "string" in kinds or "enum" in schema_obj:
        return None
    if "integer" in kinds:
        return "count"
    if "number" in kinds:
        words = schema_obj.get("description") or ""
        if name in ("angle", "angle2", "taper", "taper2", "twist") or _ANGLE_WORD.search(words):
            return "angle"
    return None


def _is_selector(schema_obj):
    if id(schema_obj) in _MARKED or "on_faces" in (schema_obj.get("properties") or {}):
        return True
    said = schema_obj.get("description") or ""
    return bool(re.search(r"\bselector\b", said)) and "properties" not in schema_obj


def _is_pick(schema_obj):
    props = schema_obj.get("properties") or {}
    return "construct" in props and "plane" in props and "axis" in props


def selector_lengths(value, read, path="", problems=None):
    """A selector (or a list of them) with the lengths in it given as a text (at's value, near,
    radius) made mm by `read`, as lengths_from_text does for the values of a schema."""
    problems = [] if problems is None else problems

    def length(item, where):
        if not isinstance(item, str) or item in ("max", "min"):
            return item
        try:
            return float(read(item))
        except Exception as exc:
            problems.append("%s: '%s' is not a length (%s)" % (where, item, exc))
            return item

    if isinstance(value, list):
        return [
            selector_lengths(v, read, "%s[%d]" % (path, i), problems) for i, v in enumerate(value)
        ]
    if not isinstance(value, dict):
        return value
    out = {}
    for key, item in value.items():
        where = (path + "." if path else "") + key
        if key in ("on_faces", "not_on_faces", "any_of", "faces", "edges", "face", "edge"):
            item = selector_lengths(item, read, where, problems)
        elif key == "at":
            many = item if isinstance(item, list) else [item]
            many = [
                (
                    dict(v, value=length(v["value"], where))
                    if isinstance(v, dict) and "value" in v
                    else v
                )
                for v in many
            ]
            item = many if isinstance(item, list) else many[0]
        elif key == "near" and isinstance(item, list):
            item = [length(v, where) for v in item]
        elif key == "radius":
            item = length(item, where)
        out[key] = item
    return out


def lengths_from_text(
    schema_obj, value, read, path="", problems=None, name=None, given=None, other=None
):
    """`value` with every length given as a text ("1 1/2 in") made a number of mm by
    `read(text)` (which raises ValueError with the reason). Returns (value, problems).
    given (a dict): gets {path: (text, kind)} of the texts read (ai/formulas.py).
    other(text, kind): reads an angle or a count given as a text (without it they are left)."""
    problems = [] if problems is None else problems
    if isinstance(value, str) and isinstance(schema_obj, dict) and is_length(schema_obj, name):
        try:
            number_read = float(read(value))
            if given is not None:
                given[path] = (value, "length")
            return number_read, problems
        except Exception as exc:
            problems.append("%s: '%s' is not a length (%s)" % (path or "the value", value, exc))
            return value, problems
    if isinstance(value, str) and other is not None and isinstance(schema_obj, dict):
        kind = other_kind(schema_obj, name)
        if kind is None:
            return value, problems
        try:
            got = other(value, kind)
            if given is not None:
                given[path] = (value, kind)
            return got, problems
        except Exception as exc:
            what = "an angle" if kind == "angle" else "a whole number"
            problems.append("%s: '%s' is not %s (%s)" % (path or "the value", value, what, exc))
            return value, problems
    if (
        isinstance(value, (dict, list))
        and isinstance(schema_obj, dict)
        and _is_selector(schema_obj)
    ):
        return selector_lengths(value, read, path, problems), problems
    if isinstance(value, dict) and isinstance(schema_obj, dict):
        props = schema_obj.get("properties") or {}
        out = {}
        if _is_pick(schema_obj):  # (what a face or an edge is picked by)
            for key in ("face", "edge"):
                if key in value:
                    where = (path + "." if path else "") + key
                    value = dict(
                        value, **{key: selector_lengths(value[key], read, where, problems)}
                    )
        for key, item in value.items():
            sub = props.get(key)
            out[key], _ = (
                lengths_from_text(
                    sub,
                    item,
                    read,
                    (path + "." if path else "") + key,
                    problems,
                    key,
                    given,
                    other,
                )
                if sub is not None
                else (item, problems)
            )
        return out, problems
    if (
        isinstance(value, list)
        and isinstance(schema_obj, dict)
        and isinstance(schema_obj.get("items"), dict)
    ):
        inner = item_name(schema_obj, name)
        return [
            lengths_from_text(
                item_schema(schema_obj, name, i),
                item,
                read,
                "%s[%d]" % (path, i),
                problems,
                inner,
                given,
                other,
            )[0]
            for i, item in enumerate(value)
        ], problems
    return value, problems


def item_name(schema_obj, name):
    """The name the items of an array go by: a list of points is a list of such points."""
    kinds = schema_obj["items"].get("type")
    return name if kinds == "array" or (isinstance(kinds, list) and "array" in kinds) else None


_FRACTION = re.compile(r"^\s*(-?)(?:(\d+)[\s-]+)?(\d+)\s*/\s*(\d+)")
_A_NAME = re.compile(r"[A-Za-z_]\w*")
_UNIT_WORDS = frozenset(("mm", "cm", "m", "um", "in", "inch", "ft", "thou", "mil", "deg", "rad"))


def rough_lengths(schema_obj, args):
    """The arguments with a number about as big for every length given as a text: for the checks
    before the executor (the MCP server, the bridge, the chat), which know no design to read
    "1 1/2" or "width / 2" in. The executor reads the texts themselves."""
    count = [0]

    def read(text):
        if any(w not in _UNIT_WORDS for w in _A_NAME.findall(text)):
            # (a parameter: never the same twice, as two points, and never in one line, as three:
            # an outline with a formula for every coordinate had "no area", blind round 3)
            count[0] += 1
            return 1.0 + count[0] / 7.0 + (count[0] * count[0] % 23) / 5.0
        found = _FRACTION.match(text)
        if found and int(found.group(4)):
            whole = int(found.group(2) or 0) + int(found.group(3)) / float(found.group(4))
            return -whole if found.group(1) else whole
        found = re.match(r"^\s*[-+]?\d*\.?\d+", text)
        if found:
            return float(found.group(0))
        return 1.0

    return lengths_from_text(schema_obj, args, read)[0]
