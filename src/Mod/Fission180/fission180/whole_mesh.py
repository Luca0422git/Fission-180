# SPDX-License-Identifier: LGPL-2.1-or-later
"""The triangles of a shape without a face left out.

OpenCASCADE's mesher (BRepMesh) gives nothing at all for some valid flat faces: those a round narrows to a point where the
two edges touch, as at the end of a 1 mm fillet along a pocket in a rod's side. Whether it does depends on how the edges
happen to be divided, so on the deviation asked for. The mesh then has a hole of that face: a slicer complains or prints
nonsense. 88 of 916 meshes of made-up rods were so (2026-12-30); each came whole a little finer. FreeCAD's own hole filler
closed none of them. No GUI code."""

from . import log

FINER = (0.8, 0.7, 0.5, 0.35, 0.25)  # times the deviation asked for, tried in turn


def of(shape, deviation, angle, segments=False):
    """The triangles of `shape` at a surface `deviation` (mm) and an `angle` (radians) as FreeCAD's mesher makes them;
    when it left faces out, the first finer ones that have them all. `segments`: the mesh knows which triangles are on
    which face (getSegment)."""
    mesh = _made(shape, deviation, angle, segments)
    if _closed(mesh) or not left_out(shape, mesh if segments else _made(shape, deviation, angle, True)):
        return mesh
    for part in FINER:
        copy = shape.copy(True, False)  # (without triangles: those that are there would be taken again)
        finer = _made(copy, deviation * part, angle, True)
        if not left_out(copy, finer):
            log("mesh: a face came out empty at %g mm, so it was made at %g mm" % (deviation, deviation * part))
            return finer if segments else _made(copy, deviation * part, angle, False)
    return mesh


def left_out(shape, mesh):
    """The numbers of the faces of `shape` that have no triangle in `mesh` (made with segments), slivers aside."""
    faces = shape.Faces
    if mesh.countSegments() != len(faces):
        return []
    return [i for i, face in enumerate(faces) if not mesh.getSegment(i) and _seen(face)]


def _seen(face):
    """The face is wide enough to leave a hole: a sliver narrower than its own edges' tolerance leaves none."""
    around = sum(edge.Length for edge in face.Edges)
    return around > 0 and 2.0 * face.Area / around > 10.0 * max(face.Tolerance, 1e-6)


def _made(shape, deviation, angle, segments):
    import MeshPart

    more = {"Segments": True} if segments else {}
    return MeshPart.meshFromShape(
        Shape=shape, LinearDeflection=float(deviation), AngularDeflection=float(angle), Relative=False, **more
    )


def _closed(mesh):
    from . import export

    return export._closed(mesh)
