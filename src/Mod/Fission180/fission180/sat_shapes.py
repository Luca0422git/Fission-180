# SPDX-License-Identifier: LGPL-2.1-or-later
"""SAT bodies (sat_core: flat faces only) as FreeCAD solids, and back. Needs FreeCAD's Part."""

import math

from . import sat_core as core
from .sat_core import SatError
from .i18n import tr


def read(path):
    """[(solid or open shell, is it a surface)] of a SAT file."""
    with open(path, "rb") as handle:
        data = handle.read()
    if b"\0" in data[:200]:
        raise SatError(tr("it is a binary ACIS file (SAB), whose form is not published"))
    found = []
    for body in core.read_sat(data.decode("utf-8", "replace")):
        found.append(_solid(body))
    return found


def _solid(body):
    import FreeCAD as App
    import Part

    from .shell_solid import solid_of

    closed, sheets = [], []
    for faces in body["shells"]:
        made = []
        for loops in faces:
            wires = [Part.makePolygon([App.Vector(*p) for p in c + c[:1]]) for c in loops]
            try:
                made += Part.makeFace(wires, "Part::FaceMakerBullseye").Faces
            except Exception as exc:
                raise SatError(tr("a face of it is not flat ({error})", error=str(exc)))
        whole = Part.makeCompound(made)
        whole.sewShape()
        for shell in whole.Shells or [Part.Shell(made)]:
            (closed if shell.isClosed() else sheets).append(shell)
    if not closed:
        return (sheets[0] if len(sheets) == 1 else Part.makeCompound(sheets)), True
    solids = sorted((solid_of(s) for s in closed), key=lambda s: -s.Volume)
    solid = solids[0]
    for hollow in solids[1:]:  # (the other shells of a lump are its hollows)
        solid = solid.cut(hollow)
    if solid.ShapeType != "Solid" and len(solid.Solids) == 1:
        solid = solid.Solids[0]
    if not solid.isValid():
        raise SatError(tr("its faces do not make a solid"))
    return solid, False


def _corners(wire, normal, outside):
    points = [v.Point for v in wire.OrderedVertexes]
    corners = [(p.x, p.y, p.z) for p in points]
    if len(corners) < 3:
        raise SatError(tr("A face has an edge that goes round."))
    turn = core.newell(corners)
    along = sum(a * b for a, b in zip(turn, (normal.x, normal.y, normal.z)))
    return corners if (along > 0) == outside else corners[::-1]


def text_of(named_shapes):
    """The SAT text of [(name, shape)] (mm). SatError names the body that cannot be written."""
    import Part

    found = []
    for name, shape in named_shapes:
        for solid in shape.Solids:
            shells = []
            for shell in solid.Shells:
                faces = []
                for face in shell.Faces:
                    straight = all(isinstance(e.Curve, (Part.Line, Part.LineSegment)) for e in face.Edges)
                    if not straight or not isinstance(face.Surface, Part.Plane):
                        if not straight or not _flat(face):
                            raise SatError(core.curved_out(name))
                    normal = face.normalAt(*_middle(face))
                    outer = face.OuterWire
                    loops = [_corners(outer, normal, True)]
                    loops += [
                        _corners(w, normal, False) for w in face.Wires if not w.isSame(outer)
                    ]
                    faces.append(loops)
                shells.append(faces)
            found.append({"shells": shells})
    return core.sat_text(found)


def _middle(face):
    a, b, c, d = face.ParameterRange
    return (a + b) / 2.0, (c + d) / 2.0


def _flat(face):
    """A flat face whose surface is stored as something else (a loft's, an extruded line's)."""
    try:
        plane = face.findPlane()
        return plane is not None and not math.isnan(face.Area)
    except Exception:
        return False
