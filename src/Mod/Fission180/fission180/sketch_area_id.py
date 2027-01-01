# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step keeps the sketch areas it was made from when the sketch changes.

FreeCAD names a sketch's closed areas by number ("InternalFace7") and follows an area a
step links to by an internal name made from the curves' corners. Change a dimension or a
parameter far enough and that internal name is no longer found: FreeCAD marks the link
"?InternalFace7" and the step fails with "Sub shape not found: Sketch.InternalFace7", though
the area is still there (two overlapping circles moved past each other: the lens between
them is "lost"). That is the book report's drone, whose point is that it follows its
parameters: "Not changed: with Arm_Length = 60, Extrude 1 would break".

Every object that links to a sketch's areas (Extrude, Revolve, Sweep, Loft, their hidden
profile helpers: anything with a link to "InternalFaceN") gets the property
`Fission180AreaIds`: for each such link, what bounds each area (sketch_area_id_core: the
curves by their stable ids, the side of each the area is on, a point inside). The notes are
taken each time such an object has been computed without a problem: its links then name the
areas it was really built from. Right after FreeCAD has computed a sketch, and before the
steps that use it are computed, the same document observer (the place sketch_area_fill
completes the areas) looks at each of those links: an area FreeCAD lost, or whose number
now names another area (FreeCAD also renames links by itself, and for sketch areas it can
pick the wrong one), is found again by what bounds it, and the link (and the step's own
note of its profiles) is written with the number it has now. A design made before this (no
`Fission180AreaIds`) is given the notes before the first change after it was opened, from
the areas as they were saved.

Areas that touch are also noted by the outline they make together, and what was picked stays noted
when the areas change (_plan): a rectangle over the edge of a pocket is three areas, and with a wider pocket
two. The step took those two, and when the third came back it stayed out: a strip of the boss was missing
(a random part, 2027-01-01). Now the areas picked are taken again as soon as they are all there, and else every
area inside the outline they made.

No Qt: it works headless (golden models, the AI tools) and inside any recompute (Change
Parameters' trial rebuild included).
"""

import json
import math
import re
import sys

import FreeCAD as App

from . import sketch_area_id_core as core

PROP = "Fission180AreaIds"
PREFIX = "InternalFace"
TURNED = re.compile(r"(edge|vertex)\d+$")  # (FreeCAD's own spelling, see _turned)
# JSON notes of the feature kinds that list their profiles as [[object name, sub], ...]
METAS = ("Fission180Extrude", "Fission180Revolve", "Fission180Sweep", "Fission180Loft")
TOL = 1e-6
MANY_EDGES = 60  # above this an area is worked out in a quicker way (see _probes)
MAX_CURVES = 4000  # a larger sketch is left alone (time)


def is_sketch(obj):
    try:
        return obj is not None and obj.isDerivedFrom("Sketcher::SketchObject")
    except Exception:
        return False


# -- the curves of a sketch -----------------------------------------------------------------------
class _Curve:
    """One profile-making curve of a sketch: its id, its geometry and a quick box."""

    __slots__ = ("id", "geometry", "box", "kind", "data", "_shape")

    def __init__(self, ident, geometry):
        self.id = ident
        self.geometry = geometry
        self._shape = None
        name = type(geometry).__name__
        self.kind = name
        self.data = None
        try:
            if name == "LineSegment":
                a, b = geometry.StartPoint, geometry.EndPoint
                self.data = (a.x, a.y, b.x, b.y)
                self.box = (min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y))
            elif name in ("Circle", "ArcOfCircle"):
                c, r = geometry.Center, geometry.Radius
                self.data = (c.x, c.y, r)
                self.box = (c.x - r, c.y - r, c.x + r, c.y + r)
                if name == "ArcOfCircle":  # (its middle, and how far its ends are from that)
                    first, last = geometry.FirstParameter, geometry.LastParameter
                    middle, end = geometry.value((first + last) / 2.0), geometry.value(first)
                    self.data += (middle.x, middle.y, middle.distanceToPoint(end))
            else:
                box = geometry.toShape().BoundBox
                self.box = (box.XMin, box.YMin, box.XMax, box.YMax)
        except Exception:
            self.box = (-1e30, -1e30, 1e30, 1e30)

    def shape(self):
        if self._shape is None:
            self._shape = self.geometry.toShape()
        return self._shape

    def near(self, x, y, tol):
        x0, y0, x1, y1 = self.box
        return x0 - tol <= x <= x1 + tol and y0 - tol <= y <= y1 + tol

    def holds(self, point, tol):
        """True when `point` (sketch coordinates) lies on the curve."""
        x, y = point.x, point.y
        if not self.near(x, y, tol):
            return False
        if self.kind == "LineSegment":
            ax, ay, bx, by = self.data
            dx, dy = bx - ax, by - ay
            length2 = dx * dx + dy * dy
            if length2 < 1e-24:
                return math.hypot(x - ax, y - ay) <= tol
            t = ((x - ax) * dx + (y - ay) * dy) / length2
            if t < -1e-9 or t > 1.0 + 1e-9:
                return False
            return abs((x - ax) * dy - (y - ay) * dx) / math.sqrt(length2) <= tol
        if self.kind == "Circle":
            cx, cy, r = self.data
            return abs(math.hypot(x - cx, y - cy) - r) <= tol
        if self.kind == "ArcOfCircle":  # (measuring the arc itself is slow: only for points where it can be)
            cx, cy, r, mx, my, far = self.data
            if abs(math.hypot(x - cx, y - cy) - r) > 2 * tol or math.hypot(x - mx, y - my) > far + 1e-3:
                return False
        try:
            import Part

            return self.shape().distToShape(Part.Vertex(point))[0] <= tol
        except Exception:
            return False

    def side(self, on, inner):
        """ "l" or "r": on which side of the curve (seen along its own direction) the point
        `inner` lies, next to the curve's point `on`."""
        try:
            if self.kind == "LineSegment":
                ax, ay, bx, by = self.data
                tx, ty = bx - ax, by - ay
            else:
                tangent = self.geometry.tangent(self.geometry.parameter(on))[0]
                tx, ty = tangent.x, tangent.y
            cross = tx * (inner.y - on.y) - ty * (inner.x - on.x)
            return "l" if cross > 0 else "r"
        except Exception:
            return "l"


def curves(sketch):
    """The sketch's profile-making curves: its own (not construction) as "g<id>", the
    projected ones that make profiles as "x<id>"."""
    found = []
    try:
        for facade in sketch.GeometryFacadeList:
            try:
                if facade.Construction:
                    continue
                geometry = facade.Geometry
                if type(geometry).__name__ == "Point":
                    continue
                found.append(_Curve("g%d" % facade.Id, geometry))
            except Exception:
                continue
    except Exception:
        return []
    try:
        import Sketcher

        for geometry in list(sketch.ExternalGeo)[2:]:  # (the first two are the axes)
            try:
                if type(geometry).__name__ == "Point":
                    continue
                facade = Sketcher.ExternalGeometryFacade(geometry)
                if not facade.testFlag("Defining"):
                    continue
                found.append(_Curve("x%d" % facade.Id, geometry))
            except Exception:
                continue
    except Exception:
        pass
    return found


# -- signatures -----------------------------------------------------------------------------------
def _inner_point(face):
    from . import sketch_regions

    point = sketch_regions.inner_point(face)
    return point if point is not None else face.CenterOfMass


def _edge_probe(face, edge):
    """(a point on the edge, a point just inside the face next to it), or None."""
    try:
        first, last = edge.ParameterRange
        for share in (0.5, 0.31, 0.69):
            u = first + (last - first) * share
            on = edge.valueAt(u)
            tangent = edge.tangentAt(u)
            across = App.Vector(-tangent.y, tangent.x, 0)
            if across.Length < 1e-12:
                continue
            across.normalize()
            step = max(1e-5, min(1e-3 * math.sqrt(max(face.Area, 1e-12)), 0.05 * edge.Length))
            for sign in (1.0, -1.0):
                inner = on + across * (step * sign)
                if face.isInside(inner, 1e-9, True):
                    return on, inner
    except Exception:
        return None
    return None


def _probes(face):
    """_edge_probe of every edge of the face. Asking a face of hundreds of edges (a gear, a text) whether a point is in
    it takes long, so there each outline is asked once: seen along its direction, the face lies on one side of all of it."""
    edges = face.Edges
    if len(edges) <= MANY_EDGES:
        return [_edge_probe(face, edge) for edge in edges]
    out, size = [], 1e-3 * math.sqrt(max(face.Area, 1e-12))
    for wire in face.Wires:
        side = None
        for edge in wire.Edges:
            way = {"Forward": 1.0, "Reversed": -1.0}.get(edge.Orientation)
            try:
                first, last = edge.ParameterRange
                on, tangent = edge.valueAt((first + last) / 2.0), edge.tangentAt((first + last) / 2.0)
                across = App.Vector(-tangent.y, tangent.x, 0).normalize()
            except Exception:
                way = None
            if side is None or way is None:
                probe = _edge_probe(face, edge)
                if probe is not None and way is not None:
                    middle, inner = probe
                    if middle.distanceToPoint(on) < 1e-9:
                        side = math.copysign(1.0, (inner - on).dot(across)) * way
                out.append(probe)
                continue
            step = max(1e-5, min(size, 0.05 * edge.Length))
            out.append((on, on + across * (step * side * way)))
    return out


class _Near:
    """The curves that a point can lie on, found by its x."""

    def __init__(self, sketch_curves):
        self.all = sketch_curves
        self.low = min((c.box[0] for c in sketch_curves), default=0.0)
        self.step = (max((c.box[2] for c in sketch_curves), default=0.0) - self.low) / max(len(sketch_curves), 1)
        self.cells, self.wide = {}, []
        if self.step < 1e-3 or self.step > 1e6:  # (nothing to sort by: all of them, each time)
            self.wide = sketch_curves
            return
        for curve in sketch_curves:
            a, b = self._cell(curve.box[0] - 1e-3), self._cell(curve.box[2] + 1e-3)
            if b - a > 64:
                self.wide.append(curve)
                continue
            for k in range(a, b + 1):
                self.cells.setdefault(k, []).append(curve)

    def _cell(self, x):
        return int(math.floor((x - self.low) / self.step))

    def at(self, x):
        return self.wide + self.cells.get(self._cell(x), []) if self.cells else self.wide


def _marks(face, sketch_curves):
    """[(a point on the edge, [(curve id, the side of it the face is on)])] for every edge of an area."""
    marks = []
    probes = _probes(face)
    near = _Near(sketch_curves) if len(probes) > MANY_EDGES else None
    for probe in probes:
        if probe is None:
            continue
        on, inner = probe
        tol = max(TOL, 1e-7 * max(1.0, abs(on.x), abs(on.y)))
        sides = [
            (curve.id, curve.side(on, inner))
            for curve in (near.at(on.x) if near and tol < 1e-3 else sketch_curves)
            if curve.holds(on, tol)
        ]
        marks.append(((round(on.x, 5), round(on.y, 5)), sides))
    return marks


def signature(face, sketch_curves, marks=None):
    """The signature of one area (a face in sketch coordinates)."""
    marks = _marks(face, sketch_curves) if marks is None else marks
    point = _inner_point(face)
    found = core.normalised([pair for _on, sides in marks for pair in sides], (point.x, point.y), face.Area)
    found["newest"] = _newest(sketch_curves)
    return found


def _newest(sketch_curves):
    """[the highest id of the sketch's own curves, of its projected ones]: a curve with a
    higher id later was drawn after the area was noted (FreeCAD counts the ids up)."""
    return [
        max([int(c.id[1:]) for c in sketch_curves if c.id[0] == kind] or [0]) for kind in "gx"
    ]


def _cut_since(sketch, signature_, faces):
    """The areas (names, in the sketch's order) that make up the noted area now that curves
    drawn since cut it: the sketch without the new curves still has the area (the same
    bounds), wherever its curves were moved in the same edit, and each area lying in it is a
    piece. [] when no curve was drawn since or the area is not found that way."""
    newest = signature_.get("newest")
    if not newest or not core.bounds_key(signature_):
        return []
    now = curves(sketch)
    old = [c for c in now if int(c.id[1:]) <= newest["gx".index(c.id[0])]]
    if len(old) == len(now):
        return []
    return _inside(sketch, now, old, signature_, faces)


def _inside(sketch, now, old, signature_, faces):
    """The areas (names, in the sketch's order) inside the one that the curves `old` make by themselves with the
    bounds of `signature_`; [] when they make none."""
    from . import sketch_regions

    wanted = core.bounds_key(signature_)
    if not wanted or len(now) > MAX_CUT_CURVES:
        return []
    if not {c for c, _s in wanted} <= {c.id for c in old}:
        return []  # (a curve around it is gone)
    before = [f for f in _regions_of(sketch, old) if core.bounds_key(signature(f, old)) == wanted]
    if not before:
        return []
    if len(before) > 1:  # (several with the same bounds: the one the noted point is nearest to)
        gaps = _gaps(signature_, dict(enumerate(before)))
        before.sort(key=lambda f: gaps[next(i for i, b in enumerate(before) if b is f)])
    whole = before[0]
    inside = {}
    for name, face in faces.items():
        point = sketch_regions.inner_point(face)
        if point is not None and whole.isInside(point, 1e-7, True):
            inside[name] = face
    return _without_islands(inside, now, {c for c, _s in wanted})


def _in_outline(sketch, outline, faces):
    """The areas inside an outline noted earlier (bounds, point), by the curves around it alone: wherever they are
    now, and whatever else of the sketch runs through it now."""
    around = {c for c, _s in core.bounds_key(outline)}
    now = curves(sketch)
    return _inside(sketch, now, [c for c in now if c.id in around], outline, faces)


def _without_islands(pieces, sketch_curves, around):
    """The pieces' names without the areas inside a loop that touches nothing of the area's
    outline (`around`: its curves), directly or through other curves: a circle drawn inside
    an area is a hole in it, a line across cuts it."""
    outlines, loops = {}, []
    for name, face in pieces.items():
        outer = face.OuterWire
        for wire in face.Wires:
            ids = set()
            for edge in wire.Edges:
                on = edge.valueAt(sum(edge.ParameterRange) / 2.0)
                tol = max(TOL, 1e-7 * max(1.0, abs(on.x), abs(on.y)))
                ids |= {c.id for c in sketch_curves if c.holds(on, tol)}
            loops.append(ids)
            if wire.isSame(outer):
                outlines[name] = ids
    joined, grew = set(around), True
    while grew:
        grew = False
        for ids in loops:
            if ids & joined and not ids <= joined:
                joined |= ids
                grew = True
    return [name for name in pieces if outlines.get(name, set()) & joined]


MAX_CUT_CURVES = 1000  # (time)
_BEFORE = {}  # (document, sketch) -> (what it was made from, {ids of some of its curves: the areas those make})


def _regions_of(sketch, old):
    """The areas the curves `old` make by themselves (the answers are kept: every area of
    every step asks for the same)."""
    from . import sketch_regions

    key = (sketch.Document.Name, sketch.Name)
    mark, ids = _fingerprint(sketch), tuple(c.id for c in old)
    kept = _BEFORE.get(key)
    if kept is None or mark is None or kept[0] != mark:
        kept = _BEFORE[key] = (mark, {})
    if ids not in kept[1]:
        kept[1][ids] = sketch_regions.regions([c.shape() for c in old])
    return kept[1][ids]


def _find(sketch, signature_, current, faces, by_point=True):
    """[the names of the areas that are the noted area now] (core.match_all, after the exact
    answer for an area cut by curves drawn since)."""
    wanted = core.bounds_key(signature_)
    if wanted and not any(core.bounds_key(s) == wanted for s in current.values()):
        try:
            cut = _cut_since(sketch, signature_, faces)
        except Exception:
            cut = []
        if not cut:
            try:
                cut = _in_outline(sketch, signature_, faces)
            except Exception:
                cut = []
        if cut:
            return cut
    return core.match_all(signature_, current, _gaps(signature_, faces), by_point)


_CACHE = {}  # (document, sketch) -> (fingerprint, {name: signature}, {name: face}, {name: _marks})


def _fingerprint(sketch):
    try:
        shape = sketch.InternalShape
        if shape.isNull():
            return ()
        marks = []
        for face in shape.Faces:
            c = face.CenterOfMass
            marks.append((round(face.Area, 7), round(c.x, 7), round(c.y, 7), len(face.Edges)))
        ids = tuple(f.Id for f in sketch.GeometryFacadeList)
        return (tuple(marks), ids)
    except Exception:
        return None


def signatures(sketch):
    """({"InternalFaceN": signature}, {"InternalFaceN": face in sketch coordinates}) of the
    sketch's areas as they are now (kept until the areas change)."""
    key = (sketch.Document.Name, sketch.Name)
    mark = _fingerprint(sketch)
    cached = _CACHE.get(key)
    if cached is not None and mark is not None and cached[0] == mark:
        return cached[1], cached[2]
    found, faces, marks = {}, {}, {}
    try:
        shape = sketch.InternalShape
        listed = [] if shape.isNull() else list(shape.Faces)
    except Exception:
        listed = []
    own = curves(sketch)
    if len(own) <= MAX_CURVES:
        for i, face in enumerate(listed, start=1):
            try:
                name = "%s%d" % (PREFIX, i)
                marks[name] = _marks(face, own)
                found[name] = signature(face, own, marks[name])
                faces[name] = face
            except Exception:
                continue
    if mark is not None:
        _CACHE[key] = (mark, found, faces, marks)
    return found, faces


def _groups(sketch, names):
    """The areas `names` by what touches: [{"bounds": what bounds them together, "point": in the largest, "areas":
    [[bounds, point] of each]}]. An edge that two of them share is inside. [] when one of them is not there."""
    known, _faces = signatures(sketch)
    if not names or any(name not in known for name in names):
        return []
    cached = _CACHE.get((sketch.Document.Name, sketch.Name))
    own = curves(sketch) if cached is None else None
    marks = {n: cached[3][n] if cached is not None else _marks(_faces[n], own) for n in names}
    at, group = {}, {name: name for name in names}

    def head(name):
        while group[name] != name:
            name = group[name]
        return name

    for name in names:
        for on, _sides in marks[name]:
            if on in at:
                group[head(name)] = head(at[on])
            at.setdefault(on, name)
    found = {}
    for name in names:
        found.setdefault(head(name), []).append(name)
    out = []
    for members in found.values():
        shared = {}
        for name in members:
            for on, _sides in marks[name]:
                shared[on] = shared.get(on, 0) + 1
        pairs = [pair for name in members for on, sides in marks[name] if shared[on] == 1 for pair in sides]
        largest = max(members, key=lambda n: known[n].get("area") or 0.0)
        out.append({
            "bounds": [list(pair) for pair in sorted(set(pairs))],
            "point": known[largest]["point"],
            "areas": [[known[n]["bounds"], known[n]["point"]] for n in members],
        })
    return out


def _gaps(signature_, faces):
    """{name: how far the remembered point is from that area} (0 inside it)."""
    import Part

    x, y = signature_.get("point") or (0.0, 0.0)
    point = App.Vector(float(x), float(y), 0.0)
    vertex = Part.Vertex(point)
    gaps = {}
    for name, face in faces.items():
        try:
            if face.isInside(point, 1e-7, True):
                gaps[name] = 0.0
            else:
                gaps[name] = face.distToShape(vertex)[0]
        except Exception:
            gaps[name] = float("inf")
    return gaps


# -- the links of an object -----------------------------------------------------------------------
def _pairs(value):
    """[[object, [sub names]]] of a link property's value, whatever its kind."""
    if value is None:
        return []
    if isinstance(value, tuple) and len(value) == 2 and hasattr(value[0], "Name"):
        subs = value[1]
        subs = [subs] if isinstance(subs, str) else list(subs or [])
        return [[value[0], subs]]
    found = []
    if isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, (list, tuple)) and len(item) == 2 and hasattr(item[0], "Name"):
                subs = item[1]
                subs = [subs] if isinstance(subs, str) else list(subs or [])
                found.append([item[0], subs])
    return found


def clean(sub):
    """(the area's name, True when FreeCAD marked the reference as lost): FreeCAD writes
    "?InternalFace3" once it no longer finds the area it had linked."""
    sub = str(sub)
    missing = sub.startswith("?")
    return (sub[1:] if missing else sub), missing


def _area_subs(pairs):
    """[(pair index, sub index, sketch, area name, lost)] for every sketch area in a link's
    pairs, in the link's own order."""
    found = []
    for i, (target, subs) in enumerate(pairs):
        if not is_sketch(target):
            continue
        for j, sub in enumerate(subs):
            name, missing = clean(sub)
            if name.startswith(PREFIX):
                found.append((i, j, target, name, missing))
    return found


def _turned(pairs, entries):
    """`pairs` with the areas FreeCAD wrote as "edge1" named as lost ones again. After an Undo and a Redo of a line
    drawn in a sketch whose areas Fission 180 completes, FreeCAD looked for the area by its shape, found a line of the
    sketch and linked that: a body made from the area of another body's sketch had no profile any more (2026-12-29).
    `entries`: the link's notes, which say how many areas it had. Nobody picks "edge1": a picked line is "Edge1"."""
    if len(_area_subs(pairs)) >= len(entries):
        return pairs
    fixed = [[t, ["?" + PREFIX + "0" if is_sketch(t) and TURNED.match(str(s)) else s for s in subs]] for t, subs in pairs]
    flat = _area_subs(fixed)
    if len(flat) != len(entries) or any(e[0] != t.Name for e, (_i, _j, t, _n, _m) in zip(entries, flat)):
        return pairs
    for entry, (i, j, _target, _name, _missing) in zip(entries, flat):
        if TURNED.match(str(pairs[i][1][j])):
            fixed[i][1][j] = "?" + entry[1]
    return fixed


def area_links(obj):
    """{property: pairs} for the link properties of `obj` that point at areas of a sketch
    ("InternalFaceN")."""
    found = {}
    try:
        names = _link_names(obj)
    except Exception:
        return found
    for name in names:
        try:
            pairs = _pairs(getattr(obj, name))
        except Exception:
            continue
        if _area_subs(pairs):
            found[name] = pairs
    return found


_MEMORY = {}  # (document, object) -> notes of a design opened without them (adopt)
_OUTLINED = {}  # (document, object) -> (its notes as saved, the same with the outlines of areas that touch) (adopt)


def load(obj):
    """The notes of `obj`: {link property: [[sketch name, area name, signature], ...]}, one
    entry for each sketch area the link holds, in the link's order."""
    try:
        text = getattr(obj, PROP, "")
        if text:
            noted = _OUTLINED.get((obj.Document.Name, obj.Name))
            return json.loads(noted[1] if noted and noted[0] == text else text)
        return json.loads(json.dumps(_MEMORY.get((obj.Document.Name, obj.Name)) or {}))
    except Exception:
        return {}


def has_notes(obj):
    try:
        if PROP in obj.PropertiesList:
            return True
        return (obj.Document.Name, obj.Name) in _MEMORY
    except Exception:
        return False


def _save(obj, data):
    """Write the notes into the object's (hidden) property."""
    _MEMORY.pop((obj.Document.Name, obj.Name), None)
    text = json.dumps(data, sort_keys=True) if data else ""
    if PROP not in obj.PropertiesList:
        if not text:
            return
        obj.addProperty(
            "App::PropertyString", PROP, "Fission180", "What bounds the sketch areas used", 0
        )
        obj.setEditorMode(PROP, 2)
    if getattr(obj, PROP) != text:
        setattr(obj, PROP, text)


def notes_for(obj, old=None):
    """What bounds every sketch area `obj` links to, as the sketches are now. An area
    FreeCAD has marked as lost keeps the note it had (`old`): its number says nothing any
    more, the note is all that finds it again."""
    data = {}
    old = old or {}
    for prop, pairs in area_links(obj).items():
        before = old.get(prop) or []
        entries = []
        for k, (_i, _j, sketch, name, missing) in enumerate(_area_subs(pairs)):
            kept = before[k] if k < len(before) and before[k][0] == sketch.Name else None
            if missing:
                entries.append(kept if kept is not None else [sketch.Name, name, None])
                continue
            known, _faces = signatures(sketch)
            entries.append([sketch.Name, name, known.get(name)])
        if entries:
            data[prop] = entries
            for sketch in {target for _i, _j, target, _n, _m in _area_subs(pairs)}:
                _note_outline(sketch, entries, before)
    return data


def _of(sketch, entries):
    """The places of a sketch's areas in a link's notes."""
    return [k for k, entry in enumerate(entries) if entry and entry[0] == sketch.Name]


def _bounds(entries, places):
    return sorted(sorted(map(list, core.bounds_key(entries[k][2] or {}))) for k in places)


def _extra(entries, places):
    """What is noted of a sketch's areas in a link besides each by itself (with the first of them): "together", the
    outlines they make (_groups), and "picked", those of the areas that were picked, when these are others now."""
    first = entries[places[0]] if places else []
    return first[3] if len(first) > 3 and isinstance(first[3], dict) else {}


def _note_outline(sketch, entries, before, picked=None):
    """Add to the first note of the sketch's areas what _extra says. `before`: the link's notes until now. As long as
    they name the same areas, what was picked stays; else these were picked just now. picked: says it itself."""
    places, old = _of(sketch, entries), _of(sketch, before)
    if not places:
        return
    del entries[places[0]][3:]
    if any(not entries[k][2] for k in places):
        return
    if picked is None and old and _bounds(entries, places) == _bounds(before, old):
        picked = _extra(before, old).get("picked")
    groups = _groups(sketch, [entries[k][1] for k in places])
    extra = {}
    if len(places) > 1 and any(len(group["areas"]) > 1 for group in groups):
        extra["together"] = groups
    if picked and _all_bounds(picked) != _bounds(entries, places):
        extra["picked"] = picked
    if extra:
        entries[places[0]].append(extra)


def _all_bounds(groups):
    return sorted(sorted(map(list, bounds)) for group in groups for bounds, _point in group["areas"])


def _alone(entries, places):
    """The areas noted, each as an outline of its own."""
    return [
        {"bounds": e[2]["bounds"], "point": e[2]["point"], "areas": [[e[2]["bounds"], e[2]["point"]]]}
        for e in (entries[k] for k in places)
        if e[2] and e[2].get("bounds")
    ]


def _plan(sketch, entries, places, current, faces):
    """(the names of the areas a link is to take now, what was picked) when what it noted says so as a whole, else
    (None, what was picked): the very areas that were picked, when all of them are there; else every area inside the
    outlines these made together; else, unless the areas it took last are still there, every one inside their
    outlines. None: each area is looked for by itself, as follow() does."""
    extra = _extra(entries, places)
    noted = extra.get("together") or _alone(entries, places)
    picked = extra.get("picked") or noted
    there = {}
    for name in current:
        there.setdefault(core.bounds_key(current[name]), []).append(name)

    def exact(groups):
        names = []
        for group in groups:
            for bounds, point in group["areas"]:
                twins = [n for n in there.get(frozenset(map(tuple, bounds)), ()) if n not in names]
                if not twins:
                    return None
                if len(twins) > 1:
                    gaps = _gaps({"point": point}, {n: faces[n] for n in twins})
                    twins.sort(key=lambda n: gaps[n])
                names.append(twins[0])
        return names

    def inside(groups):
        sides = {tuple(side) for group in groups for bounds, _point in group["areas"] for side in bounds}
        other = {"l": "r", "r": "l"}
        names = []
        for group in groups:
            found = _in_outline(sketch, group, faces)
            if not found:
                return None
            for name in found:  # (what lies on the far side of a curve that what was picked ended at stays out: a hole)
                far = any((c, other[s]) in sides and (c, s) not in sides for c, s in core.bounds_key(current[name]))
                if not far and name not in names:
                    names.append(name)
        return names

    if sum(len(group["areas"]) for group in noted) != len(places):
        return None, None  # (an area without a note among them)
    if "picked" in extra:
        names = exact(picked) or inside(picked)
        if names:
            return names, picked
    if exact(noted):
        return None, picked
    if len(places) > 1:
        names = inside(noted)
        if names:
            return names, picked
    return None, picked


def _link_names(obj):
    """The names of `obj`'s link properties that can hold sub-elements (kept per object: an
    object is asked after each of its computes)."""
    key = (obj.Document.Name, obj.Name)
    names = list(obj.PropertiesList)
    cached = _LINKS.get(key)
    if cached is not None and cached[0] == len(names):
        return cached[1]
    found = []
    for name in names:
        try:
            if "LinkSub" in obj.getTypeIdOfProperty(name):
                found.append(name)
        except Exception:
            continue
    _LINKS[key] = (len(names), found)
    return found


_LINKS = {}  # (document, object) -> (number of properties, [link property names])


def remember(obj):
    """Note what bounds every sketch area `obj` links to, as it stands now. For an object
    that was just computed without a problem. Returns True when the notes changed."""
    old = load(obj)
    data = notes_for(obj, old)
    if not data and not has_notes(obj):
        return False
    if data == old and PROP in obj.PropertiesList:
        return False
    touched = "Touched" in obj.State
    _save(obj, data)
    if not touched:
        try:
            obj.purgeTouched()  # a note only: nothing to build again
        except Exception:
            pass
    return True


# -- after a sketch was computed -------------------------------------------------------------------
def _write_link(obj, prop, pairs):
    kind = obj.getTypeIdOfProperty(prop)
    new = []
    for target, subs in pairs:
        kept = []
        for sub in subs:
            if sub not in kept:  # two areas that became one are linked once
                kept.append(sub)
        new.append((target, kept))
    before = None
    if prop == "Support" and obj.TypeId == "PartDesign::SubShapeBinder":
        try:
            before = [(o, tuple(subs)) for o, subs in obj.Support]
        except Exception:
            before = None
    if "List" in kind:
        setattr(obj, prop, new)
    else:
        setattr(obj, prop, (new[0][0], new[0][1]))
    if before is not None:
        from . import extrude

        extrude.keep_copy_in_place(obj, before)


def _write_metas(obj, sketch, mapping):
    """The steps' own notes list their profiles by name too: keep them in step."""
    for name in METAS:
        if name not in obj.PropertiesList:
            continue
        try:
            meta = json.loads(getattr(obj, name) or "{}")
        except Exception:
            continue
        profiles = meta.get("profiles")
        if not profiles:
            continue
        changed, seen, kept = False, set(), []
        for entry in profiles:
            try:
                target, sub = entry[0], entry[1]
            except Exception:
                kept.append(entry)
                continue
            news = [sub]
            if target == sketch.Name and sub in mapping and mapping[sub] != sub:
                new = mapping[sub]  # (a list: the pieces of an area split by a new curve)
                news, changed = (list(new) if isinstance(new, (list, tuple)) else [new]), True
            for sub in news:
                if (target, sub) in seen:
                    changed = True
                    continue
                seen.add((target, sub))
                kept.append([target, sub] + list(entry[2:]))
        if changed:
            meta["profiles"] = kept
            setattr(obj, name, json.dumps(meta, sort_keys=True))


def _users(sketch):
    """The objects that link to the sketch and have area notes."""
    found = []
    try:
        users = list(sketch.InList)
    except Exception:
        return found
    for obj in users:
        if has_notes(obj):
            found.append(obj)
    return found


def _still(name, signature_, current):
    """True when the area called `name` now is the remembered one beyond doubt (the same
    bounds, and no other area has them)."""
    here = current.get(name)
    wanted = core.bounds_key(signature_)
    if here is None or not wanted or core.bounds_key(here) != wanted:
        return False
    return not any(n != name and core.bounds_key(s) == wanted for n, s in current.items())


def follow(sketch):
    """The sketch was just computed: every step that uses its areas finds them again, under
    whatever numbers they have now. FreeCAD follows an area itself while its internal name
    for it holds; where it gave up (it then marks the link "?InternalFace7" and the step
    fails with "Sub shape not found") or the number now names another area, the link is
    written again from what bounds the area. Returns [(object, {old: new}, [lost])]."""
    report = []
    users = _users(sketch)
    if not users:
        return report
    current, faces = signatures(sketch)
    for obj in users:
        try:
            if back_to_whole(obj, sketch, current):
                report.append((obj, None, []))
                continue
        except Exception as exc:
            from . import warn

            warn("sketch areas of %s: %s whole again: %s" % (sketch.Label, obj.Label, exc))
        data = load(obj)
        dirty = False
        for prop, entries in list(data.items()):
            if prop not in obj.PropertiesList:
                continue
            pairs = _turned(_pairs(getattr(obj, prop)), entries)
            flat = _area_subs(pairs)
            if len(flat) != len(entries):
                continue  # the link changed without a note (never seen): left alone
            moved, lost, rewrite = {}, [], False
            split = {}  # (pair, sub) -> [the pieces an area was split into]
            old = json.loads(json.dumps(entries))
            places = [k for k, (_i, _j, target, _n, _m) in enumerate(flat) if target is sketch]
            names = picked = None
            if places and places == _of(sketch, entries):
                try:
                    names, picked = _plan(sketch, entries, places, current, faces)
                except Exception as exc:
                    from . import warn

                    warn("sketch areas of %s: the outline of %s: %s" % (sketch.Label, obj.Label, exc))
            if names:
                is_now = [flat[k][3] for k in places]
                if names != is_now or any(flat[k][4] for k in places):
                    for k in places:
                        split[flat[k][:2]] = names if k == places[0] else []
                        if entries[k][1] not in names or len(names) != len(places):
                            moved[entries[k][1]] = list(names)
                    rewrite = True
                dirty = dirty or rewrite or [entries[k][1] for k in places] != names
            for k, (i, j, target, name, missing) in enumerate(flat):
                entry = entries[k]
                if names or target is not sketch or entry[0] != sketch.Name:
                    continue
                signature_ = entry[2]
                if signature_ is None:
                    if not missing and name in current:
                        entry[1], entry[2] = name, current[name]
                        dirty = True
                    continue
                if not missing and _still(name, signature_, current):
                    found = [name]
                else:
                    found = _find(sketch, signature_, current, faces)
                if not found:
                    lost.append(entry[1])
                    continue
                if len(found) > 1:
                    # (a curve drawn across the area: the step keeps all of it, in pieces)
                    split[(i, j)] = found
                    moved[entry[1]] = list(found)
                    rewrite = dirty = True
                    continue
                new = found[0]
                if new != entry[1]:
                    moved[entry[1]] = new
                if new != name or missing:
                    pairs[i][1][j] = new
                    rewrite = True
                if entry[1] != new or entry[2] != current[new]:
                    entry[1], entry[2] = new, current[new]
                    dirty = True
            if split:
                for i, (target, subs) in enumerate(pairs):
                    spliced = []
                    for j, sub in enumerate(subs):
                        spliced.extend(split.get((i, j), [sub]))
                    pairs[i][1] = spliced
            if rewrite:
                _write_link(obj, prop, pairs)
                data[prop] = entries = notes_for(obj, {prop: entries}).get(prop, entries)
                dirty = True
            if picked and not lost and _of(sketch, entries):
                _note_outline(sketch, entries, old, picked)
                dirty = dirty or entries != old
            if moved:
                for target in [obj] + list(obj.InList):
                    try:
                        _write_metas(target, sketch, moved)
                    except Exception:
                        continue
            if moved or lost or rewrite:
                report.append((obj, moved, lost))
        if dirty:
            _save(obj, data)
    return report


# -- a step that took a whole sketch (step rules 5) -------------------------------------------------
WHOLE = "Fission180WholeAreas"


def _whole_sketches(obj):
    """{property: [sketch, ...]} of `obj`'s links that take a sketch whole (no sub-element)."""
    found = {}
    for prop in _link_names(obj):
        try:
            pairs = _pairs(getattr(obj, prop))
        except Exception:
            continue
        whole = [t for t, subs in pairs if is_sketch(t) and not [x for x in subs if x]]
        if whole:
            found[prop] = whole
    return found


def _holders(feature):
    """The step and its hidden profile helpers (binders): what may link a sketch whole."""
    found = [feature]
    try:
        for obj in feature.OutList:
            if obj.TypeId == "PartDesign::SubShapeBinder" and obj not in found:
                found.append(obj)
    except Exception:
        pass
    return found


def _curve_ids(sketch):
    return sorted(c.id for c in curves(sketch))


def _closed(sketch):
    """True when every profile curve of the sketch lies on a closed outline: the sketch is
    drawn complete, not half way through a change (a side deleted, a line not closed yet)."""
    try:
        shape = sketch.Shape
        wires = list(shape.Wires)
        if not wires or sum(len(w.Edges) for w in wires) != len(shape.Edges):
            return False
        return all(w.isClosed() for w in wires)
    except Exception:
        return False


def _whole_entry(sketch):
    """{"curves", "areas"}: the areas the whole sketch covers now (holes left out, as the
    Extrude dialog takes a selected sketch) and its curves; None when they cannot be told."""
    from . import extrude

    if extrude.is_text(sketch):
        return None
    areas = [sub for _o, sub in extrude.expand_whole([(sketch, "")]) if sub]
    known, _faces = signatures(sketch)
    notes = [known[name] for name in areas if name in known]
    if notes and len(notes) == len(areas):
        return {"curves": _curve_ids(sketch), "areas": notes}
    return None


def _set_whole(obj, data):
    _WHOLE_MEMORY.pop((obj.Document.Name, obj.Name), None)
    if WHOLE not in obj.PropertiesList:
        if not data:
            return
        obj.addProperty(
            "App::PropertyString", WHOLE, "Fission180",
            "The sketch areas a whole-sketch profile covers (step rules 5)", 0,
        )  # fmt: skip
        obj.setEditorMode(WHOLE, 2)
    text = json.dumps(data, sort_keys=True) if data else ""
    if getattr(obj, WHOLE) != text:
        setattr(obj, WHOLE, text)


def note_whole(feature):
    """Note, on whatever links a sketch whole for `feature` (the step, its helper binder),
    the areas that whole sketch covers now (holes left out, as the Extrude dialog takes a
    selected sketch) and the sketch's curves: once the curves change, keep_whole() makes it
    take those areas. Returns how many sketches were noted."""
    count = 0
    for obj in _holders(feature):
        data = {}
        for sketches in _whole_sketches(obj).values():
            for sketch in sketches:
                if sketch.Name in data:
                    continue
                entry = _whole_entry(sketch)
                if entry:
                    data[sketch.Name] = entry
        if data:
            _set_whole(obj, data)
            count += len(data)
    return count


def forget_whole(feature):
    """The step's profiles were picked again (in its dialog): what it took as a whole
    sketch no longer says what it is made from."""
    for obj in _holders(feature):
        try:
            _WHOLE_MEMORY.pop((obj.Document.Name, obj.Name), None)
            if WHOLE in obj.PropertiesList and getattr(obj, WHOLE):
                setattr(obj, WHOLE, "")
        except Exception:
            continue


def picked_again(feature, before, after):
    """`feature` was built again from its dialog: when its profiles (its notes' [[object name,
    sub], ...]) are others than before, the whole-sketch note goes (forget_whole)."""
    try:
        if [list(p) for p in before or []] != [list(p) for p in after or []]:
            forget_whole(feature)
    except Exception:
        pass


_WHOLE_MEMORY = {}  # (document, step) -> whole-sketch notes of a design opened without them


def _whole_notes(obj):
    try:
        if WHOLE not in obj.PropertiesList:
            kept = _WHOLE_MEMORY.get((obj.Document.Name, obj.Name))
            return json.loads(json.dumps(kept)) if kept else {}
        text = getattr(obj, WHOLE, "")
        return json.loads(text) if text else {}
    except Exception:
        return {}


def keep_whole(sketch):
    """The sketch was just computed: a step that takes it whole and noted its areas
    (note_whole) takes those areas instead, once the sketch's curves are no longer the ones
    noted (a line or a projected edge added, a curve deleted): the extrude stays as it was
    (Fusion keeps the profiles picked; FreeCAD's whole-sketch Pad broke on an open curve,
    "Wire is not closed", and took a new circle in too). The areas are found by the curves
    around them only. When they are not (the sketch emptied and drawn again, an outline
    drawn anew), the step stays whole, and once the sketch is complete again (no open
    curve) it takes the sketch as it is drawn now: an AI's Intersect extrude of a plan
    sketch drawn again took the new outline as "Sketch40.InternalFace1" (2026-12-21).
    Returns [(object, [areas] or None when it takes the sketch whole as drawn now)]."""
    report = []
    from . import sketch_profile_keep

    try:
        users = [o for o in sketch.InList if _whole_notes(o)]
    except Exception:
        return report
    if not users:
        return report
    now = _curve_ids(sketch)
    for obj in users:
        data = _whole_notes(obj)
        note = data.get(sketch.Name)
        if not note or "taken" in note or note.get("curves") == now:
            continue
        if sketch_profile_keep.takes_whole(obj):  # (it cannot be linked to areas)
            continue
        current, faces = signatures(sketch)
        areas = note.get("areas") or []
        found, lost = [], not areas or core.redrawn(areas, now)
        if not lost:
            for signature_ in areas:
                names = _find(sketch, signature_, current, faces, by_point=False)
                if not names:
                    lost = True
                    break
                found += [n for n in names if n not in found]
        if lost or not found:
            # (a curve around it deleted: left whole, as before; drawn again: whole, the
            # areas as drawn now noted)
            if current and _closed(sketch) and _whole_sketches(obj):
                entry = _whole_entry(sketch)
                if entry:
                    data[sketch.Name] = entry
                    _set_whole(obj, data)
                    report.append((obj, None))
            continue
        for prop, sketches in _whole_sketches(obj).items():
            if sketch not in sketches:
                continue
            pairs = _pairs(getattr(obj, prop))
            for pair in pairs:
                if pair[0] is sketch and not [x for x in pair[1] if x]:
                    pair[1] = list(found)
            _write_link(obj, prop, pairs)
        for target in [obj] + list(obj.InList):
            try:
                _write_metas(target, sketch, {"": list(found)})
            except Exception:
                continue
        # (kept, marked taken: should the areas be lost to a sketch drawn again later, the
        # step takes the whole sketch again, back_to_whole)
        data[sketch.Name] = dict(note, taken=True)
        _set_whole(obj, data)
        report.append((obj, found))
    return report


def _metas_whole(obj, sketch, subs=()):
    """The step's own notes of its profiles: this sketch's areas back to the whole sketch
    (or to `subs`, the areas it covers now)."""
    for name in METAS:
        if name not in obj.PropertiesList:
            continue
        try:
            meta = json.loads(getattr(obj, name) or "{}")
        except Exception:
            continue
        profiles = meta.get("profiles")
        if not profiles:
            continue
        kept, put = [], False
        for entry in profiles:
            try:
                target = entry[0]
            except Exception:
                kept.append(entry)
                continue
            if target != sketch.Name:
                kept.append(entry)
            elif not put:
                kept += [[target, sub] + list(entry[2:]) for sub in (list(subs) or [""])]
                put = True
        if kept != profiles:
            meta["profiles"] = kept
            setattr(obj, name, json.dumps(meta, sort_keys=True))


def back_to_whole(obj, sketch, current):
    """`obj` took the whole sketch, then its areas (keep_whole). When those areas are not
    to be found any more because the sketch was drawn again (not one curve around them is
    left), or they are lost while the sketch is complete (no open curve), it takes the
    whole sketch again, as it was made: an extrude of a whole sketch keeps using the whole
    sketch after any edit (2026-12-21: cuts of an edited sketch failed with "a sketch
    profile it was made from is gone"). Returns True when the link was written."""
    data = _whole_notes(obj)
    note = data.get(sketch.Name)
    if not note or "taken" not in note:
        return False
    notes = load(obj)
    links = area_links(obj)
    entries, still = [], True
    for prop, pairs in links.items():
        flat = _area_subs(pairs)
        noted = notes.get(prop) or []
        if len(flat) != len(noted):
            continue
        for (_i, _j, target, name, missing), entry in zip(flat, noted):
            if target is sketch and entry and entry[0] == sketch.Name and entry[2]:
                entries.append(entry[2])
                still = still and not missing and _still(name, entry[2], current)
    if not entries or still:
        return False  # (nothing of its areas changed: the usual case, said at once)
    if not core.redrawn(entries, _curve_ids(sketch)):
        if not (current and _closed(sketch)):
            return False  # half way through a change: the areas may come back
        _cur, faces = signatures(sketch)
        if all(_find(sketch, sig, current, faces) for sig in entries):
            return False  # (follow finds them)
    if not current:
        return False  # (an empty sketch: nothing to take yet)
    # the whole sketch; with an open curve in it (the line that made it take its areas),
    # the areas the whole sketch covers now, as keep_whole takes them
    entry = _whole_entry(sketch)
    subs = []
    if entry and not _closed(sketch):
        from . import extrude

        subs = [sub for _o, sub in extrude.expand_whole([(sketch, "")]) if sub]
    for prop, pairs in links.items():
        changed = False
        for pair in pairs:
            if pair[0] is sketch and [x for x in pair[1] if x]:
                pair[1] = list(subs)
                changed = True
        if changed:
            _write_link(obj, prop, pairs)
    for target in [obj] + list(obj.InList):
        try:
            _metas_whole(target, sketch, subs)
        except Exception:
            continue
    _save(obj, notes_for(obj))
    if entry:
        data[sketch.Name] = dict(entry, taken=True) if subs else entry
    else:
        data[sketch.Name] = {k: v for k, v in note.items() if k != "taken"}
    _set_whole(obj, data)
    return True


def _outlined(obj):
    """Notes of an older version say nothing of the outline that areas which touch make together (_note_outline): it is
    kept in memory, as long as the notes are the ones read and the areas are where they say."""
    text = getattr(obj, PROP, "")
    notes = json.loads(text) if text else {}
    for entries in notes.values():
        names = [entry[0] for entry in entries]
        if len(names) == len(set(names)) or any(len(entry) > 3 for entry in entries):
            return  # (one area of a sketch, or an outline is there)
    now = notes_for(obj, notes)
    same = {p: [e[:2] + [(e[2] or {}).get("bounds")] for e in found] for p, found in notes.items()}
    if same == {p: [e[:2] + [(e[2] or {}).get("bounds")] for e in found] for p, found in now.items()} and now != notes:
        _OUTLINED[(obj.Document.Name, obj.Name)] = (text, json.dumps(now))


def adopt(doc):
    """A design opened: the objects that link to sketch areas and have no notes yet get
    them (the areas are as they were saved, so the numbers are still right). Kept in
    memory, so opening a design does not change it; they are written into the object with
    its next compute."""
    count = 0
    try:
        sketches = [o for o in doc.Objects if is_sketch(o)]
    except Exception:
        return 0
    seen = set()
    for sketch in sketches:
        try:
            users = list(sketch.InList)
        except Exception:
            continue
        for obj in users:
            try:
                if obj.Name in seen:
                    continue
                seen.add(obj.Name)
                if not area_links(obj):
                    continue
                if PROP in obj.PropertiesList:
                    _outlined(obj)
                    continue
                data = notes_for(obj)
                if data:
                    _MEMORY[(doc.Name, obj.Name)] = data
                    count += 1
            except Exception:
                continue
    from . import sketch_profile_keep

    for name, data in sketch_profile_keep.adopt(doc).items():
        _WHOLE_MEMORY[(doc.Name, name)] = data
        count += 1
    return count


def _misses(obj, sketch=None):
    """True when a link of `obj` to areas (of `sketch`) is one FreeCAD lost ("?InternalFace1")."""
    for pairs in area_links(obj).values():
        for _i, _j, target, _name, missing in _area_subs(pairs):
            if missing and (sketch is None or target is sketch):
                return True
    return False


def heal(doc, among=None, opened=False):
    """A design opened: links to sketch areas that FreeCAD lost while it read the file are
    written again. FreeCAD saves its internal name of an area with the link; after an edit of the
    sketch that name can be one it does not make again from the file. The part looked right, the
    step was marked "Lost a reference to InternalFace1", and the first change of it failed with
    "Sub shape not found" (a crank arm made longer, saved and opened, 2026-12-22). The areas are
    as they were saved: found by what bounds them (follow). The design stays unchanged: nothing
    to compute, nothing to save (unless something changed it already). Returns the labels of the
    steps put right. FreeCAD marks the links only after it said that the design is open: this
    runs a moment after that (doc_opened calls twice), and without a window at the first
    changes; opened: called by who just opened it there (the AI's open_design). among: only these objects
    are looked at (copies: FreeCAD reads them in as it reads a file)."""
    healed = []
    try:
        if getattr(doc, "Restoring", False):
            return healed
        sketches = [o for o in (doc.Objects if among is None else among) if is_sketch(o)]
    except Exception:
        return healed
    # (the marking itself counts as a change for FreeCAD: an untouched design has no undo steps)
    fresh = (App.GuiUp or opened) and doc.UndoCount == 0
    for sketch in sketches:
        try:
            lost = [o for o in _users(sketch) if _misses(o, sketch)]
            if not lost:
                continue
            follow(sketch)
            for obj in lost:
                if not _misses(obj):
                    # (a change made meanwhile must still be computed, and so must a step that failed for it)
                    if fresh and "Invalid" not in obj.State:
                        obj.purgeTouched()
                    healed.append(obj.Label)
        except Exception as exc:
            from . import warn

            warn("sketch areas of %s after opening: %s" % (sketch.Label, exc))
    if healed:
        from . import log

        if fresh:
            _saved(doc)
        log("sketch areas found again after opening: %s" % ", ".join(healed))
    return healed


def _saved(doc):
    """The design has nothing to save (its tab shows no star). Not one brought back from a recovery copy: its work is
    in no file until the next save, and closing it unmarked would lose it, copy and all, without a question."""
    try:
        import FreeCADGui as Gui

        versions = sys.modules.get(__package__ + ".versions_ui")
        if versions is not None and doc.Name in versions._recovered:
            return
        Gui.getDocument(doc.Name).Modified = False
    except Exception:
        pass


_ADOPTED = set()  # names of the documents whose steps were given their notes
_LOOKS = {}  # how often a design's links were looked at (heal) before a change, or in the window a recompute
LOOKS = 10


def forget(doc_name):
    _ADOPTED.discard(doc_name)
    _LOOKS.pop(doc_name, None)
    for key in [k for k in _MEMORY if k[0] == doc_name]:
        _MEMORY.pop(key, None)
    for key in [k for k in _OUTLINED if k[0] == doc_name]:
        _OUTLINED.pop(key, None)
    for key in [k for k in _CACHE if k[0] == doc_name]:
        _CACHE.pop(key, None)
    for key in [k for k in _BEFORE if k[0] == doc_name]:
        _BEFORE.pop(key, None)
    for key in [k for k in _LINKS if k[0] == doc_name]:
        _LINKS.pop(key, None)
    for key in [k for k in _WHOLE_MEMORY if k[0] == doc_name]:
        _WHOLE_MEMORY.pop(key, None)
    from . import sketch_profile_keep

    sketch_profile_keep.forget(doc_name)


class Follower:
    """Document observer. Right after FreeCAD computed a sketch (sketch_area_fill has
    completed its areas by then: it is called first here), the steps follow their areas;
    after a step was computed without a problem, what bounds its areas is noted; an opened
    design is adopted."""

    quietWhileRestoring = True  # (core patch 88: FreeCAD does not even call it for each value read from a file)

    def __init__(self):
        self.busy = False
        self.as_saved = set()  # names of designs just opened whose links are put right now

    def slotRecomputedObject(self, obj):
        if self.busy:
            return
        self.busy = True
        try:
            if is_sketch(obj):
                self._sketch_computed(obj)
            else:
                self._step_computed(obj)
        except Exception as exc:
            from . import warn

            warn("sketch areas of %s: %s" % (getattr(obj, "Label", "?"), exc))
        finally:
            self.busy = False

    def _sketch_computed(self, sketch):
        from . import log, sketch_area_fill, sketch_profile_keep

        # sketch_area_fill's own observer, connected before this one (its install() installs
        # this), has completed the areas already: a second complete() only searched every
        # area of the sketch again (a generalFuse of all its curves) to add nothing
        if sketch_area_fill._filler["observer"] is None:
            try:
                sketch_area_fill.complete(sketch)
            except Exception:
                pass
        imported = None
        if "Fission180PartdownSketch" in sketch.PropertiesList:
            from .partdown import follow as partdown

            try:
                meant, imported = partdown.takes_all(sketch), partdown
            except Exception as exc:  # (a note that cannot be read: its areas are followed as in any other sketch)
                from . import warn

                warn("%s does not follow the parameters: %s" % (sketch.Label, exc))
        carriers = sketch_profile_keep.sketch_computed(sketch)
        for user, areas in keep_whole(sketch):
            if areas is None:
                log("%s was drawn again: %s takes it whole, as drawn now" % (sketch.Label, user.Label))
                continue
            log(
                "%s has other curves now: %s keeps the areas it was made from (%s)"
                % (sketch.Label, user.Label, ", ".join(areas))
            )
        for user, moved, lost in follow(sketch):
            if moved is None:
                log(
                    "%s was drawn again: %s takes the whole sketch again, as it was made"
                    % (sketch.Label, user.Label)
                )
            elif moved:
                log(
                    "sketch areas of %s renumbered: %s follows (%s)"
                    % (
                        sketch.Label,
                        user.Label,
                        ", ".join(
                            "%s -> %s" % (old, "+".join(new) if isinstance(new, list) else new)
                            for old, new in sorted(moved.items())
                        ),
                    )
                )
            elif not lost:
                log("sketch areas of %s: %s found its areas again" % (sketch.Label, user.Label))
            if lost:
                log(
                    "sketch areas of %s: %s no longer finds %s (the curves around it changed)"
                    % (sketch.Label, user.Label, ", ".join(lost))
                )
        if imported is not None:
            imported.take_areas(sketch, meant)
        sketch_profile_keep.compute(carriers)

    def _step_computed(self, obj):
        from . import sketch_profile_keep

        sketch_profile_keep.step_computed(obj)
        state = obj.State
        if "Invalid" in state or "Error" in state:
            return  # its links may name areas that are not the ones meant
        links = area_links(obj)
        if not links and not has_notes(obj):
            return
        for pairs in links.values():
            if any(missing for _i, _j, _sk, _name, missing in _area_subs(pairs)):
                return
        remember(obj)

    # A design opened: its steps are given their notes before anything in it changes
    # (FreeCAD 1.1 tells Python observers of no "document restored", so: before the first
    # change of an object, or the first recompute, whichever comes first).
    def slotBeforeChangeObject(self, obj, prop):
        try:
            doc = obj.Document
            name = doc.Name
        except Exception:
            return
        if name not in _ADOPTED:
            self._adopt(doc, name)
        elif not App.GuiUp and _LOOKS.get(name, 0) < LOOKS:
            # (without a window no timer runs after the opening, see heal; FreeCAD itself changes
            # a few properties before it marks the links, so the first look can be too early)
            looks = _LOOKS.get(name, 0)
            _LOOKS[name] = LOOKS  # (heal's own changes come through here too)
            if not heal(doc):
                _LOOKS[name] = looks + 1
        if prop == "Shape" and is_sketch(obj):
            from . import sketch_profile_keep

            sketch_profile_keep.shape_changes(obj)

    def slotBeforeRecomputeDocument(self, doc):
        try:
            name = doc.Name
        except Exception:
            return
        if name not in _ADOPTED:
            self._adopt(doc, name)
        if App.GuiUp and _LOOKS.get(name, 0) < LOOKS and not getattr(doc, "Restoring", False):
            # (linked copies compute the design right after it opened, before the timer that calls heal: the steps
            # with a lost link failed, and stayed red. 2026-12-29)
            _LOOKS[name] = _LOOKS.get(name, 0) + 1
            if heal(doc) and doc.UndoCount == 0:
                self.as_saved.add(name)

    def slotRecomputedDocument(self, doc):
        try:
            if doc.Name in self.as_saved:  # (that recompute put links right that were lost while opening: no change)
                self.as_saved.discard(doc.Name)
                if doc.UndoCount == 0:
                    _saved(doc)
        except Exception:
            pass  # never out of FreeCAD's callback

    def _adopt(self, doc, name):
        try:
            if getattr(doc, "Restoring", False):
                return  # still being read: its sketches have no areas yet
            _ADOPTED.add(name)
            adopt(doc)
        except Exception as exc:
            from . import warn

            warn("sketch areas: %s" % exc)

    def slotDeletedDocument(self, doc):
        try:
            forget(doc.Name)
        except Exception:
            pass


_follower = {"observer": None}


def install():
    """Watch every document (once). Called with sketch_area_fill.install()."""
    if _follower["observer"] is None:
        _follower["observer"] = Follower()
        App.addDocumentObserver(_follower["observer"])
        if App.GuiUp:  # (its timer needs a window's event loop: FreeCAD crashed as it ended)
            from . import doc_opened

            doc_opened.on_opened(heal)
            doc_opened.on_copied(heal)
