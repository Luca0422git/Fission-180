# SPDX-License-Identifier: LGPL-2.1-or-later
"""The triangles of a shape without a face left out.

OpenCASCADE's mesher (BRepMesh) gives nothing at all for some valid flat faces: those a round narrows to a point where the
two edges touch, as at the end of a 1 mm fillet along a pocket in a rod's side. Whether it does depends on how the edges
happen to be divided, so on the deviation asked for. The mesh then has a hole of that face: a slicer complains or prints
nonsense. 88 of 916 meshes of made-up rods were so (2026-12-30); each came whole a little finer. FreeCAD's own hole filler
closed none of them.

Such a face comes out empty by itself just as it does in the part, at the same settings (37 of 37), so the finer setting is
looked for on that face alone and the whole part is made once more at most. No GUI code."""

from . import log

FINER = (0.8, 0.7, 0.5, 0.35, 0.25)  # times the deviation asked for, tried in turn
_SAID = []  # what the log has said: a dialog counts the triangles, then the export makes them


def of(shape, deviation, angle, segments=False):
    """The triangles of `shape` at a surface `deviation` (mm) and an `angle` (radians) as FreeCAD's mesher makes them;
    when it left faces out, those of a finer deviation that has them all. `segments`: the mesh knows which triangles are
    on which face (getSegment)."""
    mesh = _made(shape, deviation, angle, segments)
    if _closed(mesh):
        return mesh
    part = _finer(shape, mesh, deviation, angle)
    if part is None:
        return mesh
    said = (shape.hashCode(), deviation, angle)
    if said not in _SAID:
        _SAID.append(said)
        del _SAID[:-50]
        log("mesh: a face came out empty at %g mm, so the part is made at %g mm" % (deviation, deviation * part))
    # (without the triangles that are there: they would be taken again)
    return _made(shape.copy(True, False), deviation * part, angle, segments)


def _finer(shape, mesh, deviation, angle):
    """The part of `deviation` at which no face of `shape` is left out, or None: none is at `deviation`, or some are at
    each of them."""
    left = _left_out(_open_all_round(shape, mesh), deviation, angle)
    if not left:
        return None
    return next((part for part in FINER if not _left_out(left, deviation * part, angle)), None)


def _left_out(faces, deviation, angle):
    """Those of `faces` the mesher gives no triangle."""
    if not faces:
        return []
    import Part

    alone = Part.makeCompound(faces).copy(True, False)
    mesh = _made(alone, deviation, angle, True)
    if mesh.countSegments() != len(faces):
        return []
    return [face for i, face in enumerate(faces) if not mesh.getSegment(i)]


def _open_all_round(shape, mesh):
    """The faces of `shape` that may be missing in `mesh`: each of their corners is on an open edge of it. (A sliver
    narrower than its own tolerance leaves no hole.)"""
    import numpy as np

    from . import mesh as mesh_steps

    raw = mesh_steps._bms(mesh)
    if raw is None:
        return []
    points, facets = raw
    free = facets[:, 3:] == 0xFFFFFFFF  # (no neighbour at the edge from this corner to the next)
    ends = np.concatenate([facets[:, :3][free], np.roll(facets[:, :3], -1, axis=1)[free]])
    ends = points[np.unique(ends)].astype(float)
    if not len(ends):
        return []
    near = {}

    def on_open(corner):
        key = corner.hashCode()
        if key not in near:
            spot = np.array(tuple(corner.Point))
            reach = max(1e-4, 1e-6 * float(np.abs(spot).max()))  # (a mesh's points are single precision)
            near[key] = bool((np.abs(ends - spot).max(axis=1) < reach).any())
        return near[key]

    return [face for face in shape.Faces if all(map(on_open, face.Vertexes)) and _seen(face)]


def _seen(face):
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
