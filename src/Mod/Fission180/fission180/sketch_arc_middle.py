# SPDX-License-Identifier: LGPL-2.1-or-later
"""A point held at the middle of an arc: Fusion's Midpoint constraint on an arc.

Fusion's Midpoint keeps a point at the middle of a line or of an arc; the point follows when
the arc changes. FreeCAD's sketch solver has a midpoint for a line (Symmetric: the line's two
ends about the point) but none for an arc, so a click on an arc's middle (its triangle glyph)
only put the point ON the arc and it slid along it (known issue: the Carabiner's slot end).

Built from what the solver has, checked in FreeCAD 1.1.4 (no redundancy, also on a half
circle; the point follows a dragged arc end and a changed radius):

- two helper lines, construction, on the hidden layer of sketch_helpers (not drawn, not
  picked, never snapped to): the "spoke" from the arc's centre to the point and the "chord"
  between the arc's two ends (Coincident at each of their ends);
- PointOnObject: the point on the arc;
- Perpendicular: the spoke square to the chord, so it halves the arc.

(The first form, the arc's ends Symmetric about the spoke, is redundant on a half circle,
whose chord's middle is the centre, already on the spoke: the solver refused it there.)

The sketch shows one constraint: the PointOnObject, at the point; the others work unseen
(the sketch's virtual space). They and the helpers are one thing for Delete: selecting the
shown constraint, the point, the arc or the arc's centre and pressing Delete takes all of
it in the one undo step of the delete (sketch_mode.delete_in_sketch: delete_also). Nothing
is stored besides the sketch itself: a group is recognised from its constraints (groups),
so it survives save and reopen.

Used by the snap of the drawing tools (sketch_draw.DrawTool, sketch_infer) and by the
Midpoint constraint tool (sketch_constrain_tools.Midpoint). Never raises.
"""

from . import log, warn

ARC = "Part::GeomArcOfCircle"
TOLERANCE = 1e-6  # mm: the constraints must be met this well, else everything is taken back


class Held:
    """One point held at the middle of an arc: `line` the hidden spoke, `chord` the hidden
    chord, `arc`, `point` (geo, pos), `shown` the index of the PointOnObject (the one drawn),
    `constraints` every index of the group."""

    def __init__(self, line, chord, arc, point, shown, constraints):
        self.line = line
        self.chord = chord
        self.arc = arc
        self.point = point
        self.shown = shown
        self.constraints = constraints

    @property
    def helpers(self):
        return [self.line, self.chord]

    def __repr__(self):
        return "Held(line=%d, chord=%d, arc=%d, point=%r, constraints=%r)" % (
            self.line,
            self.chord,
            self.arc,
            self.point,
            self.constraints,
        )


def _type_of(sketch, geo):
    try:
        if geo >= 0:
            return sketch.Geometry[geo].TypeId
        return list(sketch.ExternalGeo)[-geo - 1].TypeId
    except Exception:
        return ""


def _geometry(sketch, geo):
    if geo >= 0:
        return sketch.Geometry[geo]
    return list(sketch.ExternalGeo)[-geo - 1]


def _pos(value):
    """A constraint's point position as an int (FreeCAD gives ints; 0 = the whole curve)."""
    try:
        return int(value)
    except Exception:
        return 0


def _joins(c, a, b):
    """Is constraint `c` a Coincident between points `a` and `b` ((geo, pos) each)?"""
    if c.Type != "Coincident":
        return False
    first, second = (c.First, _pos(c.FirstPos)), (c.Second, _pos(c.SecondPos))
    return (first, second) in ((a, b), (b, a))


# -- reading --------------------------------------------------------------------------------------
def groups(sketch):
    """Every point the sketch holds at the middle of an arc (Held), found from its
    constraints: a Perpendicular between two hidden helper lines, one from an arc's centre to
    a point on the arc, the other between the arc's two ends. [] when there is none or the
    sketch cannot be read."""
    from . import sketch_helpers

    try:
        constraints = list(sketch.Constraints)
        hidden = sketch_helpers.hidden(sketch)
    except Exception:
        return []
    if not hidden:
        return []
    joins = {}  # (geo, pos) of a hidden line's end -> [(constraint index, the other point)]
    for j, d in enumerate(constraints):
        try:
            if d.Type != "Coincident":
                continue
            a, b = (d.First, _pos(d.FirstPos)), (d.Second, _pos(d.SecondPos))
            for mine, other in ((a, b), (b, a)):
                if mine[0] in hidden:
                    joins.setdefault(mine, []).append((j, other))
        except Exception:
            continue
    out = []
    for i, c in enumerate(constraints):
        try:
            if c.Type != "Perpendicular" or _pos(c.FirstPos) or _pos(c.SecondPos):
                continue
            pair = (c.First, c.Second)
            if not all(g in hidden for g in pair):
                continue
            for line, chord in (pair, pair[::-1]):
                found = _group(sketch, constraints, joins, i, line, chord)
                if found is not None:
                    out.append(found)
                    break
        except Exception:
            continue
    return out


def _group(sketch, constraints, joins, perpendicular, line, chord):
    """The Held of spoke `line` and chord `chord`, or None when they hold no arc middle."""
    starts = [(j, p) for j, p in joins.get((line, 1), []) if p[1] == 3]
    if not starts:
        return None
    centre, (arc, _centre_pos) = starts[0]
    if _type_of(sketch, arc) != ARC:
        return None
    ends = joins.get((line, 2), [])
    if not ends:
        return None
    end, point = ends[0]
    first = [j for j, p in joins.get((chord, 1), []) if p == (arc, 1)]
    last = [j for j, p in joins.get((chord, 2), []) if p == (arc, 2)]
    if not first or not last:
        return None
    shown = None
    for j, d in enumerate(constraints):
        if d.Type == "PointOnObject" and (d.First, _pos(d.FirstPos)) == point and d.Second == arc:
            shown = j
            break
    if shown is None:
        return None
    members = sorted({perpendicular, centre, end, first[0], last[0], shown})
    return Held(line, chord, arc, point, shown, members)


def held_at(sketch, point, arc):
    """The Held that keeps `point` at the middle of `arc`, or None."""
    for g in groups(sketch):
        if g.point == tuple(point) and g.arc == arc:
            return g
    return None


def middle(sketch, arc):
    """The middle of arc `arc` (an App.Vector in sketch coordinates)."""
    g = _geometry(sketch, arc)
    return g.value((g.FirstParameter + g.LastParameter) / 2.0)


# -- adding ---------------------------------------------------------------------------------------
def hold(sketch, point, arc, move=True):
    """Hold the sketch point `point` (geo, pos) at the middle of arc `arc` (negative: a
    projected arc). Inside the caller's undo step. `move`: the point is first put at the
    arc's middle (started far off, the solver can settle with the constraints unmet). The
    sketch is left solved. Returns the indices of the constraints added; [] when it is so
    already or cannot be (then nothing of it is left: the point stays where it is)."""
    try:
        return _hold(sketch, tuple(point), arc, move)
    except Exception as exc:
        warn("sketch: the point was not held at the arc's middle: %s" % exc)
        return []


def _hold(sketch, point, arc, move):
    import FreeCAD as App
    import Part
    import Sketcher

    if _type_of(sketch, arc) != ARC or point[0] == arc:
        return []
    if held_at(sketch, point, arc) is not None:
        return []
    if move and point[0] >= 0:
        try:
            sketch.moveGeometry(point[0], point[1], middle(sketch, arc), False)
        except Exception:
            pass
    g = _geometry(sketch, arc)
    where = sketch.getPoint(point[0], point[1])
    centre = App.Vector(g.Center.x, g.Center.y, 0)
    if (where - centre).Length < TOLERANCE:
        return []
    first_geo = len(sketch.Geometry)
    first = len(sketch.Constraints)
    line = sketch.addGeometry(Part.LineSegment(centre, App.Vector(where.x, where.y, 0)), True)
    a, b = g.StartPoint, g.EndPoint
    chord = sketch.addGeometry(
        Part.LineSegment(App.Vector(a.x, a.y, 0), App.Vector(b.x, b.y, 0)), True
    )
    on_arc = any(
        c.Type == "PointOnObject" and (c.First, _pos(c.FirstPos)) == point and c.Second == arc
        for c in sketch.Constraints
    )
    wanted = [
        Sketcher.Constraint("Coincident", line, 1, arc, 3),
        Sketcher.Constraint("Coincident", line, 2, point[0], point[1]),
        Sketcher.Constraint("Coincident", chord, 1, arc, 1),
        Sketcher.Constraint("Coincident", chord, 2, arc, 2),
    ]
    if not on_arc:
        wanted.append(Sketcher.Constraint("PointOnObject", point[0], point[1], arc))
    wanted.append(Sketcher.Constraint("Perpendicular", line, chord))
    sketch.addConstraint(wanted)
    added = list(range(first, len(sketch.Constraints)))
    code = sketch.solve()
    bad = {i - 1 for i in getattr(sketch, "ConflictingConstraints", ())}
    bad |= {i - 1 for i in getattr(sketch, "RedundantConstraints", ())}
    unmet = any(abs(sketch.calculateConstraintError(i)) > TOLERANCE for i in added)
    if code != 0 or unmet or bad & set(added):
        # everything taken back: ours, then the helpers
        for i in reversed(added):
            if i < len(sketch.Constraints):
                sketch.delConstraint(i)
        if len(sketch.Geometry) > first_geo:
            sketch.delGeometries(list(range(first_geo, len(sketch.Geometry))))
        sketch.solve()
        log(
            "sketch: the point (curve %d) cannot be held at the middle of curve %d (solver %s)"
            % (point[0] + 1, arc + 1, code)
        )
        return []
    _unseen(sketch, [line, chord], point, arc)
    log("sketch: point of curve %d held at the middle of arc %d" % (point[0] + 1, arc + 1))
    return added


def _unseen(sketch, lines, point, arc):
    """The helper lines on the hidden layer; every constraint of the group but the
    PointOnObject (the one shown, at the point) in the virtual space."""
    from . import sketch_helpers

    try:
        sketch_helpers.hide(sketch, lines)
    except Exception as exc:
        warn("sketch: the arc middle's helper lines stay visible (%s)" % exc)
    found = held_at(sketch, point, arc)
    if found is None:
        return
    hidden = [i for i in found.constraints if i != found.shown]
    try:
        sketch.setVirtualSpace(hidden, True)
    except Exception as exc:
        warn("sketch: the arc middle's constraints stay visible (%s)" % exc)
    _install()


def _install():
    """The open sketch's hidden layer stays undrawn (sketch_helpers.made); no window: no-op."""
    try:
        import FreeCAD as App

        if not App.GuiUp:
            return
        from . import sketch_helpers, sketch_mode

        session = sketch_mode.current()
        if session is not None:
            sketch_helpers.made(session)
    except Exception as exc:
        warn("sketch: %s" % exc)


# -- deleting -------------------------------------------------------------------------------------
def delete_also(sketch, names):
    """The selection names ("Constraint5", "Edge9") to delete with the selected `names`
    (short names: "Edge3", "Vertex7", "Constraint2"), so that a point held at an arc's middle
    goes as one constraint: when its shown constraint (or any of its constraints), its arc,
    the curve its point belongs to, the point itself or the arc's centre is selected, every
    constraint of the group and its helper lines go too (FreeCAD's Delete would leave the
    helpers behind, or half the group). [] when nothing is to add."""
    try:
        found = groups(sketch)
        if not found:
            return []
        constraints, edges, vertices = set(), set(), set()
        for name in names:
            if name.startswith("Constraint"):
                constraints.add(int(name[len("Constraint") :]) - 1)
            elif name.startswith("Edge"):
                edges.add(int(name[len("Edge") :]) - 1)
            elif name.startswith("Vertex"):
                geo, pos = sketch.getGeoVertexIndex(int(name[len("Vertex") :]) - 1)
                vertices.add((geo, _pos(pos)))
        extra = []
        for g in found:
            hit = (
                constraints & set(g.constraints)
                or g.arc in edges
                or g.point[0] in edges
                or g.point in vertices
                or (g.arc, 3) in vertices
            )
            if not hit:
                continue
            extra += ["Constraint%d" % (i + 1) for i in g.constraints if i not in constraints]
            extra += ["Edge%d" % (h + 1) for h in g.helpers]
        return [n for n in dict.fromkeys(extra) if n not in names]
    except Exception as exc:
        warn("sketch: arc middles not looked at for Delete: %s" % exc)
        return []
