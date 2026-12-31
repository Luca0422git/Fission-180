# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion: editing a step rolls the history marker to it while its dialog is open, and back
afterwards (Autodesk University "Under the Hood of Fusion 360": the later features are greyed
out and not computed; everything is computed on the way forward when the edit ends).

The design is shown as it is at that step, and the steps after it wait instead of being
rebuilt on every preview (preview.hold: a dialog's previews rebuild only what is before the
marker).

The roll is part of the edit's own undo step: taskui.edit_object asks for it (request()), the
Fission 180 dialog rolls the marker once its undo step is open (take(), from taskui.Panel) and
puts it back inside that step when it closes with OK (restore(), from end_transaction);
Cancel aborts the step and the roll with it. Rolled outside the step, an edit that replaces
the step it edits (Fillet becoming a selection-set fillet, Draft switching kinds) moved the
marker in the step, and Ctrl+Z left the design rolled back to the edited step.
"""

from . import edit_marker
from . import timeline_core as core
from . import timeline_ops as ops
from . import warn

_PENDING = {}  # document name -> name of the step whose dialog is about to open
_ACTIVE = {}  # document name -> (solid steps before the marker, marker note) to go back to
_WATCHED = {}  # document name -> _Changes since the dialog of an edit opened
_GIVEN_UP = set()  # document names: OK of an edit that changed nothing, its undo step is about to go


def request(obj):
    """The next Fission 180 dialog of obj's document edits ``obj``: roll to it (take())."""
    try:
        _PENDING[obj.Document.Name] = obj.Name
    except Exception:
        pass


def requested(doc):
    """The step whose dialog is about to open, or None."""
    return doc.getObject(_PENDING.get(doc.Name) or "")


def unclaimed(doc):
    """Forget a request no Fission 180 dialog took (FreeCAD's own editor, a sketch)."""
    try:
        return _PENDING.pop(doc.Name, None)
    except Exception:
        return None


def take(doc):
    """A Fission 180 dialog opened its undo step: roll the marker to the step it edits."""
    try:
        name = _PENDING.pop(doc.Name, None)
    except Exception:
        return
    obj = doc.getObject(name) if name else None
    if obj is None:
        return
    back = roll_to(obj, for_dialog=True)
    if back is not None:
        _ACTIVE[doc.Name] = back[0]
        _stop_watching(doc.Name)
        _WATCHED[doc.Name] = _Changes(doc)


class _Changes:
    """What changes in a design while the dialog of an edit is open, and whether it is back at OK as it
    was when the dialog opened. What a step computes does not count: from the same values it is the same."""

    def __init__(self, doc):
        import FreeCAD as App

        self.doc, self.name = doc, doc.Name
        self.old = {}  # (object, property) -> its value then
        self.other = False  # something was made or deleted
        self.tried = False  # a preview computed other values
        self.computed = set()  # what the previews computed
        self.waited = {obj.Name for obj in doc.Objects if "Touched" in obj.State}
        App.addDocumentObserver(self)

    def slotBeforeChangeObject(self, obj, prop):
        try:
            if (obj.Name, prop) in self.old or obj.Document.Name != self.name or self._computed(obj, prop):
                return
            self.old[obj.Name, prop] = getattr(obj, prop)
        except Exception:
            self.other = True

    def slotRecomputedObject(self, obj):
        try:
            if obj.Document.Name == self.name:
                self.computed.add(obj.Name)
        except Exception:
            pass

    @staticmethod
    def _computed(obj, prop):
        if prop.startswith("_"):
            return True
        shape = obj.getTypeIdOfProperty(prop) in ("Part::PropertyPartShape", "Part::PropertyShapeCache")
        return shape and obj.TypeId != "Part::Feature"  # (that one computes nothing: its shape is its value)

    def _made(self, obj, prop=""):
        try:
            if obj.Document.Name == self.name and not prop.startswith("_"):
                self.other = True
        except Exception:
            self.other = True

    slotCreatedObject = slotDeletedObject = slotAppendDynamicProperty = slotRemoveDynamicProperty = _made

    def nothing(self):
        try:
            return not self.other and all(
                getattr(self.doc.getObject(name), prop) == was for (name, prop), was in self.old.items()
            )
        except Exception:
            return False

    def built(self, waiting):
        """True when the design is computed from the values it has: no preview tried others, and nothing
        waits but what was written with the value it had (and the steps after the marker, `waiting`)."""
        if self.tried or not self.nothing():
            self.tried = True
            return False
        written = {name for name, _prop in self.old}
        for obj in self.doc.Objects:
            if "Touched" not in obj.State or obj.Name in self.waited or obj.Name in waiting:
                continue
            if obj.Name not in written:
                self.tried = True
                return False
            obj.purgeTouched()
        return True

    def stop(self):
        import FreeCAD as App

        try:
            App.removeDocumentObserver(self)
        except Exception:
            pass


def _stop_watching(name):
    watch = _WATCHED.pop(name, None)
    if watch is not None:
        watch.stop()
    return watch


def built(doc, waiting):
    """A preview of an edit that would only compute what is there already (_Changes.built)."""
    watch = _WATCHED.get(doc.Name)
    try:
        return watch is not None and watch.built(waiting)
    except Exception:
        return False


def given_up(doc):
    """OK was pressed in the dialog of an edit that changed nothing (restore)."""
    return doc.Name in _GIVEN_UP


def give_up(doc):
    """The undo step of an edit that changed nothing goes, marker and all: the design is as it was, and
    nothing is computed. (Rolled back and forward, every step after it was built again.) True: it went."""
    if doc.Name not in _GIVEN_UP:
        return False
    _GIVEN_UP.discard(doc.Name)
    from . import preview

    preview.end_transaction(doc, abort=True)
    edit_marker.forget(doc)
    preview.recompute(doc)
    return True


def restore(doc, always=False):
    """The dialog closes with OK: the marker goes back where it was, in its undo step. An edit that changed
    nothing: that step is given up instead (give_up), unless `always`."""
    try:
        watch = _stop_watching(doc.Name)
        if watch is not None and not always and doc.Name in _ACTIVE and watch.nothing():
            _ACTIVE.pop(doc.Name, None)
            _GIVEN_UP.add(doc.Name)
            return
        before = _ACTIVE.pop(doc.Name, None)
    except Exception:
        return
    if before is None:
        return
    try:
        timeline = ops.timeline(doc, deps=False)
        count, note = before
        computed = watch.computed if watch is not None else ()
        edit_marker.back(doc, core.tips_for_count(timeline, count), note, computed)
    except Exception as exc:
        warn("could not roll the timeline back after the edit: %s" % exc)


def drop(doc):
    """The dialog was cancelled: the aborted undo step took the roll back already."""
    try:
        _stop_watching(doc.Name)
        _GIVEN_UP.discard(doc.Name)
        _ACTIVE.pop(doc.Name, None)
        edit_marker.forget(doc)
    except Exception:
        pass


def roll_to(obj, for_dialog=False):
    """Put the marker right after ``obj`` (a step of the timeline). Returns ((marker
    before), (marker now)), or None when the marker stays. for_dialog: for as long as a dialog of ours is
    open, whose previews compute nothing after the marker."""
    try:
        doc = obj.Document
        timeline = ops.timeline(doc, deps=False)
        item = timeline.find(obj.Name)
        if item is None:
            return None
        index = item.index
        for other in _companions(obj):
            found = timeline.find(other.Name)
            if found is not None:
                index = max(index, found.index)
        index = max([index] + _bodies_made_later(obj, timeline))
        tips, note = core.marker_for_slot(timeline, index + 1)
        if tips is None and (note or "") == (timeline.before or ""):
            return None  # the marker is there already
        before = (core.active_count(timeline), timeline.before)
        (edit_marker.go if for_dialog else ops.set_marker_untracked)(doc, tips, note)
        now = ops.timeline(doc, deps=False)
        return before, (core.active_count(now), now.before)
    except Exception as exc:
        warn("could not roll the timeline to %s: %s" % (getattr(obj, "Label", obj), exc))
        return None


def _bodies_made_later(obj, timeline):
    """Where the steps stand that made the other bodies ``obj`` works on, as they are when it comes to them. They
    come before it, but not in a component that was pasted as new before 2026-12-29: its steps stand body by body,
    a Move of two bodies before the second one is made. The marker right after it left that body empty: "Box2 has
    nothing to move yet", and no OK."""
    found = []
    try:
        for other in _with_it(obj):
            body = ops.body_of(other)
            for step in body.Group if body is not None else ():
                if step is other:
                    break
                item = timeline.find(step.Name)
                if item is not None:
                    found.append(item.index)
    except Exception as exc:
        warn("the bodies %s works on: %s" % (getattr(obj, "Label", obj), exc))
    return found


def _with_it(obj):
    """The steps that do in other bodies what ``obj`` does in its own."""
    from . import move, move_face

    if move.is_move(obj):
        return [step for step in move.steps_of(obj.MoveId, obj.Document) if step is not obj]
    if move_face.is_move_face(obj):
        return [step for step in move_face.steps_of(obj) if step is not obj]
    return [step for step in obj.InList if ops.is_follower(step) and step.Source is obj]


def _companions(obj):
    """Steps the dialog of ``obj`` edits with it (a hardware part's Hole step; the other
    side of a Boss and its screws, which are steps of their own in other components): the
    marker goes after them too, or the preview of the other half is rolled back."""
    try:
        from . import hardware

        if hardware.is_hardware(obj):
            return hardware.holes_of(obj)  # (one per place it was put on)
    except Exception:
        pass
    try:
        from . import plastic_boss

        if plastic_boss.is_boss(obj):
            group = obj.BossGroup
            return [
                o
                for o in obj.Document.Objects
                if o is not obj and group and getattr(o, "BossGroup", None) == group
            ]
    except Exception:
        pass
    return []


def roll_forward(obj):
    """A step after the marker is about to be edited: roll forward to it before its editor
    opens, outside any undo step (a sketch is opened as it is at that point); back_later()
    puts the marker back. Returns back_later()'s arguments, or None."""
    try:
        if ops._marker_surely_at_end(obj.Document):
            return None  # (told without reading every step of the design)
        item = ops.timeline(obj.Document, deps=False).find(obj.Name)
    except Exception:
        return None
    if item is None or item.state != "rolled_back":
        return None
    return roll_to(obj)


def back_later(doc_name, before, during, interval=1000):
    """Once nothing is edited any more, put the marker back where it was (unless the user
    moved it meanwhile): the steps after the edited one are rebuilt then.

    Whether the edit is over is looked at when it can have ended: FreeCAD's editor closes, a
    dialog's undo step is closed or dropped, a recompute, undo / redo, a design closed (on
    the next turn of the event loop), and once a second for an editor that ends another
    way. It was looked at every 150 ms: 6.7 wake-ups a second for as long as a sketch was
    edited, minutes on end (S05-14)."""
    from . import in_pieces, picks, timeline_ui
    from .compat import QtCore

    timer = QtCore.QTimer()
    timer.setInterval(interval)
    _TIMERS.append(timer)
    state = {"done": False, "posted": False}

    def poke():
        if state["done"] or state["posted"]:
            return
        state["posted"] = True
        QtCore.QTimer.singleShot(0, posted)

    def posted():
        state["posted"] = False
        check()

    watch = _EditEndWatch(poke)

    def stop():
        state["done"] = True
        timer.stop()
        if timer in _TIMERS:
            _TIMERS.remove(timer)
        watch.remove()

    def check():
        if state["done"]:
            return
        try:
            if timeline_ui._command_open():
                return
            import FreeCAD as App

            doc = App.listDocuments().get(doc_name)
            if doc is not None and (doc.Recomputing or in_pieces.unfinished(doc) or picks.operating(doc)):
                return  # (Qt may run this between two steps of a recompute: the end of that asks again)
            stop()
            if doc is None:
                return
            timeline = ops.timeline(doc, deps=False)
            if (core.active_count(timeline), timeline.before) != during:
                return  # the user rolled the marker himself
            _marker_again(doc, timeline, before)
            bar = timeline_ui.widget()
            if bar is not None:
                bar.refresh(force=True)
        except Exception as exc:
            stop()
            warn("timeline: %s" % exc)

    timer.timeout.connect(check)
    timer.start()


def _marker_again(doc, timeline, before):
    """The marker goes back where it was. The person may have stopped what the edit had computed as its sketch closed:
    then this computes nothing either, the steps wait."""
    from . import in_pieces, sketch_put_back

    count, note = before
    with sketch_put_back.left_waiting(doc, in_pieces.stopped(doc)):
        ops.set_marker_untracked(doc, core.tips_for_count(timeline, count), note)


_TIMERS = []  # running back_later() timers (a timer without a reference would be lost)


class _EditEndWatch:
    """Calls poke() whenever FreeCAD says something that can end an edit (a document
    observer on FreeCAD and on its window); remove() stops it. Never raises."""

    def __init__(self, poke):
        self.poke = poke
        self.added = []
        try:
            import FreeCAD as App

            App.addDocumentObserver(self)
            self.added.append(App)
            if App.GuiUp:
                import FreeCADGui as Gui

                Gui.addDocumentObserver(self)
                self.added.append(Gui)
        except Exception as exc:
            warn("timeline: %s" % exc)

    def remove(self):
        added, self.added = self.added, []
        for module in added:
            try:
                module.removeDocumentObserver(self)
            except Exception:
                pass

    def _poke(self, *_args):
        try:
            self.poke()
        except Exception as exc:
            warn("timeline: %s" % exc)

    # FreeCAD's editor (a sketch, a feature's own dialog) ends
    slotResetEdit = _poke
    # a dialog's undo step closes or is dropped; a recompute; undo / redo; a design closed
    slotCommitTransaction = _poke
    slotAbortTransaction = _poke
    slotRecomputedDocument = _poke
    slotUndoDocument = _poke
    slotRedoDocument = _poke
    slotDeletedDocument = _poke
