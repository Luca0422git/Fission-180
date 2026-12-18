# SPDX-License-Identifier: LGPL-2.1-or-later
"""Merge faces of a solid that lie on the same freeform surface (outline 9.1).

OpenCASCADE's removeSplitter (ShapeUpgrade_UnifySameDomain) merges two faces only when it
knows their surfaces are the same: planes, cylinders and the like by their numbers, anything
else only when it is the very same surface object. FreeCAD hands out a copy of a surface every
time one is read, so a face cut along a copy (a freeform side wall that a Press Pull continued
upward) stays two faces with a seam between them, though both lie on one surface.

Here faces next to each other are compared by their geometry: points and normals of each,
sampled, must lie on the other's surface (both ways). Each group of such faces is made again
as one face on one of their surfaces, bounded by the group's outer edges (the very edges of
the solid, so the faces round it still share them), and the solid is put together again. The
result is only taken when it is a valid closed solid of the same volume; otherwise the shape
comes back as it was.
"""

TOL = 1e-6
_ANALYTIC = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")  # removeSplitter merges these


def _kind(face):
    return type(face.Surface).__name__


def _samples(face, count=3):
    u0, u1, v0, v1 = face.ParameterRange
    out = []
    for i in range(1, count + 1):
        for j in range(1, count + 1):
            u = u0 + (u1 - u0) * i / (count + 1)
            v = v0 + (v1 - v0) * j / (count + 1)
            out.append((face.valueAt(u, v), face.normalAt(u, v)))
    return out


def _on(face, samples, tol):
    """True if every sample (point, normal) lies on `face`'s surface with the same normal."""
    surf = face.Surface
    for point, normal in samples:
        try:
            u, v = surf.parameter(point)
            if (surf.value(u, v) - point).Length > tol:
                return False
            if face.normalAt(u, v).dot(normal) < 1.0 - 1e-6:
                return False
        except Exception:
            return False
    return True


def same_geometry(a, b, tol=TOL):
    """True if faces a and b lie on one surface, facing the same way (sampled both ways)."""
    return _on(a, _samples(b), tol) and _on(b, _samples(a), tol)


def _groups(faces, tol):
    """Groups (index lists, two or more) of adjacent freeform faces on one surface. Only
    freeform faces are compared, first by their boxes, then by their edges (isSame: edge
    hash codes were not the same from one reading of a face's edges to the next)."""
    kinds = [_kind(f) for f in faces]
    free = [i for i in range(len(faces)) if kinds[i] not in _ANALYTIC]
    if len(free) < 2:
        return []
    boxes = {}
    edges = {}
    for i in free:
        box = faces[i].BoundBox
        box.enlarge(1e-6)
        boxes[i] = box
        edges[i] = faces[i].Edges
    parent = {i: i for i in free}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    found = False
    for n, i in enumerate(free):
        for j in free[n + 1 :]:
            if root(i) == root(j) or not boxes[i].intersect(boxes[j]):
                continue
            if not any(e.isSame(x) for e in edges[i] for x in edges[j]):
                continue
            if same_geometry(faces[i], faces[j], tol):
                parent[root(j)] = root(i)
                found = True
    if not found:
        return []
    groups = {}
    for i in free:
        groups.setdefault(root(i), []).append(i)
    return [g for g in groups.values() if len(g) > 1]


def _merged(faces):
    """One face on the first face's surface, bounded by the edges the faces do not share."""
    import Part

    all_edges = [e for f in faces for e in f.Edges]
    outer = []
    for e in all_edges:
        if sum(1 for x in all_edges if x.isSame(e)) == 1:
            outer.append(e)
    wires = Part.__sortEdges__(outer)
    wire = Part.Wire(wires)
    if not wire.isClosed():
        return None
    face = Part.Face(faces[0].Surface, wire)
    face.validate()  # (the curves of the edges on this surface; without it the face is empty)
    if not face.isValid():
        return None
    area = sum(f.Area for f in faces)
    if abs(face.Area - area) > 1e-6 * max(1.0, area):
        return None
    return face


def merge(shape, tol=TOL):
    """`shape` (one solid) with adjacent faces on one freeform surface merged, or `shape` itself
    when there are none or the merge does not give a valid solid of the same volume."""
    import Part

    try:
        if len(shape.Solids) != 1 or len(shape.Shells) != 1:
            return shape
        faces = shape.Faces
        groups = _groups(faces, tol)
        if not groups:
            return shape
        gone = set()
        new_faces = []
        for group in groups:
            face = _merged([faces[i] for i in group])
            if face is None:
                continue
            gone.update(group)
            new_faces.append(face)
        if not new_faces:
            return shape
        kept = [f for i, f in enumerate(faces) if i not in gone] + new_faces
        shell = Part.Shell(kept)
        if not shell.isClosed():
            # validate() gives the new faces copies of their edges: sewn to their neighbours'
            shell.sewShape()
            shells = shell.Shells if shell.ShapeType != "Shell" else [shell]
            if len(shells) != 1 or not shells[0].isClosed():
                return shape
            shell = shells[0]
        solid = Part.Solid(shell)
        if solid.Volume < 0:
            solid.reverse()
        if not solid.isValid():
            solid.fix(1e-7, 1e-7, 1e-7)
        if not solid.isValid():
            return shape
        if abs(solid.Volume - shape.Volume) > 1e-5 * max(1.0, abs(shape.Volume)):
            return shape
        return solid
    except Exception:
        return shape
