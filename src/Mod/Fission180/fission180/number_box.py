# SPDX-License-Identifier: LGPL-2.1-or-later
"""The plain number boxes of the dialogs (feeds, percentages, counts, sizes on a sheet).

Qt's own QDoubleSpinBox reads a comma as a thousands sign and leaves out every key it does not
like: with an English computer "1,5" was taken as 15, "12,50" as 1250 and "1/2" as 12, without a
word (and "1.5" as 15 with an Italian one). These boxes let everything be typed, read it by the
rule of every other box (typed_number) once the typing is finished, and put the value from before
back, with the reason next to the mouse, when it is no value or one the box cannot hold.

Use NumberBox and WholeBox for every new box; test_typed_numbers.py looks for Qt's own."""

import re

from . import number_signs, typed_number, warn
from .compat import QtGui, QtWidgets
from .i18n import tr

_LENGTH_OR_ANGLE = {"mm": "length", "cm": "length", "in": "length", "deg": "angle", "°": "angle"}


def read(text, suffix="", prefix=""):
    """The number typed in a box that shows `suffix` after it: "2,5", "2.5 mm", "1/2", "2*3"; in
    a box of lengths or angles another unit too ("1 1/2 in" in a mm box). ValueError with what to
    type instead."""
    text, suffix, prefix = (typed_number.western(t) for t in (text, suffix, prefix))
    if prefix and text.startswith(prefix):
        text = text[len(prefix) :]
    unit = suffix.strip()
    typed = text.strip()
    while unit and typed.endswith(unit):  # (the box adds its own after one typed: "2 mm mm")
        typed = typed[: -len(unit)].strip()
    if not typed:
        raise ValueError(tr("Type a number."))
    signs = typed.replace("\u00d7", "*")
    if re.fullmatch(r"[-+*/().,\d\seE]+", signs) and not re.search(r"\d\s+\d", signs):
        return typed_number.worked_out(signs)
    if unit in _LENGTH_OR_ANGLE:
        return _with_unit(typed, unit)
    raise ValueError(typed_number.spaced(typed) or tr("'{typed}' is not a number.", typed=typed))


def _with_unit(text, unit):
    from . import parameters_core as core

    unit = "deg" if unit == "°" else unit
    kind = "angle" if unit == "deg" else "length"
    per = core.per_unit(unit)
    got = core.read(text, {}, "mm" if kind == "angle" else unit, kind)
    if got.value is None:  # (a sum with units: each part is read, the whole is not)
        raise ValueError(tr("'{typed}' is not a number: type it in {unit}.", typed=text, unit=unit))
    return got.value / per


class _Reads:
    """What NumberBox and WholeBox share: the typing left alone, read when it is finished."""

    _held = None  # the value before the typing (None: nothing typed since)
    refused = ""  # why the last thing typed was no value

    def _start(self):
        self.setLocale(number_signs.plain_locale())  # (shown as it can be typed again)
        self.editingFinished.connect(self._finished)
        self.lineEdit().textEdited.connect(self._edited)

    def validate(self, text, pos):
        return QtGui.QValidator.Acceptable, text, pos

    def fixup(self, text):
        return text

    def valueFromText(self, text):
        value, _why = self._understood(text)
        return self._now() if value is None else value

    def _now(self):
        return self.value() if self._held is None else self._held

    def _understood(self, text):
        """(the value typed, "") or (None, why it is none)."""
        special = self.specialValueText()
        if special and text.strip() == special.strip():
            return self.minimum(), ""
        try:
            value = self._fit(read(text, self.suffix(), self.prefix()))
        except ValueError as exc:
            return None, str(exc)
        unit = self.suffix()
        if value < self.minimum():
            return None, tr("The value must be at least {limit}{unit}.", limit="%g" % self.minimum(), unit=unit)
        if value > self.maximum():
            return None, tr("The value must be at most {limit}{unit}.", limit="%.10g" % self.maximum(), unit=unit)
        return value, ""

    def _fit(self, value):
        return value

    def _edited(self, text):
        # (keyboardTracking has the value follow the keys: "1,000" passes 1 on its way to a
        # refusal, so the value from before the typing is kept)
        if self._held is None:
            self._held = self._settled
        self._typed = text
        self.refused = ""

    _settled = 0
    _typed = None

    def setValue(self, value):
        super().setValue(value)
        self._settled, self._held, self._typed = self.value(), None, None

    def stepBy(self, steps):
        if self._typed is not None:
            self._finished()
        super().stepBy(steps)
        self._settled = self.value()

    def _finished(self):
        try:
            typed, self._typed = self._typed, None
            if typed is None:
                return
            value, why = self._understood(typed)
            before, self._held = self._held, None
            if value is not None:
                self._settled = self.value()
                from . import taskui

                taskui.value_taken(self)
                return
            self.refused = why
            if before is not None:
                self.setValue(before)
            from . import commands, taskui

            commands.tell(why)
            taskui.value_refused(self, why)  # (an OK that comes with the typo waits)
        except RuntimeError:
            pass  # (the box went with its dialog)
        except Exception as exc:
            warn("number box: %s" % exc)


class NumberBox(_Reads, QtWidgets.QDoubleSpinBox):
    """A box for a number with decimals."""

    def __init__(self, *args):
        super().__init__(*args)
        self._start()


class FormulaBox(NumberBox):
    """A NumberBox that takes a parameter or a formula too ("gap", "gap / 2"): it shows the value,
    `formula` is the text behind it ("" for a plain number). took() is called when that changes."""

    def __init__(self, doc, took=None):
        super().__init__()
        self.doc, self.took = doc, took
        self.formula = ""
        self.setKeyboardTracking(False)  # (a formula is read when it is done, not by the letter)

    def _understood(self, text):
        value, why = super()._understood(text)
        self._read = ""
        if value is not None or not re.search(r"[^\W\d]", self._bare(text)):
            return value, why
        from . import parameters

        try:
            got = parameters.read(self.doc, self._bare(text), "number")
        except Exception as exc:
            return None, str(exc)
        value, unit = float(got.value), self.suffix()
        if not self.minimum() <= value <= self.maximum():
            return None, tr(
                "'{formula}' is {result}{unit}: the value must be from {least} to {most}{unit}.",
                formula=got.formula, result="%g" % value, unit=unit,
                least="%g" % self.minimum(), most="%g" % self.maximum(),
            )
        self._read = got.formula
        return value, ""

    def _bare(self, text):
        text, unit = str(text).strip(), self.suffix().strip()
        return text[: -len(unit)].strip() if unit and text.endswith(unit) else text

    def _finished(self):
        typed = self._typed
        super()._finished()
        if typed is not None and not self.refused:
            self._understood(typed)
            self._follow(self._read)

    def stepBy(self, steps):
        super().stepBy(steps)
        self._follow("")  # (the arrows or the wheel: a plain number again)

    def _follow(self, formula):
        if formula != self.formula:
            self.formula = formula
            if self.took is not None:
                self.took()


class WholeBox(_Reads, QtWidgets.QSpinBox):
    """A box for a whole number (copies, percent)."""

    def __init__(self, *args):
        super().__init__(*args)
        self._start()

    def _fit(self, value):
        if abs(value - round(value)) > 1e-9:
            raise ValueError(tr("This box takes a whole number, not {number}.", number="%g" % value))
        return int(round(value))
