# SPDX-License-Identifier: LGPL-2.1-or-later
"""A blend whose edge ends on the end face of a tube or rod, built where OpenCASCADE gives up.
No Qt.

The Tesla Turbine's inlet (the book, project 13): a tube joined on top of the round housing
starts in the middle of the housing's top, so the edge where the two meet ends on the tube's
own end face, a sliver of it that stands only 3.2 mm above the housing. A round of 6.35 mm
(the book's 0.25 in) is wider than that sliver at the end: OpenCASCADE's one run has no face
to end the round on and gives up ("command not done"), at almost every size (it built only
0.16 to 0.2 and 1.13 to 2.68 mm, by chance, and a part that differs in the last digits builds
other sizes: the round "sometimes built after the design was reopened"). The same part
built clean from primitives fails the same way; the tube made longer past its end, the round
builds at once at any size.

Fusion ends such a round flush with the plane of the end face. That is what this builds,
the first of these ways that gives a sound solid:

  the surfaces alone   (the picked edges all lie between the tube and one other cylinder:
              the housing) the tube's cylinder passed right through the other's, both whole
              solids with nothing else, is blended along the whole of their junction
              (OpenCASCADE builds that at every size tried, in a tenth of a second); the
              blend's fill (or what it takes away) on the near side of the end face's plane,
              next to the picked edges, is added to the part (or cut from it). First with
              the two cylinders' seams turned away from the junction (the round is then one
              face), then where OpenCASCADE puts them (the round can come in two faces: the
              housing built by sketches, whose round with the seams turned was not clean).
  longer      (any face the tube leaves) the tube's cylinder is made longer past its end
              face, right through the part: the edge goes on on the far side, along the same
              two surfaces. OpenCASCADE's one run builds the round there along the picked
              edge and the edges it goes on into; everything on the far side of the end
              face's plane, near the tube (within its radius plus twice the blend's size), is
              cut away and the part as it was there put back. (Slower: OpenCASCADE took 11 s
              to give up on one part here.)

Where both build, they give the same solid (the Tesla housing: 0.0 mm3 apart), and where
OpenCASCADE's own one run builds the round on the part (10 mm), that very solid too. Faces
the cut back split are merged again with OpenCASCADE's UnifySameDomain, only where it takes
away nothing but edges between two faces on one surface and makes no sliver (merge_faces:
FreeCAD's removeSplitter left a sliver edge on the housing built clean); a part that OpenCASCADE's check of booleans finds nothing wrong
with gets a result it finds nothing wrong with.

Every step is plain geometry and does not depend on what was tried before, so the same
part gives the same solid every time (a fresh run, after reopening). The result is kept
only when it is one valid solid that fillet_robust.sound() finds nothing wrong with;
anything else (another kind of face at the end, a hole's wall instead of a tube, a variable
round, an edge that does not go on on the far side): None, and the caller refuses as before.

fillet_robust._retry() asks it after the kernel's one run failed, before its other routes:
blends the one run builds are never built here.
"""

import math

TOL = 1e-6
ON = 1e-5  # mm: a carried edge lies on the original within this
CROSS = math.sin(
    math.radians(5.0)
)  # the tube's axis must cross its end face's plane at least this much
SMOOTH = math.cos(math.radians(1.0))  # edges that run on into each other within this angle


def _unit(vector):
    length = vector.Length
    if length < 1e-12:
        return None
    return vector * (1.0 / length)


def _faces_at(shape, point, own):
    """The faces of `shape` with a vertex at `point`, without the faces in `own`."""
    found = []
    for face in shape.Faces:
        if any(face.isSame(o) for o in own):
            continue
        try:
            if any((v.Point - point).Length < TOL * 10 for v in face.Vertexes):
                found.append(face)
        except Exception:
            continue
    return found


def _normal(face, point):
    try:
        u, v = face.Surface.parameter(point)
        return _unit(face.normalAt(u, v))
    except Exception:
        return None


def _is_tube(face):
    """True when `face` is the outside of a cylinder with the material inside it (a rod or a
    tube's outside, not a hole's wall)."""
    import Part

    if not isinstance(getattr(face, "Surface", None), Part.Cylinder):
        return False
    surface = face.Surface
    try:
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        point = face.valueAt(u, v)
        normal = _unit(face.normalAt(u, v))
        axis = _unit(surface.Axis)
        if normal is None or axis is None:
            return False
        offset = point - surface.Center
        radial = _unit(offset - axis * offset.dot(axis))
        return radial is not None and normal.dot(radial) > 0.5
    except Exception:
        return False


def _tube_end(shape, edge, faces, point):
    """(tube face, end face, outward normal of the end face) where `edge` ends at `point` on
    the flat end face of the tube that is one of its `faces`; None otherwise."""
    import Part

    ends = _faces_at(shape, point, faces)
    if len(ends) != 1 or not isinstance(ends[0].Surface, Part.Plane):
        return None
    end = ends[0]
    normal = _normal(end, point)
    if normal is None:
        return None
    tubes = []
    for face in faces:
        if not _is_tube(face):
            continue
        # (the end face bounds the tube: they share an edge)
        if not any(e.isSame(f) for e in face.Edges for f in end.Edges):
            continue
        axis = _unit(face.Surface.Axis)
        if axis is None or abs(axis.dot(normal)) < CROSS:
            continue
        tubes.append(face)
    if len(tubes) != 1:
        return None
    return tubes[0], end, normal


def _ends_of(shape, items):
    """The tube ends the picked edges run out on: [(tube face, end face, outward normal,
    a point of the plane)], one per end face; [] when there is none."""
    from . import blend

    found = []
    every = shape.Edges
    for index, _a, _b in items:
        try:
            edge = every[index - 1]
        except Exception:
            continue
        if edge.isClosed():
            continue
        faces = blend.faces_of(shape, edge)
        if len(faces) != 2:
            continue
        for vertex in (edge.Vertexes[0], edge.Vertexes[-1]):
            end = _tube_end(shape, edge, faces, vertex.Point)
            if end is None:
                continue
            if any(end[1].isSame(known[1]) for known in found):
                continue
            found.append(end + (vertex.Point,))
    return found


def _far_side(point, normal, size):
    """A block of side `size` on the side of the plane through `point` that `normal` points
    to."""
    import FreeCAD as App
    import Part

    box = Part.makeBox(size, size, size, App.Vector(-size / 2.0, -size / 2.0, 0.0))
    box.Placement = App.Placement(point, App.Rotation(App.Vector(0, 0, 1), normal))
    return box


def _longer(tube, normal, point, reach):
    """The tube's cylinder past its end face: a solid cylinder of its radius from a hair
    inside the end face's plane to `reach` beyond it, cut at that plane."""
    import Part

    surface = tube.Surface
    axis = _unit(surface.Axis)
    out = axis if axis.dot(normal) > 0 else axis * -1.0
    # where the axis crosses the plane of the end face
    t = (point - surface.Center).dot(normal) / axis.dot(normal)
    on_plane = surface.Center + axis * t
    slant = abs(out.dot(normal))
    behind = surface.Radius / slant + 1.0  # (an end face at a slant: the whole section)
    solid = Part.makeCylinder(surface.Radius, reach + behind, on_plane - out * behind, out)
    return solid.common(_far_side(point, normal, 4.0 * reach)), on_plane, out


def _near_tube(tube, on_plane, out, normal, point, radius, reach):
    """Where the extra material lies: past the end face's plane, within `radius` of the
    tube's axis."""
    import Part

    slant = abs(out.dot(normal))
    behind = radius / slant + 1.0
    solid = Part.makeCylinder(radius, reach + behind, on_plane - out * behind, out)
    return solid.common(_far_side(point, normal, 4.0 * reach))


def _key(face):
    from . import fillet_robust

    return fillet_robust._surface_key(face)


def _same_pair(faces, keys):
    if len(faces) != 2:
        return False
    got = sorted(str(_key(f)) for f in faces)
    return got == keys


def _end_tangent(edge, point):
    """The edge's direction at its end `point`, pointing into the edge."""
    first, last = edge.FirstParameter, edge.LastParameter
    at_first = (edge.valueAt(first) - point).Length <= (edge.valueAt(last) - point).Length
    tangent = edge.tangentAt(first if at_first else last)
    return _unit(tangent if at_first else tangent * -1.0)


def _beyond(edge, planes):
    """True when the middle of `edge` lies past one of the end faces' planes ((point,
    outward normal) pairs): where the part was made longer."""
    try:
        middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
    except Exception:
        return False
    return any((middle - point).dot(normal) > TOL for point, normal in planes)


def _goes_on(wider, start, keys, planes=None):
    """The edges of `wider` that the edges `start` (indexes) run on into smoothly, along the
    same two surfaces (`keys`), followed from vertex to vertex: indexes, `start` first."""
    from . import blend, edge_faces

    every = wider.Edges
    chain, todo = list(start), list(start)
    while todo:
        current = every[todo.pop() - 1]
        for vertex in current.Vertexes:
            here = _end_tangent(current, vertex.Point)
            try:
                neighbours = edge_faces.around(wider, vertex, "Edge")
            except Exception:
                continue
            for other in neighbours:
                if other.isSame(current):
                    continue
                index = next((i for i, e in enumerate(every, 1) if e.isSame(other)), 0)
                if not index or index in chain:
                    continue
                if not _same_pair(blend.faces_of(wider, other), keys):
                    continue
                if planes is not None and not _beyond(other, planes):
                    continue  # (on the part itself, not picked: not rounded)
                there = _end_tangent(other, vertex.Point)
                if here is None or there is None or -here.dot(there) < SMOOTH:
                    continue
                chain.append(index)
                todo.append(index)
    return chain


def _refined(result):
    """`result` with the faces the cut back split merged again (the housing's face cut
    around the tube): OpenCASCADE's UnifySameDomain first (FreeCAD's removeSplitter left a
    sliver edge on the same housing built clean, and the next boolean with the part found
    nothing in it), removeSplitter where UnifySameDomain gives up ("Courbes non jointives" on
    the clean housing's fused copy), each kept only where it keeps every crease and makes no
    sliver (merge_faces)."""
    from . import merge_faces

    return merge_faces.refined(result, order=("unify", "splitter"), what="the round's cut back")  # no-tr (the log)


def _clean(shape):
    """True when OpenCASCADE's check of booleans finds nothing wrong with `shape`."""
    try:
        from .bop_check import bop_check

        bop_check(shape)  # (minutes on a one-face thread's faces)
        return True
    except Exception:
        return False


_MEMO = []  # (shape, key, result or None): the last few blends, newest first
_KEEP = 6


def build(kind, shape, items, tag, once):
    """_build(), remembered for the last few blends: the dialog's preview, its step and OK
    ask for the same one, and _retry and _group (fillet_robust) both try this route."""
    # (not the tag: it only names the faces of a run with several sizes, and this builds one
    # size; the dialog's check and the step it makes pass different tags for one blend)
    key = (kind, tuple((int(i), round(a, 12), round(b, 12)) for i, a, b in items))
    for i, (known_shape, known_key, result) in enumerate(_MEMO):
        try:
            if known_key == key and known_shape.isSame(shape):
                _MEMO.insert(0, _MEMO.pop(i))
                return result
        except Exception:
            continue
    result = _build(kind, shape, items, tag, once)
    _MEMO.insert(0, (shape, key, result))
    del _MEMO[_KEEP:]
    return result


def _build(kind, shape, items, tag, once):
    """The blend of `items` ((edge index, size 1, size 2)) on `shape`, where a picked edge
    ends on the end face of a tube the blend runs past (see the module's text): from the two
    surfaces alone (_by_surfaces: quick; their seams turned away from the junction first, so
    that the round is one face), else on the part with the tube made longer (_by_longer: any
    face the tube leaves; OpenCASCADE took 11 s to give up there on one part).
    `once` is the kernel's one run (fillet_sets.kernel_once). Returns the solid, or None."""
    if not items:
        return None
    if any(abs(a - b) > 1e-12 for _i, a, b in items):
        return None  # (a variable round, a two-distance chamfer: the edge's own law only)
    try:
        ends = _ends_of(shape, items)
    except Exception:
        return None
    if not ends:
        return None
    for turned in (False,) if _seam_splits(shape, items, ends) else (True, False):
        result = _by_surfaces(kind, shape, items, tag, once, ends, turned)
        if result is not None:
            return result
    return _by_longer(kind, shape, items, tag, once, ends)


def _seam_splits(shape, items, ends):
    """True when a seam of the part's own tube face (the line where its cylinder closes)
    runs into the picked edges: the round with the seams turned away was then never clean
    (the housing built by sketches, whose junction the seam cuts in two), and trying it
    first cost 1.6 s of the 3.8 s there."""
    import Part
    from . import blend

    try:
        every = shape.Edges
        corners = [v.Point for index, _a, _b in items for v in every[int(index) - 1].Vertexes]
        for tube, _end, _normal, _point in ends:
            for edge in tube.Edges:
                if len(blend.faces_of(shape, edge)) != 1:
                    continue  # (not a seam: an edge between two faces)
                if not isinstance(edge.Curve, Part.Line):
                    continue
                for vertex in edge.Vertexes:
                    if any((vertex.Point - c).Length < 1e-6 for c in corners):
                        return True
    except Exception:
        return False
    return False


def _by_longer(kind, shape, items, tag, once, ends):
    """The blend on the part with the tubes made longer past their end faces, cut back."""
    from . import blend, fillet_robust, fillet_section

    size = max(max(a, b) for _i, a, b in items)
    reach = shape.BoundBox.DiagonalLength + 10.0 * size + 10.0  # (through the whole part)
    try:
        wider = shape
        near = None
        for tube, _end, normal, point in ends:
            longer, on_plane, out = _longer(tube, normal, point, reach)
            if longer.isNull() or not longer.Solids:
                return None
            wider = wider.fuse(longer)
            radius = tube.Surface.Radius + 2.0 * size + 1.0
            here = _near_tube(tube, on_plane, out, normal, point, radius, reach)
            near = here if near is None else near.fuse(here)
        # (not refined: the tube's edge must stay as it is to be carried onto this part. On
        # the Tesla housing as its body holds it this very fuse came back a solid that
        # OpenCASCADE calls unorientable, its volume 596,000 mm3 by its own measure and
        # 524,000 on a mesh: the kernel's one run then fails there and the next way is taken)
        if len(wider.Solids) != 1 or not wider.isValid():
            return None
        wider = wider.Solids[0]
    except Exception:
        return None

    # the picked edges on the longer part, and the edges they go on into past the end faces
    every = shape.Edges
    picked = []
    for item in items:
        carried = fillet_robust._carry_item(shape, item, wider, ON)
        if carried is None:
            return None
        picked.append(carried)
    picked = fillet_robust._merge(picked)
    chosen = []
    for item, carried in zip(items, picked):
        keys = sorted(str(_key(f)) for f in blend.faces_of(shape, every[item[0] - 1]))
        planes = [(point, normal) for _tube, _end, normal, point in ends]
        for index in _goes_on(wider, [carried[0]], keys, planes):
            if index not in chosen:
                chosen.append(index)
    for index, _a, _b in picked:
        if index not in chosen:
            chosen.append(index)
    a = items[0][1]
    run = [(index, a, a) for index in chosen]
    try:
        built = once(kind, wider, run, tag)
    except Exception:
        return None
    try:
        if built is None or built.isNull() or len(built.Solids) != 1 or not built.isValid():
            return None
        # cut back: past the end faces, near the tubes, the part as it was
        result = built.cut(near).fuse(shape.common(near))
        if result.isNull() or len(result.Solids) != 1:
            return None
        result = result.Solids[0]
        if not result.isValid():
            return None
        if not fillet_section._splits(shape):
            result = _refined(result)
        # a part with nothing wrong in it gets a round with nothing wrong in it (the next
        # step's booleans need that; the Tesla housing itself has edges off their faces)
        if fillet_robust._clean(shape) and not _clean(result):
            return None
        # the round changed the part by no more than it changed the longer part, and the
        # same way (adds to an inside corner, takes from an outside edge). A boolean that
        # went wrong on a part that is not clean (the Tesla housing at 0.15 mm: 128 mm3 for
        # a round of 2 mm3) is no result.
        more = built.Volume - wider.Volume
        change = result.Volume - shape.Volume
        if abs(change) > abs(more) + 0.01 * abs(more) + 1e-3 or change * more < 0:
            return None
    except Exception:
        return None
    return result if fillet_robust.sound(result, shape) else None


def _through(surface, length, seam=None):
    """A solid cylinder on `surface` (a Part.Cylinder), `length` each way from its centre;
    its seam turned to the side `seam` (a direction square to the axis) when given."""
    import Part

    axis = _unit(surface.Axis)
    start = surface.Center - axis * length
    solid = Part.makeCylinder(surface.Radius, 2.0 * length, start, axis)
    if seam is None:
        return solid
    lines = [e for e in solid.Edges if type(e.Curve).__name__ == "Line"]
    if len(lines) != 1:
        return solid
    offset = lines[0].Vertexes[0].Point - start
    now = _unit(offset - axis * offset.dot(axis))
    if now is None:
        return solid
    angle = math.degrees(math.atan2(now.cross(seam).dot(axis), now.dot(seam)))
    solid.rotate(surface.Center, axis, angle)
    return solid


def _seams(tube, other):
    """(the tube's, the other cylinder's) seam sides where neither crosses their junction:
    the tube's on its side away from the other's axis, the other's away from the tube; None
    each where the axes leave no such side."""
    ta, oa = _unit(tube.Surface.Axis), _unit(other.Surface.Axis)
    apart = tube.Surface.Center - other.Surface.Center
    away = apart - ta * apart.dot(ta)
    away = _unit(away - oa * away.dot(oa))
    back = _unit(apart - oa * apart.dot(oa))
    return away, (back * -1.0 if back is not None else None)


def _by_surfaces(kind, shape, items, tag, once, ends, turned=False):
    """The blend built from the two surfaces alone, where the longer part's one run fails
    too (the same housing and tube built by sketches and extrusions: OpenCASCADE refused
    6.35 mm there on the part, on the longer part at any length, and built 1, 5, 10 and 12 mm):
    the tube's cylinder passed right through the cylinder of the face it leaves, both whole
    solids with nothing else, is blended along the whole of their junction (OpenCASCADE built
    every size tried there, in a tenth of a second), and the blend's fill (or what it takes
    away) on the near side of the end face, next to the picked edges, is added to the part
    (or cut from it). Only for one tube end, edges all between the same two cylinders.
    Where both build, the two ways give the same solid (the Tesla housing: 0.0 mm3 apart);
    `turned`: the two cylinders' seams turned away from their junction (_seams), so that
    the round is one face; else where OpenCASCADE puts them (the round can come in two
    faces, where the tube's seam crosses it: the sketched housing, whose round with the
    seams turned left edges off their faces)."""
    import Part
    from . import blend, fillet_robust, fillet_section

    if len(ends) != 1:
        return None
    tube, _end, normal, point = ends[0]
    every = shape.Edges
    pairs = set()
    others = []
    for index, _a, _b in items:
        faces = blend.faces_of(shape, every[index - 1])
        if len(faces) != 2 or not any(f.isSame(tube) for f in faces):
            return None
        other = faces[1] if faces[0].isSame(tube) else faces[0]
        if not isinstance(other.Surface, Part.Cylinder):
            return None
        pairs.add(tuple(sorted(str(_key(f)) for f in faces)))
        others.append(other)
    if len(pairs) != 1:
        return None
    keys = sorted(pairs.pop())
    # the round of the surfaces alone runs along all of their junction: every edge of it on
    # the part must be picked, or run on smoothly from a picked one (OpenCASCADE's own blend
    # goes on along such edges too: one half of the sketched housing's junction picked rounds
    # the other half as well)
    junction = {
        i for i, edge in enumerate(every, 1) if _same_pair(blend.faces_of(shape, edge), keys)
    }
    info = blend.ShapeInfo(shape)
    chained = set()
    for index, _a, _b in items:
        chained.update(int(n[4:]) for n in blend.tangent_chain(info, "Edge%d" % int(index)))
    if not junction <= chained:
        return None
    size = max(max(a, b) for _i, a, b in items)
    try:
        reach = 2.0 * shape.BoundBox.DiagonalLength + 10.0 * size
        tube_seam, other_seam = _seams(tube, others[0]) if turned else (None, None)
        if turned and (tube_seam is None or other_seam is None):
            return None
        alone = _through(others[0].Surface, reach, other_seam).fuse(
            _through(tube.Surface, reach, tube_seam)
        )
        if len(alone.Solids) != 1:
            return None
        alone = alone.Solids[0]
        loop = [
            i
            for i, edge in enumerate(alone.Edges, 1)
            if _same_pair(blend.faces_of(alone, edge), keys)
        ]
        if not loop:
            return None
        built = once(kind, alone, [(i, size, size) for i in loop], tag)
        if built is None or built.isNull() or not built.isValid():
            return None
        # an inside corner gets material, an outside edge loses some: only that one difference
        # is made (not told by the volumes: those of the two long cylinders are tens of
        # millions of mm3, and a 0.15 mm round is less than one)
        sides = {fillet_robust._convex(shape, int(index)) for index, _a, _b in items}
        if len(sides) != 1 or None in sides:
            return None
        adds = not sides.pop()
        change = built.cut(alone) if adds else alone.cut(built)
        piece = change.common(_far_side(point, normal * -1.0, 4.0 * reach))
        picked = [every[index - 1] for index, _a, _b in items]
        solids = piece.Solids
        keep = (
            solids  # (one piece on the near side: the round of the picked edges)
            if len(solids) == 1
            else [s for s in solids if min(s.distToShape(e)[0] for e in picked) < 1e-4]
        )
        if len(keep) != 1:
            return None
        # (into a copy of the part: on the housing built clean, the part itself fused with a
        # 1 mm round's fill lost the 57 mm of the tube that stands out of the housing, 34,311
        # mm3, at every fuzzy value; its copy took the fill as it should)
        work = shape.copy()
        result = work.fuse(keep[0]) if adds else work.cut(keep[0])
        if result.isNull() or len(result.Solids) != 1:
            return None
        result = result.Solids[0]
        if not result.isValid():
            return None
        if not fillet_section._splits(shape):
            result = _refined(result)
        if fillet_robust._clean(shape) and not _clean(result):
            return None
        # the part changes by the piece, no more (a boolean that dropped part of the part,
        # as above), within the noise of OpenCASCADE's volume of a part that is not clean (a
        # few mm3 in 383,000 on the Tesla housing: more than a 0.1 mm round adds)
        change = result.Volume - shape.Volume
        expect = keep[0].Volume if adds else -keep[0].Volume
        if abs(change - expect) > 1e-4 * abs(shape.Volume) + 0.5 * abs(expect):
            return None
    except Exception:
        return None
    return result if fillet_robust.sound(result, shape) else None
