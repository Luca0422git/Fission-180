# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull on a flat face between free-form ones: the end of a loft, the flat bottom of a finished form
(needs FreeCAD's Part module, no GUI).

Press Pull carries the faces next to the moved one on until they meet it. Where two free-form neighbours meet
at a corner of it, OpenCASCADE never came back from looking for where they meet further on (2026-12-23)."""

from . import flat_faces
from .i18n import tr


def corner(base, faces):
    """Do two bounded freeform faces next to a moved face meet each other at a corner of it? To
    close a step there OpenCASCADE carries both on and looks for where they meet."""
    from . import presspull_blends

    try:
        index = presspull_blends._Index(base)
        moved = [index.which(f) for f in faces]
        near = {j for i in moved if i is not None for j, _edge in index.neighbours(i)} - set(moved)
        free = {
            j
            for j in near
            if type(index.faces[j].Surface).__name__ in ("BSplineSurface", "BezierSurface")
            and not flat_faces.flat(index.faces[j])
        }
        return any(k in free for j in free for k, _edge in index.neighbours(j) if k != j)
    except Exception:
        return False


def cut_down(base, faces, distance, refine=True):
    """A push of flat faces between freeform ones: the part cut along the moved planes, without
    the pieces that carry the faces. The slab straight under a face is too narrow where the
    sides lean in towards it (the top of a loft), and left a rim standing. None when a face is
    not flat or the result is not believable (the step then stays, with the note)."""
    from . import presspull_core, split

    if not all(flat_faces.flat(face) for face in faces):
        return None
    try:
        size = 2.0 * base.BoundBox.DiagonalLength
        middle = base.BoundBox.Center
        sheets = []
        for face in faces:
            normal = presspull_core.face_normal(face)
            on = face.Vertexes[0].Point + normal * distance
            on = middle + normal * (on - middle).dot(normal)
            sheets.append(_square(on, normal, size))
        pieces = split.split_shape(base, sheets)
    except Exception:
        return None
    return presspull_core._without(base, faces, pieces, refine)


def cut_alone(base, faces, distance, tool, refine=True):
    """cut_down where the push with slabs came to nothing: None unless it takes off about as much as the slabs
    (`tool`) hold."""
    if not corner(base, faces):
        return None
    made = cut_down(base, faces, distance, refine)
    if made is None or not 0.2 < (made.Volume - base.Volume) / -tool.Volume < 5.0:
        return None
    return made


def pushed(base, faces, distance, result, steps, refine=True, report=None):
    """(the part, the steps left in it) of a move whose `result` has `steps` between free-form faces. A push
    needs no carrying on: the part is cut off along the moved plane. A pull goes straight on, and
    presspull_core's note says so."""
    from . import presspull_core

    whole = cut_down(base, faces, distance, refine) if distance < 0 else None
    if whole is None or not presspull_core._near_steps(result, whole, steps, distance):
        return result, steps
    if report is not None and _pushed_away(base, faces, distance):
        report.append(_ROUND_GONE)
    return whole, []


_ROUND_GONE = (
    tr("The narrow faces round the moved one (a rounding, a bevel) are gone: it was pushed deeper than "
    "they reach. Put the Fillet or Chamfer after this step to have it on the new edge.")
)


def _pushed_away(base, faces, distance):
    """Does a neighbour of a pushed flat face lie wholly above the face's new place?"""
    from . import presspull_blends, presspull_core

    try:
        index = presspull_blends._Index(base)
        moved = [index.which(f) for f in faces]
        for i in moved:
            normal = presspull_core.face_normal(index.faces[i])
            on = index.faces[i].Vertexes[0].Point + normal * distance
            for j, _edge in index.neighbours(i):
                if j not in moved and all(
                    (v.Point - on).dot(normal) > 1e-6 for v in index.faces[j].Vertexes
                ):
                    return True
    except Exception:
        pass
    return False


def _square(middle, normal, size):
    """A flat square face, `size` wide, round `middle`."""
    import FreeCAD as App
    import Part

    turn = App.Rotation(App.Vector(0, 0, 1), normal)
    corners = ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5), (-0.5, -0.5))
    points = [middle + turn.multVec(App.Vector(x * size, y * size, 0)) for x, y in corners]
    return Part.Face(Part.makePolygon(points))
