# SPDX-License-Identifier: LGPL-2.1-or-later
"""A flat pattern must fold back into the part. FreeCAD Part only: no document, no Qt.

Where two flanges meet, the part has their ends cut at the mitre: slanted through the thickness.
The piece that is ordered is cut square. Until 2026-12-22 its outline was the stationary side's:
with that side outside the bends, each flange came out longer than its inside by up to the
thickness, and bent up the two ran into each other (2 mm steel, the rule's gap of 2 mm: 0.6 mm at
the corner). Now such an end is cut where both sides of the sheet still have material, so the
piece folds up inside the part whichever side the flat pattern is made from.

    square_ends(solid, faces, adj, result, T)   the flat's slabs with those ends cut back;
                                                sets result.clash when some could not be

An end is cut back when it faces another flange's end across the gap, or when the two, cut
square, would share space. Any other slanted edge (a chamfer, a weld preparation) keeps the
stationary side's outline: the piece is cut that large and the slant made afterwards.
"""

import itertools

import FreeCAD as App
import Part
from .i18n import tr

LEAN = 1e-4  # an end that leans less is square
FACING = 10.0  # x thickness: the widest gap two ends face each other across
V = App.Vector


def runs_in(count):
    return tr("bent up, {count} of its flange ends would run into another flange at a corner. Give the corner "
              "more room (a bigger miter gap or corner relief)", count=count)


def unsure(error):
    return tr("whether its flanges would run into each other when it is bent up could not be checked: {error}",
              error=str(error))


class End:
    """One slanted edge of a wall or bend, where the stationary side is the longer one."""

    def __init__(self, fmap, edge, index, side, middle, normal):
        self.fmap = fmap
        self.edge = edge
        self.index = index  # of the side face
        self.side = side
        self.middle = middle
        self.normal = normal  # of the side face, outward
        self.meets = False  # another flange's end is there


def _middle(edge):
    return edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))


def ends(faces, adj, maps):
    """Every End of the sheet."""
    from . import sheetmetal_unfold as unfolder

    walked = {fmap.index for fmap in maps}
    found = []
    for fmap in maps:
        if fmap.kind == "kept":
            continue
        for edge in fmap.face.OuterWire.Edges:
            for other in adj.get(unfolder._edge_key(edge), []):
                if other in walked:
                    continue
                try:
                    middle = _middle(edge)
                    out = unfolder.normal_at(faces[other], middle)
                    lean = out.dot(unfolder.normal_at(fmap.face, middle))
                except Exception:
                    continue
                if -1.0 + LEAN < lean < -LEAN:
                    found.append(End(fmap, edge, other, faces[other], middle, out))
    return found


def _face_each_other(a, b, T):
    """Two flat ends across a gap from each other (a mitre: they are parallel)."""
    if a.index == b.index or a.normal.dot(b.normal) > -1.0 + 1e-6:
        return False
    if not all(isinstance(end.side.Surface, Part.Plane) for end in (a, b)):
        return False
    gap = (b.middle - a.middle).dot(a.normal)
    if not -1e-4 < gap < FACING * T:
        return False
    return a.side.translated(a.normal * gap).common(b.side).Area > 1e-3 * T * T


def _far_faces(faces, fmap, T):
    """The faces of the sheet's other side behind this wall or bend."""
    from . import sheetmetal_unfold as unfolder

    found = []
    box = fmap.face.BoundBox
    box.enlarge(2 * T)
    if fmap.kind == "wall":
        n = fmap.normal()
        origin = fmap.face.Vertexes[0].Point
        for face in faces:
            if not isinstance(face.Surface, Part.Plane) or not box.intersect(face.BoundBox):
                continue
            if abs((origin - face.Vertexes[0].Point).dot(n) - T) > 1e-3:
                continue
            if unfolder.plane_normal(face).dot(n) < -1.0 + 1e-6:
                found.append(face)
        return found
    radius = fmap.inner_radius + T if fmap.concave else fmap.inner_radius
    for face in faces:
        surface = face.Surface
        if not isinstance(surface, Part.Cylinder) or not box.intersect(face.BoundBox):
            continue
        if abs(surface.Radius - radius) < 1e-3 and unfolder._same_line(
            fmap.center, fmap.axis, V(surface.Center), V(surface.Axis).normalize()
        ):
            found.append(face)
    return found


def _on_the_flat(fmap, T, face=None):
    """A face of the wall or bend (its own, or one behind it) laid flat, on the plane of the
    stationary side."""
    from . import sheetmetal_unfold as unfolder

    if fmap.kind == "wall":
        out = fmap.face.copy() if face is None else face.translated(fmap.normal() * T)
        out.transformShape(fmap.rigid)
        return out
    if face is None:
        out = unfolder.develop_face(fmap)
    else:
        behind = unfolder.FaceMap(fmap.index, face, "bend")
        for name in ("center", "axis", "rho0", "sign", "tangent", "rn", "angle", "inner_radius"):
            setattr(behind, name, getattr(fmap, name))
        behind.radius = face.Surface.Radius
        out = unfolder.develop_face(behind)
        out = out.translated(fmap.rho0 * (fmap.radius - behind.radius))
    out.transformShape(fmap.parent)
    return out


def _strips(faces, fmap, T):
    """The parts of the wall or bend, laid flat, where only the stationary side has material."""
    behind = _far_faces(faces, fmap, T)
    near = _on_the_flat(fmap, T)
    if not behind:  # (a scrap of a bend a round relief left at a wall's end: all of it)
        return [near] if near.Area < T * T else []
    left = near.cut([_on_the_flat(fmap, T, face) for face in behind])
    return [face for face in left.Faces if face.Area > 1e-6 * T * T]


def _down(fmap):
    """Into the sheet, on the flat."""
    inward = fmap.normal() * -1.0 if fmap.kind == "wall" else fmap.normal_in
    matrix = fmap.rigid if fmap.kind == "wall" else fmap.parent
    return App.Placement(matrix).Rotation.multVec(inward)


def _folded(fmap, strip, T):
    """A strip cut square through the sheet, folded back."""
    from . import sheetmetal_unfold as unfolder

    return unfolder._fold_piece(fmap, strip.extrude(_down(fmap) * T), T, 0.0)


def _map(fmap, T, behind):
    """The function that lays an edge of the wall's or bend's far side (or of its own, `behind`
    None) flat, on the plane of the stationary side."""
    from . import sheetmetal_unfold as unfolder

    if fmap.kind == "wall":
        lift = V() if behind is None else fmap.normal() * T
        return lambda p: fmap.rigid.multiply(p + lift)
    n = V(fmap.rho0).normalize()
    where = unfolder.FaceMap(fmap.index, fmap.face, "bend")
    for name in ("center", "axis", "rho0", "sign", "tangent", "rn", "angle", "inner_radius"):
        setattr(where, name, getattr(fmap, name))
    where.radius = fmap.radius if behind is None else behind.Surface.Radius
    plane = fmap.center + n * fmap.radius

    def flat(point):
        q = where.develop_local(point)
        return fmap.parent.multiply(q - n * (q - plane).dot(n))

    return flat


def _past(end, faces, T):
    """What to take off the flat for an end that meets another: a face from the line where the
    far side of the sheet ends out to where the near side does. None: _strips finds it (slower:
    the reliefs beside the end nearly lie on each other on the two sides)."""
    from . import sheetmetal_unfold as unfolder

    fmap = end.fmap
    far = []
    for behind in _far_faces(faces, fmap, T):
        for edge in end.side.Edges:
            if any(edge.isSame(other) for other in behind.OuterWire.Edges):
                far.append((edge, behind))
    if len(far) != 1:
        return None
    edge, behind = far[0]
    line = unfolder._map_wire(Part.Wire([edge]), _map(fmap, T, behind)).Edges
    if len(line) != 1 or line[0].isClosed():
        return None
    line = line[0]
    place = _map(fmap, T, None)
    own = [place(end.edge.valueAt(u)) for u in end.edge.ParameterRange]
    middle = place(end.middle)
    down = _down(fmap)
    lo, hi = line.ParameterRange
    ends = [line.valueAt(lo), line.valueAt(hi)]
    along = (ends[1] - ends[0]).normalize()
    if (own[1] - own[0]).dot(along) < 0:
        own.reverse()
    out = down.cross(along).normalize()
    if (middle - line.valueAt(0.5 * (lo + hi))).dot(out) < 0:
        out = out * -1.0
    # (from the straight line between the two ends: on a bend both lines are curved)
    u0, u1 = end.edge.ParameterRange
    rows = [place(end.edge.valueAt(u0 + (u1 - u0) * k / 16.0)) for k in range(17)]
    rows += [line.valueAt(lo + (hi - lo) * k / 16.0) for k in range(17)]
    deep = max((p - ends[0]).dot(out) for p in rows)
    if not 1e-6 < deep < 20 * T:
        return None
    near = _on_the_flat(fmap, T)
    corners = []
    for p, q, away in ((own[0], ends[0], along * -1.0), (own[1], ends[1], along)):
        # (the outline between the two may be round, a relief: a little more, unless the sheet
        # goes on there)
        side = (p - q).Length
        more = 1e-3
        if side > 1e-6 and not near.isInside((p + q) * 0.5 + away * (0.5 * side), 1e-6, True):
            more += 0.25 * side
        corners.append(q + away * (max((p - q).dot(away), 0.0) + more))
    wide = out * (1.01 * deep + 1e-3)
    border = [
        line,
        Part.makeLine(ends[1], corners[1]),
        Part.makeLine(corners[1], corners[1] + wide),
        Part.makeLine(corners[1] + wide, corners[0] + wide),
        Part.makeLine(corners[0] + wide, corners[0]),
        Part.makeLine(corners[0], ends[0]),
    ]
    face = Part.Face(Part.Wire(Part.__sortEdges__(border)))
    return face if face.isValid() else None


def _reach_far_side(fmap, past, faces, T):
    """Without the faces of _past the near side is as big as the far one: nothing is left where
    only the near side has material (a relief may end within the bend: a second, short end)."""
    left = _on_the_flat(fmap, T).cut(past).Area
    behind = sum(_on_the_flat(fmap, T, face).Area for face in _far_faces(faces, fmap, T))
    return left < behind + 1e-3 * T * T


def _holds(piece, faces, fmap, T):
    """A piece cut off a slab has material on both sides of the sheet (no scrap past an end)."""
    if piece.Volume < 1e-6 * T**3:
        return False
    middle = piece.CenterOfMass
    down = _down(fmap)
    for behind in _far_faces(faces, fmap, T):
        flat = _on_the_flat(fmap, T, behind)
        at = middle - down * (middle - flat.Vertexes[0].Point).dot(down)
        if flat.isInside(at, 1e-4, True):
            return True
    return False


def square_ends(solid, faces, adj, result, T):
    """[(FaceMap, slab)] of the flat pattern, with the ends that meet cut back."""
    slabs = result.slabs
    found = ends(faces, adj, result.maps)
    if len(found) < 2:
        return slabs
    for a, b in itertools.combinations(found, 2):
        if not (a.meets and b.meets) and _face_each_other(a, b, T):
            a.meets = b.meets = True
    strips = []  # [fmap, a face to take off its slab, whether it goes]
    for fmap in {end.fmap.index: end.fmap for end in found}.values():
        own = [end for end in found if end.fmap is fmap]
        every = all(end.meets for end in own)
        if every:
            past = [_past(end, faces, T) for end in own]
            if None not in past and _reach_far_side(fmap, past, faces, T):
                strips += [[fmap, face, True] for face in past]
                continue
        for strip in _strips(faces, fmap, T):
            at = [
                end
                for end in own
                if strip.distToShape(Part.Vertex(fmap.map_point(end.middle)))[0] < 1e-3
            ]
            if at or every:
                strips.append([fmap, strip, every or any(end.meets for end in at)])
    _share_space(strips, solid, T)
    out, kept = [], 0
    for fmap, slab in slabs:
        tools = []
        for owner, strip, goes in strips:
            if owner is fmap and goes:
                down = _down(fmap)
                tools.append(strip.translated(down * -T).extrude(down * (3 * T)))
        if tools:
            cut = slab.cut(tools)
            pieces = sorted(cut.Solids, key=lambda piece: piece.Volume)
            if cut.Volume < 1e-6 * T**3:
                continue
            if not any(_holds(piece, faces, fmap, T) for piece in pieces[:-1]):
                slab = pieces[-1]
            else:
                kept += len(tools)  # (it would fall apart)
        out.append((fmap, slab))
    if kept:
        result.clash = runs_in(kept)
    return out


def _another(shared, fmap, T):
    """True when what a strip shares with the part is more than the slant it was laid from (that
    lies on the wall's or bend's own face: a hole's edge across a bend always has some)."""
    for piece in shared.Solids:
        if piece.Volume > 1e-6 * T**3 and piece.common(fmap.face).Area < 1e-6 * T * T:
            return True
    return False


def _share_space(strips, solid, T):
    """Marks the strips that would run into each other, or into the part, folded back."""
    left = [(row, _folded(row[0], row[1], T)) for row in strips if not row[2]]
    for row, pieces in left:
        if any(_another(piece.common(solid), row[0], T) for piece in pieces):
            row[2] = True
    for (one, a), (two, b) in itertools.combinations(left, 2):
        if one[0] is two[0] or (one[2] and two[2]):
            continue
        for x, y in itertools.product(a, b):
            if x.BoundBox.intersect(y.BoundBox) and x.common(y).Volume > 1e-6 * T**3:
                one[2] = two[2] = True
                break
