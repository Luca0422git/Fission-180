# SPDX-License-Identifier: LGPL-2.1-or-later
"""Offset Face within a sketch: only the patch of the faces that an endless extrude of the sketch's areas covers moves:
a shallow pocket, or a word standing out. The walls run along the sketch's direction, also on a face that stands
at a slant to it (at a right angle to the face they were 0.15 mm off for a recess 0.3 deep at 46 degrees, 2026-12-24)."""

import FreeCAD as App

from . import merge_faces
from . import presspull_core as core

NEAR = 1e-6


def reach(base, areas, along, side):
    """The areas (faces, in the body) pushed endlessly along their sketch's direction: to both sides, or to the one it
    looks (`side` 1) or the other (-1)."""
    box = App.BoundBox(base.BoundBox)
    for area in areas:
        box.add(area.BoundBox)
    far = 2.0 * box.DiagonalLength + 10.0
    solids = []
    for area in areas:
        if side:
            solids.append(area.extrude(along * (far * side)))
        else:
            solids.append(area.translated(along * -far).extrude(along * (2.0 * far)))
    return solids[0] if len(solids) == 1 else solids[0].multiFuse(solids[1:])


def caps(faces, distance):
    """The faces where they come to lie."""
    from .partdown.faces import inside_point

    out = []
    for face in faces:
        if core.flat_faces.kind(face) == "Plane":
            out.append(face.translated(core.face_normal(face) * distance))
            continue
        for other in core.slab(face, distance).Faces:
            import Part

            far = face.distToShape(Part.Vertex(inside_point(other)[0]))[0]
            if abs(far - abs(distance)) < 1e-4:
                out.append(other)
    return out


def _walls(slab, faces, distance):
    """The slab's faces that stand between the faces and where they come to lie."""
    import Part

    from .partdown.faces import inside_point

    old, out = Part.makeCompound(faces), []
    for face in slab.Faces:
        far = old.distToShape(Part.Vertex(inside_point(face)[0]))[0]
        if NEAR < far < abs(distance) - NEAR:
            out.append(face)
    return out


def material(base, faces, distance, inside):
    """What comes off (or on) inside a prism."""
    import Part

    slabs = [core.slab(face, distance) for face in faces]
    slab = slabs[0] if len(slabs) == 1 else slabs[0].multiFuse(slabs[1:])
    piece = slab.common(inside)
    if piece.isNull() or not piece.Solids or piece.Volume < core.TOL:
        raise core.PressPullError("The sketch does not lie on those faces.")
    walls = _walls(slab, faces, distance)
    if walls and Part.makeCompound(walls).distToShape(piece)[0] < NEAR:
        # it reaches the edge of the faces, where their neighbours have to grow or shrink with them: the
        # faces moved as a whole say how
        whole = core.press_pull(base, faces, distance, False)
        piece = (whole.cut(base) if distance > 0 else base.cut(whole)).common(inside)
        if piece.isNull() or not piece.Solids:
            raise core.PressPullError("The sketch does not lie on those faces.")
    return piece


def offset_within(base, faces, distance, inside, refine=True, pieces=None):
    """`base` with the faces moved by `distance` inside the prism."""
    if abs(distance) < core.TOL:
        return base.copy()
    piece = material(base, faces, distance, inside)
    if pieces is not None:
        pieces.append(piece)
    result = core._combine(base, piece, distance)
    if refine:
        try:
            tidy = merge_faces.refined(result)
            if tidy.isValid() and tidy.Solids:
                result = tidy
        except Exception:
            pass
    if result.isNull() or not result.Solids or not result.isValid():
        raise core.PressPullError("The faces cannot be moved by %g mm inside this sketch." % distance)
    return result


def prism(obj):
    """What the sketch of an Offset Face step covers."""
    sketch, names = obj.Within
    along = sketch.Placement.Rotation.multVec(App.Vector(0, 0, 1))
    return reach(obj.BaseFeature.Shape, areas_of(sketch, names), along, obj.WithinSide)


def areas_of(sketch, names):
    """The areas of a sketch that a step takes, where they lie in the body."""
    out = []
    for name in names:
        area = (
            sketch.InternalShape.getElement(name[len("Internal") :]) if name.startswith("Internal") else
            sketch.Shape.getElement(name)
        ).copy()  # fmt: skip
        area.transformShape(sketch.Placement.toMatrix(), True)
        out.append(area)
    return out
