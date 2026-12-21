# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull / Offset Face of flat faces among flat neighbours: the faces' planes moved,
every neighbour extended or trimmed to meet them, as Fusion's Offset Face does.

The general way (presspull_core._move) fuses or cuts a slab per face and then removes the
"steps" the slabs leave with OpenCASCADE's defeaturing. On a polyhedron that went wrong
(report 2026-12-20, issue 2): the 70 faces of a display-stack envelope offset by 0.2 mm came
back with 161 faces, a 0.2 x 0.2 mm step along every convex edge and slivers of 0.0014 mm2;
on a box with a corner cut off, pulling one face next to the cut filled the cut in (the
defeaturing extended the other neighbours over the slanted face). Here instead:

  * every face of the solid, one distance: OpenCASCADE's offset of the whole solid with
    sharp corners (BRepOffsetAPI_MakeOffsetShape, join Intersection): the same faces, moved;
  * flat faces whose neighbours are flat too (straight edges; the rest of the part may be
    anything): each corner of a moved face goes where the planes of its faces meet once
    moved (a corner of three faces, or of more whose planes still meet in one point); the
    faces with a moved corner are made again through their corners, and all are sewn.

None (the general way then) when that does not apply: a curved face or edge, a corner whose
planes no longer meet in one point (a pyramid's top), a face turned over or a solid that is
not valid (the distance is larger than a face). No GUI; needs FreeCAD's Part module.
"""

import FreeCAD as App

TOL = 1e-7


def press_pull(base, faces, distance):
    """`base` (one solid) with `faces` (faces of it) moved by `distance` mm along their
    outward normals, or None when neither way here applies."""
    if abs(distance) < TOL or len(base.Solids) != 1 or not faces:
        return None
    solid = base.Solids[0]
    index = _indexes(solid, faces)
    if index is None:
        return None
    if len(index) == len(solid.Faces):
        found = solid_offset(solid, distance)
        if found is not None:
            return found
    return move_planes(solid, index, distance)


def _indexes(solid, faces):
    found = set()
    all_faces = solid.Faces
    for face in faces:
        hits = [i for i, f in enumerate(all_faces) if f.isSame(face)]
        if len(hits) != 1:
            return None
        found.add(hits[0])
    return found


def _outward(face):
    """The face's normal on the solid's outside (FreeCAD's normalAt follows the face's
    orientation)."""
    return face.normalAt(*_middle(face))


def _middle(face):
    u0, u1, v0, v1 = face.ParameterRange
    return (u0 + u1) / 2.0, (v0 + v1) / 2.0


def _plausible(base, result, area, distance):
    """A pull adds about the faces' area times the distance, a push takes it away: the
    corners add or take a little more, never the other way round or many times as much."""
    change = result.Volume - base.Volume
    expected = area * distance
    if change * distance <= 0:
        return False
    return abs(change) <= 4.0 * abs(expected) + 1e-6 * max(1.0, abs(base.Volume))


def solid_offset(solid, distance):
    """Every face of `solid` moved by `distance`, sharp corners: the solid's offset."""
    from . import shelling

    try:
        # (through Shell's guard: some parts crash FreeCAD here, shelling._meets_twice)
        out = shelling._kernel_offset(solid, distance, 2)
    except Exception:
        return None
    if out.isNull() or len(out.Solids) != 1:
        return None
    out = out.Solids[0]
    if not out.isValid() or len(out.Faces) != len(solid.Faces):
        return None
    if not _plausible(solid, out, solid.Area, distance):
        return None
    return out


def _corner(planes, point):
    """Where the planes [(normal, offset)] meet, or None when they do not meet in one
    point near enough (several planes of one corner that a move pulled apart)."""
    pick = []
    for n, d in planes:
        if not pick:
            pick.append((n, d))
        elif len(pick) == 1 and n.cross(pick[0][0]).Length > 1e-6:
            pick.append((n, d))
        elif len(pick) == 2 and abs(n.dot(pick[0][0].cross(pick[1][0]))) > 1e-6:
            pick.append((n, d))
            break
    if len(pick) < 3:
        return None
    (n1, d1), (n2, d2), (n3, d3) = pick
    det = n1.dot(n2.cross(n3))
    x = (n2.cross(n3) * d1 + n3.cross(n1) * d2 + n1.cross(n2) * d3) * (1.0 / det)
    scale = max(1.0, point.Length)
    if any(abs(n.dot(x) - d) > 1e-7 * scale for n, d in planes):
        return None
    return x


def move_planes(solid, moved, distance):
    """`solid` with the faces numbered in `moved` moved by `distance`, or None. The moved
    faces and every face that shares a corner with them must be flat with straight edges;
    the rest of the part may be anything (it is kept as it is)."""
    faces = solid.Faces
    vertexes = solid.Vertexes
    buckets = {}  # hash -> [vertex numbers]: isSame vertexes share a hash
    for k, vertex in enumerate(vertexes):
        buckets.setdefault(vertex.hashCode(), []).append(k)

    def number(vertex):
        for k in buckets.get(vertex.hashCode(), ()):
            if vertex.isSame(vertexes[k]):
                return k
        raise LookupError("corner")

    around = {}  # vertex number -> the faces it is a corner of
    for i, face in enumerate(faces):
        for vertex in face.Vertexes:
            around.setdefault(number(vertex), set()).add(i)
    moving = {number(v) for i in moved for v in faces[i].Vertexes}
    touched = set()
    for k in moving:
        touched |= around[k]
    planes = {}
    for i in touched:
        face = faces[i]
        if face.Surface.TypeId != "Part::GeomPlane":
            return None
        if any(type(e.Curve).__name__ != "Line" for e in face.Edges):
            return None
        n = _outward(face)
        planes[i] = (n, n.dot(face.Vertexes[0].Point) + (distance if i in moved else 0.0))
    corners = {}  # vertex number -> where it goes, for the corners of the moved faces
    for k in moving:
        point = _corner([planes[i] for i in sorted(around[k])], vertexes[k].Point)
        if point is None:
            return None
        corners[k] = point
    return _rebuilt(solid, faces, vertexes, number, corners, touched, moved, distance)


def _rebuilt(solid, faces, vertexes, number, corners, touched, moved, distance):
    """The solid made again with its corners moved (`corners`): the faces that have a moved
    corner made anew through their corners, the others kept, all sewn."""
    import Part

    made = []
    try:
        for i, face in enumerate(faces):
            if i not in touched:
                made.append(face)  # (nothing of it moves: kept as it is)
                continue
            outer = face.OuterWire
            loops = [[number(v) for v in w.OrderedVertexes]
                     for w in [outer] + [w for w in face.Wires if not w.isSame(outer)]]
            if not any(k in corners for loop in loops for k in loop):
                made.append(face)  # (nothing of it moves: kept as it is)
                continue
            wires = []
            for loop in loops:
                old = [vertexes[k].Point for k in loop]
                new = [corners.get(k, old[j]) for j, k in enumerate(loop)]
                if len(new) < 3 or _winding(old).dot(_winding(new)) <= 0:
                    return None  # (a face turned over: an edge shrank past nothing)
                wires.append(Part.makePolygon(new + [new[0]]))
            new_face = Part.Face(wires)  # (the outline first, then the holes)
            if new_face.Area < 1e-9:
                return None
            made.append(new_face)
        shell = Part.Shell(made)
        shell.sewShape()
        shells = shell.Shells
        if len(shells) != 1 or not shells[0].isClosed():
            return None
        out = Part.Solid(shells[0])
        if out.Volume < 0:
            out.reverse()
    except Exception:
        return None
    if len(out.Faces) != len(faces):
        return None  # (valid or not: presspull_core.check_result says, as for every result)
    area = sum(faces[i].Area for i in moved)
    if not _plausible(solid, out, area, distance):
        return None
    return out


def _winding(points):
    """The polygon's normal times twice its area (Newell): which way round it runs."""
    n = App.Vector()
    for a, b in zip(points, points[1:] + points[:1]):
        n += App.Vector((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y))
    return n
