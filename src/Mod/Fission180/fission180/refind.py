# SPDX-License-Identifier: LGPL-2.1-or-later
"""A face, edge or corner of the part found again after FreeCAD lost its name: one rule for
every step that picks them (picks.py's watcher: fillets, chamfers, shells, drafts, sketches on
a face and their projected curves, holes...; curves.refind: Sweep, Loft, Press Pull, Move /
Replace / Split Face, constructions; joints.py's references).

FreeCAD 1.1 names what a step picked ("Edge4", "Face6") and follows the names through the
part's history, but after some edits of an earlier step it marks one lost ("?Edge4",
"missing element reference"): a sketch made wider renames the box's upright edges, a pad made
taller all of them. Fusion keeps the step on its element. So does Fission 180: where every
picked element was is remembered after each good compute (describe(): what it is and where,
saved with the step), and when its name is lost the element of the new shape that is the same
one is looked for (find_again()) - and taken only when there is no doubt:

  * alike: the same kind of face or edge (plane, cylinder, line, circle...), facing or running
    about the same way (30 degrees: a taper added under it tilts it), about the same size and
    radius, and for an edge the same kind of faces on both sides of it (a box's upright edges
    are told apart by the walls they join);
  * the alike element in the same place and of the same size is it;
  * the only alike flat face in the same plane, or straight edge on the same line, is it when it was
    the only one there before (a rim whose corner is no longer rounded is longer);
  * the alike elements that were lost all moved the same way to as many new ones: it is the one
    it moved to;
  * otherwise the alike elements are counted: the ones still where an alike element was
    before are other elements (kept), the rest of the old ones are lost. Only when as many
    alike elements are new as were lost is the nearest one taken (relative to the part's
    bounding box, so a corner of a box made bigger is still its corner), and only when it is
    clearly the nearest (half the distance of the next) both ways round, and no farther than a
    quarter of the part's size. A hole taken away under a fillet on its edge leaves the fillet
    red (Fusion says the edge is gone): the other hole is still where it was, so it is not
    the fillet's edge, although it is the nearest one like it (picks.py chose it until
    2026-12-18).

Before all that, an element whose faces came from a sketch's curves is known by them
(lineage.py): the edge between the sides two curves of the sketch made is that edge, wherever it
is and however big (a leg three times as thick, a shaft three times as wide). One that was cut in
pieces is all of them (pieces(): Autodesk's Design.findEntityByToken says so of a split face,
the nearest first).

What is not found for sure stays lost, and the step says so in the timeline ("pick it
again"), as before. describe() / find_again() work on records (JSON-able dicts) so the
memory survives saving and reopening; records made before 2026-12-18 (no count of the
alike elements) are read as "the only one like it, or clearly the nearest".
"""

import itertools
import math
import re

from . import log, shape_read

TOL = 1e-7
SAME_WAY = math.cos(math.radians(30.0))
FAR = 0.25  # (of the part's size, relative to its box) farther is no longer the same element
MARGIN = 2.0  # the nearest must be this much nearer than the next
RADIUS = 2.0  # a radius up to this many times smaller or bigger
SIZE = 5.0  # an area or a length up to this many times smaller or bigger
FAR_AWAY = 1e100  # (no part is there)
OTHERS = 400  # alike elements remembered with an element at most (beyond: counted only)
COPIES = 24  # places of others with the same origins remembered at most (its mirror image)
VERSION = 3  # (3: the origins of 2026-12-23, lineage.py; those of an older record are not used)
# no-tr: begin (why an element was taken: logged and compared, never shown)
TOGETHER = "moved with the others like it"
MADE = "made by the same sketch curves"
TURNED = "the same circle's arc, turned about its axis"
SAME = "in the same place"  # (Found.why: the alike element at the same place, of the same size)
STAYED = "in the same place, of another size"
ANEW = "its curve was drawn anew, and its number is the same"
# no-tr: end
SURE = (SAME, STAYED, MADE)  # (nothing had to be guessed: also during a timeline operation)

LINE_TYPES = ("Part::GeomLine", "Part::GeomLineSegment")
SPLINE_TYPES = ("Part::GeomBSplineCurve", "Part::GeomBezierCurve")
PLANE = "Part::GeomPlane"
AXIAL = ("Part::GeomCylinder", "Part::GeomCone")


# -- what an element is --------------------------------------------------------------------------
def _vec(v):
    return [float(v.x), float(v.y), float(v.z)]


def _flat(face):
    try:
        return face.findPlane() is not None
    except Exception:
        return False


def kind_of(name):
    """ "Face" / "Edge" / "Vertex" of an element name ("?Face6", "Edge4"), or ""."""
    plain = (name or "").split(".")[-1].lstrip("?")
    for kind in ("Face", "Edge", "Vertex"):
        if plain.startswith(kind) and plain[len(kind) :].isdigit():
            return kind
    return ""


def _straight(curve):
    """True for a spline that is a straight line (all its poles on one)."""
    try:
        poles = curve.getPoles()
        chord = poles[-1] - poles[0]
        if chord.Length <= TOL:
            return False
        off = max(((p - poles[0]).cross(chord).Length for p in poles[1:-1]), default=0.0)
        return off <= 1e-6 * chord.Length
    except Exception:
        return False


def _shape_part(element, kind):
    """{t, d, r}: the element's type, the way it faces or runs, its radius (no integrals)."""
    rec = {"k": kind}
    if kind == "Vertex":
        return rec
    try:
        if kind == "Edge":
            curve = shape_read.of("Curve", "Edge")(element)
            rec["t"] = curve.TypeId
            if curve.TypeId in SPLINE_TYPES and _straight(curve):
                rec["t"] = LINE_TYPES[0]  # a tapered extrude's corners are B-splines
            if rec["t"] in LINE_TYPES:
                ends = shape_read.of("Vertexes")(element)
                point = shape_read.of("Point", "Vertex")
                d = point(ends[-1]) - point(ends[0])
                if d.Length > TOL:
                    d.normalize()
                    rec["d"] = _vec(d)
            elif hasattr(curve, "Axis") and hasattr(curve, "Radius"):
                rec["d"] = _vec(curve.Axis)
                rec["r"] = float(curve.Radius)
            return rec
        surface = shape_read.of("Surface", "Face")(element)
        rec["t"] = surface.TypeId
        if rec["t"] != PLANE and _flat(element):
            rec["t"] = PLANE  # a tapered extrude's flat sides are B-splines
        if rec["t"] == PLANE:
            u0, u1, v0, v1 = element.ParameterRange
            n = element.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
            if n.Length > TOL:
                n.normalize()
                rec["d"] = _vec(n)
        elif rec["t"] in AXIAL:
            rec["d"] = _vec(surface.Axis)
            if hasattr(surface, "Radius"):
                rec["r"] = float(surface.Radius)
        elif hasattr(surface, "Radius"):  # a sphere
            rec["r"] = float(surface.Radius)
    except Exception:
        pass
    return rec


def _place_part(element, kind):
    """{c, s}: where the element is (its centre) and its size (area, length); {} for one that is
    nowhere (a face without an area: its centre is no number, and no later step was looked at)."""
    try:
        if kind == "Vertex":
            place = {"c": _vec(element.Point)}
        elif kind == "Edge":
            mid = 0.5 * (element.FirstParameter + element.LastParameter)
            place = {"c": _vec(element.valueAt(mid)), "s": float(element.Length)}
        else:
            place = {"c": _vec(element.CenterOfMass), "s": float(element.Area)}
        return place if all(math.isfinite(x) for x in place["c"]) else {}
    except Exception:
        return {}


def _box(shape):
    try:
        b = shape.BoundBox
        box = [b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax]
        # (an empty part's box is -1.8e308 wide: nothing could be compared by it)
        return box if all(-FAR_AWAY < v < FAR_AWAY for v in box) else None
    except Exception:
        return None


class Pool:
    """One shape's elements, described once for any number of elements remembered or looked
    for on it: their type and way, place and size, and an edge's faces on both sides. Kept
    for a few shapes (pool_of) so that the steps built on one part share it in a recompute (a
    fillet of a hundred edges described them once, not a hundred times)."""

    def __init__(self, shape, owner=None):
        self.shape = shape
        self.owner = owner  # the object whose shape it is (its elements' history: lineage.py)
        self._origins = {}  # face index -> lineage.origin
        self._by_origins = {}  # (kind, type) -> {origins: [index]}: made_by()'s
        self._sketches = None
        self._box = None
        self._items = {}
        self._shape_recs = {}
        self._place_recs = {}
        self._edge_faces = None
        self._corner_faces = None
        self._neighbours = {}
        self._spots = {}  # (kind, scale) -> {cell: [index]}: spot()'s
        self._alike = {}  # what an element is like (no size) -> the indices of that kind alike

    def box(self):
        if self._box is None:
            self._box = _box(self.shape)
        return self._box

    def items(self, kind):
        if kind not in self._items:
            try:
                found = {"Face": self.shape.Faces, "Edge": self.shape.Edges}.get(kind)
                if found is None:
                    found = self.shape.Vertexes if kind == "Vertex" else []
            except Exception:
                found = []
            self._items[kind] = list(found)
        return self._items[kind]

    def count(self, kind):
        return len(self.items(kind))

    def element(self, kind, index):
        items = self.items(kind)
        return items[index - 1] if 1 <= index <= len(items) else None

    def shape_rec(self, kind, index):
        key = (kind, index)
        if key not in self._shape_recs:
            element = self.element(kind, index)
            self._shape_recs[key] = _shape_part(element, kind) if element is not None else {}
        return self._shape_recs[key]

    def place_rec(self, kind, index):
        key = (kind, index)
        if key not in self._place_recs:
            element = self.element(kind, index)
            self._place_recs[key] = _place_part(element, kind) if element is not None else {}
        return self._place_recs[key]

    def origin(self, index):
        """What face `index` was made by (lineage.origin), "" when that cannot be told."""
        if self.owner is None:
            return ""
        if index not in self._origins:
            from . import lineage

            try:
                if self._sketches is None:
                    self._sketches = lineage.sketches_of(self.owner.Document)
                found = lineage.origin(self.owner, "Face%d" % index, self._sketches)
            except Exception:
                found = ""
            self._origins[index] = found
        return self._origins[index]

    def beside(self, index):
        """The indices of the faces on both sides of edge `index`."""
        edge = self.element("Edge", index)
        return self._faces_of_edges().get(edge.hashCode(), []) if edge is not None else []

    def _faces_of_edges(self):
        """{hash of an edge: the indices of its faces}"""
        if self._edge_faces is None:
            for _one in self._reading_faces_of_edges():
                pass
        return self._edge_faces

    def _reading_faces_of_edges(self):
        faces = {}
        edges, code = shape_read.of("Edges"), shape_read.of("hashCode")
        for f, face in enumerate(self.items("Face"), start=1):
            for edge in edges(face):
                faces.setdefault(code(edge), []).append(f)
            yield
        self._edge_faces = faces

    def around(self, index):
        """The indices of the faces that meet in corner `index`."""
        if self._corner_faces is None:
            self._corner_faces = {}
            for f, face in enumerate(self.items("Face"), start=1):
                for corner in face.Vertexes:
                    self._corner_faces.setdefault(corner.hashCode(), set()).add(f)
        corner = self.element("Vertex", index)
        return self._corner_faces.get(corner.hashCode(), ()) if corner is not None else ()

    def origins(self, kind, index):
        """The sorted origins an element is known by (a face: its own; an edge: those of the
        faces on both sides; a corner: those of the faces that meet there; "" for one that has
        none); [] when it cannot be told by them."""
        if self.owner is None:
            return []
        if kind == "Vertex":
            faces = self.around(index)
        else:
            faces = [index] if kind == "Face" else self.beside(index)
        if (kind == "Edge" and len(faces) != 2) or (kind == "Vertex" and len(faces) < 2):
            return []
        found = sorted(self.origin(f) for f in faces)
        return found if any(found) else []

    def reading(self, kind, rec):
        """What made_by looks through for `rec`, found out one element at a time (a generator): the elements of its
        kind and type by their origins."""
        from . import lineage

        if self.owner is None or not origins_of(rec) or (kind, rec.get("t")) in self._by_origins:
            return
        if kind == "Edge" and self._edge_faces is None:
            yield from self._reading_faces_of_edges()
        index = {}
        for i in range(1, self.count(kind) + 1):
            yield
            if self.shape_rec(kind, i).get("t") != rec.get("t"):
                continue
            made = self.origins(kind, i)
            for way in lineage.ways(made) if made else ():
                index.setdefault(way, []).append(i)
                bare = lineage.without_side(way)
                index.setdefault(("either side",) + bare, []).append(i)  # no-tr
        self._by_origins[(kind, rec.get("t"))] = index  # (once for the shape: a hundred rims each looked through all)

    def made_by(self, kind, rec):
        """The indices of the elements with `rec`'s origins (of its kind of curve or surface;
        beside a face without an origin: with the same kind of face there)."""
        from . import lineage

        wanted = origins_of(rec)
        if not wanted or self.owner is None:
            return []
        for _one in self.reading(kind, rec):
            pass
        index = self._by_origins[(kind, rec.get("t"))]

        def hits(ways):
            return [
                i
                for i in sorted({i for way in ways for i in index.get(way, ())})
                if self.shape_rec(kind, i).get("t") == rec.get("t")
                and self._on_its_side(kind, i, rec)
                and ("" not in wanted or _neighbours_alike(rec.get("n"), self.neighbours(kind, i)))
            ]

        ways = lineage.ways(wanted)
        found = hits(ways)
        if not found and "" not in wanted:
            # a Shell turned from Inside to Outside: what was the outside of the wall is its inside
            # now, and the other side of it faces the way the outside did
            found = hits([("either side",) + lineage.without_side(way) for way in ways])  # no-tr
        if len(found) > 1:  # (two edges between the same two faces: the one facing as it did)
            close = [
                i
                for i in found
                if _shape_alike(dict(rec, r=0.0), self.shape_rec(kind, i))
                and (kind != "Edge" or _neighbours_alike(rec.get("n"), self.neighbours(kind, i)))
            ]
            found = close or found
        return found

    def sure_ends(self, rec):
        """True when the extrude whose start or end `rec` was goes to one side, then and now. (To two sides,
        or changed from one way to the other: which end FreeCAD calls which cannot be told that surely.)
        """
        return bool(
            self.owner is not None and rec.get("way") and self.extruded_way(origins_of(rec))
        )

    def _end_turned(self, kind, index, rec):
        """True for the start or the end of an extrude, or an edge of it, that faces the other way because the
        extrude was turned round: it is that end still. (A rack's top turned round: the round on its edge
        went to the bottom's, which faced up now, and stayed there when it was turned back.)"""
        from . import lineage

        def opposite(a, b):
            return bool(a and b) and _dot(a, b) < -SAME_WAY

        if not self.sure_ends(rec) or self.extruded_way(origins_of(rec)) == rec["way"]:
            return False
        # (either may be one with a flush face now, and was not, or the other way round)
        if not set(lineage.ways(self.origins(kind, index))) & set(lineage.ways(origins_of(rec))):
            return False
        if kind == "Face":
            here = self.shape_rec(kind, index)
            return here.get("t") == rec.get("t") == PLANE and opposite(here.get("d"), rec.get("d"))
        faces, was = self.beside(index), rec.get("n") or []
        ends = [f for f in faces if lineage.an_end(self.origin(f))]
        if kind != "Edge" or len(faces) != 2 or len(was) != 2 or len(ends) != 1:
            return False
        end = self.shape_rec("Face", ends[0])
        side = self.shape_rec("Face", next(f for f in faces if f != ends[0]))
        for one, other in (was, was[::-1]):
            if one[0] == end.get("t") == PLANE and opposite(one[1], end.get("d")):
                flat = side.get("t") == PLANE
                if other[0] == side.get("t") and (
                    not flat or _same_way(other[1], side.get("d"), True)
                ):
                    return True
        return False

    def _on_its_side(self, kind, index, rec):
        """False for the wall of a pocket where the wall of a boss was: the same sketch curve
        made it, but it faces the other way (an Extrude changed from Join to Cut)."""

        def turned(a, b):
            flat = a[0] == b[0] == PLANE and a[1] and b[1]
            return a[0] != b[0] or (flat and _dot(a[1], b[1]) < 1e-6)

        if self._end_turned(kind, index, rec):
            return True
        if kind == "Face":
            here = self.shape_rec(kind, index)
            return not turned([rec.get("t"), rec.get("d")], [here.get("t"), here.get("d")])
        was, now = rec.get("n") or [], self.neighbours(kind, index) or []
        if len(was) != 2 or len(now) != 2:
            return True
        for one, other in (now, now[::-1]):
            first, second = not turned(was[0], one), not turned(was[1], other)
            if first and second:
                return True
            # (a side of the outline swapped for an arc: a wall is round now, and the corners are the corners
            # they were; the wall that stayed tells. One to one: a duct's slope is a flat face at one width
            # and a spline at another, and was taken for the top beside it, which faces up as well: the
            # bevel of its rim went to the inside of its wall without a word, 2026-12-24)
            if (first and was[1][0] != other[0]) or (second and was[0][0] != one[0]):
                return True
        return all(a[0] != b[0] for a in was for b in now)  # (or both that meet)

    def extruded_way(self, origins):
        """1 or -1, the way it goes, when a start or an end is among the origins and its extrude goes to one
        side; else 0."""
        from . import lineage

        doc = self.owner.Document
        ways = {lineage.extruded_way(doc, made) for made in origins if lineage.an_end(made)}
        return ways.pop() if len(ways) == 1 else 0

    def newest_curves(self, origins):
        """{sketch: the number of its newest curve} for the sketches some origins speak of."""
        from . import lineage

        return {
            name: lineage.newest_curve(self.owner.Document, name)
            for name in {lineage.sketch(one) for made in origins for one in lineage.either(made)}
        }

    def pieces_now(self, kind, index, rec):
        """(how many pieces the element of `rec` (element `index`) is in: 1 for a whole one, where the
        others with its origins lie: its mirror image, the hole a copy was made of)"""
        made = self.made_by(kind, rec)
        mine = _pieces_of(self, kind, index, made)
        others = [self.place_rec(kind, i).get("c") for i in made if i not in mine][:COPIES]
        return len(mine), [c for c in others if c]

    def neighbours(self, kind, index):
        """[[t, d]] of the faces on both sides of edge `index` (sorted), or None."""
        if kind != "Edge":
            return None
        if index in self._neighbours:
            return self._neighbours[index]
        found = None
        try:
            found = []
            for f in self.beside(index):
                rec = self.shape_rec("Face", f)
                found.append([rec.get("t", ""), rec.get("d")])
            found.sort(key=lambda item: (item[0], item[1] or []))
        except Exception:
            found = None
        self._neighbours[index] = found
        return found

    def alike(self, kind, rec):
        """The indices of the elements like `rec` (_alike), worked out once per kind of
        element asked for (a hundred holes' edges: once)."""
        key = (
            kind,
            rec.get("t"),
            tuple(round(x, 6) for x in rec["d"]) if rec.get("d") else None,
            round(rec["r"], 6) if "r" in rec else None,
            repr(rec.get("n")) if kind == "Edge" else None,
        )
        found = self._alike.get(key)
        if found is None:
            found = []
            for i in range(1, self.count(kind) + 1):
                if not _shape_alike(rec, self.shape_rec(kind, i)):
                    continue
                if kind == "Edge" and rec.get("n") is not None:
                    if not _neighbours_alike(rec["n"], self.neighbours(kind, i)):
                        continue
                found.append(i)
            self._alike[key] = found
        places = ((i, self.place_rec(kind, i)) for i in found)
        return [i for i, place in places if "c" in place and _size_alike(rec, place)]

    def spot(self, kind, rec, scale, among, but=()):
        """The first element of `among` (indices, rising) in the same place as `rec` and of
        its size (_same_place), not one of `but`; None when there is none. The elements lie in
        a grid of cells by their centres, so only those near by are compared: each of the 319
        other holes' edges was compared with every edge like it, for each of 320 edges (54 s
        after one edit)."""
        if "c" not in rec:
            return None
        if len(among) <= FEW:  # (not worth the grid, which needs the place of every element)
            return next(
                (
                    i
                    for i in sorted(among)
                    if i not in but and _same_place(rec, self.place_rec(kind, i), scale)
                ),
                None,
            )
        cell = 1e-3 * scale
        spots = self._spots.get((kind, scale))
        if spots is None:
            spots = self._spots[(kind, scale)] = {}
            for i in range(1, self.count(kind) + 1):
                c = self.place_rec(kind, i).get("c")
                if c is not None:
                    spots.setdefault(tuple(int(x // cell) for x in c), []).append(i)
        reach = 1e-6 * scale * 1.001
        sides = [range(int((x - reach) // cell), int((x + reach) // cell) + 1) for x in rec["c"]]
        near = [i for key in itertools.product(*sides) for i in spots.get(key, ())]
        for i in sorted(near):
            if i in among and i not in but and _same_place(rec, self.place_rec(kind, i), scale):
                return i
        return None

    def record(self, kind, index):
        """The full record of an element (as remembered)."""
        rec = dict(self.shape_rec(kind, index))
        rec.update(self.place_rec(kind, index))
        n = self.neighbours(kind, index)
        if n is not None:
            rec["n"] = n
        return rec


FEW = 40
_POOLS = []  # [(shape, Pool)] most recent last
POOLS_KEPT = (
    24  # (6 were too few for the step by step look after an Undo: each was read three times)
)


def pool_of(shape, owner=None):
    """The Pool of `shape`, shared while the same shape is asked for again (a recompute's
    steps on one part); a new shape (the part recomputed) gets a new one. `owner`: the object
    it is the shape of now, so that its elements are known by what made them."""
    for kept, pool in _POOLS:
        try:
            if kept.isSame(shape) and (owner is None or pool.owner is owner):
                return pool
        except Exception:
            continue
    pool = Pool(shape, owner)
    _POOLS.append((shape, pool))
    del _POOLS[:-POOLS_KEPT]
    return pool


def pools_now():
    """What is remembered now, for forget_since()."""
    return list(_POOLS)


def forget_since(before):
    """Forgets every shape met since pools_now(): those of a scratch design that is closed again (0.2 GB for the body of
    a strength check). Another design's that was met meanwhile goes too: it is described again when it is asked for."""
    known = {id(p) for p in before}
    _POOLS[:] = [p for p in _POOLS if id(p) in known]


# -- alike ----------------------------------------------------------------------------------------
def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _same_way(a, b, facing):
    """Two directions within 30 degrees (`facing`: a flat face's normal keeps its side)."""
    if a is None or b is None:
        return a is None and b is None
    dot = _dot(a, b)
    return dot > SAME_WAY if facing else abs(dot) > SAME_WAY


def _shape_alike(a, b):
    """The same kind of element, facing / running about the same way, about the same radius."""
    if a.get("k") != b.get("k") or a.get("t") != b.get("t"):
        return False
    if ("d" in a) != ("d" in b):
        return False
    if "d" in a and not _same_way(a["d"], b["d"], a.get("t") == PLANE and a.get("k") == "Face"):
        return False
    if "r" in a and "r" in b:
        ra, rb = a["r"], b["r"]
        if ra > TOL and not 1.0 / RADIUS <= rb / ra <= RADIUS:
            return False
    return True


def _neighbours_alike(a, b):
    """The faces on both sides of two edges alike, pair by pair."""
    if a is None or b is None:
        return True  # (not known for one of them: not a reason to refuse)
    if len(a) != len(b):
        return False
    left = list(b)
    for t, d in a:
        hit = None
        for k, (t2, d2) in enumerate(left):
            if t2 == t and _same_way(d, d2, t == PLANE):
                hit = k
                break
        if hit is None:
            return False
        left.pop(hit)
    return True


def _size_alike(a, b):
    sa, sb = a.get("s", 0.0), b.get("s", 0.0)
    if sa > TOL:
        return 1.0 / SIZE <= sb / sa <= SIZE
    return True


def _close(c1, c2, scale):
    return all(abs(x - y) <= 1e-6 * scale for x, y in zip(c1, c2))


def _same_place(a, b, scale):
    """Two records of elements in the same place and of the same size."""
    if "c" not in a or "c" not in b or not _close(a["c"], b["c"], scale):
        return False
    return _same_size(a, b)


def _same_size(a, b):
    sa, sb = a.get("s"), b.get("s")
    if sa is None or sb is None:
        return True
    return abs(sa - sb) <= 1e-6 * max(1.0, abs(sa))


def _scale(box):
    if not box:
        return 1.0
    return max(1.0, math.sqrt(sum((box[i + 3] - box[i]) ** 2 for i in range(3))))


def _where(c, box):
    """`c` relative to the bounding box (0 .. 1 along each side it spans)."""
    out = []
    for i in range(3):
        lo, hi = box[i], box[i + 3]
        out.append((c[i] - lo) / (hi - lo) if hi - lo > TOL else 0.0)
    return out


def _gap(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


# -- remembering ----------------------------------------------------------------------------------
def describe(pool, name):
    """The record of element `name` ("Edge4") of the pool's shape: what it is and where
    (record), the part's box, and where the other elements like it are (to tell later which
    of them were kept), or None."""
    kind = kind_of(name)
    if not kind:
        return None
    try:
        index = int(name.lstrip("?")[len(kind) :])
    except ValueError:
        return None
    if pool.element(kind, index) is None:
        return None
    rec = pool.record(kind, index)
    rec["b"] = pool.box()
    rec["v"] = VERSION
    made = pool.origins(kind, index)
    if made:
        rec["m"] = made
        rec["mi"] = pool.newest_curves(made)
        way = pool.extruded_way(made)
        if way:
            rec["way"] = way
        rec["mc"], copies = pool.pieces_now(kind, index, rec)
        if copies:
            rec["cp"] = copies
    others = []
    count = 0
    for i in pool.alike(kind, rec):
        if i == index:
            continue
        count += 1
        if len(others) < OTHERS:
            place = pool.place_rec(kind, i)
            if "c" in place:
                others.append(list(place["c"]) + [place.get("s", 0.0)])
    rec["o"] = others
    if count > len(others):
        rec["oc"] = count
    return rec


def turned(rec, turn):
    """The record of an element of a part that was moved as a whole by the Placement `turn`."""
    import FreeCAD as App

    def at(v):
        return _vec(turn.multVec(App.Vector(*v)))

    def way(v):
        return _vec(turn.Rotation.multVec(App.Vector(*v)))

    new = dict(rec)
    if "c" in rec:
        new["c"] = at(rec["c"])
    if "d" in rec:
        new["d"] = way(rec["d"])
    if rec.get("n"):
        new["n"] = [
            [way(x) if isinstance(x, list) and len(x) == 3 else x for x in n] for n in rec["n"]
        ]
    if rec.get("o"):
        new["o"] = [at(o[:3]) + list(o[3:]) for o in rec["o"]]
    if rec.get("cp"):
        new["cp"] = [at(c) for c in rec["cp"]]
    box = rec.get("b")
    if box:
        corners = [at((x, y, z)) for x in box[0::3] for y in box[1::3] for z in box[2::3]]
        new["b"] = [f(c[i] for c in corners) for f in (min, max) for i in range(3)]
    return new


# -- finding again --------------------------------------------------------------------------------
class Found:
    """What find_again found: `name` ("Edge7") or None, and `why` in words."""

    def __init__(self, name, why, alike=0):
        self.name = name
        self.why = why
        self.alike = alike

    @property
    def ambiguous(self):
        return self.name is None and self.why.startswith("not sure")

    def __repr__(self):
        return "Found(%r, %r)" % (self.name, self.why)


_OF_BEFORE = re.compile(r"/(SHL|D\d*)(?=[/|]|$)")


def origins_of(rec):
    """The origins `rec` remembers, [] when it is from before they could be read rightly."""
    made = (rec.get("m") or []) if rec.get("v", 0) >= VERSION else []
    # (written until 2026-12-23: /SHL: sewn, the same face; /D338: a random number, lineage._TWIN)
    return [_OF_BEFORE.sub("", one) for one in made]


def strayed(pool, name, rec):
    """True when the element called `name` has other origins than the one `rec` remembers: it lies
    between other faces of the sketch, or is another face. FreeCAD follows an upright edge by the
    corner of the sketch it stands on, and gives that corner's name to the end of the line that is
    left when the corner is cut off: a round moved on to another edge without a word."""
    from . import lineage

    was, kind = origins_of(rec), kind_of(name)
    if not was or rec.get("k") != kind:
        return False
    index = int(name[len(kind) :])
    now = pool.origins(kind, index)
    if len(now) != len(was) or "" in was or "" in now:
        return False
    if not lineage.alike(was, now, lineage.root):
        return True
    if pool._on_its_side(kind, index, rec):
        return False
    made = pool.made_by(kind, rec)  # (a Shell turned from Inside to Outside: the wall's other side)
    return bool(made) and index not in made


def the_same(pool, name, rec):
    """True when the element called `name` has the very origins `rec` remembers, all known, and no
    other element has them."""
    was, kind = origins_of(rec), kind_of(name)
    if not was or "" in was or rec.get("mc") != 1:
        return False
    index = int(name[len(kind) :])
    return pool.made_by(kind, rec) == [index] and _itself(pool, kind, index, rec) is True


def _itself(pool, kind, index, rec):
    """The only element left with the origins of `rec` is element `index`: True when that is the one
    remembered, False when it is another of those there were (a hole and its mirror image come from
    the same circle: with the Mirror switched off the bevel of the second hole went to the first
    one's rim without a word, and stayed there; 2026-12-23), None when that cannot be told."""
    copies = rec.get("cp")
    if not copies:
        return True
    c, scale = pool.place_rec(kind, index).get("c", rec["c"]), _scale(pool.box() or rec.get("b"))
    if _close(c, rec["c"], scale):
        return True
    if any(_close(c, one, scale) for one in copies):
        return False
    old, new = rec.get("b"), pool.box()
    if old and new:
        mine, there = _gap(_where(rec["c"], old), _where(c, new)), _where(c, new)
        other = min(_gap(_where(one, old), there) for one in copies)
    else:
        mine, other = _gap(c, rec["c"]), min(_gap(c, one) for one in copies)
    if mine * MARGIN < other:
        return True
    return False if other * MARGIN < mine else None


def another_now(pool, name, rec):
    """True when the element called `name` is not the one `rec` remembers but another: of
    another kind or size, facing another way, between other faces; one of those like it, where that one was all
    along; or anywhere else while one like it stands exactly where the remembered one was.
    (A step that keeps no names of its own, a Press Pull, switched off or taken out before a
    bevel: FreeCAD keeps "Edge25", by then another edge, and builds on it without a word.)"""
    kind = kind_of(name)
    if not kind or rec.get("k") != kind or "c" not in rec:
        return False
    if the_same(pool, name, rec):
        return False
    if strayed(pool, name, rec):
        return True
    index = int(name[len(kind) :])
    if rec.get("mc") == 1 and "" not in (origins_of(rec) or [""]):
        made = pool.made_by(kind, rec)
        if made and index not in made:
            return True
    here = pool.place_rec(kind, index)
    scale = _scale(pool.box() or rec.get("b"))
    if _same_place(rec, here, scale):
        return False
    alike = pool.alike(kind, rec)
    if index not in alike:
        return True
    for o in rec.get("o") or []:
        if _same_place({"c": o[:3], "s": o[3]}, here, scale):
            return True
    return any(_same_place(rec, pool.place_rec(kind, i), scale) for i in alike)


def surely_another(pool, name, rec):
    """True when the element called `name` cannot be the one `rec` remembers, whatever its size and place: another kind
    of surface or curve, one that faces or runs another way, or an edge between other faces."""
    kind = kind_of(name)
    if kind not in ("Face", "Edge") or rec.get("k") != kind or "t" not in rec:
        return False
    index = int(name[len(kind) :])
    then, now = (
        {k: v for k, v in one.items() if k != "r"} for one in (rec, pool.shape_rec(kind, index))
    )
    if not _shape_alike(then, now):
        return True
    return (
        kind == "Edge"
        and rec.get("n") is not None
        and not _neighbours_alike(rec["n"], pool.neighbours(kind, index))
    )


def _moved_together(pool, kind, rec, lost_others, alike, scale, taken):
    """The name of the element the remembered one is when it and every other lost one like it
    moved the same way to the new ones (a plate made thicker lifts the mouth and the bottom
    of a hole alike), else None. By nearness alone, relative to the part's box, the
    bottom was taken for the mouth: a bevel went from one to the other (2026-12-21)."""
    if not lost_others or len(alike) != 1 + len(lost_others):
        return None
    places = {i: pool.place_rec(kind, i) for i in alike}
    among = set(alike)
    fits = []
    for i in alike:
        c = places[i].get("c")
        if c is None or not _same_size(rec, places[i]):
            continue
        shift = [a - b for a, b in zip(c, rec["c"])]
        used = {i}
        for other in lost_others:
            # (looked up in the grid of places: one after another, the rims of 176 holes took
            # 27 s, 29 million comparisons)
            spot = {"c": [a + b for a, b in zip(other, shift)]}
            hit = pool.spot(kind, spot, scale, among, used)
            if hit is None:
                break
            used.add(hit)
        else:
            fits.append("%s%d" % (kind, i))
    return fits[0] if len(fits) == 1 and fits[0] not in taken else None


def _in_line(kind, rec, c, scale):
    """True when `c` is in the plane of the flat face `rec`, or on the line of the straight edge."""
    d = rec["d"]
    way = [a - b for a, b in zip(c, rec["c"])]
    along = sum(a * b for a, b in zip(way, d))
    off = abs(along) if kind == "Face" else _gap(way, [along * x for x in d])
    return off <= 1e-6 * scale


def _stayed(pool, kind, rec, lost_others, alike, scale, taken):
    """The name of the one flat face in the plane of the remembered one, or of the one straight edge
    on its line and over a part of it, when no other one like it was there or is there."""
    if rec.get("o") is None or not rec.get("d") or "c" not in rec:
        return None
    if not (rec.get("t") == PLANE if kind == "Face" else rec.get("t") in LINE_TYPES):
        return None
    if any(_in_line(kind, rec, o, scale) for o in lost_others):
        return None
    here = [i for i in alike if _in_line(kind, rec, pool.place_rec(kind, i).get("c", ()), scale)]
    if len(here) != 1 or "%s%d" % (kind, here[0]) in taken:
        return None
    now = pool.shape_rec(kind, here[0]).get("d")
    if not now or abs(sum(a * b for a, b in zip(now, rec["d"]))) < 1.0 - 1e-9:
        return None
    if kind == "Edge":
        place = pool.place_rec(kind, here[0])
        if _gap(place["c"], rec["c"]) >= 0.5 * (place.get("s", 0.0) + rec.get("s", 0.0)):
            return None
    was, are = origins_of(rec), pool.origins(kind, here[0])
    if was and are and "" not in was and "" not in are:
        from . import lineage

        one, other = ({o for made in side for o in lineage.either(made)} for side in (was, are))
        if not one & other and lineage.designs(was) == lineage.designs(are):
            return None  # (made by something else)
    return "%s%d" % (kind, here[0])


def _of_other_sketches(pool, kind, name, rec):
    """True when the element called `name` comes from another sketch than the remembered one did (both
    known): then it is not that one, moved and of another size, however alike and near it is. (The
    first body of a bracket suppressed: the gusset's sides are "the only ones like" its own, and a
    plane half way between those stood half way between these from then on.)"""
    from . import lineage

    was, are = origins_of(rec), pool.origins(kind, int(name[len(kind) :]))
    if not was or not are or "" in was or "" in are or len(was) != len(are):
        return False
    if lineage.designs(was) != lineage.designs(are):
        return False
    return not lineage.alike(was, are, lineage.sketch)


def _unknown_round(pool, kind, index, rec):
    """True for a circle or a round face of another radius that nothing is known of, where what made
    the remembered one was known: no telling that it is that one. (A pipe with a flange switched
    off and the bore through both on: the round between pipe and flange went to the bore's rim in the
    flange, "the only one like it"; 2026-12-23.)"""
    was, here = origins_of(rec), pool.shape_rec(kind, index)
    if not was or "" in was or "" not in (pool.origins(kind, index) or []):
        return False
    return bool(rec.get("r") and here.get("r")) and abs(rec["r"] - here["r"]) > 1e-6


def _was_another(pool, kind, name, rec):
    """True when the element called `name` comes from sketch curves that were all there already when
    `rec` was noted: it was another face then, or lies beside one, and is not the lost one drawn anew. (The line
    under a bracket's shelf deleted and the end of the foot pulled over to the wall: a slot on the
    shelf went on to that slope without a word.)"""
    from . import lineage

    was, are = origins_of(rec), pool.origins(kind, int(name[len(kind) :]))
    if not was or not are or "" in was or "" in are:
        return False
    if pool.sure_ends(rec) and lineage.other_end(was, are):
        return True
    had = {lineage.root(one) for made in was for one in lineage.either(made)}
    new = {lineage.root(one) for made in are for one in lineage.either(made)}
    if kind != "Face" and had & new:
        return False  # (between one of its walls and another one: a new corner, at an end of that wall)
    new -= had
    return bool(new) and all(lineage.was_there(one, rec.get("mi") or {}) for one in new)


_DRAWN = re.compile(r"\.g\d+(&\d+)*")  # (the curves an origin began with: "Sketch1.g4/GXTR")


def _same_corner(rec, at, box):
    """A corner of the part faces no way: the point `at` lies in the same eighth of the part as the one noted."""
    if not rec.get("b") or not box:
        return True
    return all(abs(a - b) < 0.5 for a, b in zip(_where(rec["c"], rec["b"]), _where(at, box)))


def drawn_anew(pool, name, rec, nearest=True):
    """True when the element called `name` is the one that took the place of the lost one `rec` remembers: the same
    sketch and the same steps made it, of curves drawn since, the curves of the lost one are gone, it faces the same
    way, and of all like that it is the `nearest`. Not by itself a reason to go there: the number must say so too.
    (Where nothing tells what made a face, after Convert to Sheet Metal: of all that face the same way.)"""
    from . import lineage

    was, kind = origins_of(rec), kind_of(name)
    if "" in was or "c" not in rec or rec.get("k") != kind or pool.made_by(kind, rec):
        return False
    way, near = sorted(_DRAWN.sub(".g", one) for one in was), []
    for index in range(1, pool.count(kind) + 1):
        are = pool.origins(kind, index)
        if sorted(_DRAWN.sub(".g", one) for one in are) != way or set(are) & set(was):
            continue
        if kind == "Edge" and not _neighbours_alike(rec.get("n"), pool.neighbours(kind, index)):
            continue
        if any(lineage.was_there(one, rec.get("mi") or {}) for made in are for one in lineage.either(made)):
            continue
        at = pool.place_rec(kind, index).get("c", rec["c"])
        if _shape_alike(rec, pool.shape_rec(kind, index)) and (kind != "Vertex" or _same_corner(rec, at, pool.box())):
            near.append((_gap(at, rec["c"]), index))
    if not nearest:
        return int(name[len(kind) :]) in [index for _gap_, index in near]
    as_round = [one for one in near if abs(pool.shape_rec(kind, one[1]).get("r", 0.0) - rec.get("r", 0.0)) <= TOL]
    near = sorted(as_round or near)  # (the inside of a bend is not its outside, though about as round)
    if len(near) > 1 and near[1][0] - near[0][0] <= 1e-6 * _scale(pool.box()):
        return False
    return bool(near) and near[0][1] == int(name[len(kind) :])


def still_it(pool, name, rec, nearest=True):
    """True when the element with the number of a lost one is that one for sure: of the same origins, in the same
    place and of the same size, or drawn anew for it (`nearest`: drawn_anew)."""
    kind = kind_of(name)
    if rec.get("k") != kind or not 0 < int(name[len(kind) :]) <= pool.count(kind):
        return False
    index = int(name[len(kind) :])
    if the_same(pool, name, rec) or drawn_anew(pool, name, rec, nearest):
        return True
    there = _same_place(rec, pool.place_rec(kind, index), _scale(pool.box() or rec.get("b")))
    return there and _shape_alike(rec, pool.shape_rec(kind, index))


BESIDE = 12  # elements like it, the nearest, that a note keeps


def made_note(owner, name):
    """What says later that a face or edge found by its place is another one (made_otherwise): what made
    element `name` of `owner`'s shape, and where the ones like it stand. None when nothing can be told.
    """
    rec = describe(pool_of(owner.Shape, owner), name)
    if rec is None or "c" not in rec:
        return None
    note = {key: rec[key] for key in ("k", "t", "v", "c") if key in rec}
    if rec.get("m") and "" not in rec["m"]:
        note.update({key: rec[key] for key in ("m", "mi", "way") if key in rec})
    note["o"] = sorted(rec.get("o") or [], key=lambda o: _gap(o[:3], rec["c"]))[:BESIDE]
    return note


def made_otherwise(owner, name, note):
    """True when element `name` is not the one `note` (made_note) was taken of, however well it fits: it is
    one of those that stood beside it, or something else made it, that was there already or in another sketch.
    (The side of a box swapped for an arc: the load on it went to the inside of the wall across, the nearest
    flat face looking the same way. A row of holes made shorter: the screw of the last one went to the next.)
    """
    if not note or kind_of(name) != note.get("k"):
        return False
    pool, kind = pool_of(owner.Shape, owner), note["k"]
    if _was_another(pool, kind, name, note) or _of_other_sketches(pool, kind, name, note):
        return True
    here = pool.place_rec(kind, int(name[len(kind) :]))
    scale = _scale(pool.box())
    if "c" not in here or _close(note.get("c", ()), here["c"], scale):
        return False
    return any(_same_place({"c": o[:3], "s": o[3]}, here, scale) for o in note.get("o") or [])


def _turned(pool, kind, rec, alike, box_old, box_new, scale):
    """The arc of `alike` that is the remembered one turned about its circle's own axis, else None: the crest at a
    modeled thread's end starts at another angle when the thread gets another length, and a chamfer there was lost
    (a bolt made shorter, 2026-12-23). On the same axis, and clearly the nearest along it."""
    way, radius = rec.get("d"), rec.get("r")
    if kind != "Edge" or not way or not radius or not box_old or not box_new:
        return None
    scored = []
    for i in alike:
        try:
            centre = _vec(pool.element(kind, i).Curve.Center)
        except Exception:
            continue
        off = [a - b for a, b in zip(rec["c"], centre)]
        along = _dot(off, way)
        beside = math.sqrt(max(0.0, _dot(off, off) - along * along))
        if abs(beside - radius) > 1e-6 * scale:
            continue  # (about another axis)
        was = [c + along * w for c, w in zip(centre, way)]
        scored.append((_gap(_where(centre, box_new), _where(was, box_old)), i))
    if not scored or min(scored)[0] > FAR:
        return None
    return clear_best(scored)


def _pieces_of(pool, kind, index, among):
    """Those of `among` that lie on the same line, circle or surface as element `index`: pieces
    of one element (a pattern's copies come from the same sketch curves too, but lie beside)."""
    from . import blend

    if list(among) == [index]:
        return [index]
    if kind == "Vertex":  # (a corner has no pieces: these are corners between the same faces)
        return list(among)
    here = pool.element(kind, index)
    if kind == "Edge":
        return [i for i in among if blend._same_curve(here, pool.element(kind, i), 1e-5)]
    try:
        surface = here.Surface
        return [
            i for i in among if blend._same_surface(surface, pool.element(kind, i).Surface, 1e-5)
        ]
    except Exception:
        return [index]


def pieces(pool, rec, name):
    """The names of all the pieces of the element that was `rec` and is called `name` now."""
    kind = rec.get("k") if rec else None
    if not rec or not origins_of(rec) or getattr(pool, "owner", None) is None:
        return []
    index = int(name[len(kind) :])
    found = pool.made_by(kind, rec)
    return ["%s%d" % (kind, i) for i in _pieces_of(pool, kind, index, found)]


def every_piece(pool, rec):
    """The names of all there is of the edge or face that `rec` was a piece of: [] when that is not sure."""
    if getattr(pool, "owner", None) is None:
        return []
    kind = rec["k"]
    found = pool.made_by(kind, rec)
    if not found or len(_pieces_of(pool, kind, found[0], found)) != len(found):
        return []
    return ["%s%d" % (kind, i) for i in found]


def _whole_again(pool, kind, rec, scale):
    """The name of the edge or flat face that the piece `rec` is a part of again (the slot that
    cut it was made shorter), or None: the only one left of those origins, bigger than the piece was and
    where the piece was. (The other piece alone may be left too: that one lies beside it.) Or a closed one,
    wherever it is: a hole that was moved over the side of its part and back has all of its rim again. Only
    when the step had every piece of it (some_picks.note_every_piece)."""
    import Part

    if not rec.get("al") or rec.get("cp") or getattr(pool, "owner", None) is None:
        return None
    if kind != "Edge" and rec.get("t") != PLANE:  # (its middle has to lie on it)
        return None
    made = pool.made_by(kind, rec)
    if len(made) != 1:
        return None
    if pool.place_rec(kind, made[0]).get("s", 0.0) <= rec.get("s", 0.0) * (1.0 + 1e-6):
        return None
    whole = pool.element(kind, made[0])
    if not (kind == "Edge" and whole.isClosed()):
        if whole.distToShape(Part.Vertex(*rec["c"]))[0] > 1e-6 * scale:
            return None
    return "%s%d" % (kind, made[0]) if _itself(pool, kind, made[0], rec) is not False else None


# no-tr: begin (why an element was taken: logged and compared, never shown)
def _by_origin(pool, kind, rec, taken, scale):
    """Found for the element made by the same sketch curves, or None (not known by them, or one
    of several that were alike before: told by place and size)."""
    if not origins_of(rec) or getattr(pool, "owner", None) is None:
        return None
    found = [i for i in pool.made_by(kind, rec) if "%s%d" % (kind, i) not in taken]
    if not found or (len(found) > 1 and (rec.get("mc") != 1 or kind == "Vertex")):
        return None
    if len(found) == 1:
        if rec.get("mc") != 1:
            whole = _whole_again(pool, kind, rec, scale)
            return Found(whole, MADE, 1) if whole and whole not in taken else None
        itself = _itself(pool, kind, found[0], rec)
        if not itself:
            why = "gone" if itself is False else "not sure"
            return Found(None, why + ": one of several made by the same sketch curves is left", 1)
        return Found("%s%d" % (kind, found[0]), MADE, 1)
    if len(_pieces_of(pool, kind, found[0], found)) != len(found):
        return None  # (copies of it: told by place)
    old, new = rec.get("b"), pool.box()

    def away(i):
        c = pool.place_rec(kind, i).get("c", rec["c"])
        if old and new:
            return _gap(_where(c, new), _where(rec["c"], old))
        return _gap(c, rec["c"]) / scale

    return Found("%s%d" % (kind, min(found, key=away)), MADE, len(found))


def on_its_plane(found, prop, pool, rec):
    """`found` (find_again's), or when that is nothing and the face only says where a sketch lies (`prop`): any piece
    of the face, as they all lie in one plane. (The slot that cut a block's top in two ends below it once the block is
    higher: "2 like it were lost and 1 is new", and the pocket on it stayed where the top had been; random parts,
    2026-12-31.) Not for another kind of face, nor when what the same curves made lies in more than one plane."""
    if found.why in SURE or prop != "AttachmentSupport":
        return found
    if not rec or rec.get("k") != "Face" or rec.get("t") != PLANE or rec.get("cp"):
        return found
    if not origins_of(rec) or getattr(pool, "owner", None) is None:
        return found
    if found.name is not None:  # (the nearest one like it: is that for sure?)
        left = _left_of_copies(pool, rec)
        return Found(found.name, MADE, len(left)) if int(found.name[4:]) in left else found
    pieces = pool.made_by("Face", rec) or _left_of_copies(pool, rec)
    if not pieces or len(_pieces_of(pool, "Face", pieces[0], pieces)) != len(pieces):
        return found
    old, new = rec.get("b"), pool.box()

    def away(i):
        c = pool.place_rec("Face", i).get("c", rec["c"])
        return _gap(_where(c, new), _where(rec["c"], old)) if old and new else _gap(c, rec["c"])

    return Found("Face%d" % min(pieces, key=away), MADE, len(pieces))


_COPY = re.compile(r"/copy\d+")


def _left_of_copies(pool, rec):
    """The faces in the very same plane that are left of one that a pattern's copies were merged into. (FreeCAD calls
    such a face after some of them only: a pattern of 2 x 3 bosses made 3 x 3 named the three new ones, and with the
    pattern off the boss on top of the first one was gone; random parts, 2027-01-01.)"""
    from . import lineage

    was = [lineage.either(made) for made in origins_of(rec)]
    if len(was) != 1 or len(was[0]) < 2 or not rec.get("d"):
        return []
    first = {_COPY.sub("", one) for one in was[0]}
    if len(first) != 1:
        return []
    found = []
    for i in range(1, pool.count("Face") + 1):
        shape = pool.shape_rec("Face", i)
        if shape.get("t") != PLANE or not shape.get("d") or _dot(shape["d"], rec["d"]) < 1.0 - 1e-9:
            continue
        here = pool.place_rec("Face", i).get("c")
        if here is None or abs(_dot(rec["d"], [a - b for a, b in zip(here, rec["c"])])) > 1e-5:
            continue
        if first & {_COPY.sub("", one) for made in pool.origins("Face", i) or () for one in lineage.either(made)}:
            found.append(i)
    return found


def find_again(pool, rec, taken=()):
    """The element of the pool's shape that is the one `rec` (describe()) remembers: Found
    with its name, or with None when there is none (`why` "gone") or no telling which
    ("not sure: ..."). `taken`: names already used by the same step's other picks (counted
    with the alike ones, never taken twice)."""
    kind = rec.get("k") if rec else None
    if kind not in ("Face", "Edge", "Vertex") or "c" not in rec:
        return Found(None, "gone: nothing remembered")
    box_old = rec.get("b")
    box_new = pool.box()
    scale = _scale(box_new or box_old)
    taken = set(taken or ())
    made = _by_origin(pool, kind, rec, taken, scale)
    if made is not None:
        return made
    alike = pool.alike(kind, rec)
    among = set(alike)
    i = pool.spot(kind, rec, scale, among)
    if i is not None:
        if "%s%d" % (kind, i) in taken:
            return Found(None, "not sure: another pick of the step is there", len(alike))
        return Found("%s%d" % (kind, i), SAME, len(alike))
    if (
        kind == "Edge"
    ):  # (the outline drawn again with arcs: the corner is where it was, its walls are other ones)
        there = {
            i for i in range(1, pool.count(kind) + 1) if _shape_alike(rec, pool.shape_rec(kind, i))
        }
        i = pool.spot(kind, rec, scale, there - among)
        name = "%s%d" % (kind, i or 0)
        if i is not None and name not in taken and not _was_another(pool, kind, name, rec):
            return Found(name, SAME, 1)
    others = rec.get("o")
    lost_others = []
    if others is not None:
        kept = set()
        for o in others:
            hit = pool.spot(kind, {"c": o[:3], "s": o[3]}, scale, among, kept)
            if hit is None:
                lost_others.append(o[:3])
            else:
                kept.add(hit)
        alike = [i for i in alike if i not in kept]
    if not alike:
        return Found(None, "gone: nothing like it is left")
    stayed = _stayed(pool, kind, rec, lost_others, alike, scale, taken)
    if stayed is not None:
        return Found(stayed, STAYED, len(alike))
    moved = _moved_together(pool, kind, rec, lost_others, alike, scale, taken)
    if moved is not None and not _of_other_sketches(pool, kind, moved, rec):
        if not _was_another(pool, kind, moved, rec):
            return Found(moved, TOGETHER, len(alike))
    if box_old and box_new:
        here = _where(rec["c"], box_old)

        def gap(c):
            return _gap(_where(c, box_new), here)

        def gap_old(c, c_new):
            return _gap(_where(c, box_old), _where(c_new, box_new))

    else:

        def gap(c):
            return _gap(c, rec["c"]) / scale

        def gap_old(c, c_new):
            return _gap(c, c_new) / scale

    gaps = sorted((gap(pool.place_rec(kind, i).get("c", rec["c"])), i) for i in alike)
    best_gap, best = gaps[0]
    turned = None
    if best_gap > FAR:
        turned = _turned(pool, kind, rec, alike, box_old, box_new, scale)
        if turned is None:
            return Found(None, "gone: nothing like it near where it was", len(alike))
    if others is not None and "oc" not in rec:
        lost = 1 + len(lost_others)
        if len(alike) != lost:
            return Found(
                None,
                "not sure: %d like it were lost and %d are new" % (lost, len(alike)),
                len(alike),
            )
    if turned is not None:
        if "%s%d" % (kind, turned) in taken:
            return Found(None, "not sure: another pick of the step took it", len(alike))
        name = "%s%d" % (kind, turned)
        if _of_other_sketches(pool, kind, name, rec) or _was_another(pool, kind, name, rec):
            return Found(None, "gone: what is like it now is another one", len(alike))
        return Found(name, TURNED, len(alike))
    if len(gaps) > 1 and gaps[1][0] < MARGIN * best_gap + 1e-9:
        return Found(None, "not sure: %d like it, as near" % len(alike), len(alike))
    if "%s%d" % (kind, best) in taken:
        return Found(None, "not sure: another pick of the step took it", len(alike))
    if lost_others:
        # and it is the nearest of the lost ones to that new element, clearly
        c_new = pool.place_rec(kind, best).get("c", rec["c"])
        mine = gap_old(rec["c"], c_new)
        for o in lost_others:
            if gap_old(o, c_new) < MARGIN * mine + 1e-9:
                return Found(None, "not sure: another one like it was as near", len(alike))
    if _of_other_sketches(pool, kind, "%s%d" % (kind, best), rec):
        return Found(None, "gone: what is like it now comes from another sketch", len(alike))
    if _unknown_round(pool, kind, best, rec):
        return Found(
            None, "not sure: a round one of another size, made by something else", len(alike)
        )
    if _was_another(pool, kind, "%s%d" % (kind, best), rec):
        return Found(None, "gone: what is like it now was another one before", len(alike))
    why = "the only one like it" if len(alike) == 1 else "the nearest of %d like it" % len(alike)
    return Found("%s%d" % (kind, best), why, len(alike))
# no-tr: end


def clear_best(scored, margin=MARGIN):
    """The item of [(score, item)] with the smallest score when it is clearly the smallest
    (the next one at least `margin` times as big), else None. For finders that score their
    own way (joints.find_alike)."""
    scored = sorted(scored, key=lambda pair: pair[0])
    if not scored:
        return None
    if len(scored) > 1 and scored[1][0] < margin * scored[0][0] + 1e-9:
        return None
    return scored[0][1]


_SAID = set()  # (document, step, element) told it could not be found for sure


def _said_key(step, old):
    return (step.Document.Name, step.Name, old)


def forget(doc_name):
    """A document closed (picks.Keeper): a design opened again under its name is told again."""
    for key in [k for k in _SAID if k[0] == doc_name]:
        _SAID.discard(key)


def tell(step, linked, old, found):
    """The Report view's line for a reference found again, or (once) not found for sure."""
    try:
        if found.name is not None:
            log(
                "%s: %s of %s found again (%s, %s)"
                % (step.Label, old, linked.Label, found.name, found.why)
            )
            _SAID.discard(_said_key(step, old))
            return
        key = _said_key(step, old)
        if key in _SAID:
            return
        _SAID.add(key)
        log(
            "%s: %s of %s not found again for sure (%s): pick it again"
            % (step.Label, old, linked.Label, found.why)
        )
    except Exception:
        pass
