# SPDX-License-Identifier: LGPL-2.1-or-later
"""To Object on a face that is a piece of a smooth skin (no Qt, no document).

A finished form (form_brep) looks like one face but is several free-form patches; no line is drawn
between them, so nobody can know which one was clicked, or that the profile reaches over its rim.
FreeCAD's "up to face" stretches the one patch far past its rim, where it goes anywhere: a post on
a knob came out at the bottom, 48 mm under it, and nothing said so. So such a face stands for the skin it
is a piece of: skin(), everything that runs on smoothly. Only a face on the far side of the body stands
for itself and those that touch it, beside() (extrude_prism.build)."""

from . import shape_id

_KEPT = []  # [(shape_id, {face number: [numbers it runs on into]})], newest first
KEPT = 3


def _joins(shape):
    from . import edge_faces, form_lines

    now = shape_id.of(shape)
    for key, found in _KEPT:
        if key == now:
            return found
    sides, found = edge_faces.of(shape), {}
    for edge, one, two in form_lines._pairs(shape):
        if form_lines._normals(one, two, form_lines._places(edge)) is None:
            continue
        a, b = sides.number(one), sides.number(two)
        if a and b:
            found.setdefault(a, set()).add(b)
            found.setdefault(b, set()).add(a)
    _KEPT.insert(0, (now, found))
    del _KEPT[KEPT:]
    return found


def is_piece(shape, face_name):
    """True for a free-form face that runs on smoothly into a face beside it."""
    try:
        face = shape.getElement(face_name)
        if face.Surface.TypeId not in ("Part::GeomBSplineSurface", "Part::GeomBezierSurface"):
            return False
        return bool(_joins(shape).get(int(face_name[4:])))
    except Exception:
        return False


def skin(shape, face_name):
    """["FaceN", ...] of all faces the clicked one runs on into smoothly, itself first."""
    joins, start = _joins(shape), int(face_name[4:])
    seen, todo = [start], [start]
    while todo:
        for other in sorted(joins.get(todo.pop(), ())):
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
