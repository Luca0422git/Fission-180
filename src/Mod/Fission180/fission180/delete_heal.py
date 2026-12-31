# SPDX-License-Identifier: LGPL-2.1-or-later
"""Delete Face where the neighbours cannot simply be extended to close the gap (outline 9.1).

delete.heal() first lets OpenCASCADE's defeaturing extend the faces round the gap. Where that
cannot close it, Fusion still heals in many cases by making the geometry round the gap meet.
Tried here, in order; the first that gives a valid closed solid without the faces is taken:

1. **Rounds in a network** (one round of a box whose every edge is rounded): the rounds joined
   to it (its corner balls and the rounds they join) are taken off, and all of them but the
   deleted ones are made again (presspull_blends): that edge is sharp, the others stay round.
2. **A flat cap**: the gap's edges lie in one plane (a dome's ball, deleted: the circle on top
   of its cylinder): the plane face they bound closes it.
3. **A cut along the gap's straight edges**: the edges of the faces beside the gap that run
   into it are straight and lie in one plane (a slot's round end, deleted: the ends of its
   flat sides): the part is cut there; only what lay beyond, where the faces were, goes.

4. **Through**: a flat face whose neighbours all run straight back from it, square to it (a
   pocket's floor, one of its walls): the neighbours go on through the part, the face's outline
   is cut through to the other side (G: Fusion opens a pocket through when its floor is deleted).
   Tried before the defeaturing (carried_on).

5. **Run out**: one flat face among flat ones (a pyramid's cut-off tip): moved outward until its
   neighbours meet and nothing is left of it (presspull_planes.run_out).

None when none of these closes the gap: the caller refuses, with the reason.
"""

from . import blend_beside, edge_faces, seam_edges

TOL = 1e-6


def _kind(face):
    return type(face.Surface).__name__


def heal(shape, faces):
    """The solid without `faces`, the gap closed one of the ways above, or None."""
    for way in (_rounds, _flat_cap, _plane_cut, _through, _run_out):
        try:
            healed = way(shape, faces)
        except Exception:
            healed = None
        if healed is not None and _good(shape, healed, faces):
            return healed
    return None


def carried_on(shape, faces):
    """One wall (or the floor) of a pocket or slot, asked before OpenCASCADE's defeaturing: its
    neighbours are carried on through the part until they come out (_through). Defeaturing did that
    or filled the whole pocket, other walls and all, by what stood beside it (a step, a second
    pocket). None when the faces are no such wall."""
    try:
        healed = _through(shape, faces, held=True)
    except Exception:
        return None
    return healed if healed is not None and _good(shape, healed, faces) else None


def _good(shape, healed, faces):
    if healed.isNull() or not healed.isValid() or len(healed.Solids) != len(shape.Solids):
        return False
    if abs(healed.Volume - shape.Volume) < 1e-9 * max(1.0, abs(shape.Volume)):
        return False  # nothing changed
    # none of the deleted faces is left
    for face in faces:
        point = face.CenterOfMass
        for other in healed.Faces:
            if _kind(other) == _kind(face) and other.isInside(point, 1e-6, True):
                try:
                    u, v = other.Surface.parameter(point)
                    if (other.Surface.value(u, v) - point).Length < 1e-6:
                        return False
                except Exception:
                    continue
    return True


# -- 1: rounds in a network ------------------------------------------------------------------
def _rounds(shape, faces):
    from . import presspull_blends as pb

    if not all(pb.is_blend(f) for f in faces):
        return None
    index = pb._Index(shape)
    picked = []
    for face in faces:
        i = index.which(face)
        if i is None:
            return None
        picked.append(i)
    # the rounds joined smoothly to the deleted ones, and the rounds joined to those
    network = list(picked)
    queue = list(picked)
    while queue:
        i = queue.pop()
        for j, edge in index.neighbours(i):
            if j in network or not pb.is_blend(index.faces[j], index.kind(j)):
                continue
            if pb.smooth(index.faces[i], index.faces[j], edge):
                network.append(j)
                queue.append(j)
    records = []
    for i in network:
        if i in picked or index.kind(i) == "Sphere":
            continue  # deleted (made sharp), or a corner ball (comes back with its rounds)
        supports = pb._supports(index, i, network)
        if len(supports) != 2:
            return None
        records.append(
            (
                pb.radius(index.faces[i]),
                index.faces[supports[0]],
                index.faces[supports[1]],
                index.faces[i].BoundBox,
            )
        )
    sharp = shape.defeaturing([index.faces[i] for i in network])
    if sharp.isNull() or not sharp.isValid():
        return None
    sharp_index = pb._Index(sharp)
    found = []
    for rad, a, b, box in records:
        sa = pb._find(sharp_index, a, _inner(a))
        sb = pb._find(sharp_index, b, _inner(b))
        if sa is None or sb is None:
            return None
        found.append((rad, sa, sb, box))
    result = sharp
    groups = {}
    for record in found:
        groups.setdefault(round(record[0], 9), []).append(record)
    for key in sorted(groups):
        edges = pb._edges_to_round(result, groups[key], [], 0.0)
        if not edges:
            return None
        result = blend_beside.round_edges(result, edges, groups[key][0][0])
        from . import merge_faces

        result = merge_faces.refined(result)
    return result


def _inner(face):
    from . import presspull_core as core

    return core._inner_point(face)


# -- 2 and 3: the gap ------------------------------------------------------------------------
def _gap(shape, faces):
    """The faces that stay, and the edges round the gap (an edge of only one of them that is
    not a seam or a point)."""
    import Part

    rest = [f for f in shape.Faces if not any(f.isSame(g) for g in faces)]
    shell = Part.Shell(rest)
    free = []
    sides = edge_faces.EdgeFaces(shell)
    for edge in shell.Edges:
        if edge.Length < TOL:
            continue
        owners = sides.faces(edge)
        if len(owners) != 1:
            continue
        if seam_edges.is_seam(edge, owners[0]):
            continue  # a cylinder's seam: inside its own face, not round the gap
        free.append(edge)
    return rest, free


def _close(rest, patch):
    import Part

    shell = Part.Shell(rest + [patch])
    shell.sewShape()
    shells = [shell] if shell.ShapeType == "Shell" else shell.Shells
    if len(shells) != 1 or not shells[0].isClosed():
        return None
    solid = Part.Solid(shells[0])
    if solid.Volume < 0:
        solid.reverse()
    from . import merge_faces

    return merge_faces.refined(solid)


def _flat_cap(shape, faces):
    import Part

    rest, free = _gap(shape, faces)
    if not free:
        return None
    wire = Part.Wire(Part.__sortEdges__(free))
    if not wire.isClosed():
        return None
    try:
        patch = Part.Face(wire)  # planar only: raises for a gap that is not flat
    except Exception:
        return None
    if _kind(patch) != "Plane":
        return None
    return _close(rest, patch)


def _plane_cut(shape, faces):
    """The part cut by the plane through the gap's straight edges (all in one plane); the side
    away from the deleted faces is kept. Only what lay where the faces were may go."""
    import FreeCAD as App
    import Part

    _rest, free = _gap(shape, faces)
    lines = [e for e in free if type(e.Curve).__name__ in ("Line", "LineSegment")]
    if len(lines) < 2:
        return None
    points = [v.Point for e in lines for v in e.Vertexes]
    origin = points[0]
    direction = lines[0].Vertexes[-1].Point - lines[0].Vertexes[0].Point
    normal = None
    for p in points[1:]:
        n = direction.cross(p - origin)
        if n.Length > 1e-6:
            normal = n.normalize()
            break
    if normal is None:
        return None
    if any(abs((p - origin).dot(normal)) > 1e-6 for p in points):
        return None  # the straight edges are not in one plane
    gone_side = sum((f.CenterOfMass - origin).dot(normal) for f in faces)
    if abs(gone_side) < 1e-9:
        return None
    if gone_side < 0:
        normal = -normal
    size = 4.0 * max(1.0, shape.BoundBox.DiagonalLength)
    # a box on the far side (where the faces are), made where it goes and then placed
    box = Part.makeBox(2 * size, 2 * size, size, App.Vector(-size, -size, 0))
    box.Placement = App.Placement(origin, App.Rotation(App.Vector(0, 0, 1), normal))
    removed = shape.common(box)
    # only what lay where the deleted faces were: inside their box
    reach = App.BoundBox()
    for f in faces:
        reach.add(f.BoundBox)
    reach.enlarge(1e-6 * max(1.0, reach.DiagonalLength) + 1e-6)
    if removed.isNull() or not removed.Solids or not reach.isInside(removed.BoundBox):
        return None
    from . import merge_faces

    return merge_faces.refined(shape.cut(box))


def _run_out(shape, faces):
    from . import merge_faces, presspull_planes

    if len(faces) != 1 or _kind(faces[0]) != "Plane":
        return None
    out = presspull_planes.run_out(shape, faces[0])
    return None if out is None else merge_faces.refined(out)


def _is_held(inner, count):
    """True when a face stands between two flat neighbours that look at each other (a pocket's
    wall between its side walls), or has neighbours going up all round (a round pocket's floor).
    inner: (point, neighbour) for every edge of the face's outer outline where the neighbour goes
    up from the face; count: how many edges that outline has. What stands ON the face (a boss on
    a plate's top) does not hold it."""
    if inner and len(inner) == count:
        return True
    flat = [
        (point, other.normalAt(*other.Surface.parameter(point)))
        for point, other in inner
        if _kind(other) == "Plane"
    ]
    return any(
        a.dot(b) < -1.0 + 1e-9 and (q - p).dot(a) > 1e-6
        for i, (p, a) in enumerate(flat)
        for q, b in flat[i + 1 :]
    )


def _through(shape, faces, held=False):
    """A flat face (or flat faces on one plane) whose neighbours are all square to it: the
    outline is cut straight through the part, away from the face's outside. held: only a face
    that stands between two walls (_is_held), wherever its other neighbours lie."""
    if not all(_kind(f) == "Plane" for f in faces):
        return None
    normal = faces[0].normalAt(*faces[0].Surface.parameter(faces[0].CenterOfMass))
    for f in faces[1:]:
        n = f.normalAt(*f.Surface.parameter(f.CenterOfMass))
        if n.dot(normal) < 1.0 - 1e-9:
            return None
    gone = set(id(f) for f in faces)
    sides = edge_faces.of(shape)
    inner, count = [], 0
    for face in faces:
        outline = face.OuterWire.Edges if held else ()
        count += len(outline)
        for edge in face.Edges:
            for other in sides.faces(edge):
                if id(other) in gone or any(other.isSame(f) for f in faces):
                    continue
                # a neighbour runs straight back: along the normal at the shared edge
                mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                u, v = other.Surface.parameter(mid)
                if abs(other.normalAt(u, v).dot(normal)) > 1e-9:
                    return None
                if held:
                    up = mid + normal * min(0.01, 0.01 * edge.Length)
                    if any(edge.isSame(e) for e in outline) and other.isInside(up, 1e-6, True):
                        inner.append((mid, other))
                    continue
                # ... and back, out of the floor, the way the face looks: a box's top face
                # has its walls square to it too, but they go down into the part (its top
                # face was cut through the whole box, bodies_delete C, CI 2026-12-18)
                if (other.CenterOfMass - mid).dot(normal) <= 1e-6:
                    return None
    if held and not _is_held(inner, count):
        return None
    size = 2.0 * max(1.0, shape.BoundBox.DiagonalLength)
    tool = None
    for face in faces:
        prism = face.extrude(normal * -size)
        tool = prism if tool is None else tool.fuse(prism)
    out = shape.cut(tool)
    if out.isNull() or not out.Solids:
        return None
    from . import merge_faces

    return merge_faces.refined(out)
