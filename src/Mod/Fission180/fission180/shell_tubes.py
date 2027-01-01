# SPDX-License-Identifier: LGPL-2.1-or-later
"""The moved faces of a slot, or of walls with round corners, as one piece (no Qt).

shell_cells.py and shell_groups.py cut a part along its faces moved inwards, each made larger so that it reaches the
others. Where a flat side runs smoothly into a round one the two moved faces only touch each other, all along a line, and
OpenCASCADE misses cuts there: the hollow of a slot-shaped boss stayed one piece with the wall behind it, and a wall of
4 mm was refused after a minute (random part 1000031 of seed 22, 2027-01-01). So flat and round faces that run smoothly
into one another along straight edges get one moved outline, pushed along those edges: in it they are joined."""

import math

import Part

from . import edge_kind, flat_faces

SMOOTH = 1e-3  # the sine of the angle between two faces that run into each other
SAME = 1e-6  # mm


def joined(by_surface, edges, wall, reach):
    """([the moved faces that are one piece each: (shell, its faces)], the groups of `by_surface` that are in none).
    by_surface: shell_cells._by_surface's; edges: shell_cells._Faces' own."""
    alone = {id(group[3][0]): group for group in by_surface if len(group[3]) == 1 and group[0] in ("Plane", "Cylinder")}
    links = {key: {} for key in alone}  # face -> {number: (a place on its smooth edge, the edge's way, the other face)}
    for edge, sides in edges:
        found = _smooth(edge, sides) if len(sides) == 2 and all(id(face) in alone for face, _side in sides) else None
        if found is None:
            continue
        at, way = found
        (one, _), (two, _) = sides
        for face, other in ((one, two), (two, one)):
            if not any(_on_one_line(at, way, *known[:2]) for known in links[id(face)].values()):
                links[id(face)][len(links[id(face)])] = (at, way, other)
    tubes, taken = [], set()
    for key, group in alone.items():
        if key in taken or not links[key]:
            continue
        chain = _chain(group[3][0], links)
        taken.update(id(face) for face, _ends in chain or ())
        if not chain:
            continue
        try:
            shell = _pushed(chain, alone, wall, reach)
        except Exception:
            shell = None
        if shell is not None:
            tubes.append((shell, [face for face, _ends in chain]))
    used = {id(face) for _shell, faces in tubes for face in faces}
    return tubes, [group for group in by_surface if id(group[3][0]) not in used]


def _smooth(edge, sides):
    """(a place on it, its way) of a straight edge along which the two faces run into each other, or None."""
    if edge_kind.is_degenerate(edge) or type(edge.Curve).__name__ not in ("Line", "LineSegment"):
        return None
    middle = (edge.FirstParameter + edge.LastParameter) / 2.0
    at = edge.valueAt(middle)
    one, two = (_out(face, at) for face, _side in sides)
    return (at, edge.tangentAt(middle)) if one.cross(two).Length < SMOOTH and one.dot(two) > 0 else None


def _on_one_line(at, way, at2, way2):
    between = at2 - at
    return way.cross(way2).Length < SAME and (between - way * between.dot(way)).Length < 1e-5


def _chain(face, links):
    """[(face, [its first end, its last end])], each of them (place on the smooth edge, way) or None, from one end of
    the chain to the other; a ring begins anywhere. None: it forks, or its edges do not all go one way."""
    seen, now = {id(face)}, face
    while True:  # (to one end of it)
        on = [other for _at, _way, other in links[id(now)].values() if id(other) not in seen]
        if not on or len(links[id(now)]) > 2:
            break
        now = on[0]
        seen.add(id(now))
    chain, came, start = [], None, now
    while True:
        its = list(links[id(now)].values())
        if len(its) > 2:
            return None
        if came is None and len(its) == 2:  # (a ring)
            came = its[0]
        rest = [one for one in its if came is None or not _on_one_line(*one[:2], *came[:2])]
        if len(rest) > 1:
            return None
        chain.append((now, [came and came[:2], rest[0][:2] if rest else None]))
        if not rest or rest[0][2] is start or len(chain) > len(links):
            break
        came, now = rest[0], rest[0][2]
    ways = [end[1] for _face, ends in chain for end in ends if end]
    if any(ways[0].cross(way).Length > SAME for way in ways):
        return None
    return chain


def _pushed(chain, alone, wall, reach):
    """The moved outline of the chain, pushed along its edges, or None when a round of it is smaller than the wall."""
    along = next(end for _face, ends in chain for end in ends if end)[1]
    across = _across(along)
    other = along.cross(across)

    def flat(point):
        return point - along * point.dot(along)

    edges, last = [], None
    for face, (first, final) in chain:
        kind, surface, away, _faces = alone[id(face)]
        ends = [end and flat(end[0]) - _out(face, end[0]) * wall for end in (first, final)]
        if kind == "Plane":
            edge = _line(face, flat, ends, [first, final], reach)
        else:
            edge = _arc(face, surface, -wall if away else wall, flat, across, other, [first, final], reach)
        if edge is None:
            return None
        if last is not None and last.distToShape(edge)[0] > SAME * 10:
            return None
        edges.append(edge)
        last = edge
    for i, one in enumerate(edges):  # (an outline that crosses itself cuts nothing right)
        for j in range(i + 2, len(edges)):
            if (i, j) != (0, len(edges) - 1) and one.distToShape(edges[j])[0] < 1e-4:
                return None
    if len(edges) > 2 and chain[0][1][0] is None and edges[0].distToShape(edges[-1])[0] < 1e-4:
        return None
    edges_of = [edge for face, _ends in chain for edge in face.Edges if not edge_kind.is_degenerate(edge)]
    heights = [point.dot(along) for edge in edges_of for point in edge.discretize(9)]
    low, high = min(heights) - reach, max(heights) + reach
    wire = Part.Wire(edges)
    wire.translate(along * low)
    return wire.extrude(along * (high - low))


def _out(face, point):
    return face.normalAt(*face.Surface.parameter(point))


def _across(along):
    k = min(range(3), key=lambda k: abs(along[k]))
    axis = type(along)(*(float(k == i) for i in range(3)))
    return along.cross(axis).normalize()


def _line(face, flat, ends, known, reach):
    if all(ends):
        return Part.makeLine(*ends) if (ends[1] - ends[0]).Length > SAME else None
    at = ends[0] or ends[1]
    spots = [flat(point) for edge in face.Edges for point in edge.discretize(9)]
    from_here = flat((known[0] or known[1])[0])
    far = max(spots, key=lambda spot: (spot - from_here).Length) - from_here
    if far.Length < SAME:
        return None
    return Part.makeLine(at, at + far * (1.0 + reach / far.Length))


def _arc(face, surface, more, flat, across, other, known, reach):
    radius, middle = surface.Radius + more, flat(surface.Center)
    if radius < SAME:
        return None
    u0, u1, v0, v1 = face.ParameterRange
    span = u1 - u0

    def angle(point):
        way = flat(point) - middle
        return math.atan2(way.dot(other), way.dot(across))

    def spot(a):
        return middle + (across * math.cos(a) + other * math.sin(a)) * radius

    here = angle((known[0] or known[1])[0])
    half = (angle(face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)) - here) % (2 * math.pi)
    turn = 1.0 if half < math.pi else -1.0
    if abs(min(half, 2 * math.pi - half) - span / 2.0) > 1e-4:
        return None  # (its smooth edge is not at its end)
    if not all(known):
        span += min(reach / radius, (2 * math.pi - span) / 2.0)
    if span > 2 * math.pi - 1e-3 or span * radius < SAME:
        return None
    return Part.Arc(*(spot(here + turn * span * share) for share in (0.0, 0.5, 1.0))).toShape()
