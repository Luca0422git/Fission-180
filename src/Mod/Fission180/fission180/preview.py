# SPDX-License-Identifier: LGPL-2.1-or-later
"""Live-preview helpers shared by Fission 180's feature dialogs (Extrude, Press Pull).

While a Fusion dialog is open, a value that cannot be built (a zero distance, a face
the extrusion cannot reach, a taper too steep for the profile) is shown *in the
dialog* and the dialog stays open. FreeCAD prints the same failure to the Report
view as well, which a Fusion user reads as "errors everywhere". quiet() mutes
FreeCAD's error and warning output for the length of one preview recompute; the
dialog then reads the failure from the feature (obj.getStatusString()) and shows it.

Only the dialog's own recomputes are wrapped. Everything else (opening files,
editing earlier steps from the timeline) reports as usual.
"""

import contextlib

import FreeCAD as App
from . import failed_steps
from . import pointer
from .i18n import known_text, tr

_TYPES = ("Err", "Wrn")


@contextlib.contextmanager
def quiet():
    saved = []
    try:
        for name in App.Console.GetObservers():
            for kind in _TYPES:
                try:
                    status = App.Console.GetStatus(name, kind)
                except Exception:
                    continue
                if status:
                    saved.append((name, kind))
                    App.Console.SetStatus(name, kind, False)
    except Exception:
        pass
    try:
        yield
    finally:
        for name, kind in saved:
            try:
                App.Console.SetStatus(name, kind, True)
            except Exception:
                pass


@contextlib.contextmanager
def keys_wait(doc=None):
    """Keys typed while a preview is computed wait for its end. FreeCAD looks at the keyboard
    between the steps of a long recompute and throws the keys away (Gui/ProgressBar.cpp): of
    "105" typed as the distance of a pattern the 0 was lost, and OK made 15. Without the
    recompute's progress (its own setting CanAbortRecompute) nothing is read before the end.
    With a mouse button down it stays as it is (drag_guard.py ends a drag whose release was
    thrown away), and in a design that takes long: there Esc must be able to stop it
    (recompute_keys.is_long). doc: the active design when left out."""
    group = None
    try:
        from . import pointer, recompute_keys
        from .compat import QtCore

        slow = recompute_keys.is_long(doc or App.ActiveDocument)
        if App.GuiUp and not slow and pointer.buttons() == QtCore.Qt.NoButton:
            found = App.ParamGet("User parameter:BaseApp/Preferences/Document")
            if found.GetBool("CanAbortRecompute", True):
                found.SetBool("CanAbortRecompute", False)
                group = found
    except Exception:
        pass
    try:
        yield
    finally:
        if group is not None:
            group.RemBool("CanAbortRecompute")  # (True is what it is without)


def take_back(doc):
    """Cancel: the dialog's open undo step is thrown away, and what waited or was made for it."""
    from . import edit_rollback, joints

    edit_rollback.drop(doc)
    release(doc)
    joints.before_taken_back(doc)
    doc.abortTransaction()
    _parameters_ended(doc, ok=False)  # every one it made goes


def end_transaction(doc, abort=False):
    """Close the dialog's undo step. FreeCAD's doc.commitTransaction()/abortTransaction()
    only close a step that holds changes; a dialog OK'd or cancelled without any change
    left its name pending, and the next change anywhere (even right after an Undo) opened a
    step under that name and threw away the Redo list. The pending name is closed too.

    In a design without history (or for an open base feature's bodies) the steps the
    command made are first baked into the bodies, in this same undo step (direct.py)."""
    from . import edit_rollback, still_saved

    if not abort:
        still_saved.kept(doc)
        _parameters_ended(doc, ok=True)  # (in this undo step)
        edit_rollback.restore(doc)  # the marker back after an edit, in this undo step
        catch_up(doc)  # the steps after the marker, in this undo step
        if edit_rollback.give_up(doc):
            return
        if _bakes(doc):
            return
    if abort:
        take_back(doc)
    else:
        try:  # (assembly context) the open dialog's new steps on another component's
            # body are the active component's, in this undo step
            from . import taskui

            taskui._claim_new_steps(doc)
        except Exception as exc:
            from . import warn

            warn("timeline owner of the new step: %s" % exc)
        doc.commitTransaction()
    try:
        App.closeActiveTransaction(abort)
    except Exception:
        pass


def _parameters_ended(doc, ok):
    """The parameters the dialog's value boxes made: an unused one goes at OK, all at Cancel
    (parameters.dialog_ended)."""
    try:
        from . import parameters

        parameters.dialog_ended(doc, ok)
    except Exception as exc:
        from . import warn

        warn("parameters made in the dialog: %s" % exc)


def _bakes(doc):
    """True when direct.py took over the end of the undo step (it commits a moment later)."""
    try:
        from . import direct

        return direct.takes_commit(doc)
    except Exception as exc:
        from . import warn

        warn("could not apply the change without history: %s" % exc)
        return False


def recompute(doc):
    """doc.recompute() without FreeCAD's failure messages in the Report view. While a
    dialog holds the steps after the history marker (hold()), those wait. In VR, when this
    design's last preview took long (Extrude on a detailed body), the headset first shows
    "Working…": its picture stands still meanwhile (vr_feedback.busy)."""
    from . import edit_rollback, undo_fast, vr_feedback

    if undo_fast.after_cancel(doc):
        return  # (a dialog was cancelled, and what FreeCAD put back is right as it is)
    if edit_rollback.built(doc, _waiting(doc)):
        return  # (the dialog of an edit, with nothing changed in it)
    with vr_feedback.busy(tr("Working on {doc}…", doc=doc.Label), slow_key=doc.Name), quiet(), keys_wait(doc):
        names = _waiting(doc)
        if names:
            doc.recompute([o for o in doc.Objects if o.Name not in names])
            _refresh_bodies(doc, names)
        else:
            doc.recompute()


# -- a dialog that changed nothing ---------------------------------------------------------------
# doc.recompute() is never free, also when nothing changed: FreeCAD tries every step in error (and all that is
# built on it) once more, and what follows a recompute reads the whole design again. On an assembly of 2500
# objects a click on Cancel in a dialog where nothing had been done took minutes (2026-12-28).
_AT_OPEN = {}  # document name -> the names of the objects that were to be computed again when its dialog opened


def _to_compute(doc):
    """The names of the objects FreeCAD's next recompute would work on, but for the steps in error that failed with
    all they hold now. (The marker's way back tried one after the edited step, and OK then tried it once more, for
    the same input and with the same end, 2026-12-29.)"""
    found = set()
    for obj in doc.Objects:
        if (obj.MustExecute or "Touched" in obj.State) and (obj.isValid() or not failed_steps.was_tried(obj)):
            found.add(obj.Name)
    return found


def dialog_opened(doc, in_step=False):
    """A dialog opens: from now on it is known what it changes (nothing_changed). in_step: it opens in an
    undo step with changes in it, which go with its Cancel: always computed again."""
    from . import doc_epoch, edit_rollback

    try:
        if in_step:
            _AT_OPEN.pop(doc.Name, None)
            return
        doc_epoch.install()
        doc_epoch.name_changes()
        failed_steps.rest_beside(doc, edit_rollback.requested(doc))
        _AT_OPEN[doc.Name] = _to_compute(doc)
    except Exception as exc:
        from . import warn

        _AT_OPEN.pop(getattr(doc, "Name", None), None)
        warn("what the dialog changes is not known: %s" % exc)


def nothing_changed(doc):
    """True when a recompute could only do again what FreeCAD tried before the dialog opened: every
    object that waits to be computed waited then already, and nothing in it has changed since."""
    from . import doc_epoch

    try:
        before, changed = _AT_OPEN.get(doc.Name), doc_epoch.changed_names()
        if before is None or changed is None:
            return False
        waiting = _to_compute(doc)
        if waiting - before and not waiting & changed:
            # (Cancel wakes the steps in error: with nothing changed they would only fail again)
            failed_steps.rest_again(doc)
            waiting = _to_compute(doc)
        return waiting <= before and not waiting & changed
    except Exception:
        return False


def recompute_changed(doc):
    """recompute(), left out when the dialog changed nothing that a step is computed from (Cancel, or OK
    with nothing done, a look given to a body). True: it was computed."""
    if nothing_changed(doc):
        return False
    recompute(doc)
    return True


_SHOWN = {}  # design -> {body: what its shape was made of, and what it was}


def _made_of(body):
    tip = body.Tip
    return (tip.Name, tip.Shape.hashCode(), body.Shape.hashCode(), str(body.Placement)) if tip is not None else None


def shows_its_tip(body):
    """`body` was made of its last step just now (_refresh_bodies)."""
    _SHOWN.setdefault(body.Document.Name, {})[body.Name] = _made_of(body)


def _refresh_bodies(doc, names):
    """A body waits with the steps after the marker (it depends on all its steps), but its
    shape is only its Tip's: rebuilt alone (not its steps), so body.Shape is the design as
    it is at the marker, as Fusion shows it while a step is edited. Not when it is that already: each value
    typed made all the bodies with a step after the marker again (37 in a large assembly)."""
    from . import edit_marker

    shown = _SHOWN.setdefault(doc.Name, {})
    for name in names:
        body = doc.getObject(name)
        if body is None or body.TypeId != "PartDesign::Body":
            continue
        tip = body.Tip
        if tip is not None and tip.Name in names:
            continue
        try:
            made_of = _made_of(body)
            if made_of is None:
                right = body.Shape.isNull()  # (no step of it before the marker)
            else:
                right = shown.get(name) == made_of
            if not right:
                edit_marker.body_alone(body, aside=True)
        except Exception:
            pass


# -- the steps after the history marker wait while a dialog is open ---------------------------
# Fusion computes nothing after the history marker, and editing a step rolls the marker to it
# (Autodesk: later features are greyed out and not computed; everything is computed on the way
# forward when the edit ends). FreeCAD recomputes every step that depends on a changed one,
# wherever the marker stands: a preview while editing the first of 30 steps rebuilt all 30 on
# every change. While a Fission 180 dialog is open (taskui.Panel), its previews rebuild only what
# is not after the marker; the steps after it, and what depends on them (the body), wait. They
# are rebuilt once when the dialog's undo step closes (catch_up(), in that same undo step).
# taskui.edit_object rolls the marker to the step being edited, so the steps after it wait.
_HELD = {}  # document name -> names of the objects waiting


def hold(doc):
    """Make the steps after the history marker wait (a dialog opens)."""
    try:
        names = _after_marker(doc)
    except Exception as exc:
        from . import warn

        warn("previews rebuild every step: %s" % exc)
        names = set()
    if names:
        _HELD[doc.Name] = frozenset(names)
        _bodies_are_right(doc, names)
    else:
        _HELD.pop(doc.Name, None)


def _bodies_are_right(doc, names):
    """The bodies that wait for nothing as the dialog opens show their last step (_refresh_bodies made each of them
    again for the first value typed, and every copy of it counted as out of date)."""
    from .undo_fast import _up_to_date as right

    for body in filter(None, map(doc.getObject, names)):
        try:
            if body.TypeId == "PartDesign::Body" and right(doc, body.Name) and right(doc, body.Tip.Name):
                shows_its_tip(body)
        except Exception:
            continue  # (no last step)


def catch_up(doc):
    """The dialog is done: the steps that waited are rebuilt now. True when some waited."""
    try:
        name = doc.Name
    except Exception:
        return False  # the document was closed
    from . import edit_rollback

    if edit_rollback.given_up(doc):
        return False  # (an edit that changed nothing: its undo step is given up)
    from . import picks, timeline_ops

    if _HELD.pop(name, None) is None:
        picks.not_aside(doc)
        return False
    with picks.at_last(doc):
        computed = recompute_changed(doc)

    if timeline_ops.mend_drafts(doc):  # a Draft the change broke: mended in this undo step
        recompute(doc)
        return True
    return computed


def release(doc):
    """Forget the waiting steps without rebuilding them (the dialog was cancelled: they go
    back to what they were with the undo step)."""
    from . import picks

    try:
        _HELD.pop(doc.Name, None)
        picks.not_aside(doc)
    except Exception:
        pass


def holding(doc):
    try:
        return doc.Name in _HELD
    except Exception:
        return False


def held_back(doc):
    """The names of the held objects that are out of date by now."""
    names = _HELD.get(doc.Name) or ()
    return {name for name in names if "Touched" in getattr(doc.getObject(name), "State", ())}


def _after_marker(doc):
    from . import timeline_ops

    names = set()
    if timeline_ops.nothing_rolled_back(doc):  # (nearly always: the whole history need not be read)
        return names
    timeline = timeline_ops.timeline(doc, deps=False)
    for item in timeline.items:
        if item.state != "rolled_back":
            continue
        obj = doc.getObject(item.name)
        if obj is None:
            continue
        names.add(obj.Name)
        names.update(o.Name for o in obj.InListRecursive)
    return names


def dialog_steps(doc):
    """The names of the open dialog's own step(s) and what they are built on; None with no dialog."""
    from . import taskui

    # the dialog being built or open (taskui.current() would forget a dialog that is
    # not shown yet: its first preview runs before Gui.Control.showDialog)
    panel = taskui._OPEN.get("dialog")
    if panel is None or getattr(panel, "_closed", False):
        return None
    own = [panel.feature()] + [getattr(m, "target", None) for m in getattr(panel, "members", [])]
    keep = set()
    for obj in own:
        if obj is not None and obj.Document is doc:
            keep.add(obj.Name)
            keep.update(o.Name for o in obj.OutListRecursive)
    return keep


def _waiting(doc):
    """The objects that wait now: the held ones, except the open dialog's own step(s) and
    what they are built on (a dialog may open on a step that is after the marker)."""
    try:
        names = _HELD.get(doc.Name)
    except Exception:
        return None
    if not names:
        return None
    try:
        keep = dialog_steps(doc) or set()
        if keep & names:
            names = names - keep
    except Exception:
        pass
    return names


class EscapeCancels:
    """Fusion: Esc cancels the command in progress, wherever the mouse is. FreeCAD's task
    panel only sees Esc when it has the keyboard focus; this shortcut on the main
    window catches it in the 3D view too. remove() when the dialog closes."""

    def __init__(self, panel):
        import FreeCADGui as Gui

        from .compat import QtCore, QtGui

        self.panel = panel
        try:
            panel._escape_guard = self  # (taskui.Panel gives a panel without one its own)
        except Exception:
            pass
        self.shortcut = QtGui.QShortcut(
            QtGui.QKeySequence(QtCore.Qt.Key_Escape), Gui.getMainWindow()
        )
        self.shortcut.activated.connect(self._pressed)

    def _pressed(self):
        from . import behind
        from .compat import QtCore

        if behind.out_of_sight():  # (Esc on Home cancelled a dialog nobody saw)
            return
        QtCore.QTimer.singleShot(0, self._cancel)

    def press(self):
        """Esc pressed somewhere that keeps the key to itself (the value box next to an
        arrow): cancel just the same, once the key has been handled."""
        self._pressed()

    def _cancel(self):
        try:
            panel = self.panel
            if panel is not None and not getattr(panel, "_closed", True):
                panel.reject()
        except Exception as exc:
            from . import warn

            warn("Esc: %s" % exc)

    def remove(self):
        try:
            self.shortcut.setEnabled(False)
            self.shortcut.setParent(None)
            self.shortcut.deleteLater()
        except Exception:
            pass
        self.panel = None


class FormulaInput:
    """Fusion's value fields take a parameter or a formula ("width", "width*2 + 5 mm"), and
    the value then follows the parameter. FreeCAD's number field only takes numbers (it
    silently put the old value back), so the text typed in `field` (a taskui.DistanceField)
    is caught here and handed to the panel:

      panel.formula_typed(key, text, value)   a formula, already evaluated (field shows value)
      panel.formula_cleared(key)              a plain number typed: no formula any more
      panel.formula_failed(key, message)      no value (a typo, wrong units...)

    A formula of another kind than the field (a length in an angle field) is no value, like
    in Fusion: the field's ``unit`` ("mm", "deg", "" for a number) says what it takes.
    """

    def __init__(self, panel, key, field):
        from .compat import QtWidgets

        self.panel = panel
        self.key = key
        self.field = field
        self.unit = getattr(field, "unit", None)
        self.raw = None
        try:  # the field leaves what is no plain number to this (taskui.DistanceField)
            field.formula_input = self
        except Exception:
            pass
        edit = field.widget.findChild(QtWidgets.QLineEdit)
        if edit is not None:
            edit.textEdited.connect(self._edited)
        from . import taskui

        taskui.connect_box(field.widget, "editingFinished", "editingFinished()", self._finished)

    def _edited(self, text):
        self.raw = text

    def stepped(self):
        """The arrow keys or the wheel changed the box's number: a plain number again (the box
        showed 21 while the step stayed at the formula's 20, 2026-12-21 hunt)."""
        if not getattr(self.panel, "_closed", True):
            self.panel.formula_cleared(self.key)

    def take(self, text):
        """`text` typed for this field somewhere else (the value box next to the arrow in the
        3D view): taken exactly as if typed in the field and Enter pressed. A plain number
        ("25", "1 in") is a value, anything else a formula. True if it gave a value."""
        panel = self.panel
        if getattr(panel, "_closed", True):
            return False
        text = (text or "").strip()
        if not text.strip("= "):
            return False
        try:
            got = self._read(text)
            if got is None:
                return False
            if got.plain:
                self.field.take(got.value)
                panel.formula_cleared(self.key)
            else:
                self.field.set_value(got.value)
                panel.formula_typed(self.key, got.formula, got.value)
            self._taken()
            return True
        except Exception as exc:
            from . import warn

            warn("value %r: %s" % (text, exc))
            return False

    def _hold(self, value):
        """The box keeps a value typed in another unit than it shows exactly: "10 mm" in a
        design in inches is shown "0.39 in", and FreeCAD's box read that back as 9.906 mm."""
        hold = getattr(self.field, "hold", None)
        if hold is not None:
            hold(value)

    def _taken(self):
        from . import taskui

        taskui.value_taken(self.field)

    def _read(self, text, typed_here=False):
        """What was typed, understood the one way every value box does (parameters.read: a
        number in the design's units, a parameter, a formula with Fusion's unit rules, or
        `Name = value`, which makes the user parameter inside the dialog's undo step). None
        when it is no value: the panel was told why."""
        from . import parameters, parameters_core, taskui

        panel = self.panel
        try:
            # (the dialog remembers what its boxes made: parameters.dialog_ended)
            got = parameters.read_in_dialog(panel.doc, text, self.unit, box=self)
            refuses = getattr(self.field, "refuses", None)  # (a box with a range of its own)
            why = refuses(got.value) if refuses is not None else ""
            if why:
                raise parameters_core.ParameterError(why)
            return got
        except parameters_core.ParameterError as exc:
            put_back = getattr(self.field, "put_back", None)
            if put_back is not None and typed_here:
                # (first: the dialog takes the old value again, then it is told why. "45 deg"
                # typed for a distance was refused and yet made it 45 mm, 2026-12-21 hunt)
                put_back()
            panel.formula_failed(self.key, str(exc))
            taskui.value_refused(self.field, str(exc))
            return None

    def _finished(self):
        raw, self.raw = self.raw, None
        panel = self.panel
        if raw is None or getattr(panel, "_closed", True):
            return
        text = raw.strip()
        try:
            if not text.strip("= "):
                panel.formula_cleared(self.key)
                self._taken()
                return
            got = self._read(text, typed_here=True)
            if got is None:
                return
            if got.plain:
                self._hold(got.value)
                panel.formula_cleared(self.key)
            else:
                self.field.set_value(got.value)
                panel.formula_typed(self.key, got.formula, got.value)
            self._taken()
        except Exception as exc:
            from . import warn

            warn("formula %r: %s" % (text, exc))


def set_formula(obj, prop, text):
    """Put a formula typed in a dialog (bare parameter names) on obj.prop as an expression,
    or remove the expression when `text` is empty."""
    from . import parameters, parameters_core

    if obj is None or prop not in obj.PropertiesList:
        return
    engine = dict(obj.ExpressionEngine)
    if text:
        try:  # Fusion's way: a number without a unit is in the design's units
            expr = parameters.read(obj.Document, text, parameters.kind_of_path(obj, prop)).freecad
        except Exception:
            expr = ""
        if not expr:
            expr = parameters_core.to_freecad(text, parameters.user_names(obj.Document))
        if engine.get(prop) != expr:
            obj.setExpression(prop, expr)
    elif prop in engine:
        obj.setExpression(prop, None)


def formula_of(obj, prop):
    """The formula (bare parameter names) driving obj.prop, or ''."""
    from . import parameters_core

    try:
        expr = dict(obj.ExpressionEngine).get(prop, "")
    except Exception:
        return ""
    return parameters_core.from_freecad(expr) if expr else ""


_ENTER = {"to_come": None, "class": None}  # what waits for the letting go of an Enter that started a command


def _letting_go():
    """The class that waits for it, made once (QtCore is there only in a window)."""
    from .compat import QtCore

    class LettingGo(QtCore.QObject):
        let_go = None  # when it came, by the events' own clock in ms

        def eventFilter(self, _obj, event):
            try:
                if event.type() in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease, QtCore.QEvent.ShortcutOverride):
                    if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                        return self.enter(event)
            except Exception:
                pass  # (the program ends)
            return False

        def enter(self, event):
            """Held down it repeats, and each of those would press the new dialog's OK: none gets through. On Linux a
            repeat is a letting go and a press of the same moment, and Qt takes the first for a real one when the press
            is not read yet: so the end is when none has followed."""
            if event.isAutoRepeat():
                return True
            if event.type() == QtCore.QEvent.KeyRelease:
                when = self.let_go = event.timestamp()
                QtCore.QTimer.singleShot(50, self, lambda: self.let_go == when and _no_longer(self))
            elif self.let_go is not None:
                if event.timestamp() - self.let_go <= 2:
                    if event.type() == QtCore.QEvent.KeyPress:
                        self.let_go = None
                    return True
                _no_longer(self)  # (pressed again)
            return False

    return LettingGo


def _no_longer(watcher):
    if _ENTER["to_come"] is watcher:
        _ENTER["to_come"] = None
        watcher.parent().removeEventFilter(watcher)
        watcher.deleteLater()


def enter_started_a_command():
    """An Enter in the command search starts a command: its letting go comes to the 3D view when the
    dialog is already open there, and is no OK (Code made its first program and was gone). It is waited for, not
    for a time: on a busy computer the dialog came 3 s after the Enter, and was gone again (2027-01-01)."""
    from .compat import QtCore, QtWidgets

    if _ENTER["to_come"] is not None:
        return
    if _ENTER["class"] is None:
        _ENTER["class"] = _letting_go()
    app = QtWidgets.QApplication.instance()
    watcher = _ENTER["to_come"] = _ENTER["class"](app)
    app.installEventFilter(watcher)
    QtCore.QTimer.singleShot(10000, lambda: _no_longer(watcher))  # (FreeCAD's progress bar may have dropped it)


class EnterKey:
    """Enter over the 3D view, from Coin's key events: seen(info) is True for each of them, and
    `act` is called once per press, as the key is let go. While the design is computed FreeCAD's
    progress bar drops the letting go (Gui/ProgressBar.cpp): "2, Enter" in the box next to the
    arrow took the 2 and left the dialog open on a slow PC (2026-12-21). When it has not come
    after LOST_MS, the press alone is enough."""

    LOST_MS = 500

    def __init__(self, act):
        self.act = act
        self.down = False  # pressed, not yet acted on
        self.late = False  # acted on without the letting go: when it comes after all, nothing
        self.stray = _ENTER["to_come"] is not None  # the letting go of the Enter that opened the dialog is to come
        self.acting = False  # OK may look for the largest size that fits meanwhile: never twice

    def seen(self, info):
        from .compat import QtCore

        if info.get("Key") not in ("RETURN", "PAD_ENTER", "ENTER"):
            return False
        if _ENTER["to_come"] is not None:
            return True  # (it is held down still, and repeats)
        if info.get("State") == "DOWN":
            self.stray = False
            if not self.down and not self.late:  # (a held key repeats)
                self.down = True
                QtCore.QTimer.singleShot(self.LOST_MS, self._lost)
        elif self.stray:
            self.stray = False
        elif self.late:
            self.late = False
        else:
            self.down = False
            QtCore.QTimer.singleShot(0, self._act)
        return True

    def _act(self):
        if self.acting:
            return
        self.acting = True
        try:
            self.act()
        finally:
            self.acting = False

    def _lost(self):
        if self.down:
            self.down, self.late = False, True
            self._act()


class EnterFinishes:
    """Fusion: Enter finishes the command (OK), also with the mouse over the 3D view.
    FreeCAD's task panel only sees Enter while one of its fields has the keyboard focus
    (it then presses OK itself); this catches it over the 3D view. OK that is not
    possible yet keeps the dialog open and says why. remove() when the dialog closes."""

    def __init__(self, panel):
        import FreeCADGui as Gui

        self.panel = panel
        self.view = None
        self.callback = None
        self.enter = EnterKey(self._ok)
        try:
            self.view = Gui.ActiveDocument.ActiveView
            self.callback = self.view.addEventCallback("SoKeyboardEvent", self._key)
        except Exception:
            self.view = None

    def _key(self, info):
        from .compat import QtCore

        try:
            if pointer.buttons() != QtCore.Qt.NoButton:
                return  # never while a handle is being dragged
            self.enter.seen(info)
        except Exception as exc:
            from . import warn

            warn("Enter: %s" % exc)

    def _ok(self):
        try:
            panel = self.panel
            if panel is not None and not getattr(panel, "_closed", True):
                panel.accept()
        except Exception as exc:
            from . import warn

            warn("Enter: %s" % exc)

    def remove(self):
        if self.view is not None and self.callback is not None:
            try:
                self.view.removeEventCallback("SoKeyboardEvent", self.callback)
            except Exception:
                pass
        self.view = self.callback = None
        self.panel = None


def _drop_redo(doc):
    """(wave 7, modify-c; the book parity report's bug 18.) The toolbar's Undo with a dialog
    open: FreeCAD closes the dialog's unfinished step as if it were done and undoes it, so
    the half-made step sat on the Redo list and Ctrl+Y brought it back as a step of the
    design: a preview that was incomplete then (no body picked yet, a value still being
    typed) came back as an orphan, invalid step ("There is no solid in ..."). A cancelled
    dialog leaves nothing to redo: the Redo list is emptied (it held nothing else: starting
    the dialog's step had emptied it, as every new step does). FreeCAD has no call for
    that: the first change of a new step empties the list (measured on 1.1.4: opening a
    step alone does not), and a step that is aborted leaves no trace, so an object is
    added in a step of its own and the step aborted."""
    from . import transactions

    try:
        if not doc.RedoCount or transactions.clear_redo(doc):
            return
        doc.openTransaction("Cancelled")
        doc.addObject("App::FeaturePython", "Fission180Cancelled")
        doc.abortTransaction()
        try:
            App.closeActiveTransaction(True)
        except Exception:
            pass
    except Exception as exc:
        from . import warn

        warn("undo in a dialog: the unfinished step could not be dropped: %s" % exc)


def dialog_takes(name):
    """(wave 7, modify-c; book parity report, bug 18.) Undo or Redo asked for from the
    toolbar, a menu or a shortcut of Fission 180 (commands.make_way_for) while a dialog that
    guards Ctrl+Z is open: True when the dialog dealt with it, so FreeCAD's Undo / Redo must
    not run. Undo cancels the command being made, exactly as the Ctrl+Z key does; Redo does
    nothing (there is nothing to redo inside a command).

    Before, only the key was caught. The toolbar's Undo reached FreeCAD, which closed the
    dialog's unfinished step as if it were done and undid it (the half-made step then sat
    on the Redo list and came back as a step of the design with Ctrl+Y: the orphan "Combine
    1"), or, when the dialog had changed nothing yet, undid the step BEFORE the command
    under the open dialog."""
    if name not in ("Std_Undo", "Std_Redo"):
        return False
    panel = None
    for guard in list(UndoCancels.live):
        if guard.panel is not None and not getattr(guard.panel, "_closed", True):
            panel = guard.panel
            break
    if panel is None:
        # a dialog without a Ctrl+Z guard of its own (Fillet, Draft, Shell, Scale...): the
        # same rule (its Fillet came back as "Fillet 1" with Redo after the toolbar's Undo)
        from . import taskui

        panel = taskui.current()
    if panel is None or getattr(panel, "_closed", False):
        return False
    if name == "Std_Undo":
        from .compat import QtCore

        def cancel():
            try:
                if not getattr(panel, "_closed", False) and not _inside(panel, "undo_inside"):
                    panel.reject()
            except Exception as exc:
                from . import warn

                warn("Undo in a dialog: %s" % exc)

        QtCore.QTimer.singleShot(0, cancel)
    else:
        _inside(panel, "redo_inside")
    return True


def _inside(panel, name):
    """A dialog that is several steps long (Edit Form: each drag is one) takes Undo and Redo
    itself while it has such a step: True when it did."""
    act = getattr(panel, name, None)
    return bool(act is not None and act())


class UndoCancels:
    """Keys and document events that would pull the document from under an open dialog.

    Ctrl+Z: the step being made is what gets undone, so the dialog is cancelled (its
      preview removed). Before, FreeCAD committed the unfinished preview and undid it under
      the open dialog, which then worked on deleted objects. Text fields keep Ctrl+Z.
    Ctrl+Y: nothing to redo inside a command; ignored while the dialog is open.
    Ctrl+S, Ctrl+N, Ctrl+O: like starting any other command, the open dialog is finished
      first (OK if possible, else cancelled), so a file never holds a half-made preview.
    Undo/Redo from the toolbar still reach FreeCAD: the dialog then closes as cancelled.
    The document closed under the dialog: the dialog closes (it was left working on a
    deleted document). remove() when the dialog closes."""

    FINISH_FIRST = {"S": "Std_Save", "N": "Std_New", "O": "Std_Open"}
    live = []  # the guards of the dialogs open now (dialog_takes)

    def __init__(self, panel):
        from .compat import QtWidgets

        self.panel = panel
        guard = self
        UndoCancels.live.append(self)
        try:
            self.steps_before = int(panel.doc.UndoCount)
        except Exception:
            self.steps_before = None
        self.filter = _key_filter_class()(self)
        QtWidgets.QApplication.instance().installEventFilter(self.filter)

        class DocWatch:
            def slotUndoDocument(self, doc):
                guard._undone(doc)

            def slotRedoDocument(self, doc):
                guard._undone(doc)

            def slotDeletedDocument(self, doc):
                guard._document_gone(doc)

        self.watch = DocWatch()
        App.addDocumentObserver(self.watch)

    def _filter(self, event):
        from .compat import QtCore, QtGui, QtWidgets

        try:
            kind = event.type()
            if kind not in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress):
                return False
            if not isinstance(event, QtGui.QKeyEvent) or self.panel is None:
                return False
            mods = event.modifiers()
            if not (mods & QtCore.Qt.ControlModifier) or (
                mods & (QtCore.Qt.ShiftModifier | QtCore.Qt.AltModifier)
            ):
                return False
            keys = {
                QtCore.Qt.Key_Z: "Z",
                QtCore.Qt.Key_Y: "Y",
                QtCore.Qt.Key_S: "S",
                QtCore.Qt.Key_N: "N",
                QtCore.Qt.Key_O: "O",
            }
            key = keys.get(event.key())
            if key is None:
                return False
            focus = QtWidgets.QApplication.focusWidget()
            editors = (
                QtWidgets.QLineEdit,
                QtWidgets.QAbstractSpinBox,
                QtWidgets.QTextEdit,
                QtWidgets.QPlainTextEdit,
            )
            if key in ("Z", "Y") and isinstance(focus, editors):
                return False  # undo/redo of the typing in the field
            event.accept()  # ShortcutOverride accepted: Fission 180's own shortcut does not fire
            if kind == QtCore.QEvent.KeyPress and not event.isAutoRepeat():
                if key == "Z":
                    QtCore.QTimer.singleShot(0, self._cancel)
                elif key == "Y":
                    QtCore.QTimer.singleShot(0, lambda: _inside(self.panel, "redo_inside"))
                elif key in self.FINISH_FIRST:
                    command = self.FINISH_FIRST[key]
                    QtCore.QTimer.singleShot(0, lambda: self._finish_then(command))
            return True
        except Exception:
            return False

    def _cancel(self):
        try:
            panel = self.panel
            if panel is not None and not getattr(panel, "_closed", True):
                if not _inside(panel, "undo_inside"):
                    panel.reject()
        except Exception as exc:
            from . import warn

            warn("Ctrl+Z in a dialog: %s" % exc)

    def _finish_then(self, command):
        import FreeCADGui as Gui

        try:
            panel = self.panel
            if panel is not None and not getattr(panel, "_closed", True):
                panel.finish()
            from . import commands

            Gui.runCommand(commands.preferred(command))
        except Exception as exc:
            from . import warn

            warn("%s with a dialog open: %s" % (command, exc))

    def _undone(self, doc):
        """Undo/redo reached the document anyway (toolbar): the preview is gone, close."""
        try:
            panel = self.panel
            if panel is None or getattr(panel, "_closed", True) or doc is not panel.doc:
                return
            panel._timer.stop()  # nothing may rebuild from the objects the undo removed
            from .compat import QtCore

            QtCore.QTimer.singleShot(0, self._close_undone)
        except Exception as exc:
            from . import warn

            warn("undo in a dialog: %s" % exc)

    def _close_undone(self):
        try:
            panel = self.panel
            if panel is None or getattr(panel, "_closed", True):
                return
            panel.target = None  # deleted by the undo
            panel.cleanup()
            try:
                App.closeActiveTransaction(True)  # the dialog's pending step name
            except Exception:
                pass
            panel._close()
            try:
                # FreeCAD's own Undo reached the design (its Edit menu): when what it undid
                # is the dialog's unfinished step (as many steps left as before the dialog),
                # that step must not come back with Redo. A step from before the dialog
                # that was undone under it stays on the Redo list.
                own = self.steps_before is not None and panel.doc.UndoCount >= self.steps_before
            except Exception:
                own = False
            if own:
                _drop_redo(panel.doc)
            recompute(panel.doc)
            from . import log

            log("%s cancelled by undo" % panel.title)
        except Exception as exc:
            from . import warn

            warn("undo in a dialog: %s" % exc)

    def _document_gone(self, doc):
        """The dialog's document is being closed: drop the dialog without touching it."""
        try:
            panel = self.panel
            if panel is None or getattr(panel, "_closed", True):
                return
            if doc.Name != panel.doc.Name:
                return
            panel._timer.stop()
            panel.target = None
            try:
                panel.cleanup()
            except Exception:
                pass
            from . import taskui
            from .compat import QtCore

            if taskui._OPEN["dialog"] is panel:
                taskui._OPEN["dialog"] = None
            QtCore.QTimer.singleShot(0, _close_task_panel)
        except Exception as exc:
            from . import warn

            warn("document closed under a dialog: %s" % exc)

    def remove(self):
        from .compat import QtWidgets

        try:
            QtWidgets.QApplication.instance().removeEventFilter(self.filter)
        except Exception:
            pass
        try:
            App.removeDocumentObserver(self.watch)
        except Exception:
            pass
        try:
            UndoCancels.live.remove(self)
        except ValueError:
            pass
        self.panel = None
        self.filter.guard = None


_KEY_FILTER = []  # UndoCancels' event filter class, made on first use (Qt loads late here)


def _key_filter_class():
    """The class of UndoCancels' event filter: it hands each event to its guard's
    _filter(event). Made once, with the guard as an attribute: a class made inside
    UndoCancels.__init__ (it used to be) kept every guard alive for the rest of the session,
    as PySide never frees a reference loop that goes through a Qt class made in a function
    (E8-01)."""
    if not _KEY_FILTER:
        from .compat import QtCore

        class KeyFilter(QtCore.QObject):
            KEYS = (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress)

            def __init__(self, guard):
                super().__init__()
                self.guard = guard  # None once removed

            def eventFilter(self, obj, event):
                # (while a dialog is open every event of the whole program comes through here, thousands as it opens)
                if event.type() not in self.KEYS or self.guard is None:
                    return False
                return self.guard._filter(event)

        _KEY_FILTER.append(KeyFilter)
    return _KEY_FILTER[0]


def _close_task_panel():
    import FreeCADGui as Gui

    try:
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()
    except Exception:
        pass


def failure(obj):
    """The error text of a feature that failed to compute, or ''."""
    if obj is None:
        return ""
    try:
        state = list(getattr(obj, "State", []))
    except Exception:
        return ""
    if "Invalid" in state or "Error" in state:
        try:
            text = failed_steps.why(obj)
        except Exception:
            text = ""
        return known_text(text) or tr("This step cannot be built with these values.")
    return NOTHING_LEFT if _nothing_left(obj) else ""


NOTHING_LEFT = tr("This cut would remove the whole body. Make it smaller, or delete the body instead.")


def _nothing_left(obj):
    """True when FreeCAD's own cut took the whole body away. FreeCAD calls that step up to date:
    OK left a body with nothing in it, and an empty window (Extrude -50 from the top of a plate
    10 high). Fission 180's own steps refuse it themselves. Faces without a solid are something
    left: Unstitch makes a surface body of a solid (its OK was refused with this)."""
    try:
        if not obj.isDerivedFrom("PartDesign::Feature"):
            return False
        base = getattr(obj, "BaseFeature", None)
        # (counted, not listed: a list makes an object of each face, 2 ms for each step of a
        # design of 480; Unstitch leaves the solid's faces as surfaces)
        if base is None or obj.Shape.countElement("Face"):
            return False
        return bool(base.Shape.countElement("Solid")) and "Touched" not in obj.State
    except Exception:
        return False
