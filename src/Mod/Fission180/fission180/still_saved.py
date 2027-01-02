# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dialog that was opened and cancelled leaves a saved design as saved, as in Fusion.

FreeCAD marks a design as changed (the star in the title, "Save changes?" as it closes, a recovery copy) with every
property written, also with the value it had, with every object made, also one that goes again, and when an undo step
is thrown away. It never takes the mark back. Every dialog writes: the history marker goes to the edited step and back,
the preview shows and hides. So a design nobody changed asked to be saved after a look at any of its steps.

The mark is not simply put back as it was. From the moment a dialog opens on a design with nothing unsaved (opens), the
first value of all that is written is kept (Watch), and once the dialog is closed it is compared with what is there then
(Ledger.differs): what the file would hold of each property, the objects made and gone, the undo steps, what waits to be
computed. The mark goes only when nothing at all differs, and only the one that came while this was watched: a design
with something unsaved as the dialog opened is not watched, and after OK it always stays. What cannot be compared counts
as changed: a "Save changes?" too many costs a click, one too few costs work. A view that was only turned is no change,
as anywhere else in the program. A design saved with the dialog open holds in its file what Cancel takes back, so the
mark stays: FreeCAD writes the design's LastModifiedDate with each save (not with a copy), and that differs.

A shape is compared by what it is: one that was computed again counts as another one, but for a small one, of which the
file would hold the same.

FreeCAD tells of every write before it is done (Property::aboutToSetValue: Undo needs it too). The one that is told of
only afterwards is Property::touch, which writes nothing (all places that tell were looked through, 2026-12-30).

Ledger is pure Python (Fission180Tests/unit/test_still_saved.py)."""

import io
import re
import zipfile

from . import doc_epoch, log, warn

ABSENT = "absent"  # the value of a property that was not there
UNKNOWN = "unknown"  # ... of one that cannot be told: never equal to anything
NO_LOOK = "an object without a look"  # no-tr
LATE_MS = 1500  # what follows a dialog (the marker's way back, the looks) is over by then


def _whose(owner):
    """The ID of the object an owner is, or is a part of."""
    return owner[0] if isinstance(owner, tuple) else owner


class Ledger:
    """The first value of all that is written. An owner is the ID of an object (a name can go to another one), or
    (ID, a part of it), or "" for the design. `read(owner, prop)`: its value now. `facts`: {in words: what is no
    property, as the undo steps}, `waiting`: the objects that wait to be computed."""

    def __init__(self, facts, waiting):
        self.facts, self.waiting = facts, frozenset(waiting)
        self.was = {}  # {(owner, property): value}
        self.made, self.gone = set(), set()
        self.passed = set()  # (made, and gone again: FreeCAD writes in such a one even then)
        self.unknown = None  # why nothing can be said

    def writes(self, owner, prop, value):
        """`value`: a function, asked for the first time only."""
        thing = _whose(owner)
        if (owner, prop) in self.was or thing in self.made or thing in self.passed:
            return
        try:
            self.was[owner, prop] = value()
        except Exception:
            self.was[owner, prop] = UNKNOWN

    def makes(self, owner):
        if owner in self.gone:
            self.gone.discard(owner)  # (its deletion was taken back)
        else:
            self.made.add(owner)
            self.passed.discard(owner)
            for key in [key for key in self.was if _whose(key[0]) == owner]:
                del self.was[key]  # (FreeCAD names an object before it says that there is a new one)

    def deletes(self, owner):
        if owner in self.made:
            self.made.discard(owner)
            self.passed.add(owner)
        else:
            self.gone.add(owner)

    def empty(self):
        return not (self.was or self.made or self.gone or self.passed or self.unknown)

    def differs(self, facts, waiting, read, called=str):
        """What is not as it was, in words for the log; None when all is. `called(owner)`: its name in them."""
        if self.unknown:
            return self.unknown
        for what, was in self.facts.items():
            if facts[what] != was:
                return what
        if self.made or self.gone:
            return "made: %d, gone: %d" % (len(self.made), len(self.gone))  # no-tr
        slow_last = sorted(self.was.items(), key=lambda one: isinstance(one[1], Shape))
        for (owner, prop), was in slow_last:
            try:
                same = was is not UNKNOWN and same_value(was, read(owner, prop))
            except Exception:
                same = False
            if not same:
                return "%s, %s" % (called(owner), prop)
        more = set(waiting) - self.waiting
        return "to be computed: %s" % called(sorted(more)[0]) if more else None  # no-tr


class Shape:
    """A shape as it was: kept itself, so that no other one can take its place in memory."""

    FACES = 300  # up to so many, one that was computed again is compared by what the file would hold of it (0.02 s)

    def __init__(self, shape):
        self.shape = shape
        self.names = (shape.ElementMapSize, shape.ElementMapVersion, shape.Tag)

    def same(self, other):
        if not isinstance(other, Shape) or self.names != other.names:
            return False
        a, b = self.shape, other.shape
        if a.isNull() or b.isNull():
            return a.isNull() and b.isNull()
        if a.isEqual(b):
            return True
        if max(a.countElement("Face"), b.countElement("Face")) > self.FACES or a.ElementMap != b.ElementMap:
            return False
        a, b = (_CHECKED.sub(rb"\g<1>0\g<2>", one.exportBrepToString().encode()) for one in (a, b))
        return a == b


# In a shape's text: free, modified, checked, orientable, closed, infinite, convex. It is checked by who looks at it.
_CHECKED = re.compile(rb"^([01]{2})1([01]{4})$", re.M)


def same_value(a, b):
    return a.same(b) if isinstance(a, Shape) else type(a) is type(b) and a == b


# (most of what a dialog writes: read as they are, ten times quicker than what the file would hold)
_PLAIN = ("App::PropertyBool", "App::PropertyInteger", "App::PropertyString")


def content(owner, prop):
    """What the design's file would hold of a property."""
    if prop not in owner.PropertiesList:
        return ABSENT
    kind = owner.getTypeIdOfProperty(prop)
    if kind in _PLAIN:
        return getattr(owner, prop)
    if kind == "Part::PropertyPartShape":
        return Shape(getattr(owner, prop))
    data = bytes(owner.dumpPropertyContent(prop, Compression=0))  # (a zip file with the time in it)
    with zipfile.ZipFile(io.BytesIO(data)) as packed:
        return b"".join(packed.read(name) for name in sorted(packed.namelist()))


def _shown(obj):
    if not obj.TypeId.startswith("PartDesign::") or obj.TypeId == "PartDesign::Body":
        return {}
    return {prop: tuple(obj.getEditorMode(prop)) for prop in obj.PropertiesList}


def _facts(doc):
    """(what the file holds beside the values, what waits to be computed)"""
    objects, waiting, wrong = [], set(), {}
    for obj in doc.Objects:
        owner, state = obj.ID, obj.State
        objects.append(owner)
        if "Touched" in state or obj.MustExecute:
            waiting.add(owner)
        if "Invalid" in state:
            wrong[owner] = obj.getStatusString()
    return {"an undo step": list(doc.UndoNames), "the objects": objects, "a step that is red": wrong}, waiting


_VIEWS = {}  # {design's name: {the ID of an object: (it, its view object)}}: asked for once (0.05 s in a big design)


def _views(doc):
    """{the ID of an object: its view object}. A design that is closed and opened, or read again, has the same names and
    IDs: only the object itself says whether it is the one that was asked."""
    import FreeCAD as App

    for name in set(_VIEWS) - set(App.listDocuments()):
        del _VIEWS[name]
    before, now = _VIEWS.get(doc.Name, {}), {}
    for obj in doc.Objects:
        owner = obj.ID
        known = before.get(owner)
        now[owner] = known if known is not None and known[0] is obj else (obj, obj.ViewObject)
    _VIEWS[doc.Name] = now
    return {owner: view for owner, (_obj, view) in now.items()}


class Watch:
    """The Ledger of one open design, told by FreeCAD. Never raises."""

    def __init__(self, doc):
        import FreeCAD as App
        import FreeCADGui as Gui

        self.name = doc.Name
        # A look is known by its view object: FreeCAD crashes when one that is only being made is asked for its object.
        self.looks = {id(view): (view, owner) for owner, view in _views(doc).items() if view is not None}
        self.shown = {}  # {object: {property: how the property editor shows it}}, as its first value was written
        self.ledger = Ledger(*_facts(doc))
        self.others = set()  # (the other designs something was written in meanwhile)
        self.read = None  # (the last object that was read from a file)
        App.addDocumentObserver(self)
        self.window = _Window(self)
        Gui.addDocumentObserver(self.window)
        self.eyes, self.open_eyes = _Looks(self), False
        self.look(True)

    def stop(self):
        import FreeCAD as App
        import FreeCADGui as Gui

        self.look(False)
        for module, observer in ((App, self), (Gui, self.window)):
            try:
                module.removeDocumentObserver(observer)
            except Exception:
                pass

    def look(self, on):
        """Whether it is told what is written in the looks. NOT while FreeCAD makes one: only to tell, it would build
        the Python side of the half-made view object, which stays a plain one of the base type for good (a step without
        PartDesign's makeTemporaryVisible; reading its Object can crash). In any design, not only this one."""
        import FreeCADGui as Gui

        if on != self.open_eyes:
            self.open_eyes = on
            (Gui.addDocumentObserver if on else Gui.removeDocumentObserver)(self.eyes)

    def _note(self, obj, prop, value=None):
        """`value`: what it was before, for what FreeCAD tells otherwise."""
        if self.ledger.unknown:
            return
        try:
            if doc_epoch.reading(obj):  # (asked first: a file that is opened has many thousand of these)
                if obj is not self.read:
                    self.read = obj
                    if obj.Document.Name == self.name and obj.ID not in self.ledger.made:
                        self.ledger.unknown = "the design was read again"  # no-tr
            elif obj.Document.Name == self.name:
                owner = obj.ID
                if owner not in self.shown:
                    self.shown[owner] = _shown(obj)
                self.ledger.writes(owner, prop, value or (lambda: content(obj, prop)))
            else:
                self.others.add(obj.Document.Name)
        except Exception as exc:
            self.ledger.unknown = "%s (%s)" % (prop, exc)

    def look_written(self, view, prop, part="look", value=None):
        there = self.looks.get(id(view))
        if there is not None:  # (else it is only being made)
            self.ledger.writes((there[1], part), prop, value or (lambda: content(view, prop)))

    def slotBeforeChangeObject(self, obj, prop):
        self._note(obj, prop)

    def slotAppendDynamicProperty(self, obj, prop):
        self._note(obj, prop, lambda: ABSENT)

    def slotRemoveDynamicProperty(self, obj, prop):
        self._note(obj, prop)

    def slotChangePropertyEditor(self, obj, prop):
        """Told once it is done. A step locks and frees its properties as its values are written, so how they were is
        kept with the first of those; else it is not known."""
        try:
            if obj.isDerivedFrom("Gui::ViewProvider"):
                self.look_written(obj, prop, "look shown", lambda: UNKNOWN)  # no-tr
                return
            if obj.Document.Name == self.name and self.ledger.was.get((obj.ID, prop)) != ABSENT:
                was = self.shown.get(obj.ID, {}).get(prop, UNKNOWN)
                self.ledger.writes((obj.ID, "shown"), prop, lambda: was)
        except Exception as exc:
            self.ledger.unknown = "%s (%s)" % (prop, exc)

    def slotBeforeAddingDynamicExtension(self, obj, extension):
        if obj.isDerivedFrom("Gui::ViewProvider"):
            self.look_written(obj, extension, "look", lambda: UNKNOWN)
        else:
            self._note(obj, extension, lambda: UNKNOWN)

    def slotBeforeChangeDocument(self, doc, prop):
        try:
            if doc.Name == self.name:
                self.ledger.writes("", prop, lambda: content(doc, prop))
            else:
                self.others.add(doc.Name)  # (as it is saved: the links to it hold the time)
        except Exception as exc:
            self.ledger.unknown = "%s (%s)" % (prop, exc)

    def slotCreatedObject(self, obj):
        """FreeCAD says so here first, makes the view object next and then says so in the window."""
        try:
            if not self.open_eyes:  # (the one before has none: what was written in the others since was not told)
                self.ledger.unknown = self.ledger.unknown or NO_LOOK
            self.look(False)
        except Exception as exc:
            self.ledger.unknown = "the looks (%s)" % exc  # no-tr
        self._thing(obj, self.ledger.makes)

    def slotDeletedObject(self, obj):
        self._thing(obj, self.ledger.deletes)

    def _thing(self, obj, said):
        try:
            if obj.Document.Name == self.name:
                said(obj.ID)
        except Exception as exc:
            self.ledger.unknown = "an object (%s)" % exc  # no-tr

    def slotCommitTransaction(self, doc):
        """Something was changed and kept, by whomever: the mark is right."""
        self._over(doc)

    def slotDeletedDocument(self, doc):
        self._over(doc)

    def _over(self, doc):
        try:
            if doc.Name != self.name:
                return
            if _WATCHES.get(self.name) is self:
                del _WATCHES[self.name]
            from .compat import QtCore

            QtCore.QTimer.singleShot(0, self.stop)  # (not while FreeCAD is telling this one something)
        except Exception as exc:
            self.ledger.unknown = str(exc)

    def differs(self, doc):
        def called(owner):
            number, part = owner if isinstance(owner, tuple) else (owner, "")
            obj = doc.getObject(number) if number != "" else None
            return ("%s %s" % (obj.Name if obj is not None else "the design", part)).strip()  # no-tr

        def read(owner, prop):
            if owner == "":
                return content(doc, prop)
            number, part = owner if isinstance(owner, tuple) else (owner, None)
            obj = doc.getObject(number)
            if part == "shown":
                return tuple(obj.getEditorMode(prop)) if prop in obj.PropertiesList else ABSENT
            return content(obj.ViewObject if part == "look" else obj, prop)

        if not self.open_eyes:
            return NO_LOOK
        if self.others and self.others & {other.Name for other in doc.getDependentDocuments()}:
            return "a design it is linked to"  # no-tr
        return self.ledger.differs(*_facts(doc), read, called)


class _Looks:
    """What is written in the view objects (on and off: Watch.look)."""

    def __init__(self, watch):
        self.watch = watch

    def slotBeforeChangeObject(self, view, prop):
        try:
            self.watch.look_written(view, prop)
        except Exception as exc:
            self.watch.ledger.unknown = "%s (%s)" % (prop, exc)


class _Window:
    """What the window says beside that. Nothing here may be told of a view object that is only being made."""

    def __init__(self, watch):
        self.watch = watch

    def slotCreatedObject(self, _view):
        """The view object is complete."""
        try:
            if _WATCHES.get(self.watch.name) is self.watch:
                self.watch.look(True)
        except Exception as exc:
            self.watch.ledger.unknown = "the looks (%s)" % exc  # no-tr

    def slotResetEdit(self, _view):
        """An editor of FreeCAD's own is closed (the dialogs of Fission 180 say it themselves)."""
        try:
            closed_by_name(self.watch.name)
        except Exception as exc:
            warn("whether an editor changed the design: %s" % exc)


_WATCHES = {}  # {design's name: Watch}


def _window(name):
    import FreeCADGui as Gui

    return Gui.getDocument(name)


def opens(doc):
    """A dialog is about to open: from now on it is kept what it writes, in a design with nothing unsaved."""
    try:
        import FreeCAD as App

        if doc is None or not App.GuiUp:
            return
        window = _window(doc.Name)
        if window is None or window.Modified:
            return  # (marked before, or by what the same dialog did on its way here: the watch goes on)
        there = _WATCHES.get(doc.Name)
        if there is not None and there.ledger.empty():
            return  # (asked for a step first, then by its dialog)
        stop(doc.Name)
        _WATCHES[doc.Name] = Watch(doc)
    except Exception as exc:
        warn("whether a dialog changes the design: %s" % exc)


def closed(doc):
    """The dialog is closed: once what follows it is done, the mark goes if nothing was changed."""
    try:
        closed_by_name(doc.Name)
    except Exception as exc:
        warn("whether a dialog changed the design: %s" % exc)


def closed_by_name(name):
    from . import turns

    watch = _WATCHES.get(name)
    if watch is not None:
        turns.soon(lambda: _look(name), "still saved " + name, doc=name)  # no-tr
        _look_later(name, watch)


def kept(doc):
    """OK: the design stays marked, also when nothing differs."""
    try:
        stop(doc.Name)
    except Exception as exc:
        warn("whether a dialog changed the design: %s" % exc)


def _look_later(name, watch):
    from . import turns
    from .compat import QtCore

    QtCore.QTimer.singleShot(LATE_MS, lambda: turns.soon(lambda: _look(name, watch), "still saved " + name, doc=name))  # no-tr


def _look(name, last=None):
    """`last`: nothing more is to come after the dialog of this watch, which ends."""
    try:
        import FreeCAD as App

        from . import edit_rollback, taskui

        watch, window = _WATCHES.get(name), _window(name)
        if watch is None or window is None or (last is not None and watch is not last):
            return
        if taskui.current() is not None or window.getInEdit() is not None:
            return  # (the next one is open; it is looked at once that closes)
        differs = watch.differs(App.getDocument(name)) if window.Modified else None
        if window.Modified and differs is None:
            window.Modified = False
        if last is None:
            return
        if differs is not None:
            log("the design stays marked as changed after the dialog: %s" % differs)
        if edit_rollback._TIMERS:
            _look_later(name, last)
        else:
            stop(name)
    except Exception as exc:
        stop(name)
        warn("whether a dialog changed the design: %s" % exc)


def stop(name):
    watch = _WATCHES.pop(name, None)
    if watch is not None:
        watch.stop()


def watching():
    """Whether a dialog, or what follows one, is still looked at."""
    return bool(_WATCHES)
