# SPDX-License-Identifier: LGPL-2.1-or-later
"""A number box (number_box.NumberBox) for a length, in the design's units.

value(), setValue() and valueChanged are millimetres as in any spin box of Fission 180's code;
what the person sees and types is the design's unit: 0.254 in a design in inches reads
"0.01 in", and "1/8", "3 mm" and "0.125" can be typed. For the few boxes that are no
taskui.DistanceField (a sketch tool's own small panel, a slider's number box): they said "mm"
in every design (the inch walk, 2026-12-22)."""

import FreeCAD as App

from . import design_units, design_units_core as core, number_box
from .number_box import NumberBox
from .i18n import tr

DIGITS = {"mm": 3, "cm": 4, "m": 6, "in": 4, "ft": 5}  # (as fine as the boxes in mm were)


class LengthSpin(NumberBox):
    unit, length = "mm", True  # (Qt asks for the box's text while it is made, before __init__ has gone on)

    def __init__(self, doc=None, parent=None):
        super().__init__(parent)
        self.unit = design_units.length_unit(doc)
        self.length = True  # (set_length: a box that also takes angles or a count)
        self.setDecimals(6)
        self.setSuffix(" " + self.unit)

    def set_length(self, on, suffix="", decimals=3):
        """The box holds a length, or a plain number with its own suffix."""
        value = self.value()
        self.length = bool(on)
        self.setDecimals(6 if on else decimals)
        self.setSuffix(" " + self.unit if on else suffix)
        self.setValue(value)

    def textFromValue(self, value):
        if not self.length:
            return super().textFromValue(value)
        text = "%.*f" % (DIGITS[self.unit], value / core.MM_PER_UNIT[self.unit])
        if self.unit != "mm" and "." in text:
            text = text.rstrip("0").rstrip(".")
        return "0" if text in ("", "-0") else text

    def _read(self, text):
        """Millimetres of what is typed: as every value box reads it (parameters too)."""
        from . import parameters

        # (Qt puts the box's own unit behind whatever is typed: "3 mm in", "width in")
        typed = text.strip()
        if typed.endswith(" " + self.unit):
            bare = typed[: -len(self.unit)].strip()
            if bare and not (bare[-1].isdigit() or bare[-1] in ".)"):
                typed = bare
        return float(parameters.read(App.ActiveDocument, typed, "length").value)

    def _understood(self, text):
        if not self.length:
            return super()._understood(text)
        try:
            return _inside(self, self._read(text))
        except Exception as exc:
            return None, str(exc)


def _inside(box, value):
    """(value, "") or (None, why): `value` against the box's limits, said as the box shows them."""
    if value < box.minimum() - 1e-9:
        limit = box.textFromValue(box.minimum()) + box.suffix()
        return None, tr("The value must be at least {limit}.", limit=limit)
    if value > box.maximum() + 1e-9:
        limit = box.textFromValue(box.maximum()) + box.suffix()
        return None, tr("The value must be at most {limit}.", limit=limit)
    return value, ""


class InchFeedBox(NumberBox):
    """A feedrate in a design in inches: "40 in/min" for the person, mm/min for the code (as
    the engine and the tool library keep it). "1000 mm/min" can be typed too."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDecimals(6)
        self.setSuffix(" in/min")

    def setSingleStep(self, _step):
        super().setSingleStep(core.MM_PER_UNIT["in"])  # (1 in/min a click)

    def textFromValue(self, value):
        text = "%.2f" % (value / core.MM_PER_UNIT["in"])
        return text.rstrip("0").rstrip(".")

    def _understood(self, text):
        typed, metric = text.strip(), False
        if typed.endswith(self.suffix().strip()):
            typed = typed[: -len(self.suffix().strip())].strip()
        if typed.endswith("mm/min"):
            typed, metric = typed[: -len("mm/min")], True
        try:
            value = number_box.read(typed) * (1.0 if metric else core.MM_PER_UNIT["in"])
        except ValueError as exc:
            return None, str(exc)
        return _inside(self, value)
