# SPDX-License-Identifier: LGPL-2.1-or-later
"""A parameter's name (or a formula) typed as a tool's value keeps driving that value.

The hunt of 2026-12-21, an agent building an enclosure: extrude {"distance": "box_h"} answered
"Done: Extrude 30 mm", and the enclosure stayed 30 mm high when box_h became 40. A length may be
given as a text ("3/4 in"), so the name was read, worked out once and thrown away, without a
word. In the dialogs a parameter typed in a value box drives the value from then on.

Now executor.run keeps the formulas it reads (split), and the call's own Undo step ties the new
step to them:

  - a tool with "expressions" gets the formula there, as its dialog gives it (into_expressions);
  - set_sketch_dimension and the like get it as their "expression" (into_expression);
  - a sketch's shapes: on the dimensions they are drawn with (bind_geometry);
  - every other step: on the size of the new step that has this value (bind_steps), the same
    list Change Parameters and set_model_parameter use.

What none of them can tie is said in the answer (left_text), with the tool that can: a value
that quietly stops following is what an agent cannot find out by itself.
"""

import re

from .. import warn
# no-tr: begin (an AI reads what follows, always in English)

TOLERANCE = 1e-6

# The words a step's size is listed under in Change Parameters, for a tool's argument, when
# they are not the argument's own name
LABELS = {
    "distance": ("distance", "spacing", "offset", "length", "size", "radius", "set1distance",
                 "set1size"),
    "distance2": ("distance2", "spacing2", "offset2", "length2", "size2", "set1distance2"),
    "radius": ("radius", "set1size"),
    "thickness": ("thickness", "insidethickness", "outsidethickness"),
    "inside": ("insidethickness", "thickness"),
    "outside": ("outsidethickness", "thickness"),
    "spacing": ("spacing", "offset"),
    "cbore_diameter": ("counterborediameter",),
    "cbore_depth": ("counterboredepth",),
    "csink_diameter": ("counterborediameter",),
    "taper": ("taper", "taperangle"),
    "count": ("quantity",),
    "h": ("horizontaldistance",),
    "v": ("verticaldistance",),
    "clearance": ("faceoffset",),
}  # fmt: skip


def _bare(word):
    return re.sub(r"[^a-z0-9]", "", str(word).lower())


def read(doc, text, kind="length"):
    """(value in mm or degrees, the formula with its units) of a value typed as a text; the formula is
    None for a plain value or sum ("3/4 in", "10 + 2"), which has nothing to follow."""
    from .. import parameters

    got = parameters.read(doc, text, kind)
    if got.plain or not _names(doc, text):
        return got.value, None
    return got.value, got.formula or text


def _names(doc, text):
    """The names in a formula that are not units or functions."""
    from .. import parameters, parameters_core

    words = parameters._names_in(text)
    if words & set(parameters.user_names(doc)):
        return True
    return parameters_core.names_a_dimension(text, parameters.kinds(doc))


# -- into the arguments ---------------------------------------------------------------------------
def into_arguments(entry, args, found):
    """The call's arguments with the formulas the tool takes itself in their place ->
    (arguments, {path: (formula, value)} that still has to be tied)."""
    props = entry["input_schema"].get("properties") or {}
    left = dict(found)
    if "value" in left and "expression" in props and "expression" not in args:
        args = {k: v for k, v in args.items() if k != "value"}
        args["expression"] = left.pop("value")[0]
    if "expressions" in props:
        given = dict(args.get("expressions") or {})
        for path, (formula, _value) in found.items():
            if path in props and path not in given:
                given[path] = formula
        if given:
            args = dict(args, expressions=given)
    return args, left


# -- a sketch's shapes ----------------------------------------------------------------------------
_ITEM = re.compile(r"^geometry\[(\d+)\]\.(\w+)(?:\.(\w+))?(?:\[(\d+)\])?$")


def bind_tied(sketch, tied, left):
    """Tie the dimensions outlines.Full made for coordinates given as a formula: {path:
    constraint index, None when another one holds that place}."""
    from .. import parameters

    names = parameters.user_names(sketch.Document)
    for path, index in tied.items():
        if path not in left:
            continue
        if index is not None:
            text = left[path][0]
            if sketch.Constraints[index].Type == "Diameter":  # (given as a radius)
                text = "2 * (%s)" % text
            parameters._set(sketch, ".Constraints[%d]" % index, text, names)
        left.pop(path)


def bind_geometry(sketch, geometry, left, first_index=0):
    """Tie the dimensions of the shapes drawn from `geometry` to the formulas in `left` (taken
    out of it when tied). Shapes drawn without dimensions (polyline, line...) stay in it."""
    from .. import parameters

    by_item = {}
    for path, (formula, value) in left.items():
        match = _ITEM.match(path)
        if match and match.group(3) is None and match.group(4) is not None:
            by_item.setdefault(int(match.group(1)), {})[int(match.group(4))] = (path, formula)
    names = parameters.user_names(sketch.Document)
    where = {c.Name: i for i, c in enumerate(sketch.Constraints) if c.Name}
    for number, formulas in by_item.items():
        item = geometry[number]
        name = item.get("name", "g%d" % (number + first_index))
        for dimension, (text, used) in _dimensions(item, formulas).items():
            index = where.get("%s.%s" % (name, dimension))
            if index is None:
                continue
            parameters._set(sketch, ".Constraints[%d]" % index, text, names)
            for path in used:
                left.pop(path, None)


def _dimensions(item, formulas):
    """{dimension: (formula, [paths it uses])} of one shape, only those a formula drives."""

    def term(values, i):
        return formulas[i][1] if i in formulas else "%r mm" % float(values[i])

    def paths(*which):
        return [formulas[i][0] for i in which if i in formulas]

    out = {}
    if "rect" in item:
        v = item["rect"]
        for low, high, size, corner in ((0, 2, "width", "x"), (1, 3, "height", "y")):
            if v[low] > v[high]:
                low, high = high, low
            if low in formulas:
                out[corner] = (term(v, low), paths(low))
                out[size] = ("(%s) - (%s)" % (term(v, high), term(v, low)), paths(low, high))
            elif high in formulas:
                size_text = term(v, high)
                if v[low]:
                    size_text = "(%s) - (%s)" % (size_text, term(v, low))
                out[size] = (size_text, paths(high))
        return out
    simple = {
        "center_rect": ("x", "y", "width", "height"),
        "circle": ("x", "y", "diameter"),
        "slot": ("x", "y", "x2", "y2", "width"),
    }
    for kind, dimensions in simple.items():
        if kind in item:
            for i in formulas:
                text = formulas[i][1]
                if dimensions[i] == "diameter":  # (a circle is drawn by its radius)
                    half = re.match(r"^\s*([A-Za-z_]\w*|\([^()]*\))\s*/\s*2(?:\.0)?\s*$", text)
                    text = half.group(1) if half else "2 * (%s)" % text
                out[dimensions[i]] = (text, paths(i))
    return out


# -- a step's sizes -------------------------------------------------------------------------------
def bind_steps(doc, objects, left):
    """Tie the sizes of the new steps `objects` to the formulas in `left` (taken out of it when
    tied): the size listed under the argument's name whose value is the formula's."""
    from .. import parameters

    _bind_moves(objects, left)
    _bind_copies(objects, left)
    _bind_points(objects, left)
    if "distance" in left:
        _bind_thread(objects, left)
    if "start_offset" in left:
        _bind_start(objects, left)
    if left:
        for path in _kept_by_step(objects):
            left.pop(path, None)
    rows = []
    for obj in objects:
        try:
            if obj.isDerivedFrom("Sketcher::SketchObject"):
                if "offset" in left:
                    _bind_offset(obj, left)
                continue
            rows += parameters._object_rows(obj, parameters.expressions_of(obj))
        except Exception as exc:
            warn("AI: the sizes of %s: %s" % (getattr(obj, "Name", "?"), exc))
    names = parameters.user_names(doc)
    taken = set()
    for path in list(left):
        formula, value = left[path]
        key = path.rsplit(".", 1)[-1]
        found = re.match(r"^sets\[(\d+)\]\.(\w+)$", path)
        wanted = LABELS.get(key, ()) + (_bare(key), _bare(path))
        if found:
            n, key = int(found.group(1)) + 1, found.group(2)
            wanted = ("set%dsize" % n, "set%ddistance%s" % (n, "2" if key[-1] == "2" else ""))
        for word in wanted:
            row = next(
                (
                    r
                    for r in rows
                    if word in (_bare(r["label"]), _bare(r["path"]))
                    and not r["expression"]
                    and (r["object"], r["path"]) not in taken
                    and abs(abs(r["value"]) - abs(value)) <= TOLERANCE
                ),
                None,
            )
            if row is None:
                continue
            same = abs(row["value"] - value) <= TOLERANCE
            parameters._set(
                doc.getObject(row["object"]),
                row["path"],
                formula if same else "-(%s)" % formula,
                names,
            )
            taken.add((row["object"], row["path"]))
            left.pop(path)
            break


_POINT = re.compile(r"^points\[(\d+)\]\[([01])\]$")


def _bind_points(objects, left):
    """The points of a Snap Fit or a Boss ("wide / 2 - wall"): their sketch gets a dimension for every
    coordinate, and those given as a formula follow it. (An enclosure made wider left its hooks where they were.)"""
    import Part
    import Sketcher

    from .. import parameters

    paths = {}
    for path in left:
        found = _POINT.match(path)
        if found:
            paths[int(found.group(1)), int(found.group(2))] = path
    if not paths:
        return
    sketch = next(
        (
            o
            for o in objects
            if o.isDerivedFrom("Sketcher::SketchObject")
            and o.GeometryCount
            and all(isinstance(g, Part.Point) for g in o.Geometry)
        ),
        None,
    )
    if sketch is None:
        return
    names = parameters.user_names(sketch.Document)
    for number, point in enumerate(sketch.Geometry):
        for axis, (kind, value) in enumerate((("DistanceX", point.X), ("DistanceY", point.Y))):
            ends = (-1, 1, number, 1) if value >= 0 else (number, 1, -1, 1)
            index = sketch.addConstraint(Sketcher.Constraint(kind, *ends, abs(value)))
            path = paths.get((number, axis))
            if path is not None:
                text = left.pop(path)[0]
                parameters._set(
                    sketch, ".Constraints[%d]" % index, text if value >= 0 else "-(%s)" % text, names
                )


def _bind_start(objects, left):
    """An extrude's Start: Offset keeps its formula as its dialog does (it is no size in the
    list of parameters: the answer said "NOT following ... To tie it: set_model_parameter", which
    knows no such size: blind round 2)."""
    from .. import extrude

    for obj in objects:
        if not extrude.is_extrude(obj):
            continue
        profiles, options = extrude.read(obj)
        if options["start"] != "offset":
            continue
        options["expressions"] = dict(options["expressions"], start_offset=left["start_offset"][0])
        extrude.update(obj, profiles, options)
        if extrude.read(obj)[1]["expressions"].get("start_offset"):
            left.pop("start_offset")
            return


def _bind_thread(objects, left):
    """Press Pull on a thread's faces is a change of the Thread step: its distance follows there
    (it was "NOT following its parameter", 2026-12-22)."""
    from .. import parameters, thread, thread_pull

    for obj in objects:
        if thread.is_thread(obj) and thread_pull.LAST.get("step") == obj.Name:
            got = parameters.read(obj.Document, left["distance"][0], "length")
            if thread_pull.follow(obj, got.freecad):
                left.pop("distance")
                return


def _bind_moves(objects, left):
    """A Move keeps its formulas with its options, as its dialog does."""
    from .. import component_move, move
    from .actions.timeline_actions import step_kind
    from .ops.bodies_ops import MOVE_KEYS

    wanted = {k: left[k][0] for k in left if k in MOVE_KEYS}
    for obj in objects if wanted else ():
        if component_move.is_step(obj):  # (a component's, captured)
            options, steps = component_move.read(obj)
            held = dict(options.get("expressions") or {}, **wanted)
            component_move.record(dict(options, expressions=held), {}, steps)
            for key in wanted:
                left.pop(key, None)
            return
        if step_kind(obj) != "move_bodies":
            continue
        options, steps = move.read(obj)
        held = dict(options.get("expressions") or {})
        held.update(wanted)
        move.build(dict(options, expressions=held), steps)
        for key in wanted:
            left.pop(key, None)


def _bind_copies(objects, left):
    """A component pasted a parameter away: its move becomes a captured Move step with the
    formulas, as Fusion's Move with a parameter (worked out once, the second upright of a winch
    stayed where it was when the width changed: blind round 3)."""
    import FreeCAD as App

    from .. import component_move, components, move

    keys = [k for k in ("dx", "dy", "dz") if k in left]
    for part in objects if keys else ():
        if not components.is_component(part):
            continue
        values = {k: float(left[k][1]) for k in keys}
        options = move.with_defaults(dict(values, move_type="translate"))
        options.update(components=[part], expressions={k: left[k][0] for k in keys})
        back = App.Placement(App.Vector(*(-values.get(k, 0.0) for k in ("dx", "dy", "dz"))),
                             App.Rotation())  # fmt: skip
        component_move.record(options, {part.Name: component_move.moved(part, part.Placement, back)})
        for key in keys:
            left.pop(key)


def _bind_offset(sketch, left):
    """A sketch's distance from its plane (its sign: rules 6, the Front plane)."""
    from .. import parameters

    formula, value = left["offset"]
    held = float(sketch.AttachmentOffset.Base.z)
    support = sketch.AttachmentSupport
    if support and str(support[0][1][0] if support[0][1] else "").startswith("Face"):
        if abs(held) <= 1e-6 < abs(value):
            # (plane, offset and face: the offset said which face; the sketch follows that face,
            # and the answer said it did "NOT follow its parameter": blind round 1)
            left.pop("offset")
            return
    if abs(abs(held) - abs(value)) > TOLERANCE:
        return
    text = formula if abs(held - value) <= TOLERANCE else "-(%s)" % formula
    got = parameters.read(sketch.Document, text, "length")
    parameters.set_expression(sketch, parameters.OFFSET_PATH, got.freecad)
    left.pop("offset")


def kept(obj):
    """{field: formula} a step of ours keeps with its options, or None (its formulas are only
    on its sizes, the ones Change Parameters lists)."""
    from .. import coil, gear, move, pattern, pipe, primitives, revolve, sweep
    from .actions.timeline_actions import step_kind

    readers = {
        "sf_primitive": lambda o: primitives.read(o)[2],
        "sf_coil": lambda o: coil.read(o)[1],
        "sf_gear": lambda o: gear.read(o)[1],
        "sf_pipe": lambda o: pipe.read(o)[1],
        "sf_revolve": lambda o: revolve.read(o)[2],
        "sf_sweep": lambda o: sweep.read(o)[3],
        "fusion_pattern": lambda o: pattern.read(o)[1],
        "move_bodies": lambda o: move.read(o)[0],
    }
    reader = readers.get(step_kind(obj))
    if reader is None:
        return None
    return {k: v for k, v in (reader(obj).get("expressions") or {}).items() if v}


def _kept_by_step(objects):
    """The fields the new steps themselves keep a formula for."""
    keys = set()
    for obj in objects:
        try:
            keys |= set(kept(obj) or {})
        except Exception:
            continue
    return keys


# -- an edit's values -----------------------------------------------------------------------------
_COUNTS = ("teeth", "quantity", "quantity2", "count", "count2", "revolutions", "factor",
           "fraction", "diametral_pitch", "start_weight", "end_weight")  # fmt: skip


def edit_values(doc, changes, numeric):
    """An edit's values given as a text ("h * 3", "25 mm") made numbers -> (changes, {option:
    (formula, value)} of the ones that name a parameter). `numeric`: the options that hold a
    number; other texts (an operation, a type) stay texts. Raises ParameterError."""
    from .. import parameters

    out, typed = dict(changes), {}
    for key, text in changes.items():
        if not isinstance(text, str) or key not in numeric:
            continue
        kind = "length"
        if any(word in key for word in ("angle", "taper", "twist", "rotation")):
            kind = "angle"
        elif key in _COUNTS:
            kind = "number"
        got = parameters.read(doc, text, kind)
        whole = kind == "number" and abs(got.value - round(got.value)) < 1e-9
        out[key] = int(round(got.value)) if whole else got.value
        if not got.plain and _names(doc, text):
            typed[key] = (got.formula or text, out[key])
    return out, typed


def let_go(obj, keys):
    """The sizes of a step an edit gives as numbers stop following their formulas: a formula
    left on one put the old size back, and the edit answered that it had it already."""
    from .. import parameters

    rows = parameters._object_rows(obj, parameters.expressions_of(obj))
    for key in keys:
        for word in LABELS.get(key, ()) + (_bare(key),):
            row = next((r for r in rows if word in (_bare(r["label"]), _bare(r["path"]))), None)
            if row is not None:
                if row["expression"]:
                    parameters.set_expression(
                        obj.Document.getObject(row["object"]), row["path"], None
                    )
                break


# -- the answer -----------------------------------------------------------------------------------
def tied_text(tool, given, left):
    """ " It follows: thickness = Wall." for a step's sizes ("Shell 2 mm" said nothing of the
    parameter it was given: blind round 2). A sketch's dimensions say theirs one by one, and
    set_parameter and the like are told by themselves."""
    from . import catalog

    if tool in ("create_sketch", "add_to_sketch", "create_curve_sketch"):
        return ""
    if not (catalog.tool(tool) or {}).get("own_id") and tool != "edit_step":
        return ""
    parts = [
        "%s = %s" % (path.rsplit(".", 1)[-1] if path.startswith("set.") else path, formula)
        for path, (formula, _value) in given.items()
        if path not in left
    ]
    return " It follows: %s." % ", ".join(parts[:6]) if parts else ""


def left_text(left):
    """The sentence for values that were worked out once and do not follow ("" for none)."""
    if not left:
        return ""
    parts = ["%s (%s, now %.6g)" % (path, formula, value) for path, (formula, value) in left.items()]
    return (
        " NOT following its parameter: %s was worked out once and stays that number when the "
        "parameter changes. If list_parameters (model: true) lists that size, set_model_parameter "
        "or set_sketch_dimension with expression ties it." % "; ".join(parts)
    )
