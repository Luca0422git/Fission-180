# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which faces can be nearer to a point than something, without asking the kernel (no Qt; needs FreeCAD's Part).

How far a point is from a face takes OpenCASCADE a millisecond on a smooth patch, and a shell of a finished form asks
some thousand times, mostly of patches far away. Each stretch of a spline surface lies within the box of the control
points it is made of (they span it, as long as no weight is below 0), so the nearest of those small boxes is a
distance the face cannot be nearer than: exact arithmetic, no guess. Any other face has its padded box. Only what is
left is measured by the kernel, so every answer is the one it gave before."""

import numpy as np


def spans(surface):
    """(n, 6) boxes, lowest and highest corner, that hold a spline surface together; None: not such a surface."""
    if type(surface).__name__ != "BSplineSurface" or surface.isUPeriodic() or surface.isVPeriodic():
        return None
    if (surface.isURational() or surface.isVRational()) and min(min(row) for row in surface.getWeights()) <= 0:
        return None
    poles = np.array([[tuple(p) for p in row] for row in surface.getPoles()])
    parts = []
    for knots, many, degree in (
        (surface.getUKnots(), surface.getUMultiplicities(), surface.UDegree),
        (surface.getVKnots(), surface.getVMultiplicities(), surface.VDegree),
    ):
        every = np.repeat(np.array(knots, dtype=float), many)
        at = np.nonzero(every[degree:-degree - 1] < every[degree + 1:-degree])[0]  # (stretches with a length)
        parts.append(at[:, None] + np.arange(degree + 1))
    u, v = parts
    nets = poles[u[:, None, :, None], v[None, :, None, :]].reshape(len(u) * len(v), -1, 3)
    return np.concatenate([nets.min(1), nets.max(1)], axis=1)


class Near:
    """faces: Part faces. padded(face): a box (six numbers) sure to hold any other kind of face, or None."""

    def __init__(self, faces, padded):
        self.faces, rows, first = [], [], []
        for face in faces:
            try:
                boxes = spans(face.Surface)
            except Exception:
                boxes = None
            if boxes is None:
                box = padded(face)
                if box is None:
                    continue
                boxes = np.array([box])
            first.append(sum(map(len, rows)))
            rows.append(boxes)
            self.faces.append(face)
        self.boxes = np.concatenate(rows) if rows else np.zeros((0, 6))
        self.first = np.array(first, dtype=np.int64)

    def bounds(self, point):
        """For each face a distance it cannot be nearer than (a hair less, for the rounding)."""
        if not self.faces:
            return np.zeros(0)
        p = np.array([point.x, point.y, point.z])
        out = np.maximum(np.maximum(self.boxes[:, :3] - p, p - self.boxes[:, 3:]), 0.0)
        return np.maximum(np.sqrt(np.minimum.reduceat((out * out).sum(1), self.first)) - 1e-9, 0.0)

    def distance(self, point):
        """What Part.Compound(faces).distToShape says of the point, from the faces that can be the nearest."""
        import Part

        bounds, vertex, best = self.bounds(point), Part.Vertex(point), float("inf")
        for i in np.argsort(bounds, kind="stable").tolist():
            if bounds[i] >= best:
                break
            best = min(best, self.faces[i].distToShape(vertex)[0])
        return best

    def within(self, point, limit):
        """True when a face is nearer to the point than `limit`: the first one found says so."""
        import Part

        bounds, vertex = self.bounds(point), None
        for i in np.argsort(bounds, kind="stable").tolist():
            if bounds[i] >= limit:
                break
            vertex = vertex or Part.Vertex(point)
            if self.faces[i].distToShape(vertex)[0] < limit:
                return True
        return False


def padded(face):
    """A box sure to hold the face: FreeCAD's own of the face without its triangles, which is never too small, and a
    hair. (That of a drawn face is its triangles': smaller than a round face.)"""
    box = face.copy(False).BoundBox
    if not box.isValid():
        return (-np.inf,) * 3 + (np.inf,) * 3
    more = 1e-6 + 1e-9 * box.DiagonalLength
    return (box.XMin - more, box.YMin - more, box.ZMin - more, box.XMax + more, box.YMax + more, box.ZMax + more)


class Foot:
    """Where on a spline surface points near a drawn face lie. The kernel looks all over the surface for each (0.4 ms);
    this starts from the nearest point of the face's own picture and walks: three steps or so."""

    def __init__(self, face):
        self.surface, self.uv = face.Surface, None
        if type(self.surface).__name__ == "BSplineSurface":
            try:
                self.uv = np.array([tuple(p)[:2] for p in face.getUVNodes()], dtype=float).reshape(-1, 2)
                self.at = np.array([tuple(self.surface.value(u, v)) for u, v in self.uv]).reshape(-1, 3)
                self.range = np.array(self.surface.bounds())
            except Exception:
                self.uv = None

    def parameter(self, point, far):
        """(u, v) of the place under `point`, which lies within `far` of the face; the kernel's own answer where the
        walk does not end near it."""
        if self.uv is not None and len(self.uv):
            p = np.array(tuple(point), dtype=float)
            u, v = self.uv[np.argmin(((self.at - p) ** 2).sum(1))].tolist()
            u0, u1, v0, v1 = self.range.tolist()
            for _ in range(8):
                off = p - np.array(tuple(self.surface.value(u, v)))
                a, b = (np.array(tuple(t)) for t in (self.surface.getDN(u, v, 1, 0), self.surface.getDN(u, v, 0, 1)))
                aa, ab, bb = float(a @ a), float(a @ b), float(b @ b)
                whole = aa * bb - ab * ab
                if whole <= 1e-12 * aa * bb:
                    break  # (a side of no length)
                x, y = float(off @ a), float(off @ b)
                du, dv = (bb * x - ab * y) / whole, (aa * y - ab * x) / whole
                before = u, v
                u, v = min(max(u + du, u0), u1), min(max(v + dv, v0), v1)
                step = ((u - before[0]) ** 2 * aa + (v - before[1]) ** 2 * bb) ** 0.5
                if step < 1e-7:
                    if float(off @ off) ** 0.5 <= far:
                        return u, v
                    break
        return self.surface.parameter(point)
