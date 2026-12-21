# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the AI's sketch tools look at before they ask FreeCAD (sketch_actions.py): is this the
kind of curve the constraint or dimension takes, does it have that point, are the two items two
different things. FreeCAD's solver takes many pairs that mean nothing (a circle equal to
itself, a "collinear" circle), says of others only that they do not fit "the other constraints"
of a sketch that has none, and ends the whole program for one of them (a Fix on the sketch's
own axis: the AI sketch hunt, 2026-12-21). Every refusal here says what to give instead."""

import re

from ..executor import UserError

TINY = 1e-6  # mm: a length or a size below this is none (FreeCAD calls 1e-7 the same place)
POS_NAMES = {0: "whole", 1: "start", 2: "end", 3: "center"}
X_AXIS, Y_AXIS = -1, -2

WORDS = {
    "LineSegment": "a line",
    "Circle": "a circle",
    "ArcOfCircle": "an arc",
    "Ellipse": "an ellipse",
    "ArcOfEllipse": "an elliptical arc",
    "BSplineCurve": "a spline",
    "Point": "a point",
    "ArcOfHyperbola": "a conic curve",
    "ArcOfParabola": "a conic curve",
}
POINTS = {  # the points a constraint can name on each kind of curve
    "LineSegment": (1, 2),
    "Circle": (3,),
    "ArcOfCircle": (1, 2, 3),
    "Ellipse": (3,),
    "ArcOfEllipse": (1, 2, 3),
    "BSplineCurve": (1, 2),
    "Point": (1,),
    "ArcOfHyperbola": (1, 2, 3),
    "ArcOfParabola": (1, 2, 3),
}
LINE = ("LineSegment",)
CIRCULAR = ("Circle", "ArcOfCircle")
ELLIPTIC = ("Ellipse", "ArcOfEllipse")
ROUND = CIRCULAR + ELLIPTIC
SPLINE = ("BSplineCurve",)


def kind_of(sketch, curve):
    """"LineSegment", "Circle"... of a curve index (the axes are lines)."""
    if curve < 0:
        return "LineSegment"
    return sketch.Geometry[curve].TypeId.replace("Part::Geom", "")


def said(sketch, curve):
    """"curve 3 (a circle)", "the sketch's x axis"."""
    if curve == X_AXIS:
        return "the sketch's x axis"
    if curve == Y_AXIS:
        return "the sketch's y axis"
    return "curve %d (%s)" % (curve, WORDS.get(kind_of(sketch, curve), "a curve"))


def said_item(sketch, ref):
    curve, pos = ref
    if curve == X_AXIS and pos == 1:
        return "the origin"
    if not pos or (curve >= 0 and kind_of(sketch, curve) == "Point"):
        return said(sketch, curve)
    return "the %s of %s" % (POS_NAMES[pos], said(sketch, curve))


def checked_ref(sketch, ref):
    """`ref` (curve, pos) when the curve has that point, a sketch point always as its one
    point (curve 4 "whole" and "center" are the point itself). Raises UserError."""
    curve, pos = ref
    kind = kind_of(sketch, curve)
    if curve < 0:
        if pos > 1 or (pos == 1 and curve == Y_AXIS):
            raise UserError(
                "The sketch's axes have no %s: the origin is curve -1 point start; leave point "
                "out for the axis itself." % POS_NAMES[pos]
            )
        return ref
    if kind == "Point":
        return (curve, 1)
    if pos and pos not in POINTS.get(kind, (1, 2, 3)):
        have = [POS_NAMES[p] for p in POINTS[kind]]
        raise UserError(
            "%s has no %s: give point %s, or leave point out for the curve itself."
            % (_capital(said(sketch, curve)), POS_NAMES[pos], " or ".join(have))
        )
    return ref


def _capital(text):
    return text[:1].upper() + text[1:]


def _two_things(sketch, what, refs):
    seen = []
    for ref in refs:
        if ref in seen:
            raise UserError(
                "%s needs different things: %s is given twice." % (what, said_item(sketch, ref))
            )
        seen.append(ref)


def _not_both_fixed(what, refs):
    if all(ref[0] < 0 for ref in refs):
        raise UserError(
            "%s: the sketch's axes and origin never move, so there is nothing to tie: give at "
            "least one curve of the sketch (0 or more)." % what
        )


def _whole(sketch, what, ref, also=()):
    """`ref` must be a whole curve (or the point `also`, which then means the curve)."""
    if ref[1] and ref[1] not in also:
        raise UserError(
            "%s takes whole curves: leave point out (%s was given)." % (what, said_item(sketch, ref))
        )
    return (ref[0], 0)


def _kinds(sketch, what, refs, allowed, takes):
    for ref in refs:
        if kind_of(sketch, ref[0]) not in allowed:
            raise UserError("%s takes %s: %s is not." % (what, takes, _bare(sketch, ref)))


def _bare(sketch, ref):
    return said(sketch, ref[0])


def constraint(sketch, kind, refs):
    """The items of a constraint, looked at (sketch_constraint). Returns them, a sketch point
    as its point. Raises UserError with what to give instead."""
    refs = [checked_ref(sketch, r) for r in refs]
    if kind in ("fix", "unfix"):
        (curve, pos), = refs
        if curve < 0:
            raise UserError(
                "%s: the sketch's axes and origin are always fixed. Give a curve of the sketch "
                "(0 or more)." % _capital(kind)
            )
        if kind_of(sketch, curve) == "Point":
            return [(curve, 0)]  # (a sketch point is fixed whole, as the SKETCH tab does)
        return refs
    if kind in ("horizontal", "vertical") and len(refs) == 1:
        curve, pos = refs[0]
        if curve < 0:
            raise UserError(
                "%s: the sketch's axes are horizontal and vertical already." % _capital(kind)
            )
        if kind_of(sketch, curve) not in LINE:
            raise UserError(
                "%s takes one line, or two points: %s is not a line." % (kind, said(sketch, curve))
                if not pos or kind_of(sketch, curve) == "Point"
                else "%s of a point needs a second point to line it up with." % kind
            )
        if pos:
            raise UserError(
                "%s of one item takes the whole line: leave point out, or give a second point to "
                "line %s up with." % (kind, said_item(sketch, refs[0]))
            )
        return refs
    _two_things(sketch, kind, refs)
    if kind in ("horizontal", "vertical"):
        if all(r[1] for r in refs):
            _not_both_fixed(kind, refs)
        return refs  # (one whole curve: _constraint says it needs two points)
    if kind in ("coincident", "point_on"):
        _not_both_fixed(kind, refs)
        if refs[0][0] == refs[1][0]:
            curve = said(sketch, refs[0][0])
            if refs[0][1] and refs[1][1]:
                raise UserError(
                    "%s: both points belong to %s, which would shrink to nothing. Give a point "
                    "of another curve." % (kind, curve)
                )
            raise UserError(
                "%s: that point belongs to %s itself. Give a point of another curve."
                % (kind, curve)
            )
        return refs
    if kind in ("parallel", "collinear"):
        refs = [_whole(sketch, kind, r) for r in refs]
        _kinds(sketch, kind, refs, LINE, "two lines")
        _two_things(sketch, kind, refs)
        _not_both_fixed(kind, refs)
        return refs
    if kind == "equal":
        refs = [_whole(sketch, kind, r) for r in refs]
        _two_things(sketch, kind, refs)
        for ref in refs:
            if ref[0] < 0:
                raise UserError("equal: the sketch's axes have no length. Give two curves.")
        found = [kind_of(sketch, r[0]) for r in refs]
        if not any(all(k in group for k in found) for group in (LINE, CIRCULAR, ELLIPTIC)):
            raise UserError(
                "equal takes two lines (the same length) or two circles or arcs (the same "
                "radius): %s and %s have no size to share."
                % (said(sketch, refs[0][0]), said(sketch, refs[1][0]))
            )
        return refs
    if kind == "concentric":
        refs = [_whole(sketch, kind, r, also=(3,)) for r in refs]
        _kinds(sketch, kind, refs, ROUND, "two circles, arcs or ellipses")
        _two_things(sketch, kind, refs)
        return refs
    if kind in ("tangent", "smooth", "perpendicular"):
        return _touching(sketch, kind, refs)
    if kind == "midpoint":
        return _midpoint(sketch, refs)
    if kind == "symmetric":
        return _symmetric(sketch, refs)
    if kind == "curvature":
        for ref in refs:
            if ref[0] < 0:
                raise UserError("curvature takes curves of the sketch, not its axes.")
        return refs
    return refs


def _touching(sketch, kind, refs):
    """Tangent, Smooth, Perpendicular: two whole curves, or curves joined at the ends given
    (an end first when only one is)."""
    _two_things(sketch, kind, refs)
    _not_both_fixed(kind, refs)
    if refs[0][0] == refs[1][0]:
        raise UserError(
            "%s needs two different curves: both items are %s."
            % (kind, said(sketch, refs[0][0]))
        )
    found = [kind_of(sketch, r[0]) for r in refs]
    for ref, k in zip(refs, found):
        if k == "Point":
            raise UserError(
                "%s takes two curves: %s has no direction." % (kind, said(sketch, ref[0]))
            )
        if ref[1] == 3 or (ref[1] and ref[0] < 0):
            raise UserError(
                "%s: %s has no direction. Leave point out, or give the start or end where the "
                "curves meet." % (kind, said_item(sketch, ref))
            )
    if kind != "perpendicular" and all(k in LINE for k in found):
        raise UserError(
            "%s: two lines cannot be tangent. Use collinear to put them on one line, or "
            "parallel." % kind
        )
    if refs[1][1] and not refs[0][1]:
        refs = [refs[1], refs[0]]  # (FreeCAD takes the end first)
    return refs


def _midpoint(sketch, refs):
    points = [r for r in refs if r[1]]
    if len(points) != 1:
        raise UserError(
            "midpoint takes one point (start, end or center) and one whole line or arc%s."
            % (": leave point out for the line" if len(points) == 2 else "")
        )
    point = points[0]
    curve = [r for r in refs if not r[1]][0]
    if curve[0] < 0:
        raise UserError("midpoint: the sketch's axes have no middle. Use coincident with the "
                        "origin (curve -1 point start).")
    _kinds(sketch, "midpoint", [curve], LINE + ("ArcOfCircle",), "a point and a line or arc")
    if point[0] == curve[0]:
        raise UserError(
            "midpoint: that point belongs to %s itself. Give a point of another curve."
            % said(sketch, curve[0])
        )
    return [point, curve]


def _symmetric(sketch, refs):
    first, second, about = refs
    _not_both_fixed("symmetric", refs[:2])
    if bool(first[1]) != bool(second[1]):
        raise UserError(
            "symmetric takes two points, or two whole curves of one kind, then the line they "
            "mirror about: %s and %s are not alike."
            % (said_item(sketch, first), said_item(sketch, second))
        )
    if first[1]:
        if not about[1]:
            _kinds(sketch, "symmetric", [about], LINE, "a line or a point to mirror about, third")
        return refs
    if first[0] < 0 or second[0] < 0:
        raise UserError("symmetric: the sketch's axes do not move: give one as the third item.")
    kinds = [kind_of(sketch, r[0]) for r in refs[:2]]
    if kinds[0] != kinds[1] or kinds[0] not in LINE + CIRCULAR:
        raise UserError(
            "symmetric takes two points, two lines, two circles or two arcs, then the line they "
            "mirror about: %s and %s do not mirror each other."
            % (said(sketch, first[0]), said(sketch, second[0]))
        )
    if about[1] or kind_of(sketch, about[0]) not in LINE:
        raise UserError(
            "symmetric: whole curves mirror about a line: %s is not one."
            % said_item(sketch, about)
        )
    if about[0] in (first[0], second[0]):
        raise UserError("symmetric: the line to mirror about cannot be one of the two mirrored.")
    return refs


def dimension(sketch, kind, refs):
    """The items of a dimension, looked at (sketch_dimension). Returns them, a point first.
    Raises UserError with what to give instead."""
    refs = [checked_ref(sketch, r) for r in refs]
    if kind in ("radius", "diameter"):
        ref = _whole(sketch, "A %s" % kind, refs[0], also=(1, 2, 3))
        if ref[0] < 0 or kind_of(sketch, ref[0]) not in CIRCULAR:
            what = said(sketch, ref[0])
            if ref[0] >= 0:
                what = "Curve %d is %s" % (ref[0], WORDS.get(kind_of(sketch, ref[0]), "a curve"))
                raise UserError(
                    "%s: a %s goes on a circle or an arc (get_sketch lists the curves with "
                    "their type)." % (what, kind)
                )
            raise UserError("A %s goes on a circle or an arc, not on %s." % (kind, what))
        return [ref]
    if kind == "angle":
        refs = [_whole(sketch, "An angle", r) if kind_of(sketch, r[0]) != "Point" else r
                for r in refs]
        if len(refs) == 1:
            curve = refs[0][0]
            if curve < 0 or kind_of(sketch, curve) not in LINE + ("ArcOfCircle",):
                raise UserError(
                    "An angle goes on one line (measured from the sketch's x axis), one arc (how "
                    "far it goes round) or between two lines: %s is none of them."
                    % said(sketch, curve)
                )
            return refs
        _kinds(sketch, "An angle of two items", refs, LINE, "two lines")
        _two_things(sketch, "An angle", refs)
        _not_both_fixed("An angle", refs)
        return refs
    if len(refs) == 1:
        curve, pos = refs[0]
        if curve < 0:
            raise UserError("The sketch's axes have no length: a %s goes on a line, or between "
                            "two items." % kind)
        name = kind_of(sketch, curve)
        if name not in LINE:
            raise UserError(
                "Curve %d is %s: a %s of one item is a line's length (a circle takes a "
                "diameter; give two items for a distance between points)."
                % (curve, WORDS.get(name, "a curve"), kind)
            )
        if pos:
            raise UserError(
                "A %s of one item takes the whole line: leave point out, or give a second item "
                "to measure to." % kind
            )
        return refs
    _two_things(sketch, "A %s" % kind, refs)
    _not_both_fixed("A %s" % kind, refs)
    if not refs[0][1] and refs[1][1]:
        refs = [refs[1], refs[0]]  # (from the point to the curve: the same distance)
    if not refs[0][1]:
        raise UserError(
            "A %s is measured from a point: give the first item a point (start, end or center), "
            'for example {"curve": %d, "point": "%s"}; the second may be a whole line.'
            % (kind, max(refs[0][0], refs[1][0]), _a_point(sketch, max(refs[0][0], refs[1][0])))
        )
    if refs[1][1]:
        return refs
    other = refs[1][0]
    if kind != "distance":
        raise UserError(
            "%s is measured between two points: give %s a point too (%s)."
            % (kind, said(sketch, other), "curve -1 point start is the origin"
               if other < 0 else "point %s" % _a_point(sketch, other))
        )
    if kind_of(sketch, other) not in LINE + CIRCULAR:
        raise UserError(
            "A distance goes from a point to another point, a line, a circle or an arc: %s has "
            "no such distance here. Give one of its points." % said(sketch, other)
        )
    if refs[0][0] == other:
        raise UserError(
            "That point belongs to %s itself: give a point of another curve%s."
            % (said(sketch, other), "" if kind_of(sketch, other) not in LINE
               else ", or the line alone for its length")
        )
    return refs


def _a_point(sketch, curve):
    if curve < 0:
        return "start"
    return POS_NAMES[POINTS.get(kind_of(sketch, curve), (1,))[0]]


def size(kind, value, arc=False):
    """A dimension's value, looked at. Raises UserError."""
    if kind in ("radius", "diameter", "distance") and value <= TINY:
        raise UserError("A %s must be more than 0." % kind)
    if kind == "angle":
        if arc and not 0.0 < value < 360.0:
            raise UserError("The angle of an arc must be above 0 and below 360 degrees.")
        if abs(value) >= 360.0:
            raise UserError(
                "An angle must be below 360 degrees (%g is more than one turn)." % value
            )


def with_indexes(sketch, text):
    """`text` with the index behind every curve it names: "Line 2" is the second line for a
    person, and the AI's tools count over every curve from 0: "Line 2 (curve 5)"."""
    from ... import sketch_explain_core

    names = sketch_explain_core.curve_names([g.TypeId for g in sketch.Geometry])
    index_of = {name: index for index, name in names.items()}
    words = sorted({name.rsplit(" ", 1)[0] for name in index_of}, key=len, reverse=True)
    if not words:
        return text

    def named(match):
        index = index_of.get(match.group(0))
        return match.group(0) if index is None else "%s (curve %d)" % (match.group(0), index)

    return re.sub(r"(?<!['\w])(?:%s) \d+\b(?!')(?! \(curve)" % "|".join(words), named, text)


def free_name(sketch, name, tool):
    """Raise UserError when a constraint of `sketch` is called `name` already (FreeCAD:
    "Duplicate constraint not allowed")."""
    for index, c in enumerate(sketch.Constraints):
        if c.Name == name:
            raise UserError(
                "%s has a dimension called %r already (constraint %d): give another name, or "
                "change that one with set_sketch_dimension." % (sketch.Name, name, index)
            )
