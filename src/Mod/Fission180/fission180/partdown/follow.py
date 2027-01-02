# SPDX-License-Identifier: LGPL-2.1-or-later
"""An imported sketch follows its parameters (no Qt).

Dimensions move the corners, circles and fit points of a sketch, and FreeCAD's solver keeps the rest. Three things
need more than that when a parameter changes:

- a spline: the curve through its moved points is another one; the solver only pulls the old one along;
- curves that no dimension can hold (an outline made by offset(), copies turned round a middle, the flanks of a gear):
  they stand in the sketch fixed, and there can be more or fewer of them;
- which areas of the sketch the steps take: a hole that reaches the edge cuts the plate into other areas.

Such a sketch remembers its line of the file. Right after FreeCAD computed it, before the steps that use it are
computed, those curves are worked out again and put in, and the steps of the import take the areas that the text
means now. A curve that a person changed by hand is left as it is, and so is a step that was given other areas."""

import copy
import json
import math
import zlib
from base64 import b64decode, b64encode

import FreeCAD as App
import Part

from .. import log, warn
from . import merge, rims, sketches, sketching, values
from ..i18n import tr

DATA = "Fission180PartdownSketch"
WAITS = "Fission180PartdownFollows"  # its expression names the parameters: the sketch is computed when one changes
SAME = 1e-5  # mm: a curve still is where it was drawn
_busy = set()
_waiting = {}  # (document, sketch): its parameters changed, the steps have not taken their areas again yet


def attach(sketch, step, drawing, names):
    """Remember what a sketch depends on: a new one, or one that got other numbers from a changed text (the steps that
    took the areas it meant take those it means now)."""
    from .. import bodies, parameters, parameters_core

    if rims.asked(step):
        step = drawing.step  # (with the edge of the face in it)
    known = [n for n in sorted(_names(step)) if n in names.rename]
    where, splines = drawing.where, []
    area = "shapes" in step  # (not so for the path of a tube, which is a line and has no area)
    aside = _aside(step) if area and drawing.plain else [k for k, (_curve, one) in enumerate(drawing.curves) if one]
    before = read(sketch) if DATA in sketch.PropertiesList else None
    if before and _set_aside(sketch, before["aside"], aside):
        sketch.recompute()
    for k in drawing.shown:
        curve = drawing.curves[k][0]
        beside = [m if m is None else sketch.getGeometryId(where[m]) for m in getattr(drawing, "beside", {}).get(k, ())]
        splines.append([sketch.getGeometryId(where[k]), bool(curve.isPeriodic())] + ([beside] if beside else []))
    data = {
        "step": step,
        "names": {n: [names.rename[n], names.units.get(n) or ""] for n in known},
        "splines": splines,
        "fixed": [[k, sketch.getGeometryId(where[k])] for k in _fixed(drawing)] if area else [],
        "aside": aside,
        "areas": _areas(sketch, step) if area else [],
    }
    users = takes_all(sketch)  # (of the step it had)
    bodies.add_prop(sketch, "App::PropertyString", DATA, "Fission180")
    data["last"], data["at"] = _now(sketch, data), _places(sketch, data)
    _write(sketch, data)
    if data["areas"]:
        _give(sketch, users, data["areas"])
    bodies.add_prop(sketch, "App::PropertyFloat", WAITS, "Fission180")
    terms = ["%s / (1 %s)" % (new, unit) if unit else new for new, unit in data["names"].values()]
    text = parameters_core.to_freecad(" + ".join(terms), parameters.user_names(sketch.Document)) if terms else None
    if text or WAITS in parameters.expressions_of(sketch):
        parameters.set_expression(sketch, WAITS, text)


def hold_anew(sketch, drawing, curves):
    """The shapes got other numbers from a changed text: the constraints that these need take the place of those that
    do not fit any more (the middle of a circle that lay on an axis and does not now)."""
    from .. import sketch_fit_points

    data = read(sketch) if DATA in sketch.PropertiesList else None
    if not data:
        return
    old = sketches.Drawing(None, data["step"], lambda num, unit="mm": None, True).lay_out()

    def key(row):
        return row[0], tuple(row[1]), row[3]

    were, are = {key(row) for row in old.held}, {key(row) for row in drawing.held}
    gone, more = [row for row in old.held if key(row) not in are], [row for row in drawing.held if key(row) not in were]
    if not gone and not more:
        return
    drawing.sketch, drawing.where = sketch, list(curves)
    drawing.fits = {k: sketch_fit_points.points(sketch, curves[k]) for k in drawing.shown}
    drawing.poles = {k: sketch_fit_points.control_points(sketch, curves[k]) for k in drawing.shown}
    there = {}
    for i, c in enumerate(sketch.Constraints):
        there.setdefault(c.Name or (c.Type, c.First, c.FirstPos, c.Second, c.SecondPos), i)
    numbers = set()
    for row in gone:
        c = drawing._constraint(row)
        numbers.add(there.get(row[3] or (c.Type, c.First, c.FirstPos, c.Second, c.SecondPos)))
    for i in sorted(numbers - {None}, reverse=True):
        sketch.delConstraint(i)
    drawing._hold_all(more)


def _marks():
    from . import now  # (it needs this file)

    return now


def _areas(sketch, step):
    try:
        return [name for name, _point in sketches.regions(sketch, step)]
    except Exception:  # (the builder says so itself)
        return []


def _fixed(drawing):
    return [k for loop in drawing.plan.loops if loop.kind == "fixed" for k in loop.drawn["curves"]]


def _names(thing):
    if values.is_num(thing):
        return set(values.names_in(thing)) if values.formula(thing) else set()
    if isinstance(thing, dict):
        return {n for v in thing.values() for n in _names(v)}
    if isinstance(thing, (list, tuple)):
        return {n for v in thing for n in _names(v)}
    return set()


def _write(sketch, data):
    setattr(sketch, DATA, b64encode(zlib.compress(json.dumps(data).encode("utf-8"), 9)).decode("ascii"))


def read(sketch):
    text = getattr(sketch, DATA, "") or ""
    return json.loads(zlib.decompress(b64decode(text)).decode("utf-8")) if text else None


def _now(sketch, data):
    """{own name: what its parameter is worth now}."""
    from .. import parameters

    known = parameters.own_values(sketch.Document, [new for new, _unit in data["names"].values()])
    return {own: float(known[new]) for own, (new, _unit) in data["names"].items() if new in known}


def _places(sketch, data):
    """Where the fit points of each spline stand: {geometry id: [[x, y], ...]}."""
    from .. import sketch_fit_points

    out = {}
    where = _where(sketch)
    for gid, _closed, *beside in data["splines"]:
        if gid in where:
            found = [sketch.Geometry[i] for i in sketch_fit_points.points(sketch, where[gid])]
            out[str(gid)] = [[round(p.X, 9), round(p.Y, 9)] for p in found]
        if gid in where and beside:
            out[WAYS % gid] = _ways(sketch, where, out[str(gid)], beside[0], {})
    return out


WAYS = "%s goes on"  # no-tr (beside the points of a spline: the directions `smooth:` gives its ends)


def _ways(sketch, where, points, beside, new):
    """[the direction a spline starts in, the one it ends in], as the curves beside it run now; None where it is free.
    new: {geometry number: the curve that is about to take its place}."""
    out = []
    for gid, point, sign in zip(beside, (points[0], points[-1]) if points else (), (1.0, -1.0)):
        if gid is None or gid not in where:
            out.append(None)
            continue
        curve = new.get(where[gid]) or sketch.Geometry[where[gid]]
        first, last = curve.FirstParameter, curve.LastParameter

        def point_to(t, curve=curve, point=point):
            return (App.Vector(*point, 0) - curve.value(t)).Length

        at_end = point_to(last) <= point_to(first)
        along = App.Vector(curve.tangent(last if at_end else first)[0]) * (sign if at_end else -sign)
        out.append([round(along.x, 9), round(along.y, 9)])
    return out


def _where(sketch):
    return {sketch.getGeometryId(i): i for i in range(sketch.GeometryCount)}


def with_values(step, table):
    """The step with the numbers its formulas give for other parameters."""

    def change(thing):
        if isinstance(thing, dict):
            if values.is_num(thing) and values.formula(thing):
                return dict(thing, value=merge.worth(thing, table))
            out = {k: change(v) for k, v in thing.items()}
            if out.get("layout") and _names(out["layout"].get("count")):
                out["at"] = _laid_out(out["layout"], out["at"])
            if out.get("kind") == "arc" and "given" in out:
                sketching.arc_again(out)
            return out
        if isinstance(thing, list):
            return [change(v) for v in thing]
        return thing

    return change(copy.deepcopy(step))


def _laid_out(layout, at):
    """The points of a row, a grid or a ring for as many as it has now."""
    kind, count = layout["kind"], layout["count"]
    many = [int(round(values.number(c))) for c in (count if isinstance(count, list) else [count])]
    if math.prod(many) == len(at):
        return at

    def flat(point):
        return [values.number(c) for c in point]

    if kind == "row":
        a, b = flat(layout["from"]), flat(layout["to"])
        return [[p + (q - p) * i / max(many[0] - 1, 1) for p, q in zip(a, b)] for i in range(many[0])]
    middle = flat(layout["center"])
    if kind == "grid":
        xs, ys = ([m + (i - (n - 1) / 2.0) * s for i in range(n)] for m, n, s in zip(middle, many, flat(layout["step"])))
        return [[x, y] for y in ys for x in xs]
    r, step, start = (values.number(layout[k]) for k in ("radius", "step", "start"))
    turns = [math.radians(start + step * i) for i in range(many[0])]
    return [[middle[0] + r * math.cos(t), middle[1] + r * math.sin(t)] for t in turns]


def refresh(sketch):
    """Called right after FreeCAD computed `sketch`. True when its curves were worked out again."""
    if DATA not in sketch.PropertiesList or sketch.Name in _busy:
        return False
    data = read(sketch)
    if not data:
        return False
    now, step = _now(sketch, data), data["step"]
    if now == data["last"] and not rims.asked(step):
        return False
    _busy.add(sketch.Name)
    try:
        face = rims.again(sketch, step)
        if now == data["last"] and face is None:
            return False
        many = sketch.GeometryCount, sketch.ConstraintCount
        changes, others, aside = _changes(sketch, data, now, face or step)
        if changes:
            from .. import sketch_fit_points

            sketch_fit_points.put(sketch, changes)
        if others is not None:
            _exchange(sketch, data, others)
        changed = _set_aside(sketch, data["aside"], aside) or bool(changes) or others is not None
        data["aside"] = aside
        more = data.get("more") or [0, 0]
        data["more"] = [more[0] + sketch.GeometryCount - many[0], more[1] + sketch.ConstraintCount - many[1]]
        data["last"], data["step"], _waiting[sketch.Document.Name, sketch.Name] = now, face or step, True
        _write(sketch, data)
        if changed:
            sketch.recompute()  # (the steps take their areas in it: take_areas)
            data = read(sketch)
        data["at"] = _places(sketch, data)
        _write(sketch, data)
        return changed
    except Exception as exc:
        warn("%s: its curves do not follow the design: %s" % (sketch.Label, exc))
        return False
    finally:
        _busy.discard(sketch.Name)


def _changes(sketch, data, now, anew):
    """({geometry number: its new curve}, the step as it is now when it has more or fewer fixed curves than before,
    which curves are construction now). anew: the step with the edge of the face as it is now (rims.py)."""
    out, where, at = {}, _where(sketch), _places(sketch, data)
    plain, smooth = ([one for one in data["splines"] if (len(one) > 2) == s] for s in (False, True))
    for gid, closed, *beside in plain + smooth * min(len(smooth), 4):  # (one may go on from another)
        points, before = at.get(str(gid)), data["at"].get(str(gid))
        ends = _ways(sketch, where, points, beside[0], out) if points and beside else None
        if not points or len(points) != len(before or ()):
            continue
        if points == before and ends == data["at"].get(WAYS % gid):
            continue
        curve = sketches.spline(points, closed, ends)
        old = sketch.Geometry[where[gid]]
        if curve.NbPoles == old.NbPoles and curve.NbKnots == old.NbKnots:
            out[where[gid]] = curve
    if "shapes" not in data["step"]:
        return out, None, data["aside"]
    step = with_values(anew, _table(now))
    new = sketches.Drawing(None, step, lambda num, unit="mm": None).lay_out()
    aside = [k for k, (_curve, one) in enumerate(new.curves) if one]
    if not data["fixed"] and not _counts(data["step"]):
        return {**_placed(sketch, data, new), **out}, None, aside
    plain = lambda num, unit="mm": None  # noqa: E731
    old = sketches.Drawing(None, with_values(data["step"], _table(data["last"])), plain, True).lay_out()
    before, after = _fixed(old), _fixed(new)
    other = len(before) != len(after) or [type(old.curves[k][0]) for k in before] != [
        type(new.curves[k][0]) for k in after]  # fmt: skip
    if other and len(old.curves) - len(before) != len(new.curves) - len(after):
        raise ValueError(tr("it gets another number of curves that have dimensions"))
    for (k, gid), a in zip(data["fixed"], before):
        if gid not in where or k != a:
            if other:
                raise ValueError(tr("there are more or fewer curves now, and one of them was taken away by hand"))
            continue
        here, was = sketch.Geometry[where[gid]], old.curves[a][0]
        if not _same(here, was):
            if other:
                raise ValueError(tr("there are more or fewer curves now, and one of them was changed by hand"))
            log("%s: a curve changed by hand stays as it is" % sketch.Label)
        elif not other and not _same(was, new.curves[after[before.index(a)]][0]):
            out[where[gid]] = new.curves[after[before.index(a)]][0]
    if other:
        return out, step, aside
    return {**_placed(sketch, data, new), **out}, None, aside


def _placed(sketch, data, new):
    """The curves with dimensions that do not stand where the parameters put them, there. FreeCAD's solver goes from where
    they stood, and after a large change it can find another answer or none (a side that has turned round). From the
    right place it stays; dimensions that a person changed pull it on from there."""
    ids, where = _marks().drawn_ids(sketch), _where(sketch)
    if len(ids) != len(new.curves):
        return {}
    others = {gid for _k, gid in data["fixed"]} | {one[0] for one in data["splines"]}
    out = {}
    for gid, (curve, _aside_) in zip(ids, new.curves):
        if gid in where and gid not in others and not _same(sketch.Geometry[where[gid]], curve):
            out[where[gid]] = curve
    return out


def _aside(step):
    """The curves that are construction: no outline of the area. (The path of a tube has no area.)"""
    if "shapes" not in step:
        return []
    drawing = sketches.Drawing(None, step, lambda num, unit="mm": None).lay_out()
    return [k for k, (_curve, one) in enumerate(drawing.curves) if one]


def _set_aside(sketch, before, after):
    """A curve that is no outline of the area any more becomes construction, and one that is one again does not stay
    so. True when some were changed."""
    where, ids = _where(sketch), _marks().drawn_ids(sketch)
    turned = [where[ids[k]] for k in set(after) ^ set(before) if k < len(ids) and ids[k] in where]
    for i in turned:
        sketch.toggleConstruction(i)
    return bool(turned)


def _counts(step):
    """Does a formula say how many of something there are?"""
    return any(_names(s.get("count")) or _names((s.get("layout") or {}).get("count")) for s in step.get("shapes", ()))


def _exchange(sketch, data, step):
    """The fixed curves of a sketch taken out, and as many as there are now put in their place."""
    drawing = sketches.Drawing(sketch, step, lambda num, unit="mm": None).lay_out()
    fixed = _fixed(drawing)
    gone = {gid for _k, gid in data["fixed"]}
    stay = [gid for gid in _marks().drawn_ids(sketch) if gid not in gone]
    if len(stay) != len(drawing.curves) - len(fixed):  # (nothing is taken out before that is sure)
        raise ValueError(tr("which of its curves are which is not known any more"))
    sketch.delGeometries(sorted(i for gid, i in _where(sketch).items() if gid in gone))
    where, rest = _where(sketch), iter(stay)
    drawing.where = [None if k in fixed else where.get(next(rest)) for k in range(len(drawing.curves))]
    drawing.put_more(fixed)
    data["fixed"] = [[k, sketch.getGeometryId(drawing.where[k])] for k in fixed]
    was = {gid: k for k, gid in enumerate(_marks().drawn_ids(sketch))}
    aside = {k for k in range(len(drawing.curves)) if k not in fixed and was[_id(sketch, drawing, k)] in data["aside"]}
    data["aside"] = sorted(aside | {k for k in fixed if drawing.curves[k][1]})
    _marks().remember(sketch, drawing)


def _id(sketch, drawing, k):
    return sketch.getGeometryId(drawing.where[k])


def more(sketch):
    """How many curves and dimensions the sketch got (or lost) by following its parameters: no change made by hand."""
    data = read(sketch) if DATA in sketch.PropertiesList else None
    return (data or {}).get("more") or [0, 0]


# ---- the areas


def takes_all(sketch):
    """[(step, its link)] of the steps that take just the areas that the text means (asked before their links are
    renewed for the sketch as it is now)."""
    from .. import sketch_area_id

    data, out = read(sketch) if DATA in sketch.PropertiesList else None, []
    if not data or not data["areas"]:
        return out
    for obj in sketch.InList:
        for prop, rows in sketch_area_id.load(obj).items():
            if prop in obj.PropertiesList and all(row[0] == sketch.Name for row in rows):
                if sorted(row[1] for row in rows) == sorted(data["areas"]):
                    out.append((obj, prop))
    return out


def take_areas(sketch, users):
    """The steps of `users` (takes_all) take the areas that the text means with the parameters as they are now."""
    changed = _waiting.pop((sketch.Document.Name, sketch.Name), None) is not None
    data = read(sketch)
    if not data or not users:
        return
    if changed:
        try:
            areas = [n for n, _p in sketches.regions(sketch, with_values(data["step"], _table(_now(sketch, data))))]
        except Exception as exc:
            warn("%s: which of its areas are meant now is not clear: %s" % (sketch.Label, exc))
            return
        _give(sketch, users, areas)
    else:
        areas = _taken(*users[0])  # (the same ones under the numbers they have now)
    if areas != data["areas"]:
        data["areas"] = areas
        _write(sketch, data)


def _taken(obj, prop):
    from .. import sketch_area_id

    return [sketch_area_id.clean(sub)[0] for _s, subs in sketch_area_id._pairs(getattr(obj, prop)) for sub in subs]


def _give(sketch, users, areas):
    """Other areas of the sketch for these steps."""
    from .. import sketch_area_id

    for obj, prop in users:
        old = _taken(obj, prop)
        rows = sketch_area_id._area_subs(sketch_area_id._pairs(getattr(obj, prop)))
        if sorted(old) == sorted(areas) and not any(row[4] for row in rows):  # (4: FreeCAD lost sight of this one)
            continue
        sketch_area_id._write_link(obj, prop, [[sketch, list(areas)]])
        mapping = {name: [] for name in old}
        mapping[old[0]] = list(areas)
        for target in [obj] + list(obj.InList):
            sketch_area_id._write_metas(target, sketch, mapping)
        sketch_area_id.remember(obj)  # (else it goes back to the area it noted when the sketch is computed once more)
        log("%s: %s takes its areas as they are now (%d)" % (sketch.Label, obj.Label, len(areas)))


def _table(known):
    return {name: values.plain(v) for name, v in known.items()}


def _same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, Part.Point):
        return (App.Vector(a.X, a.Y, a.Z) - App.Vector(b.X, b.Y, b.Z)).Length <= SAME
    for t in (0.0, 0.31, 0.77, 1.0):
        p, q = (c.value(c.FirstParameter + (c.LastParameter - c.FirstParameter) * t) for c in (a, b))
        if (p - q).Length > SAME:
            return False
    return True
