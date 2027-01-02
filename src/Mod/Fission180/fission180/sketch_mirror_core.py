# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of the sketch Mirror (sketch_mirror_tool.py), no FreeCAD: where a point lands
mirrored about a line, and which Symmetric / Equal constraints tie each mirrored copy to
its original (the same pairs FreeCAD's SketchObject::addSymmetric makes when asked for
symmetry constraints, which its Python binding cannot ask for)."""

import math
from .i18n import tfmt, tjoin, tr, trn

LINE = "Part::GeomLineSegment"
CIRCLE = "Part::GeomCircle"
ELLIPSE = "Part::GeomEllipse"
ARCS = (
    "Part::GeomArcOfCircle",
    "Part::GeomArcOfEllipse",
    "Part::GeomArcOfHyperbola",
    "Part::GeomArcOfParabola",
)
ARC = "Part::GeomArcOfCircle"
ELLIPSES = (ELLIPSE, "Part::GeomArcOfEllipse")
POINT = "Part::GeomPoint"
START, END, MID = 1, 2, 3


def reflect(p, a, b):
    """The point p mirrored about the line through a and b (2D tuples)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n2 = dx * dx + dy * dy
    if n2 < 1e-24:
        return (2 * a[0] - p[0], 2 * a[1] - p[1])  # a point: mirrored through it
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n2
    fx, fy = a[0] + dx * t, a[1] + dy * t
    return (2 * fx - p[0], 2 * fy - p[1])


def reflect_all(points, a, b):
    return [reflect(p, a, b) for p in points]


def inverted(orig_start, new_start, new_end, a, b, tol=1e-6):
    """True when the mirror of the original's start is the copy's end (FreeCAD's
    isStartEndInverted: arcs always swap, lines keep their order)."""
    m = reflect(orig_start, a, b)
    d_start = (m[0] - new_start[0]) ** 2 + (m[1] - new_start[1]) ** 2
    d_end = (m[0] - new_end[0]) ** 2 + (m[1] - new_end[1]) ** 2
    return d_end + tol < d_start


def ties(kind, orig, new, swapped, aligned=False):
    """[(type, first, first_pos, second, second_pos)] tying the copy `new` to `orig`:
    Symmetric (about the mirror line, added by the caller) or Equal. As FreeCAD: lines by
    both ends (not the axes of an ellipse: `aligned`), circles and ellipses by the centre
    and Equal, arcs by both ends and Equal, points by themselves (not a spline's knots);
    a spline is tied by its control circles."""
    if kind == LINE:
        if aligned:
            return []
        return [
            ("Symmetric", orig, START, new, END if swapped else START),
            ("Symmetric", orig, END, new, START if swapped else END),
        ]
    if kind in (CIRCLE, ELLIPSE):
        return [("Equal", orig, 0, new, 0), ("Symmetric", orig, MID, new, MID)]
    if kind in ARCS:
        return [
            ("Equal", orig, 0, new, 0),
            ("Symmetric", orig, START, new, END if swapped else START),
            ("Symmetric", orig, END, new, START if swapped else END),
        ]
    if kind == POINT and not aligned:
        return [("Symmetric", orig, START, new, START)]
    return []


ON_LINE_MM = 0.1  # an end this near the mirror line was meant to be on it...
ON_LINE_SHARE = 0.05  # ...unless the curve itself is tiny: then this share of its length


def on_line_tolerance(length):
    """How near the mirror line an end point of a curve of that length must be to count as
    lying ON it (the book parity report: mirrored end points on the mirror line were left
    two thousandths of an inch from their originals, and the profile did not close)."""
    return max(1e-7, min(ON_LINE_MM, ON_LINE_SHARE * float(length)))


def line_distance(p, a, b):
    """Distance of the point p from the (endless) line through a and b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    if n < 1e-12:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    return abs(dx * (p[1] - a[1]) - dy * (p[0] - a[0])) / n


# -- a copy that would land on a curve already there (Luca's sketch, 2026-12-15: a line across
# the centreline, (50,0)-(100,0) about x = 75, came back as its own twin; curves already
# mirrored came back as twins of their counterparts, a real copy on a construction one) -------
TWIN_MM = 1e-3  # a copy this near a curve is that curve...
TWIN_SHARE = 0.05  # ...unless the curve is tiny: then this share of its size


def shape_of(kind, ends=(), centre=None, radius=None, mid=None):
    """What says where a curve is, for twin_of: its kind, its end points (any order), the
    centre and radius of an arc or circle, a point in the middle of an arc (an arc and the
    rest of its circle have the same ends)."""
    return (
        kind,
        tuple(tuple(p) for p in ends),
        centre and tuple(centre),
        radius,
        mid and tuple(mid),
    )


def reflect_shape(shape, a, b):
    """The shape mirrored about the line through a and b."""
    kind, ends, centre, radius, mid = shape
    return (
        kind,
        tuple(reflect(p, a, b) for p in ends),
        reflect(centre, a, b) if centre is not None else None,
        radius,
        reflect(mid, a, b) if mid is not None else None,
    )


def _size(shape):
    kind, ends, _centre, radius, _mid = shape
    if len(ends) == 2:
        return math.hypot(ends[0][0] - ends[1][0], ends[0][1] - ends[1][1])
    return 2.0 * radius if radius else 0.0


def twin_tolerance(shape):
    size = _size(shape)
    return max(1e-7, min(TWIN_MM, TWIN_SHARE * size)) if size > 0 else TWIN_MM


def same_shape(s1, s2, tol=None):
    """True when the two shapes are one curve at one place (a line either way round)."""
    if s1[0] != s2[0]:
        return False
    if tol is None:
        tol = min(twin_tolerance(s1), twin_tolerance(s2))

    def close(p, q):
        if p is None or q is None:
            return p is q
        return math.hypot(p[0] - q[0], p[1] - q[1]) <= tol

    _k1, e1, c1, r1, m1 = s1
    _k2, e2, c2, r2, m2 = s2
    if len(e1) != len(e2):
        return False
    if len(e1) == 2:
        same = close(e1[0], e2[0]) and close(e1[1], e2[1])
        if not (same or (close(e1[0], e2[1]) and close(e1[1], e2[0]))):
            return False
    elif len(e1) == 1 and not close(e1[0], e2[0]):
        return False
    if (r1 is None) != (r2 is None) or (r1 is not None and abs(r1 - r2) > tol):
        return False
    return close(c1, c2) and close(m1, m2)


ON_LINE = "OnLine"  # self_ties: a point held on the mirror line (PointOnObject)


def self_ties(kind, geo, along=False):
    """[(type, first, first_pos, second, second_pos)] that keep a curve which is its own
    mirror image symmetric about the mirror line (no copy is made of it): a line's or an
    arc's two ends Symmetric to each other; a line lying along the mirror line (`along`), a
    circle's centre, a point: on the line (ON_LINE)."""
    if kind == LINE and along:
        return [(ON_LINE, geo, START, None, None), (ON_LINE, geo, END, None, None)]
    if kind == LINE or kind in ARCS:
        return [("Symmetric", geo, START, geo, END)]
    if kind in (CIRCLE, ELLIPSE):
        return [(ON_LINE, geo, MID, None, None)]
    if kind == POINT:
        return [(ON_LINE, geo, START, None, None)]
    return []


def twin_of(shape, a, b, others):
    """The key of the curve among `others` ({key: shape}) on which the mirror image of
    `shape` about the line a-b lands (the curve itself when it is its own image), or None."""
    image = reflect_shape(shape, a, b)
    for key, other in others.items():
        if same_shape(image, other):
            return key
    return None


# -- tying a curve to the curve its mirror image lands on (sketch_mirror_link.py) -----------------
# 0.1.0-beta.4.4.2's check: the left side of a rectangle mirrored about its centre line made no
# copy (the right side is its image) but tied nothing: a Symmetric of two corners on a level
# line says the line is level a second time (redundant beside its Horizontal), and was dropped.
MIN_SLANT = 0.05  # sine of the angle (about 3 degrees) a line must make with the mirror line


def slant(p, q, a, b):
    """|sine| of the angle between the line p-q and the mirror line a-b (0: parallel)."""
    ux, uy = q[0] - p[0], q[1] - p[1]
    vx, vy = b[0] - a[0], b[1] - a[1]
    nu, nv = math.hypot(ux, uy), math.hypot(vx, vy)
    if nu < 1e-12 or nv < 1e-12:
        return 0.0
    return abs(ux * vy - uy * vx) / (nu * nv)


def alternatives(kind, orig, there, aligned=False, slanted=1.0):
    """Ties tried after the Symmetric ones of a curve whose mirror image is another curve
    already there (orig != there): they hold what a Symmetric that does not fit would have
    held. A line: Equal (its length: with one pair of ends Symmetric and the other two on a
    line square to the mirror line, the other pair is mirrored too). Not for a line along
    the mirror line (`slanted`: slant() of the line under MIN_SLANT): there an Equal holds
    nothing across the line (a line twice as far off is as long), and FreeCAD's solver
    still counts it as a tie (0.1.0-beta.4.4.2's outline: one degree of freedom too many
    went). Arcs and circles have their Equal in ties() already."""
    if kind == LINE and orig != there and not aligned and slanted >= MIN_SLANT:
        return [("Equal", orig, 0, there, 0)]
    return []


SUBSTITUTABLE = ("Horizontal", "Vertical", "Parallel", "Perpendicular")


def substitution_order(candidates):
    """The order in which constraints are tried to make room for a Symmetric that says
    part of what they say (FreeCAD's constraint substitution): candidates are (index, kind,
    joins_both, on_line) with joins_both True for a constraint on a curve that runs between
    the two mirrored points (a rectangle's top for its two top corners), on_line True for one
    on the mirror line itself. Only SUBSTITUTABLE kinds, never one on the mirror line (the
    line the user drew stays as drawn); those joining both points first, then by index."""
    usable = [c for c in candidates if c[1] in SUBSTITUTABLE and not c[3]]
    return [c[0] for c in sorted(usable, key=lambda c: (not c[2], c[0]))]


# the constraints a mirror ties or takes out, for a note
CONSTRAINT_NAMES = {
    "Symmetric": tr("Symmetric"),
    "Equal": tr("Equal"),
    "Coincident": tr("Coincident"),
    "PointOnObject": tr("PointOnObject"),
    "Horizontal": tr("Horizontal"),
    "Vertical": tr("Vertical"),
    "Parallel": tr("Parallel"),
    "Perpendicular": tr("Perpendicular"),
}


def link_words(before, target, after, kept, replaced):
    """What tying the curves that were already there did, in words (no curve numbers: the
    caller says which curves): before / target / after are the sketch's degrees of freedom
    before, with every tie (redundant ones counted once) and now; kept: the kinds of the
    ties kept; replaced: the kinds of the constraints a tie took the place of."""
    if target is None or before is None or after is None:
        return tr("nothing to tie")
    if target >= before:
        return tr("already held symmetric by the sketch's own constraints (nothing to tie)")
    if after >= before:
        return tr("could not be tied: every tie would repeat or fight what the sketch says")
    counts = {}
    for kind in kept:
        counts[kind] = counts.get(kind, 0) + 1
    ties = []
    for kind in ("Symmetric", "Equal", "Coincident", "PointOnObject"):
        if counts.get(kind):
            name = CONSTRAINT_NAMES[kind]
            ties.append(name if counts[kind] == 1 else tfmt("{name} x{count}", name=name, count=counts[kind]))
    if ties:
        said = [tr("tied symmetric ({constraints})", constraints=tjoin(", ", ties))]
    else:
        said = [tr("tied symmetric")]
    if replaced:
        names = [CONSTRAINT_NAMES.get(kind, kind) for kind in sorted(set(replaced))]
        said.append(
            trn(
                "a {constraints} that would now say the same twice was taken out",
                "{n} constraints ({constraints}) that would now say the same twice were taken out",
                len(replaced),
                constraints=tjoin(", ", names),
            )
        )
    if after > target:
        said.append(
            tr("{count} degree(s) of freedom of the mirror could not be tied", count=after - target)
        )
    return tjoin("; ", said)


def _numbers(curves):
    curves = sorted(curves)
    return "%s %s" % ("curve" if len(curves) == 1 else "curves", ", ".join(str(g) for g in curves))


def landed_text(landed, words, numbers=False):
    """The note on the curves whose mirror image was there already ({curve: the curve its
    image is}, itself for a curve that is its own image) and what tying them did (`words`,
    link_words). With the curve numbers (from 0, as the AI's get_sketch gives them) for the
    AI; without them (the user sees no numbers) for the note by the pointer."""
    others = sorted((g, t) for g, t in landed.items() if g != t)
    selves = sorted(g for g, t in landed.items() if g == t)
    parts = []
    if numbers:  # (for the AI: English)
        # no-tr: begin
        if others:
            parts.append(
                "%s already there (the mirror image%s of %s)"
                % (
                    _numbers([t for _g, t in others]) + (" was" if len(others) == 1 else " were"),
                    "" if len(others) == 1 else "s",
                    _numbers([g for g, _t in others]),
                )
            )
        if selves:
            own = "is its own mirror image" if len(selves) == 1 else "are their own mirror images"
            parts.append("%s %s" % (_numbers(selves), own))
        head = " and ".join(parts)
        return "%s, so no copy was made: %s." % (head[:1].upper() + head[1:], words)
        # no-tr: end
    if others:
        parts.append(
            trn(
                "The mirror image of {n} curve was already there",
                "The mirror image of {n} curves was already there",
                len(others),
            )
        )
    if selves:
        parts.append(
            trn("{n} curve is its own mirror image", "{n} curves are their own mirror images", len(selves))
        )
    if len(parts) == 2:
        return tr(
            "{already_there} and {own_images}, so no copy was made: {ties}.",
            already_there=parts[0],
            own_images=parts[1],
            ties=words,
        )
    return tr("{reason}, so no copy was made: {ties}.", reason=tjoin("", parts), ties=words)


KEPT = ("InternalAlignment", "Coincident")
# what a copy may say among its own curves: still true mirrored (a Horizontal need not be)
OWN = ("Tangent", "Perpendicular", "Parallel", "Equal", "PointOnObject")


def says_itself(refs, kind, new_ids):
    """The copied constraint `kind` on the curves `refs` is about the copies alone."""
    return kind in OWN and all(g in new_ids for g in refs)


def full_ties(pairs, axes, turned=(), joined=()):
    """Ties (as `ties` gives them) tried first where the usual ones do not hold the copies, or
    say something twice (sketch_mirror_link.choose). pairs: [(kind, orig, copy)]; axes:
    {ellipse: (long axis line, short axis line)}; turned: the ellipses whose copy's long axis
    line runs the other way; joined: the copies that say something among themselves (an arc on
    its own is held best by its two ends: the usual ties). The centres; an ellipse by its centre, one
    end of its long axis and the length of its short one (Equal of two ellipses says nothing
    about their direction); the radii. (Half a circle's Equal radius says nothing the solver
    can use beside its two ends: its centre does.)"""
    out, radii = [], []
    for kind, orig, new in pairs:
        if kind in ARCS and new not in joined:
            continue
        if kind in (CIRCLE, ELLIPSE) or kind in ARCS:
            out.append(("Symmetric", orig, MID, new, MID))
        if kind in (CIRCLE, ARC):
            radii.append(("Equal", orig, 0, new, 0))
    for kind, orig, new in pairs:
        if orig in axes and new in axes:
            end = START if orig in turned else END
            out.append(("Symmetric", axes[orig][0], END, axes[new][0], end))
            out.append(("Equal", axes[orig][1], 0, axes[new][1], 0))
    return out + radii


def copied_constraints(before, after_types, new_ids):
    """Indices (from `before`, the constraint count before the mirror) of the constraints
    FreeCAD copied onto the copies that go: the symmetry ties hold the copies instead
    (FreeCAD drops them too when it adds symmetry constraints). Kept: InternalAlignment (a
    spline's control circles) and Coincident (the copies' corners stay joined, for Trim,
    Fillet and chain selection; a tie they make redundant is not added).
    after_types: [(type, first, second)] of every constraint after the mirror."""
    new = set(new_ids)
    out = []
    for index in range(before, len(after_types)):
        kind, first, second = after_types[index]
        if kind in KEPT:
            continue
        if first in new or second in new:
            out.append(index)
    return out


# -- box selection (Fusion: left to right takes what is fully inside, right to left what the
# box touches); in screen pixels, so it is the box the user sees -----------------------------
def _inside(p, box):
    x0, y0, x1, y1 = box
    return x0 <= p[0] <= x1 and y0 <= p[1] <= y1


def _segments_cross(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0)


def boxed(polylines, start, end):
    """The keys of the polylines {key: [screen points]} the box from `start` to `end` (screen
    pixels) takes: dragged left to right (window) the ones fully inside, right to left
    (crossing) the ones it touches. A point off the view (None) is outside."""
    box = (
        min(start[0], end[0]),
        min(start[1], end[1]),
        max(start[0], end[0]),
        max(start[1], end[1]),
    )
    window = end[0] >= start[0]
    x0, y0, x1, y1 = box
    edges = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    out = []
    for key, points in polylines.items():
        if not points:
            continue
        if window:
            if all(p is not None and _inside(p, box) for p in points):
                out.append(key)
            continue
        seen = [p for p in points if p is not None]
        if any(_inside(p, box) for p in seen):
            out.append(key)
            continue
        hit = False
        for a, b in zip(points, points[1:]):
            if a is None or b is None:
                continue
            if any(_segments_cross(a, b, c, d) for c, d in edges):
                hit = True
                break
        if hit:
            out.append(key)
    return out
