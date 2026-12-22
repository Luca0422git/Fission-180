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

RUN_IN = (
    "bent up, %s of its flange ends would run into another flange at a corner. Give the corner "
    "more room (a bigger miter gap or corner relief)"
)
UNSURE = "whether its flanges would run into each other when it is bent up could not be checked: %s"
LEAN = 1e-4  # an end that leans less is square
FACING = 10.0  # x thickness: the widest gap two ends face each other across
V = App.Vector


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
    if not behind:
        return []
    near = _on_the_flat(fmap, T)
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


def square_ends(solid, faces, adj, result, T):
    """[(FaceMap, slab)] of the flat pattern, with the ends that meet cut back."""
    slabs = result.slabs
    found = ends(faces, adj, result.maps)
    if len(found) < 2:
        return slabs
    for a, b in itertools.combinations(found, 2):
        if not (a.meets and b.meets) and _face_each_other(a, b, T):
            a.meets = b.meets = True
    strips = []  # [fmap, strip, end or None, whether it goes]
    for fmap in {end.fmap.index: end.fmap for end in found}.values():
        own = [end for end in found if end.fmap is fmap]
        for strip in _strips(faces, fmap, T):
            at = [
                end
                for end in own
                if strip.distToShape(Part.Vertex(fmap.map_point(end.middle)))[0] < 1e-3
            ]
            if at:
                strips.append([fmap, strip, any(e.meets for e in at)])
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
            if len(cut.Solids) == 1 and cut.Volume > 0:
                slab = cut.Solids[0]
            else:
                kept += len(tools)  # (it would fall apart)
        out.append((fmap, slab))
    if kept:
        result.clash = RUN_IN % kept
    return out


def _share_space(strips, solid, T):
    """Marks the strips that would run into each other, or into the part, folded back."""
    left = [(row, _folded(row[0], row[1], T)) for row in strips if not row[2]]
    for row, pieces in left:
        if any(piece.common(solid).Volume > 1e-6 * T**3 for piece in pieces):
            row[2] = True
    for (one, a), (two, b) in itertools.combinations(left, 2):
        if one[0] is two[0] or (one[2] and two[2]):
            continue
        for x, y in itertools.product(a, b):
            if x.BoundBox.intersect(y.BoundBox) and x.common(y).Volume > 1e-6 * T**3:
                one[2] = two[2] = True
                break
