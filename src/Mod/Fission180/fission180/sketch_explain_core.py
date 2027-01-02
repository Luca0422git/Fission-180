# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch constraints that explain themselves: the words. Pure Python, unit tested.

Fusion never leaves a sketch silently broken: a constraint or dimension that would fight the
others is refused, and the user can see which ones it fights. FreeCAD's solver knows them
(SketchObject.ConflictingConstraints / RedundantConstraints, numbered from 1); the FreeCAD
side (sketch_explain.py) finds them, this module says them the way a Fusion user reads a
sketch: "conflicts with the Horizontal on Line 2 and the 30 mm dimension".

Also here, because they are pure logic:
- the order in which inferred constraints are tried when not all of them fit (the strong
  guesses first: a point that snapped onto another before a line that looked parallel);
- the "left to define" note of the Sketch Palette (degrees of freedom);
- the message of a parameter change that is refused because it would break a step.

A constraint is described from a plain dict (built by sketch_explain.constraint_info):
{"index", "type", "first", "first_pos", "second", "second_pos", "third", "value", "name",
"driving"}; curves are named by a {geo index: name} dict (curve_names).
"""

import math
from .i18n import Text, english, pair, shown, tfmt, tjoin, tr, trn

GEO_UNDEF = -2000  # FreeCAD's "no curve" in a constraint
DIMENSIONS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")
LENGTHS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter")

# FreeCAD geometry -> what Fusion calls the curve
KIND_NAMES = {
    "Part::GeomLineSegment": tr("Line"),
    "Part::GeomCircle": tr("Circle"),
    "Part::GeomArcOfCircle": tr("Arc"),
    "Part::GeomEllipse": tr("Ellipse"),
    "Part::GeomArcOfEllipse": tr("Elliptical Arc"),
    "Part::GeomBSplineCurve": tr("Spline"),
    "Part::GeomPoint": tr("Point"),
    "Part::GeomArcOfHyperbola": tr("Conic Curve"),
    "Part::GeomArcOfParabola": tr("Conic Curve"),
}

# FreeCAD constraint -> Fusion's name for it (the pick tools' titles, ribbon CONSTRAINTS)
FUSION_NAMES = {
    "Coincident": tr("Coincident"),
    "PointOnObject": tr("Coincident"),
    "Horizontal": tr("Horizontal"),
    "Vertical": tr("Vertical"),
    "Parallel": tr("Parallel"),
    "Perpendicular": tr("Perpendicular"),
    "Tangent": tr("Tangent"),
    "Equal": tr("Equal"),
    "Symmetric": tr("Symmetry"),
    "Block": tr("Fix", about="constraint"),
    "SnellsLaw": tr("Refraction"),
    "Weight": tr("Weight", about="of a spline's control point"),
}


def on_both(text, change):
    """change(text), done to the English and to its translation (a text cut or taken apart)."""
    if isinstance(text, Text):
        return pair(change(english(text)), change(shown(text)))
    return change(text)


def capital(text):
    """`text` with a capital letter first."""
    return on_both(text, lambda t: t[:1].upper() + t[1:])


# -- names ---------------------------------------------------------------------------------
def curve_names(type_ids):
    """{geo index: "Line 2"} for the sketch's own curves, numbered per kind in drawing order
    (the 2nd line is Line 2), from the list of their FreeCAD TypeIds."""
    names = {}
    counts = {}
    for index, type_id in enumerate(type_ids):
        kind = KIND_NAMES.get(type_id, tr("Curve"))
        counts[kind] = counts.get(kind, 0) + 1
        names[index] = tfmt("{curve} {number}", curve=kind, number=counts[kind])
    return names


def curve_name(geo, names):
    """What to call curve `geo` (negative: the sketch's axes and projected curves)."""
    if geo is None or geo == GEO_UNDEF:
        return ""
    if geo >= 0:
        return names.get(geo, tr("Curve {number}", number=geo + 1))
    if geo == -1:
        return tr("the X axis")
    if geo == -2:
        return tr("the Y axis")
    return tr("Projected Curve {number}", number=-geo - 2)


def _point_owner(geo, pos, names):
    """The curve a constraint's point belongs to; the origin for the root point."""
    if geo == -1 and pos == 1:
        return tr("the origin")
    return curve_name(geo, names)


def format_value(c):
    """The dimension's value the way it is shown: "30 mm", "45 deg"."""
    value = c.get("value") or 0.0
    if c.get("type") == "Angle":
        return tr("{value} deg", value=_number(math.degrees(abs(value))))
    return "%s mm" % _number(abs(value))


def _number(value):
    text = "%.3f" % value
    text = text.rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _the(constraint, parts):
    """"the Horizontal on Line 2", "the Parallel between Line 1 and Line 3"."""
    parts = [p for p in parts if p]
    unique = []
    for p in parts:
        if p not in unique:
            unique.append(p)
    if not unique:
        return tr("the {constraint}", constraint=constraint)
    if len(unique) == 1:
        return tr("the {constraint} on {curve}", constraint=constraint, curve=unique[0])
    return tr(
        "the {constraint} between {curves} and {last}",
        constraint=constraint,
        curves=tjoin(", ", unique[:-1]),
        last=unique[-1],
    )


def describe(c, names, kinds=None):
    """One constraint in words: "the Horizontal on Line 2", "the 30 mm dimension", "the
    Concentric between Circle 1 and Arc 1". `kinds`: {geo: TypeId} (tells a line-line
    Tangent, Fusion's Collinear, from a real tangency)."""
    kind = c.get("type", "")
    kinds = kinds or {}
    first, second, third = c.get("first"), c.get("second"), c.get("third", GEO_UNDEF)
    p1, p2 = c.get("first_pos", 0), c.get("second_pos", 0)
    if kind in DIMENSIONS:
        value, name = format_value(c), c.get("name")
        if kind == "Radius":
            if name:
                return tr("the {value} radius '{name}'", value=value, name=name)
            return tr("the {value} radius", value=value)
        if kind == "Diameter":
            if name:
                return tr("the {value} diameter '{name}'", value=value, name=name)
            return tr("the {value} diameter", value=value)
        if kind == "Angle":
            if name:
                return tr("the {value} angle '{name}'", value=value, name=name)
            return tr("the {value} angle", value=value)
        if name:
            return tr("the {value} dimension '{name}'", value=value, name=name)
        return tr("the {value} dimension", value=value)
    if kind == "Coincident" and p1 == 3 and p2 == 3:
        return _the(tr("Concentric"), [curve_name(first, names), curve_name(second, names)])
    if kind == "Tangent" and _is_line(first, kinds) and _is_line(second, kinds) and p1 == 0:
        return _the(tr("Collinear"), [curve_name(first, names), curve_name(second, names)])
    if kind == "Symmetric":
        if third is not None and third != GEO_UNDEF:
            mirror = c.get("third_pos", 0)
            if first == second and mirror != 0:
                return _the(
                    tr("Midpoint"), [curve_name(first, names), _point_owner(third, mirror, names)]
                )
            about = _point_owner(third, mirror, names) if mirror else curve_name(third, names)
            if not about and not mirror:
                return tr("the Symmetry about a line")
            return tr("the Symmetry about {line}", line=about)
    if kind == "InternalAlignment":
        curve = curve_name(second, names)
        return tr("the shape of {curve}", curve=curve) if curve else tr("the shape of a curve")
    word = FUSION_NAMES.get(kind, kind)
    owners = [_point_owner(first, p1, names)]
    if second is not None and second != GEO_UNDEF:
        owners.append(_point_owner(second, p2, names))
    if third is not None and third != GEO_UNDEF:
        owners.append(_point_owner(third, c.get("third_pos", 0), names))
    return _the(word, owners)


def _is_line(geo, kinds):
    return kinds.get(geo) == "Part::GeomLineSegment"


# FreeCAD's constraint tools name their undo step "Add horizontal constraint" and so on: the
# Fusion title of the tool behind each (dimension steps are not here: a dimension that repeats
# the sketch becomes a driven one instead, sketch_mode._make_driven_if_redundant). BY_TYPE: the
# step does not say which (Horizontal/Vertical): the title is the type of the constraint added.
BY_TYPE = ""
STEP_TITLES = {
    "horizontal": tr("Horizontal"),
    "vertical": tr("Vertical"),
    "horizontal/vertical": BY_TYPE,
    "coincident": tr("Coincident"),
    "point on object": tr("Coincident"),
    "parallel": tr("Parallel"),
    "perpendicular": tr("Perpendicular"),
    "perpendicularity": tr("Perpendicular"),
    "tangent": tr("Tangent"),
    "equality": tr("Equal"),
    "symmetric": tr("Symmetry"),
    "'lock'": tr("Fix", about="constraint"),
    "relative 'lock'": tr("Fix", about="constraint"),
    "block": tr("Fix", about="constraint"),
    "fixed": tr("Fix", about="constraint"),
}
# the endings of those steps: "Add horizontal constraint", "Add vertical alignment" (two
# points made level or upright), "Add tangent constraint point" (tangent through a new point)
STEP_ENDINGS = (" constraint point", " constraint", " alignment")  # no-tr
# Tangent on curves whose ends are already joined: FreeCAD swaps the join for an end-to-end
# tangency in one step, so the number of constraints does not grow (the new one is the last)
SWAP_STEPS = {
    "swap coincident+tangency with ptp tangency": tr("Tangent"),
    "swap point on object and tangency with point to curve tangency": tr("Tangent"),
}


def constraint_step_title(step, types=()):
    """The Fusion title of the constraint tool whose undo step is called `step`, or None
    when it is not a constraint tool's step. `types`: the types of the constraints the step
    added (names the Horizontal/Vertical tool's choice)."""
    text = (step or "").strip().lower()
    if text in SWAP_STEPS:
        return SWAP_STEPS[text]
    if not text.startswith("add "):
        return None
    title = None
    for ending in STEP_ENDINGS:
        if text.endswith(ending):
            title = STEP_TITLES.get(text[len("add ") : -len(ending)].strip())
            break
    if title == BY_TYPE:
        for kind in types:
            if kind in ("Horizontal", "Vertical"):
                return FUSION_NAMES[kind]
        return tr("Horizontal/Vertical")
    return title


def is_swap_step(step):
    """FreeCAD swapped a constraint for another in this step (the count stays the same)."""
    return (step or "").strip().lower() in SWAP_STEPS


# -- which culprits to name first -----------------------------------------------------------
def meaning_rank(c):
    """How much a constraint means to the user, for the order culprits are named in:
    dimensions and Fix first, then directions (Horizontal/Vertical), then relations
    (Parallel, Equal...), and the joins (Coincident) last: almost every conflict runs through
    a few corners, which says little."""
    kind = c.get("type", "")
    if kind in DIMENSIONS or kind == "Block":
        return 0
    if kind in ("Horizontal", "Vertical"):
        return 1
    if kind in ("Coincident", "PointOnObject"):
        return 3
    if kind == "InternalAlignment":
        return 4
    return 2


def order_culprits(items):
    """Culprits (constraint dicts) in the order they are named: by meaning, then by their
    place in the sketch."""
    return sorted(items, key=lambda c: (meaning_rank(c), c.get("index", 0)))


def join_list(texts, limit=3):
    """["a", "b", "c", "d"] -> "a, b, c and 1 more"."""
    texts = [t for t in texts if t]
    if not texts:
        return ""
    if len(texts) > limit:
        return trn(
            "{names} and {n} more",
            "{names} and {n} more",
            len(texts) - limit,
            names=tjoin(", ", texts[:limit]),
        )
    if len(texts) == 1:
        return texts[0]
    return tr("{names} and {last}", names=tjoin(", ", texts[:-1]), last=texts[-1])


def culprit_list(items, names, kinds=None, limit=3):
    """The culprits in words, most telling first, at most `limit` named. When the ones left
    over are all joins (Coincident), they are counted as such: "and 4 Coincidents"."""
    ordered = order_culprits(items)
    rest = ordered[limit:]
    if len(rest) > 1 and all(c.get("type") in ("Coincident", "PointOnObject") for c in rest):
        named = [describe(c, names, kinds) for c in ordered[:limit]]
        return trn(
            "{names} and {n} Coincident",
            "{names} and {n} Coincidents",
            len(rest),
            names=tjoin(", ", named),
        )
    return join_list([describe(c, names, kinds) for c in ordered], limit)


UNSEEN = tr("what holds a pattern's, an offset's or a text frame's curves in place")


def with_unseen(culprits_text):
    """The culprits' text with the unseen ties of a pattern, offset or text frame added."""
    if not culprits_text:
        return UNSEEN
    return tr("{names} and {last}", names=culprits_text, last=UNSEEN)


# -- the messages ------------------------------------------------------------------------------
SHOWN = " (highlighted in the sketch)"  # no-tr (the AI tools take it out of a message)


def refused_constraint(title, kind, culprits_text, count=1, partial=False):
    """A constraint tool's refusal. kind "conflict": it fights others; "redundant": the
    sketch already says it (`count` culprits make it so; `partial`: the search for them was
    cut short on a big sketch, so they are only some of the reason)."""
    if kind == "conflict":
        if culprits_text:
            return tr(
                "{title}: not added, it conflicts with {culprits} (highlighted in the sketch).",
                title=title,
                culprits=culprits_text,
            )
        return tr("{title}: not added, it does not fit the sketch's other constraints.", title=title)
    if culprits_text and partial:
        return tr(
            "{title}: not added, it is so already ({culprits}, among others; highlighted in the sketch).",
            title=title,
            culprits=culprits_text,
        )
    if culprits_text:
        return trn(
            "{title}: not added, {culprits} already makes it so (highlighted in the sketch).",
            "{title}: not added, {culprits} already make it so (highlighted in the sketch).",
            count,
            title=title,
            culprits=culprits_text,
        )
    return tr("{title}: not added, it is so already.", title=title)


def refused_unmet(title, neighbours_text):
    """A constraint the solver finds no way to meet, and cannot say what stops it (a
    Parallel between a Horizontal and a Vertical line): the constraints on the same curves
    are shown, as the place to look."""
    if neighbours_text:
        return (
            tr("{title}: not added, it cannot be met together with the other constraints on these "
            "curves ({constraints}; highlighted in the sketch).", title=title, constraints=neighbours_text)
        )
    return tr("{title}: not added, it does not fit the sketch's other constraints.", title=title)


def refused_partial(title, culprits_text):
    """A constraint that says something new, but part of it is said already by something
    that cannot simply be replaced (a dimension, a Fix): FreeCAD's solver takes neither."""
    if culprits_text:
        return (
            tr("{title}: not added, part of it is already said by {culprits} (highlighted in the sketch). "
            "Delete that first, then add {title} again.", title=title, culprits=culprits_text)
        )
    return (
        tr("{title}: not added, part of it is already said by the sketch's other constraints; the "
        "sketch solver cannot take both.", title=title)
    )


def driven_dimension(culprits_text, partial=False):
    """A dimension on a size the sketch already sets: it is added as a driven dimension."""
    if culprits_text and partial:
        return (
            tr("That size is already set by {culprits}, among others, (highlighted in the sketch): added as a "
            "driven dimension (it shows the size, it does not change it).", culprits=culprits_text)
        )
    if culprits_text:
        return (
            tr("That size is already set by {culprits} (highlighted in the sketch): added as a driven dimension "
            "(it shows the size, it does not change it).", culprits=culprits_text)
        )
    return (
        tr("That size is already set by other dimensions: added as a driven dimension "
        "(it shows the size, it does not change it).")
    )


def value_conflict(culprits_text):
    """A dimension's new value the sketch cannot take."""
    if culprits_text:
        return tr(
            "That value does not fit: it conflicts with {culprits} (highlighted in the sketch).",
            culprits=culprits_text,
        )
    return tr("That value does not fit the other dimensions and constraints of the sketch.")


# -- inferred constraints in priority order ------------------------------------------------------
def inference_rank(kind, first_pos=0, second_pos=0, lines=False, touching=True):
    """The strength of an inferred constraint: lower is tried first when not all of them fit.
    Coincident (and the other snaps of a point onto something), then concentric and tangent,
    then horizontal/vertical, collinear, perpendicular where the lines touch, and parallel
    and equal last (CADCraft's order, docs/fission180/dev/cadcraft-lessons.md). `lines`: both
    curves are lines (a line-line Tangent is Fusion's Collinear). A dimension among them is a
    length the user typed while drawing: it goes before every guess (an Angle can be a guess:
    the 45 degree snap)."""
    if kind in LENGTHS:
        return -1
    if kind == "Coincident":
        return 1 if (first_pos == 3 and second_pos == 3) else 0
    if kind in ("PointOnObject", "Symmetric"):
        return 0
    if kind == "Tangent":
        return 3 if lines else 1
    if kind in ("Horizontal", "Vertical", "Angle"):
        return 2
    if kind == "Perpendicular":
        return 4 if touching else 5
    if kind in ("Parallel", "Equal"):
        return 5
    return 6


def priority_order(items, rank):
    """`items` sorted by `rank(item)`, keeping their order within a rank (stable)."""
    return [item for _r, _i, item in sorted((rank(x), i, x) for i, x in enumerate(items))]


def add_in_order(items, rank, try_add):
    """Fallback when the inferred constraints did not all fit: try them one by one, strongest
    first; `try_add(item)` adds one and returns True when it fits (it removes it itself
    otherwise). Returns the items kept, in the order they were added."""
    kept = []
    for item in priority_order(items, rank):
        if try_add(item):
            kept.append(item)
    return kept


def keep_strongest(items, rank, drop, try_add):
    """When the inferred constraints did not all fit: the weakest are taken out one at a time
    until the sketch is clean (`drop(item)` takes one out and returns True when the sketch is
    clean now), then the ones taken out before the last are tried again, strongest first
    (`try_add(item)`: added and True when it fits, else it removes it itself). The last one
    taken out is not tried again: it did not fit beside every stronger one. So a weak guess
    never pushes out a strong one, and the usual case (one weak guess too many) costs one
    try. Returns the items kept, strongest first, or None when the sketch is not clean even
    with none of them (it was not before: the caller tries them one by one)."""
    remaining = priority_order(items, rank)
    dropped = []
    clean = False
    while remaining and not clean:
        item = remaining.pop()
        dropped.append(item)
        clean = drop(item)
    if not clean:
        return None
    dropped.pop()
    kept = list(remaining)
    for item in reversed(dropped):
        if try_add(item):
            kept.append(item)
    return kept


# -- fully constrained ---------------------------------------------------------------------------
def is_fully_constrained(curves, flagged, dof, conflicting, malformed, redundant, broken=False):
    """Fusion's padlock: the sketch has curves, nothing can move and nothing is wrong with
    it. `flagged` is FreeCAD's FullyConstrained (saved with the file; set only by a solve
    that succeeded, and left True when the sketch goes into conflict or the solver fails);
    `dof` is the solver's last count (0 before the first solve after opening a file). A
    sketch with redundant constraints gets no padlock: FreeCAD marks it as an error (Fusion
    never leaves one so); `broken`: its last recompute failed."""
    if curves <= 0 or conflicting or malformed or redundant or broken:
        return False
    if dof != 0:
        return False
    return bool(flagged)


def constraint_numbers(indices, limit=3):
    """"#100", "#3, #7", "#1, #2, #5 +4": constraints by their place in the sketch's list,
    counted from 0 (the AI's get_sketch numbers them so, and the timeline's messages)."""
    indices = sorted(indices)
    text = ", ".join("#%d" % i for i in indices[:limit])
    more = len(indices) - limit
    return text + (" +%d" % more if more > 0 else "")


def freedom_note(dof, locked, conflicting=False, redundant=False, malformed=False, partial=False,
                 failed=False):
    """The Sketch Palette's note: "Fully constrained", "2 left to define", "Redundant
    constraint #100". conflicting / redundant / malformed / partial (partly redundant): True,
    or the constraints' indexes (from 0, as get_sketch gives them: Luca, 2026-12-15, FreeCAD's
    own "Redundant constraints: (101)" counts from 1 and get_sketch said 100). Everything
    FreeCAD's own solver line says, in its order (2026-12-16: that line is hidden while the
    palette shows, so one numbering is on screen): conflicting, broken, redundant, partly
    redundant constraints, a solver that found no solution, then what is left to define (an
    empty sketch: nothing, as in Fusion; FreeCAD's line said "Empty sketch")."""
    for found, all_of_them, some in (
        (
            conflicting,
            tr("Conflicting constraints"),
            lambda n, which: trn(
                "Conflicting constraint {numbers}", "Conflicting constraints {numbers}", n, numbers=which
            ),
        ),
        (
            malformed,
            tr("Broken constraints"),
            lambda n, which: trn(
                "Broken constraint {numbers}", "Broken constraints {numbers}", n, numbers=which
            ),
        ),
        (
            redundant,
            tr("Redundant constraints"),
            lambda n, which: trn(
                "Redundant constraint {numbers}", "Redundant constraints {numbers}", n, numbers=which
            ),
        ),
        (
            partial,
            tr("Partly redundant constraints"),
            lambda n, which: trn(
                "Partly redundant constraint {numbers}",
                "Partly redundant constraints {numbers}",
                n,
                numbers=which,
            ),
        ),
    ):
        if not found:
            continue
        if found is True:
            return all_of_them
        found = list(found)
        return some(len(found), constraint_numbers(found))
    if failed:
        return tr("The solver found no solution")
    if locked:
        return tr("Fully constrained")
    if dof is None or dof <= 0:
        return ""
    return trn("{n} left to define", "{n} left to define", int(dof))


# -- Change Parameters checked on a trial ----------------------------------------------------------
def parameter_refusal(what, problems):
    """Why a parameter change was not applied. `what`: "width = 5 mm"; `problems`: [(step,
    reason)] of the steps that would break."""
    if not problems:
        return ""
    step, reason = problems[0]
    text = tr(
        "Not changed: with {change}, {step} would break: {reason}.",
        change=what,
        step=step,
        reason=reason.rstrip("."),
    )
    if len(problems) == 2:
        text = tjoin(" ", [text, tr("{step} would break too.", step=problems[1][0])])
    elif len(problems) > 2:
        more = trn(
            "{n} more step would break too.", "{n} more steps would break too.", len(problems) - 1
        )
        text = tjoin(" ", [text, more])
    return text


GEO_UNDEF = -2000  # FreeCAD's "no curve" in a constraint's First / Second


def is_offset(kind, first, second):
    """True for a horizontal or vertical distance between two different curves' points (or a
    point and the origin): a signed offset, where 0 only says the two are lined up, as the AI's
    create_sketch writes the place of a shape drawn at the origin ('g0.x' = 0). A curve's own
    width or height (both ends of one curve, or the curve alone) is a size."""
    return kind in ("DistanceX", "DistanceY") and second != GEO_UNDEF and first != second


def bad_size(kind, value, offset=False):
    """True when a dimension's value is no size at all: a length or radius of 0 or less, a
    horizontal or vertical distance of 0 (FreeCAD keeps those signed: the sign is their
    direction). Fusion refuses a dimension of 0 (Fission 180's dimension box too). `offset`
    (is_offset): a horizontal / vertical offset between two points, which may be 0."""
    if kind in ("Distance", "Radius", "Diameter"):
        return value <= 1e-7
    if kind in ("DistanceX", "DistanceY"):
        return not offset and abs(value) <= 1e-7
    return False


def bad_size_reason(c, names):
    """Why a sketch breaks when dimension `c` (a dict, see describe) has no size: "its radius
    'r' of Circle 1 would be -2 mm, and a size must be more than 0"."""
    kind, value = c.get("type"), _number(c.get("value") or 0.0)
    name = ("'%s'" % c["name"]) if c.get("name") else ""
    if not name and c.get("dimension"):
        name = "%s" % c["dimension"]  # what Change Parameters calls an unnamed one
    elif not name and c.get("index") is not None:
        name = "d%d" % (c["index"] + 1)
    owner = curve_name(c.get("first"), names)
    if name and owner:
        if kind == "Radius":
            return tr(
                "its radius {name} of {curve} would be {value} mm, and a size must be more than 0",
                name=name,
                curve=owner,
                value=value,
            )
        if kind == "Diameter":
            return tr(
                "its diameter {name} of {curve} would be {value} mm, and a size must be more than 0",
                name=name,
                curve=owner,
                value=value,
            )
        return tr(
            "its dimension {name} of {curve} would be {value} mm, and a size must be more than 0",
            name=name,
            curve=owner,
            value=value,
        )
    what = tr("radius") if kind == "Radius" else tr("diameter") if kind == "Diameter" else tr("dimension")
    if name:
        what = tfmt("{size} {name}", size=what, name=name)
    if owner:
        what = tr("{element} of {body}", element=what, body=owner)
    return tr(
        "its {size} would be {value} mm, and a size must be more than 0",
        size=what,
        value=value,
    )
