# SPDX-License-Identifier: LGPL-2.1-or-later
"""The plane a sketch lies on: what happens when its face is gone, and putting the sketch on another
face or plane (Fusion's Redefine Sketch Plane). No GUI code (picks.py, redefine_plane_ui.py).

Fusion keeps a sketch whose face is gone where it was and warns ("The model is using cached geometry
to solve. Please reselect reference geometry", Autodesk forum): the sketch and what is built on it
go on. FreeCAD fails the sketch and every step after it. So a sketch whose face is lost is taken off
it: it stays where it lies, the timeline shows it in yellow, and it goes back on its face when that
is there again (the change taken back, a step switched on again).
"""

import FreeCAD as App

from . import curves, log

KEPT = "Fission180KeptPlane"  # the way it was attached ("FlatFace"), while its face is gone
WARNING = "Fission180Warning"  # (timeline_ops.WARNING)
OFF = "Deactivated"
GONE = (
    "The face it was on is gone; it stays where it was. Right-click it > Redefine Sketch Plane "
    "to put it on another face."
)
PLANES = ("App::Plane", "PartDesign::Plane")


class PlaneError(ValueError):
    """The sketch cannot be put there; the message says why."""


def _face_lost(sketch):
    for linked, subs in curves._items(getattr(sketch, "AttachmentSupport", None)):
        for sub in subs:
            short = curves._element(sub)
            if short and (sub.startswith("?") or not curves._exists(linked, short)):
                return True
    return False


def _own_sketch(obj):
    """A sketch a person drew (a Hole's own point sketch follows its hole's rules)."""
    from . import hole

    return curves.is_sketch(obj) and not hole.is_helper(obj)


def keep(sketch):
    """Its face is lost for good: the sketch stays where it lies. True when it was on one."""
    if not _own_sketch(sketch) or sketch.MapMode == OFF or not _face_lost(sketch):
        return False
    mode = sketch.MapMode
    for prop, text in ((KEPT, mode), (WARNING, GONE)):
        if prop not in sketch.PropertiesList:
            sketch.addProperty("App::PropertyString", prop, "Fission180", "Its lost plane", 28)
        setattr(sketch, prop, text)
    sketch.MapMode = OFF  # (keeps its placement)
    log("%s: %s" % (sketch.Label, GONE))
    return True


def kept(sketch):
    return bool(getattr(sketch, KEPT, ""))


def back(sketch):
    """Its face is there again (picks found it): on it, as before. True when it was put back."""
    if not kept(sketch) or _face_lost(sketch):
        return False
    mode = getattr(sketch, KEPT)
    forget(sketch)
    sketch.MapMode = mode
    return True


def forget(sketch):
    if kept(sketch):
        setattr(sketch, KEPT, "")
    if getattr(sketch, WARNING, ""):
        setattr(sketch, WARNING, "")


def check(sketch, target):
    """Raises PlaneError when `sketch` cannot lie on `target` = (plane, "") or (step, "FaceN")."""
    from . import bodies, flat_faces, timeline_ops

    obj, sub = target
    if obj is sketch or sketch.Name in {o.Name for o in obj.OutListRecursive}:
        raise PlaneError(
            "%s is made after this sketch and from it. Pick a face or plane that was there before."
            % obj.Label
        )
    if obj.TypeId not in PLANES:
        try:
            face = obj.Shape.getElement(sub)
        except Exception:
            raise PlaneError("Pick a flat face or a plane.")
        if not flat_faces.flat(face):
            raise PlaneError("That face is not flat. Pick a flat face or a plane.")
    if obj.TypeId == "App::Plane":
        return
    row = timeline_ops.timeline(sketch.Document, deps=False).names()
    if obj.Name in row and sketch.Name in row and row.index(obj.Name) > row.index(sketch.Name):
        raise PlaneError(
            "%s comes after this sketch in the timeline. Pick a face or plane that was there "
            "before." % (bodies.clear_name(obj) if obj.TypeId == "PartDesign::Body" else obj.Label)
        )


def redefine(sketch, target, upright=None):
    """Put `sketch` on `target` (in its own body, or an origin plane), its curves as they are,
    measured from the new plane's own zero. `upright(sketch, body)`: turns it the right way up (the
    window's Create Sketch rule). No recompute of what follows it."""
    from . import bodies, picks

    check(sketch, target)
    obj, sub = target
    forget(sketch)
    if any("AttachmentOffset" in path for path, _text in sketch.ExpressionEngine):
        raise PlaneError(
            "Its place has a formula (its offset from the plane). Take the formula out first."
        )
    sketch.AttachmentOffset = App.Placement()
    sketch.AttachmentSupport = [(obj, sub)]
    sketch.MapMode = "FlatFace"
    sketch.recompute()
    if sub and upright is not None:
        upright(sketch, bodies.body_of(sketch))
    picks.remember(sketch)
