# SPDX-License-Identifier: LGPL-2.1-or-later
"""The hollow of a part with an inside wall, some of its faces after the other (no Qt).

shell_cells.py cuts the part along all its moved faces and asks each piece whether it is wall. A plate with six holes came
to 450 pieces and took 88 seconds (random part 860 of seed 22, 2027-01-01), though no hole's wall has to do with the next
one's. So here the faces go in groups, and each group takes its own walls off what the others left:

- faces that meet in an inside corner are one group (behind it their walls go on until they meet), so are those that run
  smoothly into each other (a round and its neighbours), and those on one surface;
- what is left so far is cut along the moved faces of the group alone: a handful of pieces. First along faces that reach
  only as far as the wall does, all in one go; where that does not part them, one after the other right through the part,
  each cut looked at;
- those that are this group's wall are taken away, in one cut, so that nothing of the cutting stays behind."""

from . import shell_cells as cells
from . import shell_tubes

import Part

SMOOTH = 1e-3  # the sine of the angle between two faces that run into each other
ASKED = 7  # points of a piece that are asked
SLIVER = 1e-3  # mm3: a piece thinner than any of its places can be told (two walls that nearly touch), no larger than this


class _Group(cells._Faces):
    """Some of the faces that stay, asked how near a point is to them."""

    def __init__(self, whole, faces):
        mine = {id(face) for face in faces}
        self.faces, self.wall, self.away, self.rim = faces, whole.wall, whole.away, whole.rim
        self.together = Part.makeCompound(faces)
        self.edges = [one for one in whole.edges if all(id(face) in mine for face, _side in one[1])]
        self.corners = [one for one in whole.corners if any(id(face) in mine for face in one[1])]


def _belong_together(edge, sides):
    """Do the two faces meet in an inside corner, or run smoothly into each other, somewhere along the edge?"""
    (one, side), (two, _side) = sides
    first, last = edge.FirstParameter, edge.LastParameter
    for share in (0.5, 0.13, 0.87):
        param = first + (last - first) * share
        at, along = edge.valueAt(param), edge.tangentAt(param)
        normals = [face.normalAt(*face.Surface.parameter(at)) for face in (one, two)]
        if normals[0].cross(normals[1]).Length < SMOOTH or normals[1].dot(normals[0].cross(along) * side) > 0:
            return True
    return False


def _groups(whole):
    """[the faces of a group], the flat and the large ones first."""
    of = {id(face): [face] for face in whole.faces}

    def join(one, two):
        if of[id(one)] is not of[id(two)]:
            of[id(one)].extend(of[id(two)])
            for face in of[id(two)]:
                of[id(face)] = of[id(one)]

    for _kind, _surface, _away, faces in cells._by_surface(whole.faces):
        for face in faces[1:]:
            join(faces[0], face)
    for edge, sides in whole.edges:
        if len(sides) == 2 and _belong_together(edge, sides):
            join(sides[0][0], sides[1][0])
    groups = list({id(group): group for group in of.values()}.values())
    flat = lambda group: all(cells.flat_faces.kind(face) == "Plane" for face in group)
    return sorted(groups, key=lambda group: (not flat(group), -sum(face.Area for face in group)))


def _is_its_wall(piece, group, whole):
    """True: the piece is wall, some of it this group's. False: none of it is. None: it is not all one or the other."""
    said, others = [], []
    for point, _n in zip(cells._points(piece), range(3 * ASKED)):
        wall, plainly, _face = group.tells(point)
        if plainly < cells.NEAR:
            continue
        said.append(wall)
        if not wall:
            others.append(point)
        if len(said) >= ASKED:
            break
    if not said:
        return True if piece.Volume < SLIVER else None
    if not any(said):
        return False
    # (past the edge of a face the rest of the piece is its neighbour's wall)
    return True if all(whole.tells(point)[0] for point in others) else None


def _knives(group, by_surface, wall, reach):
    """What to cut along: [(face, or several that run into each other as one shell; the box in which it matters)]."""
    tubes, others = shell_tubes.joined(by_surface, group.edges, wall, reach)
    near = [(shell, cells._around(faces, cells.FAR * wall + 0.37)) for shell, faces in tubes]
    rims = group.rim.knives(group.faces) if group.rim is not None else []
    return near + cells._patches(others, wall, reach) + rims


def _cut_up(solid, patches):
    cut = [solid]
    for patch, near in patches:
        cut = [p for piece in cut for p in cells._parted(piece, patch, near, cells.HALVINGS)]
    return cut if len(cut) == 1 or cells._whole(cut, solid) else None


def _without_its_wall(solid, group, whole, cut):
    """[the solids left of `solid`, which was `cut` up, without the walls of this group], or None when it cannot be told."""
    if cut is None:
        return None
    walls, rest = [], []
    for piece in cut:
        said = _is_its_wall(piece, group, whole)
        if said is None:
            return None
        (walls if said else rest).append(piece)
    if not walls or not rest:
        return [solid] if rest else []
    want = sum(piece.Volume for piece in rest)
    for make in (cells.at_once, cells.one_by_one, lambda _solid, _walls: cells.merge_faces.refined(rest[0].multiFuse(rest[1:]))):
        try:
            made = make(solid, walls)
        except Exception:
            continue
        if made.Solids and abs(made.Volume - want) < cells.WEIGHED * solid.Volume and made.isValid():
            return made.Solids
    return None


def hollow(solid, whole, careful=False):
    """[the solids to take out of `solid`] for the wall and the faces of `whole` (shell_cells._Faces); [] when there is
    nothing to take out, None when this way does not tell. careful: with the longer way of cutting alone."""
    left, wall = [solid], whole.wall
    for faces in _groups(whole):
        group, by_surface = _Group(whole, faces), cells._by_surface(faces)
        near, now = cells._around(faces, cells.FAR * wall + 0.37), []
        for one in left:
            rest = None
            if not cells.shape_box.roomy(one).intersect(near):
                rest = [one]
            if rest is None and not careful:
                cut = cells._cut_at_once(one, _knives(group, by_surface, wall, cells.REACH * wall + 0.37))
                rest = _without_its_wall(one, group, whole, cut)
            if rest is None:
                cut = _cut_up(one, _knives(group, by_surface, wall, solid.BoundBox.DiagonalLength))
                rest = _without_its_wall(one, group, whole, cut)
            if rest is None:
                return None
            now += rest
        left = now
    return left
