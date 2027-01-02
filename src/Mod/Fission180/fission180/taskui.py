# SPDX-License-Identifier: LGPL-2.1-or-later
"""Building blocks for Fission 180's Fusion-style command dialogs.

- DistanceField: unit-aware number field (types "5", "5 mm", "0.2 in", "=width*2"),
  optionally bound to a property so expressions/parameters work like in FreeCAD.
- ArrowDragger: the arrow you drag in the 3D view to set a distance (Coin3D; its look and
  its screen size are handle_look's).
- ArrowValueBox: the small value box next to an arrow (Fusion shows the distance there
  while you drag, and you can type a new one in it).
- BoxCarrier: what any drag handle (an arrow, a turning disc, a ball on a line) needs to
  carry such a box: where its grabbable part is, and a hook its poll calls.
- ValueBoxes: a dialog's boxes, one per handle, kept while the handles are rebuilt, and
  which one a number typed over the 3D view goes to.
- TypeOverView: digits typed with the mouse over the 3D view go into that box (Fusion),
  not to FreeCAD's view keys.
- Panel: a task-dialog base that wraps the edit in one undo step: OK keeps it,
  Cancel/Esc removes it again, like Fusion.
"""

import contextlib
import functools
import math
import re
import time
import weakref

import FreeCAD as App
import FreeCADGui as Gui

from . import busy, drag_guard, failed_steps, increments, log, typed_number, warn
from .shown_names import fit_names, shown_name  # noqa: F401  (taskui.shown_name)
from .compat import QtCore, QtGui, QtWidgets
from . import pointer, wide_lists
from .i18n import Text, english, pair, shown as on_screen, tfmt, tr

_OPEN = {"dialog": None}


def current():
    """The Fission 180 task dialog that is open now (it has finish()), or None."""
    dialog = _OPEN["dialog"]
    if dialog is None or getattr(dialog, "_closed", False):
        _OPEN["dialog"] = None
        return None
    if not Gui.Control.activeDialog():
        # (wave 7, library-2) Not on screen. A dialog that was on screen before is gone
        # behind our back: forgotten. One that never was is still being built: it registers
        # itself, runs its first preview and only then is shown (Gui.Control.showDialog), and
        # a timer that asked in that gap (the selection read-out, the joints watch: a slow
        # first preview lets timers run) made it forgotten for good, a dialog on screen that
        # nothing knew of (body_pick_many, 1 run in 10: "Move/Copy held no body").
        if getattr(dialog, "_seen_on_screen", False):
            _OPEN["dialog"] = None
        return None
    try:
        dialog._seen_on_screen = True
    except Exception:
        pass
    return dialog


class _CloseWatch:
    """A design is closing (FreeCAD's GUI document observer: called BEFORE its 3D views and view
    providers go). Its open dialog goes first. Left open, it was in the middle of it all: the
    closing view takes the keyboard (MDIView::canClose), the value box beside the arrow lost it
    and took the number still being typed, and the arrow asked the half-deleted view for its
    camera: FreeCAD crashed, with every other open design (2026-12-23, Extrude, Fillet, Chamfer,
    Press Pull, Offset Face; scenario close_with_dialog)."""

    def slotDeletedDocument(self, gdoc):
        try:
            _design_closing(gdoc.Document)
        except Exception as exc:
            warn("the open dialog of a closing design: %s" % exc)


_CLOSES = {"watch": None}


def _watch_closes():
    if _CLOSES["watch"] is not None:
        return
    try:
        watch = _CloseWatch()
        Gui.addDocumentObserver(watch)
        _CLOSES["watch"] = watch
    except Exception as exc:
        warn("the watch for closing designs: %s" % exc)


def _design_closing(doc):
    dialog = _OPEN["dialog"]
    if dialog is None or getattr(dialog, "_closed", False):
        return
    own = getattr(dialog, "doc", None)
    try:
        if own is None or own.Name != doc.Name:
            return
    except Exception:
        return  # (its design is gone already)
    from . import undo_leftover

    undo_leftover.design_closing(doc)  # (its undo step, while the dialog can still be told)
    drop = getattr(dialog, "_drop_with_design", None)
    if drop is None:  # (Measure, Create Sketch's planes, Units...: closing them changes nothing)
        drop = getattr(dialog, "reject", None) or dialog.finish
    drop()


def set_current(dialog):
    _OPEN["dialog"] = dialog
    if dialog is not None:
        _watch_closes()
        try:  # (wave 7, components-2) Panel._close tells a kept step from a cancelled one
            dialog._undo_count_at_open = dialog.doc.UndoCount
            from . import components

            dialog._outside_tips_at_open = components.outside_tips(dialog.doc)
            # (assembly context) the steps this command makes are the active component's,
            # also on a body of another component: _end_transaction claims them
            active = components.active_component(dialog.doc)
            dialog._active_at_open = active
            dialog._last_id_at_open = components.last_id(dialog.doc)
        except Exception:
            pass
        try:  # (bodies that are on only to draw a sketch of them: Panel._close)
            from . import body_visibility

            dialog._solids_off_at_open = body_visibility.solids_off(dialog.doc)
        except Exception:
            pass
        try:  # Fusion: starting a command stops the timeline's playback
            from . import timeline_ui

            timeline_ui.stop_playback()
        except Exception as exc:
            warn("timeline playback: %s" % exc)


def handle_released():
    """A drag handle was let go (after its on_release): the open dialog's rebuild that waits
    for the changes to rest runs now, not PAUSE_MS later (review finding DRAFT-2-F5: every
    slow dialog's last result came 0.2 s late)."""
    try:
        dialog = current()
        settle = getattr(dialog, "settle_now", None)
        if settle is not None:
            settle()
    except Exception as exc:
        warn("drag release: %s" % exc)


def button_held():
    """True while a mouse button is down (Qt keeps the state, whatever widget has it)."""
    try:
        return pointer.buttons() != QtCore.Qt.NoButton
    except Exception:
        return False


# Editors for existing features: {type key: function(obj)}. The type key is the
# FreeCAD TypeId ("PartDesign::Fillet") or "Fission180::<Fission180Type>" for Fission 180's
# own Python features. Feature modules declare EDITORS = {...}; commands.py collects
# them. The timeline and the browser open features with edit_object().
EDITORS = {}
# Extra entries of the timeline's right-click menu: {type key: [(text, fn(obj), enabled(obj))]}
# (a Derive's Update Derive / Break Link). Modules declare MENU_EXTRAS = {...}.
MENU_EXTRAS = {}


def dialog_button(role, enabled_only=True):
    """The enabled OK ("accept") or Cancel/Close ("reject") button of the open task
    dialog, or None. FreeCAD keeps them in the TaskEditControl's button box.
    enabled_only=False: also a greyed one (a dialog that greys its OK while a refusal
    stays, fillet_ui)."""
    want = (
        QtWidgets.QDialogButtonBox.AcceptRole
        if role == "accept"
        else QtWidgets.QDialogButtonBox.RejectRole
    )
    if not Gui.Control.activeDialog():
        return None
    found = None
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        parent = box.parentWidget()
        if parent is None or parent.metaObject().className() != "Gui::TaskView::TaskEditControl":
            continue
        for button in box.buttons():
            if box.buttonRole(button) == want and (button.isEnabled() or not enabled_only):
                if button.isVisible():
                    return button
                found = found or button  # the Tasks tab may be hidden behind the Model tab
    return found


def press_dialog_button(role):
    """Click the open dialog's OK or Cancel, exactly as a mouse click on it does (the
    marking menu offers them, as Fusion's does while a command is open)."""
    try:
        button = dialog_button(role)
        if button is None:
            return False
        button.click()
        return True
    except Exception as exc:
        warn("could not press %s: %s" % ("OK" if role == "accept" else "Cancel", exc))
        return False


def type_key(obj):
    kind = getattr(obj, "Fission180Type", "")
    return "Fission180::" + kind if kind else obj.TypeId


@busy.says(lambda obj: tr("Opening {step}", step=obj.Label) if hasattr(obj, "Label") else tr("Opening the step"))
def edit_object(obj):
    """Open the right dialog for an existing feature (Fusion: double-click in the
    timeline). Finishes whatever is open first."""
    from . import commands

    if obj is None or not commands.finish_open_dialog():
        return
    try:
        editor = EDITORS.get(type_key(obj))
    except ReferenceError:
        return  # it was the unfinished step of the dialog that was just cancelled
    from . import edit_rollback, still_saved

    doc = obj.Document
    still_saved.opens(doc)  # (Cancel leaves a saved design saved)
    # Fusion: the marker goes to the step being edited. A step after the marker: rolled
    # forward to before its editor opens, and back once nothing is edited (as before). A
    # step before it: a Fission 180 dialog rolls back to it inside its undo step
    # (edit_rollback.take), so Ctrl+Z after the edit leaves the marker where it was.
    back = edit_rollback.roll_forward(obj)
    edit_rollback.request(obj)
    _unselect_whole(obj)
    try:
        if editor is not None:
            editor(obj)
        else:
            Gui.ActiveDocument.setEdit(obj.Name)
    except Exception as exc:
        warn("could not edit %s: %s" % (obj.Label, exc))
    edit_rollback.unclaimed(doc)
    if back is not None:
        edit_rollback.back_later(doc.Name, *back)
    if _OPEN["dialog"] is None and (Gui.ActiveDocument is None or Gui.ActiveDocument.getInEdit() is None):
        still_saved.closed(doc)  # (nothing opened)


def _unselect_whole(obj):
    """The timeline click selected the step itself. Rolled to it, the step is shown; a click
    on an object FreeCAD has selected whole selects its parent (the body), so the first click
    on the step's faces in its dialog picked the whole body."""
    try:
        for sel in Gui.Selection.getSelectionEx("", 0):
            for sub in list(sel.SubElementNames) or [""]:
                found = sel.Object.getSubObject(sub, retType=1) if sub else sel.Object
                if found is obj and not sub.split(".")[-1]:
                    Gui.Selection.removeSelection(sel.Object.Document.Name, sel.Object.Name, sub)
    except Exception as exc:
        warn("could not clear the selection: %s" % exc)


# (not "1,000", which can mean two things: parameters_core._refuse_thousands says so)
_BARE_NUMBER = re.compile(
    r"^\s*[+-]?(?![1-9]\d{0,2},\d{3}\s*$)(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?\s*$"
)


def plain_value(number, unit="mm"):
    """A plain number typed for a value of `unit`, in that unit: a length is in the design's
    units, like Fusion ("1.5" in a design in inches is 1.5 in: browser > Change Active
    Units; it was 1.5 mm, beta 3 VEX QA), an angle in degrees."""
    if unit != "mm":
        return float(number)
    try:
        from . import browser_core

        return browser_core.plain_length(number, App.ActiveDocument)
    except Exception:
        return float(number)


# Sums of numbers and units only ("1/2", "10/2", "2*3 mm", "1 in + 3 mm"): FreeCAD's box takes
# them as an expression and spends the next Enter working them out (the dialog keeps the
# formula: preview.FormulaInput). A parameter's name is no such sum.
_UNIT_WORDS = r"(?:mm|cm|m|um|in|inch|inches|ft|foot|feet|thou|mil|deg|°|rad|\"|')"
_SIGNED = re.compile(r"\s*[-+]\s*[\d.,]+\s*[^\W\d_]*[\"'°]?\s*")  # "-5", "-2.5 cm"
_ARITHMETIC = re.compile(
    r"\s*[-+]?\s*[(]*\s*[\d.,]+\s*%s?\s*[)]*(?:\s*[-+*/]\s*[(]*\s*[\d.,]+\s*%s?\s*[)]*)+\s*"
    % (_UNIT_WORDS, _UNIT_WORDS)
)


_MM_PER = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}


def _exact_text(value, unit):
    """`value` (mm, deg) as a box's text, exact and in the design's units ("0.375 in")."""
    if unit == "mm":
        try:
            from . import design_units

            shown = design_units.length_unit()
        except Exception:
            shown = "mm"
        return "%.12g %s" % (value / _MM_PER.get(shown, 1.0), shown if shown in _MM_PER else "mm")
    if unit == "deg":
        return "%.12g deg" % value
    return "%.12g" % value


# The keys that step a value box's number up and down (as the wheel does)
_STEP_KEYS = (
    QtCore.Qt.Key_Up,
    QtCore.Qt.Key_Down,
    QtCore.Qt.Key_PageUp,
    QtCore.Qt.Key_PageDown,
)


class _FractionEnter(QtCore.QObject):
    """Enter after a fraction ("3/4 in", "1 1/2") or a sum ("1/2", "10/2") finishes the
    command at once, as in Fusion. FreeCAD's box spends the first Enter after an expression
    rewriting it: a fraction is settled first, so the Enter goes on to the dialog; a sum is a
    formula the dialog keeps, so the box takes the Enter and the same Enter is sent again."""

    def __init__(self, field):
        super().__init__()
        self.field = field

    def _stepped(self):
        self.field._stepping = False

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Wheel or (
                event.type() == QtCore.QEvent.KeyPress and event.key() in _STEP_KEYS
            ):
                self.field.settle_typed()
                self.field._stepping = True
                QtCore.QTimer.singleShot(0, self._stepped)
            if event.type() == QtCore.QEvent.KeyPress and event.key() in (
                QtCore.Qt.Key_Return,
                QtCore.Qt.Key_Enter,
            ):
                field = self.field
                if field._again:  # (the Enter sent again below: it goes on to the dialog)
                    field._again = False
                    return False
                key, mods = event.key(), event.modifiers()
                if field.unreadable():
                    # what is no value is refused and the dialog stays open, as in Fusion: this
                    # Enter was also its OK, and the dialog went with the reason (2026-12-21
                    # hunt)
                    field.settle_typed()
                    from .extrude_finish import typed_again

                    typed_again()  # (the next number replaces the value put back)
                    return True
                if field._settle_fraction():
                    # this Enter would only make FreeCAD's box rewrite the text: the same
                    # Enter again, now that the box holds a plain value, goes to the dialog
                    field._again = True
                    QtCore.QTimer.singleShot(0, lambda: _press_again(obj, key, mods, field))
                    return True
                typed = field._typed
                # (a minus alone too: "-5" is a formula to FreeCAD's box, and the dialog stayed
                # open on it; the primitives had their own cure, EnterTakesNumber)
                if typed and (_SIGNED.fullmatch(typed) or _ARITHMETIC.fullmatch(typed)):
                    # a formula ("1/2", "100/2"): FreeCAD's box takes this Enter to work it
                    # out (the dialog keeps the formula), and the same Enter again finishes
                    field._again = True
                    QtCore.QTimer.singleShot(0, lambda: _press_again(obj, key, mods, field))
        except Exception as exc:
            warn("value box: %s" % exc)
        return False  # (the Enter goes on)


def _press_again(widget, key, modifiers, field=None):
    try:
        if widget.isVisible():
            for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
                QtWidgets.QApplication.sendEvent(widget, QtGui.QKeyEvent(kind, key, modifiers))
    except RuntimeError:
        pass  # (the box went with its dialog)
    except Exception as exc:
        warn("value box: %s" % exc)
    if field is not None:
        field._again = False  # (not sent: the next Enter is a person's again)


MOST = 1e9  # the largest number a value box takes (a length: 1000 km)


def _show_digits(box, finer=0):
    """A length box of a design in inches shows three decimals, as Fission 180's sketch boxes
    do (LENGTH_DIGITS): with FreeCAD's two, 3/8 in read "0.38 in" and 0.1 mm "0.00 in". The box
    keeps the number format of the value it is given first. `finer`: so many decimals more, for
    a box of small numbers (a tolerance of 0.0004 in read "0.000 in")."""
    try:
        from . import design_units

        digits = design_units.box_digits()
        if digits is None:
            return
        value = App.Units.Quantity(0.0, App.Units.Length)
        value.Format = dict(value.Format, Precision=digits + finer)
        box.setProperty("value", value)
    except Exception as exc:
        warn("value box: %s" % exc)


_SMALL_LENGTH = re.compile(r"^-?\d+(?:([.,])\d+)?\s*(?:\u00b5m|\u03bcm|nm)$")


def _text_in_mm(value):
    """A length below 0.1 mm for a value box: "0.01 mm", "0.0125 mm"."""
    whole, _point, part = ("%.6f" % value).partition(".")
    return "%s.%s mm" % (whole, part.rstrip("0").ljust(2, "0"))


class DistanceField:
    """A plain number typed in the box is in the design's units (mm, inches...; degrees for
    an angle), like Fusion (plain_value). FreeCAD's box reads it in the unit it *shows*:
    after a value below 0.1 mm it showed "50.00 µm", and the next "4" typed became 4 µm
    (found by the fillet QA). `in_mm`: such a small length is shown in mm, as in Fusion
    ("0.01 mm", not "10.00 µm"); False leaves it as FreeCAD writes it."""

    def __init__(self, value=0.0, unit="mm", on_change=None, finer=0, in_mm=True):
        self.unit = unit
        self._in_mm = bool(in_mm) and unit == "mm"
        self._told = float(value)  # the last value set, or given to the dialog
        self._again = False  # (_FractionEnter: an Enter it sends again)
        self._stepping = False  # (_FractionEnter: an arrow key or the wheel is being handled)
        self.widget = Gui.UiLoader().createWidget("Gui::QuantitySpinBox")
        self.widget.setProperty("unit", unit)
        self.widget.setProperty("minimum", -MOST)
        self.widget.setProperty("maximum", MOST)
        if unit == "mm":
            _show_digits(self.widget, finer)
        self._put(float(value))
        # autoNormalize stays on: switched off, the box re-read its own rounded text when
        # it lost the focus ("12.57 mm" for 4*pi), a silent loss of precision. The cost: the
        # first Enter after a sum ("2*0.25") only evaluates it, a second Enter is OK.
        self._on_change = on_change
        self._quiet = False
        self._typed = None  # text typed since the box was last settled
        self._before = None  # the value before that typing began (put back on a refusal)
        # A preview.FormulaInput (or blend_field.ValueField) on this field stores a typed
        # parameter or formula on the feature; without one the field itself works out what
        # was typed (wave 7, params: "Arm_Length" in the Move dialog gave 0, "-2 *
        # Arm_Length" was read as -2 mm: FreeCAD's box drops what it cannot read)
        self.formula_input = None
        self.refused = ""  # why the last thing typed was no value ("" when it was one)
        # parameter names are offered while typing (parameters_complete.py)
        self.widget.setProperty("fission180_formula", True)
        try:
            from . import design_units

            kind = {"deg": "angle", "": "number"}.get(unit, "length")
            self.widget.setToolTip(design_units.hint(kind=kind))
        except Exception:
            pass
        edit = self.widget.findChild(QtWidgets.QLineEdit)
        if edit is not None:
            edit.textEdited.connect(self._edited)
        connect_box(self.widget, "editingFinished", "editingFinished()", self._settle)
        connect_box(self.widget, "valueChanged", "valueChanged(Base::Quantity)", self._changed)
        self._enter = _FractionEnter(self)
        self.widget.installEventFilter(self._enter)
        if self._in_mm and edit is not None:
            # (after _settle: by then what was typed is a value)
            connect_box(self.widget, "editingFinished", "editingFinished()", self._show_mm)
            edit.textChanged.connect(self._show_mm)
            self._show_mm()

    def _show_mm(self, *_):
        """FreeCAD's box wrote a small length as "10.00 µm": the same value, in mm. The box
        reads any text put in it, so it is told nothing of this one and keeps its value."""
        try:
            edit = self.widget.findChild(QtWidgets.QLineEdit)
            shown = _SMALL_LENGTH.match(edit.text()) if edit is not None else None
            if shown is None or self._typed is not None:
                return
            value = float(self.widget.property("rawValue"))
            if abs(value - self._told) <= 1e-5:  # (read back from the rounded text)
                value = self._told
            quiet, self._quiet = self._quiet, True
            blocked = edit.blockSignals(True)
            try:
                self.widget.setProperty("rawValue", value)
                edit.setText(_text_in_mm(value).replace(".", shown.group(1) or "."))
            finally:
                edit.blockSignals(blocked)
                self._quiet = quiet
        except RuntimeError:
            pass  # (the box went with its dialog)
        except Exception as exc:
            warn("value box: %s" % exc)

    def bind(self, obj, prop):
        """Bind to obj.prop so typed expressions (=Parameters.width) are stored on it."""
        try:
            self._binding = Gui.ExpressionBinding(self.widget).bind(obj, prop)
        except Exception as exc:
            warn("expression binding unavailable: %s" % exc)

    def value(self):
        typed = self._bare()
        if typed is not None:
            return typed if abs(typed) <= MOST else self._last_good()
        if self._formula_typed():
            try:  # a parameter or formula typed and not settled yet (Enter is OK at once)
                return self._read(self._typed).value
            except Exception:
                pass  # half-typed, or no value: the box's last value until it is settled
        value = float(self.widget.property("rawValue"))
        # (FreeCAD's box works "10/0" out as infinite: never handed to a dialog)
        return value if math.isfinite(value) else self._last_good()

    def _last_good(self):
        """The value from before the typing began, for what is no usable number."""
        return self._before if self._before is not None else 0.0

    def being_typed(self):
        """Something is typed in it and not settled yet: a number that a preview worked out has to wait."""
        return self._typed is not None

    def set_value(self, value):
        self._typed = None
        self._told = float(value)
        self._quiet = True
        try:
            self._own_unit()
            self._put(float(value))
        finally:
            self._quiet = False

    def hold(self, value):
        """The typing is finished and means `value`: held exactly, and the dialog is told when
        the box had made another number of it."""
        try:
            if not self.widget.isVisible():
                return
            shown = float(self.widget.property("rawValue"))
        except RuntimeError:
            return  # the box went with its dialog
        if abs(shown - value) <= 1e-9 * max(1.0, abs(value)):
            return
        self.take(value)

    def _put(self, value):
        """The box holds exactly `value`. FreeCAD's box writes a new value as text ("8.47 mm")
        and reads that text back, so it held 8.47 for 8.4667 (a hole a third of an inch from the
        edge moved when only its other distance was typed). The same value once more changes no
        text, and is kept as it is."""
        for _again in range(2):
            self.widget.setProperty("rawValue", value)

    def _own_unit(self):
        """FreeCAD's box takes on the unit of whatever is typed: after "45 deg" (refused) a
        length box went on showing its millimetres as "3.00°" (2026-12-21 hunt)."""
        try:
            held = self.widget.property("value")
            if held is not None and held.Unit != App.Units.Quantity("1 " + self.unit).Unit:
                self.widget.setProperty("unit", self.unit)
        except Exception:
            pass

    def settle_typed(self):
        """The box is about to step (an arrow key, the wheel): what was typed counts first.
        "5" and the Up key showed 6 and went on giving the dialog 5 (2026-12-21 hunt)."""
        if self._typed is None:
            return
        self._settle()
        finish = getattr(self.formula_input, "_finished", None)
        if finish is not None:
            finish()

    def unreadable(self):
        """True when what is typed now is no value for this box ("7 5", "nope", "45 deg" for a
        length). `Name = value` is left to the dialog (it makes the parameter)."""
        typed = self._typed
        if not typed or not typed.strip("= ") or _BARE_NUMBER.match(typed):
            return False
        from .parameters_core import split_assignment

        if split_assignment(typed)[0] is not None:
            return False
        try:
            self._read(typed)
            return False
        except ValueError:
            return True
        except Exception:
            return False

    def before_typing(self):
        """The value the box held before what is typed in it now (None: not known)."""
        return self._before if self._typed is not None else self.value()

    def put_back(self):
        """What was typed is no value: the value from before the typing again. FreeCAD's box
        had read part of it as a number ("7 5" as 7, "45 deg" as 45 mm) and the dialog's
        preview had followed (2026-12-21 hunt)."""
        before = self._before
        if before is None:
            return
        try:
            shown = float(self.widget.property("rawValue"))
            self.set_value(before)
        except RuntimeError:
            return  # the box went with its dialog
        owner = getattr(self._on_change, "__self__", None)
        if (
            self._on_change is not None
            and not getattr(owner, "_closed", False)
            and not abs(before - shown) <= 1e-12  # (also when it shows no number at all)
        ):
            self._on_change(before)

    def _refuse(self, reason):
        """No value: the one from before is put back and the reason said next to the mouse."""
        self.refused = str(reason)
        self.put_back()
        try:
            from . import commands

            commands.tell(self.refused)
        except Exception:
            pass
        value_refused(self, self.refused)

    def _bare(self):
        if self._typed is None or not _BARE_NUMBER.match(self._typed):
            return None
        return plain_value(typed_number.plain(self._typed), self.unit)

    def _formula_typed(self):
        """True when what was typed is for this field to work out itself: not a bare number
        (settled as before) and no FormulaInput that stores it on the feature."""
        return (
            self.formula_input is None
            and self._typed is not None
            and bool(self._typed.strip())
            and (
                not _BARE_NUMBER.match(self._typed)
                or abs(self._bare() or 0.0) > MOST  # (refused, and said)
            )
        )

    def _read(self, text):
        """What was typed, understood the one way every value box does (parameters.read)."""
        from . import parameters

        return parameters.read(App.ActiveDocument, text, self.unit)

    def _edited(self, text):
        if self._typed is None:
            try:
                self._before = float(self.widget.property("rawValue"))
            except Exception:
                self._before = None
        self._typed = typed_number.western(text)
        self.refused = ""

    def _settle_formula(self, raw):
        """A parameter, a formula or a value with a unit typed in a field that has no
        formula store: its value is taken; what is no value is refused with the reason next
        to the mouse, and the value from before is put back (never silently another number)."""
        try:
            if not self.widget.isVisible():
                return
            shown = float(self.widget.property("rawValue"))
        except RuntimeError:
            return  # the box went with its dialog
        owner = getattr(self._on_change, "__self__", None)
        alive = self._on_change is not None and not getattr(owner, "_closed", False)
        try:
            value = self._read(raw).value
        except ValueError as exc:
            self._refuse(exc)
            return
        value_taken(self)
        if abs(shown - value) <= 1e-12:
            return
        self.set_value(value)
        if alive:
            self._on_change(value)

    def _settle(self):
        """Editing finished: a plain number typed counts in the design's units (an angle
        in degrees). Only a value FreeCAD read in another unit is corrected; nothing is done
        while the dialog closes (leaving the box then also "finishes" it, after the value
        was taken)."""
        if self._settle_fraction():
            return
        raw = self._typed if self._formula_typed() else None
        typed, self._typed = self._bare(), None
        if raw is not None:
            try:
                self._settle_formula(raw)
            except Exception as exc:
                warn("value box: %s" % exc)
            return
        if typed is None or abs(typed) > MOST:
            return  # (too big: preview.FormulaInput says so and puts the value back)
        try:
            if not self.widget.isVisible():
                return
            if self.formula_input is None:
                value_taken(self)
            if abs(float(self.widget.property("rawValue")) - typed) <= 1e-12:
                return
        except RuntimeError:
            return  # the box went with its dialog
        try:
            self.set_value(typed)
            owner = getattr(self._on_change, "__self__", None)
            if self._on_change is not None and not getattr(owner, "_closed", False):
                self._on_change(typed)
        except Exception as exc:
            warn("value box: %s" % exc)

    def _settle_fraction(self):
        """An inch design's fraction typed ("1 1/2", "3/4 in"): FreeCAD's box reads only part
        of it ("1 1/2" as 1), so the box takes the value Fission 180 reads. True when done."""
        typed = self._typed
        if not typed:
            return False
        from .parameters_core import fractions

        if fractions(typed) == typed:
            return False
        self._typed = None
        try:
            if not self.widget.isVisible():
                return True
            value = self._read(typed).value
            # The box gets the exact value as text, as if it had been typed ("0.375 in" for
            # "3/8 in"). Setting the value made the box show it rounded ("0.37 in": 9.525 / 25.4
            # is 0.37499...), and FreeCAD read that text back when the focus left the box: a
            # 3/8 in hole came out 0.37 in deep (fix/ki-animation 6db1353f, this part only).
            edit = self.widget.findChild(QtWidgets.QLineEdit)
            if edit is not None:
                edit.setText(_exact_text(value, self.unit))
            if edit is None or abs(float(self.widget.property("rawValue")) - value) > 1e-9:
                self.set_value(value)
            if self.formula_input is None:
                value_taken(self)
            owner = getattr(self._on_change, "__self__", None)
            if self._on_change is not None and not getattr(owner, "_closed", False):
                self._on_change(value)
        except RuntimeError:
            pass  # (the box went with its dialog)
        except ValueError as exc:
            if self.formula_input is None:  # (else the dialog says why, as for any formula)
                self._refuse(exc)
            else:
                self.refused = str(exc)
                self.put_back()
        except Exception as exc:
            self.refused = str(exc)
            warn("value box: %s" % exc)
        return True

    def _changed(self, *_):
        if self._stepping and not self._quiet:
            stepped = getattr(self.formula_input, "stepped", None)
            if stepped is not None:
                stepped()
        if self._quiet:
            return
        value = self.value()
        if self._in_mm and abs(value - self._told) <= 1e-5 and self._typed is None:
            return  # (the box only wrote its value again: _show_mm)
        self._told = value
        if self._on_change:
            self._on_change(value)

    def parse(self, text):
        """The value of a plain number typed for this field somewhere else (the box next to
        an arrow): "25", "2,5", "1 in", "30 deg". A bare number is in the design's units
        (an angle in degrees), like a number typed in the field. ValueError says what to type
        instead."""
        text = typed_number.western(text).strip()
        if _BARE_NUMBER.match(text):
            return plain_value(typed_number.plain(text), self.unit)
        # a parameter or a formula works here as in every value box (parameters.read)
        return self._read(text).value

    def take(self, value):
        """Show `value` and tell the dialog, as if it had been typed in the field."""
        self.set_value(value)
        if self._on_change:
            self._on_change(float(value))


def value_refused(field, text):
    """What was typed in a dialog's `field` is no value (`text` says why). Every dialog then
    does the same: it says so until the box takes a value again (a preview rebuild wiped the
    words, or they only showed next to the mouse), and an OK or Enter that comes with the typo
    does not quietly make the step with the number from before (Panel._refused_ok)."""
    try:
        field.refused = text
        panel = current()
        if panel is None:
            return
        if not panel.message.text():
            panel.message.setText("⚠ " + text)
        panel._refusal = (field, panel.message.text(), time.monotonic())
    except Exception as exc:
        warn("value box: %s" % exc)


def value_taken(field):
    """`field` holds a value again: the dialog's words about what was typed there before go."""
    try:
        field.refused = ""
        panel = current()
        refusal = getattr(panel, "_refusal", None)
        if refusal is None or refusal[0] is not field:
            return
        panel._refusal = None
        if panel.message.text() == refusal[1]:
            panel.message.setText("")
            panel.show_status()
    except Exception as exc:
        warn("value box: %s" % exc)


def _with_refused_values(accept):
    """A dialog's accept(): not with a value just typed that was refused (Panel._refused_ok),
    and not again inside itself: a second Enter (or preview.EnterKey's late one) while OK still
    computed closed the dialog under the first ("QLabel already deleted", 2026-12-22). Another
    command that starts then ends the dialog as before (finish)."""

    @functools.wraps(accept)
    def wrapped(self, *args, **kwargs):
        # (by function: super().accept() in a dialog's own accept() is no second OK)
        running = self.__dict__.setdefault("_accepts_running", [])
        if accept in running and not getattr(self, "_ending_for_another", False):
            return False
        if self._refused_ok():
            self._message_in_sight()
            return False
        held = _held_note(self) if not running else None
        running.append(accept)
        try:
            with busy.doing(_words_for(self, tr("working out the shape"))):
                done = accept(self, *args, **kwargs)
        finally:
            running.remove(accept)
        if held is not None:
            _tell_held(self, held)
        if done is False and not running:
            self._message_in_sight()
        return done

    return wrapped


def _words_for(dialog, what):
    """What the "it is working" line says while the dialog computes: "Extrude: working out the shape"."""
    return tfmt("{command}: {doing}", command=getattr(dialog, "title", "") or tr("The step", about="the command that is working now, when its name is not known"), doing=what)


def _held_note(dialog):
    """The dialog's note that a typed number was held at the largest that fits, or ""."""
    note = getattr(getattr(dialog, "limits", None), "_note", "") or ""
    return note if " does not fit: limited to " in note else ""


def _tell_held(dialog, before):
    """A number too big typed and Enter at once: the largest that fits was looked for while OK
    ran, and the dialog closed with the note nobody had seen (80 mm typed, a 10 mm fillet made,
    no word). It is said next to the pointer then."""
    try:
        note = _held_note(dialog)
        if note and note != before and dialog._closed:
            from . import commands

            commands.tell(note + ".")
    except Exception as exc:
        warn("the size that was made: %s" % exc)


def connect_box(widget, name, signature, slot):
    """`widget.<name>.connect(slot)` for a DistanceField's box, connected by the signal's
    signature instead. FreeCAD's UiLoader makes that box, and looking up a signal on such a
    widget from Python (`widget.editingFinished`) kept its Python side alive for the rest of
    the session (PySide 6.8 with FreeCAD's wrappers; `valueChanged` also left an error behind
    that held it): 9 boxes per Extrude dialog. The same signal (`valueChanged` is the
    Base::Quantity one, the one `.valueChanged` gave), the same slot, called the same way and
    in the same order. A signature the widget does not have: connected by name, as before."""
    try:
        if QtCore.QObject.connect(widget, QtCore.SIGNAL(signature), slot):
            return
    except Exception:
        pass
    getattr(widget, name).connect(slot)


def view_widget():
    """The OpenGL widget of the active 3D view (it gets the mouse and the keys), or None."""
    try:
        area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
        sub = area.activeSubWindow() or (area.subWindowList() or [None])[-1]
        if sub is None:
            return None
        for widget in sub.findChildren(QtWidgets.QWidget):
            if widget.metaObject().className() == "QOpenGLWidget":
                return widget
    except Exception:
        pass
    return None


class PollOnMove:
    """Runs a drag handle's poll right after each mouse move over the 3D view while a mouse
    button is held, instead of up to POLL_MS later on its timer: the dialog and the value box
    take a dragged handle's new value at once (Luca, 2026-10-22: "the angle dragger doesn't
    even update"). Coin moves the handle itself while it handles the move; the poll queued
    here runs just after that. At most one poll is queued at a time (a mouse can send moves
    faster than a poll takes). The handle's timer keeps running (hover, a lost release).
    remove() with the handle."""

    def __init__(self, poll):
        self.poll = poll
        self.queued = False
        self.alive = True
        self.filter = _MoveFilter(self)
        self.widget = view_widget()
        if self.widget is not None:
            self.widget.installEventFilter(self.filter)

    def _run(self):
        self.queued = False
        if not self.alive:
            return
        try:
            self.poll()
        except Exception as exc:
            warn("drag: %s" % exc)

    def remove(self):
        self.alive = False
        widget, self.widget = self.widget, None
        if widget is not None:
            try:
                widget.removeEventFilter(self.filter)
            except Exception:
                pass  # the view went with its document
        self.filter.guard = None


class _MoveFilter(QtCore.QObject):
    """PollOnMove's event filter on the 3D view. A class made once, here, that holds its
    PollOnMove as an attribute: one made inside PollOnMove.__init__ (it used to be) kept
    every PollOnMove alive for the rest of the session, with its handle, dialog and
    preview, as PySide never frees a reference loop that goes through a Qt class made in
    a function (E8-01). The same holds for every filter class of this kind."""

    def __init__(self, guard):
        super().__init__()
        self.guard = guard  # None once removed

    def eventFilter(self, obj, event):
        guard = self.guard
        try:
            if (
                guard is not None
                and guard.alive
                and not guard.queued
                and event.type() == QtCore.QEvent.MouseMove
                and event.buttons() != QtCore.Qt.NoButton
            ):
                guard.queued = True
                QtCore.QTimer.singleShot(0, guard._run)
        except Exception:
            pass
        return False


def poll_on_move(poll):
    """A PollOnMove for a handle's poll, or None when the 3D view is not there."""
    try:
        return PollOnMove(poll)
    except Exception as exc:
        warn("drag: %s" % exc)
        return None


def drop_poll_on_move(handle):
    mover = getattr(handle, "_move_poll", None)
    handle._move_poll = None
    if mover is not None:
        mover.remove()


def mm_per_pixel(view, point):
    """How many millimetres one pixel of the 3D view covers at the 3D `point`: from the
    camera (orthographic: its height over the view's height; perspective: the width of the
    view at the point's depth), so a handle can be given a size that looks the same on the
    screen whatever the part is. Falls back to measuring two pixels of the view."""
    try:
        from pivy import coin

        camera = view.getCameraNode()
        gl = view_widget()
        ratio = (gl.devicePixelRatioF() if gl is not None else 1.0) or 1.0
        height_px = max(float(view.getSize()[1]) / ratio, 1.0)
        if camera.isOfType(coin.SoOrthographicCamera.getClassTypeId()):
            height = float(camera.height.getValue())
        else:
            position = App.Vector(*camera.position.getValue().getValue())
            look = App.Vector(view.getViewDirection())
            depth = max((App.Vector(point) - position).dot(look), 1e-6)
            height = 2.0 * depth * math.tan(float(camera.heightAngle.getValue()) / 2.0)
        if height > 0:
            return height / height_px
    except Exception:
        pass
    try:
        x, y = view.getPointOnViewport(App.Vector(point))
        a = view.getPoint((int(x), int(y)))
        b = view.getPoint((int(x) + 10, int(y)))
        return max((a - b).Length / 10.0, 1e-6)
    except Exception:
        return 0.1


def handle_size_at(view, point, pixels=None, lo=None, hi=None):
    """The size (mm) of a drag arrow at the 3D `point` that looks the same on the screen
    whatever the part is (arrow_box_core.handle_size, with the view's own scale).
    `hi` (mm) caps it for a short picked edge, `lo` keeps it visible on a tiny part."""
    from . import arrow_box_core

    pixels = arrow_box_core.ARROW_PIXELS if pixels is None else pixels
    lo = arrow_box_core.MIN_SIZE if lo is None else lo
    return arrow_box_core.handle_size(drawn_mm_per_pixel(view, point), pixels, lo, hi)


def drawn_mm_per_pixel(view, point):
    """mm_per_pixel for something drawn at a size in millimetres: the headset's own while VR shows
    the view (the hidden desktop camera's zoom says nothing there)."""
    return pointer.drawn_pixel_mm(view, point) or mm_per_pixel(view, point)


def on_top_root(coin, place):
    """The root node of a drag handle: drawn over the part and grabbable through it, as
    Fusion's manipulators are (Luca, 2026-10-13: "arrows for dragging get occluded by
    bodies"). Coin's SoAnnotation renders its children after everything else without
    depth testing, so the arrow shows in front of a body that is nearer to the camera;
    its pick style SHAPE_ON_TOP sorts the handle's pick in front of that body's, so a
    press on the visible arrow starts the drag instead of selecting the face over it.
    `place` (the handle's SoTransform) stays child 0: the scenarios read the handle's
    position from `root.getChild(0).translation`."""
    root = coin.SoAnnotation()
    root.addChild(place)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.SHAPE_ON_TOP
    root.addChild(pick)
    return root


BOX_TAKEN = {"time": 0.0}  # when a click elsewhere last took a value typed in an arrow's box


def box_click_taken(seconds=0.5):
    """True just after a click outside an arrow's value box took what was typed in it. That
    click only leaves the box (Fusion): the value can move the arrow away from under the
    mouse, and the click must not count as a pick of what is under it then."""
    return time.time() - BOX_TAKEN["time"] < seconds


def _doc_alive(doc):
    """The document is still open (a closed one raises on any attribute)."""
    if doc is None:
        return True  # (a panel with no document: nothing to check)
    try:
        return doc.Name in App.listDocuments()
    except Exception:
        return False


def _alive(widget):
    """False once Qt deleted the widget (its 3D view closed with the document)."""
    try:
        widget.objectName()
        return True
    except (RuntimeError, AttributeError):
        return False


class ArrowValueBox(QtWidgets.QLineEdit):
    """The value box next to a drag arrow in the 3D view, like Fusion's: it shows exactly
    what the dialog's field shows (with units) and moves with the arrow while it is
    dragged. Click it and type a value or a formula; the preview follows a number while it is
    typed (_preview), Enter (or clicking elsewhere) takes
    it like the dialog's field does. Esc cancels the command, as it does anywhere else.
    It never takes the keyboard by itself, and it never covers the arrow's heads.

    text():        what to show (the dialog field's text)
    commit(text):  the user typed `text` here and pressed Enter
    cancel():      Esc was pressed in the box (the dialog cancels, like Esc elsewhere)
    other_side:    the box starts on the arrow's other side (a second arrow that can sit on
                   the first one: side two's)
    past_tip:      the box starts past the arrow's tip (a third one: the start offset's)
    The dialog owns the box (the arrows are rebuilt often; typing must survive that);
    discard() it when the dialog closes."""

    STYLE = (
        "QLineEdit#Fission180ArrowValue { background: #fafafa; color: #111111;"  # no-tr
        " border: 1px solid #3fa9f5; border-radius: 2px; padding: 1px 4px;"
        " selection-background-color: #3fa9f5; selection-color: #ffffff; }"
    )

    STAYS_ON_SCREEN = False  # with its place off the screen: hidden (True: at the edge)
    SCREEN_EDGE = 40  # px from the view's edge it then sits

    def __init__(self, text, commit, parent=None, cancel=None, other_side=False, past_tip=False):
        super().__init__(parent if parent is not None else view_widget())
        self.other_side = other_side  # starts on the arrow's other side (arrow_box_core.spot)
        self.past_tip = past_tip  # starts past the arrow's tip
        self.setObjectName("Fission180ArrowValue")
        from . import neon_qss_panels

        neon_qss_panels.style(self, self.STYLE, "arrow_value")
        self.setFocusPolicy(QtCore.Qt.ClickFocus)  # never by Tab, never by itself
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
        self._text = text
        self._commit = commit
        self._cancel = cancel
        self.edited = False  # the user typed in the box since it last showed the field
        self._value_then = None  # what the dialog's value was as that typing began
        self.anchor = None  # widget pixel of the arrow point it sits next to
        self.handle_pixels = None  # (tail, tip, radius) of the handle on the screen, pixels
        self._placed = None  # what the last placement was worked out from (nothing new: skip)
        self._off_at = None  # where the mouse was last seen off the handle (handle_hovered)
        self._way = None  # the side it went to last time (arrow_box_core.spot_and_way keep)
        self._later = QtCore.QTimer(self)
        self._later.setSingleShot(True)
        self._later.timeout.connect(self._preview)
        self.textEdited.connect(self._typed)
        self.returnPressed.connect(self._enter)
        self.hide()

    # -- what it shows -----------------------------------------------------------------
    def refresh(self):
        """Show the dialog's value, unless the user is typing in the box."""
        try:
            if self.edited or self.hasFocus():
                return
            text = self._text() or ""
            if text != self.text():
                self.setText(text)
                self.setCursorPosition(0)
            width = self.fontMetrics().horizontalAdvance(self.text() + "00") + 12
            if self.width() != max(72, width):
                self.setFixedWidth(max(72, width))
        except RuntimeError:
            pass  # the dialog's field went with its dialog
        except Exception as exc:
            warn("value box: %s" % exc)

    def place(self, view, point, direction=None, size=0.0):
        """Sit beside the arrow (Coin's SoTranslate1Dragger) whose middle is the 3D
        `point`. The arrow points along `direction`; `size` is its size (its tips are
        arrow_box_core.REACH sizes from the middle, its heads arrow_box_core.HEAD wide)."""
        from . import arrow_box_core

        tail = tip = point
        radius = 0.0
        if direction is not None and size > 0:
            along = App.Vector(direction)
            if along.Length > 1e-12:
                along.normalize()
                tail = point - along * (arrow_box_core.REACH * size)
                tip = point + along * (arrow_box_core.REACH * size)
                radius = arrow_box_core.HEAD * size
        self.place_segment(view, point, tail, tip, radius)

    def place_segment(self, view, anchor, tail, tip, radius, avoid=(), avoid_rects=()):
        """Sit beside a handle whose grabbable part runs from the 3D point `tail` to the 3D
        point `tip` and is `radius` mm wide (half its width); `anchor` is the 3D point the
        box belongs to (the handle's middle). The box goes beside the handle as it shows on
        the screen, never over it (nor over the dialog's other handles, `avoid`: their
        (tail, tip, radius) in pixels, nor over its other boxes, `avoid_rects`), so an
        arrow that points sideways (a side face in the Front view) stays grabbable. Hidden
        when the anchor is off screen, unless it is being typed in (or STAYS_ON_SCREEN)."""
        from . import arrow_box_core

        parent = self.parentWidget()
        if parent is None:
            return
        avoid_rects = tuple(avoid_rects) + self._covered(parent)
        ratio = parent.devicePixelRatioF() or 1.0
        height = parent.height()

        def pixel(p):
            x, y = view.getPointOnViewport(p)
            return x / ratio, height - y / ratio

        anchor = App.Vector(anchor)
        ax, ay = pixel(anchor)
        if not (0 <= ax < parent.width() and 0 <= ay < height):
            if self.isVisible() and (self.edited or self.hasFocus()):
                # (the preview of what is typed drew its arrow off the screen: hidden, the box
                # lost the keyboard, and "60 Tab 60" for a Box became a length of 6060)
                return
            if not self.STAYS_ON_SCREEN:
                self.hide()
                return
            edge = self.SCREEN_EDGE
            ax = min(max(ax, edge), max(parent.width() - edge, edge))
            ay = min(max(ay, edge), max(height - edge, edge))
        self.anchor = QtCore.QPoint(int(ax), int(ay))
        tail_px = pixel(App.Vector(tail))
        tip_px = pixel(App.Vector(tip))
        radius_px = 0.0
        if radius > 0:
            # How wide the handle looks: its radius across the line of sight.
            look = App.Vector(view.getViewDirection())
            along = App.Vector(tip) - App.Vector(tail)
            side = look.cross(along) if along.Length > 1e-9 else App.Vector()
            if side.Length < 1e-9:
                side = look.cross(App.Vector(1, 0, 0))
                if side.Length < 1e-9:
                    side = look.cross(App.Vector(0, 1, 0))
            side.normalize()
            edge = pixel(anchor + side * radius)
            radius_px = ((edge[0] - ax) ** 2 + (edge[1] - ay) ** 2) ** 0.5
        self.handle_pixels = (tail_px, tip_px, radius_px)
        tail, tip, radius = tail_px, tip_px, radius_px
        box = (self.width(), self.height())
        # Placed again only when something moved (the box is polled every 30 ms by its
        # handle; working out the spot each time cost a tenth of a millisecond per handle).
        key = (
            (round(ax), round(ay), round(tail[0]), round(tail[1]), round(tip[0]), round(tip[1])),
            round(radius),
            box,
            tuple(tuple(map(round, (t[0], t[1], p[0], p[1], r))) for (t, p, r) in avoid),
            tuple(avoid_rects),
        )
        if key == self._placed and self.isVisible():
            return
        self._placed = key
        left, top, self._way = arrow_box_core.spot_and_way(
            (ax, ay),
            tail,
            tip,
            radius,
            box,
            (parent.width(), height),
            other_side=self.other_side,
            past_tip=self.past_tip,
            avoid=avoid,
            avoid_rects=avoid_rects,
            keep=self._way,
        )
        if self.pos() != QtCore.QPoint(left, top):
            self.move(left, top)
        if not self.isVisible():
            self._off_at = None  # (seen anew: the mouse has not come to its handle yet)
            self.show()
            self.raise_()

    COVER_S = 0.5  # how long the panels found floating over the view are trusted

    def _covered(self, parent):
        """The parts of the 3D view that FreeCAD's floating panels (its overlay: the command
        dialog over the right of the view) cover, as (left, top, width, height) in the view's
        pixels: a box there would be hidden under the dialog, so it goes elsewhere."""
        now = time.monotonic()
        cached = getattr(self, "_cover_cache", None)
        if cached is not None and now - cached[0] < self.COVER_S:
            return cached[1]
        rects = []
        try:
            main = Gui.getMainWindow()
            view_rect = QtCore.QRect(parent.mapToGlobal(QtCore.QPoint(0, 0)), parent.size())
            for widget in main.findChildren(QtWidgets.QTabWidget):  # (the overlay is one)
                if widget.metaObject().className() != "Gui::OverlayTabWidget":
                    continue
                if not widget.isVisible():
                    continue
                area = QtCore.QRect(widget.mapToGlobal(QtCore.QPoint(0, 0)), widget.size())
                common = area.intersected(view_rect)
                if common.isEmpty():
                    continue
                corner = parent.mapFromGlobal(common.topLeft())
                rects.append((corner.x(), corner.y(), common.width(), common.height()))
        except Exception:
            rects = []
        self._cover_cache = (now, tuple(rects))
        return self._cover_cache[1]

    HOVER_PIXELS = 14.0
    MOVED_PIXELS = 4  # (a hand's tremble after a click is no move)

    def handle_hovered(self):
        """True while the mouse is over the handle this box belongs to (as last placed) and
        was moved there. A handle that turns up under a mouse at rest was not pointed at: a
        click on an area put the taper disc under it, and the 10 typed next became a taper of
        10 degrees, "The distance must not be zero" (2026-12-21)."""
        pixels = self.handle_pixels
        parent = self.parentWidget()
        if pixels is None or parent is None or not self.isVisible():
            return False
        try:
            from . import arrow_box_core

            pos = parent.mapFromGlobal(pointer.global_pos())
            if not parent.rect().contains(pos):
                return False
            tail, tip, radius = pixels
            gap = arrow_box_core._segment_point(tail, tip, (pos.x(), pos.y()))
            if gap > radius + self.HOVER_PIXELS or self._off_at is None:
                self._off_at = pos
                return False
            return (pos - self._off_at).manhattanLength() > self.MOVED_PIXELS
        except Exception:
            return False

    # -- typing --------------------------------------------------------------------------
    PREVIEW_MS = 400  # the typing rested this long: what is typed is shown

    def _typed(self, _text):
        if not self.edited:
            self._value_then = self._text()
        self.edited = True
        self._later.start(self.PREVIEW_MS)

    def _preview(self):
        """The typing rested on a plain number: the part shows it, as Fusion does and as the
        dialog's own field does (only Enter did, which is OK already). The box keeps what is
        typed; Enter takes it as always. A half-typed number, a 0 (0.5 begins with it), a name or
        a formula waits for Enter."""
        try:
            if not self.edited or not self.hasFocus():
                return
            from . import parameters_core

            text = self.text().strip()
            if not parameters_core.is_plain(text) or not re.search(r"[1-9]", text):
                return
            if text[-1] in ".,-+/":
                return
            self._commit(text)
        except Exception as exc:
            warn("value box: %s" % exc)

    def being_typed(self):
        """A number is on its way in this box: the next key goes on with it. (While another window
        is the active one the box never gets the keyboard's focus: `2 5` typed on VR's number pad
        gave 5. A value that came from elsewhere since, a drag of the arrow, ends it.)"""
        return self.edited and (self.hasFocus() or (_has_keys(self) and self._text() == self._value_then))

    def _enter(self):
        self._take()

    def _take(self):
        if not self.edited:
            return
        self.edited = False
        self._later.stop()
        text = self.text()
        try:
            self._commit(text)
        except Exception as exc:
            warn("value box: %s" % exc)
        self.refresh()

    def event(self, event):
        # Esc while typing here cancels the command, as everywhere in Fusion. Claimed before
        # Qt looks for shortcuts, so it reaches keyPressEvent below.
        try:
            if (
                event.type() == QtCore.QEvent.ShortcutOverride
                and event.key() == QtCore.Qt.Key_Escape
            ):
                event.accept()
                return True
        except Exception:
            pass
        return super().event(event)

    def keyPressEvent(self, event):
        try:
            if event.key() == QtCore.Qt.Key_Escape:
                event.accept()
                self.edited = False  # what was typed is dropped with the command
                if self._cancel is not None:
                    self._cancel()
                return
        except Exception as exc:
            warn("value box: %s" % exc)
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        # A click puts the cursor somewhere in the text; Fusion selects the value so the
        # first key replaces it.
        QtCore.QTimer.singleShot(0, self._select_all)

    def _select_all(self):
        try:
            if self.hasFocus() and not self.edited:
                self.selectAll()
        except RuntimeError:
            pass

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        # Clicking elsewhere (OK, the 3D view) keeps what was typed, like the dialog field.
        try:
            if self.edited and event.reason() == QtCore.Qt.MouseFocusReason:
                BOX_TAKEN["time"] = time.time()
            self._take()
            self.refresh()
        except Exception as exc:
            warn("value box: %s" % exc)

    def discard(self):
        """Remove the box for good (the dialog closes)."""
        self._later.stop()
        self._commit = lambda _text: None
        self._text = lambda: ""
        self._cancel = None
        if not _alive(self):
            return
        try:
            self.hide()
            self.setParent(None)
            self.deleteLater()
        except RuntimeError:
            pass


_LIVE_HANDLES = weakref.WeakSet()  # every drag handle that polled lately (BoxCarrier)
LIVE_S = 0.5  # a handle that has not polled for this long has been removed


def live_handles():
    """The drag handles shown now: they poll every few tens of milliseconds while they
    live (follow_box), so one silent for half a second has gone with its dialog."""
    now = time.monotonic()
    try:
        return [h for h in list(_LIVE_HANDLES) if now - getattr(h, "_polled_at", 0.0) < LIVE_S]
    except Exception:
        return []


def handle_pixels(handle, widget):
    """(tail, tip, radius) of a handle's grabbable part in `widget` pixels (the 3D view's
    drawing widget), worked out as the value box does; None when it cannot be."""
    try:
        anchor, tail, tip, radius = handle.box_geometry()
        return geometry_pixels(handle.view, widget, anchor, tail, tip, radius)
    except Exception:
        return None


def geometry_pixels(view, widget, anchor, tail, tip, radius):
    """(tail, tip, radius) in `widget` pixels of a grabbable part given in 3D (see
    BoxCarrier.box_geometry); None when it cannot be worked out."""
    try:
        ratio = widget.devicePixelRatioF() or 1.0
        height = widget.height()

        def pixel(p):
            x, y = view.getPointOnViewport(App.Vector(p))
            return x / ratio, height - y / ratio

        anchor = App.Vector(anchor)
        ax, ay = pixel(anchor)
        radius_px = 0.0
        if radius > 0:
            look = App.Vector(view.getViewDirection())
            along = App.Vector(tip) - App.Vector(tail)
            side = look.cross(along) if along.Length > 1e-9 else App.Vector()
            if side.Length < 1e-9:
                side = look.cross(App.Vector(1, 0, 0))
                if side.Length < 1e-9:
                    side = look.cross(App.Vector(0, 1, 0))
            side.normalize()
            edge = pixel(anchor + side * radius)
            radius_px = ((edge[0] - ax) ** 2 + (edge[1] - ay) ** 2) ** 0.5
        return pixel(App.Vector(tail)), pixel(App.Vector(tip)), radius_px
    except Exception:
        return None


class BoxCarrier:
    """What a drag handle needs to carry a value box (Fusion shows the value next to every
    handle you can drag): where its grabbable part is, and a hook its poll calls so the box
    follows the handle, a turned view and the dialog's value. A handle class adds this to
    its bases and implements box_geometry() (and box_active() when it knows when it is
    dragged or hovered); its poll calls follow_box() and its remove() drop_box(). The
    dialog owns the box (taskui.ValueBoxes) and attaches it with attach_box()."""

    value_box = None  # the ArrowValueBox that follows this handle, or None
    box_owner = None  # the dialog's ValueBoxes (told which handle is in use)
    box_key = None  # this handle's key in it
    lowest = None  # the smallest value a drag gives: a number, or a function giving it now

    def stopped(self, value, last):
        """The dragged `value`, or `lowest` when the mouse went past it (`last` is the value
        the drag gave before). A size (a radius, a wall, a height) has no other side: pulled
        back through zero its arrow waits at the smallest one until the mouse comes back. It
        used to count up again on the far side. A press that moves nothing changes nothing."""
        if abs(value - last) <= 1e-9:
            return value  # (its dialog is not asked: the arrow looks on for a moment after that has closed)
        low = self.lowest() if callable(self.lowest) else self.lowest
        return value if low is None or value >= low else low

    def box_geometry(self):
        """(anchor, tail, tip, radius): the 3D point the box belongs to (the handle's
        middle), the two ends of the handle's grabbable part (3D) and its half-width (mm).
        Override."""
        raise NotImplementedError

    def box_active(self):
        """True while this handle is dragged (or hovered, when the handle knows)."""
        return False

    def box_avoid(self):
        """More grabbable parts the box must not cover, [(anchor, tail, tip, radius)] in
        3D: a handle made of several (Move's triad: the arrows and turn handles that are
        not the one in use). Override."""
        return ()

    def attach_box(self, box, owner=None, key=None):
        self.value_box = box
        self.box_owner = owner
        self.box_key = key
        self.follow_box()

    HOVER_EVERY = 4  # polls: the mouse over the handle is looked for every 120 ms

    def follow_box(self):
        """Keep the box next to the handle and showing the dialog's value: run on every
        poll (it follows a drag and a turned or zoomed view). A handle in use (dragged, or
        the mouse over it) becomes the one a number typed over the view goes to."""
        # Alive: a press on this handle starts its drag, never a selection box, whether
        # or not the dialog gave it a value box (selection_ui._handle_under).
        self._polled_at = time.monotonic()
        try:
            _LIVE_HANDLES.add(self)
        except TypeError:
            pass
        box = self.value_box
        if box is None:
            return
        if not _alive(box):
            self.value_box = None
            return
        try:
            box.refresh()
            anchor, tail, tip, radius = self.box_geometry()
            owner = self.box_owner
            avoid = list(owner.other_handles(box)) if owner is not None else []
            parent = box.parentWidget()
            for part in self.box_avoid():
                pixels = geometry_pixels(self.view, parent, *part) if parent else None
                if pixels is not None:
                    avoid.append(pixels)
            rects = owner.other_boxes(box) if owner is not None else ()
            box.place_segment(self.view, anchor, tail, tip, radius, avoid=avoid, avoid_rects=rects)
            if owner is None:
                return
            self._box_polls = getattr(self, "_box_polls", 0) + 1
            hovered = self._box_polls % self.HOVER_EVERY == 0 and box.handle_hovered()
            if self.box_active() or hovered:
                owner.used(self.box_key)
        except RuntimeError:
            self.value_box = None  # the box went with its dialog
        except Exception as exc:
            warn("value box: %s" % exc)

    def drop_box(self):
        """The handle goes (rebuilt or removed): the box stays with the dialog, hidden until
        the next handle shows it again. Never hidden while the user types in it (hiding
        would take the keyboard away mid-value)."""
        _LIVE_HANDLES.discard(self)
        self._polled_at = 0.0
        box, self.value_box = self.value_box, None
        self.box_owner = None
        if box is not None and _alive(box):
            try:
                if not box.hasFocus():
                    box.hide()
            except RuntimeError:
                pass


class ValueBoxes:
    """The value boxes of one dialog, one per handle (by key: "distance", "taper",
    "radius"...). Made once and kept by the dialog: the handles are rebuilt often, and what
    is being typed must survive that. Remembers which handle was used last (dragged, or
    the mouse over it): a number typed over the 3D view goes into its box, else into the
    `default` key's box, else into the first box shown. discard() when the dialog closes."""

    def __init__(self, panel, default=None):
        self.panel = panel
        self.default = default
        self.boxes = {}
        self.last = None

    def box(self, key, text, commit, other_side=False, past_tip=False):
        """The box for `key` (made on the first call): text() gives what it shows (the
        dialog field's text), commit(text) takes what was typed in it."""
        box = self.boxes.get(key)
        if box is not None and _alive(box):
            return box
        try:
            box = ArrowValueBox(
                text, commit, cancel=self._cancel, other_side=other_side, past_tip=past_tip
            )
            box.textEdited.connect(self._edited)
        except Exception as exc:
            warn("value box unavailable: %s" % exc)
            return None
        self.boxes[key] = box
        return box

    def _edited(self, *_):
        """Typing began in a box: the dialog's value_box_edited() (a greyed OK comes back:
        OK takes what is typed, fillet_ui)."""
        try:
            told = getattr(self.panel, "value_box_edited", None)
            if told is not None:
                told()
        except Exception as exc:
            warn("value box: %s" % exc)

    def attach(self, handle, key, text, commit, **where):
        """Give `handle` (a BoxCarrier) its box."""
        box = self.box(key, text, commit, **where)
        if box is not None and handle is not None:
            try:
                handle.attach_box(box, owner=self, key=key)
            except Exception as exc:
                warn("value box: %s" % exc)
        return box

    def _cancel(self):
        """Esc in a box cancels the command (as Esc does anywhere)."""
        panel = self.panel
        escape = getattr(panel, "escape", None)
        if escape is not None and hasattr(escape, "press"):
            escape.press()
            return
        QtCore.QTimer.singleShot(0, lambda: _reject(panel))

    def used(self, key):
        self.last = key

    def other_handles(self, box):
        """The handles of the other boxes shown, [(tail, tip, radius)] in view pixels (as
        last placed): a box must not cover them either."""
        found = []
        for other in self.boxes.values():
            if other is box or not _alive(other):
                continue
            try:
                if other.isVisible() and other.handle_pixels is not None:
                    found.append(other.handle_pixels)
            except RuntimeError:
                pass
        return found

    def other_boxes(self, box):
        """The other boxes shown, [(left, top, width, height)] in view pixels: a box never
        lands on one of them (two arrows on one spot, at 0)."""
        found = []
        for other in self.boxes.values():
            if other is box or not _alive(other):
                continue
            try:
                if other.isVisible() and other.handle_pixels is not None:
                    found.append((other.x(), other.y(), other.width(), other.height()))
            except RuntimeError:
                pass
        return found

    def current(self):
        """The box a number typed over the 3D view goes to, or None when none is shown."""
        for key in (self.last, self.default):
            box = self.boxes.get(key) if key else None
            if box is not None and _alive(box) and box.isVisible():
                return box
        for box in self.boxes.values():
            if _alive(box) and box.isVisible():
                return box
        return None

    def shown(self):
        """{key: box} of the boxes on the screen now."""
        return {k: b for k, b in self.boxes.items() if _alive(b) and b.isVisible()}

    def take_typed(self):
        """What was typed in a box and not taken yet (OK clicked, or Enter pressed over the
        view, while typing there) is taken now, as its Enter would: OK makes what the box
        shows. True when something was taken."""
        taken = False
        for box in list(self.boxes.values()):
            try:
                if _alive(box) and box.edited:
                    box._take()
                    taken = True
            except Exception as exc:
                warn("value box: %s" % exc)
        return taken

    def discard(self):
        boxes, self.boxes = list(self.boxes.values()), {}
        self.last = None
        for box in boxes:
            try:
                box.discard()
            except Exception:
                pass


def _reject(panel):
    try:
        if panel is not None and not getattr(panel, "_closed", True):
            panel.reject()
    except Exception as exc:
        warn("Esc: %s" % exc)


def _value_keys():
    """The keys that are part of a value: digits, the decimal point (or comma) and minus
    (sketch_mode.VALUE_KEYS, the sketch's own list of them)."""
    try:
        from . import sketch_mode

        return sketch_mode.VALUE_KEYS
    except Exception:
        return {getattr(QtCore.Qt, "Key_%d" % d) for d in range(10)} | {
            QtCore.Qt.Key_Period,
            QtCore.Qt.Key_Comma,
            QtCore.Qt.Key_Minus,
        }


def is_value_key(event):
    """A digit (or . , -) typed without Ctrl / Alt / Meta."""
    try:
        mods = event.modifiers() & ~(QtCore.Qt.KeypadModifier | QtCore.Qt.ShiftModifier)
        typed = event.key() in _value_keys() or typed_number.begins_value(event.text(), ".,-")
        return typed and mods == QtCore.Qt.NoModifier
    except Exception:
        return False


def starts_name(event):
    """True for a letter that begins the name of one of the design's own parameters (upper and
    lower case as in the name), typed without Ctrl / Alt / Meta."""
    try:
        text = event.text()
        if len(text) != 1 or not (text.isalpha() or text == "_"):
            return False
        if event.modifiers() & ~QtCore.Qt.ShiftModifier:
            return False
        from . import parameters

        doc = App.ActiveDocument
        return doc is not None and any(n.startswith(text) for n in parameters.own_names(doc))
    except Exception:
        return False


def sketch_open():
    """True while a sketch is being edited (its own keys then rule)."""
    try:
        from . import sketch_mode

        if sketch_mode.current() is not None:
            return True
    except Exception:
        pass
    try:
        edit = Gui.ActiveDocument.getInEdit() if Gui.ActiveDocument is not None else None
        obj = edit.Object if edit is not None else None
        return obj is not None and obj.TypeId == "Sketcher::SketchObject"
    except Exception:
        return False


def _out_of_sight():
    from . import behind

    return behind.out_of_sight()


def _has_keys(widget):
    """The keyboard is on this widget, or would be if its window were the active one."""
    return widget.hasFocus() or widget.window().focusWidget() == widget


def _typing_somewhere():
    """True when a text field (a dialog field, a value box) has the keyboard: the keys are
    its, never ours."""
    focus = QtWidgets.QApplication.focusWidget()
    return isinstance(focus, (QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox))


class TypeOverView:
    """Fusion: with a command open, a number typed while the mouse is over the 3D view goes
    into the value box next to the handle, and Enter finishes. FreeCAD took those digits
    as its view keys (0 isometric, 1 front, 2 top ...): the view jumped and the number was
    lost. A digit, a minus sign or a decimal point typed on the 3D view now goes into the
    dialog's current value box (`panel.typing_box()`: the box of the handle last dragged
    or hovered, else the main one), which takes the keyboard with its text selected, so the
    person types straight on; Enter there is OK, as always in the box. The first letter of a
    parameter's name goes there too (Fusion's box has the keyboard: "Height" over the view
    opened Hole with its H and extruded nothing). A dialog without a
    box (or none shown yet) names a field instead (`panel.typing_field()`: by default the
    main value's). With neither, the number does nothing: no view key either. An event
    filter on the 3D view's widgets (where the keys arrive), active only while the dialog is open; it never acts inside an open sketch,
    while a field or box has the keyboard, or on one of Fission 180's own key shortcuts.
    The window itself is watched too, for the keys nothing in it took.
    remove() when the dialog closes (taskui.Panel does both)."""

    BURST = 1.5  # seconds: keys this close follow each other into the same field
    VIEWER = "Gui::View3DInventorViewer"

    def __init__(self, panel):
        self.panel = panel
        self.last = (None, 0.0)
        self.on_their_way = 0  # keys _filter took that _type has not put in the field yet
        self.targets = []
        self.window = None
        self.filter = _GuardFilter(self)  # a class made once (E8-01, see _MoveFilter)
        try:
            gl = view_widget()
            if gl is not None:
                self.targets.append(gl)
                parent = gl.parentWidget()
                if parent is not None and parent.metaObject().className() == self.VIEWER:
                    self.targets.append(parent)  # a real keyboard sends the keys here
            # ...or, after a dialog was closed, to the Tasks panel (nothing gives the 3D view
            # the keyboard back until it is clicked): a key nobody there wants comes up to
            # the window, where FreeCAD's view key took it
            if gl is not None:
                self.window = Gui.getMainWindow()
                self.targets.append(self.window)
            for widget in self.targets:
                widget.installEventFilter(self.filter)
        except Exception as exc:
            warn("typing over the view: %s" % exc)

    def _filter(self, obj, event):
        try:
            kind = event.type()
            if kind == QtCore.QEvent.MouseMove:
                # a drag goes on (a handle, an orbit): a rebuild that waits for the mouse to
                # rest keeps waiting (Panel._tick), also while the value does not change (a
                # snapped angle)
                try:
                    if event.buttons() != QtCore.Qt.NoButton and self.panel is not None:
                        self.panel._last_motion = time.perf_counter()
                except Exception:
                    pass
                return False
            if kind not in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress):
                return False
            panel = self.panel
            if panel is None or getattr(panel, "_closed", True):
                return False
            if not isinstance(event, QtGui.QKeyEvent):
                return False
            if _out_of_sight():  # (a "7" typed on Home went into the dialog of the design behind)
                return False
            if self.on_their_way:
                return self._follow(event)
            text = event.text()
            name = not is_value_key(event)
            if name and not starts_name(event):
                return False
            if not text or _typing_somewhere() or sketch_open():
                return False
            if not name and _shortcut_key(text):
                return False
            target = panel.typing_box() if hasattr(panel, "typing_box") else None
            if target is None and hasattr(panel, "typing_field"):
                target = panel.typing_field()
            if name and target is None:
                return False  # nothing to type a name into: the letter stays a shortcut
            event.accept()  # ShortcutOverride accepted: FreeCAD's view key does not fire
            if kind == QtCore.QEvent.ShortcutOverride and obj is self.window:
                # the keyboard is on something that takes no number (the Tasks panel, a
                # drop-down, the browser, whose list would search for it): the view gets it,
                # and with it the key press that follows
                self.targets[0].setFocus(QtCore.Qt.OtherFocusReason)
                return True
            # (without a field for it too: a "3" typed before anything was picked turned the
            # view to FreeCAD's right view, and the sketch was gone from the screen)
            if target is not None and kind == QtCore.QEvent.KeyPress and not event.isAutoRepeat():
                now = time.time()
                fresh = self.last[0] is not target or now - self.last[1] > self.BURST
                self.last = (target, now)
                self._send(target, event.key(), text, fresh)
            return True
        except Exception as exc:
            warn("typing over the view: %s" % exc)
            return False

    def _follow(self, event):
        """A key typed right behind a digit that has not reached its field yet (the program was
        busy, or a quick hand): it goes the same way, after it. The Enter of "10 Enter" was
        taken first and refused an empty 0, the m of "10mm" opened Move (2026-12-21)."""
        if event.modifiers() & (
            QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier | QtCore.Qt.MetaModifier
        ):
            return False
        event.accept()
        if event.type() == QtCore.QEvent.KeyPress and not event.isAutoRepeat():
            self.last = (self.last[0], time.time())
            self._send(self.last[0], event.key(), event.text(), False)
        return True

    def _send(self, target, key, text, fresh):
        self.on_their_way += 1

        def go():
            self.on_their_way -= 1
            self._type(target, key, text, fresh)

        QtCore.QTimer.singleShot(0, go)

    def _type(self, target, key, text, fresh):
        try:
            if self.panel is None or getattr(self.panel, "_closed", True):
                return
            if isinstance(target, ArrowValueBox):
                edit = target if _alive(target) else None
                if edit is None or not edit.isVisible():
                    return
                if not edit.being_typed():
                    edit.setFocus(QtCore.Qt.OtherFocusReason)
                    if not edit.hasFocus():  # (that brought the design's tab to the front, whose view took it)
                        edit.setFocus(QtCore.Qt.OtherFocusReason)
                    edit.selectAll()  # the first key replaces the value, like Fusion's box
            else:
                edit = target.widget.findChild(QtWidgets.QLineEdit)
                if edit is None:
                    return
                going = getattr(target, "_typed", None) is not None and _has_keys(target.widget)
                if not going:
                    target.widget.setFocus()
                    if fresh:
                        edit.selectAll()
            # Sent as a key press, so the box reacts as to a person's typing.
            press = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, key, QtCore.Qt.NoModifier, text)
            QtWidgets.QApplication.sendEvent(edit, press)
            release = QtGui.QKeyEvent(QtCore.QEvent.KeyRelease, key, QtCore.Qt.NoModifier, text)
            QtWidgets.QApplication.sendEvent(edit, release)
        except Exception as exc:
            warn("typing a value: %s" % exc)

    def remove(self):
        for widget in self.targets:
            try:
                widget.removeEventFilter(self.filter)
            except Exception:
                pass
        self.targets = []
        self.panel = None
        self.filter.guard = None


class _GuardFilter(QtCore.QObject):
    """An event filter that hands each event to its guard's _filter(obj, event)
    (TypeOverView). Made once, with the guard as an attribute (E8-01, see _MoveFilter)."""

    def __init__(self, guard):
        super().__init__()
        self.guard = guard  # None once removed

    def eventFilter(self, obj, event):
        guard = self.guard
        if guard is None:
            return False
        return guard._filter(obj, event)


def _shortcut_key(text):
    """True when `text` is one of Fission 180's own key shortcuts (never stolen)."""
    try:
        from . import shortcuts

        return shortcuts.normalise(text) in shortcuts.bound_keys()
    except Exception:
        return False


class ArrowDragger(BoxCarrier):
    """A 1D drag handle at `origin` pointing along `direction` (both App.Vector).

    on_drag(distance) is called while dragging, on_release(distance) at the end.

    It looks like Fusion's distance arrow (handle_look): a small blue arrow standing at
    origin + direction * distance, pointing the way the distance goes (back along the line
    for a minus), the same size on the screen whatever the part or the zoom, lighter under
    the mouse and while dragged, with a thin light line back to `origin`. `size` is no
    longer used (it was the arrow's size in mm): kept so the dialogs need not change.

    The arrow is watched with a Qt timer instead of Coin dragger callbacks: Coin
    calls those in the middle of its mouse handling, where rebuilding the part
    (or swapping Extrude for Cut) changes the scene under its feet, and pivy runs
    them without taking Python's lock. Both crashed FreeCAD on a drag."""

    POLL_MS = 30

    def __init__(
        self,
        origin,
        direction,
        distance=0.0,
        size=8.0,
        on_drag=None,
        on_release=None,
        value_box=None,
        keep_pointing=False,
        lowest=None,
    ):
        from pivy import coin

        from . import handle_look

        self.coin = coin
        # True: the arrow always points along `direction` (a fillet's diagonal arrow stands
        # on the round, inside where the edge was, and points out of the material)
        self.keep_pointing = keep_pointing
        self.lowest = lowest  # (BoxCarrier.stopped)
        self.view = Gui.ActiveDocument.ActiveView
        # the design the view shows: once it is closed the view is gone (or about to be), and
        # asking it anything (its camera) crashed FreeCAD (sim_qa_results_close: Point Probes'
        # grips polled the closed design's view until it was deleted)
        self._doc_name = Gui.ActiveDocument.Document.Name
        self.origin = App.Vector(origin)
        self.direction = App.Vector(direction)
        if self.direction.Length > 1e-12:
            self.direction.normalize()
        place = coin.SoTransform()
        place.translation.setValue(origin.x, origin.y, origin.z)
        # SoTranslate1Dragger moves along its local X axis; turn X onto `direction`.
        rot = App.Rotation(App.Vector(1, 0, 0), direction)
        place.rotation.setValue(*rot.Q)
        # over the part and grabbable through it (taskui.on_top_root, in the 3D-annotation
        # pass so the arrow is shaded right); `place` stays child 0
        self.root = handle_look.top_root(coin, place, pickable=True)
        self.guide = handle_look.Line(coin)  # the thin line from the profile to the arrow
        guide = coin.SoSeparator()
        unpickable = coin.SoPickStyle()
        unpickable.style = coin.SoPickStyle.UNPICKABLE
        guide.addChild(unpickable)
        guide.addChild(self.guide.node)
        self.root.addChild(guide)
        self.dragger = coin.SoTranslate1Dragger()
        self.dragger.translation.setValue(float(distance), 0, 0)  # mm along local X
        # The arrow points along local +X (the shapes are built along +Y), turned round
        # for a minus distance; it is drawn in pixels (handle_look.PixelScale).
        self.flip = coin.SoRotationXYZ()
        self.flip.axis.setValue(coin.SoRotationXYZ.Z)
        self.scales = []  # the drawn arrows' (SoShapeScale: right on every frame)
        self.grabs = []  # what Coin picks: kept right by the poll (handle_look.PixelScale)
        self.paints = []
        here = self.origin + self.direction * float(distance)
        for part, hot in (("translator", False), ("translatorActive", True)):
            arrow, paint = handle_look.arrow_shape(coin)
            paint.set(hot)
            scale = handle_look.PixelScale(
                coin, handle_look.unpickable(coin, arrow), self.view, here
            )
            grab = handle_look.PixelScale(
                coin, handle_look.grab_shape(coin), self.view, here, plain=True
            )
            sep = coin.SoSeparator()
            sep.addChild(self.flip)
            turn = coin.SoRotationXYZ()  # +Y (the shapes' axis) onto +X
            turn.axis.setValue(coin.SoRotationXYZ.Z)
            turn.angle.setValue(-math.pi / 2.0)
            sep.addChild(turn)
            sep.addChild(scale.node)
            sep.addChild(grab.node)
            self.dragger.setPart(part, sep)
            self.scales.append(scale)
            self.grabs.append(grab)
            self.paints.append(paint)
        self.dragger.setPart("feedback", coin.SoSeparator())
        self.dragger.setPart("feedbackActive", coin.SoSeparator())
        self.root.addChild(self.dragger)
        self.on_drag = on_drag
        self.on_release = on_release
        self._last = self.distance()
        self._was_active = False
        self._hover = False
        self._drawn = None
        self._draw()
        self.view.getSceneGraph().addChild(self.root)
        self._timer = QtCore.QTimer()
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._timer.start()
        self._move_poll = poll_on_move(self._poll)  # dragged: polled on every mouse move
        if value_box is not None:
            self.attach_box(value_box)  # an ArrowValueBox that follows the arrow

    def distance(self):
        return float(self.dragger.translation.getValue()[0])

    def set_distance(self, distance):
        self.dragger.translation.setValue(float(distance), 0, 0)
        self._last = self.distance()
        self._draw()
        try:
            self._follow_zoom()
        except Exception as exc:
            warn("drag: %s" % exc)

    def anchor(self):
        """Where the arrow stands: origin + direction * distance (where the extrusion
        ends); the arrow points on from there."""
        return self.origin + self.direction * self.distance()

    @property
    def size(self):
        """The arrow's length (mm) at its place in the view now (handle_look_core.ARROW_PX
        on the screen)."""
        from . import handle_look

        return handle_look.mm(self.view, self.anchor(), handle_look.core.ARROW_PX)

    def pointing(self):
        """The way the arrow points: `direction`, turned round for a minus distance."""
        if self.keep_pointing:
            return App.Vector(self.direction)
        return self.direction * (-1.0 if self.distance() < 0 else 1.0)

    def tip(self):
        return self.anchor() + self.pointing() * self.size

    def head_point(self):
        """A point on the arrow's head (where a person grabs it)."""
        from . import handle_look_core

        return self.anchor() + self.pointing() * (handle_look_core.HEAD_AIM * self.size)

    def box_geometry(self):
        """The arrow from where it stands to its tip, as wide as its head."""
        from . import handle_look

        foot = self.anchor()
        tip = self.tip()
        width = handle_look.mm(self.view, foot, handle_look.core.half_width_px("arrow"))
        return (foot + tip) * 0.5, foot, tip, width

    def box_active(self):
        try:
            return bool(self.dragger.isActive.getValue())
        except Exception:
            return False

    def _show_value(self):
        self.follow_box()

    def _draw(self):
        """Point the arrow the way the distance goes and run the guide line to it."""
        distance = self.distance()
        if self._drawn is not None and abs(distance - self._drawn) < 1e-12:
            return
        self._drawn = distance
        self.flip.angle.setValue(math.pi if distance < 0 and not self.keep_pointing else 0.0)
        self.guide.set_points([(0.0, 0.0, 0.0), (distance, 0.0, 0.0)])

    def _view_gone(self):
        """The design of this arrow's view is closed: stop for good, touching nothing of the
        view (a closed design's view is deleted a moment later)."""
        if self._doc_name in App.listDocuments():
            return False
        try:
            self._timer.stop()
        except Exception:
            pass
        drop_poll_on_move(self)
        _LIVE_HANDLES.discard(self)
        return True

    def _poll(self):
        if self._view_gone():
            return
        try:
            from . import handle_look

            # a release FreeCAD never passed on ends the drag here (drag_guard)
            active = drag_guard.guard_coin_dragger(self.dragger, self.root, self.view)
            # Incremental Move (navigation bar): the value goes in steps of the increment
            value = increments.linear(self.distance())
            held = self.stopped(value, self._last)
            if held != value:
                value = held  # (Coin moved the arrow past it: put back before it is drawn)
                self.dragger.translation.setValue(value, 0, 0)
            if abs(value - self._last) > 1e-9:
                self._last = value
                if self.on_drag:
                    self.on_drag(value)
            if self._was_active and not active:
                if self.on_release:
                    self.on_release(value)
                handle_released()
            self._was_active = active
            self._draw()
            # lighter under the mouse (the dragged arrow is the dragger's own lit part); while
            # the VR laser is on this view its last event is the mouse (pointer.recent), seen
            # with its own camera
            with pointer.as_seen(pointer.recent(self.view)):
                hover = not active and handle_look.hovered(self.view, self.anchor(), self.tip())
            if hover != self._hover:
                self._hover = hover
                self.paints[0].set(hover)
            self._follow_zoom()
            self._show_value()
        except Exception as exc:
            warn("drag: %s" % exc)

    def _follow_zoom(self):
        """Keep the picked shape (and a drawing without SoShapeScale) at the view's scale:
        while the VR laser is on this view, at its pointer camera's scale (the laser grabs
        the arrow at the size the pointer picks with, whatever the desktop's zoom)."""
        anchor = self.anchor()
        with pointer.as_seen(pointer.recent(self.view)):
            for scale in self.scales + self.grabs:
                scale.update(self.view, anchor)

    def remove(self):
        if self._view_gone():
            self.drop_box()
            return
        try:
            self._timer.stop()
        except Exception:
            pass
        drop_poll_on_move(self)
        drag_guard.before_remove(self.dragger, self.root, self.view)
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass
        self.drop_box()


# -- names on buttons, and dialogs that stay as wide as the panel ---------------------------
# (book parity report: a component "Housing & Inlet Tube" showed as "Housing  Inlet Tube" on
# the dialogs' buttons, and Rigid Group's button with seven names made its dialog 2,300 px
# wide: OK and Cancel were off the screen.)
NAMES_WIDTH = 250  # px: the widest the text of a button showing picked names gets
PANEL_WIDTH = 560  # px: the widest a command dialog's own content may ask for
_NAMES = "fission180_names"


def _fitted(text, width, measure, separator=", "):
    """fit_names, also of a text's translation (what to pick is no name)."""
    if isinstance(text, Text):
        short = [fit_names(one, width, measure, separator) for one in (english(text), on_screen(text))]
        return pair(english(short[0]), on_screen(short[1]))
    return fit_names(text, width, measure, separator)


def set_names(button, text, width=None):
    """Show `text` (a name, or names joined by ", ") on a button, a check box or an action:
    "&" stays, and a text wider than `width` (NAMES_WIDTH) is shortened with the full list
    as the tool tip. names_of(button) gives the full text back."""
    text = str(text)
    if isinstance(button, NamesButton) and width is None:
        button.set_names(text)
        return
    width = NAMES_WIDTH if width is None else width
    try:
        measure = button.fontMetrics().horizontalAdvance
        short = _fitted(text, width, measure)
    except Exception:
        short = text
    try:
        was = button.property(_NAMES)
        button.setProperty(_NAMES, text)
        if on_screen(short) != on_screen(text):
            button.setToolTip(text.replace(", ", "\n"))
        elif was is not None and button.toolTip() == str(was).replace(", ", "\n"):
            button.setToolTip("")  # (the tool tip of an earlier, longer list)
    except Exception:
        pass
    button.setText(shown_name(short))


class NamesButton(QtWidgets.QPushButton):
    """A dialog's selection button: it shows the names picked, as many as its width has
    room for ("Arm, Base + 5 more"), "&" kept, and never asks its dialog for more room than
    the panel has (it takes what the row leaves and shortens its text to that)."""

    PADDING = 34  # px round the text inside the button

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.prompt = str(text)  # what it says while nothing is picked
        self.set_names(text)

    def set_names(self, text):
        self._full = str(text)
        self.setProperty(_NAMES, self._full)
        self._refit()
        self.updateGeometry()

    def names(self):
        return self._full

    def _room(self):
        return max(40, self.width() - self.PADDING) if self.isVisible() else NAMES_WIDTH

    def _refit(self):
        measure = self.fontMetrics().horizontalAdvance
        # (what to pick is a sentence, not a list: "Click a corner, an edge or a face" became
        # "Click a corner + 1 more")
        separator = "\0" if self._full == self.prompt else ", "
        short = _fitted(self._full, min(self._room(), NAMES_WIDTH), measure, separator)
        shown = shown_name(short)
        if isinstance(shown, Text) or shown != QtWidgets.QPushButton.text(self):
            QtWidgets.QPushButton.setText(self, shown)
        cut = on_screen(short) != on_screen(self._full)
        self.setToolTip(self._full.replace(", ", "\n") if cut else "")

    def sizeHint(self):
        hint = super().sizeHint()
        measure = self.fontMetrics().horizontalAdvance
        hint.setWidth(min(measure(on_screen(self._full)), NAMES_WIDTH) + self.PADDING)
        return hint

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setWidth(70)
        return hint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        try:
            self._refit()
        except Exception:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        try:
            self._refit()
        except Exception:
            pass


def names_of(button):
    """The full text a button shows (set_names), or its own text without Qt's "&&"."""
    try:
        kept = button.property(_NAMES)
        if kept is not None:
            return str(kept)
    except Exception:
        pass
    return str(button.text()).replace("&&", "&")


class _WidthGuard(QtCore.QObject):
    """Keeps a command dialog's content from asking for more than PANEL_WIDTH: FreeCAD's
    panel grows with what is in it, and a long text on one button (seven picked names) pushed
    OK and Cancel off the screen. Texts of buttons too wide are shortened (set_names), labels
    too wide wrap; nothing else changes."""

    def __init__(self, form):
        super().__init__(form)
        self._form = form
        self._busy = False
        form.installEventFilter(self)

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.LayoutRequest and not self._busy:
                self._busy = True
                try:
                    self.narrow()
                finally:
                    self._busy = False
        except Exception:
            pass
        return False

    def limit(self):
        try:
            window = Gui.getMainWindow().width()
        except Exception:
            window = 1280
        return int(max(300, min(PANEL_WIDTH, window * 0.4)))

    def keep_ampersands(self):
        """A name with "&" on any button or box of the dialog is drawn whole. Fission 180's
        dialogs have no keyboard letters ("&Open"), so a single "&" in a button's text is
        part of a name: Qt would drop it (and underline the next letter)."""
        for child in self._form.findChildren(QtWidgets.QAbstractButton):
            if isinstance(child, NamesButton):
                continue
            try:
                text = child.text()
                if "&" in text and "&" in text.replace("&&", ""):
                    child.setText(shown_name(text.replace("&&", "&")))
            except Exception:
                continue

    def narrow(self):
        self.keep_ampersands()
        form = self._form
        limit = self.limit()
        if form.minimumSizeHint().width() <= limit:
            return
        for child in form.findChildren(QtWidgets.QWidget):
            try:
                if child.sizeHint().width() <= limit * 0.6:
                    continue
                if isinstance(child, NamesButton):
                    continue  # (it fits itself to the room it gets)
                if isinstance(child, (QtWidgets.QPushButton, QtWidgets.QCheckBox)):
                    set_names(child, names_of(child), int(limit * 0.5))
                elif isinstance(child, QtWidgets.QLabel) and not child.wordWrap():
                    child.setWordWrap(True)
                elif isinstance(child, QtWidgets.QComboBox):
                    wide_lists.narrow(child)
            except Exception:
                continue


def _claim_new_steps(doc):
    """Fusion lists a feature in the timeline of the component that was active when it was
    made, also when it changes a body of another component: the open dialog's new steps
    in such a body remember that component (components.claim_steps)."""
    try:
        dialog = _OPEN.get("dialog")
        if dialog is None or getattr(dialog, "doc", None) is not doc:
            return
        since = getattr(dialog, "_last_id_at_open", None)
        if since is None:
            return
        from . import components

        components.claim_steps(doc, since, getattr(dialog, "_active_at_open", None))
    except Exception as exc:
        warn("timeline owner of the new step: %s" % exc)


def _end_transaction(doc, abort=False):
    """Close a dialog's undo step. doc.commitTransaction()/abortTransaction() only close a
    step that holds changes: a dialog OK'd or cancelled without a change left its step name
    pending, and the next change anywhere opened a step under that name and threw away the
    Redo list. The pending name is closed too (same as preview.end_transaction), and a
    design without history bakes the change first (preview._bakes)."""
    from . import edit_rollback, preview, still_saved

    if not abort:
        still_saved.kept(doc)
        preview._parameters_ended(doc, ok=True)  # an unused one it made goes, in this step
        edit_rollback.restore(doc)  # the marker back after an edit, in this undo step
        preview.catch_up(doc)  # the steps after the marker waited: rebuilt in this undo step
        if edit_rollback.give_up(doc):
            return
        if preview._bakes(doc):
            return
    if abort:
        preview.take_back(doc)
    else:
        _claim_new_steps(doc)  # in this undo step
        doc.commitTransaction()
    try:
        App.closeActiveTransaction(abort)
    except Exception:
        pass


_OPEN_STEP = {"doc": None}


@contextlib.contextmanager
def in_open_step(doc):
    """A dialog opened in this block works in the undo step that is open on `doc` (what was
    prepared for it goes with its Cancel): Edit Feature of a design without history."""
    _OPEN_STEP["doc"] = doc.Name
    try:
        yield
    finally:
        _OPEN_STEP["doc"] = None


class Panel:
    """Base for Fission 180 task dialogs. Subclasses fill self.layout and implement apply()."""

    title = "Fission 180"
    icon = None
    # The preview follows a drag at most every PREVIEW_MS; a part that takes long to
    # rebuild gets more time in between (up to PREVIEW_MAX_MS), so the arrow stays smooth.
    PREVIEW_MS = 60
    PREVIEW_MAX_MS = 400
    STREAM_GAP = 0.15  # changes closer than this (seconds) are one stream (a drag)
    # A rebuild that waits for the changes to rest (schedule(settle=True), or a dialog whose
    # last rebuild took longer than SLOW_DRAG seconds) runs once no change came for PAUSE_MS:
    # the mouse paused or was let go. Never between two mouse moves (see schedule()).
    PAUSE_MS = 200
    SLOW_DRAG = 0.25
    REST_FIRST = False  # every rebuild waits for the rest (a dialog with its own live picture)
    # While the mouse button stays down, a short stop to look is not a rest: the rebuild
    # waits HELD_REST times its last cost (between HELD_REST_MIN_MS and HELD_REST_MAX_MS), so
    # a hesitation on a heavy part does not start a rebuild that then freezes the next mouse
    # moves (review finding DRAFT-2-F3); letting go rebuilds at once (handle_released).
    # (A stop longer than HELD_REST_MAX_MS is a look: rebuilt even with the button down.)
    HELD_REST = 1.5
    HELD_REST_MIN_MS = 100
    HELD_REST_MAX_MS = 450
    # A rebuild cheaper than this tells nothing of the cost (Press Pull or Extrude at 0
    # builds next to nothing)
    TRIVIAL_COST = 0.03
    # On a part with HEAVY_FACES faces or more, a drag waits for the rest until a rebuild
    # made while a handle was held has shown it quick: the rebuild when the dialog opened
    # (a value of 0) says nothing of one during the drag (review finding DRAFT-2-F2: the
    # first move of a drag froze the handle for 0.5-1.3 s)
    HEAVY_FACES = 120
    # The dialogs' texts write lengths as "<number> mm": their labels show them in the design's
    # units (design_units.follow_in_labels). Not where the text has units of its own (a drawing's
    # sheet, MANUFACTURE).
    DESIGN_UNIT_TEXTS = True
    # (field, words, time) of a typed value that was none (value_refused), until the field
    # takes a value again
    _refusal = None
    REFUSED_WITH_OK = 2.0  # seconds: OK clicked, or Enter pressed, right after the typo

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        accept = cls.__dict__.get("accept")
        if accept is not None:
            cls.accept = _with_refused_values(accept)

    def _say_first(self):
        """In a design with nothing in it: what to make first, in the message line, beside the
        dialog's own words (once it has said them)."""
        try:
            from . import commands

            words = commands.first_words()
            if not words:
                return

            def say():
                try:
                    if self._closed or words in self.message.text():
                        return
                    self.message.setText((self.message.text() + " " + words).strip())
                except RuntimeError:
                    pass  # (closed at once)

            QtCore.QTimer.singleShot(0, say)
        except Exception as exc:
            warn("what to make first: %s" % exc)

    def _message_in_sight(self):
        """OK was refused: the line that says why is the dialog's last one, and on a small window
        (1366 x 768) it was below the edge, so a click on OK seemed to do nothing."""

        def scroll():
            try:
                if self._closed or not self.message.isVisible() or not self.message.text():
                    return
                area = self.message.parentWidget()
                while area is not None and not isinstance(area, QtWidgets.QScrollArea):
                    area = area.parentWidget()
                if area is not None:
                    area.ensureWidgetVisible(self.message, 0, 12)
            except RuntimeError:
                pass  # (closed meanwhile)
            except Exception as exc:
                warn("showing why OK was refused: %s" % exc)

        QtCore.QTimer.singleShot(0, scroll)  # (once a longer text has its place)

    def _refused_ok(self):
        """True (and the dialog says why) when this OK or Enter ends the typing of something
        that is no value: the step would be made with the number from before. The next OK
        takes the number the box shows. Never when another command ends the dialog: its work
        is kept with that number."""
        try:
            refusal = self._refusal
            if refusal is None or getattr(self, "_ending_for_another", False):
                return False
            field, words, when = refusal
            if time.monotonic() - when > self.REFUSED_WITH_OK:
                return False
            self._refusal = (field, words, -math.inf)
            self.message.setText(words)
            from . import commands

            commands.tell(words.lstrip("⚠ "))
            return True
        except Exception as exc:
            warn("value box: %s" % exc)
            return False

    def __init__(self, doc, transaction):
        from . import ui_icon

        self.doc = doc
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(self.title)
        if self.icon:
            self.form.setWindowIcon(ui_icon(self.icon))
        self.layout = QtWidgets.QFormLayout(self.form)
        try:  # never wider than the panel: OK and Cancel stay on the screen
            self._width_guard = _WidthGuard(self.form)
        except Exception as exc:
            warn("dialog width: %s" % exc)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #ff8a80;")
        self._timer = QtCore.QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.PREVIEW_MS)
        self._timer.timeout.connect(self._tick)
        from . import still_saved

        still_saved.opens(doc)
        try:  # (installed at start-up; here too, before the dialog's own document watches)
            from . import undo_leftover

            undo_leftover.install()
        except Exception as exc:
            warn("undo step watch: %s" % exc)
        try:  # (before its undo step: Cancel with nothing done must not build the design again)
            from . import preview

            preview.dialog_opened(doc, in_step=doc.Name == _OPEN_STEP["doc"])
        except Exception as exc:
            warn("what the dialog changes: %s" % exc)
        if doc.Name != _OPEN_STEP["doc"]:  # (in_open_step: this dialog's step is open already)
            doc.openTransaction(transaction)
        try:  # nothing made by this dialog's boxes yet (parameters.read_in_dialog)
            from . import parameters

            parameters.dialog_started(doc)
        except Exception as exc:
            warn("parameters made in the dialog: %s" % exc)
        self._closed = False
        self._say_first()
        set_current(self)
        try:  # an edit rolls the marker to its step (in this undo step); the steps after
            # the marker wait while the dialog is open
            from . import edit_rollback, preview, stood_ui

            step = edit_rollback.requested(doc)
            edit_rollback.take(doc)
            preview.hold(doc)
            stood_ui.offer(self, step)
        except Exception as exc:
            warn("previews rebuild every step: %s" % exc)
        # Digits typed with the mouse over the 3D view go into the dialog's value box
        # (TypeOverView); removed with cleanup() / _close().
        try:
            self.typing = TypeOverView(self)
        except Exception as exc:
            warn("typing over the view: %s" % exc)
            self.typing = None

    def finish_layout(self):
        self.layout.addRow(self.message)
        # once the dialog is built: its own guards (most make them after this) come first
        QtCore.QTimer.singleShot(0, self._guard_keys)
        if self.DESIGN_UNIT_TEXTS:
            try:  # the dialog's messages say lengths in the design's units
                from . import design_units

                design_units.follow_in_labels(self.form, self.doc)
            except Exception as exc:
                warn("dialog texts in the design's units: %s" % exc)

    def _guard_keys(self):
        """Esc cancels, Enter is OK and Ctrl+Z cancels, wherever the keyboard focus is, also in
        a dialog that has no guards of its own (New Component, Move to Component, Create
        Drawing, Refold, the flat pattern's exports: with the focus in the 3D view neither Esc
        nor Enter did anything there)."""
        if self._closed:
            return
        self._keyboard_to_view()
        if getattr(self, "_escape_guard", None) is not None:
            return
        if callable(getattr(self, "escape", None)):
            return  # a drawing's dialog: its sheet hands it the keys (drawing_ui)
        try:
            from . import preview

            self._key_guards = [preview.EscapeCancels(self), preview.UndoCancels(self)]
            if getattr(self, "enter_key", None) is None:
                # (Fillet and Chamfer listen for Enter themselves: with both it was OK twice)
                self._key_guards.append(preview.EnterFinishes(self))
        except Exception as exc:
            warn("the dialog's keys: %s" % exc)

    def _keyboard_to_view(self):
        """A dialog opened from the timeline: the step's button there kept the keyboard, so
        Enter, and a number typed for the arrow, went nowhere until a click in the 3D view."""
        try:
            from . import timeline_ui

            if isinstance(QtWidgets.QApplication.focusWidget(), timeline_ui._ItemButton):
                view = view_widget()
                if view is not None and view.isVisible():
                    view.setFocus(QtCore.Qt.OtherFocusReason)
        except Exception as exc:
            warn("the dialog's keyboard: %s" % exc)

    def _drop_key_guards(self):
        guards, self._key_guards = getattr(self, "_key_guards", None) or [], None
        for guard in guards:
            try:
                guard.remove()
            except Exception as exc:
                warn("the dialog's keys: %s" % exc)

    # -- a number typed over the 3D view --------------------------------------------------
    def typing_box(self):
        """The value box a number typed over the 3D view goes to: the dialog's
        ValueBoxes' current one (self.value_boxes), or None."""
        boxes = getattr(self, "value_boxes", None)
        if isinstance(boxes, ValueBoxes):
            return boxes.current()
        return None

    def typing_field(self):
        """The dialog field such a number goes to when no box is shown (nothing picked yet, or
        its arrow is off the screen), or None: by default the field of the main value box,
        else the first of the dialog's own `fields`. A beginner types the size first and
        picks second (2026-12-21): the number must not be lost."""
        try:
            key = getattr(getattr(self, "value_boxes", None), "default", None)
            fields = getattr(self, "fields", None)
            fields = fields if isinstance(fields, dict) else {}
            key = (key or "").split("#")[0]  # (Shell's "inside#0")
            names = (key, key + "_field", "field") if key else ("distance", "angle")
            found = [getattr(self, name, None) for name in names] + [fields.get(key)]
            for field in found + list(fields.values()):
                widget = getattr(field, "widget", None)
                if (
                    isinstance(widget, QtWidgets.QWidget)
                    and widget.isVisible()
                    and widget.isEnabled()
                    and widget.findChild(QtWidgets.QLineEdit) is not None
                ):
                    return field
        except Exception as exc:
            warn("typing over the view: %s" % exc)
        return None

    def _remove_typing(self):
        typing, self.typing = getattr(self, "typing", None), None
        if typing is not None:
            try:
                typing.remove()
            except Exception:
                pass

    # -- live preview ---------------------------------------------------------
    # The handle never waits for the model (Luca, 2026-10-22: "the angle dragger doesn't even
    # update either: it waits behind for the model to update"). A rebuild runs on the main
    # thread and nothing else moves meanwhile, the dragged handle included. So:
    #   * a dialog whose rebuild is quick (most: an extrude, a move) rebuilds while the handle
    #     is dragged, at the pace below (the part grows while the button is still down);
    #   * a dialog whose last rebuild took longer than SLOW_DRAG (a big part), and a dialog
    #     with a live picture of its own (Draft: draft_live.py; it passes settle=True),
    #     rebuild only once the changes have rested for PAUSE_MS (the mouse paused or was let
    #     go): never between two mouse moves, and only for the latest value.
    def schedule(self, settle=False):
        """Rebuild the preview soon. While changes keep coming (an arrow being dragged, keys
        typed) the preview follows them at a steady pace, like Fusion's, which moves with the
        mouse. A timer already running is left alone: restarting it on every change put the
        preview off until the mouse stopped moving. A change on its own (a click, a value
        typed) is shown after PREVIEW_MS; only while changes stream in (a drag sends one
        every few milliseconds) does the next rebuild wait for the calm gap after a slow one
        (see _tick). `settle`: the change comes from a handle being dragged and the dialog
        shows it live by itself, so the rebuild waits until the changes rest (PAUSE_MS); a
        dialog whose rebuild is slow (SLOW_DRAG) waits like that for every change."""
        if getattr(self, "_closed", False):
            return
        # something changed: an OK greyed by a refusal that stayed is clickable again at once
        # (value_limits.LimitedValues.limit_ok_state)
        allow = getattr(self, "limit_ok_allow", None)
        if allow is not None:
            allow(True)
        now = time.perf_counter()
        streaming = now - getattr(self, "_last_change", -1.0) < self.STREAM_GAP
        self._last_change = now
        if settle or self.REST_FIRST or self._slow():
            self._waits_rest = True  # kept until the rebuild runs (another change may come)
        elif not self._timer.isActive():
            self._waits_rest = False
        if self._timer.isActive():
            return
        wait = self.PREVIEW_MS
        if self._waits_rest:
            wait = self.PAUSE_MS
        elif streaming:
            try:
                calm = int((getattr(self, "_calm_until", 0.0) - now) * 1000.0)
                wait = max(wait, min(self.PREVIEW_MAX_MS, calm))
            except Exception:
                pass
        self._timer.setInterval(wait)
        self._timer.start()

    def settle_now(self):
        """The handle was let go: the waiting rebuild runs at once (not after PAUSE_MS)."""
        if getattr(self, "_closed", False):
            return
        try:
            self._waits_rest = False
            self._last_change = time.perf_counter() - self.PAUSE_MS / 1000.0
            self._last_motion = -1.0
            if self._timer.isActive():
                self._timer.stop()
                self._timer.setInterval(0)
                self._timer.start()
        except Exception:
            pass

    def last_moved(self):
        """When the value last changed or the mouse last moved with a button held."""
        return max(getattr(self, "_last_change", -1.0), getattr(self, "_last_motion", -1.0))

    def _slow(self):
        """True when the last rebuild took so long that it would freeze a dragged handle, or
        when its cost is not known yet (a trivial rebuild so far) and a handle is dragged on
        a heavy part."""
        cost = getattr(self, "_preview_cost", None)
        if cost is not None and cost > self.SLOW_DRAG:
            return True
        if button_held():
            held = getattr(self, "_held_cost", None)
            if held is not None:
                return held > self.SLOW_DRAG
            return self._heavy_part()
        return False

    def _heavy_part(self):
        """True when the design has a solid of HEAVY_FACES faces or more (kept per dialog)."""
        heavy = getattr(self, "_heavy", None)
        if heavy is not None:
            return heavy
        heavy = False
        try:
            for obj in self.doc.Objects:
                if obj.TypeId != "PartDesign::Body" and not (
                    obj.isDerivedFrom("Part::Feature") and obj.Visibility
                ):
                    continue
                shape = getattr(obj, "Shape", None)
                if shape is not None and not shape.isNull():
                    # counted without listing every face (the same count, much quicker)
                    if shape.countSubElements("Face") >= self.HEAVY_FACES:
                        heavy = True
                        break
        except Exception:
            heavy = False
        self._heavy = heavy
        return heavy

    def _rest_needed(self):
        """Seconds without a change before a rebuild that waits for the rest runs: PAUSE_MS,
        or while the mouse button stays down HELD_REST times the last rebuild's cost."""
        rest = self.PAUSE_MS / 1000.0
        if not button_held():
            return rest
        cost = getattr(self, "_preview_cost", None)
        if cost is None or cost < self.TRIVIAL_COST:
            return rest
        return max(
            self.HELD_REST_MIN_MS / 1000.0,
            min(self.HELD_REST_MAX_MS / 1000.0, self.HELD_REST * cost),
        )

    def _tick(self):
        """The preview timer fired: rebuild. While a drag streams changes in, the next
        rebuild waits for a calm gap of 1.5 times this one's time (at most PREVIEW_MAX_MS),
        so the view and the arrow stay smooth on a heavy part. A rebuild that waits for the
        changes to rest (schedule(settle=True), or a slow dialog) waits until no change came
        for PAUSE_MS."""
        if getattr(self, "_closed", False):
            return
        try:
            if getattr(self.doc, "Recomputing", False):
                # A long recompute lets Qt run timers meanwhile: never start a second one.
                # The rebuild running now starts the next one when it ends (below).
                self._pending = True
                self._timer.setInterval(self.PREVIEW_MS)
                self._timer.start()
                return
        except Exception:
            pass
        try:
            if getattr(self, "_waits_rest", False):
                quiet = time.perf_counter() - self.last_moved()
                left = self._rest_needed() - quiet
                if left > 0.001:  # still moving: look again when it may have rested
                    self._timer.setInterval(max(1, int(left * 1000.0)))
                    self._timer.start()
                    return
        except Exception:
            pass
        self._pending = False
        self._waits_rest = False
        held = button_held()
        started = time.perf_counter()
        try:
            with busy.doing(_words_for(self, tr("working out the preview"))):
                self._recompute()
        except Exception as exc:
            warn("preview: %s" % exc)
        try:  # the words about a typed value that is none stay through the rebuild
            if self._refusal is not None and not self._closed:
                self.message.setText(self._refusal[1])
        except Exception:
            pass
        ended = time.perf_counter()
        self._preview_cost = ended - started
        if held:
            self._held_cost = self._preview_cost  # what a rebuild during a drag costs
        gap = min(self.PREVIEW_MAX_MS / 1000.0, 1.5 * (ended - started))
        self._calm_until = ended + gap
        try:
            if getattr(self, "_closed", False):
                return
            if self._pending or self._timer.isActive():
                # Changes came in while it rebuilt: one more rebuild, after the calm gap when
                # they stream in (a drag), else at once (a rebuild that waits for the changes
                # to rest keeps waiting: _waits_rest).
                self._pending = False
                streaming = ended - getattr(self, "_last_change", -1.0) < self.STREAM_GAP
                self._timer.stop()
                if getattr(self, "_waits_rest", False):
                    self._timer.setInterval(self.PAUSE_MS)
                else:
                    self._timer.setInterval(
                        max(self.PREVIEW_MS, int(gap * 1000.0) if streaming else 0)
                    )
                self._timer.start()
        except Exception:
            pass

    def _recompute(self):
        if self._closed:
            return  # a change that arrived as the dialog closed
        try:
            from . import preview

            preview.recompute(self.doc)  # the steps after the marker wait (preview.hold)
            self.show_status()
        except Exception as exc:
            try:
                self.message.setText(str(exc))
            except RuntimeError:
                pass

    def feature(self):
        """The feature whose state the dialog reports (override)."""
        return None

    def show_status(self):
        obj = self.feature()
        if obj is None:
            return
        state = list(getattr(obj, "State", []))
        if "Invalid" in state or "Error" in state:
            text = failed_steps.why(obj) if hasattr(obj, "getStatusString") else tr("Invalid result")
            self.message.setText("⚠ " + text)
        else:
            self.message.setText("")

    # -- task dialog API --------------------------------------------------------
    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        return getattr(buttons, "value", buttons)  # PySide6 enums need .value

    @_with_refused_values  # (__init_subclass__ sees only the dialogs with an accept of their own)
    def accept(self):
        from . import preview

        self._timer.stop()
        preview.recompute_changed(self.doc)  # the steps after the marker catch up as the step closes
        obj = self.feature()
        if obj is not None and "Invalid" in list(obj.State):
            self.show_status()
            return False  # stay open, like Fusion's dialog with an error
        self.cleanup()
        _end_transaction(self.doc)
        self._close()
        log("%s done" % self.title)
        return True

    @busy.says(lambda self: _words_for(self, tr("putting the design back")))
    def reject(self):
        from . import preview, undo_fast

        self._timer.stop()
        self.cleanup()
        _end_transaction(self.doc, abort=True)
        if not undo_fast.after_cancel(self.doc) and not preview.nothing_changed(self.doc):
            self.doc.recompute()
        self._close()
        return True

    def finish(self):
        """Another command is starting: keep this edit if it is valid, else drop it."""
        if not _doc_alive(getattr(self, "doc", None)):
            self._drop_with_design()
            return
        self._ending_for_another = True
        try:
            done = self.accept()
        finally:
            self._ending_for_another = False
        if not done:
            self.reject()

    @property
    def form(self):
        return self._form

    @form.setter
    def form(self, widget):
        """FreeCAD says with None that it deletes the dialog's window next (TaskDialogPython::clearForm)."""
        if widget is None and _OPEN["dialog"] is self and not getattr(self, "_closed", True):
            self._taken_away()
        self._form = widget

    def _taken_away(self):
        """FreeCAD or a script took the dialog away (Gui.Control.closeDialog()), no OK and no Cancel: it ends as with
        Cancel, while its window is still there. It went on listening: every click in the 3D view after it warned
        "Internal C++ object already deleted", and its undo step stayed open (scenario dialog_taken_away)."""
        try:
            if _doc_alive(getattr(self, "doc", None)) and not QtCore.QCoreApplication.closingDown():
                self.reject()
                log("%s was taken away: cancelled" % self.title)
        except Exception as exc:
            warn("%s, taken away: %s" % (self.title, exc))
        if _OPEN["dialog"] is self or not self._closed:
            self._drop_with_design()

    def _drop_with_design(self):
        """The design was closed under the dialog, or is closing now (_design_closing; a drawing's
        Table dialog open, the design closed): there is nothing to keep or rebuild, the panel only goes. Accepting it
        recomputed the deleted design ("Cannot access attribute 'Label' of deleted object",
        bug hunt round 7)."""
        for step in (
            lambda: self._timer.stop(),
            self.cleanup,
            self._remove_typing,
            self._drop_key_guards,
        ):
            try:
                step()
            except Exception:
                pass
        if _OPEN["dialog"] is self:
            _OPEN["dialog"] = None
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        log("%s closed with its design" % getattr(self, "title", "dialog"))

    def _close(self):
        if _OPEN["dialog"] is self:
            _OPEN["dialog"] = None
        try:  # (wave 7, components-2) a command that worked on a body of ANOTHER component
            # made that body the active one: the active component gets its own body back
            # (it never changes because of what a command was aimed at, as in Fusion), and
            # a step that was kept says, next to the mouse, where it went
            from . import components

            kept = getattr(self, "_undo_count_at_open", None) not in (
                None,
                getattr(self.doc, "UndoCount", None),
            )
            components.settle_active(
                self.doc, say=kept, before=getattr(self, "_outside_tips_at_open", None)
            )
            # ...and the body commands.ensure_body() made for a command that was then
            # cancelled (a CONSTRUCT tool, Insert) goes again; no undo step stays open
            from . import commands

            if kept:
                commands.keep_made_body(self.doc)
            else:
                commands.drop_made_body(self.doc)
        except Exception as exc:
            warn("active component after the dialog: %s" % exc)
        try:  # nothing waits after the dialog (its undo step closed and rebuilt them); a
            # dialog that closed its step itself still gets the marker back after an edit
            from . import edit_rollback, preview

            edit_rollback.restore(self.doc, always=True)
            if preview.holding(self.doc):
                preview.catch_up(self.doc)
        except Exception as exc:
            warn("could not rebuild the later steps: %s" % exc)
        self._remove_typing()
        self._drop_key_guards()
        Gui.Control.closeDialog()
        # Fusion clears the selection when a command ends. A selection left behind
        # was picked up by the next command (a second Extrude re-used the first
        # sketch, cut into the part and made it disappear).
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        try:
            from . import commands

            commands.leave_edit()
        except Exception as exc:
            warn("could not finish editing: %s" % exc)
        # A cancelled command shows the solid it worked on again (FreeCAD hides the step before a preview): not that of
        # a body whose eye was off when the command started (some do so right after this: once more then)
        off = getattr(self, "_solids_off_at_open", None)
        if off:
            from . import body_visibility

            body_visibility.keep_off(self.doc, off)
            QtCore.QTimer.singleShot(0, lambda doc=self.doc: body_visibility.keep_off(doc, off))
        from . import still_saved

        still_saved.closed(self.doc)

    def cleanup(self):
        """Remove draggers/observers (override, call super)."""
        self._closed = True
        allow = getattr(self, "limit_ok_allow", None)  # an OK greyed by a refusal: back
        if allow is not None:
            allow(True)
        self._remove_typing()
        self._drop_key_guards()
