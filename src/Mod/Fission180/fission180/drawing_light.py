# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a drawing's view draws of a part with modeled threads, or with other long free-form faces: a hidden copy of it
that draws the same lines in a small part of the time (thread_turns.py, long_faces.py; no Qt).

An M10 x 40 bolt took 11 seconds for each view from the side and more than ten minutes seen along its axis, again after
every change; its copy takes one and a half, and 25. The view gets the copy as its Source; what the view shows
stays the part (Fission180CutSources, as for a breakout or an exploded view: drawing._view_sources), so sizes, notes, the
parts list and sections go by the part. There is one copy for a part, whatever the number of its views.

    copy.Parts        [the part]
    copy.Fission180Type "DrawingDepth": like the other hidden copies a drawing draws from
"""

import FreeCAD as App

from . import kept_shape, log, warn

PROP = "Fission180LightCopy"  # (on the copy: true)


class LightCopy:
    """The part as light() gives it, where the part stands. It links the part, so a recompute makes it again
    before the views that draw it."""

    def __init__(self, obj):
        obj.Proxy = self
        obj.addProperty("App::PropertyLinkListGlobal", "Parts", "Drawing", "The part it stands for", 4)
        obj.addProperty("App::PropertyBool", PROP, "Drawing", "A part with modeled threads or long free-form faces, for its drawings", 4)
        setattr(obj, PROP, True)

    def execute(self, obj):
        import Part

        part = part_of(obj)
        try:
            shape = shape_of(part) if part is not None else Part.Shape()
            obj.Placement = shape.Placement  # (first: in a recompute FreeCAD puts the shape where this says)
            obj.Shape = shape
        except Exception as exc:
            warn("the drawing's copy of %s: %s" % (getattr(part, "Label", "?"), exc))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


_MADE = []  # [(a part's own solid, its light one)]: the last ones (work it out once for the same shape)
MADE_KEPT = 12


def light(shape):
    """The shape with its threads or its other long faces in pieces, remembered."""
    from . import long_faces, thread_turns

    if not is_heavy(shape):
        return shape
    for known, made in _MADE:
        if known.isPartner(shape):
            break
    else:
        bare = shape.copy(False)
        bare.Placement = App.Placement()
        made = thread_turns.light(bare)
        if made is bare:
            made = long_faces.light(bare)
        _MADE.insert(0, (shape, made))
        del _MADE[MADE_KEPT:]
    out = made.copy(False)
    out.Placement = shape.Placement
    return out


def shape_of(part):
    """A part's light solid in the design's coordinates."""
    out = light(part.Shape)
    if out is part.Shape:
        out = out.copy(False)
    parent = part.getParentGeoFeatureGroup()
    if parent is not None:
        out.Placement = parent.getGlobalPlacement().multiply(out.Placement)
    return out


def is_heavy(shape):
    """True for a solid with a thread that is one long face a side, or with other long free-form faces."""
    from . import long_faces, thread_turns

    if shape is None or shape.isNull():
        return False
    for face in shape.Faces:
        surface = face.Surface
        if type(surface).__name__ == "BSplineSurface" and surface.NbUPoles == 2:
            low, high = face.ParameterRange[2:]
            if high - low >= thread_turns.LONG and surface.VDegree > 3:
                return True
    return long_faces.is_long(shape)


HEAVY = kept_shape.Kept(is_heavy)  # (each look at a drawing asks it of every part of every view)


def is_copy(obj):
    return bool(getattr(obj, PROP, False))


def part_of(copy):
    parts = [p for p in copy.Parts if p is not None]
    return parts[0] if parts else None


def real(sources):
    """The parts these sources stand for (a view's Source, its light copies as their parts)."""
    out = []
    for source in sources:
        part = part_of(source) if is_copy(source) else source
        if part is not None:
            out.append(part)
    return out


def copy_for(part, make=True):
    for user in part.InList:
        if is_copy(user) and part_of(user) is part:
            return user
    if not make:
        return None
    from . import drawing

    copy = part.Document.addObject("Part::FeaturePython", "DrawnPart")
    LightCopy(copy)
    drawing._mark(copy, "DrawingDepth")
    drawing._set_shown(copy, False)
    copy.Label = "%s, for the drawings" % part.Label
    copy.Parts = [part]
    copy.recompute()
    copy.purgeTouched()
    return copy


def takes(view):
    """True for a view that draws parts of the design as they are (no breakout, exploded view or configuration: these
    have a copy of their own, made of light parts)."""
    from . import drawing

    if view.TypeId not in (drawing.PART_VIEW, drawing.ITEM, drawing.BROKEN):
        return False
    return not any(
        drawing.kind(s) == "DrawingDepth" and not is_copy(s) for s in view.Source if drawing.alive(s)
    )


def settle(view, also=()):
    """The view draws the light copies of its parts with modeled threads or long faces. also: names of parts that get such
    a thread now. True when it changed."""
    from . import drawing, drawing_sight

    if not takes(view):
        return False
    parts = [p for p in real(drawing._view_sources(view)) if drawing.alive(p)]
    wanted = []
    for part in parts:
        if part.Name not in also and HEAVY.of(part) and drawing_sight.along_a_spring(part, view.Direction):
            wanted.append(part)
            continue
        copy = copy_for(part, make=part.Name in also or bool(HEAVY.of(part)))
        wanted.append(copy or part)
    changed = False
    if [s.Name for s in wanted] != [s.Name for s in view.Source]:
        if any(is_copy(s) for s in wanted):
            drawing._add(view, "App::PropertyLinkListGlobal", "Fission180CutSources", parts)
        view.Source = wanted
        changed = True
    return drawing_sight.aim_again(view) or changed


def prepare(part, axes=()):
    """A thread of `part` is modeled from now on: the views that show it draw its light copy from the very next
    recompute on (the first one with the whole thread could take minutes, and cannot be stopped)."""
    from . import drawing, drawing_sight

    if part is None:
        return
    try:
        for page in drawing.all_pages(part.Document):
            for view in drawing.all_views(page):
                if takes(view) and any(p is part for p in real(drawing._view_sources(view))):
                    settle(view, (part.Name,))
                    drawing_sight.aim_again(view, axes)
    except Exception as exc:
        log("views of a part that gets a modeled thread: %s" % exc)


def refresh(page):
    """After a change: views of parts that have modeled threads now, copies whose part stands elsewhere. Returns the
    views to be drawn again."""
    from . import drawing

    again = []
    for view in drawing.all_views(page):
        try:
            if settle(view):
                again.append(view)
            for source in view.Source:
                if is_copy(source) and _moved(source):
                    source.recompute()
                    source.purgeTouched()
        except Exception as exc:
            warn("view %s: %s" % (view.Label, exc))
    return again


def _moved(copy):
    part = part_of(copy)
    if part is None or part.Shape.isNull() or copy.Shape.isNull():
        return False
    parent = part.getParentGeoFeatureGroup()
    place = part.Shape.Placement
    if parent is not None:
        place = parent.getGlobalPlacement().multiply(place)
    return not place.isSame(copy.Shape.Placement, 1e-9)


def unused(doc, going=()):
    """The names of the copies no view draws any more, but for the views named in `going`."""
    from . import drawing

    return [
        o.Name
        for o in doc.Objects
        if is_copy(o) and not any(drawing.is_view(u) and u.Name not in going for u in o.InList)
    ]
