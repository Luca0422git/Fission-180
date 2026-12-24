# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which edge of a projected face a size in a sketch is from, kept through every edit.

A sketch that projects a whole face (Create Sketch does: sketch_auto_project.py) gets a curve for
each of its edges, and FreeCAD tells those apart by counting: the third curve stays the third. A hole
in the face switched off takes a curve away, and the size from the left edge is from the back edge
from then on, or from a round corner, and the sketch fails (2026-12-23). So what each constraint on
such a curve is on is noted after every good compute (remember): what made the edge (lineage.py) and
where the curve lay. When FreeCAD has projected the face again, before the sketch is solved, each
constraint goes to the curve of its own edge (check). One whose edge is gone goes, and the
sketch says so (drop). No GUI code."""

import json
import re

import FreeCAD as App

from . import curves, log

SIZED = "Fission180SizedCurves"
ENDS = (("First", "FirstPos"), ("Second", "SecondPos"), ("Third", "ThirdPos"))
FIRST = -3  # the first projected curve's number (-1 and -2 are the sketch's axes)
_CHECKING = set()
_BEFORE = {}  # (document, sketch) -> (the curves' own numbers, _formulas()) before a change
_CUT = (
    {}
)  # (document, sketch) -> (its constraints, the curves' own numbers, _formulas()) before that
_GONE = {}  # (document, sketch) -> [(_told() then, the sizes that went, what was said before)]


def _facade(geo):
    import Sketcher

    return Sketcher.ExternalGeometryFacade(geo)


def _groups(sketch):
    """{reference: [numbers of the curves projected from it]}"""
    found = {}
    for i, geo in enumerate(list(sketch.ExternalGeo)[2:]):
        found.setdefault(_facade(geo).Ref, []).append(FIRST - i)
    return found


def _on_projected(constraint):
    return [
        (a, getattr(constraint, a)) for a, _p in ENDS if -2000 < getattr(constraint, a) <= FIRST
    ]


def _lie(geo):
    """Where a curve lies, as plain numbers, to compare it later."""
    kind = geo.TypeId.split("Geom")[-1]
    if kind == "LineSegment":
        a, b = geo.StartPoint, geo.EndPoint
        return [kind, a.x, a.y, b.x, b.y]
    if kind == "Point":
        return [kind, geo.X, geo.Y]
    if hasattr(geo, "Center"):
        c, m = geo.Center, _middle(geo)
        return [kind, c.x, c.y, getattr(geo, "Radius", 0.0), m.x, m.y]
    m = _middle(geo)
    return [kind, m.x, m.y]


def _middle(geo):
    return geo.value(0.5 * (geo.FirstParameter + geo.LastParameter))


def _behind(owner, name):
    """The step a face of a reference (a copy of another component's face) was taken from, and its
    name there; `owner` and `name` themselves for any other object."""
    from . import components

    for _depth in range(4):
        if components.is_reference(owner):
            source, subs = components.reference_source(owner)
            picked = [(source, curves._element(sub)) for sub in subs]
        elif owner.TypeId == "PartDesign::SubShapeBinder":
            picked = [
                (linked, curves._element(sub))
                for linked, subs in curves._items(owner.Support)
                for sub in (subs or [""])
            ]
        else:
            break
        if not picked:
            break
        if len(picked) == 1 and not picked[0][1]:
            owner = picked[0][0]  # (all of it: the same number)
            continue
        number = int(name[4:])
        if number > len(picked) or not all(s.startswith("Face") for _o, s in picked):
            break
        owner, name = picked[number - 1]
    return owner, name


def _made_by(sketch, ref, numbers):
    """{number: what made the edge that curve was projected from (Pool.origins), [] unknown}"""
    from . import refind, sketch_external

    found = {n: [] for n in numbers}
    owner = sketch.Document.getObject(ref.split(".", 1)[0])
    if owner is None:
        return found
    name = sketch_external.plain_sub(owner, sketch_external._sub_of(ref, owner.Name))
    if not name or not name.startswith("Face"):
        return found
    face = owner.Shape.getElement(name)
    maker, its_name = _behind(owner, name)
    pool = refind.pool_of(maker.Shape, maker)
    pool.neighbours("Edge", 1)  # (which faces are on both sides of every edge)
    index = getattr(pool, "edge_numbers", None)
    if index is None:
        index = pool.edge_numbers = {e.hashCode(): i for i, e in enumerate(pool.items("Edge"), 1)}
    edges, its_edges = face.Edges, maker.Shape.getElement(its_name).Edges
    if len(edges) != len(its_edges):
        return found
    into = sketch.Placement.inverse()
    spots = []
    for edge, its in zip(edges, its_edges):
        mid = into.multVec(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        spots.append((mid.x, mid.y, edge.Length, index.get(its.hashCode(), 0)))
    geos = sketch.ExternalGeo
    for n in numbers:
        geo = geos[-n - 1]
        try:
            mid, long = _middle(geo), geo.length()
        except Exception:
            continue
        near = [
            i
            for x, y, length, i in spots
            if abs(x - mid.x) < 1e-5 and abs(y - mid.y) < 1e-5 and abs(length - long) < 1e-5
        ]
        if len(near) == 1 and near[0]:
            found[n] = pool.origins("Edge", near[0])
    return found


def _what(constraint):
    """A constraint without the projected curves it is on: to tell whether it is still that one."""
    ends = []
    for attr, pos in ENDS:
        number = getattr(constraint, attr)
        ends.append("*" if -2000 < number <= FIRST else [number, getattr(constraint, pos)])
    return [constraint.Type, ends]


def remember(sketch):
    """After a good compute: what each constraint on a curve of a projected face is on."""
    constraints = sketch.Constraints
    ties = [(i, a, n) for i, c in enumerate(constraints) for a, n in _on_projected(c)]
    data = {}
    if ties:
        geos = sketch.ExternalGeo
        groups = _groups(sketch)
        for place, (ref, numbers) in enumerate(groups.items()):
            mine = [t for t in ties if t[2] in numbers]
            if not mine or len(numbers) < 2:
                continue
            made = _made_by(sketch, ref, {t[2] for t in mine})
            for i, attr, n in mine:
                end = getattr(constraints[i], dict(ENDS)[attr])
                on = [
                    attr,
                    end,
                    made[n],
                    _lie(geos[-n - 1]),
                    len(numbers),
                    n,
                    ref,
                    place,
                    len(groups),
                ]
                data.setdefault(str(i), [_what(constraints[i]), []])[1].append(on)
    text = json.dumps({"count": len(constraints), "on": data}, sort_keys=True) if data else ""
    if text == getattr(sketch, SIZED, ""):
        return
    if SIZED not in sketch.PropertiesList:
        sketch.addProperty(
            "App::PropertyString", SIZED, "Fission180", "Edges its sizes are from", 28
        )
    setattr(sketch, SIZED, text)


def _own_numbers(sketch):
    return [_facade(geo).Id for geo in sketch.ExternalGeo]


def _formulas(sketch):
    """[the formula of each constraint, None without]"""
    engine = {path.lstrip("."): formula for path, formula in sketch.ExpressionEngine}
    return [
        engine.get("Constraints[%d]" % i)
        or (engine.get("Constraints." + c.Name) if c.Name else None)
        for i, c in enumerate(sketch.Constraints)
    ]


def changes(sketch):
    """The projected curves of a sketch that is being computed are about to change."""
    if getattr(sketch, SIZED, ""):
        key = (sketch.Document.Name, sketch.Name)
        _BEFORE[key] = (_own_numbers(sketch), _formulas(sketch))


def took_away(sketch):
    """They changed. True when FreeCAD only took curves away: a face with fewer edges loses its last
    curves first, and every size on those, before the others are put where the edges are now. The
    constraints of before are kept then, for check() once the curves have come. (None may be set
    here: FreeCAD still holds the ones it had, and crashed. Found 2026-12-23.)"""
    key = (sketch.Document.Name, sketch.Name)
    was, formulas = _BEFORE.pop(key, (None, None))
    if was is None or len(sketch.ExternalGeo) >= len(was):
        return False
    _CUT.setdefault(key, (list(sketch.Constraints), was, formulas))
    return True


def forget(doc_name):
    for kept in (_BEFORE, _CUT, _GONE):
        for key in [k for k in kept if k[0] == doc_name]:
            del kept[key]


def _as_before(sketch, key):
    """(constraints, their formulas, ends on a curve that is gone: {(number of the constraint,
    attribute)}): with those FreeCAD took away in this compute."""
    constraints, own, formulas = _CUT.pop(key, (None, None, None))
    if constraints is None:
        return list(sketch.Constraints), _formulas(sketch), set()
    now = {ident: -i - 1 for i, ident in enumerate(_own_numbers(sketch))}
    lost = set()
    for i, constraint in enumerate(constraints):
        for attr, number in _on_projected(constraint):
            new = now.get(own[-number - 1]) if -number <= len(own) else None
            if new is None:
                lost.add((i, attr))
            else:
                setattr(constraint, attr, new)
    return constraints, formulas, lost


def _noted(sketch, constraints):
    """{number of a constraint: [[attribute, which end, made by, lay, how many curves, number, the
    face, its place among the projected ones, how many of those]]} as remembered, {} when the
    sketch's constraints are others by now (somebody edited it)."""
    text = getattr(sketch, SIZED, "")
    if not text:
        return {}
    data = json.loads(text)
    if data["count"] != len(constraints):
        return {}
    if any(_what(constraints[int(i)]) != was for i, (was, _on) in data["on"].items()):
        return {}
    return {int(i): on for i, (_was, on) in data["on"].items()}


def _same_way(lay, geo):
    """1, or -1 for a line that runs the other way round now (its ends changed places)."""
    if lay[0] != "LineSegment" or geo.TypeId != "Part::GeomLineSegment":
        return 1
    way = geo.EndPoint - geo.StartPoint
    return -1 if (lay[3] - lay[1]) * way.x + (lay[4] - lay[2]) * way.y < 0 else 1


def _apart(lay, geo):
    """How far the curve lies from where the other one lay (None: another kind, or another way)."""
    now = _lie(geo)
    if now[0] != lay[0]:
        return None
    if now[0] == "LineSegment":
        a, b = App.Vector(lay[1], lay[2]), App.Vector(lay[3], lay[4])
        c, d = App.Vector(now[1], now[2]), App.Vector(now[3], now[4])
        if (b - a).Length < 1e-9 or (d - c).Length < 1e-9:
            return None
        way = (b - a).normalize()
        if way.cross((d - c).normalize()).Length > 1e-6:
            return None
        return (c - a).cross(way).Length + ((a + b - c - d) * 0.5).Length
    return sum(abs(x - y) for x, y in zip(lay[1:], now[1:]))


def _lies_there(lay, geos, number):
    apart = _apart(lay, geos[-number - 1]) if 0 <= -number - 1 < len(geos) else None
    return apart is not None and apart < 1e-6


def _path(origin):
    """What made an edge without which copy or which piece it is: ["s1.g1", "GXTR", ...]
    (/SHL and /D338: noted until 2026-12-23, as in refind.origins_of)"""
    return [p for p in origin.split("/") if not re.match(r"(copy\d+|K\d+|D\d*|SHL)$", p)]


def _grew(made, now):
    """The same edge a step further on or back: its side is the rounded one's now (a fillet along the
    face's edge went or came), or the same one of another copy."""

    def near(one, others):
        return any(
            a == b[: len(a)] or b == a[: len(b)] for a in [_path(one)] for b in map(_path, others)
        )

    return all(near(one, now) for one in made) and all(near(one, made) for one in now)


def _nearest(lay, geos, numbers):
    """The one of `numbers` that lies nearest to where the curve lay; 0 when that is not clear."""
    gaps = [(_apart(lay, geos[-n - 1]), -n) for n in numbers]
    gaps = sorted(g for g in gaps if g[0] is not None)
    if not gaps or (len(gaps) > 1 and gaps[1][0] < 2.0 * gaps[0][0] + 1e-9):
        return 0
    return -gaps[0][1]


def _drawn_anew(known, made):
    """Were these curves made in another file than what is remembered (`made`)?"""
    from . import lineage

    here = lineage.designs({one for k in known.values() for one in k if one})
    return bool(made and "" not in made and here and here != lineage.designs(made))


def find(geos, known, made, lay, count, was):
    """The curve among those of `known` ({number: what made it}, projected from one element) that is
    the one remembered: its number, None when its edge is gone, or 0 when that cannot be told."""
    numbers = list(known)
    if _drawn_anew(known, made):
        made, known = [], dict.fromkeys(numbers, [])  # (drawn anew in another file: by place)
        count = 0
    if made and "" not in made:
        same = [n for n in numbers if known[n] == made]
        if same:
            gaps = sorted((_apart(lay, geos[-n - 1]) or 0.0, -n) for n in same)
            return -gaps[0][1]
        if all(k and "" not in k for k in known.values()):
            grown = [n for n in numbers if _grew(made, known[n])]
            there = [n for n in numbers if _lies_there(lay, geos, n)]
            return _nearest(lay, geos, grown) or (there[0] if len(there) == 1 else None)
    elif len(numbers) == count and was in numbers and geos[-was - 1].TypeId.endswith(lay[0]):
        return was  # (nothing came or went: FreeCAD's count is right)
    free = [n for n in numbers if not (known[n] and "" not in known[n] and made and "" not in made)]
    return _nearest(lay, geos, free)


def _numbers_of(groups, number, was, ref="", place=0, count=0):
    """The curves of the face a size was on: the face by its name, else the one its curve is of now
    (`number`, None when FreeCAD took that curve away), else by its place among the faces."""
    if ref in groups:
        return groups[ref]
    by_curve = {n: numbers for numbers in groups.values() for n in numbers}
    if number in by_curve:
        return by_curve[number]
    if count == len(groups):
        return list(groups.values())[place]
    return by_curve.get(was) or []


def _told(sketch, constraints):
    """To tell later whether a person has changed the sketch's sizes or curves."""
    return [sketch.GeometryCount] + [_what(c) for c in constraints]


def went(sketch, constraints, gone, formulas=None, sides=None):
    """The constraints with the numbers `gone` go, their edges are gone: kept, with what they were on
    and on which side of it, for when those are there again (_come_back). What FreeCAD computes after an undo step was closed is
    not in that step: Undo brought the edge back and not the size."""
    from . import sketch_auto_project

    noted = _noted(sketch, constraints)
    if not gone or not all(i in noted for i in gone):
        return
    left = _told(sketch, [c for i, c in enumerate(constraints) if i not in gone])
    said = getattr(sketch, sketch_auto_project.LOST_SIZES, "")
    formulas = formulas or _formulas(sketch)
    sides = sides or {}
    rows = [(i, constraints[i], noted[i], formulas[i], sides.get(i)) for i in sorted(gone)]
    _GONE.setdefault((sketch.Document.Name, sketch.Name), []).insert(0, (left, rows, said))


def _come_back(sketch, constraints, formulas, sides, made_by):
    """`constraints` with the ones that went put back in their places, when all the edges they were on
    are there again and nobody has given or taken a size since. `sides`: the side of each. One of which
    it is not known on which side of its edge it was stays away, and the sketch goes on saying so (a post
    12 mm inside a linked part's edge came back 12 mm outside it, without a word: 2026-12-24).
    (constraints, their formulas, sides, how many came, what was said of the sketch before)"""
    from . import sketch_sides

    key = (sketch.Document.Name, sketch.Name)
    kept, count, said = _GONE.get(key) or [], 0, None
    groups, geos = _groups(sketch), sketch.ExternalGeo
    while kept:
        left, rows, before = kept[0]
        if _told(sketch, constraints) != left:
            del _GONE[key]  # (somebody edited the sketch: what is in it now counts)
            break
        whole, with_these, on_sides = list(constraints), list(formulas), list(sides)
        for i, constraint, ons, formula, side in rows:
            for attr, end, made, lay, many, was, *face in ons:
                numbers = _numbers_of(groups, None, was, *face)
                if not numbers or _facade(geos[-numbers[0] - 1]).testFlag("Missing"):
                    return constraints, formulas, sides, count, said
                now = find(geos, made_by(numbers), made, lay, many, was)
                if not now:
                    return constraints, formulas, sides, count, said
                if end in (1, 2) and _same_way(lay, geos[-now - 1]) < 0:
                    end = 3 - end
                setattr(constraint, attr, now)
                setattr(constraint, dict(ENDS)[attr], end)
            if side is None and sketch_sides.has_two(sketch, constraint):
                return constraints, formulas, sides, count, said
            whole.insert(i, constraint)
            with_these.insert(i, formula)
            on_sides.insert(i, side and side.on_another())
        constraints, formulas, sides, count, said = (
            whole,
            with_these,
            on_sides,
            count + len(rows),
            before,
        )
        kept.pop(0)
    return constraints, formulas, sides, count, said


def check(sketch, drop=False):
    """Each constraint on a projected face's curve is on the curve of its own edge. `drop`: one whose
    edge is gone goes; one that went comes back with its edge. True when one changed."""
    from . import sketch_auto_project, sketch_sides

    key = (sketch.Document.Name, sketch.Name)
    if key in _CHECKING or not (getattr(sketch, SIZED, "") or _GONE.get(key)):
        return False
    known = {}  # first number of a group -> what made its curves

    def made_by(numbers):
        if numbers[0] not in known:
            ref = _facade(sketch.ExternalGeo[-numbers[0] - 1]).Ref
            known[numbers[0]] = _made_by(sketch, ref, numbers)
        return known[numbers[0]]

    constraints, formulas, lost = _as_before(sketch, key)
    sides, anew = sketch_sides.noted(sketch) or {}, set()
    changed, gone = _on_their_own(sketch, constraints, lost, made_by, anew)
    gone = (gone if drop else set()) | {i for i, _attr in lost}
    went(sketch, constraints, gone, formulas, sides)
    sides.update({i: sides[i].on_another() for i in anew if i in sides})
    sides = [sides.get(i) for i in range(len(constraints)) if i not in gone]
    constraints = [c for i, c in enumerate(constraints) if i not in gone]
    formulas = [f for i, f in enumerate(formulas) if i not in gone]
    back, said = 0, None
    if not gone:
        constraints, formulas, sides, back, said = _come_back(
            sketch, constraints, formulas, sides, made_by
        )
    if gone or back or anew:
        sketch_sides.renumbered(sketch, {i: side for i, side in enumerate(sides) if side})
    if not (changed or gone or back or len(constraints) != len(sketch.Constraints)):
        return False
    _CHECKING.add(key)
    try:
        sketch.Constraints = constraints
        for i, (formula, now) in enumerate(zip(formulas, _formulas(sketch))):
            if formula and formula != now:
                sketch.setExpression("Constraints[%d]" % i, formula)
        if gone:
            sketch_auto_project._say_dropped(sketch, len(gone))
        if back:
            setattr(sketch, sketch_auto_project.LOST_SIZES, said)
        log("%s: its sizes stay on their own edges" % sketch.Label)
    finally:
        _CHECKING.discard(key)
    return True


def _on_their_own(sketch, constraints, lost, made_by, anew):
    """The curves of `constraints` changed to those of their own edges: (one was, the numbers of
    the constraints whose edge is gone). One that is found is taken out of `lost`; one whose edge was
    drawn anew in another file is put in `anew`."""
    groups = _groups(sketch)
    geos = sketch.ExternalGeo
    changed, gone = False, set()
    for i, ons in _noted(sketch, constraints).items():
        for attr, end, made, lay, count, was, *face in ons:
            number = getattr(constraints[i], attr)
            numbers = _numbers_of(groups, None if (i, attr) in lost else number, was, *face)
            if not numbers or _facade(geos[-numbers[0] - 1]).testFlag("Missing"):
                continue
            now = find(geos, made_by(numbers), made, lay, count, was)
            if _drawn_anew(made_by(numbers), made):
                anew.add(i)
            if now is None or (now == 0 and not _lies_there(lay, geos, number)):
                gone.add(i)  # (0: which one it is cannot be told, and FreeCAD only counted)
            if not now:
                continue
            lost.discard((i, attr))
            if end in (1, 2) and _same_way(lay, geos[-now - 1]) < 0:
                end = 3 - end
            if (now, end) != (number, getattr(constraints[i], dict(ENDS)[attr])):
                setattr(constraints[i], attr, now)
                setattr(constraints[i], dict(ENDS)[attr], end)
                changed = True
    return changed, gone
