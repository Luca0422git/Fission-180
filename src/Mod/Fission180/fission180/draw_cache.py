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

The headset and a phone need it even more (2026-12-29): each 100,000 triangles sent point by point
for both eyes take 8 ms of a PC's processor in the headset's own OpenGL (gl4es), so more on the
headset's; kept, a fraction of one, and the picture is the same to the last pixel
(tools/fission180/android/gl4es_lists_check.py draws a small body both ways). gl4es holds a second
copy of what is kept, with the driver's some 330 bytes for a triangle (quest-native/gl-audit.md, 2),
so there all bodies together have a limit (ALL: 130 MB).

Display only: a field of the body's Coin node, nothing of the design.
"""

import FreeCAD as App

from . import change_log, doc_epoch, warn

MOST = 400000  # triangles: a bigger body is not kept twice over in the card's memory
ALL = 400000  # triangles of all bodies on a headset or phone: what comes after so many is not kept
_STATE = {"on": False, "observer": None, "pending": {}, "armed": False}
_KEPT = {}  # on a headset or phone: {design: {object: its triangles}} of what is kept
_UNDONE = object()  # in _STATE["pending"]: an Undo or a Redo, whatever it put back
_LOOKED = {}  # design -> (change_log.mark, _rules) as all its bodies were last looked at


def _coin():
    from pivy import coin

    return coin


def _tight():
    """Whether this is a headset or a phone."""
    from . import flat_mode, quest_mode

    return quest_mode.active() or flat_mode.active()


def _room(doc, afresh):
    """On a headset or phone: {object: its triangles} of what is kept of `doc`. What no longer shows (the step before
    a new one) makes room."""
    coin = _coin()
    kept = _KEPT.setdefault(doc.Name, {})
    if afresh:
        kept.clear()
    for name in list(kept):
        obj = doc.getObject(name)
        if obj is None or not obj.ViewObject.Visibility:
            del kept[name]
            if obj is not None:
                obj.ViewObject.RootNode.renderCaching = coin.SoSeparator.AUTO
    return kept


def _fits(doc, obj, kept):
    """On a headset or phone: whether there is room to keep this body too. kept: _room()."""
    others = sum(sum(some.values()) for name, some in _KEPT.items() if name != doc.Name)
    count = _triangles(obj)
    if count > MOST or others + sum(kept.values()) + count > ALL:
        return False
    kept[obj.Name] = count
    return True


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


def _triangles(obj):
    from . import display_ui

    _places, _points, faces, _edges = display_ui._own_nodes(_coin(), obj.ViewObject.RootNode)
    return 0 if faces is None else faces.coordIndex.getNum() // 4


def _big(obj):
    if obj.Shape.countElement("Face") < 500:
        return False  # (its triangles need not be counted: 0.5 ms for each part of an assembly)
    return _triangles(obj) > MOST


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


def _rules(doc):
    """What says for all bodies at once whether they are kept: (any of them, the components drawn dimmed)."""
    from . import component_look, neon_view, section_ui, theme

    allowed = _STATE["on"] and not section_ui.visible_sections(doc)
    if allowed and theme.is_neon() and neon_view.hologram():
        allowed = False  # (every body is glass)
    return allowed, component_look.ghosted(doc)


def _undone(doc, names):
    """`names` and what the Undos and Redos since all bodies were looked at can have reached; None: any body. (All
    of a large design was looked at after each Ctrl+Z, 2026-12-29.)"""
    mark, rules = _LOOKED.get(doc.Name, (None, None))
    reached = change_log.since(doc, mark) if mark is not None and rules == _rules(doc) else None
    return None if reached is None else (names - {_UNDONE}).union(reached)


def _inside(part):
    """The names of what is in a component and in the components in it."""
    found, todo = set(), [part]
    while todo:
        for obj in getattr(todo.pop(), "Group", ()):
            if obj.Name not in found:
                found.add(obj.Name)
                if obj.TypeId == "App::Part":
                    todo.append(obj)
    return found


def _look(doc, names):
    """set_roots for what schedule() noted (None: every body)."""
    for part in [n for n in names or () if isinstance(n, tuple)]:  # (its eye: the bodies in it show or not)
        names = names - {part}
        names |= _inside(doc.getObject(part[0]))
    whole = names is None or _UNDONE in names  # (all that changed since the last time is looked at)
    if names is not None and _UNDONE in names:
        names = _undone(doc, names)
    if whole:
        _LOOKED[doc.Name] = change_log.mark(doc), _rules(doc)
    set_roots(doc, names)


def set_roots(doc, names=None):
    """Every shown solid of `doc` (names: of these objects) kept or not, as it is now. Returns how many are kept. Not
    kept: what is see-through (Coin throws its cache away in every frame), and what a Section
    Analysis cuts (a cut depends on the camera: its cache was made afresh for every frame of
    an orbit, slower than none)."""
    from . import appearance_draw

    coin = _coin()
    allowed, ghosts = _rules(doc)
    room = _room(doc, names is None or not allowed) if _tight() else None  # (a PC has it)
    kept = 0
    for obj in drawn(doc, names):
        try:
            vobj = obj.ViewObject
            if room is not None:
                room.pop(obj.Name, None)
            keep = (
                allowed
                and not see_through(vobj)
                and not (ghosts and _dimmed(obj, ghosts))
                and (doc.Name, obj.Name) not in appearance_draw._DRAWN  # (a pattern laid over it)
                and (_fits(doc, obj, room) if room is not None else not _big(obj))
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
    """Look at `doc` again a moment later: at every body, or only at what `obj` shows (_UNDONE: what an Undo reached)."""
    if not _STATE["on"]:
        return
    try:
        pending = _STATE["pending"]
        if obj is None:
            pending[doc.Name] = None
        elif pending.setdefault(doc.Name, set()) is not None:
            inside = obj is not _UNDONE and obj.TypeId == "App::Part"
            pending[doc.Name].add(obj if obj is _UNDONE else (obj.Name,) if inside else obj.Name)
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
                _look(doc, objects)
        except Exception as exc:
            warn("drawing cache: %s" % exc)


class _Watch:
    def slotDeletedDocument(self, doc):
        _KEPT.pop(doc.Name, None)
        _LOOKED.pop(doc.Name, None)

    def slotDeletedObject(self, obj):
        doc = getattr(obj, "Document", None)
        _KEPT.get(getattr(doc, "Name", None), {}).pop(obj.Name, None)

    def slotCreatedObject(self, obj):
        schedule(getattr(obj, "Document", None), obj)

    slotChangedObjectProperties = ("Visibility",)

    def slotChangedObject(self, obj, prop):
        if prop == "Visibility":
            schedule(getattr(obj, "Document", None), obj)

    def slotRecomputedObject(self, obj):
        schedule(getattr(obj, "Document", None), obj)

    def slotUndoDocument(self, doc):
        schedule(doc, _UNDONE)

    def slotRedoDocument(self, doc):
        schedule(doc, _UNDONE)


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
