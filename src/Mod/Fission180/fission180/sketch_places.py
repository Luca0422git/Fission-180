# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where another part stood when a sketch took something from it. No Qt.

Fusion works a projection out at the sketch's place in the timeline: "If the component is moved
after the sketch, the projected geometry will compute before the component is moved" (Jeff
Strater, Autodesk, forum: "How to update a projected geometry when the projecting component
has been moved"). So what a sketch takes from another component follows that part when it
CHANGES, and not when a joint or Move moves it later: a mechanism that turns would otherwise
reshape what was modelled on it. components.ReferenceCopy (Project) does this for the flat
curves; this module does it for what is kept beside a sketch: included, Project to Surface,
Isoparametric and intersection curves, what a 3D constraint names, the point an extrude ends on.

`Frames` (hidden, on the object that takes the elements) keeps, per element of another body or
component, where that part stood for the sketch's own when it was picked. Nothing is kept for
elements of the sketch's own body: they always are where they are. An object saved before this
existed gets its frames the next time it is computed.
"""

import FreeCAD as App

from . import warn

FRAMES = "Frames"
SAME = 1e-9


def parent(obj):
    try:
        return obj.getParentGeoFeatureGroup()
    except Exception:
        return None


def _standing(group):
    return group.getGlobalPlacement() if group is not None else App.Placement()


def home_of(obj):
    """What `obj` belongs to: its sketch's body or component (a companion of a sketch), else
    its own body."""
    from . import sketch_companions

    sketch = sketch_companions.owner(obj)
    return parent(sketch if sketch is not None else obj)


def _text(name, sub, place):
    q, b = place.Rotation.Q, place.Base
    return "|".join([name, sub] + [repr(float(v)) for v in (b.x, b.y, b.z) + tuple(q)])


def _read(text):
    try:
        name, sub, *numbers = text.split("|")
        v = [float(n) for n in numbers]
        return name, sub, App.Placement(App.Vector(*v[:3]), App.Rotation(*v[3:7]))
    except Exception:
        return None


def _same(a, b):
    return (a.Base - b.Base).Length < 1e-7 and a.Rotation.isSame(b.Rotation, SAME)


def frame(obj, linked, sub):
    """(where the part of `linked` stood for the home of `obj` when `sub` was picked, where it
    stands now), or None for something of the same body."""
    home, theirs = home_of(obj), parent(linked)
    if home is theirs:
        return None
    now = _standing(home).inverse().multiply(_standing(theirs))
    sub = (sub or "").lstrip("?")
    rows = [r for r in map(_read, getattr(obj, FRAMES, None) or []) if r is not None]
    of_it = [r for r in rows if r[0] == linked.Name]
    row = next((r for r in of_it if r[1] == sub), None)
    if row is not None:
        return row[2], now
    # (FreeCAD gave the element another number: the frame of the same part's other picks)
    kept = of_it[-1][2] if of_it else now
    _store(obj, linked, sub, kept)
    return kept, now


def _store(obj, linked, sub, place):
    try:
        if FRAMES not in obj.PropertiesList:
            # hidden, no recompute: writing it while the object is computed changes nothing else
            obj.addProperty(
                "App::PropertyStringList", FRAMES, "Fission180", "Where the other parts stood", 28
            )
        rows = [
            t for t in getattr(obj, FRAMES) if not t.startswith("%s|%s|" % (linked.Name, sub))
        ]
        setattr(obj, FRAMES, rows + [_text(linked.Name, sub, place)])
    except Exception as exc:
        warn("sketch: %s" % exc)


def picked(obj, linked, sub):
    """`sub` of `linked` is picked now (again): it is taken where its part stands now. Returns
    True when that is another place than before."""
    found = frame(obj, linked, sub)
    if found is None:
        return False
    kept, now = found
    if _same(kept, now):
        return False
    _store(obj, linked, (sub or "").lstrip("?"), now)
    return True


def correction(obj, linked, sub):
    """The placement that takes `sub` of `linked` from where it is now to where it stood
    (design coordinates), or None when that is the same."""
    try:
        found = frame(obj, linked, sub)
        if found is None:
            return None
        kept, now = found
        if _same(kept, now):
            return None
        return (
            _standing(home_of(obj)).multiply(kept).multiply(_standing(parent(linked)).inverse())
        )
    except Exception as exc:
        warn("sketch: %s" % exc)
        return None


def element(obj, linked, sub, size_by=None):
    """Element `sub` of `linked` for `obj` in design coordinates (a copy), or None."""
    from . import sketch_include3d

    shape = sketch_include3d.element(linked, sub, size_by)
    if shape is None:
        return None
    place = correction(obj, linked, sub)
    if place is not None:
        shape.transformShape(place.toMatrix())
    return shape


def for_home(obj, shape):
    """`shape` (design coordinates) in the coordinates `obj` draws in: its component's."""
    from . import sketch_include3d

    matrix = sketch_include3d._to_container(obj)
    if matrix is not None:
        shape.transformShape(matrix)
    return shape
