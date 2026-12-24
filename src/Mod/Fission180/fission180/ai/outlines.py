# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shapes an AI drew in a sketch made fully defined (outline_core.py plans the constraints
and dimensions, this puts them on the sketch). FreeCAD's solver has the last word: a plan it
finds redundant or in conflict, or that moves a curve, is taken back whole and the shape stays
as it was drawn, held as before (core.join_curves). Needs FreeCAD."""

import math
import re

import FreeCAD as App

from . import outline_core, person_units

MOVED = 1e-5  # mm: a curve further than this from where it was drawn has moved
_PATH = re.compile(r"^(?:geometry|curves)\[(\d+)\]\.(\w+)(?:\[(\d+)\])?(?:\.(\w+))?(?:\[(\d+)\])?$")


def paths_of(given, item):
    """{(piece, point 1 | 2 | 3, "x" | "y" | "r"): (path, formula)} of the coordinates of the
    call's item number `item` given as a parameter ({path: (formula, value)}). piece: the
    side of a polyline, the number of a segment, 0 for a line, arc or circle."""
    out = {}
    for path, (formula, _value) in (given or {}).items():
        match = _PATH.match(path)
        if not match or int(match.group(1)) != item:
            continue
        kind, first, inner, last = match.group(2), match.group(3), match.group(4), match.group(5)
        if first is None:
            continue
        if kind == "polyline" and last is not None and inner is None:
            out[(int(first), 1, "xy"[int(last)])] = (path, formula)
        elif kind == "segments" and inner in ("line", "arc") and last is not None:
            key = _place(inner, int(last))
            if key:
                out[(int(first),) + key] = (path, formula)
        elif kind in ("line", "arc", "point", "circle") and inner is None and last is None:
            if kind == "circle" and path.startswith("geometry"):
                continue  # (it has its own dimensions: formulas.bind_geometry)
            key = _place(kind, int(first))
            if key:
                out[(0,) + key] = (path, formula)
    return out


def _place(kind, k):
    if kind == "line":
        return (1 + k // 2, "xy"[k % 2])
    if kind == "point":
        return (1, "xy"[k])
    return ((3, "x"), (3, "y"), (3, "r"))[k] if k < 3 else None


def _curve(geo):
    """A curve as outline_core reads it, or None."""
    import Part

    if isinstance(geo, Part.LineSegment):
        return ("line", _p(geo.StartPoint), _p(geo.EndPoint))
    if isinstance(geo, Part.ArcOfCircle):
        return ("arc", _p(geo.Center), geo.Radius, _p(geo.StartPoint), _p(geo.EndPoint))
    if isinstance(geo, Part.Circle):
        return ("circle", _p(geo.Center), geo.Radius)
    if isinstance(geo, Part.Point):
        return ("point", (geo.X, geo.Y))
    if isinstance(geo, Part.BSplineCurve) and not geo.isPeriodic() and not geo.isClosed():
        return ("fixed", _p(geo.StartPoint), _p(geo.EndPoint))
    return None


def _p(v):
    return (v.x, v.y)


def _state(sketch):
    rows = []
    for geo in sketch.Geometry:
        row = []
        for name in ("StartPoint", "EndPoint", "Center"):
            p = getattr(geo, name, None)
            if p is not None:
                row += [p.x, p.y]
        if hasattr(geo, "Radius"):
            row.append(geo.Radius)
        rows.append(row)
    return rows


def _same(before, now, moved=MOVED):
    return len(before) == len(now) and all(
        len(a) == len(b) and all(abs(x - y) <= moved for x, y in zip(a, b))
        for a, b in zip(before, now)
    )


def _put(sketch, pairs, moved=MOVED, tries=4):
    """Add [(constraint, name or None)] to curves that already fit them. Returns {number in
    pairs: constraint index}, or None when the solver would not have them (all taken back)."""
    first = len(sketch.Constraints)
    before = _state(sketch)
    left = list(range(len(pairs)))
    for _try in range(tries):
        sketch.addConstraint([pairs[n][0] for n in left])
        solved = sketch.solve()
        extra = set()
        for kind in (
            "RedundantConstraints",
            "ConflictingConstraints",
            "PartiallyRedundantConstraints",
        ):
            extra |= {i - 1 - first for i in getattr(sketch, kind, None) or []}
        if solved == 0 and not extra and _same(before, _state(sketch), moved):
            out = {n: first + i for i, n in enumerate(left)}
            for n, index in out.items():
                if pairs[n][1]:
                    sketch.renameConstraint(index, pairs[n][1])
            return out
        for index in range(len(sketch.Constraints) - 1, first - 1, -1):
            sketch.delConstraint(index)
        sketch.solve()
        extra = {i for i in extra if 0 <= i < len(left)}
        if not extra:
            break
        left = [n for i, n in enumerate(left) if i not in extra]
        if not left:
            break
    return None


def _constraint(item, where):
    """The Sketcher constraint of a plan's item; where: outline curve -> sketch curve."""

    import Sketcher

    def at(i):
        return where[i] if i >= 0 else i

    kind, args = item["kind"], item["args"]
    if kind == "Symmetric":
        a, pa, b, pb, axis = args
        return Sketcher.Constraint(kind, at(a), pa, at(b), pb, axis)
    if kind == "PointOnObject":
        return Sketcher.Constraint(kind, at(args[0]), args[1], args[2])
    if len(args) == 4:
        numbers = [at(args[0]), args[1], at(args[2]), args[3]]
    elif len(args) == 2:
        numbers = [at(args[0]), at(args[1])]
    else:
        numbers = [at(args[0])]
    if "value" in item:
        numbers.append(float(item["value"]))
    return Sketcher.Constraint(kind, *numbers)


SIZES = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")
OWN = "OutlineNames"  # sketch property: the names of the outlines dimensioned here
_OWN_WORD = re.compile(
    r"^(width|height|flat|angle|major|minor|radius|equal|mirror|level|axis|fixed|side|diameter|[whxyr])\d*$"
)


def _remember(sketch, name):
    if OWN not in sketch.PropertiesList:
        sketch.addProperty(
            "App::PropertyStringList", OWN, "Fission180", "Outlines an AI drew: their own sizes"
        )
        sketch.setEditorMode(OWN, 2)
    if name not in getattr(sketch, OWN):
        setattr(sketch, OWN, list(getattr(sketch, OWN)) + [name])


def own(sketch):
    """{constraint index: constraint} of the dimensions, equalities and symmetries define()
    put on by itself: what the AI or the person asks for later goes before them."""
    names = set(getattr(sketch, OWN, None) or [])
    out = {}
    for i, c in enumerate(sketch.Constraints):
        head, _dot, tail = c.Name.partition(".")
        if head in names and _OWN_WORD.match(tail):
            out[i] = c
    return out


def take_out(sketch, names):
    """Take these named constraints out: [(name, constraint, its value or None)] for
    put_back, in their order."""
    _name_driven(sketch)
    out = []
    for i, c in enumerate(sketch.Constraints):
        if c.Name in names:
            size = c.Value if c.Type in SIZES else None
            out.append((i, c.Name, c, size))
    for i, _name, _c, _size in reversed(out):
        sketch.delConstraint(i)
    return [row[1:] for row in out]


def _name_driven(sketch):
    """Unnamed dimensions a formula drives get a name: FreeCAD keeps their formula under their
    number, which changes as others are taken out ("Invalid constraint index: 17")."""
    held = {c.Name for c in sketch.Constraints if c.Name}
    n = 0
    for path, _text in list(sketch.ExpressionEngine):
        found = re.match(r"^\.?Constraints\[(\d+)\]$", path)
        if not found or int(found.group(1)) >= len(sketch.Constraints):
            continue
        index = int(found.group(1))
        if sketch.Constraints[index].Name:
            continue
        n += 1
        while "size%d" % n in held:
            n += 1
        sketch.renameConstraint(index, "size%d" % n)


def put_back(sketch, took):
    """Put constraints take_out() gave back where they still fit; a dimension that does not,
    in a sketch left with freedom by it, comes back measuring what is there now. Returns the
    names of those that did not come back as they were."""
    waiting = []
    for name, constraint, size in took:
        if _fits(sketch, constraint, name, 1e9) is None:  # (the curves go back to them)
            waiting.append((name, constraint, size))
    for name, constraint, size in waiting:
        if size is None or not getattr(sketch, "DoF", 0):
            continue
        now = _measured(sketch, constraint)
        if now is not None and abs(now) > 1e-6:
            again = _with_value(constraint, now)
            if again is not None:
                _fits(sketch, again, name)
    return [name for name, _constraint, _size in waiting]


def _fits(sketch, constraint, name, moved=MOVED):
    made = _put(sketch, [(constraint, name)], moved, tries=1)
    return None if made is None else made[0]


def _num(mm):
    return person_units.number(mm, person_units.unit())


def _unit_after():
    """ " in" in a design in inches; a design in mm does not say it with each dimension."""
    name = person_units.unit()[0]
    return "" if name == "mm" else " " + name


def _measured(sketch, c):
    try:
        if c.Type in ("Radius", "Diameter"):
            return sketch.Geometry[c.First].Radius * (2.0 if c.Type == "Diameter" else 1.0)
        if c.Second == -2000:
            return None
        a, b = sketch.getPoint(c.First, c.FirstPos), sketch.getPoint(c.Second, c.SecondPos)
        return {"DistanceX": b.x - a.x, "DistanceY": b.y - a.y, "Distance": (b - a).Length}[c.Type]
    except Exception:
        return None


def _with_value(c, value):
    import Sketcher

    if c.Type in ("Radius", "Diameter"):
        return Sketcher.Constraint(c.Type, c.First, value)
    if c.Type != "Distance" and value < 0:  # (the other way round now)
        return Sketcher.Constraint(c.Type, c.Second, c.SecondPos, c.First, c.FirstPos, -value)
    return Sketcher.Constraint(c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, value)


def free_name(sketch, name):
    """`name`, or name2, name3... when the sketch has dimensions called <name>.something."""
    held = {c.Name.split(".", 1)[0] for c in sketch.Constraints if c.Name}
    out, n = name, 1
    while out in held:
        n += 1
        out = "%s%d" % (name, n)
    return out


def define(sketch, indexes, name, measure="sizes", given=None, notes=None):
    """The curves `indexes` of the sketch, one outline or path, made fully defined. given:
    paths_of(). Returns {path of the call: constraint index} of the values that now follow a
    parameter, or None when nothing was put on."""
    indexes = [i for i in indexes if _curve(sketch.Geometry[i]) is not None]
    curves = [_curve(sketch.Geometry[i]) for i in indexes]
    if not curves:
        return None
    given = {k: v for k, v in (given or {}).items() if k[0] < len(curves)}
    formulas = {k: v[1] for k, v in given.items()}
    name = free_name(sketch, name)
    near = outline_core.tolerance(curves)
    items = outline_core.plan(curves, name, formulas, measure, near)
    if not items:
        return None
    pairs = [(_constraint(item, indexes), item.get("name")) for item in items]
    points = 0
    for n, item in enumerate(items):  # (a spline that shows its points: each is held, not the curve)
        if item["kind"] == "Block":
            held = _points_held(sketch, indexes[item["args"][0]])
            if held:
                pairs[n] = (held[0], item.get("name"))
                pairs += [(c, None) for c in held[1:]]
                points += 1
    made = _put(sketch, pairs, max(MOVED, 2 * near if near > outline_core.NEAR else 0))
    if made is None:
        return None
    made = {n: index for n, index in made.items() if n < len(items)}
    _remember(sketch, name)
    tied = {}
    for n, index in made.items():
        key = items[n].get("key")
        if key is not None:
            tied[given[key][0]] = index
    # (one more corner on the same line, given with the same formula: held by the line)
    said = {(k[2], given[k][1]) for k in given if given[k][0] in tied}
    for key, (path, formula) in given.items():
        if path not in tied and (key[2], formula) in said:
            tied[path] = None
    for path in _held_by_the_rest(sketch, indexes, given, tied):
        tied[path] = None
    if notes is not None:
        text = outline_core.words(
            [dict(items[n], formula=_said(items[n], formulas)) for n in sorted(made)],
            num=_num,
            unit=_unit_after(),
        )
        if text:
            notes.append("Dimensions of the outline: %s." % text)
        if points:
            notes.append(
                "Its spline is held by its fit points (each has a Fix): unfix one to move it."
            )
        if sum(c[0] == "fixed" for c in curves) > points:
            notes.append(
                "Its spline is held as drawn (Fix): sketch_constraint unfix before you change it."
            )
    return tied


def _said(item, formulas):
    text = formulas.get(item.get("key"))
    return "2 * (%s)" % text if text and item["kind"] == "Diameter" else text


def _held_by_the_rest(sketch, indexes, given, tied):
    """The paths of `given` that no dimension took and that follow their formula all the same (the
    far end of a half round whose near end follows): the answer said they did not (blind round
    3). Tried: each parameter a little larger, on the sketch itself, which is put back."""
    from .. import parameters

    doc = sketch.Document
    left = {key: row for key, row in given.items() if row[0] not in tied}
    rows = {key: row for key, row in given.items() if tied.get(row[0]) is not None}
    if not left or not rows:
        return []
    names = parameters.user_names(doc)
    used = {n for _path, text in given.values() for n in parameters._names_in(text) if n in names}

    def larger(text, name):
        text = re.sub(r"[^\W\d]\w*", lambda m: "(%s * 1.07)" % name if m[0] == name else m[0], text)
        return parameters.read(doc, text, "length").value

    def now(key):
        geo, (_piece, pos, what) = sketch.Geometry[indexes[key[0]]], key
        if what == "r":
            return geo.Radius
        return getattr(sketch.getPoint(indexes[key[0]], pos), what)

    held, constraints, geometry = {row[0] for row in left.values()}, sketch.Constraints, None
    try:
        geometry = sketch.Geometry
        for name in used:
            trial = sketch.Constraints
            for key, (path, text) in rows.items():
                c = trial[tied[path]]
                trial[tied[path]] = _named(
                    _with_value(c, larger(text, name) * (2.0 if c.Type == "Diameter" else 1.0)), c
                )
            sketch.Constraints = trial
            if sketch.solve() != 0:
                return []
            for key, (path, text) in left.items():
                if abs(now(key) - larger(text, name)) > 1e-5:
                    held.discard(path)
            sketch.Constraints = constraints
            sketch.Geometry = geometry
        return sorted(held)
    except Exception:
        return []
    finally:
        if geometry is not None:
            sketch.Constraints = constraints
            sketch.Geometry = geometry
            sketch.solve()


def _named(constraint, like):
    constraint.Name = like.Name
    return constraint


def polygon(sketch, first, sides, name):
    """A regular polygon just drawn (its sides from curve `first`, corners joined): on a
    construction circle, sides equal, <name>.radius, .x and .y."""
    import Part
    import Sketcher

    corners = [sketch.Geometry[first + i].StartPoint for i in range(sides)]
    cx = sum(p.x for p in corners) / sides
    cy = sum(p.y for p in corners) / sides
    centre = App.Vector(cx, cy, 0)
    r = (corners[0] - centre).Length
    round_ = sketch.addGeometry(Part.Circle(centre, App.Vector(0, 0, 1), r), True)
    name = free_name(sketch, name)
    pairs = [
        (Sketcher.Constraint("PointOnObject", first + i, 1, round_), None) for i in range(sides)
    ]
    pairs += [(Sketcher.Constraint("Equal", first, first + i), None) for i in range(1, sides)]
    side = sketch.Geometry[first]
    step = side.EndPoint - side.StartPoint
    if abs(step.y) < 1e-7:
        pairs.append((Sketcher.Constraint("Horizontal", first), None))
    elif abs(step.x) < 1e-7:
        pairs.append((Sketcher.Constraint("Vertical", first), None))
    elif abs(side.StartPoint.y - cy) < 1e-7:
        pairs.append((Sketcher.Constraint("Horizontal", first, 1, round_, 3), None))
    else:
        turn = math.atan2(step.y, step.x)
        pairs.append((Sketcher.Constraint("Angle", first, turn), name + ".angle"))
    pairs.append((Sketcher.Constraint("Radius", round_, r), name + ".radius"))
    pairs += _centre(round_, cx, cy, name)
    if _put(sketch, pairs) is None:
        sketch.delGeometry(round_)
        return False
    _remember(sketch, name)
    return "%s.radius %s" % (name, _num(r) + _unit_after())


def _centre(curve, cx, cy, name):
    import Sketcher

    if math.hypot(cx, cy) < 1e-7:
        return [(Sketcher.Constraint("Coincident", curve, 3, -1, 1), None)]
    return [
        (Sketcher.Constraint("DistanceX", -1, 1, curve, 3, cx), name + ".x"),
        (Sketcher.Constraint("DistanceY", -1, 1, curve, 3, cy), name + ".y"),
    ]


def ellipse(sketch, curve, cx, cy, major, minor, name):
    """An ellipse just drawn: its axes shown (construction), <name>.major and .minor (its
    radii along X and Y, as they were given), .x and .y."""
    import Part
    import Sketcher

    before = len(sketch.Geometry)
    sketch.exposeInternalGeometry(curve)
    lines = [
        i
        for i in range(before, len(sketch.Geometry))
        if isinstance(sketch.Geometry[i], Part.LineSegment)
    ]
    if len(lines) != 2:
        return False
    lines.sort(key=lambda i: -sketch.Geometry[i].length())
    name = free_name(sketch, name)
    tall = minor > major  # (the longer axis, lines[0], is then the one along Y)
    along_x, along_y = (lines[1], lines[0]) if tall else (lines[0], lines[1])
    pairs = [
        (Sketcher.Constraint("Horizontal", along_x), None),
        (Sketcher.Constraint("Distance", curve, 3, along_x, 2, major), name + ".major"),
        (Sketcher.Constraint("Distance", curve, 3, along_y, 2, minor), name + ".minor"),
    ]
    if _put(sketch, pairs + _centre(curve, cx, cy, name)) is None:
        return False
    _remember(sketch, name)
    after = _unit_after()
    return "%s.major %s, %s.minor %s" % (name, _num(major) + after, name, _num(minor) + after)


def _points_held(sketch, curve):
    """The constraints that hold a spline by its fit points, or [] when it does not show them."""
    import Sketcher

    from .. import sketch_fit_points

    return [Sketcher.Constraint("Block", i) for i in sketch_fit_points.holding(sketch, curve)]


def hold(sketch, curve):
    """A free curve no dimension describes (a spline) held as drawn, as Fusion's Fix: by its fit
    points when it shows them."""
    import Sketcher

    points = _points_held(sketch, curve)
    if points and _put(sketch, [(c, None) for c in points], tries=1) is not None:
        return True
    return _put(sketch, [(Sketcher.Constraint("Block", curve), None)]) is not None


class Full:
    """The shapes of one drawing call to be made fully defined once all are drawn. measure:
    "sizes" or "origin" (outline_core.plan); given: {path: (formula, value)} of the call;
    tied: {path: constraint index, None: held by another one} once finish() has run."""

    def __init__(self, measure="sizes", given=None, notes=None):
        self.measure, self.given, self.notes = measure, given or {}, notes
        self.tied = {}
        self.chains = []  # (first curve, how many, name, given)
        self.lines = []  # (curve, given) of single lines: those that meet are one chain
        self.others = []

    def chain(self, first, count, name, item):
        given = paths_of(self.given, item)
        self.chains.append((first, count, name, given))

    def line(self, curve, name, item):
        self.lines.append((curve, name, paths_of(self.given, item)))

    def curves(self, pieces):
        """The open curves of a path: [(first curve, how many, item number)], one outline."""
        if not pieces:
            return
        start = pieces[0][0]
        given = {}
        for first, _count, item in pieces:
            for key, value in paths_of(self.given, item).items():
                given[(key[0] + first - start,) + key[1:]] = value
        self.chains.append((start, sum(p[1] for p in pieces), "path", given))

    def finish(self, sketch):
        for kind, args in self.others:
            said = {"polygon": polygon, "ellipse": ellipse, "hold": hold}[kind](sketch, *args)
            if isinstance(said, str) and self.notes is not None:
                self.notes.append("Dimensions: %s." % said)
        if self.lines:
            indexes = [c for c, _n, _g in self.lines]
            given = {
                (i,) + k[1:]: v for i, line in enumerate(self.lines) for k, v in line[2].items()
            }
            self._define(sketch, indexes, self.lines[0][1], given)
        for first, count, name, given in self.chains:
            if not self._define(sketch, range(first, first + count), name, given):
                from .ops import core

                core.join_curves(sketch, first, count)

    def _define(self, sketch, indexes, name, given):
        tied = define(sketch, list(indexes), name, self.measure, given, self.notes)
        if tied is None:
            return False
        self.tied.update(tied)
        return True
