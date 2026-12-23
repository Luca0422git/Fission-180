# SPDX-License-Identifier: LGPL-2.1-or-later
"""Mesh bodies in a Section Analysis: Fusion cuts them too (Autodesk help, "Shell a mesh body":
Section Analysis shows the inside of a hollowed mesh). No Qt code. A closed mesh gets cut faces
and hatch like a solid; an open one (a scan with holes) is cut without them: it has no inside.

The cut is followed from triangle to triangle over their shared edges, so its outlines close
exactly; which side is the inside is counted (odd = inside), so hollows stay open."""

import FreeCAD as App
import numpy as np

V = App.Vector


class MeshBody:
    """The triangles of a mesh body where it stands, used by the section like a solid's shape
    (isNull, isEqual, BoundBox, Solids)."""

    def __init__(self, obj):
        from . import insert, measure_mesh, mesh

        kernel = insert.kernel_copy(obj)
        place = mesh.global_placement(obj)
        self.key = _key(obj, place)
        self.points, self.facets = measure_mesh.placed(kernel, place)
        self.Solids = [self] if len(self.facets) and mesh.is_closed(kernel) else []

    @property
    def BoundBox(self):
        if not len(self.points):
            return App.BoundBox()
        low, high = self.points.min(axis=0), self.points.max(axis=0)
        return App.BoundBox(*[float(x) for x in (*low, *high)])

    def isNull(self):
        return not len(self.facets)

    def isEqual(self, other):
        return isinstance(other, MeshBody) and other.key == self.key

    def outlines(self, place):
        """The closed outlines of the cut, in the cut plane's own coordinates [(n, 2)]."""
        turn, base = _axes(place)
        local = (self.points - base) @ turn
        return outlines(local, self.facets)

    def caps(self, place):
        """The cut faces, [] when the plane misses it or the mesh is open."""
        return cap_faces(self.outlines(place), place) if self.Solids else []


def _key(obj, place):
    from . import mesh

    m = obj.Mesh
    # (the count of its changes; without the window's watch, what is measured of it: that took
    # a second at every look at a mesh of millions of triangles)
    state = mesh._mesh_state(obj) or (round(m.Area, 9), round(m.Volume, 9))
    return (
        obj.Document.Name,
        obj.Name,
        m.CountPoints,
        m.CountFacets,
        state,
        tuple(m.BoundBox.Center),
        tuple(place.Base),
        tuple(place.Rotation.Q),
    )


_KEPT = {}  # (document, object) -> its last MeshBody: reading the triangles is the slow part


def of(obj):
    from . import mesh

    name = (obj.Document.Name, obj.Name)
    found = _KEPT.get(name)
    if found is None or found.key != _key(obj, mesh.global_placement(obj)):
        found = MeshBody(obj)
        while len(_KEPT) >= 32:
            _KEPT.pop(next(iter(_KEPT)))
        _KEPT[name] = found
    return found


def _axes(place):
    turn = np.array([tuple(place.Rotation.multVec(a)) for a in (V(1, 0, 0), V(0, 1, 0), V(0, 0, 1))])
    return turn.T, np.array(tuple(place.Base))


def outlines(points, facets):
    """The closed outlines where triangles meet the plane z = 0: [(n, 2) array]. A corner
    lying in the plane counts as just above it (on the side cut away), so every triangle is
    crossed twice or not at all, and a flat side lying in the cut shows whole or not at all."""
    if not len(facets):
        return []
    points = points.copy()
    points[np.abs(points[:, 2]) < 1e-7 * max(1.0, float(np.abs(points).max())), 2] = 0.0
    above = points[:, 2] >= 0.0
    side = above[facets]
    count = side.sum(axis=1)
    cut = facets[(count == 1) | (count == 2)]
    follow = {}
    for a, b, c in cut.tolist():
        crossed = []
        for i, j in ((a, b), (b, c), (c, a)):
            if above[i] != above[j]:
                crossed.append((i, j) if i < j else (j, i))
        follow.setdefault(crossed[0], []).append(crossed[1])
        follow.setdefault(crossed[1], []).append(crossed[0])
    found = []
    while follow:
        start = next(iter(follow))
        loop = [start]
        here = start
        while True:
            ways = follow.get(here)
            if not ways:
                follow.pop(here, None)
                break
            there = ways.pop()
            if not ways:
                del follow[here]
            back = follow.get(there)
            if back is not None:
                if here in back:
                    back.remove(here)
                if not back:
                    del follow[there]
            if there == start:
                break
            loop.append(there)
            here = there
        ends = np.array(loop)
        p, q = points[ends[:, 0]], points[ends[:, 1]]
        w = p[:, 2] / (p[:, 2] - q[:, 2])
        xy = p[:, :2] + (q[:, :2] - p[:, :2]) * w[:, None]
        apart = np.sqrt(((xy - np.roll(xy, 1, axis=0)) ** 2).sum(axis=1)) > 1e-6
        xy = xy[apart]
        if len(xy) >= 3:
            found.append(xy)
    return found


def cap_faces(loops, place):
    """Flat faces inside the outlines (a hollow's outline is a hole)."""
    faces = _nested_faces(loops, place)
    return _found_faces(loops, place) if faces is None else faces


def _nested_faces(loops, place):
    """The cut faces made region by region, each with its holes (a cut through a lattice has hundreds:
    FreeCAD's face maker, which finds by itself what lies in what, took a minute for 326); None when a
    region does not come to its area that way."""
    from . import mesh, mesh_core

    loops = [xy for xy in ([(float(x), float(y)) for x, y in loop] for loop in loops)
             if abs(mesh_core.signed_area_2d(xy)) > 1e-9]
    faces = []
    for outer, holes in mesh_core.nest_loops_2d(loops):
        face = mesh._region_face([loops[k] for k in (outer, *holes)])
        if face is None:
            return None
        face.transformShape(place.toMatrix(), False)
        faces.append(face)
    return faces


def _found_faces(loops, place):
    """The same by FreeCAD's face maker."""
    import Part

    wires = []
    for xy in loops:
        corners = [place.multVec(V(float(x), float(y), 0.0)) for x, y in xy]
        try:
            wires.append(Part.makePolygon(corners + corners[:1]))
        except Exception:
            continue
    if not wires:
        return []
    try:
        made = Part.makeFace(wires, "Part::FaceMakerBullseye")
    except Exception:
        return []
    return [f for f in made.Faces if f.Area > 1e-9]
