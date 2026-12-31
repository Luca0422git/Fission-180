# SPDX-License-Identifier: LGPL-2.1-or-later
"""The direction a drawing's view looks in, a hair beside it where FreeCAD would never finish.

Two halves of a sculpted body (a split controller, a mouse with its bottom) meet in one flat cut with a curved outline.
Seen straight onto that cut, both outlines lie on each other along the whole line of sight, and FreeCAD's search for the
lines one part hides of the other can run without end (some shapes take seconds, the same one pulled a little longer
never came back; the window could then not even be closed). Two millionths beside it, it takes seconds: a point 100 mm
nearer moves by 0.0002 mm on the sheet, which no size shows. The same goes for a modeled thread seen along its axis,
where the edges of all its turns are one circle.
"""

import FreeCAD as App

from . import flat_faces, kept_shape, long_faces, shape_read, thread_turns

V = App.Vector
HAIR = (1e-6, 2e-6)  # along the view's X and Y
BESIDE = "Fission180Beside"  # (on a view: it looks a hair beside its direction)
SAME = 1e-5  # mm: two cuts this near lie in one plane
FREE = ("BSplineCurve", "BezierCurve", "OffsetCurve")


def _bent(points):
    """True when the points lie in no plane."""
    first = points[0]
    ways = sorted((p - first for p in points[1:]), key=lambda way: -way.Length)
    normal = max((ways[0].cross(way) for way in ways[1:]), key=lambda n: n.Length)
    if normal.Length < 1e-12:
        return False
    normal.normalize()
    return any(abs(way.dot(normal)) > SAME for way in ways)


def _any_free(shape):
    """True when an edge of a part, or of a face, is a free curve."""
    none, curve = shape_read.of("Degenerated", "Edge"), shape_read.of("Curve", "Edge")
    return any(not none(edge) and type(curve(edge)).__name__ in FREE for edge in shape_read.of("Edges")(shape))


def _rims_of(shape):
    """[(which solid, its corners, the way it looks, the face)] of the flat faces with a free curve in their rim."""
    found, surface, corners_of = [], shape_read.of("Surface", "Face"), shape_read.of("Vertexes")
    for n, solid in enumerate(shape.Solids):
        if not _any_free(solid):  # (most parts: seconds for a big design's faces)
            continue
        for face in solid.Faces:
            if surface(face).__class__.__name__ in flat_faces.CURVED or not _any_free(face):
                continue
            corners = [v.Point for v in corners_of(face)]
            if not corners or len(corners) > 3 and _bent(corners):
                continue
            if not flat_faces.flat(face):  # (a shell's rim is flat, but no plane)
                continue
            u0, u1, v0, v1 = face.ParameterRange
            found.append((n, corners, face.normalAt((u0 + u1) / 2, (v0 + v1) / 2), face))
    return found


_RIMS = kept_shape.Kept(_rims_of)
_AXES = kept_shape.Kept(thread_turns.axes)
_COILS = kept_shape.Kept(long_faces.coils)
_COUNT = kept_shape.Kept(lambda shape: len(shape.Solids))


def _place(source):
    """Where a source's own coordinates stand in the design."""
    from . import bodies

    return kept_shape.place(source) if bodies.is_body(source) else App.Placement(source.Shape.Placement)


def _cuts(source, way):
    """[(which solid, height along `way`, +1 | -1, the face, its place)] of the rims of a source square to `way`."""
    rims = _RIMS.of(source)
    if not rims:
        return []
    place = _place(source)
    along = place.Rotation.inverted().multVec(way)
    up, found = place.Base.dot(way), []
    for n, corners, out, face in rims:
        side = out.dot(along)
        if abs(side) < 1 - 1e-9:
            continue
        heights = [p.dot(along) for p in corners]
        if max(heights) - min(heights) <= SAME:
            found.append(((source.Name, n), up + heights[0], 1 if side > 0 else -1, face, place))
    return found


def _box(face, place):
    import Part

    moved = Part.Shape(face)
    moved.Placement = place.multiply(moved.Placement)
    box = moved.BoundBox
    box.enlarge(10 * SAME)  # (a flat face has a flat box)
    return box


def meet(sources, way):
    """True when two of the sources' solids lie against each other in such a cut."""
    cuts = sorted((cut for source in sources for cut in _cuts(source, way)), key=lambda cut: cut[1])
    boxes = {}
    for i, a in enumerate(cuts):
        for j in range(i + 1, len(cuts)):
            b = cuts[j]
            if b[1] - a[1] >= SAME:
                break
            if a[0] == b[0] or a[2] == b[2]:
                continue
            for k, cut in ((i, a), (j, b)):
                if k not in boxes:
                    boxes[k] = _box(cut[3], cut[4])
            if boxes[i].intersect(boxes[j]):
                return True
    return False


def _threads(sources):
    """The axes of the parts' modeled threads, and of springs that are one long tube."""
    from . import drawing_light

    heavy = [s for s in sources if drawing_light.HEAVY.of(s)]
    return [_place(s).Rotation.multVec(V(*axis)) for s in heavy for axis in _AXES.of(s) + _COILS.of(s)]


def along_a_spring(part, way):
    """True when `way` (of a view) is the axis of such a spring in `part`: it is drawn as it is then."""
    turn, way = _place(part).Rotation, V(way).normalize()
    return any(abs(turn.multVec(V(*axis)).dot(way)) > 1 - 1e-9 for axis in _COILS.of(part) or ())


def look(sources, direction, across, axes=()):
    """The vector for a view's Direction: `direction`, or a hair beside it. `across`: the view's X; axes: of threads the
    parts get now."""
    from . import drawing_light

    way = V(*direction)
    try:
        way.normalize()
        sources = drawing_light.real(sources)
        # (along a modeled thread each turn's edges lie on those of all the others)
        along = any(abs(way.dot(V(axis).normalize())) > 1 - 1e-9 for axis in list(axes) + _threads(sources))
        if along or sum(_COUNT.of(s) or 0 for s in sources) > 1 and meet(sources, way):
            x = V(*across).normalize()
            return way + x * HAIR[0] + way.cross(x) * HAIR[1]
    except Exception as exc:
        from . import log

        log("a view's direction: %s" % exc)
    return V(*direction)


def aim(view, direction, across):
    """The view looks in `direction` (a hair beside it where that is needed)."""
    from . import drawing

    way = look(view.Source, direction, across)
    view.Direction = way
    drawing._add(view, "App::PropertyBool", BESIDE, (way - V(*direction)).Length > 0)


def aim_again(view, axes=()):
    """After its parts changed: a hair beside it where that is needed now. True when it changed."""
    if getattr(view, BESIDE, False):
        return False
    now = V(view.Direction)
    way = look(view.Source, tuple(now), tuple(view.XDirection), axes)
    if (way - now).Length < 1e-9:
        return False
    from . import drawing

    view.Direction = way
    drawing._add(view, "App::PropertyBool", BESIDE, True)
    return True
