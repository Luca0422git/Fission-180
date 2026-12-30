# SPDX-License-Identifier: LGPL-2.1-or-later
"""The triangles of a shape without a face left out.

OpenCASCADE's mesher (BRepMesh) gives nothing at all for some valid flat faces: those a round narrows to a point where the
two edges touch, as at the end of a 1 mm fillet along a pocket in a rod's side. Whether it does depends on how the edges
happen to be divided, so on the deviation asked for. The mesh then has a hole of that face: a slicer complains or prints
nonsense. 88 of 916 meshes of made-up rods were so (2026-12-30); each came whole a little finer. FreeCAD's own hole filler
closed none of them.

Such a face comes out empty by itself just as it does in the part, at the same settings (37 of 37), so the finer setting is
looked for on that face alone and the whole part is made once more at most.

A second fault of the same mesher: a face loses only a corner between two of its short edges, and the gap has four or so
edges (seen in a big design). There a finer mesh of the whole part is tried, three times at most and not when the first
one took long. Two solids that touch along an edge are open to FreeCAD's test too; nothing is missing there. No GUI
code."""

import time

from . import log

FINER = (0.8, 0.7, 0.5, 0.35, 0.25)  # times the deviation asked for, tried in turn
GAP = (0.5, 0.3, 0.15)  # the same for the whole part, when no whole face is missing
LONG_S = 1.0  # of work for one mesh: longer, and the whole part is not tried again and again
_SAID = []  # what the log has said: a dialog counts the triangles, then the export makes them


def of(shape, deviation, angle, segments=False):
    """The triangles of `shape` at a surface `deviation` (mm) and an `angle` (radians) as FreeCAD's mesher makes them;
    when it left something out, those of a finer deviation that has it all. `segments`: the mesh knows which triangles
    are on which face (getSegment)."""
    began = time.process_time()
    mesh = _made(shape, deviation, angle, segments)
    took = time.process_time() - began
    if _closed(mesh):
        return mesh
    ends = _gaps(mesh)
    if ends is None or not len(ends):
        return mesh
    left = _left_out(_open_all_round(shape, ends), deviation, angle)
    parts = [part for part in FINER if left and not _left_out(left, deviation * part, angle)][:1]
    if took < LONG_S and shape.Solids and all(shell.isClosed() for shell in shape.Shells):
        parts += [part for part in GAP if part < min(parts, default=1.0)]
    best, missing, at = mesh, len(ends), 1.0
    for part in parts:
        # (without the triangles that are there: they would be taken again)
        finer = _made(shape.copy(True, False), deviation * part, angle, segments)
        ends = () if _closed(finer) else _gaps(finer)
        if ends is not None and len(ends) < missing:
            best, missing, at = finer, len(ends), part
        if not missing:
            break
    if best is not mesh:
        _say(shape, deviation, deviation * at, angle)
    return best


def _say(shape, deviation, finer, angle):
    said = (shape.hashCode(), deviation, angle)
    if said not in _SAID:
        _SAID.append(said)
        del _SAID[:-50]
        log("mesh: a piece was missing at %g mm, so the part is made at %g mm" % (deviation, finer))


def _gaps(mesh):
    """The points at the ends of the edges with a triangle on one side only, or None when it cannot be told."""
    import numpy as np

    from . import mesh as mesh_steps

    raw = mesh_steps._bms(mesh)
    if raw is None:
        return None
    points, facets = raw
    free = facets[:, 3:] == 0xFFFFFFFF  # (no neighbour at the edge from this corner to the next)
    ends = np.stack([facets[:, :3][free], np.roll(facets[:, :3], -1, axis=1)[free]], axis=1)
    pairs, times = np.unique(np.sort(ends, axis=1), axis=0, return_counts=True)
    # (an edge where two solids touch has four triangles and no neighbour: nothing is missing)
    return points[np.unique(pairs[times == 1])].astype(float)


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


def _open_all_round(shape, ends):
    """The faces of `shape` that may be missing: each of their corners is one of the points `ends` (_gaps). (A sliver
    narrower than its own tolerance leaves no hole.)"""
    import numpy as np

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
