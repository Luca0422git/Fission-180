# SPDX-License-Identifier: LGPL-2.1-or-later
"""Big assemblies turn faster: the graphics card keeps each solid body's picture.

As it comes, FreeCAD hands every triangle and every edge point of every body to the graphics
driver again in every frame (its Part display draws point by point, and the display's own
cache, SoSeparator.renderCaching, stands on AUTO while FreeCAD has switched Coin's automatic
caching off: docs/fission180/quest-native/efficiency/render.md, E4-01). With 500 parts that is
most of a frame, and hovering draws a frame for every part the pointer lights up. FreeCAD can
keep them ("Render cache: Distributed" in its preferences); that setting reaches only what is
made after it, and takes in see-through bodies, whose cache is thrown away in every frame.

So here each body that shows is set by itself (set_roots): kept (ON) while it is solid, as FreeCAD
made it (AUTO) while it is see-through, or huge. A body whose shape, colour or highlight
changes is drawn afresh once, by Coin's own rules, and kept again.

Display only: a field of the body's Coin node, nothing of the design. Not on the headset or a
phone (their OpenGL keeps such lists in the processor's memory).
"""

import FreeCAD as App

from . import doc_epoch, warn

MOST = 400000  # triangles: a bigger body is not kept twice over in the card's memory
_STATE = {"on": False, "observer": None, "pending": {}, "armed": False}


def _coin():
    from pivy import coin

    return coin


def _allowed():
    from . import flat_mode, quest_mode

    return _STATE["on"] and not quest_mode.active() and not flat_mode.active()


def see_through(vobj):
    """Whether a body's own look lets something through (its opacity, or one face's)."""
    if getattr(vobj, "Transparency", 0) > 0:
        return True
    return any(m.Transparency > 0 for m in getattr(vobj, "ShapeAppearance", None) or ())


def _dimmed(obj, ghosts):
    """Whether it is in a component drawn dimmed (outside the active one)."""
    step = obj
    for _depth in range(50):
        if step is None:
            return False
        if step.Name in ghosts:
            return True
        step = step.getParentGeoFeatureGroup()
    return False


def _big(obj):
    from . import display_ui

    if obj.Shape.countElement("Face") < 500:
        return False  # (its triangles need not be counted: 0.5 ms for each part of an assembly)
    _places, _points, faces, _edges = display_ui._own_nodes(_coin(), obj.ViewObject.RootNode)
    return faces is not None and faces.coordIndex.getNum() > 4 * MOST


def drawn(doc, names=None):
    """The objects FreeCAD draws the shown solids of `doc` with (a body's step that shows);
    names: only what has to do with these objects."""
    from . import display_ui, view_effects
    from . import surface_analysis as sa

    if names is None:
        owners = display_ui._owners(doc)
    else:
        owners = {}
        for name in names:
            owner = sa.owner_of(doc.getObject(name))
            if owner is not None and not sa.is_mesh_owner(owner):
                owners[owner.Name] = owner
        owners = list(owners.values())
    found = []
    for owner in owners:
        try:
            found += view_effects.shown_of(owner)
        except Exception:
            continue
    return found


def set_roots(doc, names=None):
    """Every shown solid of `doc` (names: of these objects) kept or not, as it is now. Returns how many are kept. Not
    kept: what is see-through (Coin throws its cache away in every frame), and what a Section
    Analysis cuts (a cut depends on the camera: its cache was made afresh for every frame of
    an orbit, slower than none)."""
    from . import appearance_draw, component_look, neon_view, section_ui, theme

    coin = _coin()
    allowed = _allowed() and not section_ui.visible_sections(doc)
    if allowed and theme.is_neon() and neon_view.hologram():
        allowed = False  # (every body is glass)
    ghosts = component_look.ghosted(doc)
    kept = 0
    for obj in drawn(doc, names):
        try:
            vobj = obj.ViewObject
            keep = (
                allowed
                and not see_through(vobj)
                and not (ghosts and _dimmed(obj, ghosts))
                and (doc.Name, obj.Name) not in appearance_draw._DRAWN  # (a pattern laid over it)
                and not _big(obj)
            )
            wanted = coin.SoSeparator.ON if keep else coin.SoSeparator.AUTO
            field = vobj.RootNode.renderCaching
            if field.getValue() != wanted:
                field.setValue(wanted)
            kept += keep
        except Exception as exc:
            warn("drawing of %s: %s" % (obj.Label, exc))
    return kept


# -- following the design ------------------------------------------------------------------------
def schedule(doc, obj=None):
    """Look at `doc` again a moment later: at every body, or only at what `obj` shows."""
    if not _STATE["on"]:
        return
    try:
        pending = _STATE["pending"]
        if obj is None:
            pending[doc.Name] = None
        elif pending.setdefault(doc.Name, set()) is not None:
            pending[doc.Name].add(obj.Name)
    except Exception:
        return
    _arm()


def _arm():
    if _STATE["on"] and not _STATE["armed"]:
        from .compat import QtCore

        _STATE["armed"] = True
        QtCore.QTimer.singleShot(150, _run)  # (after a change is done with, once)


def _run():
    if doc_epoch.held(_run):
        return
    _STATE["armed"] = False
    pending, _STATE["pending"] = _STATE["pending"], {}
    for name, objects in pending.items():
        try:
            doc = App.listDocuments().get(name)
            if doc is None:
                continue
            if getattr(doc, "Restoring", False) or doc.Recomputing:
                schedule(doc)
            else:
                set_roots(doc, objects)
        except Exception as exc:
            warn("drawing cache: %s" % exc)


class _Watch:
    def slotCreatedObject(self, obj):
        schedule(getattr(obj, "Document", None), obj)

    def slotChangedObject(self, obj, prop):
        if prop == "Visibility":
            schedule(getattr(obj, "Document", None), obj)

    def slotRecomputedObject(self, obj):
        schedule(getattr(obj, "Document", None), obj)

    def slotUndoDocument(self, doc):
        schedule(doc)

    def slotRedoDocument(self, doc):
        schedule(doc)


def look_changed(obj):
    """Called by what changes a body's opacity or colours. (FreeCAD tells that only to
    observers of the views, which must not listen to slotChangedObject: it comes from inside
    the making of a display too; FreeCAD ended when the object was asked for there, and a
    display's Python type is fixed as a plain one: doc_epoch._GUI_SLOTS.) A change that is
    not told is drawn right all the same: Coin throws a see-through body's cache away."""
    schedule(getattr(obj, "Document", None), obj)


def enable():
    """Fission 180's interface is on."""
    try:
        from . import doc_opened

        _STATE["on"] = True
        if _STATE["observer"] is None:
            _STATE["observer"] = _Watch()
            App.addDocumentObserver(_STATE["observer"])
            doc_opened.on_opened(schedule)
        for doc in App.listDocuments().values():
            schedule(doc)
    except Exception as exc:
        warn("drawing cache: %s" % exc)


def disable():
    """Off: every body as FreeCAD made it."""
    _STATE["on"] = False
    for doc in App.listDocuments().values():
        try:
            set_roots(doc)
        except Exception as exc:
            warn("drawing cache: %s" % exc)
