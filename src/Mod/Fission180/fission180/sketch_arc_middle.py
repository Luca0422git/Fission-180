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

FreeCAD draws none of it: every constraint of the group is in the sketch's virtual space.
Fission 180 draws Fusion's midpoint glyph, a small triangle beside the point
(sketch_right_angles.RightAngleMarks, with the right-angle marks: the constraint glyphs'
colour, hidden with Show Constraints); a click on it selects the group (its point-on-arc
constraint, `shown`: sketch_select), drawn in the selection colour then. The group and
its helpers are one thing for Delete: the triangle, the point, the arc or the arc's
centre selected and Delete takes all of it in the one undo step of the delete
(sketch_mode.delete_in_sketch: delete_also). Nothing is stored besides the sketch itself:
a group is recognised from its constraints (groups), so it survives save and reopen.

Used by the snap of the drawing tools (sketch_draw.DrawTool, sketch_infer) and by the
Midpoint constraint tool (sketch_constrain_tools.Midpoint). Never raises.
"""

from . import log, warn
from . import sketch_solved
from . import transactions
from .sketch_helpers import unseen
from .i18n import tr

ARC = "Part::GeomArcOfCircle"
TOLERANCE = 1e-6  # mm: the constraints must be met this well, else everything is taken back


class Held:
    """One point held at the middle of an arc: `line` the hidden spoke, `chord` the hidden
    chord, `arc`, `point` (geo, pos), `shown` the index of the PointOnObject (the one a click
    on the triangle selects), `constraints` every index of the group."""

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
        return "Held(line=%d, chord=%d, arc=%d, point=%r, constraints=%r)" % (  # no-tr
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
    code_before = sketch_solved.solve(sketch)  # (a sketch that fails already: only ours are judged)
    first_geo = len(sketch.Geometry)
    first = len(sketch.Constraints)
    line = sketch.addGeometry(unseen(Part.LineSegment(centre, App.Vector(where.x, where.y, 0))), True)
    a, b = g.StartPoint, g.EndPoint
    chord = sketch.addGeometry(
        unseen(Part.LineSegment(App.Vector(a.x, a.y, 0), App.Vector(b.x, b.y, 0))), True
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
    code = sketch_solved.solve(sketch)
    bad = {i - 1 for i in getattr(sketch, "ConflictingConstraints", ())}
    bad |= {i - 1 for i in getattr(sketch, "RedundantConstraints", ())}
    unmet = any(abs(sketch.calculateConstraintError(i)) > TOLERANCE for i in added)
    if (code != 0 and code_before == 0) or unmet or bad & set(added):
        # everything taken back: ours, then the helpers
        sketch_solved.take_out(sketch, [i for i in added if i < len(sketch.Constraints)])
        if len(sketch.Geometry) > first_geo:
            sketch.delGeometries(list(range(first_geo, len(sketch.Geometry))))
        sketch_solved.solve(sketch)
        log(
            "sketch: the point (curve %d) cannot be held at the middle of curve %d (solver %s)"
            % (point[0] + 1, arc + 1, code)
        )
        return []
    _unseen(sketch, [line, chord], point, arc)
    log("sketch: point of curve %d held at the middle of arc %d" % (point[0] + 1, arc + 1))
    return added


def _unseen(sketch, lines, point, arc):
    """The helper lines on the hidden layer; every constraint of the group in the virtual
    space (Fission 180 draws the triangle: sketch_right_angles)."""
    from . import sketch_helpers

    try:
        sketch_helpers.hide(sketch, lines)
    except Exception as exc:
        warn("sketch: the arc middle's helper lines stay visible (%s)" % exc)
    found = held_at(sketch, point, arc)
    if found is None:
        return
    try:
        sketch.setVirtualSpace(list(found.constraints), True)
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
    """The selection names to delete with the selected `names`: _middles_also, and the lines
    that belong to a deleted spline (_frames_also). [] when nothing is to add."""
    extra = _middles_also(sketch, names)
    return extra + [n for n in _frames_also(sketch, list(names) + extra) if n not in extra]


def _frames_also(sketch, names):
    """A conic's two guide lines, a spline's tangent handles and the hidden lines of a mirrored
    half circle, deleted with it: FreeCAD's
    Delete takes the control points they are joined to and left the lines lying there (the
    bug hunt of 2026-12-21)."""
    try:
        from . import sketch_build, sketch_mirror_link, sketch_spline_edit

        lines, curves = set(), set()
        for name in names:
            if name.startswith("Edge"):
                geo = int(name[len("Edge") :]) - 1
                if 0 <= geo < len(sketch.Geometry):
                    curves.add(geo)
                    lines |= set(sketch_build.conic_guides(sketch, geo))
                    lines |= set(sketch_spline_edit.handle_lines(sketch, geo))
        lines |= sketch_mirror_link.legs_of(sketch, curves)
        return [n for n in ("Edge%d" % (i + 1) for i in sorted(lines)) if n not in names]
    except Exception as exc:
        warn("sketch: a spline's own lines not looked at for Delete: %s" % exc)
        return []


def _middles_also(sketch, names):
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


# -- edits that cut, split or grow an arc ---------------------------------------------------------
def release(sketch, arcs):
    """Before an edit that cuts, splits or grows the arcs `arcs` (Trim, Break, Extend, also
    the AI's): the points held at their middles are let go. Their helper lines go (with
    the constraints on them); each point stays where it is, on the arc (its point-on-arc
    constraint is shown again). The arcs' own indices do not change (the helpers always
    come after their arc). Returns what rehold() needs, after the edit. Never raises."""
    try:
        arcs = set(arcs)
        found = [g for g in groups(sketch) if g.arc in arcs]
        if not found:
            return []
        ids = [f.Id for f in sketch.GeometryFacadeList]
        records = []
        for g in found:
            curve = _geometry(sketch, g.arc)
            records.append(
                {
                    "point": (ids[g.point[0]], g.point[1]) if g.point[0] >= 0 else None,
                    "centre": (curve.Center.x, curve.Center.y),
                    "radius": curve.Radius,
                }
            )
        sketch.delGeometries(sorted({h for g in found for h in g.helpers}))
        index = {f.Id: i for i, f in enumerate(sketch.GeometryFacadeList)}
        for r in records:
            if r["point"] is None or r["point"][0] not in index:
                continue
            key = (index[r["point"][0]], r["point"][1])
            for i, c in enumerate(sketch.Constraints):
                if (
                    c.Type == "PointOnObject"
                    and (c.First, _pos(c.FirstPos)) == key
                    and c.InVirtualSpace
                ):
                    sketch.setVirtualSpace(i, False)
        log("sketch: %d arc middle(s) let go for the edit" % len(records))
        return records
    except Exception as exc:
        warn("sketch: arc middles not let go: %s" % exc)
        return []


def rehold(sketch, records):
    """After the edit: each point release() let go is held again at the middle of an arc of
    the same circle whose middle it still is (an edit that left the middle where it was),
    else it stays where it is, on the arc. Inside the edit's undo step. Returns how many
    were held again. Never raises."""
    if not records:
        return 0
    held = 0
    try:
        sketch_solved.solve(sketch)
        index = {f.Id: i for i, f in enumerate(sketch.GeometryFacadeList)}
        geometry = sketch.Geometry
        for r in records:
            if r["point"] is None or r["point"][0] not in index:
                continue
            key = (index[r["point"][0]], r["point"][1])
            where = sketch.getPoint(*key)
            for i, g in enumerate(geometry):
                if g.TypeId != ARC or i == key[0]:
                    continue
                if abs(g.Radius - r["radius"]) > TOLERANCE:
                    continue
                if abs(g.Center.x - r["centre"][0]) + abs(g.Center.y - r["centre"][1]) > TOLERANCE:
                    continue
                if (middle(sketch, i) - where).Length > TOLERANCE:
                    continue
                if hold(sketch, key, i, move=False):
                    held += 1
                break
    except Exception as exc:
        warn("sketch: arc middles not held again: %s" % exc)
    return held


# -- designs made before: a visible construction line and four constraints --------------------
def old_groups(sketch):
    """Midpoints the Midpoint tool made on arcs before 0.1.0-beta.4.5.1: a visible
    construction line from the arc's centre to the point, the arc's ends Symmetric about it,
    the point on the arc. [(line, arc, point)]."""
    from . import sketch_helpers

    try:
        constraints = list(sketch.Constraints)
        hidden = sketch_helpers.hidden(sketch)
    except Exception:
        return []
    out = []
    for c in constraints:
        try:
            if c.Type != "Symmetric" or c.First != c.Second or _pos(c.ThirdPos) != 0:
                continue
            if {_pos(c.FirstPos), _pos(c.SecondPos)} != {1, 2}:
                continue
            arc, line = c.First, c.Third
            if line < 0 or line in hidden or _type_of(sketch, arc) != ARC:
                continue
            if _type_of(sketch, line) != "Part::GeomLineSegment":
                continue
            if not sketch.getConstruction(line):
                continue
            centre = any(_joins(d, (line, 1), (arc, 3)) for d in constraints)
            point = None
            for d in constraints:
                if d.Type != "Coincident":
                    continue
                if (d.First, _pos(d.FirstPos)) == (line, 2) and d.Second != line:
                    point = (d.Second, _pos(d.SecondPos))
                elif (d.Second, _pos(d.SecondPos)) == (line, 2) and d.First != line:
                    point = (d.First, _pos(d.FirstPos))
            if not centre or point is None:
                continue
            on_arc = any(
                d.Type == "PointOnObject"
                and (d.First, _pos(d.FirstPos)) == point
                and d.Second == arc
                for d in constraints
            )
            if on_arc:
                out.append((line, arc, point))
        except Exception:
            continue
    return out


def upgrade(sketch):
    """A sketch opened for editing: midpoints of the old form (old_groups) become today's
    (the visible construction line and its constraints go, the point is held by hidden
    helpers: hold), the geometry stays where it is; one undo step "Update midpoints".
    Returns how many were changed. Never raises."""
    found = old_groups(sketch)
    if not found:
        return 0
    doc = sketch.Document
    done = 0
    doc.openTransaction(tr("Update midpoints"))
    try:
        ids = [f.Id for f in sketch.GeometryFacadeList]
        keep = [
            (ids[point[0]] if point[0] >= 0 else None, point[1], ids[arc] if arc >= 0 else arc)
            for _line, arc, point in found
        ]
        sketch.delGeometries(sorted({line for line, _arc, _point in found}))
        index = {f.Id: i for i, f in enumerate(sketch.GeometryFacadeList)}
        for point_id, pos, arc_id in keep:
            arc = index.get(arc_id) if arc_id is not None and arc_id >= 0 else arc_id
            if point_id is None or point_id not in index or arc is None:
                continue
            if hold(sketch, (index[point_id], pos), arc, move=False):
                done += 1
        sketch_solved.solve(sketch)
    except Exception as exc:
        transactions.close(doc, abort=True)
        warn("sketch: the older midpoints were not updated: %s" % exc)
        return 0
    transactions.close(doc)
    log("sketch %s: %d older midpoint(s) updated" % (sketch.Label, done))
    return done


# -- the glyph -------------------------------------------------------------------------------------
GLYPH_OFF_PX = 11.0  # the triangle's centre this far beside the point, away from the centre
GLYPH_PX = 4.5  # its half width on the screen


def glyphs(sketch):
    """[(point (x, y), outward unit (x, y), the name a click on it selects)] of the
    sketch's held arc middles: where sketch_right_angles draws Fusion's midpoint triangle."""
    out = []
    for g in groups(sketch):
        try:
            p = sketch.getPoint(*g.point)
            c = _geometry(sketch, g.arc).Center
            d = (p.x - c.x, p.y - c.y)
            n = (d[0] ** 2 + d[1] ** 2) ** 0.5
            u = (d[0] / n, d[1] / n) if n > 1e-12 else (0.0, 1.0)
            out.append(((p.x, p.y), u, "Constraint%d" % (g.shown + 1)))
        except Exception:
            continue
    return out


def glyph_centre(point, outward, px):
    return (point[0] + outward[0] * GLYPH_OFF_PX * px, point[1] + outward[1] * GLYPH_OFF_PX * px)


def glyph_at(sketch, raw, px):
    """The selection name of the triangle under sketch point `raw` (`px`: mm per screen
    pixel), or None."""
    best = None
    for point, outward, name in glyphs(sketch):
        c = glyph_centre(point, outward, px)
        d = ((raw[0] - c[0]) ** 2 + (raw[1] - c[1]) ** 2) ** 0.5
        if d <= (GLYPH_PX + 2.0) * px and (best is None or d < best[0]):
            best = (d, name)
    return best[1] if best is not None else None
