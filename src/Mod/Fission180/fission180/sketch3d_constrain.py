# SPDX-License-Identifier: LGPL-2.1-or-later
"""Constraints, dimensions, fillets and tangent handles of a sketch's 3D curves, the document
side (no Qt). The curves are sketch3d.py's "3D Curves" object; the solver is
sketch3d_solve_core.py; the decision behind it: docs/fission180/dev/hunt-reports/sketch-3d.md.

Stored on the 3D Curves object, each property made when first needed (a design without 3D
constraints opens and saves as before):

- Constraints3D: one text per constraint (sketch3d_solve_core.Constraint);
- one property per driving dimension (Length1, Angle2, Radius1...), a number of the design like
  any step's size: MODIFY > Change Parameters lists it and a formula can drive it;
- References: the faces, edges and corners of the model that constraints name (m0, m1...),
  found again after an edit of the model like Include 3D Geometry's elements (curves.refind);
- SplineHandles: "spline:place:point": the tangent handles of the splines.

A recompute works out where the points are from the stored places and never writes them; the
functions here that change something write the new places (inside the caller's undo step).
Refusals are ValueErrors with a sentence for the person.
"""

import math

import FreeCAD as App

from . import log, shape_id, warn
from . import sketch3d_core as core
from . import sketch3d_solve_core as solver
from .i18n import tfmt, tjoin, tr, trn

CONS = "Constraints3D"
REFS = "References"
HANDLES = "SplineHandles"
GROUP = "3D Dimensions"
ANGLE_LIMIT = 180.0

Constraint = solver.Constraint


def _vec(p):
    return App.Vector(p[0], p[1], p[2])


def _tuple(v):
    return (v.x, v.y, v.z)


def _property(obj, kind, name, doc, group="3D Sketch", hidden=True):
    if name not in obj.PropertiesList:
        obj.addProperty(kind, name, group, doc)
        if hidden:
            obj.setEditorMode(name, 2)


# -- reading ---------------------------------------------------------------------------------
def texts(obj):
    return list(getattr(obj, CONS, []) or [])


def constraints(obj):
    """[Constraint] (None for a text that cannot be read)."""
    return [solver.parse(t) for t in texts(obj)]


def handles(obj):
    """[(spline, place among its fit points, handle point)]."""
    return solver.spline_handles(getattr(obj, HANDLES, []) or [])


def references(obj):
    """[(object, sub-element)] in the order of m0, m1..."""
    out = []
    for linked, subs in getattr(obj, REFS, None) or []:
        for sub in [subs] if isinstance(subs, str) else list(subs):
            out.append((linked, sub))
    return out


def values(obj, cons=None):
    """{dimension name: its value in mm or radians}."""
    out = {}
    have = set(obj.PropertiesList)  # (FreeCAD lists them again at every asking)
    for c in cons if cons is not None else constraints(obj):
        if c is None or not c.name or c.name not in have:
            continue
        v = getattr(obj, c.name)
        v = float(getattr(v, "Value", v))
        out[c.name] = math.radians(v) if c.kind == solver.ANGLE else v
    return out


def _model_ref(obj, sketch, linked, sub):
    """("point" | "line" | "plane" | "surface", ...) of an element of the model in sketch
    coordinates, or None."""
    from . import sketch_include3d, sketch_places

    if linked is None or sub.startswith("?"):
        return None
    try:
        from . import construct

        if getattr(linked, "TypeId", "") in sketch_include3d.PLANE_TYPES:
            base, normal = construct.plane_of((linked, ""))[:2]
            inverse = sketch.getGlobalPlacement().inverse()
            moved = sketch_places.correction(obj, linked, sub)
            if moved is not None:
                inverse = inverse.multiply(moved)
            return (
                "plane",
                _tuple(inverse.multVec(App.Vector(base))),
                _tuple(inverse.Rotation.multVec(App.Vector(normal))),
            )
    except Exception as exc:
        warn("3D Sketch: %s" % exc)
        return None
    shape = sketch_places.element(obj, linked, sub)
    if shape is None:
        return None
    shape.transformShape(sketch.getGlobalPlacement().inverse().toMatrix())
    return shape_ref(shape)


def shape_ref(shape):
    """What a face, an edge or a corner (sketch coordinates) is for the solver."""
    kind = shape.ShapeType
    if kind == "Vertex":
        return "point", _tuple(shape.Point)
    if kind == "Edge":
        a, b = shape.valueAt(shape.FirstParameter), shape.valueAt(shape.LastParameter)
        if (b - a).Length < 1e-9 or abs((b - a).Length - shape.Length) > 1e-6 * shape.Length:
            return None
        return "line", _tuple(a), _tuple(b - a)
    if kind != "Face":
        return None
    from . import flat_faces

    flat = flat_faces.flat(shape) if hasattr(flat_faces, "flat") else None
    if shape.Surface.TypeId == "Part::GeomPlane" or flat:
        u0, u1, v0, v1 = shape.ParameterRange
        u, v = (u0 + u1) / 2, (v0 + v1) / 2
        return "plane", _tuple(shape.valueAt(u, v)), _tuple(shape.normalAt(u, v))
    surface = shape.Surface

    def away(p):
        q = App.Vector(*p)
        u, v = surface.parameter(q)
        at = surface.value(u, v)
        n = App.Vector(surface.normal(u, v))
        return (q - at).dot(n), _tuple(n)

    return "surface", away


def _outside(obj, sketch, cons):
    """{ref: what it is} for the refs of the constraints that lie outside the 3D curves; a ref
    that cannot be read is left out."""
    from . import sketch3d

    out = {}
    refs = {r for c in cons if c is not None for r in c.refs if r[0] in "gm"}
    if not refs:
        return out
    linked = references(obj)
    indexes = None
    for ref in refs:
        found = None
        try:
            if ref[0] == "m":
                n = int(ref[1:])
                found = _model_ref(obj, sketch, *linked[n]) if n < len(linked) else None
            else:
                gid, _colon, pos = ref[1:].partition(":")
                if indexes is None:
                    indexes = sketch3d.geo_indexes(sketch)
                index = indexes.get(int(gid))
                if index is not None:
                    found = _flat_ref(sketch, index, int(pos or 0))
        except Exception as exc:
            warn("3D Sketch: %s" % exc)
        if found is not None:
            out[ref] = found
    return out


def _flat_ref(sketch, index, pos):
    """A line (pos 0) or a point of the flat sketch for the solver."""
    if pos:
        p = sketch.getPoint(index, pos)
        return "point", (p.x, p.y, 0.0)
    g = sketch.Geometry[index]
    if g.TypeId != "Part::GeomLineSegment":
        return None
    return "line", _tuple(g.StartPoint), _tuple(g.EndPoint - g.StartPoint)


def model(obj, sketch, points=None, only=None):
    """The solver's Model of the 3D curves: `points` where the solve starts (ties already
    followed; default: the stored places). Constraints on something that is gone are left
    out: model.skipped holds their numbers, model.numbers the number of each one kept."""
    from . import sketch3d

    if points is None:
        points = sketch3d.tied_points(obj, sketch)
    count = len(points)
    points = list(points)
    lines = [(a, b) for a, b in core.pairs(list(obj.Lines)) if a < count and b < count]
    ties = list(obj.PointTies) + [""] * (count - len(obj.PointTies))
    arcs = []
    for text in getattr(obj, sketch3d.ARCS, []) or []:
        idx = core.parse_spline(text)
        closed = core.is_closed(text)
        if len(idx) == 3 and not closed and not ties[idx[1]]:
            # the middle point in the middle of its arc (the circle stays the same)
            a, m, b = (points[i] for i in idx)
            got = solver.circle(a, m, b)
            if got is not None:
                points[idx[1]] = solver.arc_middle(got[0], a, b, m)
        arcs.append(tuple(idx[:3]) + (closed,) if len(idx) == 3 else (0, 0, 0, True))
    cons = constraints(obj)
    outside = _outside(obj, sketch, cons)
    kept, numbers, skipped = [], [], []
    have = set(obj.PropertiesList)
    for n, c in enumerate(cons):
        gone = c is None or any(r[0] in "gm" and r not in outside for r in c.refs)
        gone = gone or (c.kind == solver.CURVATURE and not _bends(obj, c))
        if gone or (c.is_dimension and not c.driven and c.name not in have):
            skipped.append(n)
            continue
        kept.append(c)
        numbers.append(n)
    out = solver.Model(
        points,
        lines,
        arcs,
        solver.handle_pairs(list(obj.Splines), handles(obj)),
        kept,
        values(obj, kept),
        [i for i, tie in enumerate(ties[:count]) if tie],
        outside,
        [(core.parse_spline(t), core.is_closed(t)) for t in obj.Splines],
        [(s, at) for s, at, _p in handles(obj)],
    )
    out.skipped, out.numbers = skipped, numbers
    return out


def _bends(obj, c):
    """True while the splines of a Curvature have the handles it works through (one deleted:
    it is left out)."""
    have = {(s, at) for s, at, _p in handles(obj)}
    for ref in c.refs:
        if ref[0] == "s":
            n, count = int(ref[1:-1]), 0
            if n < len(obj.Splines):
                count = len(core.parse_spline(obj.Splines[n]))
            ends = (0, 1) if ref[-1] == "s" else (count - 1, count - 2)
            if any((n, at) not in have for at in ends):
                return False
    return True


def bend_handles(obj, spline, start):
    """The handles a Curvature at one end of a spline needs: at its last two points."""
    count = len(core.parse_spline(obj.Splines[spline]))
    for at in (0, 1) if start else (count - 1, count - 2):
        add_handle(obj, spline, at)


def bend_refs(obj, sketch, refs):
    """The refs of a Curvature between two curves that share an end (at least one a spline):
    their ends there. Activates the splines' handles it works through."""
    from . import sketch3d

    points = sketch3d.resolved_points(obj, sketch)

    def ends(ref):
        n = int(ref[1:])
        if ref[0] == "l":
            return [(points[i], ref) for i in core.pairs(list(obj.Lines))[n]]
        text = (obj.Splines if ref[0] == "s" else getattr(obj, sketch3d.ARCS, []))[n]
        if core.is_closed(text):
            return []
        idx = core.parse_spline(text)
        name = ("s" if ref[0] == "s" else "t") + str(n)
        return [(points[idx[0]], name + "s"), (points[idx[-1]], name + "e")]

    if any(r[0] not in "lsa" for r in refs) or not any(r[0] == "s" for r in refs):
        raise ValueError(tr("Curvature: it takes a 3D spline and the 3D line, arc or spline it joins."))
    if refs[0][0] != "s":
        refs = refs[::-1]
    for p, a in ends(refs[0]):
        for q, b in ends(refs[1]):
            if core.length(core.sub(p, q)) <= 1e-6:
                for ref in (a, b):
                    if ref[0] == "s":
                        bend_handles(obj, int(ref[1:-1]), ref[-1] == "s")
                return [a, b]
    raise ValueError(tr("Curvature: the two curves have to share an end."))


def with_handles(obj, before, after, start=False, placed=()):
    """The tangent handles go along with their fit points (before -> after: all the points),
    unless a constraint placed the handle's end itself (`start`: where a solve starts from,
    those too). placed: the points the solver's equations are about (Curvature names the
    spline, not its handles: they were moved off the curvature the solver had just met; which
    rounds showed it hung on the processor's number routines)."""
    after = list(after)
    held = set()
    for c in constraints(obj) if not start else ():
        for ref in c.refs if c is not None else ():
            if ref[0] in "hp":
                held.add(ref)
    pairs = solver.handle_pairs(list(obj.Splines), handles(obj))
    for n, (fit, end) in enumerate(pairs):
        if fit == end or end in placed or "h%d" % n in held or "p%d" % end in held:
            continue
        moved = core.sub(after[fit], before[fit])
        if core.length(moved) > 1e-12:
            after[end] = core.add(before[end], moved)
    return after


def _key(obj, points, m):
    outside = []
    for ref, what in sorted(m.outside.items()):
        if what[0] == "surface":
            linked, sub = references(obj)[int(ref[1:])]
            outside.append((ref, linked.Name, sub, shape_id.of(linked.Shape)))
        else:
            outside.append((ref,) + tuple(what))
    return (
        tuple(points),
        tuple(texts(obj)),
        tuple(sorted(m.values.items())),
        tuple(outside),
        tuple(getattr(obj, HANDLES, []) or []),
        tuple(obj.Lines),
        tuple(getattr(obj, "Arcs", []) or []),
        tuple(obj.PointTies),
    )


def solved(obj, sketch, points):
    """`points` (ties followed) moved to where the constraints put them. SolveError when they
    cannot be met. The last answer is kept: a mouse move asks for the same again."""
    stored = [_tuple(p) for p in obj.Points]
    points = with_handles(obj, stored, points, start=True) if handles(obj) else points
    if not texts(obj):
        return points
    m = model(obj, sketch, points)
    try:
        key = _key(obj, points, m)
    except Exception:
        key = None
    kept = getattr(obj.Proxy, "solved_as", None)
    if key is not None and kept is not None and kept[0] == key:
        if isinstance(kept[1], Exception):
            raise kept[1]
        return list(kept[1])
    try:
        for c in m.constraints:
            _check_value(c, m.values)
        got = with_handles(obj, points, solver.solve(m), placed=solver.points_felt(m))
    except solver.SolveError as exc:
        exc.culprits = [m.numbers[k] for k in exc.culprits if k < len(m.numbers)]
        obj.Proxy.solved_as = (key, exc)
        raise
    obj.Proxy.solved_as = (key, tuple(got))
    return got


def _check_value(c, found):
    if not c.is_dimension or c.driven:
        return
    v = found.get(c.name)
    if v is None or v <= 1e-7:
        raise solver.SolveError(tr("{dimension} must be more than 0", dimension=c.name))
    if c.kind == solver.ANGLE and v >= math.pi - 1e-9:
        raise solver.SolveError(tr("{dimension} must be less than 180 deg", dimension=c.name))


def why(obj, exc):
    """A failed solve in words."""
    if exc.culprits:
        return tfmt("{reason}: {constraints}.", reason=str(exc), constraints=words(obj, exc.culprits))
    return str(exc) + "."


# -- words ---------------------------------------------------------------------------------------
def ref_words(obj, ref):
    if ref in core.AXIS_DIRECTIONS:
        return tr("the {axis} axis", axis=ref)
    if ref in core.PLANES:
        return tr("the {plane} plane", plane=ref)
    if ref == "O":
        return tr("the origin")
    digits = "".join(ch for ch in ref[1:].split(":")[0] if ch.isdigit())
    n = int(digits) + 1 if digits else 0
    if ref[0] == "m":
        linked = references(obj)
        if n <= len(linked):
            owner, element = linked[n - 1][0].Label, linked[n - 1][1].lstrip("?")
            if not element:
                return tr("all of {body}", body=owner)
            return tr("{element} of {body}", element=element, body=owner)
        return tr("the model")
    if ref[0] == "g":
        return tr("a sketch point") if ":" in ref else tr("a sketch line")
    names = {
        "p": tr("3D point {number}", number=n),
        "l": tr("3D line {number}", number=n),
        "a": tr("3D arc {number}", number=n),
        "c": tr("the centre of 3D arc {number}", number=n),
        "n": tr("3D arc {number}", number=n),
        "t": tr("3D arc {number}", number=n),
        "h": tr("tangent handle {number}", number=n),
        "s": tr("3D spline {number}", number=n),
    }
    return names.get(ref[0], ref)


def value_words(obj, c):
    from . import sketch_draw

    if c.name in obj.PropertiesList:
        v = getattr(obj, c.name).Value
    else:
        from . import sketch_companions

        m = model(obj, sketch_companions.owner(obj), current(obj))
        v = solver.measure(m, c)
        v = math.degrees(v) if c.kind == solver.ANGLE else v
    if c.kind == solver.ANGLE:
        return "%s\u00b0" % sketch_draw._num(v)
    return sketch_draw._length_text(v)


def describe(obj, c):
    """"Length1 (20 mm)", "Parallel (3D line 1, the X axis)"."""
    if c.is_dimension:
        name = c.name or solver.TITLES[c.kind]
        return tfmt("{dimension} ({size})", dimension=name, size=value_words(obj, c))
    said = [r for r in c.refs if r not in solver.FLAGS]
    on = tjoin(", ", [ref_words(obj, r) for r in said])
    return tfmt("{constraint} ({curves})", constraint=solver.TITLES[c.kind], curves=on)


def words(obj, numbers, most=4):
    cons = constraints(obj)
    said = [describe(obj, cons[n]) for n in numbers[:most] if n < len(cons) and cons[n]]
    if len(numbers) > most:
        said.append(trn("{n} more", "{n} more", len(numbers) - most))
    return tjoin(", ", said)


# -- changing ------------------------------------------------------------------------------------
def current(obj):
    """Where the points are now (sketch coordinates)."""
    from . import sketch3d, sketch_companions

    return sketch3d.resolved_points(obj, sketch_companions.owner(obj))


def write_points(obj, points):
    obj.Points = [_vec(p) for p in points]


def _free_name(obj, kind):
    word = solver.TITLES[kind]
    n = 1
    while "%s%d" % (word, n) in obj.PropertiesList:
        n += 1
    return "%s%d" % (word, n)  # stays-english (a property)


def _make_dimension(obj, c, value):
    """The property that holds a driving dimension's value (mm / radians)."""
    angle = c.kind == solver.ANGLE
    c.name = _free_name(obj, c.kind)
    obj.addProperty(
        "App::PropertyAngle" if angle else "App::PropertyLength",
        c.name,
        GROUP,
        "A dimension of the 3D curves",
    )
    setattr(obj, c.name, math.degrees(value) if angle else value)


def reference(obj, linked, sub):
    """The ref ("m0"...) of an element of the model, linked when it is new. ValueError when it
    cannot be used (made after the sketch, or built on these very curves)."""
    from . import curves, sketch_companions, sketch_external

    sketch = sketch_companions.owner(obj)
    if linked is None:
        raise ValueError(tr("there is nothing there."))
    if sub:
        linked, sub = sketch_external.at_sketch(sketch, linked, sub)
    elif sketch_external.later(sketch, linked):
        raise ValueError(tr("{body} is made after this sketch.", body=linked.Label))
    if linked is obj or obj in linked.OutListRecursive:
        raise ValueError(tr("{body} is built on these 3D curves.", body=linked.Label))
    now = references(obj)
    for n, (o, s) in enumerate(now):
        if o is linked and s == sub:
            return "m%d" % n
    if _model_ref(obj, sketch, linked, sub) is None:
        raise ValueError(tr("a constraint takes flat or round faces, straight edges, planes and corners."))
    _property(
        obj, "App::PropertyLinkSubListGlobal", REFS, "Faces and edges its constraints name"  # no-tr
    )
    setattr(obj, REFS, now + [(linked, sub)])
    curves.remember(obj, (REFS,))
    return "m%d" % len(now)


def judge(obj, c, value=None):
    """The solver's Verdict on a new constraint (culprits: numbers of the stored ones). A
    dimension is judged at `value` (default: the size it measures now)."""
    from . import sketch_companions

    sketch = sketch_companions.owner(obj)
    m = model(obj, sketch, current(obj))
    m.outside.update(_outside(obj, sketch, [c]))
    name = c.name
    if c.is_dimension:
        c.name = "?new"
        m.values["?new"] = solver.measure(m, c) if value is None else value
    try:
        out = solver.judge(m, c)
    finally:
        c.name = name
    out.culprits = [m.numbers[k] for k in out.culprits]
    return out


class Refused(ValueError):
    """A constraint that was not added; culprits: the numbers of those in its way."""

    def __init__(self, text, culprits=()):
        ValueError.__init__(self, text)
        self.culprits = list(culprits)


def add(obj, c):
    """Add a constraint, or a dimension at the size it has now. Returns (its number, note);
    raises Refused when it does not fit. A dimension that the others set already is added
    driven (it shows the size, in brackets), as Fusion does. No undo step of its own."""
    from . import sketch_companions

    title = solver.TITLES[c.kind]
    note = ""
    if c.kind == solver.FIX and _toggle_fix(obj, c):
        return None, tr("Unfixed.")
    try:
        verdict = judge(obj, c)
    except solver.SolveError as exc:
        raise Refused(tfmt("{constraint}: {reason}.", constraint=title, reason=str(exc)))
    said = words(obj, verdict.culprits)
    if verdict.what == solver.CONFLICT:
        raise Refused(
            tr(
                "{title}: not added, it cannot be met with {constraints}.",
                title=title,
                constraints=said or tr("what holds the curves"),
            ),
            verdict.culprits,
        )
    if verdict.what == solver.REDUNDANT:
        if not c.is_dimension:
            raise Refused(
                tr(
                    "{title}: not added, {constraints} says so already.",
                    title=title,
                    constraints=said or tr("what holds the curves"),
                ),
                verdict.culprits,
            )
        c.driven = True
        note = tr(
            "That size is set by {constraints} already: the new dimension only shows it.",
            constraints=said or tr("what holds the curves"),
        )
    if c.is_dimension and not c.driven:
        m = model(obj, sketch_companions.owner(obj), current(obj))
        m.outside.update(_outside(obj, sketch_companions.owner(obj), [c]))
        _make_dimension(obj, c, solver.measure(m, c))
    _property(obj, "App::PropertyStringList", CONS, "Constraints and dimensions of the 3D curves")  # no-tr
    setattr(obj, CONS, texts(obj) + [c.text()])
    now = current_raw(obj)
    placed = solver.points_felt(model(obj, sketch_companions.owner(obj), now))
    write_points(obj, with_handles(obj, now, verdict.points, placed=placed))
    settle(obj)
    log("3D Sketch: %s added" % describe(obj, c))
    return len(texts(obj)) - 1, note


def current_raw(obj):
    return [_tuple(p) for p in obj.Points]


def settle(obj):
    """Recompute, and say why when it does not solve (Refused)."""
    obj.recompute()
    if "Invalid" in obj.State or "Error" in obj.State:
        exc = getattr(obj.Proxy, "failed", None)
        raise Refused(
            why(obj, exc) if exc is not None else tr("the 3D curves could not be rebuilt."),
            exc.culprits if exc is not None else (),
        )


def _toggle_fix(obj, c):
    """Fix on something fixed takes the Fix off (Fusion's Fix/Unfix). True when it did."""
    want = set(c.refs)
    for n, old in enumerate(constraints(obj)):
        if old is not None and old.kind == solver.FIX and set(old.refs) == want:
            remove(obj, [n])
            return True
    return False


def remove(obj, numbers):
    """Take constraints out (their dimension properties and unused references with them); the
    curves stay where they are. Returns how many went."""
    now = current(obj)
    cons = constraints(obj)
    numbers = {n for n in numbers if 0 <= n < len(cons)}
    if not numbers:
        return 0
    setattr(obj, CONS, [t for n, t in enumerate(texts(obj)) if n not in numbers])
    write_points(obj, now)
    tidy(obj)
    obj.recompute()
    log("3D Sketch: %d constraint(s) deleted" % len(numbers))
    return len(numbers)


def tidy(obj):
    """Dimension properties and references no constraint names go."""
    cons = [c for c in constraints(obj) if c is not None]
    names = {c.name for c in cons if c.name}
    for prop in list(obj.PropertiesList):
        if obj.getGroupOfProperty(prop) == GROUP and prop not in names:
            obj.setExpression(prop, None)
            obj.removeProperty(prop)
    if REFS not in obj.PropertiesList:
        return
    used = {int(r[1:]) for c in cons for r in c.refs if r[0] == "m"}
    linked = references(obj)
    if len(used) == len(linked):
        return
    order = [n for n in range(len(linked)) if n in used]
    setattr(obj, REFS, [linked[n] for n in order])
    new, _gone = solver.renumber(texts(obj), {"m": {n: k for k, n in enumerate(order)}})
    setattr(obj, CONS, new)


def set_value(obj, number, text):
    """A dimension's new value as typed: a number, a formula, or `Name = value`. Raises
    ValueError / Refused with the reason; the caller's undo step takes it back then."""
    from . import parameters

    c = constraints(obj)[number]
    if c.driven:
        raise ValueError(tr("A driven dimension only shows the size: change the ones that set it."))
    kind = "angle" if c.kind == solver.ANGLE else "length"
    got = parameters.read(obj.Document, text, kind, create=True)
    if got.value <= 1e-7:
        raise ValueError(
            tr("The value must be more than 0. To make two things meet use Coincident.")
        )
    if kind == "angle" and got.value >= ANGLE_LIMIT:
        raise ValueError(tr("An angle in space is less than 180 deg."))
    if got.plain:
        parameters.set_expression(obj, c.name, None)
        setattr(obj, c.name, got.value)
    else:
        parameters.set_expression(obj, c.name, got.freecad)
        setattr(obj, c.name, got.value)
    _settle_value(obj, number)
    write_points(obj, current(obj))
    obj.recompute()
    log("3D Sketch: %s is now %s" % (c.name, value_words(obj, c)))


def _too_large(obj, number):
    """A fillet's radius that its two lines are too short for: Refused, saying how large it can
    be. Nothing for any other dimension."""
    cons = constraints(obj)
    c = cons[number]
    if c.kind != solver.RADIUS:
        return
    ends = {"t%ss" % c.refs[0][1:], "t%se" % c.refs[0][1:]}
    own = [k.refs[0] for k in cons if k is not None and k.kind == solver.TANGENT and k.refs[-1] in ends]
    on = [
        k.refs[0]
        for k in cons
        if k is not None and k.kind == solver.COINCIDENT and k.refs[1] in own and k.refs[0][0] == "p"
    ]
    corner = [p for p in on if on.count(p) == 2]
    if len(own) != 2 or own[0] == own[1] or not corner:
        return
    points = current_raw(obj)  # (the last places that were met)
    at = points[int(corner[0][1:])]
    pairs = core.pairs(list(obj.Lines))
    far = [
        max((points[i] for i in pairs[int(line[1:])]), key=lambda p: core.length(core.sub(p, at)))
        for line in own
    ]
    ways = [core.sub(p, at) for p in far]
    most = min(map(core.length, ways)) * math.tan(solver.angle_between(*ways) / 2)
    if getattr(obj, c.name).Value >= most:
        from . import sketch_draw

        raise Refused(
            tr("{dimension} must be less than {most} here: the arc has to fit between its two lines.", dimension=c.name, most=sketch_draw._length_text(most))
        )


def _settle_value(obj, number):
    """settle() after a dimension's value changed: a refusal names what is in its way."""
    from . import sketch_companions

    try:
        settle(obj)
    except Refused as exc:
        _too_large(obj, number)
        found = []
        try:
            m = model(obj, sketch_companions.owner(obj), current_raw(obj))
            if number in m.numbers:
                found = [m.numbers[k] for k in solver.in_the_way(m, m.numbers.index(number))]
        except Exception as again:
            warn("3D Sketch: %s" % again)
        if not found:
            raise
        name = constraints(obj)[number].name
        raise Refused(
            tr("{dimension} cannot have that value with {constraints}.", dimension=name, constraints=words(obj, found)), found
        ) from exc


def value_text(obj, number):
    """What the value box shows: the formula as typed, or the size in the design's units."""
    from . import browser_core, parameters, parameters_core

    c = constraints(obj)[number]
    formula = parameters.expressions_of(obj).get(c.name) if c.name else None
    if formula:
        return parameters_core.from_freecad(formula, obj.Name)
    if c.driven:
        return value_words(obj, c)
    v = getattr(obj, c.name).Value
    if c.kind == solver.ANGLE:
        return parameters.value_text(v, "deg")
    return parameters.value_text(v, browser_core.doc_length_unit(obj.Document))


def toggle_driven(obj, number):
    """Driving <-> driven (Fusion's Toggle Driven). Refused when the size is set already."""
    cons = constraints(obj)
    c = cons[number]
    if not c.driven:
        now = current(obj)
        c.driven, c.name = True, ""
        _store(obj, number, c)
        write_points(obj, now)
        tidy(obj)
        obj.recompute()
        return
    trial = Constraint(c.kind, c.refs)
    verdict = judge(obj, trial)
    if verdict.what != solver.OK:
        raise Refused(
            tr(
                "It stays driven: that size is already set by {constraints}.",
                constraints=words(obj, verdict.culprits) or tr("what holds the curves"),
            ),
            verdict.culprits,
        )
    from . import sketch_companions

    m = model(obj, sketch_companions.owner(obj), current(obj))
    c.driven = False
    _make_dimension(obj, c, solver.measure(m, c))
    _store(obj, number, c)
    settle(obj)


def _store(obj, number, c):
    now = texts(obj)
    now[number] = c.text()
    setattr(obj, CONS, now)


def set_label(obj, number, offset):
    """Where a dimension's text sits, from the middle of what it measures."""
    c = constraints(obj)[number]
    c.label = tuple(offset) if offset is not None else None
    _store(obj, number, c)


def move(obj, moves):
    """Put points at new places ({number: sketch point}): what is constrained follows. False
    when the constraints hold them. (A tie of a moved point is the caller's to drop.)"""
    from . import sketch_companions

    now = current(obj)
    start = list(now)
    for i, p in moves.items():
        start[i] = tuple(p)
    start = with_handles(obj, now, start, start=True)
    for i, p in moves.items():
        start[i] = tuple(p)
    after = start
    if texts(obj):
        m = model(obj, sketch_companions.owner(obj), now)
        after = solver.drag(m, moves, start)
        if after is None:
            return False
        ends = {end for _fit, end in solver.handle_pairs(list(obj.Splines), handles(obj))}
        if not ends & set(moves):
            after = with_handles(obj, start, after, placed=solver.points_felt(m))
    write_points(obj, after)
    return True


def freedom(obj):
    """How many ways the 3D curves can still move."""
    from . import sketch_companions

    return solver.freedom(model(obj, sketch_companions.owner(obj), current(obj)))


def freedom_of(sketch):
    """How many ways a sketch's 3D curves can still move, or None when it has none (the
    palette's "left to define" and the padlock ask often: the last answer is kept)."""
    from . import sketch3d

    try:
        obj = sketch3d.curves_of(sketch)
        if obj is None or not (obj.Lines or obj.Splines or getattr(obj, sketch3d.ARCS, None)):
            return None
        points = sketch3d.resolved_points(obj, sketch)
        m = model(obj, sketch, points)
        key = _key(obj, points, m)
        kept = getattr(obj.Proxy, "free_as", None)
        if kept is None or kept[0] != key:
            kept = obj.Proxy.free_as = (key, solver.freedom(m))
        return kept[1]
    except Exception as exc:
        warn("3D Sketch: %s" % exc)
        return None


# -- curves that go --------------------------------------------------------------------------------
def handle_points(obj, dropped_splines=()):
    """The points of the handles whose spline stays."""
    return [p for s, _at, p in handles(obj) if s not in dropped_splines]


def corners_gone(obj, owners):
    """[("point", number)] of the lone points that were only there for the curves `owners` that
    go: a fillet's corner, when both its lines go."""
    from . import sketch3d

    lone = list(getattr(obj, sketch3d.LONE, []) or [])
    going = {"%s%d" % ({"line": "l", "arc": "a", "spline": "s"}.get(k, "?"), n) for k, n in owners}
    out = []
    for number, i in enumerate(lone):
        own = [
            c
            for c in constraints(obj)
            if c is not None and c.kind == solver.COINCIDENT and c.refs[0] == "p%d" % i
        ]
        if own and all(going & set(c.refs) for c in own):
            out.append(("point", number))
    return out


def renumbered(obj, kept, owners):
    """After curves `owners` [(kind, number)] went and the points were renumbered (kept[old] =
    new or None): the constraints and handles follow. Called by sketch3d.remove_curves with
    the old lists still stored; returns {property: value} to write after them."""
    from . import sketch3d

    def rest(kind, count):
        left = [n for n in range(count) if (kind, n) not in owners]
        return {n: k for k, n in enumerate(left)}

    splines = rest("spline", len(obj.Splines))
    maps = {
        "p": {i: k for i, k in enumerate(kept) if k is not None},
        "l": rest("line", len(obj.Lines) // 2),
        "s": splines,
        "a": rest("arc", len(getattr(obj, sketch3d.ARCS, []) or [])),
        "h": {},
    }
    out = {}
    if HANDLES in obj.PropertiesList:
        new = []
        for n, (s, at, p) in enumerate(handles(obj)):
            if s in splines and p in maps["p"]:
                maps["h"][n] = len(new)
                new.append("%d:%d:%d" % (splines[s], at, maps["p"][p]))
        out[HANDLES] = new
    if CONS in obj.PropertiesList:
        out[CONS] = solver.renumber(texts(obj), maps)[0]
    return out


# -- fillet ------------------------------------------------------------------------------------------
def corner_lines(obj, point):
    """The two 3D lines that meet at 3D point `point` ([(line, its end 0 / 1)] x 2), or None."""
    from . import sketch3d

    now = current(obj)
    if not 0 <= point < len(now):
        return None
    out = []
    for n, pair in enumerate(core.pairs(list(obj.Lines))):
        for end, i in enumerate(pair):
            if i == point or core.length(core.sub(now[i], now[point])) <= 1e-6:
                out.append((n, end))
    others = [t for t in obj.Splines] + list(getattr(obj, sketch3d.ARCS, []) or [])
    if any(point in (core.parse_spline(t)[:1] + core.parse_spline(t)[-1:]) for t in others):
        return None
    return out if len(out) == 2 and out[0][0] != out[1][0] else None


def fillet(obj, point, radius, formula=None):
    """Round the corner where two 3D lines meet: an arc of `radius` (mm) tangent to both, held
    by Tangent at both ends and a radius dimension (Fusion's Sketch Fillet). The corner stays
    as a point on both lines. Returns the arc's number. ValueError with the reason."""
    from . import parameters, sketch3d, sketch_companions

    sketch = sketch_companions.owner(obj)
    corner = corner_lines(obj, point)
    if corner is None:
        raise ValueError(tr("pick a corner where exactly two 3D lines meet."))
    now = current(obj)
    pairs = [list(p) for p in core.pairs(list(obj.Lines))]
    (l1, e1), (l2, e2) = corner
    c1, c2 = pairs[l1][e1], pairs[l2][e2]
    start, middle, end, centre = solver.fillet(
        now[c1], now[pairs[l1][1 - e1]], now[pairs[l2][1 - e2]], radius
    )
    count = len(now)
    ties = list(obj.PointTies) + [""] * (count - len(obj.PointTies))
    write_points(obj, now + [start, middle, end])
    obj.PointTies = ties + ["", "", ""]
    pairs[l1][e1], pairs[l2][e2] = count, count + 2
    obj.Lines = [i for pair in pairs for i in pair]
    arcs = list(getattr(obj, sketch3d.ARCS, []) or [])
    sketch3d.set_arcs(obj, arcs + [core.curve_text([count, count + 1, count + 2])])
    arc = len(arcs)
    # the corner stays as a point on both lines: what was measured to it still is, and another
    # radius later finds the same corner (without it the lines turn a little to meet it)
    used = {i for pair in pairs for i in pair}
    for text in list(obj.Splines) + arcs:
        used.update(core.parse_spline(text))
    new = []
    corners = sorted({c1, c2})
    for i in corners:
        if i in used:
            continue
        sketch3d.stand_alone(obj, i)
        new += ["coincident|p%d,l%d" % (i, l1), "coincident|p%d,l%d" % (i, l2)]
    # (its text beside the arc's centre, off the lines)
    c = Constraint(solver.RADIUS, ["a%d" % arc], label=core.mul(core.sub(centre, middle), 0.8))
    _make_dimension(obj, c, radius)
    new += ["tangent|l%d,t%ds" % (l1, arc), "tangent|l%d,t%de" % (l2, arc), c.text()]
    _property(obj, "App::PropertyStringList", CONS, "Constraints and dimensions of the 3D curves")  # no-tr
    setattr(obj, CONS, texts(obj) + new)
    if formula:
        parameters.set_expression(obj, c.name, formula)
    sketch3d.drop_unused(obj)
    settle(obj)
    write_points(obj, sketch3d.resolved_points(obj, sketch))
    log("3D Sketch: fillet of %g mm" % radius)
    return arc


# -- a flat sketch line becomes a 3D line (a fillet between it and a 3D line) ---------------------------
def take_flat_line(sketch, geo):
    """Sketch line `geo` becomes one of the sketch's 3D lines, where it is: Horizontal and
    Vertical become Parallel to the sketch's axis, its own length stays (with its formula),
    its ends stay tied to the sketch points they were joined to. (A flat curve cannot end
    where a 3D arc says.) Returns the 3D line's number. No undo step of its own."""
    from . import parameters, sketch3d

    g = sketch.Geometry[geo]
    if g.TypeId != "Part::GeomLineSegment" or sketch.getConstruction(geo):
        raise ValueError(tr("only lines can be rounded in 3D."))
    ends = {1: _tuple(g.StartPoint), 2: _tuple(g.EndPoint)}
    joined = {1: "", 2: ""}
    along, size = None, None
    formulas = parameters.expressions_of(sketch)
    for n, c in enumerate(sketch.Constraints):
        if c.Type == "Coincident":
            for (a, pa), (b, pb) in (
                ((c.First, c.FirstPos), (c.Second, c.SecondPos)),
                ((c.Second, c.SecondPos), (c.First, c.FirstPos)),
            ):
                if a == geo and pa in ends:
                    joined[pa] = joined[pa] or (
                        "v:-1:1" if (b, pb) == (-1, 1) else sketch3d.ref_of(sketch, b, pb)
                    )
        elif c.First == geo and c.Second < -100 and c.Type in ("Horizontal", "Vertical"):
            along = "X" if c.Type == "Horizontal" else "Y"
        elif c.Type == "Distance" and c.First == geo and c.FirstPos == 0 and c.Driving:
            size = formulas.get(".Constraints[%d]" % n) or ""
    curves = sketch3d.curves_of(sketch)
    was = {pos: sketch3d.ref_of(sketch, geo, pos) for pos in ends}
    if curves is not None:
        # 3D curves that started at the line's ends are joined to it, not tied, from now on
        points = sketch3d.resolved_points(curves, sketch)
        ties = list(curves.PointTies) + [""] * (len(points) - len(curves.PointTies))
        for i, tie in enumerate(ties):
            for pos, own in was.items():
                if tie == own:
                    ties[i] = joined[pos]
        write_points(curves, points)
        curves.PointTies = ties
    sketch.delGeometry(geo)
    sketch.solve()
    obj, _edge = sketch3d.add_line(sketch, ends[1], ends[2], joined[1], joined[2])
    line = len(obj.Lines) // 2 - 1
    a, b = core.pairs(list(obj.Lines))[line]
    if along is not None:
        _try_add(obj, Constraint(solver.PARALLEL, ["l%d" % line, along]))
    if size is not None:
        n = _try_add(obj, Constraint(solver.LENGTH, ["p%d" % a, "p%d" % b]))
        c = constraints(obj)[n] if n is not None else None
        if size and c is not None and not c.driven:
            parameters.set_expression(obj, c.name, size)
            settle(obj)
    log("3D Sketch: a sketch line became a 3D line")
    return line


def _try_add(obj, c):
    try:
        return add(obj, c)[0]
    except ValueError as exc:
        log("3D Sketch: %s" % exc)
        return None


# -- tangent handles of the splines --------------------------------------------------------------------
def handle_at(obj, spline, place):
    """The number of the handle at a fit point, or None."""
    for n, (s, at, _p) in enumerate(handles(obj)):
        if (s, at) == (spline, place):
            return n
    return None


def natural_handle(obj, points, spline, place):
    """Where the handle's end is for the spline as it runs now: a third of the way to the next
    fit points, along its direction."""
    text = list(obj.Splines)[spline]
    idx = core.parse_spline(text)
    curve = spline_curve(obj, points, spline)
    u, _t, _f = solver.spline_tangents([points[i] for i in idx], core.is_closed(text), {})
    d = _tuple(curve.getDN(u[place], 1))
    spans = [
        u[k + 1] - u[k] for k in (place - 1, place) if 0 <= k < len(u) - 1
    ]
    if core.is_closed(text) and place == 0:
        spans.append(u[-1] - u[-2])
    return core.add(points[idx[place]], core.mul(d, sum(spans) / len(spans) / 3.0))


def add_handle(obj, spline, place):
    """Activate the tangent handle at a fit point (the curve's shape there stays close: its
    direction and speed are kept). Returns the handle's number (the one there is, if any)."""
    found = handle_at(obj, spline, place)
    if found is not None:
        return found
    points = current(obj)
    end = natural_handle(obj, points, spline, place)
    write_points(obj, list(points) + [end])
    obj.PointTies = list(obj.PointTies) + [""] * (len(points) + 1 - len(obj.PointTies))
    _property(obj, "App::PropertyStringList", HANDLES, "Tangent handles of the splines")  # no-tr
    setattr(
        obj,
        HANDLES,
        list(getattr(obj, HANDLES)) + ["%d:%d:%d" % (spline, place, len(points))],
    )
    settle(obj)
    log("3D Sketch: tangent handle on point %d of 3D spline %d" % (place + 1, spline + 1))
    return len(handles(obj)) - 1


def remove_handle(obj, number):
    """Deactivate a handle: the spline runs through its fit points on its own again."""
    from . import sketch3d

    points = current(obj)
    now = list(getattr(obj, HANDLES))
    del now[number]
    left = {n: (n if n < number else n - 1) for n in range(len(now) + 1) if n != number}
    write_points(obj, points)
    if CONS in obj.PropertiesList:
        setattr(obj, CONS, solver.renumber(texts(obj), {"h": left})[0])
    setattr(obj, HANDLES, now)
    sketch3d.drop_unused(obj)
    tidy(obj)
    obj.recompute()


def spline_curve(obj, points, spline):
    """The Part.BSplineCurve of a stored spline through `points` (any coordinates)."""
    import Part

    text = list(obj.Splines)[spline]
    idx = [i for i in core.parse_spline(text) if i < len(points)]
    pts = [points[i] for i in idx]
    closed = core.is_closed(text) and len(pts) >= 3
    own = {at: points[p] for s, at, p in handles(obj) if s == spline and p < len(points)}
    curve = Part.BSplineCurve()
    if not own and getattr(obj, "RootSpaced", False):
        from .ai import spline_def, spline_fit

        return spline_def.build(spline_fit.through(pts, closed=closed), _vec)
    if not own:
        curve.interpolate([_vec(p) for p in pts], PeriodicFlag=closed)
        return curve
    u, tangents, flags = solver.spline_tangents(pts, closed, own)
    curve.interpolate(
        Points=[_vec(p) for p in pts],
        PeriodicFlag=closed,
        Parameters=u,
        Tangents=[_vec(t) for t in tangents],
        TangentFlags=flags,
        Scale=False,
    )
    return curve
