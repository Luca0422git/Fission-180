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

from . import flat_faces

V = App.Vector
HAIR = (1e-6, 2e-6)  # along the view's X and Y
BESIDE = "Fission180Beside"  # (on a view: it looks a hair beside its direction)
SAME = 1e-5  # mm: two cuts this near lie in one plane
FREE = ("BSplineCurve", "BezierCurve", "OffsetCurve")


def _cuts(shape, way):
    """[(height along `way`, +1 | -1, its box)] of the flat faces square to `way` with a free curve in their rim."""
    found = []
    for face in shape.Faces:
        heights = [v.Point.dot(way) for v in face.Vertexes]
        if not heights or max(heights) - min(heights) > SAME:
            continue
        if not any(not e.Degenerated and type(e.Curve).__name__ in FREE for e in face.Edges):
            continue
        u0, u1, v0, v1 = face.ParameterRange
        out = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2).dot(way)
        if abs(out) < 1 - 1e-9 or not flat_faces.flat(face):  # (a shell's rim is flat, but no plane)
            continue
        found.append((heights[0], 1 if out > 0 else -1, face.BoundBox))
    return found


def meet(shapes, way):
    """True when two of the shapes lie against each other in such a cut."""
    cuts = [(n, cut) for n, shape in enumerate(shapes) for cut in _cuts(shape, way)]
    return any(
        n < m and a[1] != b[1] and abs(a[0] - b[0]) < SAME and a[2].intersect(b[2])
        for n, a in cuts for m, b in cuts
    )  # fmt: skip


def _solids(sources):
    from . import bodies

    found = []
    for source in sources:
        shape = bodies.global_shape(source) if bodies.is_body(source) else getattr(source, "Shape", None)
        if shape is not None and not shape.isNull():
            found += shape.Solids
    return found


def _threads(sources):
    """The axes of the parts' modeled threads."""
    from . import thread_turns

    found = []
    for source in sources:
        for axis in thread_turns.axes(getattr(source, "Shape", None)):
            found.append(_turned(source).multVec(V(*axis)))
    return found


def _turned(source):
    from . import bodies

    parent = source.getParentGeoFeatureGroup() if bodies.is_body(source) else None
    return parent.getGlobalPlacement().Rotation if parent is not None else App.Rotation()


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
        solids = _solids(sources) if not along else ()
        if along or len(solids) > 1 and meet(solids, way):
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
