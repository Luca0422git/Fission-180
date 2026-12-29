# SPDX-License-Identifier: LGPL-2.1-or-later
"""The faces on each side of an edge, for many edges of one shape (no Qt, no document).

`shape.ancestorsOfType(edge, Part.Face)` builds OpenCASCADE's map of every edge of the whole
shape to its faces on each call, then reads one entry: 6.5 ms on a part of 1,700 faces, so a
loop over its edges took minutes (Design Advice's knife edges: 3,596 calls, 24 s; a decal's
Chain Faces on a face with 400 holes: 0.9 s). EdgeFaces reads the shape's faces and their
edges once and answers each edge from that.
"""

import bisect

from . import shape_read


class EdgeFaces:
    """faces(edge) -> the shape's faces bounded by `edge` (each once, as shape.Faces gives
    them: the same orientation as ancestorsOfType's)."""

    def __init__(self, shape):
        self.shape = shape
        self._by_hash = {}
        self._numbers = {}
        edges, code = shape_read.of("Edges"), shape_read.of("hashCode")
        for number, face in enumerate(shape.Faces, start=1):
            self._numbers.setdefault(code(face), []).append((number, face))
            for edge in edges(face):
                self._by_hash.setdefault(code(edge), []).append((edge, face))

    def faces(self, edge):
        found = []
        for other, face in self._by_hash.get(edge.hashCode(), ()):
            if other.isSame(edge) and not any(face.isSame(f) for f in found):
                found.append(face)
        return found

    def number(self, face):
        """N of "FaceN" (its place in shape.Faces), or None."""
        for number, known in self._numbers.get(face.hashCode(), ()):
            if known.isSame(face):
                return number
        return None


_LAST = []  # [an EdgeFaces]: of the last shapes asked for, newest first
KEPT = 2


def of(shape):
    """EdgeFaces(shape), remembered for the last shapes (a loop over the faces of one part
    asks for each of them)."""
    for known in _LAST:
        if known.shape.isSame(shape) and known.shape.Orientation == shape.Orientation:
            return known
    made = EdgeFaces(shape)
    _LAST.insert(0, made)
    del _LAST[KEPT:]
    return made


def connected(shape, face_name, joins=None):
    """["FaceN", ...] of the faces reached from face `face_name` of `shape` over shared edges,
    in face order; joins(face, other, edge): only over the edges it says yes to. Every edge's
    faces are read once: asked of the shape for each edge, a part of 1,700 faces froze
    Fission 180 for minutes (Unstitch with Chain Selection on)."""
    faces = shape.Faces
    sides = of(shape)
    start = int(face_name[4:]) - 1
    taken, todo = {start}, [start]
    while todo:
        face = faces[todo.pop()]
        for edge in face.Edges:
            for other in sides.faces(edge):
                number = sides.number(other)
                if number is None or number - 1 in taken:
                    continue
                if joins is None or joins(face, other, edge):
                    taken.add(number - 1)
                    todo.append(number - 1)
    return ["Face%d" % (i + 1) for i in sorted(taken)]


class _Around:
    """What `around` knows of one shape: how often it was asked, then the maps."""

    def __init__(self, shape):
        self.shape = shape
        self.asked = 0
        self.maps = {}  # (kind of element, kind asked for) -> {hash: [(element, [its owners])]}

    def map(self, small, big):
        found = self.maps.get((small, big))
        if found is None:
            found = self.maps[(small, big)] = {}
            parts, code, same = shape_read.of(small), shape_read.of("hashCode"), shape_read.of("isSame")
            for owner in getattr(self.shape, big):
                for element in parts(owner):
                    bucket = found.setdefault(code(element), [])
                    for known, owners in bucket:
                        if same(known, element):
                            if not any(same(owner, o) for o in owners):
                                owners.append(owner)
                            break
                    else:
                        bucket.append((element, [owner]))
        return found


_AROUND = []  # the last shapes asked about, newest first
FEW = 3  # so many questions about a shape are asked of the shape itself: the maps of a part of
# 5,000 edges cost as much as ten of them
_LISTS = {"Vertex": "Vertexes", "Edge": "Edges", "Face": "Faces"}


def around(shape, element, big):
    """The edges (big="Edge") or faces ("Face") of `shape` that `element`, a vertex or an edge
    of it, belongs to: shape.ancestorsOfType(element, ...), in its order, each once. That call
    maps the whole shape every time (20 ms on a part of 5,000 edges, asked about two hundred
    times by the Fillet dialog of such a part): from the fourth question on they are answered
    from maps made once."""
    import Part

    entry = next((e for e in _AROUND if e.shape.isSame(shape)), None)
    if entry is None or entry.shape.Orientation != shape.Orientation:
        entry = _Around(shape)
        _AROUND.insert(0, entry)
        del _AROUND[KEPT:]
    entry.asked += 1
    if entry.asked > FEW:
        found = entry.map(_LISTS[element.ShapeType], _LISTS[big])
        for known, owners in found.get(element.hashCode(), ()):
            if known.isSame(element):
                return list(owners)
    return list(shape.ancestorsOfType(element, getattr(Part, big)))


MANY = 48  # a face with so many edges is asked through _BigFace
_BIG = []  # [_BigFace] of the last ones asked about, newest first
BIG_KEPT = 8


class _BigFace:
    """What is asked again and again of a face with hundreds of edges (the top of a plate full
    of holes): FreeCAD goes over all of them for each answer."""

    def __init__(self, face):
        self.face = face
        self.edges = face.Edges
        self.surface = face.Surface
        self.normal = normal_function(face)
        self._runs = None
        self._boxes = None

    def runs(self, edge):
        """How `edge` runs in the face's boundary, or None (blend.orientation_in)."""
        if self._runs is None:
            self._runs = {}
            for own in self.edges:
                self._runs.setdefault(own.hashCode(), []).append((own, own.Orientation))
        for own, way in self._runs.get(edge.hashCode(), ()):
            if own.isSame(edge):
                return way
        return None

    def boxes(self):
        """[(edge, (x0, x1, y0, y1, z0, z1))], each box a little bigger than its edge."""
        if self._boxes is None:
            self._boxes = []
            for edge in self.edges:
                b = edge.BoundBox
                more = 1e-3 + 0.02 * b.DiagonalLength
                self._boxes.append(
                    (
                        edge,
                        (b.XMin - more, b.XMax + more, b.YMin - more, b.YMax + more, b.ZMin - more, b.ZMax + more),
                    )
                )
        return self._boxes


def big(face):
    """The _BigFace of `face`, remembered for the last ones; None for a face of few edges."""
    for known in _BIG:
        if known.face.isSame(face) and known.face.Orientation == face.Orientation:
            return known
    if face.countElement("Edge") < MANY:
        return None
    made = _BigFace(face)
    _BIG.insert(0, made)
    del _BIG[BIG_KEPT:]
    return made


_NUMBERS = []  # [(a shape, {hash: [(N, edge)]})] of the last shapes, newest first


def edge_number(shape, edge):
    """N of "EdgeN" for `edge` of `shape`, or None. The numbers of the last shapes are
    remembered: a loop over the 1,684 edges of a plate's face went through all 5,124 edges of the
    plate for each (Project on such a face: minutes)."""
    numbers = next((n for known, n in _NUMBERS if known.isSame(shape)), None)
    if numbers is None:
        numbers = {}
        for number, own in enumerate(shape.Edges, start=1):
            numbers.setdefault(own.hashCode(), []).append((number, own))
        _NUMBERS.insert(0, (shape, numbers))
        del _NUMBERS[KEPT:]
    for number, own in numbers.get(edge.hashCode(), ()):
        if own.isSame(edge):
            return number
    return None


class Near:
    """Some edges, by where they are: near(point) gives those whose boxes (a little bigger than
    the edges) hold the point, in their order; no other edge can touch it."""

    def __init__(self, edges):
        self.edges = list(edges)
        self._boxes = []
        for i, edge in enumerate(self.edges):
            b = edge.BoundBox
            more = 1e-3 + 0.02 * b.DiagonalLength
            self._boxes.append(
                (b.XMin - more, b.XMax + more, b.YMin - more, b.YMax + more, b.ZMin - more, b.ZMax + more, i)
            )
        self._boxes.sort()
        self._starts = [b[0] for b in self._boxes]
        self._widest = max((b[1] - b[0] for b in self._boxes), default=0.0)

    def near(self, point):
        x, y, z = point.x, point.y, point.z
        first = bisect.bisect_left(self._starts, x - self._widest - 1e-9 * (1.0 + abs(x)))
        last = bisect.bisect_right(self._starts, x)
        found = [
            b[6]
            for b in self._boxes[first:last]
            if x <= b[1] and b[2] <= y <= b[3] and b[4] <= z <= b[5]
        ]
        return [self.edges[i] for i in sorted(found)]


def normal_function(face):
    """point (App.Vector) -> the face's outward normal there (face.normalAt at the point's
    parameters). The face's surface is read once: `face.Surface` and `face.normalAt` go over
    every edge of the face on each call (3 ms on a face with 400 holes)."""
    surface = face.Surface
    sign = -1.0 if face.Orientation == "Reversed" else 1.0

    def normal(point):
        u, v = surface.parameter(point)
        return surface.normal(u, v) * sign

    return normal
