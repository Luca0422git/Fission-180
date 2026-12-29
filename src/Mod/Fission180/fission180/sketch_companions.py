# SPDX-License-Identifier: LGPL-2.1-or-later
"""Curves that belong to a sketch but cannot live in FreeCAD's flat sketch: Project to
Surface's curves (sketch_project.py) and the 3D Sketch's lines and splines (sketch3d.py).

Fusion keeps both in the sketch itself: they are drawn with it, hidden with it, listed
with it and gone with it, and the sketch's timeline step is theirs (Fusion has no step of
their own). FreeCAD's sketches are flat, so Fission 180 keeps them in a "companion" object
of the sketch (a Part feature that follows the sketch and its sources when the design
recomputes) and makes it behave as part of the sketch:

- it links its sketch (hidden property Fission180Sketch) and is a helper of the sketch's
  step (Fission180Role "SketchCurves"): no timeline step of its own; deleting the sketch
  deletes it (timeline_ops.GOES_WITH_STEP, delete.py);
- the browser lists it under its sketch (browser_core: a child row of the sketch);
- it is shown and hidden with its sketch: whenever the sketch's eye changes (the user,
  the history marker rolled back before the sketch, Suppress, a feature that hides its
  sketch) the companion follows (an observer, work done from a Qt timer);
- while its sketch is open it is shown, as the sketch's own curves are (show_while_open):
  FreeCAD hides an open sketch's object and everything that depends on it, so a sketch
  opened again showed none of its 3D, included or Project to Surface curves (2026-12-18).

No Qt in the document functions; the observer only schedules work.
"""

import FreeCAD as App

from . import warn

OWNER = "Fission180Sketch"
ROLE_PROP = "Fission180Role"
ROLE = "SketchCurves"
TYPES = ("ProjectedCurves", "Sketch3DCurves")

_state = {"observer": None}


def is_companion(obj):
    try:
        return getattr(obj, "Fission180Type", "") in TYPES and getattr(obj, OWNER, None) is not None
    except Exception:
        return False


def owner(obj):
    """The sketch a companion belongs to, or None."""
    return getattr(obj, OWNER, None) if is_companion(obj) else None


def companions(sketch, kind=None):
    """The companions of a sketch (of one Fission180Type when `kind` is given), oldest first."""
    found = []
    try:
        for obj in sketch.InList:  # (an object that links the sketch twice is listed twice)
            if obj in found or not is_companion(obj) or getattr(obj, OWNER, None) is not sketch:
                continue
            if kind is None or obj.Fission180Type == kind:
                found.append(obj)
    except Exception:
        return []
    return sorted(found, key=lambda o: getattr(o, "ID", 0))


def adopt(obj, sketch, kind):
    """Make `obj` a companion of `sketch` (Fission180Type `kind`)."""
    props = obj.PropertiesList
    if OWNER not in props:
        obj.addProperty("App::PropertyLinkGlobal", OWNER, "Fission180", "The sketch it belongs to")
        obj.setEditorMode(OWNER, 2)
    if "Fission180Type" not in props:
        obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)
    if ROLE_PROP not in props:
        obj.addProperty("App::PropertyString", ROLE_PROP, "Fission180", "", 4)
    setattr(obj, OWNER, sketch)
    obj.Fission180Type = kind
    setattr(obj, ROLE_PROP, ROLE)


def sketch_placement(sketch, obj=None):
    """The placement that takes sketch coordinates to the coordinates the companion's
    shape is in: the sketch's global placement, seen from the component the companion
    sits in (the root: global)."""
    place = sketch.getGlobalPlacement()
    try:
        from . import components

        holder = components.container_of(obj) if obj is not None else None
        if holder is not None:
            place = holder.getGlobalPlacement().inverse().multiply(place)
    except Exception:
        pass
    return place


def editing(sketch):
    """True while `sketch` is open for editing (GUI)."""
    try:
        import FreeCADGui as Gui

        gdoc = Gui.getDocument(sketch.Document.Name)
        vp = gdoc.getInEdit() if gdoc is not None else None
        return vp is not None and getattr(vp, "Object", None) is sketch
    except Exception:
        return False


def show_while_open(sketch, tv):
    """While `sketch` is open its companions are drawn, as its own curves are: FreeCAD's
    edit hides the sketch's object and what depends on it, the companions too. Shown
    through the sketch's TempoVis `tv` (Finish Sketch puts each back as it was). The sketch
    window's Show Projected Geometries hides the projected ones again (sketch_mode)."""
    hidden = []
    for obj in companions(sketch):
        try:
            if obj.ViewObject is not None and not obj.ViewObject.Visibility:
                hidden.append(obj)
        except Exception:
            continue
    if hidden:
        tv.show(hidden)
    return hidden


def follow_visibility(sketch):
    """Show / hide the companions as the sketch is (GUI only). Not while the sketch is open:
    FreeCAD hides an open sketch's object, its companions stay drawn (show_while_open)."""
    if not App.GuiUp:
        return
    if editing(sketch):
        return
    try:
        shown = bool(sketch.ViewObject.Visibility)
    except Exception:
        return
    for obj in companions(sketch):
        try:
            vobj = obj.ViewObject
            if vobj is not None and bool(vobj.Visibility) != shown:
                vobj.Visibility = shown
        except Exception as exc:
            warn("sketch curves: %s" % exc)


def _later(doc_name, name):
    try:
        doc = App.getDocument(doc_name)
        sketch = doc.getObject(name)
        if sketch is not None:
            follow_visibility(sketch)
    except Exception:
        pass


class _Observer:
    """A sketch's eye changed: its companions follow (from a Qt timer)."""

    slotChangedObjectProperties = ("Visibility",)

    def slotChangedObject(self, obj, prop):
        if prop != "Visibility":
            return
        try:
            if obj.TypeId != "Sketcher::SketchObject" or not companions(obj):
                return
            from .compat import QtCore

            doc_name, name = obj.Document.Name, obj.Name
            QtCore.QTimer.singleShot(0, lambda: _later(doc_name, name))
        except Exception:
            pass


def enable():
    if _state["observer"] is not None:
        return
    try:
        observer = _Observer()
        App.addDocumentObserver(observer)
        _state["observer"] = observer
    except Exception as exc:
        warn("sketch curves: cannot follow sketches: %s" % exc)


def disable():
    observer, _state["observer"] = _state["observer"], None
    if observer is not None:
        try:
            App.removeDocumentObserver(observer)
        except Exception:
            pass
