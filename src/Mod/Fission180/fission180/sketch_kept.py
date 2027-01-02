# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch whose face is gone for good (picks.py; sketch_plane.py puts it on another one).

Fusion keeps such a sketch where it was and warns ("The model is using cached geometry
to solve. Please reselect reference geometry", Autodesk forum): the sketch and what is built on it
go on. FreeCAD fails the sketch and every step after it. So a sketch whose face is lost is taken off
it: it stays where it lies, the timeline shows it in yellow, and it goes back on its face when that
is there again (the change taken back, a step switched on again).
"""

import FreeCAD as App

from . import curves, log
from .i18n import tr

KEPT = "Fission180KeptPlane"  # the way it was attached ("FlatFace"), while its face is gone
WARNING = "Fission180Warning"  # (timeline_ops.WARNING)
OFF = "Deactivated"
GONE = (
    tr("The face it was on is gone; it stays where it was. Right-click it > Redefine Sketch Plane "
    "to put it on another face.")
)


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


def picked(sketch):
    """Another face was picked for it (by any dialog, tool or script): it goes on that one. Its face
    taken away altogether: it stays where it is, and no warning any more."""
    if kept(sketch) and not curves._items(sketch.AttachmentSupport):
        forget(sketch)
    else:
        back(sketch)


def forget(sketch):
    if kept(sketch):
        setattr(sketch, KEPT, "")
    if getattr(sketch, WARNING, ""):
        setattr(sketch, WARNING, "")
