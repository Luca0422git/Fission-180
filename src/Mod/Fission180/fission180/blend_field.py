# SPDX-License-Identifier: LGPL-2.1-or-later
"""Value boxes and keys for the Fillet / Chamfer dialogs (fillet_ui.py).

ValueField: Fusion's value box. It takes
  * a number: "1.5" is 1.5 mm (or degrees), always. FreeCAD's number field reads a number
    without a unit in the unit it *shows*: after a drag down to 0.01 mm it showed
    "10.00 µm" and the next "1.5" typed became 1.5 µm (found by the fillet QA);
  * a number with a unit: "0.1 in", "2 cm", "30 deg";
  * a parameter or a formula: "r", "r * 2", "=width/4" (Fusion's way; FreeCAD's field
    silently dropped names, and its "=" opened a FreeCAD formula pop-up). The formula is
    put on the feature as an expression, so the value follows the parameter later.

SaveFinishes: Ctrl+S / Ctrl+N / Ctrl+O while the dialog is open finish it first (OK if
  possible, else Cancel), like starting any other command: a saved file never holds a
  half-made fillet.
"""

import re

import FreeCAD as App

from . import typed_number, warn
from .compat import QtCore, QtGui, QtWidgets
from .taskui import DistanceField, connect_box, plain_value
from .i18n import tr

# (not "1,000", which can mean two things: parameters_core._refuse_thousands says so)
_NUMBER = re.compile(
    r"^[+-]?(?![1-9]\d{0,2},\d{3}$)(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?$"
)
UNITS = {"mm": "mm", "deg": "deg"}


def _in_unit(quantity, unit, text):
    """A FreeCAD quantity as a float in mm (or degrees). A bare number is taken in the box's
    unit; a value of another kind ("30 deg" in a length box) raises ValueError."""
    target = UNITS.get(unit, UNITS["mm"])
    if not hasattr(quantity, "Unit"):
        return plain_value(float(quantity), unit)
    if quantity.Unit == App.Units.Unit():
        return plain_value(float(quantity.Value), unit)
    try:
        return float(quantity.getValueAs(target))
    except Exception:
        if target == "deg":
            raise ValueError(tr("'{typed}' is not an angle.", typed=text))
        raise ValueError(tr("'{typed}' is not a length.", typed=text))


def _hint(unit):
    """The box's tooltip: the unit a plain number is read in is the design's (an inch
    design said "Type a value (mm)": book parity report, Pizza Cutter)."""
    try:
        from . import design_units

        return design_units.hint(kind="angle" if unit == "deg" else "length")
    except Exception:
        return tr("Type a value, a parameter name or a formula such as  r * 2")


def _plain(text):
    try:
        from . import parameters

        return parameters.is_plain_number(text)
    except Exception:
        return False


def parse_number(text, unit="mm"):
    """The value of a plain number typed in a box, in mm (or degrees for unit "deg"; a
    bare number is in the design's units), or None if `text` is not a usable plain number (a
    formula, a name, half-typed, empty, a value of another kind)."""
    text = (text or "").strip()
    if not text:
        return None
    from .parameters_core import fractions

    text = fractions(text)  # ("1 1/2", "3/4 in" in an inch design: numbers, previewed live)
    if _NUMBER.match(text):
        return plain_value(typed_number.plain(text), unit)
    if not _plain(text):
        return None
    try:
        return _in_unit(App.Units.Quantity(text), unit, text)
    except Exception:
        return None


def evaluate(doc, text, unit="mm"):
    """The value of what was typed in a box: a number ("2", "0.1 in"), a parameter or a
    formula ("r", "r * 2 + 1 mm"). Raises ValueError with a plain-language reason."""
    return read(doc, text, unit).value


def read(doc, text, unit="mm", create=False):
    """What was typed in a box, understood the way every value box does (parameters.read:
    the design's units for a number without a unit, also inside a formula; `Name = value`
    makes a user parameter when `create`). Raises ValueError with a plain-language reason."""
    from . import parameters

    return parameters.read(doc, text, unit, create=create)


class ValueField:
    """A value box of a blend dialog. `panel` gets:
    panel._typed(key, value)            a new value (typed, formula, arrows of the box)
    panel._formula_changed(key)         the formula behind the box changed (or was dropped)
    panel._formula_failed(key, text)    what was typed is no value (a typo, wrong unit)"""

    def __init__(self, panel, key, value, unit="mm", minimum=0.0):
        self.panel = panel
        self.key = key
        self.unit = unit
        self.formula = ""  # bare-name formula driving the value ('' = a plain number)
        self.raw = None  # text typed since the box was last settled
        self._before = None  # (value, formula) before that typing began
        self.field = DistanceField(value, unit=unit, on_change=self._spun)
        self.widget = self.field.widget
        if minimum is not None:
            self.widget.setProperty("minimum", float(minimum))
        # FreeCAD's box swallows the first Enter after a sum ("2*0.25") to rewrite it as
        # "0.50 mm"; Fusion's Enter finishes the command at once (the text is settled in
        # _finished, which runs on that same Enter).
        self.widget.setProperty("autoNormalize", False)
        self.field.formula_input = self  # what is no plain number is settled in _finished
        self.widget.setToolTip(_hint(unit))
        self.edit = self.widget.findChild(QtWidgets.QLineEdit)
        if self.edit is not None:
            self.edit.textEdited.connect(self._edited)
        connect_box(self.widget, "editingFinished", "editingFinished()", self._finished)
        self._steps = _Steps(self, self.widget)
        self.widget.installEventFilter(self._steps)

    # -- the value ---------------------------------------------------------------------------
    def value(self):
        return self.field.value()

    def set_value(self, value):
        self.field.set_value(value)

    def set_formula(self, text):
        """Show that the box follows a formula (an existing feature's expression)."""
        self.formula = text or ""

    # -- what the person does ------------------------------------------------------------------
    def _alive(self):
        return not getattr(self.panel, "_closed", True)

    def _spun(self, value):
        """FreeCAD's box changed its value: arrows, wheel, or its own reading of the text."""
        try:
            if not self._alive():
                return
            if self.raw is not None:
                # typing: read the text ourselves (a bare number is mm, never µm)
                number = parse_number(self.raw, self.unit)
                if number is None:
                    return  # a formula or half-typed: settled when the box is left
                value = number
            elif self.formula:
                self.formula = ""  # stepped with the arrows: a plain number again
                self.panel._formula_changed(self.key)
            self.panel._typed(self.key, value)
        except Exception as exc:
            warn("%s value: %s" % (self.key, exc))

    def _edited(self, text):
        try:
            if self.raw is None:  # (a new typing begins: what a refusal puts back)
                self._before = (self.field.before_typing(), self.formula)
            self.raw = text
            number = parse_number(text, self.unit)
            if number is not None and self.formula and self._alive():
                # a plain number typed over a formula replaces it from the first key, as the
                # arrows do (_spun): the step drops the expression, and the number is held at
                # the largest size that fits like any typed (50 typed after "100/2" got no
                # note, and the step kept the formula's 50: "could not build"; wave 7, fix-8)
                self.formula = ""
                self.panel._formula_changed(self.key)
            if number is None:
                # (replay-g) a sum or a fraction that is whole now ("1/8" in an inch
                # design) is previewed too: the preview stayed on the "1" typed first, a
                # 1 in fillet, until the box was left
                number = self._whole_formula(text)
            if number is not None and self._alive():
                self.panel._typed(self.key, number)
        except Exception as exc:
            warn("%s value: %s" % (self.key, exc))

    def _whole_formula(self, text):
        """The value of a formula typed so far when it is complete ("1/8", "2*0.25",
        "Width / 2"), else None (half-typed, a name not made yet, no value of this kind).
        Nothing is created: `Name = value` is settled with the box (_finished)."""
        if "=" in (text or ""):
            return None
        try:
            return read(self.panel.doc, text, self.unit).value
        except Exception:
            return None

    def settle(self):
        """What was typed and not settled yet (no Enter, Tab or click elsewhere) is taken
        now: OK clicked right after typing "1/8" took the "1" the preview showed (a 1 in
        fillet instead of 1/8 in; the replay of the book's American Football). Text that
        is no value goes to the dialog's _formula_failed, as with Enter: OK then says why
        and the dialog stays open."""
        if self.raw is None:
            return
        self._finished()

    def take_text(self, text):
        """`text` typed for this box somewhere else (the value box next to the arrow in the
        3D view): taken exactly as if typed here and Enter pressed."""
        self.raw = text
        self._finished()

    def _finished(self):
        """Enter, Tab or a click elsewhere: settle what was typed."""
        raw, self.raw = self.raw, None
        if raw is None or not self._alive():
            return
        try:
            text = raw.strip()
            if not text.strip("= "):
                self.set_value(self.panel.options.get(self.key, self.value()))
                return
            try:
                from . import parameters

                # (`Name = value`: made in the dialog's undo step, and remembered as the
                # dialog's: typed again it takes the new value; parameters.dialog_ended)
                got = parameters.read_in_dialog(self.panel.doc, text, self.unit, box=self)
            except Exception as exc:
                self._put_back()
                self.panel._formula_failed(self.key, str(exc))
                return
            value = got.value
            self.set_value(value)  # shown in mm again ("1.50 mm")
            formula = "" if got.plain else got.formula
            if formula != self.formula:
                self.formula = formula
                self.panel._formula_changed(self.key)
            self.panel._typed(self.key, value)
        except Exception as exc:
            warn("%s value: %s" % (self.key, exc))


    def _put_back(self):
        """What was typed is no value: the size (and its formula) from before the typing. Each
        key had been previewed ("7 5" as 7), and that stayed (2026-12-21 hunt)."""
        before, self._before = self._before, None
        if before is None or before[0] is None:
            self.set_value(self.panel.options.get(self.key, self.value()))
            return
        value, formula = before
        now = self.panel.options.get(self.key, None)
        self.set_value(value)
        if formula != self.formula:
            self.formula = formula
            self.panel._formula_changed(self.key)
        if now is None or abs(float(now) - value) > 1e-12:
            self.panel._typed(self.key, value)


class _Steps(QtCore.QObject):
    """Up/Down, Page Up/Down and the wheel step the box's own value from what was typed, which
    is settled first (else leaving the box put the typed value back). A class made once,
    with its ValueField as an attribute: one made inside ValueField.__init__ (it used to be)
    kept every field and its dialog alive for the rest of the session, as PySide never
    frees a reference loop that goes through a Qt class made in a function (E8-01)."""

    KEYS = (
        QtCore.Qt.Key_Up,
        QtCore.Qt.Key_Down,
        QtCore.Qt.Key_PageUp,
        QtCore.Qt.Key_PageDown,
    )

    def __init__(self, field, parent):
        super().__init__(parent)
        self.field = field

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            if kind == QtCore.QEvent.Wheel or (
                kind == QtCore.QEvent.KeyPress and event.key() in self.KEYS
            ):
                self.field.settle()
        except Exception:
            pass
        return False


# The only events SaveFinishes looks at, looked up once: its filter sees every event of the
# application while a blend dialog is open
_KEYS = (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress)


class SaveFinishes:
    """Ctrl+S / Ctrl+N / Ctrl+O while a blend dialog is open: the dialog is finished first
    (OK if the blend can be made, else Cancel), then the command runs. remove() at the end."""

    COMMANDS = {
        QtCore.Qt.Key_S: "Std_Save",
        QtCore.Qt.Key_N: "Std_New",
        QtCore.Qt.Key_O: "Std_Open",
    }

    def __init__(self, panel):
        self.panel = panel
        self.filter = _KeyFilter(self)
        QtWidgets.QApplication.instance().installEventFilter(self.filter)

    def _filter(self, event):
        try:
            kind = event.type()
            if kind not in _KEYS:
                return False
            if self.panel is None or not isinstance(event, QtGui.QKeyEvent):
                return False
            mods = event.modifiers()
            if not (mods & QtCore.Qt.ControlModifier) or (
                mods & (QtCore.Qt.ShiftModifier | QtCore.Qt.AltModifier)
            ):
                return False
            command = self.COMMANDS.get(event.key())
            if command is None:
                return False
            event.accept()  # the main window's own shortcut must not run under the dialog
            if kind == QtCore.QEvent.KeyPress and not event.isAutoRepeat():
                panel = self.panel
                QtCore.QTimer.singleShot(0, lambda: _finish_then(panel, command))
            return True
        except Exception:
            return False

    def remove(self):
        try:
            QtWidgets.QApplication.instance().removeEventFilter(self.filter)
        except Exception:
            pass
        self.panel = None
        self.filter.guard = None


class _KeyFilter(QtCore.QObject):
    """SaveFinishes' event filter: hands each event to its guard's _filter(event). A class
    made once, with the guard as an attribute (E8-01, see _Steps)."""

    def __init__(self, guard):
        super().__init__()
        self.guard = guard  # None once removed

    def eventFilter(self, obj, event):
        guard = self.guard
        if guard is None:
            return False
        return guard._filter(event)


def _finish_then(panel, command):
    """A plain function (rule 11: a timer aimed at a deleted Qt object never fires)."""
    import FreeCADGui as Gui

    try:
        if panel is not None and not getattr(panel, "_closed", True):
            panel.finish()
        from . import commands

        Gui.runCommand(commands.preferred(command))
    except Exception as exc:
        warn("%s with the dialog open: %s" % (command, exc))
