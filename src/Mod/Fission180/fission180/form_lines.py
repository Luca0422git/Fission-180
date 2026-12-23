# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: a finished form shows no line where its surface runs on smoothly, only creases and open edges
(that Fusion draws it so is a guess). The solid is several surfaces that join without a crease;
seam_edges asks here which lines of a body are such joins, so they are not drawn, hovered or picked.

A later step keeps the joins (a cut trims them) or makes them again deeper in the body (a Shell's inside).
Both are found by place: on a join of the Form step, or straight under one. The edge of a fillet is
neither, and stays drawn. After a step that moves the material elsewhere (a mirrored copy, a Move)
the joins are not known again there and seam_edges' own rule is what counts.

No Qt, and FreeCAD only inside the functions (form_tools.load imports every form_*.py)."""

from . import seam_edges

ALONG = (0.15, 0.5, 0.85)  # where along an edge it is looked at
SMOOTH = 1e-5  # 1 - cos of the angle between the faces at a join
ON = 1e-3  # mm: a place this near a join is on it
_JOINS = {}  # (document, Form step) -> (its shape's id, its smooth joins)


def forget(doc_name, name=None):
    for key in [k for k in _JOINS if k[0] == doc_name and name in (None, k[1])]:
        del _JOINS[key]


def steps_of(obj):
    """The Form steps of the body `obj` is or stands in."""
    from . import bodies

    body = bodies.body_of(obj)
    if body is None:
        return []
    return [o for o in body.Group if bodies.kind(o) == "Form" and not getattr(o, "Suppressed", False)]


def stamp(obj):
    """What the lines depend on: () for a body without a form."""
    try:
        from . import shape_id

        return tuple(("form", o.Name, shape_id.of(o.Shape)) for o in steps_of(obj))
    except Exception:
        return ()


def _places(edge):
    first, last = edge.FirstParameter, edge.LastParameter
    return [edge.valueAt(first + (last - first) * part) for part in ALONG]


def _normals(one, two, edge, places):
    """The normals at the places when both faces run on into each other all along, else None."""
    out, ways = [], (seam_edges._way(one, edge), seam_edges._way(two, edge))
    first, last = edge.FirstParameter, edge.LastParameter
    for p, part in zip(places, ALONG):
        a, b = (seam_edges._normal(f, p, w, first + (last - first) * part) for f, w in zip((one, two), ways))
        if a is None or b is None or a.dot(b) < 1.0 - SMOOTH:
            return None
        out.append(a)
    return out


def _pairs(shape):
    """[(edge, face, face)] of the edges two faces share."""
    seen = {}
    for face in shape.Faces:
        for edge in face.Edges:
            if not seam_edges._degenerate(edge):
                seen.setdefault(edge.hashCode(), []).append((edge, face))
    return [(on[0][0], on[0][1], on[1][1]) for on in seen.values()
            if len(on) == 2 and on[0][0].isSame(on[1][0]) and not on[0][1].isSame(on[1][1])]  # fmt: skip


def joins_of(step):
    from . import shape_id

    key, now = (step.Document.Name, step.Name), shape_id.of(step.Shape)
    kept = _JOINS.get(key)
    if kept is None or kept[0] != now:
        found = [e for e, a, b in _pairs(step.Shape) if _normals(a, b, e, _places(e)) is not None]
        kept = _JOINS[key] = (now, found)
    return kept[1]


def hidden(obj, shape):
    """The numbers of the edges of `shape` (obj's) that are smooth joins of its body's forms."""
    import Part

    from . import face_facts

    lines, here, which = [], shape.Placement, []
    for step in steps_of(obj):
        move = here.multiply(step.Shape.Placement.inverse())
        joins = joins_of(step)
        which.append((_JOINS[step.Document.Name, step.Name][0], tuple(round(x, 9) for x in move.toMatrix().A)))
        for line in joins:
            if not move.isIdentity():
                line = line.copy()
                line.transformShape(move.toMatrix())
            lines.append(line)
    if not lines:
        return set()
    numbers, whole, out = seam_edges._Numbers(shape), Part.Compound(lines), set()
    which = tuple(which)

    def is_join(edge, one, two, places):
        normals = _normals(one, two, edge, places)
        return normals is not None and _follows(whole, places, normals)

    for edge, one, two in _pairs(shape):
        places = _places(edge)
        other = face_facts.print_of(two)
        if other is None:
            join = is_join(edge, one, two, places)
        else:  # (two faces that came through the step as they were: known from the shape before)
            at = tuple(round(x, 6) for x in places[1])
            join = face_facts.kept(one, ("join", other, at, which), lambda: is_join(edge, one, two, places))
        if join:
            number = numbers.of(edge)
            if number is not None:
                out.add(number)
    return out


def _follows(whole, places, normals):
    """All places are on a join, or all as far straight under (or over) one."""
    import Part

    far = []
    for p, n in zip(places, normals):
        distance, pairs, _info = whole.distToShape(Part.Vertex(p))
        far.append(distance)
        if distance > ON:
            way = (pairs[0][0] - p).normalize()
            if abs(way.dot(n)) < 0.9999:
                return False
    return max(far) - min(far) <= 10 * ON


def sunk_corners(shape, hidden_edges):
    """{number of a corner from 0: a place a little inside the body} for the corners whose lines are all
    hidden, in the shape's own space (without its placement): drawn there they are out of sight, and
    every corner keeps its number."""
    import FreeCAD as App

    from . import face_facts

    shape = shape.copy(False)
    shape.Placement = App.Placement()
    corners, faces = shape.Vertexes, shape.Faces
    numbers = seam_edges._Numbers(shape)
    on, beside = {}, {}
    for n, corner in enumerate(corners):
        on.setdefault(corner.hashCode(), []).append(n)

    def number_of(vertex):
        return next((n for n in on.get(vertex.hashCode(), ()) if corners[n].isSame(vertex)), None)

    drawn = set()
    for face in faces:
        for edge in face.Edges:
            gone = seam_edges._degenerate(edge) or numbers.of(edge) in hidden_edges
            for vertex in edge.Vertexes:
                n = number_of(vertex)
                if n is None:
                    continue
                if not gone:
                    drawn.add(n)
                beside.setdefault(n, face)
    deep = 0.003 * shape.BoundBox.DiagonalLength
    out = {}
    for n, face in beside.items():
        if n in drawn:
            continue
        place = corners[n].Point
        normal = face_facts.kept(
            face, ("normal", *(round(x, 9) for x in place)), lambda: seam_edges._normal(face, place))  # fmt: skip
        if normal is not None:
            out[n] = place - normal * deep
    return out
