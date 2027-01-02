# SPDX-License-Identifier: LGPL-2.1-or-later
"""The text of a drawing dimension as Fusion's Dimension dialog sets it: override, text
before and after the value, symbols, precision, tolerances (None, Symmetric, Deviation,
Limits, Fit with ISO 286 classes), Basic (a box) and Reference (parentheses). Pure
Python (no FreeCAD, no Qt), unit tested (Fission180Tests/unit/test_drawing_dims_core.py).

drawing.py turns the result into TechDraw's dimension properties: the main text, the
two small stacked tolerance texts beside it and the frame of a basic dimension.
"""

import json
import math

from . import drawing_fits as fits
from .i18n import tr

MM_PER_IN = 25.4
TOLERANCES = (
    tr("None", about="no column, rule, symmetry, tolerance or material condition"),
    tr("Symmetric"),
    tr("Deviation"),
    tr("Limits"),
    tr("Fit", about="fit of a hole and a shaft"),
)
FIT_DISPLAYS = (
    tr("Class", about="tolerance class, like H7"),
    tr("Class and tolerances"),
    tr("Limits"),
    tr("Fit", about="fit of a hole and a shaft"),
)
FIT_MEMBERS = (tr("Hole"), tr("Shaft"))
# Fusion's precision list: 0, 0.1, 0.12, 0.123, 0.1234 (decimals); "Default" keeps the
# drawing's own setting (up to 2 decimals in mm, 3 in inches, no trailing zeros).
PRECISIONS = (
    tr("Default"), "0", "0.1", "0.12", "0.123", "0.1234", "0.12345", "0.123456", "0.1234567",
    "0.12345678",
)  # fmt: skip
# What a dimension says of zeros, units and the second unit: the drawing's setting, or its own
CHOICES = (tr("Default"), tr("Show"), tr("Hide"))
# The drawing's own settings (drawing_settings.py) as far as they format a value
DOCUMENT = {
    "linear": "Default",
    "angular": "Default",
    "leading": True,
    "trailing": False,
    "units_shown": False,
    "alternate": False,
    "alt_precision": "Default",
    "fraction": "",
}
# An inch drawing's lengths as fractions, to the nearest of these ("": decimals)
FRACTIONS = ("", "1/2", "1/4", "1/8", "1/16", "1/32", "1/64")
SYMBOLS = (
    ("⌀", tr("Diameter")),
    ("R", tr("Radius")),
    ("□", tr("Square", about="the square sign of a drawing dimension")),
    ("°", tr("Degree")),
    ("±", tr("Plus / minus")),
    ("⌓", tr("Arc length")),
    ("↕", tr("Depth")),
    ("⌴", tr("Counterbore")),
    ("⌵", tr("Countersink")),
)
DIAMETER = "⌀"
PLUS_MINUS = "±"

DEFAULTS = {
    "override": "",
    "prefix": "",
    "suffix": "",
    "precision": "Default",
    "tolerance": "None",
    "upper": 0.0,
    "lower": 0.0,
    "fit_basis": "Hole",
    "fit": "H7/g6",
    "fit_member": "Hole",
    "fit_display": "Class",
    "tol_precision": "Default",
    "basic": False,
    "reference": False,
    "leading": "Default",
    "trailing": "Default",
    "units_shown": "Default",
    "alternate": "Default",
    "alt_precision": "Default",
}


def settings(data=None):
    """A full settings dict (defaults filled in) from a dict or its JSON text."""
    if isinstance(data, str):
        try:
            data = json.loads(data) if data.strip() else {}
        except ValueError:
            data = {}
    out = dict(DEFAULTS)
    for key, value in (data or {}).items():
        if key in DEFAULTS:
            out[key] = value
    if out["tolerance"] not in TOLERANCES:
        out["tolerance"] = "None"
    if out["fit_display"] not in FIT_DISPLAYS:
        out["fit_display"] = "Class"
    for key in ("leading", "trailing", "units_shown", "alternate"):
        if out[key] not in CHOICES:
            out[key] = "Default"
    if out["fit_member"] not in FIT_MEMBERS:
        out["fit_member"] = "Hole"
    for key in ("upper", "lower"):
        try:
            out[key] = float(out[key])
        except (TypeError, ValueError):
            out[key] = 0.0
    out["basic"] = bool(out["basic"])
    out["reference"] = bool(out["reference"])
    return out


def to_json(data):
    """Only what differs from the defaults (an untouched dimension stores nothing)."""
    full = settings(data)
    return json.dumps({k: v for k, v in full.items() if v != DEFAULTS[k]}, sort_keys=True)


def is_default(data):
    return to_json(data) == "{}"


# ------------------------------------------------------------------ numbers
def decimals_of(precision, units, kind="length"):
    """Decimals a precision choice gives ("Default": None, meaning up to 2 in mm, 3 in
    inches, 2 for angles, with no trailing zeros)."""
    if precision in (None, "", "Default"):
        return None
    text = str(precision)
    if "." in text:
        return len(text.split(".")[1])
    try:
        return max(0, int(text)) if text != "0" else 0
    except ValueError:
        return None


def number(value, decimals=None, units="mm", kind="length", plus=False):
    """A value as written on the drawing: lengths in mm or inches (value is mm), angles
    in degrees. decimals None: the default, trailing zeros dropped."""
    if kind == "length" and units == "in":
        value = value / MM_PER_IN
    if decimals is None:
        places = 3 if (kind == "length" and units == "in") else 2
        text = ("%." + str(places) + "f") % value
        text = text.rstrip("0").rstrip(".")
    else:
        text = ("%." + str(int(decimals)) + "f") % value
    if text in ("-0", "") or (text.startswith("-") and float(text) == 0.0):
        text = text.lstrip("-") or "0"
    if plus and not text.startswith("-") and float(text) != 0.0:
        text = "+" + text
    return text


def fraction(value, step):
    """A length (mm) in inches to the nearest `step` ("1/16"), in lowest terms: 1 3/8, 5/16, 2."""
    parts = int(step.split("/")[1])
    count = int(math.floor(abs(value) / MM_PER_IN * parts + 0.5))
    whole, rest = divmod(count, parts)
    sign = "-" if value < 0 and count else ""
    if not rest:
        return sign + str(whole)
    common = math.gcd(rest, parts)
    text = "%d/%d" % (rest // common, parts // common)
    return sign + ("%d %s" % (whole, text) if whole else text)


def tolerance_number(value, decimals, units):
    """A tolerance value (mm): signed, 0 written as 0 (Fusion: +0.015 / 0)."""
    if abs(value) < 1e-12:
        return "0"
    places = decimals if decimals is not None else (4 if units == "in" else 3)
    return number(value, places, units, "length", plus=True)


# ------------------------------------------------------------------ the dimension's text
def symbol_for(kind):
    """The symbol before a value: the diameter sign, R for a radius."""
    return {"Diameter": DIAMETER, "Radius": "R"}.get(kind, "")


def _wrap(prefix, body, suffix):
    return "%s%s%s" % (prefix or "", body, suffix or "")


class _Format:
    """How the values of one dimension are written: its own settings before the drawing's."""

    def __init__(self, s, document, units, angular):
        doc = dict(DOCUMENT, **{k: v for k, v in (document or {}).items() if k in DOCUMENT})

        def chosen(key):
            return doc[key] if s[key] == "Default" else s[key] == "Show"

        self.units, self.angular = units, angular
        self.kind = "angle" if angular else "length"
        shared = doc["angular" if angular else "linear"]
        self.decimals = decimals_of(s["precision"], units, self.kind)
        self.own = self.decimals is not None  # (a precision of its own is written in full)
        if not self.own:
            self.decimals = decimals_of(shared, units, self.kind)
        # (a dimension with decimals of its own keeps them)
        inches = units == "in" and not angular and not self.own
        self.fraction = doc["fraction"] if inches else ""
        self.leading = chosen("leading")
        self.trailing = chosen("trailing") if s["trailing"] != "Default" else None
        if self.trailing is None:
            self.trailing = self.own or doc["trailing"]
        self.show_units = chosen("units_shown") and not angular
        self.alternate = chosen("alternate") and not angular
        other = s["alt_precision"] if s["alt_precision"] != "Default" else doc["alt_precision"]
        self.other_units = "mm" if units == "in" else "in"
        self.other_decimals = decimals_of(other, self.other_units)

    def _number(self, value, units, decimals, plus=False):
        places = decimals
        if places is None and self.trailing:
            places = 3 if (self.kind == "length" and units == "in") else 2
        text = number(value, places, units, self.kind, plus)
        if not self.trailing and "." in text:
            text = text.rstrip("0").rstrip(".")
            if text in ("+0", "-0"):
                text = "0"
        return self.zeros(text)

    def zeros(self, text):
        """A text without its leading zero when the drawing hides them (ASME Y14.5: .500)."""
        if self.leading or self.angular:
            return text
        sign = text[:1] if text[:1] in "+-" else ""
        rest = text[len(sign) :]
        return sign + (rest[1:] if rest.startswith("0.") else rest)

    def value(self, value):
        if self.fraction:
            text = fraction(value, self.fraction)
        else:
            text = self._number(value, self.units, self.decimals)
        if self.angular:
            return text + "°"
        return text + (" " + self.units if self.show_units else "")

    def other(self, value, amount=None, symbol=""):
        """The value in the other unit, in brackets (ASME Y14.5's way), or ""."""
        if not self.alternate:
            return ""
        text = symbol + self._number(value, self.other_units, self.other_decimals)
        if amount is not None:
            places = self.other_decimals
            text += " %s%s" % (
                PLUS_MINUS,
                self.zeros(tolerance_number(amount, places, self.other_units).lstrip("+")),
            )
        return " [%s%s]" % (text, " " + self.other_units if self.show_units else "")


def value_text(value, units="mm", document=None):
    """A plain measured length as the drawing writes it (an ordinate, an arc length)."""
    return texts(value, "Distance", units, {}, document)["main"]


def texts(value, kind="Distance", units="mm", data=None, document=None):
    """{"main": text, "over": small upper text, "under": small lower text, "framed":
    bool, "lines": [main lines]} of a dimension whose measured value is `value` (mm, or
    degrees for kind "Angle"). kind: Distance, Diameter, Radius or Angle. document: the
    drawing's own settings (DOCUMENT), which hold where the dimension has none."""
    s = settings(data)
    angular = kind == "Angle"
    measure = "angle" if angular else "length"
    form = _Format(s, document, units, angular)
    decimals = form.decimals
    tol_decimals = decimals_of(s["tol_precision"], units, measure)
    symbol = symbol_for(kind)
    show = form.value
    nominal = show(value)
    other = form.other(value, symbol=symbol)
    if s["override"].strip():
        nominal = s["override"].strip()
        other = ""  # (what a person typed has no second unit)
    over = under = ""
    framed = bool(s["basic"])
    tol = s["tolerance"] if not (s["basic"] or s["reference"]) else "None"
    if tol == "Symmetric":
        amount = abs(s["upper"])
        plain = form.zeros(_tol_plain(amount, tol_decimals, units, angular))
        body = "%s %s%s" % (nominal, PLUS_MINUS, plain)
        if other:
            other = form.other(value, amount, symbol)
        main = _wrap(s["prefix"], symbol + body + other, s["suffix"])
    elif tol == "Deviation":
        main = _wrap(s["prefix"], symbol + nominal + other, s["suffix"])
        over = form.zeros(_tol_signed(s["upper"], tol_decimals, units, angular))
        under = form.zeros(_tol_signed(s["lower"], tol_decimals, units, angular))
    elif tol == "Limits":
        top, bottom = (
            show(value + s[key]) + form.other(value + s[key], symbol=symbol)
            for key in ("upper", "lower")
        )
        main = "\n".join(
            [_wrap(s["prefix"], symbol + top, s["suffix"]), _wrap(s["prefix"], symbol + bottom, "")]
        )
    elif tol == "Fit" and not angular:
        main, over, under = _fit_texts(value, s, symbol, nominal, units, decimals, tol_decimals)
    else:
        main = _wrap(s["prefix"], symbol + nominal + other, s["suffix"])
    if s["reference"]:
        main = "\n".join("(%s)" % line for line in main.split("\n"))
    return {
        "main": main,
        "over": over,
        "under": under,
        "framed": framed,
        "lines": main.split("\n"),
    }


def _tol_plain(amount, decimals, units, angular):
    if angular:
        return number(amount, decimals if decimals is not None else 2, units, "angle") + "°"
    return tolerance_number(amount, decimals, units).lstrip("+")


def _tol_signed(amount, decimals, units, angular):
    if angular:
        if abs(amount) < 1e-12:
            return "0°"
        return number(amount, decimals, units, "angle", plus=True) + "°"
    return tolerance_number(amount, decimals, units)


def fit_classes(s):
    """(hole class, shaft class) of the settings' fit."""
    return fits.parse_fit(s["fit"])


def member_class(s):
    hole, shaft = fit_classes(s)
    return hole if s["fit_member"] == "Hole" else shaft


def _fit_texts(value, s, symbol, nominal, units, decimals, tol_decimals):
    """Main, over and under texts of a Fit tolerance."""
    try:
        hole, shaft = fit_classes(s)
        cls = hole if s["fit_member"] == "Hole" else shaft
        upper, lower = fits.deviations(cls, value)
    except fits.FitError as exc:
        return _wrap(s["prefix"], symbol + nominal, s["suffix"]) + " (%s)" % exc, "", ""
    display = s["fit_display"]
    if display == "Limits":
        top = number(value + upper, decimals if decimals is not None else 3, units)
        bottom = number(value + lower, decimals if decimals is not None else 3, units)
        main = "\n".join(
            [_wrap(s["prefix"], symbol + top, s["suffix"]), _wrap(s["prefix"], symbol + bottom, "")]
        )
        return main, "", ""
    if display == "Fit":
        return (
            _wrap(s["prefix"], "%s%s %s/%s" % (symbol, nominal, hole, shaft), s["suffix"]),
            "",
            "",
        )
    main = _wrap(s["prefix"], "%s%s %s" % (symbol, nominal, cls), s["suffix"])
    if display == "Class and tolerances":
        return (
            main,
            tolerance_number(upper, tol_decimals, units),
            tolerance_number(lower, tol_decimals, units),
        )
    return main, "", ""


def limit_values(value, data=None):
    """(largest, smallest) size the dimension allows, mm (None, None without a
    tolerance)."""
    s = settings(data)
    tol = s["tolerance"] if not (s["basic"] or s["reference"]) else "None"
    if tol == "Symmetric":
        return value + abs(s["upper"]), value - abs(s["upper"])
    if tol in ("Deviation", "Limits"):
        return value + s["upper"], value + s["lower"]
    if tol == "Fit":
        try:
            upper, lower = fits.deviations(member_class(s), value)
        except fits.FitError:
            return None, None
        return value + upper, value + lower
    return None, None


def one_line(result):
    """All of a dimension's text on one line (the DXF, logs): "12 H7 +0.018/0"."""
    main = " / ".join(result["lines"])
    if result["over"] or result["under"]:
        main = "%s %s/%s" % (main, result["over"] or "0", result["under"] or "0")
    if result["framed"]:
        main = "[%s]" % main
    return main


def validate(data, value=None, kind="Distance"):
    """A sentence saying what is wrong with the settings, or ""."""
    s = settings(data)
    if s["tolerance"] == "Fit":
        if kind == "Angle":
            return tr("An angle has no ISO fit: choose another tolerance.")
        try:
            hole, shaft = fit_classes(s)
            if value is not None:
                fits.deviations(hole, value)
                fits.deviations(shaft, value)
        except fits.FitError as exc:
            return str(exc)
    if s["tolerance"] in ("Deviation", "Limits") and s["upper"] < s["lower"]:
        return tr("The upper tolerance must be above the lower one.")
    if s["tolerance"] == "Symmetric" and abs(s["upper"]) < 1e-12:
        return tr("Type the tolerance (the value after ±).")
    if s["tolerance"] == "Symmetric" and s["upper"] < 0:
        # (it was written as ± its size: a minus typed there said nothing it would show)
        return (
            tr("A symmetric tolerance is the same size both ways (±): give it as a positive "
            "number ({size} gives ±{size}), or use Deviation for a lower tolerance of its own.", size=number(-s["upper"]))
        )
    return ""


SHORT = 9.0  # mm: in a shorter line the arrows come from outside (TechDraw's two of 3.5 touch)


def beside(ends, at, wide, air=2.0):
    """A number `wide` mm long over a dimension line from ends[0] to ends[1] (along the line),
    its middle at `at`: None when it has room between the extension lines or is past them
    already, else the two places beside the line, the nearer first (ISO 129-1)."""
    low, high = min(ends), max(ends)
    if wide <= high - low or at - wide / 2.0 >= high or at + wide / 2.0 <= low:
        return None
    reach = wide / 2.0 + air + (7.0 if high - low < SHORT else 0.0)  # (past an outer arrow)
    spots = [high + reach, low - reach]
    return spots if at >= (low + high) / 2.0 - 1e-9 else spots[::-1]


def text_fits_line(length, off, along, wide, high, arrow):
    """Whether a level text (`wide` by `high`) has room in its dimension line, between the two
    arrows (ASME Y14.5 breaks the line for it). length: the line, off: the text's distance from
    its middle along it, along: its direction (x, y), arrow: an arrow's length; mm on the sheet.
    Measured on the PDFs of 12 to 22.5 mm lines (2026-12-22): TechDraw runs the line through the
    text of a shorter one, and lays the text beside such a line in its other ASME way."""
    x, y = abs(along[0]), abs(along[1])
    half = min(
        wide / 2.0 / x if x > 1e-9 else 1e9,
        high * 1.3 / y if y > 1e-9 else 1e9,
    )
    return half + 1.43 * arrow <= length / 2.0 - abs(off) + 1e-9
