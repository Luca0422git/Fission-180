# SPDX-License-Identifier: LGPL-2.1-or-later
"""A block that grows from the parting plane onto the wall of a part, for the PLASTIC tools
(Boss: the shank, the ribs and the holes through the wall; Snap Fit: the hook's base and the
loop). No Qt.

A block that stops half way into the wall, measured along its axis, is right on a wall square
to that axis. On a sloped wall or a curved lid it is not: one side of it hung in the air short
of the wall and the other came out through the outside of the part (2026-12-22: a 10 mm boss
under a wall sloped 30 degrees stood 1.5 mm out of it, and the default boss on a curved lid
was refused, its root radius finding only pieces of its foot). There the block is made longer
and cut off along the wall's own inside faces, the way Fusion's "To Next" ends.

Lengths are measured along `direction` (a unit vector) from `origin`, the point on the
parting plane."""

import math

import FreeCAD as App

TOL = 1e-6


def _solids(shape):
    try:
        return [s for s in shape.Solids if s.Volume > 1e-9]
    except Exception:
        return []


def span(shape, origin, direction):
    """(least, most) of the shape along `direction` from `origin`."""
    turned = shape.copy(False)
    placement = App.Placement(App.Vector(origin), App.Rotation(App.Vector(0, 0, 1), direction))
    turned.Placement = placement.inverse().multiply(turned.Placement)
    box = turned.optimalBoundingBox(False, False)
    return box.ZMin, box.ZMax


_flats = []  # [(base, direction, [(how far along it, face)])]: the last few parts asked about


def _flat_faces(base, direction):
    """[(offset along `direction`, face)] of the part's flat faces square to it."""
    for kept, its, found in _flats:
        if kept.isSame(base) and (its - direction).Length < 1e-12:
            return found
    found = []
    for face in base.Faces:
        surface = face.Surface
        if surface.TypeId != "Part::GeomPlane":
            continue
        if abs(abs(surface.Axis.dot(direction)) - 1.0) < 1e-9:
            found.append((surface.Position.dot(direction), face))
    _flats.append((base, App.Vector(direction), found))
    del _flats[:-4]
    return found


def flat_room(base, origin, direction, s):
    """How far a flat face square to `direction` goes on round the axis at `s`: the distance
    to its nearest edge, 0 when the axis meets no such face there."""
    import Part

    point = origin + direction * s
    offset = point.dot(direction)
    probe = Part.Vertex(point)
    for at, face in _flat_faces(base, direction):
        if abs(at - offset) < 1e-6 and face.isInside(point, 1e-6, True):
            return Part.makeCompound(face.Edges).distToShape(probe)[0]
    return 0.0


def flat_wall(base, origin, direction, hit, radius):
    """The wall the axis runs in (`hit`) is flat and square to it on both sides within
    `radius`: the usual floor, seen without a boolean."""
    try:
        return all(flat_room(base, origin, direction, s) > radius + 1e-6 for s in hit)
    except Exception:
        return False


def lies_in(base, face):
    """The whole flat face lies in the material of `base`."""
    try:
        return base.common(face).Area >= face.Area * (1.0 - 1e-6)
    except Exception:
        return False


def _holding(shape, point, eps=1e-6):
    """The solids of `shape` the point lies in."""
    return [s for s in _solids(shape) if s.isInside(point, eps, True)]


def _wall_under(base, foot, depth, origin, direction, hit):
    """The material of the wall the axis meets (`hit`: where along the axis it runs in it)
    under the flat face `foot` (at `depth`), or None."""
    start = foot.copy()
    start.translate(direction * -depth)
    reach = max(50.0, 3.0 * base.BoundBox.DiagonalLength)
    under = base.common(start.extrude(direction * reach))
    middle = origin + direction * (0.5 * (hit[0] + hit[1]))
    found = _holding(under, middle)
    if found:
        return found[0]
    # the axis runs down an edge of what lies under the foot: the solid nearest to it
    solids = _solids(under)
    if not solids:
        return None
    import Part

    probe = Part.Vertex(middle)
    return min(solids, key=lambda s: s.distToShape(probe)[0])


def _slope_at(wall, point):
    """The unit normal of the wall's face through `point`, or None."""
    import Part

    probe = Part.Vertex(point)
    for face in wall.Faces:
        if face.distToShape(probe)[0] < 1e-5:
            try:
                u, v = face.Surface.parameter(point)
                normal = App.Vector(face.normalAt(u, v))
                normal.normalize()
                return normal
            except Exception:
                return None
    return None


def deep_enough(base, foot, depth, origin, direction, hit):
    """How deep a block must go to pass through the wall everywhere under its flat end face
    `foot(s)`, or None when at `depth` (half way into the wall on the axis) that whole face
    already lies in the wall: the block can end flat there."""
    at = origin + direction * depth
    radius = max((v.Point - at).Length for v in foot(depth).Vertexes)
    if flat_wall(base, origin, direction, hit, radius):
        return None
    if lies_in(base, foot(depth)):
        return None
    end = depth
    for _turn in range(2):  # (a drafted block is wider at the deeper end)
        wall = _wall_under(base, foot(end), end, origin, direction, hit)
        if wall is None:
            return None
        deeper = span(wall, origin, direction)[1]
        if deeper <= end + TOL:
            break
        end = deeper
    return end if end > depth + TOL else None


def cut_to_wall(base, block, seed):
    """The piece of `block` with the point `seed` in it, up to the wall's inside faces, or
    None."""
    pieces = _holding(block.cut(base), seed)
    return pieces[0] if pieces else None


def grown(base, build, foot, depth, origin, direction, hit, seed):
    """(solid, end) of a block grown onto the wall: `build(s)` is the block ending flat at s,
    `foot(s)` its flat end face there, `depth` the s half way into the wall on the axis and
    `seed` a point inside the block near its start.

    Where the whole foot lies in the wall the block is `build(depth)` (end None). Else the
    block goes on as deep as the wall does under it and is cut off along the wall's inside;
    `end` is how deep it was looked for. Where the wall ends under the block (a boss over the
    edge of a plate) the part past the edge ends half way into the wall's thickness, square to
    the wall."""
    end = deep_enough(base, foot, depth, origin, direction, hit)
    piece = cut_to_wall(base, build(end), seed) if end is not None else None
    if piece is not None:
        piece = past_the_edge(base, piece, end, depth, origin, direction, hit, seed)
    if piece is None:
        return build(depth), None
    return piece, end


def past_the_edge(base, piece, end, depth, origin, direction, hit, seed):
    """`piece` (cut_to_wall) as it is when the wall stopped it everywhere; ended half way into
    the wall where it ran on past the wall's edge; None: on a flat wall, whose block ends flat
    as it always did."""
    if span(piece, origin, direction)[1] <= end - 1e-4:
        return piece
    wall = _solid_at(base, origin + direction * (0.5 * (hit[0] + hit[1])))
    normal = _slope_at(wall, origin + direction * hit[0]) if wall is not None else None
    if normal is None or abs(abs(normal.dot(direction)) - 1.0) < 1e-9:
        return None
    if normal.dot(direction) < 0:
        normal = normal * -1.0
    cut = _beyond(origin + direction * depth, normal, 2.0 * base.BoundBox.DiagonalLength)
    pieces = _holding(piece.cut(cut), seed)
    return pieces[0] if pieces else None


def _solid_at(base, point):
    found = _holding(base, point)
    return found[0] if found else None


def _beyond(point, normal, size):
    """Everything past the plane through `point`, as a block `size` big."""
    import Part

    plane = Part.makePlane(
        2.0 * size,
        2.0 * size,
        App.Vector(-size, -size, 0),
        App.Vector(0, 0, 1),
    )
    plane.Placement = App.Placement(point, App.Rotation(App.Vector(0, 0, 1), normal))
    return plane.extrude(normal * size)


def disc(origin, direction, s, radius):
    """The flat round face of `radius` at `s` along the axis."""
    import Part

    return Part.Face(Part.Wire(Part.makeCircle(radius, origin + direction * s, direction)))


def _ring_hits(base, origin, direction, radius, x_axis, count=24):
    """[where a line beside the axis, `radius` from it, leaves the material] for the lines
    all round that meet the same wall as the axis."""
    import Part

    reach = max(50.0, 3.0 * base.BoundBox.DiagonalLength)
    y_axis = direction.cross(x_axis)
    starts, lines = [], []
    for i in range(count):
        angle = 2.0 * math.pi * i / count
        beside = origin + x_axis * (radius * math.cos(angle)) + y_axis * (radius * math.sin(angle))
        starts.append(beside)
        lines.append(Part.makeLine(beside, beside + direction * reach))
    inside = base.common(Part.makeCompound(lines))
    found = [[] for _ in starts]
    for edge in inside.Edges:
        ends = [v.Point for v in edge.Vertexes]
        if len(ends) < 2:
            continue
        middle = (ends[0] + ends[-1]) * 0.5
        across = [((middle - s) - direction * (middle - s).dot(direction)).Length for s in starts]
        nearest = across.index(min(across))
        found[nearest].append(sorted((p - origin).dot(direction) for p in (ends[0], ends[-1])))
    return found


_skins = []  # [(base, key, answer)]: the last few (a dialog asks for the same wall again)


def outside(base, origin, direction, radius, x_axis, hit):
    """_outside, kept for the same wall and radius."""
    key = tuple(round(c, 7) for v in (origin, direction, x_axis) for c in v) + (
        round(radius, 7),
        round(hit[0], 7),
        round(hit[1], 7),
    )
    for kept, its_key, answer in _skins:
        if its_key == key and kept.isSame(base):
            return answer
    answer = _outside(base, origin, direction, radius, x_axis, hit)
    _skins.append((base, key, answer))
    del _skins[:-64]
    return answer


def _outside(base, origin, direction, radius, x_axis, hit):
    """(least, most) of how far the outside of the wall lies along the axis within `radius` of
    it: both hit[1] on a wall whose outside is square to the axis. `hit`: where along the axis
    it runs in the wall."""
    out = hit[1]
    if flat_room(base, origin, direction, out) > radius + 1e-6:
        return out, out
    leaves = []
    for pieces in _ring_hits(base, origin, direction, radius, x_axis):
        for a, b in pieces:
            if a < out + radius and b > hit[0] - radius:
                leaves.append(b)
                break
    if not leaves:
        return out, out
    if all(abs(s - out) < 1e-6 for s in leaves):
        return out, out
    least = min(leaves + [out])
    most = max(leaves + [out])
    # (between the 24 lines, and inside the circle, the wall can rise a little further)
    try:
        wall = _wall_under(base, disc(origin, direction, out, radius), out, origin, direction, hit)
        top = span(wall, origin, direction)[1]
        if top < most + 0.2 * radius + TOL:
            most = max(most, top)
    except Exception:
        pass
    return least, most
