# SPDX-License-Identifier: LGPL-2.1-or-later
"""The faces on each side of an edge, for many edges of one shape (no Qt, no document).

`shape.ancestorsOfType(edge, Part.Face)` builds OpenCASCADE's map of every edge of the whole
shape to its faces on each call, then reads one entry: 6.5 ms on a part of 1,700 faces, so a
loop over its edges took minutes (Design Advice's knife edges: 3,596 calls, 24 s; a decal's
Chain Faces on a face with 400 holes: 0.9 s). EdgeFaces reads the shape's faces and their
edges once and answers each edge from that.
"""


class EdgeFaces:
    """faces(edge) -> the shape's faces bounded by `edge` (each once, as shape.Faces gives
    them: the same orientation as ancestorsOfType's)."""

    def __init__(self, shape):
        self.shape = shape
        self._by_hash = {}
        for face in shape.Faces:
            for edge in face.Edges:
                self._by_hash.setdefault(edge.hashCode(), []).append((edge, face))

    def faces(self, edge):
        found = []
        for other, face in self._by_hash.get(edge.hashCode(), ()):
            if other.isSame(edge) and not any(face.isSame(f) for f in found):
                found.append(face)
        return found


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
