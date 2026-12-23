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

import FreeCAD as App

from . import curves, log

SIZED = "Fission180SizedCurves"
ENDS = (("First", "FirstPos"), ("Second", "SecondPos"), ("Third", "ThirdPos"))
FIRST = -3  # the first projected curve's number (-1 and -2 are the sketch's axes)
_CHECKING = set()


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
    return [(a, getattr(constraint, a)) for a, _p in ENDS if -2000 < getattr(constraint, a) <= FIRST]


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
        for ref, numbers in _groups(sketch).items():
            mine = [t for t in ties if t[2] in numbers]
            if not mine or len(numbers) < 2:
                continue
            made = _made_by(sketch, ref, {t[2] for t in mine})
            for i, attr, n in mine:
                end = getattr(constraints[i], dict(ENDS)[attr])
                on = [attr, end, made[n], _lie(geos[-n - 1]), len(numbers), n]
                data.setdefault(str(i), [_what(constraints[i]), []])[1].append(on)
    text = json.dumps({"count": len(constraints), "on": data}, sort_keys=True) if data else ""
    if text == getattr(sketch, SIZED, ""):
        return
    if SIZED not in sketch.PropertiesList:
        sketch.addProperty("App::PropertyString", SIZED, "Fission180", "Edges its sizes are from", 28)
    setattr(sketch, SIZED, text)


def _noted(sketch):
    """{number of a constraint: [[attribute, which end, made by, lay, how many curves, number]]} as remembered,
    {} when the sketch's constraints are others by now (somebody edited it)."""
    text = getattr(sketch, SIZED, "")
    if not text:
        return {}
    data = json.loads(text)
    constraints = sketch.Constraints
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


def find(geos, known, made, lay, count, was):
    """The curve among those of `known` ({number: what made it}, projected from one element) that is
    the one remembered: its number, None when its edge is gone, or 0 when that cannot be told."""
    from . import lineage

    numbers = list(known)
    here = lineage.designs({one for k in known.values() for one in k if one})
    if made and "" not in made and here and here != lineage.designs(made):
        made, known = [], dict.fromkeys(numbers, [])  # (drawn anew in another file: by place)
        count = 0
    if made and "" not in made:
        same = [n for n in numbers if known[n] == made]
        if same:
            gaps = sorted((_apart(lay, geos[-n - 1]) or 0.0, -n) for n in same)
            return -gaps[0][1]
        if all(k and "" not in k for k in known.values()):
            return None
    elif len(numbers) == count and was in numbers and geos[-was - 1].TypeId.endswith(lay[0]):
        return was  # (nothing came or went: FreeCAD's count is right)
    free = [n for n in numbers if not (known[n] and "" not in known[n] and made and "" not in made)]
    gaps = [(_apart(lay, geos[-n - 1]), -n) for n in free]
    gaps = sorted(g for g in gaps if g[0] is not None)
    if not gaps or (len(gaps) > 1 and gaps[1][0] < 2.0 * gaps[0][0] + 1e-9):
        return 0
    return -gaps[0][1]


def check(sketch, drop=False):
    """Each constraint on a projected face's curve is on the curve of its own edge. `drop`: one whose
    edge is gone goes. True when one changed."""
    key = (sketch.Document.Name, sketch.Name)
    if key in _CHECKING:
        return False
    noted = _noted(sketch)
    if not noted:
        return False
    group_of = {n: numbers for numbers in _groups(sketch).values() for n in numbers}
    geos = sketch.ExternalGeo
    constraints = list(sketch.Constraints)
    changed, gone = False, set()
    known = {}  # first number of a group -> what made its curves
    for i, ons in noted.items():
        for attr, end, made, lay, count, was in ons:
            number = getattr(constraints[i], attr)
            numbers = group_of.get(number) or group_of.get(was) or []
            if not numbers or _facade(geos[-numbers[0] - 1]).testFlag("Missing"):
                continue
            if numbers[0] not in known:
                ref = _facade(geos[-numbers[0] - 1]).Ref
                known[numbers[0]] = _made_by(sketch, ref, numbers)
            now = find(geos, known[numbers[0]], made, lay, count, was)
            if now is None or (now == 0 and not _lies_there(lay, geos, number)):
                gone.add(i)  # (0: which one it is cannot be told, and FreeCAD only counted)
            if not now:
                continue
            if end in (1, 2) and _same_way(lay, geos[-now - 1]) < 0:
                end = 3 - end
            if (now, end) != (number, getattr(constraints[i], dict(ENDS)[attr])):
                setattr(constraints[i], attr, now)
                setattr(constraints[i], dict(ENDS)[attr], end)
                changed = True
    if gone and drop:
        constraints = [c for i, c in enumerate(constraints) if i not in gone]
        changed = True
    if not changed:
        return False
    _CHECKING.add(key)
    try:
        sketch.Constraints = constraints
        if gone and drop:
            from . import sketch_auto_project

            sketch_auto_project._say_dropped(sketch, len(gone))
        log("%s: its sizes stay on their own edges" % sketch.Label)
    finally:
        _CHECKING.discard(key)
    return True
