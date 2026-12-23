# SPDX-License-Identifier: LGPL-2.1-or-later
"""To Object on a face that is a piece of a smooth skin (no Qt, no document).

A finished form (form_brep) looks like one face but is several free-form patches; no line is drawn
between them, so nobody can know which one was clicked, or that the profile reaches over its rim.
FreeCAD's "up to face" stretches the one patch far past its rim, where it goes anywhere: a post on
a knob came out at the bottom, 48 mm under it, and nothing said so. So such a face stands for the skin it
is a piece of: skin(), everything that runs on smoothly. Only a face on the far side of the body stands
for itself and those that touch it, beside() (extrude_prism.build)."""

from . import shape_id

_KEPT = []  # [(shape_id, {face number: the numbers it runs on into})], newest first
KEPT = 3


def _joins(shape, number):
    """The faces that face `number` runs on into smoothly (looked at once for each face asked for: a big part
    has thousands of edges)."""
    from . import edge_faces, form_lines, seam_edges

    now = shape_id.of(shape)
    found = next((kept for key, kept in _KEPT if key == now), None)
    if found is None:
        found = {}
        _KEPT.insert(0, (now, found))
        del _KEPT[KEPT:]
    if number not in found:
        sides, out = edge_faces.of(shape), set()
        face = shape.getElement("Face%d" % number)
        for edge in face.Edges:
            if seam_edges._degenerate(edge):
                continue
            others = [f for f in sides.faces(edge) if not f.isSame(face)]
            if len(others) == 1 and form_lines._normals(face, others[0], edge, form_lines._places(edge)) is not None:
                out.add(sides.number(others[0]))
        found[number] = out - {None}
    return found[number]


def is_piece(shape, face_name):
    """True for a free-form face that runs on smoothly into a face beside it."""
    try:
        face = shape.getElement(face_name)
        if face.Surface.TypeId not in ("Part::GeomBSplineSurface", "Part::GeomBezierSurface"):
            return False
        return bool(_joins(shape, int(face_name[4:])))
    except Exception:
        return False


def skin(shape, face_name):
    """["FaceN", ...] of all faces the clicked one runs on into smoothly, itself first."""
    start = int(face_name[4:])
    seen, todo = [start], [start]
    while todo:
        for other in sorted(_joins(shape, todo.pop())):
            if other not in seen:
                seen.append(other)
                todo.append(other)
    return ["Face%d" % n for n in seen]


def beside(shape, face_name):
    """Those of skin() that touch the clicked face, at a corner too, itself first."""
    face = shape.getElement(face_name)
    corners = {v.hashCode() for v in face.Vertexes}
    out = [face_name]
    for name in skin(shape, face_name)[1:]:
        if any(v.hashCode() in corners for v in shape.getElement(name).Vertexes):
            out.append(name)
    return out
