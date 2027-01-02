# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's sketch Fillet (SKETCH > MODIFY > Fillet) with its FILLET panel, on Fission 180's
own drawing handler (sketch_draw.DrawTool), for lines, arcs and circles in any pair.

Luca, 2026-11-10: "sketch fillet just goes the second you touch a corner. it follows your
mouse. Why? theres zero control that way ... all the tools should have some sort of dialogue
box that displays the numbers of the operation. and there should be a button to finish that
operation." The pointer no longer sizes the radius; the tool works as Move/Copy and Mirror:

- Corners: a click on a corner (a sketch point where two lines or arcs end) adds it, a
  click on a picked corner drops it; or click two curves (on the parts that stay: two
  lines, two arcs, a line and an arc or circle), the same two again drop that corner. Any
  number of corners, all with one radius (Fusion fillets every corner picked before OK and
  keeps them equal). Corners selected before the command are taken. A corner under the
  pointer lights up with the arc it would get and the snap dot on it; a picked one under the
  pointer shows red (a click drops it).
- The FILLET panel (at the top of the sketch panel): Corners (how many, x drops them all),
  Radius, a note when a radius is held at the largest that fits, OK and Cancel.
- The radius: it starts at the last fillet's (when it fits) or a fifth of the shorter curve
  of the first corner. A blue arrow on the first corner's arc drags it (the arc follows the
  arrow); a number typed over the sketch goes into the R box by the arrow (Tab or Enter takes
  it), or type it in the panel. The arcs show (blue) as they will be made. Where the arrow
  lies over a corner (a small feature: on a 4 mm tab it points across the tab at the next
  corner) the corner wins, as in other CAD programs: it lights up and a click picks or drops
  it (2026-12-16; the click grabbed the arrow before); elsewhere the arrow is grabbed.
- OK, Enter or OK in the right-click menu makes them, one undo step "Fillet"; Cancel or Esc
  makes nothing. The tool then ends: no preview, arrow or box is left.
- A radius past what the curves can take stops at the largest that fits (Luca,
  2026-10-21; Fusion refuses it: value_limits.py), for every corner and for two corners
  sharing a line (exact: R2 at both ends of a 4 mm side is R2, the arcs meet in its middle;
  2026-12-15, it kept 1 % back before and left stubs); the panel and the text by the
  pointer say so. A radius that fits is made exactly as asked.
- A line a fillet uses up goes (sketch_used_up: no construction "leg" is left, as in
  Fusion), also one with no Horizontal / Vertical (an AI polyline, 2026-12-16), unless saying
  what it held needs it (parallel to another line...): the pointer and the AI's answer say why.
- The radius asked for drives (2026-12-16: R2 on the four corners of Luca's 4 mm tab uses its
  sides up, and the sides' dimensions then said the radius again: the AI refused it as
  "conflicting", OK left the radius redundant). One Radius, the other arcs Equal to it; a
  dimension they now fix becomes a reference, shown with its value (Fusion's driven
  dimension), and the pointer and the AI's answer name it (sketch_used_up.let_drive). Only
  when no dimension gives way does an Equal go or the radius become a reference; and when the
  radius was held at the largest that fits (more was typed), the sketch's dimensions keep
  driving and the radius follows them (a reference), as before.

FreeCAD's own sketch fillet makes each arc and trims (SketchObject::fillet: the same rule as
the preview, sketch_fillet_core.py); a corner of two lines keeps its old point as a
construction point with the constraints that were on it, as FreeCAD's fillet tool does (a
horizontal / vertical dimension of one of the lines itself is first measured from the line's
start to its end, keep_directions: FreeCAD's fillet turned it round at the line's start and
the shape flipped over, 2026-12-15). A line and an arc (or two arcs) joined at the corner:
FreeCAD's fillet drops the line's own length / X / Y dimension and the dimensions to the
corner; they are measured from the old corner point instead (a construction point on both,
as the chamfer of a line and an arc keeps), so nothing moves (hold_corner_dimensions,
2026-12-15). It also dropped what tied the corner to another point or curve (Coincident with
the origin, PointOnObject on another line, a point-to-point Horizontal / Vertical,
Symmetric): a D pinned at its corner came loose, 2 more degrees of freedom; those ties are now
on the old corner point too, as FreeCAD's fillet of two lines keeps them on its corner point
(2026-12-16; Fusion keeps them on its virtual corner). A corner of two lines joined only
through another point (both ends Coincident with the origin) got that tie twice on FreeCAD's
corner point, redundant: one goes (drop_repeated_ties). A corner of a line and an arc is
picked with points next to it, not the curves' middles
(corner_refs: a middle could pick the line's other crossing with the arc's circle). Curves
joined at both ends (a D, a crescent, a lens) are rounded at either corner, as in Fusion
(2026-12-16): FreeCAD's fillet takes the first joint it finds, start to start first, so the
curves are given to it in the order that finds the corner asked for, and when they start
together and end together one start is moved off the joint for the fillet (part_starts); its
arc is put where the preview showed it if FreeCAD put it elsewhere (settle: a lens of two equal
arcs), and a clockwise arc is first turned anticlockwise (anticlockwise). The
first arc gets a Radius dimension, the others are Equal to it. FreeCAD's own fillet tool
picks through FreeCAD's preselection, which never registered a click on CI's virtual screen
(CI #123-#126): this tool computes its picks itself.
Never lets an exception out (warn() and carry on).
"""

import math

import FreeCAD as App

from . import handle_look_core, log, sketch_equal_sides, sketch_solved, sketch_used_up, value_limits, warn
from . import sketch_draw as draw
from . import sketch_fillet_core as core
from .sketch_draw import LENGTH, Field
from .sketch_geometry import set_geometry
from .sketch_move_tool import _ACTIVE, ToolPanel
from .i18n import tjoin, tr, trn

LINE = "Part::GeomLineSegment"
ARC = "Part::GeomArcOfCircle"
CIRCLE = "Part::GeomCircle"
POINT = "Part::GeomPoint"
BSPLINE = "Part::GeomBSplineCurve"
# (a spline with a line or arc since 2026-12-18: sketch_spline_edit.fillet)
KINDS = (LINE, ARC, CIRCLE, BSPLINE)



def _xy(v):
    return (v.x, v.y)


def curve_of(geometry):
    """The sketch geometry as sketch_fillet_core's curve tuple, or None."""
    kind = geometry.TypeId
    if kind == LINE:
        return ("line", _xy(geometry.StartPoint), _xy(geometry.EndPoint))
    if kind == ARC:
        c = geometry.Center
        s, e = geometry.StartPoint, geometry.EndPoint
        if geometry.Axis.z < 0:  # a clockwise arc (mirrored, imported): anticlockwise from its end
            s, e = e, s
        return (
            "arc",
            _xy(c),
            geometry.Radius,
            math.atan2(s.y - c.y, s.x - c.x),
            math.atan2(e.y - c.y, e.x - c.x),
        )
    if kind == CIRCLE:
        return ("circle", _xy(geometry.Center), geometry.Radius)
    if kind == BSPLINE:
        if geometry.isPeriodic():
            return None
        return (
            "spline",
            geometry.Degree,
            tuple(_xy(p) for p in geometry.getPoles()),
            tuple(geometry.getKnots()),
            tuple(geometry.getMultiplicities()),
            tuple(geometry.getWeights()),
        )
    return None


def _cut_end(sketch, geo, joint):
    """(the end of curve `geo` that FreeCAD's fillet tied to the fillet arc / chamfer line
    `joint`, i.e. the end it cut back; the end of `joint` there), or (None, None)."""
    for c in sketch.Constraints:
        refs = ((c.First, c.FirstPos), (c.Second, c.SecondPos))
        mine = [pos for g, pos in refs if g == geo and pos in (1, 2)]
        theirs = [pos for g, pos in refs if g == joint and pos in (1, 2)]
        if mine and theirs:
            return mine[0], theirs[0]
    return None, None


def _end_point(geometry, pos):
    return geometry.StartPoint if pos == 1 else geometry.EndPoint


def _with_end(geometry, pos, point):
    """A copy of a line or arc with its end `pos` (1 start, 2 end) moved to `point` (an arc
    keeps its circle: its range changes)."""
    g = geometry.copy()
    v = App.Vector(point[0], point[1], 0)
    if g.TypeId == LINE:
        if pos == 1:
            g.StartPoint = v
        else:
            g.EndPoint = v
        return g
    u = g.parameter(v)
    first, last = g.FirstParameter, g.LastParameter
    if pos == 1:
        first = u
        while first >= last:
            first -= 2 * math.pi
    else:
        last = u
        while last <= first:
            last += 2 * math.pi
    g.setParameterRange(first, last)
    return g


def _joint(starts_at, ends_at, centre_radius):
    """The fillet arc (centre_radius: (centre, radius)) or chamfer line from `starts_at` to
    `ends_at` (its start and end as FreeCAD made them), or None when the arc would turn the
    other way round (then the solver places it)."""
    import Part

    s = App.Vector(starts_at[0], starts_at[1], 0)
    e = App.Vector(ends_at[0], ends_at[1], 0)
    if centre_radius is None:
        return Part.LineSegment(s, e)
    (cx, cy), radius = centre_radius
    a = math.atan2(s.y - cy, s.x - cx)
    b = math.atan2(e.y - cy, e.x - cx)
    while b <= a:
        b += 2 * math.pi
    if b - a > math.pi + 1e-6:  # FreeCAD's fillet arcs turn the short way, anticlockwise
        return None
    circle = Part.Circle(App.Vector(cx, cy, 0), App.Vector(0, 0, 1), radius)
    return Part.ArcOfCircle(circle, a, b)


def keep_directions(sketch, lines):
    """Before FreeCAD's fillet (or chamfer) of two lines: a horizontal / vertical dimension of
    one of them said of the line itself (DistanceX / DistanceY, the line alone) is measured
    from its start to its end instead, in place (value, name, formula unchanged; the same
    meaning). FreeCAD's fillet (SketchObject::transferFilletConstraints) rewrites such a
    dimension as "the line's far end to the old corner", which reverses it when the corner is
    the line's start: the solver then flipped the shape (2026-12-15: a rectangle's right side
    went from y = 20 to y = -20). Measured point to point, the fillet moves its corner end to
    the corner point and the direction stays. A dimension of the length (Distance) has no
    direction: FreeCAD's rewrite keeps it. Returns how many changed."""
    return sketch_used_up.lengths_point_to_point(sketch, lines, sketch_used_up.AXIS_LENGTHS)


def give_back(sketch, picks, whole, joint, targets, originals, corner_point=None, arc=None):
    """The curves of `picks` the fillet / chamfer takes whole (`whole`: a flag each) are given
    back whole as construction geometry, with every constraint they had, and `joint` (the
    fillet arc, tangent to them; the chamfer line) ends at their far end: no sliver of them
    is left (Luca's limits, 2026-10-21: "chamfer something to the max"); the caller then
    removes such a line where it can (sketch_used_up.dissolve_all: Fusion leaves no
    construction lines). FreeCAD's fillet first cut them back only part of the way (a curve
    cut to nothing breaks its corner constraints); here every curve is put where it ends up
    (`targets`: where the joint meets each pick; `originals`: the picks as they were; `arc`:
    (centre, radius) of the fillet arc, None for a chamfer line), so the solver moves nothing
    (in a sketch with free curves it otherwise dragged them away). The old corner stays: `corner_point` (two lines:
    FreeCAD's construction point, on both) or the curve's own end there, kept on the other
    curve. Raises RuntimeError when FreeCAD's tie at a cut end is missing (the caller's
    transaction is then aborted). Returns {curve given back: its far end}."""
    import Sketcher

    ends = {geo: _cut_end(sketch, geo, joint) for geo in picks}
    if any(cut is None for cut, _j in ends.values()):
        raise RuntimeError("FreeCAD's fillet left a curve without its tie")  # no-tr
    taken = [geo for geo, flag in zip(picks, whole) if flag]
    for geo in taken:
        cut = ends[geo][0]
        for index in range(len(sketch.Constraints) - 1, -1, -1):
            c = sketch.Constraints[index]
            refs = ((c.First, c.FirstPos), (c.Second, c.SecondPos), (c.Third, c.ThirdPos))
            on_corner = (
                corner_point is not None
                and c.Type == "PointOnObject"
                and c.First == corner_point
                and c.Second == geo
            )
            if (geo, cut) in refs or on_corner:
                sketch.delConstraint(index, True)  # the tie at the cut end; the corner on it
    changes = {}
    at = {}  # joint end -> where it goes
    for geo in picks:
        cut, joint_end = ends[geo]
        at[joint_end] = targets[geo]
        if geo in taken:
            changes[geo] = originals[geo]
        else:
            changes[geo] = _with_end(sketch.Geometry[geo], cut, targets[geo])
    if set(at) == {1, 2}:
        made = _joint(at[1], at[2], arc)
        if made is not None:
            changes[joint] = made
    set_geometry(sketch, changes)
    added = []
    for geo in taken:
        cut, joint_end = ends[geo]
        if corner_point is not None:
            added.append(Sketcher.Constraint("Coincident", corner_point, 1, geo, cut))
        else:  # the curve's own end stays at the corner, if it was there (curves that met)
            other = [g for g in picks if g != geo][0]
            end = _end_point(originals[geo], cut)
            if other not in taken:
                if sketch.isPointOnCurve(other, end.x, end.y):
                    added.append(Sketcher.Constraint("PointOnObject", geo, cut, other))
            elif geo == taken[-1]:
                if (end - _end_point(originals[other], ends[other][0])).Length < 1e-7:
                    added.append(Sketcher.Constraint("Coincident", geo, cut, other, ends[other][0]))
        kind = "Tangent" if arc is not None else "Coincident"
        added.append(Sketcher.Constraint(kind, geo, 3 - cut, joint, joint_end))
    if added:
        sketch.addConstraint(added)
    for geo in taken:
        if not sketch.getConstruction(geo):
            sketch.toggleConstruction(geo)
    return {geo: 3 - ends[geo][0] for geo in taken}


def middle(geometry):
    """A point in the middle of a curve (FreeCAD's corner fillet uses the lines' middles
    as the parts that stay)."""
    if geometry.TypeId == LINE:
        return _xy((geometry.StartPoint + geometry.EndPoint) * 0.5)
    try:
        t = (geometry.FirstParameter + geometry.LastParameter) / 2.0
        return _xy(geometry.value(t))
    except Exception:
        return _xy(geometry.StartPoint)


def corner_refs(sketch, picks, near):
    """The pick points of the corner of the two curves `picks` asked for at the points `near`
    (the corner point given, or the clicks on the two curves): two lines, their middles
    (FreeCAD's corner fillet); a line and an arc, or two arcs, joined at an end of each:
    points next to the joint nearest `near` (sketch_fillet_core.refs_at). The middles of a
    line and an arc could pick the line's other crossing with the arc's circle: the AI's
    fillet was sized there and refused (2026-12-15). None for curves that are not joined
    (the caller's own points then say where)."""
    geos = [sketch.Geometry[g] for g in picks]
    if all(g.TypeId == LINE for g in geos):
        return [middle(g) for g in geos]
    c1, c2 = curve_of(geos[0]), curve_of(geos[1])
    if c1 is None or c2 is None:
        return None
    corner = core.corner_at(c1, c2, [tuple(p) for p in near])
    if corner is None or not core.joined_at(c1, c2):
        return None
    refs = core.refs_at(c1, c2, corner)
    return [refs[0], refs[1]] if refs else None


def joined_corner(sketch, picks, refs):
    """(corner point, {(curve, end) at it}) where the two curves `picks` are joined (the joint
    nearest the pick points `refs`), or (None, set())."""
    c1, c2 = (curve_of(sketch.Geometry[g]) for g in picks)
    if c1 is None or c2 is None or not core.joined_at(c1, c2):
        return None, set()
    corner = core.corner_at(c1, c2, [tuple(p) for p in refs])
    ends = set()
    for g in picks:
        geometry = sketch.Geometry[g]
        for pos, p in ((1, geometry.StartPoint), (2, geometry.EndPoint)):
            if math.hypot(p.x - corner[0], p.y - corner[1]) <= core.JOINED:
                ends.add((g, pos))
    return corner, ends


def _freecad_joint(sketch, g1, g2, geometry=None):
    """The ends {(curve, end)} FreeCAD's fillet of curves `g1`, `g2` (in that order) rounds:
    the first joint of start-start, end-start, start-end, end-end within 1e-7 mm
    (Part::createFilletGeometry), or None (it then takes the crossing nearest the picks).
    `geometry`: {curve: geometry} read instead of the sketch's (a curve as it would be)."""
    geometry = geometry or {}
    a = geometry[g1] if g1 in geometry else sketch.Geometry[g1]
    b = geometry[g2] if g2 in geometry else sketch.Geometry[g2]
    for p1, p2 in ((1, 1), (2, 1), (1, 2), (2, 2)):
        if (_end_point(a, p1) - _end_point(b, p2)).Length < 1e-7:
            return {(g1, p1), (g2, p2)}
    return None


class OtherCorner(RuntimeError):
    """FreeCAD's fillet of two curves joined at both ends would round the other corner than the
    one asked for (_freecad_joint), and neither the curves' order nor part_starts changes
    that. Not expected since part_starts (2026-12-16); kept as the safe refusal."""


NUDGE = 1e-6  # mm: a curve's start moved this far along itself is off FreeCAD's joint (1e-7)
PLACED = 1e-6  # mm (per mm of radius): FreeCAD's fillet arc this near the preview's is it


def _along(geometry, d):
    """The point `d` mm along a line or an arc from its start (on the curve itself)."""
    if geometry.TypeId == LINE:
        s, e = geometry.StartPoint, geometry.EndPoint
        return s + (e - s) * (d / (e - s).Length)
    return geometry.value(geometry.FirstParameter + d / geometry.Radius)


def part_starts(sketch, g1, g2, on_corner, apply=True):
    """Right before FreeCAD's fillet of two curves that start together and end together (a D:
    a line and the arc round it, both from the bottom corner; a crescent of two arcs) at the
    corner where they end (`on_corner`): FreeCAD's fillet takes the first joint it finds, start
    to start first (Part::createFilletGeometry), so it always rounded the corner where they
    start (until 2026-12-16 the second corner of a D was refused: Fusion rounds either). The
    start of one of them (a line's first: it slides along itself) is moved NUDGE mm along the
    curve, its line or circle unchanged (the fillet is the same): FreeCAD then finds only the
    joint asked for, in either order of the curves. The tie at the starts stays; FreeCAD's own
    solve when it trims, and close_starts after it, join them again. Right before: in an open
    sketch every constraint deleted or added solves the sketch, which joins them again at
    once. Returns (curve moved, the other curve), or None when no such move makes FreeCAD see
    `on_corner`; `apply` False: nothing is moved (only whether it would do)."""
    order = sorted((g1, g2), key=lambda g: sketch.Geometry[g].TypeId != LINE)
    for geo in order:
        g = sketch.Geometry[geo]
        if g.TypeId not in (LINE, ARC) or g.length() <= 10 * NUDGE:
            continue
        p = _along(g, NUDGE)
        moved = _with_end(g, 1, (p.x, p.y))
        if _freecad_joint(sketch, g1, g2, {geo: moved}) == on_corner:
            if apply:
                set_geometry(sketch, {geo: moved})
            return geo, (g2 if geo == g1 else g1)
    return None


def close_starts(sketch, parted):
    """After FreeCAD's fillet: the start part_starts moved is put back on the other curve's
    start (where they are tied), if FreeCAD's solve has not already done it."""
    geo, other = parted
    g = sketch.Geometry[geo]
    at = sketch.Geometry[other].StartPoint
    if (g.StartPoint - at).Length > 1e-12:
        set_geometry(sketch, {geo: _with_end(g, 1, (at.x, at.y))})


def anticlockwise(sketch, picks):
    """Before FreeCAD's fillet: a clockwise arc of `picks` (its axis down: a mirrored or imported
    arc) becomes the same arc running anticlockwise. The sketch numbers an arc's ends
    anticlockwise either way (its start is where the anticlockwise run starts), so its
    constraints and the solver read it as before. FreeCAD's fillet looks for the joint with
    the arc's own start and end, which are the other way round for a clockwise arc: it refused
    such an arc ("Not able to fillet") or would cut its far end (2026-12-16). Returns the arcs
    turned."""
    import Part

    changes = {}
    for geo in picks:
        g = sketch.Geometry[geo]
        if g.TypeId != ARC or g.Axis.z >= 0:
            continue
        c = g.Center
        s, e = g.EndPoint, g.StartPoint  # (anticlockwise: from its end back to its start)
        a = math.atan2(s.y - c.y, s.x - c.x)
        b = math.atan2(e.y - c.y, e.x - c.x)
        while b <= a:
            b += 2 * math.pi
        circle = Part.Circle(App.Vector(c.x, c.y, 0), App.Vector(0, 0, 1), g.Radius)
        changes[geo] = Part.ArcOfCircle(circle, a, b)
    if changes:
        set_geometry(sketch, changes)
    return sorted(changes)


def settle(sketch, picks, arc, touches, centre, radius, originals):
    """After FreeCAD's fillet of two curves joined at a corner (`picks`, cut there): its arc
    where sketch_fillet_core puts it (`centre`, `radius`; the preview's), from touch point to
    touch point (`touches`: {curve: point}), each curve as it was (`originals`) cut to its touch
    point, FreeCAD's tangents tied to the arc's ends there. For when FreeCAD put its arc
    elsewhere: a symmetric lens (two arcs of one radius) got the fillet asked for at one tip at
    the other tip, whatever the pick points (2026-12-16: FreeCAD's two offset circles of one
    radius gave it one crossing), and the solver then pulled the arcs there. Raises
    RuntimeError when FreeCAD left a curve untied."""
    import Sketcher

    ends = {geo: _cut_end(sketch, geo, arc) for geo in picks}
    if any(cut is None for cut, _j in ends.values()):
        raise RuntimeError("FreeCAD's fillet left a curve without its tie")  # no-tr
    g1, g2 = picks
    want = {g1: 1, g2: 2}
    made = _joint(touches[g1], touches[g2], (centre, radius))  # (the short way, anticlockwise)
    if made is None:
        want = {g1: 2, g2: 1}
        made = _joint(touches[g2], touches[g1], (centre, radius))
    if made is None:
        raise RuntimeError("the fillet arc could not be placed")  # no-tr
    changes = {arc: made}
    for geo in picks:
        changes[geo] = _with_end(originals[geo], ends[geo][0], touches[geo])
    set_geometry(sketch, changes)
    if all(ends[geo][1] == want[geo] for geo in picks):
        return
    for index in range(len(sketch.Constraints) - 1, -1, -1):  # FreeCAD's ties, the other way
        c = sketch.Constraints[index]
        if c.Type == "Tangent" and arc in (c.First, c.Second) and {c.First, c.Second} & set(picks):
            sketch.delConstraint(index, True)
    sketch.addConstraint(
        [Sketcher.Constraint("Tangent", geo, ends[geo][0], arc, want[geo]) for geo in picks]
    )


CORNER = "corner"  # the old corner point, until the fillet / chamfer has made it
# what ties a corner to another point or curve: kept on the old corner point (from_corner)
TIES = ("Coincident", "PointOnObject", "Horizontal", "Vertical", "Symmetric")


def _point_refs(c):
    """[(curve, pos)] of the points and curves constraint `c` names (First, Second, Third)."""
    refs = [(c.First, int(c.FirstPos)), (c.Second, int(c.SecondPos))]
    if c.Type == "Symmetric":
        refs.append((c.Third, int(c.ThirdPos)))
    return refs


def end_angle(c):
    """True for an Angle between two lines named by their ends (FreeCAD's Angle with First /
    Second positions: the angle between the lines running away from those ends; the Distance
    and angle chamfer's, an angle dimension at a corner of two lines). The end only says which
    way its line runs, which cutting the line back there does not change."""
    return c.Type == "Angle" and int(c.FirstPos) in (1, 2) and int(c.SecondPos) in (1, 2)


def from_corner(c, on_corner, picks=()):
    """A constraint with an end on the corner a fillet or chamfer of a line and an arc cuts
    (`on_corner`: those two ends; `picks`: the two curves) as a tuple naming the old corner
    point (CORNER) instead of that end, so the point stays where the corner was, as FreeCAD's
    fillet of two lines moves such constraints to its corner point:

    - a distance dimension (Distance, DistanceX, DistanceY): (type, first, first pos, second,
      second pos), measured from the old corner point in the same direction;
    - a tie of the corner to another point or curve (TIES): Coincident with another point (the
      origin, a circle's centre), PointOnObject on another curve, a Horizontal / Vertical
      between two points, Symmetric (its third and third pos after). FreeCAD's fillet of a line
      and an arc deleted them: a D pinned at its corner came loose, 2 more degrees of freedom
      (2026-12-16).

    An Angle between two lines named by their ends (end_angle) is kept as it is (the line's end
    moves along it): the Distance and angle chamfer of one corner of a D lost its angle when
    the other corner was cut, one more degree of freedom (2026-12-16).

    None for any other constraint there (it goes), for the joint itself (a tie between the two
    ends, or the corner on one of `picks`: the corner point is on both anyway) and for a
    distance from the corner to itself."""
    if end_angle(c):
        return (c.Type, c.First, int(c.FirstPos), c.Second, int(c.SecondPos))
    if c.Type not in sketch_used_up.LENGTHS and c.Type not in TIES:
        return None
    if c.Type in ("Horizontal", "Vertical") and int(c.FirstPos) == 0:
        return None  # (a line's own: no end of it is tied)
    if c.Type == "PointOnObject" and c.Second in picks:
        return None  # (the corner on one of its own curves: the joint)
    refs = [(CORNER, 1) if ref in on_corner else ref for ref in _point_refs(c)]
    if sum(1 for ref in refs if ref == (CORNER, 1)) != 1:
        return None  # (between the two ends: the joint; a distance from the corner to itself)
    if c.Type == "PointOnObject":
        return (c.Type, refs[0][0], refs[0][1], refs[1][0], 0)
    return (c.Type,) + tuple(x for ref in refs for x in ref)


def joint_of(c, on_corner, picks):
    """True for a constraint that only joins the two curves `picks` at their corner (its ends
    `on_corner`): a Coincident of the two ends, or one end on the other curve. The fillet arc
    or the chamfer line joins them instead (it is not lost)."""
    refs = _point_refs(c)
    if c.Type == "Coincident":
        return all(ref in on_corner for ref in refs)
    if c.Type == "PointOnObject":
        return refs[0] in on_corner and c.Second in picks
    return False


def readd_at_corner(sketch, old, spec, expression=None):
    """Constraint `spec` (from_corner's tuple, the corner point's index in it) in place of
    `old` (deleted): a dimension with its value, name, driving state and formula
    (sketch_modify_tools._readd); a tie with its name and active state. Returns nothing."""
    import Sketcher

    from . import sketch_modify_tools as cut_tools

    kind = spec[0]
    if kind not in TIES:
        cut_tools._readd(sketch, old, spec, expression)
        return
    if kind == "PointOnObject":
        con = Sketcher.Constraint(kind, spec[1], spec[2], spec[3])
    elif kind == "Symmetric" and spec[6] == 0:  # about a line
        con = Sketcher.Constraint(kind, spec[1], spec[2], spec[3], spec[4], spec[5])
    else:  # (Symmetric about a point: its third point too)
        con = Sketcher.Constraint(kind, *spec[1:])
    index = sketch.addConstraint(con)
    if old.Name:
        sketch.renameConstraint(index, old.Name)
    if not old.IsActive:
        sketch.setActive(index, False)


def kept_words(kept):
    """What is kept at the old corner, for the log: "dimensions ...; ties ...; angles ..."."""
    groups = (
        ("dimensions measured from its point", lambda s: CORNER in s and s[0] not in TIES),  # no-tr
        ("still tied there", lambda s: s[0] in TIES),  # no-tr
        ("angles kept as they were", lambda s: CORNER not in s),  # no-tr
    )
    words = []
    for label, belongs in groups:
        names = [old.Name or old.Type for old, spec, _e in kept if belongs(spec)]
        if names:
            words.append("%s: %s" % (label, ", ".join(names)))
    return "; ".join(words)


def hold_corner_dimensions(sketch, picks, on_corner):
    """Before FreeCAD's fillet of a line and an arc (or two arcs) joined at a corner (their
    ends `on_corner`): the line's own length / X / Y dimension (first measured from its start
    to its end), every distance dimension to the corner and every tie of the corner to
    another point or curve (Coincident with the origin, PointOnObject on another line...:
    from_corner) are taken off the corner's ends, to be put on the old corner point
    (corner_dimensions_back, right after: before FreeCAD's fillet). FreeCAD's fillet of
    curves (SketchObject::fillet: delConstraintOnPoint) dropped them: nothing moved, but the
    dimensions were lost (2026-12-15) and a pinned corner came loose (2026-12-16). Both ends
    tied to one thing
    (joined through the origin) keep one tie (two would be redundant). Returns [(constraint,
    spec, expression)] in the sketch's order (empty: nothing to keep)."""
    from . import sketch_modify_tools as cut_tools  # (Trim's re-add: name, state, formula)

    if not on_corner:
        return []
    lines = [g for g in picks if sketch.Geometry[g].TypeId == LINE]
    if lines:
        sketch_used_up.lengths_point_to_point(sketch, lines)
    kept = []
    constraints = sketch.Constraints  # (deleted from the last: the earlier keep their index)
    for index in range(len(constraints) - 1, -1, -1):
        c = constraints[index]
        if not set(_point_refs(c)) & on_corner:
            continue
        spec = from_corner(c, on_corner, picks)
        if spec is None:
            continue  # (FreeCAD's fillet drops it, as before)
        expression = cut_tools._expression(sketch, index, c.Name)
        sketch.delConstraint(index, True)
        if spec[0] in TIES and any(same_tie(spec, s) for _o, s, _e in kept):
            continue  # (the other end's tie to the same thing: one is enough)
        kept.append((c, spec, expression))
    kept.reverse()
    return kept


def same_tie(a, b):
    """True when the tie specs `a` and `b` (from_corner's tuples, or a constraint's) say the
    same: the same type and the same points, in either order where order does not count."""
    if a[0] != b[0]:
        return False
    if a[0] in ("Coincident", "Horizontal", "Vertical"):
        return {a[1:3], a[3:5]} == {b[1:3], b[3:5]}
    if a[0] == "Symmetric":
        return {a[1:3], a[3:5]} == {b[1:3], b[3:5]} and a[5:7] == b[5:7]
    return a[1:4] == b[1:4]


def hold_end_angles(sketch, lines, corner):
    """Before FreeCAD's fillet (or chamfer) of the two `lines` meeting at `corner` (x, y): the
    Angles named by an end of them there (end_angle) are taken off, to be put back as they
    were once the corner is cut (angles_back). FreeCAD's fillet of two lines deletes such an
    angle with the other constraints on the ends it cuts that it does not move to its corner
    point (SketchObject::transferFilletConstraints), but the end only says which way the line
    runs: a side chamfered at one end with Distance and angle lost that angle when its other
    end was cut, one more degree of freedom (2026-12-16); an angle dimensioned at the corner
    itself is still the angle of the two lines. Returns [(constraint, spec, expression)]."""
    from . import sketch_modify_tools as cut_tools

    ends = set()
    for g in lines:
        geometry = sketch.Geometry[g]
        for pos, p in ((1, geometry.StartPoint), (2, geometry.EndPoint)):
            if math.hypot(p.x - corner[0], p.y - corner[1]) <= core.JOINED:
                ends.add((g, pos))
    kept = []
    if not ends:
        return kept
    constraints = sketch.Constraints  # (deleted from the last: the earlier keep their index)
    for index in range(len(constraints) - 1, -1, -1):
        c = constraints[index]
        if end_angle(c) and set(_point_refs(c)) & ends:
            spec = (c.Type, c.First, int(c.FirstPos), c.Second, int(c.SecondPos))
            kept.append((c, spec, cut_tools._expression(sketch, index, c.Name)))
            sketch.delConstraint(index, True)
    kept.reverse()
    return kept


def angles_back(sketch, kept, title="Fillet"):
    """After FreeCAD's fillet: the angles hold_end_angles took off, as they were (the same
    name, value, formula and driving state). `title`: the tool, for the log."""
    for old, spec, expression in kept:
        readd_at_corner(sketch, old, spec, expression)
    if kept:
        names = ", ".join(o.Name or o.Type for o, _s, _e in kept)
        log("%s: angles at the corner kept as they were: %s" % (title, names))


def drop_repeated_ties(sketch, point):
    """After FreeCAD's fillet (or chamfer) of two lines, which moves the ties of both ends to
    its corner point `point` (SketchObject::transferFilletConstraints): a corner joined only
    through another point (both lines' ends Coincident with the origin) has the same tie twice
    there, which is redundant (the AI refused the fillet: "it would leave the sketch invalid",
    2026-12-16). The repeats go. Returns how many."""
    seen, repeats = [], []
    for index, c in enumerate(sketch.Constraints):
        if c.Type not in TIES or point not in (g for g, _p in _point_refs(c)):
            continue
        spec = (c.Type,) + tuple(x for ref in _point_refs(c) for x in ref)
        if any(same_tie(spec, s) for s in seen):
            repeats.append(index)
        else:
            seen.append(spec)
    for index in reversed(repeats):
        sketch.delConstraint(index, True)
    return len(repeats)


def corner_dimensions_back(sketch, picks, corner, kept):
    """Right before FreeCAD's fillet (after hold_corner_dimensions): the old corner as a
    construction point on both curves (where the line meets the arc's circle; the chamfer of a
    line and an arc keeps one too) with the dimensions and ties `kept`: the dimensions measured
    from it (the same name, value, formula and driving state), the ties on it (a corner pinned
    to the origin stays there), so nothing moves and nothing is said twice; an angle kept as it
    was (end_angle) needs no point. The point is on the curves, not on their ends, so FreeCAD's
    fillet leaves it and what it holds alone (delConstraintOnPoint clears the ends), and it
    holds the corner where it is tied while FreeCAD solves (2026-12-16: put back only after
    FreeCAD's fillet, a D free to slide along the line its corner is on had slid 1e-5 mm).
    Returns the point's index, or None when no point was made."""
    import Part
    import Sketcher

    point = None
    if any(CORNER in spec for _old, spec, _e in kept):
        point = sketch.addGeometry(Part.Point(App.Vector(corner[0], corner[1], 0)), True)
        sketch.addConstraint(
            [Sketcher.Constraint("PointOnObject", point, 1, g) for g in picks]
        )
    for old, spec, expression in kept:
        spec = tuple(point if g == CORNER else g for g in spec)
        readd_at_corner(sketch, old, spec, expression)
    if kept:
        log("Fillet: kept at the old corner (%s)" % kept_words(kept))
    return point


def _value_words(kind, value):
    """A dimension's value for a message: "4 mm" (an angle: degrees)."""
    if kind == "Angle":
        return "%.6g deg" % math.degrees(value)
    return "%.6g mm" % abs(value)  # (a horizontal / vertical distance keeps a sign)


def tell_later(text):
    """`text` by the pointer once the tool has ended (its own text goes with it)."""
    from . import commands
    from .compat import QtCore

    QtCore.QTimer.singleShot(0, lambda: commands.tell(text))  # (it logs it too)


def pointer_pixels(view):
    """The pointer of a sketch_infer._ViewMap in the arrows' screen pixels."""
    from .sketch_move_handles import pointer_pixels as pixels

    return pixels(view)


class SketchFillet(draw.DrawTool):
    """Fusion's sketch Fillet with its FILLET panel: corners picked (and dropped) by clicks,
    one radius for all of them, dragged on its arrow or typed; OK makes them."""

    title = tr("Fillet")
    command = "Fission180_SketchFillet"
    repeat = False  # Fusion's panel: OK makes the fillets and ends the tool
    last_radius = None  # the radius of the last fillet made (the next one starts with it)

    def __init__(self, session):
        super().__init__(session)
        self.corners = []  # [(picks, refs)]: two curves, a point on the part of each that stays
        self.pending = None  # (geo, click point): a curve clicked, waiting for the second one
        self.radius = None  # the radius asked for (mm); None while no corner is picked
        self.typed = False  # it was typed (a note then says "does not fit: limited to")
        self.chosen = False  # typed or dragged (it no longer follows the first corner)
        self.hover = None  # what a click at the pointer would take (_what_at)
        self.note = ""  # a radius held at the largest that fits
        self.panel = None
        self.arrows = None
        self.made = {}  # the fillets made (tests): arc(s), radius, constraint
        self.limits = value_limits.Limiter()  # (the box's precision: Limiter.step)
        self._largest = {}  # the largest radius that fits, per corner and per set of corners
        self._grab = None
        self._view_map = None
        self._hover_key = None
        self._make_radius = None

    # -- life cycle ------------------------------------------------------------------------
    def start(self):
        from .sketch_value_arrow import Arrows

        self.arrows = Arrows(self.session)
        super().start()
        try:
            self.panel = FilletPanel(self)
        except Exception as exc:
            warn("Fillet: %s" % exc)
            self.panel = None
        self._changed()

    def stop(self):
        panel, self.panel = self.panel, None
        if panel is not None:
            panel.close_box()
        arrows, self.arrows = self.arrows, None
        if arrows is not None:
            arrows.remove()
        super().stop()

    def undone(self):
        """Ctrl+Z / Ctrl+Y while the tool runs: corners whose curves are gone are dropped."""
        self._geometry = None
        self.pending = None
        self.corners = [c for c in self.corners if self._still(c)]
        self._largest = {}
        self._corners_changed()

    def _still(self, corner):
        picks, refs = corner
        try:
            if not all(self._usable(g) for g in picks):
                return False
            c1, c2 = self._curve(picks[0]), self._curve(picks[1])
            return self._any_radius(c1, c2, refs)
        except Exception:
            return False

    def steps(self):
        return 1

    def fields(self):
        return [Field("radius", LENGTH, "R")] if self.corners else []

    def prompt(self):
        if self.pending is not None:
            return tr("click the second curve (the first one again drops it).")
        if not self.corners:
            return tr("click the corners to round (or two curves); OK when they are all picked.")
        if self.note:
            return tr("{note} (OK or Enter makes it).", note=self.note)
        count = len(self.corners)
        return trn(
            "{n} corner: drag the arrow or type the radius; click corners to add or drop them; OK or Enter "
            "makes it.",
            "{n} corners: drag the arrow or type the radius; click corners to add or drop them; OK or Enter "
            "makes it.",
            count,
        )

    # -- the corners -------------------------------------------------------------------------
    def _curves_at(self, point):
        """Lines, arcs and splines of the sketch with an end at `point` (a spline's own helpers
        are no curve of the corner)."""
        found = []
        helpers = {c.First for c in self.sketch.Constraints if c.Type == "InternalAlignment"}
        for i, g in enumerate(self.sketch.Geometry):
            if g.TypeId not in (LINE, ARC, BSPLINE) or i in helpers:
                continue
            for end in (g.StartPoint, g.EndPoint):
                if math.hypot(end.x - point[0], end.y - point[1]) <= 1e-7:
                    found.append(i)
                    break
        return found

    def _curve(self, geo):
        return curve_of(self.sketch.Geometry[geo])

    def _usable(self, geo):
        try:
            return geo >= 0 and self.sketch.Geometry[geo].TypeId in KINDS
        except Exception:
            return False

    def _any_radius(self, c1, c2, refs):
        if c1 is None or c2 is None:
            return False
        size = core.suggested(c1, c2)
        for k in (1.0, 0.01, 0.1, 0.5, 2.0, 5.0):
            try:
                core.fillet(c1, c2, size * k, refs[0], refs[1])
                return True
            except core.FilletError:
                continue
        return False

    def _pair_ok(self, picks, refs):
        c1, c2 = self._curve(picks[0]), self._curve(picks[1])
        if c1 is None or c2 is None:
            self.say(tr("only lines, arcs, circles and open splines can be filleted."))
            return False
        if c1[0] == "spline" and c2[0] == "spline":
            self.say(tr("a fillet between two splines is not built: a spline and a line or arc."))
            return False
        if not self._any_radius(c1, c2, refs):
            self.say(tr("no arc can touch both of those curves."))  # parallel lines...
            return False
        return True

    def _index(self, picks, refs=None):
        """The picked corner of the curves `picks` (the one their points `refs` are next to:
        the two corners of a D are of the same two curves, 2026-12-16: a click on the second
        dropped the first), or None."""
        key = frozenset(picks)
        for i, (p, r) in enumerate(self.corners):
            if frozenset(p) == key and (refs is None or self._same_corner(p, r, refs)):
                return i
        return None

    def _same_corner(self, picks, refs, other_refs):
        """True when the pick points `refs` and `other_refs` on the curves `picks` name the
        same corner (sketch_fillet_core.corner_at: the joint, else the crossing, nearest them)."""
        try:
            c1, c2 = self._curve(picks[0]), self._curve(picks[1])
            a = core.corner_at(c1, c2, [tuple(x) for x in refs])
            b = core.corner_at(c1, c2, [tuple(x) for x in other_refs])
        except Exception:
            return True
        if a is None or b is None:
            return True
        return math.hypot(a[0] - b[0], a[1] - b[1]) <= core.JOINED

    def _what_at(self, snap):
        """What a click at the pointer takes: ("corner", picks, refs, point), ("crowded",
        None, None, point) (more than two curves end there), ("curve", geo, None, None), or
        None."""
        if snap is None:
            return None
        if not getattr(snap, "free", True) and snap.key is not None:  # a point (the origin too)
            found = self._curves_at(snap.point)
            if len(found) == 2:
                refs = corner_refs(self.sketch, found, [snap.point]) or [
                    middle(self.sketch.Geometry[g]) for g in found
                ]
                c1, c2 = self._curve(found[0]), self._curve(found[1])
                if self._any_radius(c1, c2, refs):
                    return ("corner", found, refs, tuple(snap.point))
            elif len(found) > 2:
                return ("crowded", None, None, tuple(snap.point))
        hit = self.geometry().curve_at(
            snap.raw, draw.pick_pixels() * self._px(), kinds=KINDS, own=True
        )
        if hit is not None and hit[0] >= 0:
            return ("curve", hit[0], None, None)
        return None

    def _click(self, snap):
        what = self._what_at(snap)
        if what is None:
            self.say(tr("click a corner, or a line, an arc or a circle."))
            return
        kind = what[0]
        if kind == "crowded":
            self.say(tr("more than two curves meet there: click the two curves."))
            return
        if kind == "corner":
            self.pending = None
            self._toggle(what[1], what[2])
            return
        geo = what[1]
        if self.pending is None:
            self.pending = (geo, tuple(snap.raw))
            self._changed()
            return
        first, ref = self.pending
        self.pending = None
        if geo == first:
            self._changed()  # the first curve clicked again: dropped
            return
        picks, refs = [first, geo], [ref, tuple(snap.raw)]
        # a line and an arc (or two arcs) joined at an end of each: FreeCAD's fillet rounds
        # that joint (the one nearer the clicks when there are two), so its arc is shown and
        # sized there (two lines: the clicks say which parts stay, as in FreeCAD)
        if any(self.sketch.Geometry[g].TypeId != LINE for g in picks):
            refs = corner_refs(self.sketch, picks, refs) or refs
        if not self._pair_ok(picks, refs):
            self._changed()
            return
        self._toggle(picks, refs)

    def _toggle(self, picks, refs):
        """A corner clicked: added, or dropped when it is picked already."""
        i = self._index(picks, refs)
        if i is not None:
            del self.corners[i]
            log("Fillet: a corner dropped (%d picked)" % len(self.corners))
        else:
            self.corners.append((list(picks), list(refs)))
            log("Fillet: %d corner(s) picked" % len(self.corners))
            if len(self.corners) == 1 and not self.chosen:
                self.radius = self._start_radius()
        self._corners_changed()

    def clear_corners(self):
        """x in the panel: every corner dropped."""
        self.corners = []
        self.pending = None
        self._corners_changed()

    def _corners_changed(self):
        if not self.corners and not self.chosen:
            self.radius = None
        if bool(self.corners) != bool(self.boxes.fields):
            self.boxes.set_fields(self.fields())
        self._hover_key = None
        self._changed()

    def _start_radius(self):
        """The radius the first corner starts with: the last fillet's when it fits there,
        else a fifth of its shorter curve (FreeCAD's tool guesses so)."""
        picks, refs = self.corners[0]
        c1, c2 = self._curve(picks[0]), self._curve(picks[1])
        last = SketchFillet.last_radius
        if last:
            try:
                core.check(c1, c2, last, refs[0], refs[1])
                return last
            except core.FilletError:
                pass
        return core.suggested(c1, c2)

    def use_selection(self, selection):
        """Corner points or two curves selected before the command are the corners
        (Fusion takes a selection made before the command)."""
        curves = [geo for geo, pos in selection if pos == 0 and self._usable(geo)]
        points = [(geo, pos) for geo, pos in selection if pos in (1, 2) and self._usable(geo)]
        found = []
        if len(curves) == 2 and not points:
            refs = [middle(self.sketch.Geometry[g]) for g in curves]
            found.append((curves, corner_refs(self.sketch, curves, refs) or refs))
        elif points and not curves:
            seen = set()
            for geo, pos in points:
                g = self.sketch.Geometry[geo]
                at = _xy(g.StartPoint if pos == 1 else g.EndPoint)
                ends = self._curves_at(at)
                if len(ends) != 2 or frozenset(ends) in seen:
                    continue
                seen.add(frozenset(ends))
                refs = corner_refs(self.sketch, ends, [at]) or [
                    middle(self.sketch.Geometry[x]) for x in ends
                ]
                found.append((ends, refs))
        for picks, refs in found:
            c1, c2 = self._curve(picks[0]), self._curve(picks[1])
            if self._any_radius(c1, c2, refs) and self._index(picks, refs) is None:
                self.corners.append((list(picks), list(refs)))
        if not self.corners:
            return
        if not self.chosen:
            self.radius = self._start_radius()
        try:
            import FreeCADGui as Gui

            Gui.Selection.clearSelection()  # the corners show in the tool's own colours
        except Exception:
            pass
        self._corners_changed()

    # -- the radius --------------------------------------------------------------------------
    def set_radius(self, value, typed=True, panel=False):
        """A radius typed (the panel, the box by the arrow) or dragged. Typed in the panel:
        what was being typed in the box by the arrow is dropped (the newer value wins)."""
        try:
            value = float(value)
        except (TypeError, ValueError):
            return
        if panel and self.boxes.typing is not None:
            self.boxes.typing = None
        if not math.isfinite(value) or value <= 0:
            self.note = tr("The radius must be more than 0.")
            self._changed()
            return
        self.radius = value
        self.typed = bool(typed)
        self.chosen = True
        self._changed()

    def held(self):
        """The radius the fillets get: the one asked for, held at the largest that fits every
        corner (self.note says so). None while no corner is picked."""
        if not self.corners or self.radius is None:
            if self.note:
                self.note = ""
            return None
        return self._held(self.radius, self.typed)

    def _cap(self, near):
        """The largest radius that fits every picked corner together, or None (no limit:
        circles)."""
        caps = []
        corners = []
        for picks, refs in self.corners:
            c1, c2 = self._curve(picks[0]), self._curve(picks[1])
            key = value_limits.make_key("sketch_fillet", c1, c2, refs)
            if key not in self._largest:
                self._largest[key] = core.largest_radius(c1, c2, refs[0], refs[1], near)
            if self._largest[key] is not None:
                caps.append(self._largest[key])
            corners.append((c1, c2, refs[0], refs[1], tuple(picks)))
        cap = min(caps) if caps else None
        if len(corners) > 1:
            high = cap if cap is not None else near
            key = value_limits.make_key("sketch_fillet_shared", corners, high)
            if key not in self._largest:
                self._largest[key] = core.largest_shared(corners, high)
            shared = self._largest[key]
            if shared is not None and (cap is None or shared < cap):
                cap = shared
        return cap

    def _held(self, r, typed):
        """`r` held at the largest radius that fits every picked corner: a fillet then runs
        to the far end of a curve and takes it whole (found once per corner, exactly); two
        corners on one line may use it up between them (their arcs then meet in one point and
        the line goes: sketch_used_up). A radius that fits exactly (R2 on a 4 mm line shared
        by two square corners) is kept exactly as asked; one within the box's precision of
        the limit is the limit, so no sliver of a curve is left."""
        before = self.note
        held, note = r, ""
        try:
            cap = self._cap(r)
            exact = core.EXACT * max(1.0, abs(r))
            if cap is not None and r > cap + exact:
                held = cap
                if typed:
                    note = value_limits.note_typed(r, cap)
                else:
                    note = value_limits.note_reached(cap, "hi")
            elif cap is not None and cap - r < self.limits.step():
                # the limit itself (as asked, to rounding) or less than the box's precision
                # short of it: take it whole, no sliver of a curve left
                held = r if abs(cap - r) <= exact else cap
                note = value_limits.note_reached(cap, "hi")
        except Exception as exc:
            warn("Fillet: %s" % exc)
            return r
        self.note = note
        if note != before:
            self._tell()
        return held

    def _arc(self, picks, refs, r):
        """(arc polyline, touch points) of the fillet of radius r at a corner, or None."""
        c1, c2 = self._curve(picks[0]), self._curve(picks[1])
        try:
            centre, t1, t2 = core.check(c1, c2, r, refs[0], refs[1])
        except core.FilletError:
            return None
        return core.arc_points(centre, t1, t2), [t1, t2]

    def _hover_radius(self, picks, refs):
        """The radius the arc of a hovered corner shows while none is picked: the last
        fillet's, else a guess; smaller until it fits."""
        c1, c2 = self._curve(picks[0]), self._curve(picks[1])
        r = SketchFillet.last_radius or core.suggested(c1, c2)
        for k in (1.0, 0.5, 0.25, 0.1):
            if self._arc(picks, refs, r * k) is not None:
                return r * k
        return None

    # -- the mouse -----------------------------------------------------------------------------
    def snap_for(self, view, event):
        self._view_map = view
        return super().snap_for(view, event)

    def snapped_to(self, snap):
        """The dot sits on a corner under the pointer (Luca, 2026-11-02)."""
        hover = self.hover
        if hover is not None and hover[0] in ("corner", "crowded"):
            return hover[3]
        return None

    def _arrow_at(self, view):
        if self.arrows is None or view is None or not self.corners:
            return None
        try:
            return self.arrows.at(pointer_pixels(view))
        except Exception:
            return None

    def _under(self, snap, view):
        """(arrow, hover): the arrow a press at the pointer grabs, or what a click there takes
        (_what_at); one of them is None. A corner under the pointer (picked or not: a click
        drops a picked one) wins over the arrow lying across it (on a 4 mm tab the arrow of
        one corner lies over the next); anywhere else on the arrow, the arrow
        (handle_look_core.arrow_or_target)."""
        try:
            hover = self._what_at(snap)
            corner = hover is not None and hover[0] == "corner"
            return handle_look_core.arrow_or_target(self._arrow_at(view), hover, corner)
        except Exception as exc:
            warn("Fillet: %s" % exc)
            return None, None

    def moved(self, snap):
        on_arrow, self.hover = self._under(snap, self._view_map)
        if self.arrows is not None:
            self.arrows.light(on_arrow)  # (unlit while a corner under it wins)
        key = None
        if self.hover is not None:
            kind, what = self.hover[0], self.hover[1]
            # (where: the two corners of a D are of the same two curves)
            key = (kind, frozenset(what) if isinstance(what, list) else what, self.hover[3])
        if key != self._hover_key:
            self._hover_key = key
            self._show()

    def pressed(self, snap, view):
        self._grab = None
        on_arrow, _hover = self._under(snap, view)
        if on_arrow == "radius":
            self._start_grab(view)  # (a corner under it: the release picks or drops it)

    def dragged(self, snap, view):
        if self._grab is not None:
            if view is not None:
                self._drag(view)
            return
        self.moved(snap)
        self.boxes.refresh()

    def released(self, press_snap, snap, moved):
        if self._grab is not None:
            try:
                self._end_grab()
            finally:
                self._grab = None
            return
        self._click(press_snap)

    def _start_grab(self, view):
        picks, refs = self.corners[0]
        c1, c2 = self._curve(picks[0]), self._curve(picks[1])
        r = self.held()
        try:
            foot, d = core.handle(c1, c2, r, refs[0], refs[1])
        except core.FilletError:
            return
        raw = view.raw
        self._grab = {
            "curves": (c1, c2, refs[0], refs[1]),
            "origin": foot,
            "dir": d,
            "offset": (raw[0] - foot[0]) * d[0] + (raw[1] - foot[1]) * d[1],
            "start": r,
        }
        self.hover = None
        self._hover_key = None
        if self.arrows is not None:
            self.arrows.light("radius")

    def _drag(self, view):
        """The arrow dragged: the radius whose arc middle is under the arrow (its value
        rounded to the box's precision)."""
        g = self._grab
        c1, c2, ref1, ref2 = g["curves"]
        o, d = g["origin"], g["dir"]
        raw = view.raw
        target = (raw[0] - o[0]) * d[0] + (raw[1] - o[1]) * d[1] - g["offset"]
        step = self.limits.step()
        cap = self._cap(g["start"])
        high = cap if cap is not None else max(50.0 * g["start"], 20.0 * core.suggested(c1, c2))
        r = core.radius_along(c1, c2, ref1, ref2, o, d, target, min(step, high / 2.0), high)
        if r is None:
            return
        r = max(round(r / step) * step, step)
        self.radius = r
        self.typed = False
        self.chosen = True
        self._changed()

    def _end_grab(self):
        if self.arrows is not None:
            self.arrows.light(None)
        log("Fillet: arrow dragged: radius %.6g mm" % (self.held() or 0.0))
        self._changed()

    # -- keys ----------------------------------------------------------------------------------
    def key(self, obj, event):
        used = super().key(obj, event)
        self._take_box()  # Tab took a value typed in the box by the arrow
        return used

    def _take_box(self):
        f = self.boxes.field("radius") if self.active else None
        if f is not None and f.typed is not None:
            value, f.typed = f.typed, None
            self.set_radius(value, typed=True)

    def enter(self):
        """Enter: OK (a value being typed is taken first). With nothing picked it ends the
        tool (False: the sketch's Enter handling does it)."""
        if self.boxes.typing is not None:
            if not self.boxes.take():
                return True
            self._take_box()
        if not self.corners:
            return False
        self.accept()
        return True

    def on_finish(self):
        """OK in the right-click menu (or Finish Sketch): made, if there is something."""
        if self.corners:
            self.accept()

    # -- the preview ---------------------------------------------------------------------------
    def _changed(self):
        if not self.active:
            return
        self._show()
        self._tell()
        if self.panel is not None:
            self.panel.refresh()

    def _show(self):
        if not self.active:
            return  # (the preview's nodes went with the tool: never put back in the view)
        try:
            self._show_now()
        except Exception as exc:
            warn("Fillet: %s" % exc)

    def _show_now(self):
        # the curves' polylines are kept until the sketch changes (S13-05)
        r = self.held()
        picked, arcs, touches, marks, remove = [], [], [], [], []
        for picks, refs in self.corners:
            picked += [self.curve_points(g) for g in picks]
            made = self._arc(picks, refs, r) if r else None
            if made is not None:
                arcs.append(made[0])
                touches += made[1]
        if self.pending is not None:
            picked.append(self.curve_points(self.pending[0]))
        hover = self.hover if self._grab is None else None
        if hover is not None and hover[0] == "corner":
            lines = [self.curve_points(g) for g in hover[1]]
            if self._index(hover[1], hover[2]) is not None:
                remove += lines  # a click drops it
            else:
                marks += lines
                size = r if r else self._hover_radius(hover[1], hover[2])
                made = self._arc(hover[1], hover[2], size) if size else None
                if made is not None:
                    marks.append(made[0])
        elif hover is not None and hover[0] == "curve":
            line = self.curve_points(hover[1])
            if self.pending is not None and self.pending[0] == hover[1]:
                remove.append(line)
            else:
                marks.append(line)
        self.preview.show(
            curves=arcs,
            picked=[p for p in picked if p],
            marks=[p for p in marks if p],
            remove=[p for p in remove if p],
            points=touches,
        )
        anchor = self._place_arrow(r)
        f = self.boxes.field("radius")
        if f is not None:
            f.value = r
            f.anchor = anchor
        self.boxes.refresh()

    def _place_arrow(self, r):
        """The radius arrow on the first corner's arc; returns where the R box goes."""
        if self.arrows is None:
            return None
        if not self.corners or not r or not self.active:
            self.arrows.keep_only(())
            return None
        picks, refs = self.corners[0]
        c1, c2 = self._curve(picks[0]), self._curve(picks[1])
        try:
            foot, d = core.handle(c1, c2, r, refs[0], refs[1])
        except core.FilletError:
            self.arrows.keep_only(())
            return None
        arrow = self.arrows.place("radius", foot, d)
        return arrow.tip() if arrow is not None else foot

    # -- making it ---------------------------------------------------------------------------
    def accept(self):
        """OK: the fillets, one undo step "Fillet"; the tool then ends."""
        if self.boxes.typing is not None and not self.boxes.take():
            return
        self._take_box()
        if self.panel is not None and not self.panel.take_typed():
            return
        if not self.corners:
            self.say(tr("click the corners to round first."))
            return
        r = self.held()
        if r is None or r <= 0:
            self.say(self.note or tr("type the radius."))
            return
        for picks, refs in self.corners:
            c1, c2 = self._curve(picks[0]), self._curve(picks[1])
            try:
                core.check(c1, c2, r, refs[0], refs[1])
            except core.FilletError as exc:
                self.say(str(exc))
                return
        self._make_radius = r
        self.make()  # ends the tool when it worked
        if self.active:
            self.say(tr("the sketch did not take the fillet (the report says why)."))

    @sketch_equal_sides.kept
    def build(self, construction):
        import Sketcher

        sketch = self.sketch
        r = self._make_radius
        # a point held at the middle of an arc being rounded is let go first and held again
        # only where it is still at a middle (sketch_arc_middle, as Trim does)
        picked = list(self.corners)
        held = self._release_arc_middles()
        sketch_solved.solve(sketch)
        before = len(sketch_used_up.flagged(sketch))  # (the user's own: left as they are)
        arcs = []
        self._used_up = []
        self._corner_points = []
        try:
            for n, (picks, refs) in enumerate(self.corners):
                if n > 0:
                    # the corner's curves as they are now (an earlier fillet may have cut one)
                    refs = self._refs_now(picks, refs)
                arcs.append(self._fillet_one(picks, refs, r, construction))
        except Exception:
            self.corners = picked  # (the step is taken back: the picks as they were)
            raise
        if held:
            from . import sketch_arc_middle

            sketch_arc_middle.rehold(sketch, held)
        points = list(self._corner_points)
        stayed = []
        if self._used_up:
            # a line used up (the largest radius, or two fillets meeting on a side) goes, as
            # in Fusion: no construction leg is left (sketch_used_up)
            follow = sketch_used_up.dissolve_all(sketch, self._used_up)
            arcs = [follow(a)[0] for a in arcs]
            points = [q[0] for q in (follow(p, 1) for p in points) if q is not None]
            stayed = list(getattr(follow, "stayed", []))
        index = sketch_solved.add(sketch, Sketcher.Constraint("Radius", arcs[0], r))
        equal = [sketch_solved.add(sketch, Sketcher.Constraint("Equal", arcs[0], arc)) for arc in arcs[1:]]
        sketch_solved.solve(sketch)
        # the radius asked for drives: a dimension it now makes redundant (a used-up side's
        # length, a tab's height) becomes a reference (2026-12-16: R2 on a 4 mm tab's four
        # corners left the radius redundant). A radius held at the largest that fits (more
        # was typed) is no radius anyone asked for: the sketch's dimensions keep driving and
        # it follows them (_give_way: a reference)
        asked = getattr(self, "radius", None)
        if asked is not None and asked > r + core.EXACT * max(1.0, abs(r)):
            driven = []
        else:
            driven = sketch_used_up.let_drive(
                sketch, [index] + equal, set(arcs) | set(points), before
            )
        self._give_way(index, equal, before)
        self.made = {
            "arc": arcs[0],
            "arcs": arcs,
            "radius": r,
            "constraint": index,
            "driven": driven,
            "stayed": stayed,
        }
        return []

    def _release_arc_middles(self):
        """sketch_arc_middle.release on the arcs of the corners; the corners' curve indices
        follow (the helper lines that go may come before some of them). Returns what
        rehold() needs."""
        from . import sketch_arc_middle

        sketch = self.sketch
        try:
            picked = {g for picks, _refs in self.corners for g in picks}
            arcs = [g for g in picked if g >= 0 and sketch.Geometry[g].TypeId == ARC]
            if not arcs:
                return []
            ids = [f.Id for f in sketch.GeometryFacadeList]
            records = sketch_arc_middle.release(sketch, arcs)
            if records:
                now = {f.Id: i for i, f in enumerate(sketch.GeometryFacadeList)}
                self.corners = [
                    ([now.get(ids[g], g) if g >= 0 else g for g in picks], refs)
                    for picks, refs in self.corners
                ]
            return records
        except Exception as exc:
            warn("%s: arc middles not let go: %s" % (self.title, exc))
            return []

    def _give_way(self, index, equal, before):
        """What the sketch still says twice once no dimension gives way (let_drive): an Equal
        of the arcs goes, then the radius becomes a reference (the sketch sets it)."""
        sketch = self.sketch
        equal = list(equal)
        for _guard in range(len(equal) + 2):
            sketch_solved.solve(sketch)
            bad = sketch_used_up.flagged(sketch)
            if len(bad) <= before:
                return
            flagged_equal = [i for i in equal if i + 1 in bad]
            if flagged_equal:
                i = flagged_equal[-1]
                sketch.delConstraint(i, True)
                equal.remove(i)
                equal = [j - 1 if j > i else j for j in equal]
                continue
            if index + 1 in bad and sketch.Constraints[index].Driving:
                sketch.setDriving(index, False)  # the sketch already sets it: a reference
                continue
            return

    def words(self):
        """Sentences on what the fillet changed besides its arcs: dimensions that are
        references now, used-up lines that stay as construction lines (and why)."""
        made = self.made or {}
        out = []
        driven = sorted(made.get("driven") or [])
        if driven:
            named = ", ".join(
                "#%d (%s%s)" % (i, ("'%s' " % name) if name else "", _value_words(kind, value))
                for i, name, kind, value, _f in driven
            )
            out.append(
                trn(
                    "Dimension {dimensions} is now a reference: the radius sets it",
                    "Dimensions {dimensions} are now references: the radius sets them",
                    len(driven),
                    dimensions=named,
                )
            )
            formulas = [(i, f) for i, _n, _k, _v, f in driven if f]
            if formulas:
                out.append(
                    tr("Its formula no longer drives it: {formulas}", formulas=", ".join("#%d %s" % (i, f) for i, f in formulas))
                )
        out += list(made.get("stayed") or [])
        return out

    def _refs_now(self, picks, refs):
        """Points on the parts of a corner's curves that stay: the middles of the curves as
        they are now (a fillet made just before at the next corner may have cut one); a
        line and an arc (or two arcs) joined at the corner: points next to it as they are
        now (corner_refs; the corner is where the points picked are next to)."""
        try:
            return corner_refs(self.sketch, picks, refs) or [
                middle(self.sketch.Geometry[g]) for g in picks
            ]
        except Exception:
            return refs

    def _fillet_one(self, picks, refs, r, construction):
        """One fillet (FreeCAD's sketch fillet): returns the new arc's index."""
        sketch = self.sketch
        g1, g2 = picks
        if any(sketch.Geometry[g].TypeId == BSPLINE for g in (g1, g2)):
            # a spline and a line or arc: made exactly by Fission 180 (FreeCAD's fillet of a
            # spline is approximate: its arc missed the spline and the solver moved the line)
            from . import sketch_spline_edit

            arc = sketch_spline_edit.fillet(sketch, (g1, g2), refs, r)
            if construction:
                sketch.toggleConstruction(arc)
            return arc
        lines = all(sketch.Geometry[g].TypeId == LINE for g in (g1, g2))
        if not lines:
            anticlockwise(sketch, (g1, g2))  # (FreeCAD's fillet reads a clockwise arc wrongly)
        vrefs = [App.Vector(x, y, 0) for x, y in refs]
        c1, c2 = self._curve(g1), self._curve(g2)
        whole = core.takes_whole(c1, c2, r, refs[0], refs[1])
        originals = {g: sketch.Geometry[g].copy() for g in (g1, g2)}
        kept, at, on_corner, parted, angles, point = [], None, set(), None, [], None
        if lines:
            keep_directions(sketch, (g1, g2))
            # (an angle named by an end there: FreeCAD's fillet would delete it)
            corner = core.corner_at(c1, c2, [tuple(p) for p in refs])
            if corner is not None:
                angles = hold_end_angles(sketch, (g1, g2), corner)
        else:
            # a line and an arc (or two arcs) joined at the corner: the dimensions FreeCAD's
            # fillet would drop are measured from the old corner point instead (2026-12-15),
            # and the corner's ties to other points or curves are kept on it (2026-12-16)
            at, on_corner = joined_corner(sketch, (g1, g2), refs)
            joint = _freecad_joint(sketch, g1, g2) if at is not None else None
            if joint is not None and joint != on_corner:
                # FreeCAD's fillet takes the first joint it finds (a D shape has two): the
                # other order of the curves finds this one when one starts where the other
                # ends; when they start together and end together, one start is moved off
                # the joint for the fillet (part_starts)
                if _freecad_joint(sketch, g2, g1) == on_corner:
                    g1, g2 = g2, g1
                    vrefs.reverse()
                    refs = [refs[1], refs[0]]
                    c1, c2 = c2, c1
                    whole = (whole[1], whole[0])
                else:
                    parted = part_starts(sketch, g1, g2, on_corner, apply=False)
                    if parted is None:
                        raise OtherCorner(
                            "FreeCAD's sketch fillet would round the other corner of these two "  # no-tr
                            "curves, [%.6g, %.6g]" % (round(at[0], 6) + 0.0, round(at[1], 6) + 0.0)
                        )
            kept = hold_corner_dimensions(sketch, (g1, g2), on_corner)
            # the old corner point with what it keeps, before FreeCAD's fillet (it holds the
            # corner where it is tied while FreeCAD solves)
            point = corner_dimensions_back(sketch, (g1, g2), at, kept)
            if parted is not None:  # (now: a constraint deleted above solved the sketch)
                parted = part_starts(sketch, g1, g2, on_corner)
                if parted is None:
                    raise OtherCorner("FreeCAD's sketch fillet would round the other corner")  # no-tr
        before = len(sketch.Geometry)
        # FreeCAD's fillet: the arc, the curves trimmed to it, tangents; two lines keep
        # their corner as a construction point with its constraints (FreeCAD's tool too).
        # A curve the fillet takes whole: first a smaller one (a curve cut to nothing breaks
        # FreeCAD's corner constraints), then the curve is given back whole (give_back).
        sketch.fillet(g1, g2, vrefs[0], vrefs[1], r * 0.5 if any(whole) else r, True, lines, False)
        if parted is not None:
            close_starts(sketch, parted)
        angles_back(sketch, angles)
        new = list(range(before, len(sketch.Geometry)))
        arcs = [i for i in new if sketch.Geometry[i].TypeId == ARC]
        if len(arcs) != 1:
            raise RuntimeError("FreeCAD's sketch fillet did not round that corner")  # no-tr
        arc = arcs[0]
        cut = {(g, _cut_end(sketch, g, arc)[0]) for g in (g1, g2)}
        if on_corner and all(pos is not None for _g, pos in cut) and cut != on_corner:
            raise RuntimeError("FreeCAD's sketch fillet rounded another corner of those curves")  # no-tr
        if on_corner:
            self._settle(g1, g2, arc, c1, c2, r * 0.5 if any(whole) else r, refs, originals)
        points = [i for i in new if sketch.Geometry[i].TypeId == POINT]
        for p in points:  # (two lines: FreeCAD's corner point; a tie of each end there once)
            drop_repeated_ties(sketch, p)
        found = getattr(self, "_corner_points", None)
        if found is not None:
            found += points + ([point] if point is not None else [])
        if any(whole):
            centre, t1, t2 = core.check(c1, c2, r, refs[0], refs[1])
            corner = points[0] if points else point
            targets = {g1: t1, g2: t2}
            taken = give_back(sketch, (g1, g2), whole, arc, targets, originals, corner, (centre, r))
            used_up = getattr(self, "_used_up", None)
            if used_up is not None:
                used_up += [g for g in taken if g not in used_up]
        if construction:
            sketch.toggleConstruction(arc)
        return arc

    def _settle(self, g1, g2, arc, c1, c2, r, refs, originals):
        """FreeCAD's arc of a corner where two curves are joined is where the preview showed
        it (sketch_fillet_core), else put there (settle)."""
        try:
            centre, t1, t2 = core.fillet(c1, c2, r, refs[0], refs[1])
        except core.FilletError:
            return
        g = self.sketch.Geometry[arc]
        off = math.hypot(g.Center.x - centre[0], g.Center.y - centre[1])
        if off <= PLACED * max(1.0, r) and abs(g.Radius - r) <= PLACED * max(1.0, r):
            return
        settle(self.sketch, (g1, g2), arc, {g1: t1, g2: t2}, centre, r, originals)
        log("Fillet: FreeCAD's arc was %.6g mm off; placed where the preview showed it" % off)

    def after_make(self, kept):
        count = len(self.made.get("arcs", [])) or 1
        SketchFillet.last_radius = self.made.get("radius") or SketchFillet.last_radius
        log(
            "Fillet: radius %.4g mm%s"
            % (self.made.get("radius", 0.0), (" at %d corners" % count) if count > 1 else "")
        )
        said = ([self.note] if self.note else []) + self.words()
        for sentence in self.words():
            log("Fillet: %s" % sentence)
        if said:
            # a radius held at the largest that fits; dimensions it now sets; lines that stay
            tell_later(tr("Fillet: {notes}.", notes=tjoin(". ", [x.rstrip(".") for x in said])))
        self._make_radius = None

    def state(self):
        out = super().state()
        out.update(
            {
                "corners": [(list(p), list(r)) for p, r in self.corners],
                "pending": self.pending,
                "radius": self.radius,
                "held": self.held(),
                "note": self.note,
                "made": dict(self.made),
            }
        )
        return out


# -- the FILLET panel ---------------------------------------------------------------------------
class FilletPanel(ToolPanel):
    """Fusion's FILLET panel, at the top of the sketch panel (as Move/Copy's and Mirror's):
    Corners (how many; x drops them), Radius, the note of a radius held at the largest that
    fits, OK (greyed until a corner is picked) and Cancel."""

    TITLE = tr("FILLET")
    NAME = "Fission180SketchFilletPanel"

    def build(self):
        from .taskui import DistanceField

        tool = self.tool
        self._shown = None
        self.corners, self.clear_corners, _row = self.selector(
            tr("Corners"),
            "Fission180SketchFilletCorners",
            tr("Click corners (or two curves) in the sketch to add them; a click on a picked "
            "corner drops it"),
            lambda: tool.say(tool.prompt()),
            tool.clear_corners,
        )
        self.corners.setStyleSheet(_ACTIVE)  # the one selection: always the active one
        self.radius = DistanceField(1.0, on_change=self._typed)
        self.radius.widget.setObjectName("Fission180SketchFilletRadius")
        self.radius.widget.setToolTip(tr("The radius of every fillet (or drag the arrow)"))
        self.form.addRow(tr("Radius"), self.radius.widget)

    def _typed(self, value):
        try:
            if value is None or not self.radius.widget.hasFocus():
                return  # set by a drag or a refresh, not typed
            if value > 0:
                self.tool.set_radius(value, typed=True, panel=True)
        except Exception as exc:
            warn("Fillet: %s" % exc)

    def take_typed(self):
        """The radius typed in the panel goes to the tool before OK."""
        try:
            if self.radius.widget.hasFocus():
                value = float(self.radius.value())
                if value <= 0:
                    self.tool.note = tr("The radius must be more than 0.")
                    self.refresh()
                    return False
                self.tool.set_radius(value, typed=True, panel=True)
        except Exception as exc:
            warn("Fillet: %s" % exc)
        return True

    def type_into(self, event):
        return self.send_key(self.radius.widget, event)

    def refresh(self):
        try:
            tool = self.tool
            count = len(tool.corners)
            self.corners.setText(tr("{count} selected", count=count) if count else tr("Select"))
            self.clear_corners.setVisible(bool(count) or tool.pending is not None)
            r = tool.held()
            if r is not None and not self.radius.widget.hasFocus() and r != self._shown:
                self._shown = r
                self.radius.set_value(r)
            self.radius.widget.setEnabled(bool(count))
            self.ok.setEnabled(bool(count))
            text = tool.note
            if not text and tool.pending is not None:
                text = tr("Next: the second curve of the corner.")
            self.message.setText(text)
            self.message.setVisible(bool(text))
        except RuntimeError:
            pass  # the panel went with FreeCAD's sketch panel
        except Exception as exc:
            warn("Fillet panel: %s" % exc)
