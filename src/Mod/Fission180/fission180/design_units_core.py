# SPDX-License-Identifier: LGPL-2.1-or-later
"""What follows from a design's units, without FreeCAD (unit tested): the grid and the
drag steps of an inch design are round numbers of inches.

The book parity report (Fire Piston): "In an inch design the sketch grid / snap is still
metric (points jumped to 10 mm / 100 mm steps)." The grid's settings are kept in millimetres
(Grid Settings, Set Increments); while a setting is still Fusion's default, a design in
inches or feet gets the default of its own units instead (1 in for 10 mm, 0.1 in for 1 mm).
"""

import math
import re

from . import i18n

MM_PER_UNIT = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}
GRID_DEFAULT_MM = 10.0  # Major Grid Spacing as Fission 180 starts with it
INCREMENT_DEFAULT_MM = 1.0  # Linear Increment as Fission 180 starts with it
# the same defaults in a design that is not metric
GRID_DEFAULTS = {"in": 25.4, "ft": 304.8}  # 1 in, 1 ft
INCREMENT_DEFAULTS = {"in": 2.54, "ft": 3.048}  # 0.1 in, 0.01 ft


def per_unit(unit):
    """Millimetres in one of the design's length unit."""
    return MM_PER_UNIT.get(unit, 1.0)


def grid_spacing(setting_mm, unit):
    """The major grid spacing (mm) for a design in `unit`: the setting, or the design's own
    default while the setting is the default."""
    if abs(float(setting_mm) - GRID_DEFAULT_MM) < 1e-9:
        return GRID_DEFAULTS.get(unit, GRID_DEFAULT_MM)
    return float(setting_mm)


def increment(setting_mm, unit):
    """The linear drag step (mm) for a design in `unit` (see grid_spacing)."""
    if abs(float(setting_mm) - INCREMENT_DEFAULT_MM) < 1e-9:
        return INCREMENT_DEFAULTS.get(unit, INCREMENT_DEFAULT_MM)
    return float(setting_mm)


def adaptive_step(view_height_mm, unit, grid_step):
    """The adaptive grid's major spacing (mm) as a round number of the design's units
    (1, 2, 5 x 10^n inches in an inch design). `grid_step(height)` gives the round number
    for a height (nav_core.grid_step)."""
    per = per_unit(unit)
    return grid_step(float(view_height_mm) / per) * per


# -- round numbers of the design's units ---------------------------------------------------------
# What a new step starts with in a design in inches or feet: the nearest of these to the
# millimetres it starts with in a metric design (1 mm: 0.04 in, 5 mm: 1/4 in, 10 mm: 1/2 in,
# 20 mm: 3/4 in). Every dialog started at the metric number there ("0.39 in" for a hole's depth,
# 0.3937 behind it: the inch walk, 2026-12-22). The numbers are Fission 180's own (Fusion's in an
# inch design could not be looked up); 0.004 and 0.08 are those of the plastic rule "Default (in)".
ROUND_INCHES = (
    (0.001, 0.002, 0.004, 0.005, 0.01, 0.02, 0.04, 0.05, 0.08, 0.125, 0.25, 0.5, 0.75, 1.0)
    + (1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0, 25.0, 30.0, 40.0)
    + (50.0, 60.0, 80.0, 100.0)
)
INCH_UNITS = ("in", "ft")


def start_length(mm, unit):
    """A starting value (mm) in a design in `unit`: itself, or the nearest round inches."""
    value = float(mm)
    if unit not in INCH_UNITS or abs(value) < 1e-9:
        return mm
    size = abs(value) / MM_PER_UNIT["in"]
    if size > ROUND_INCHES[-1]:
        near = float(round(size / 10.0) * 10)
    else:
        near = min(ROUND_INCHES, key=lambda x: max(x / size, size / x))
    return round(math.copysign(near * MM_PER_UNIT["in"], value), 6)


UNITS_KEY = "units"  # in the settings a dialog remembers: whose lengths they are


def start_values(defaults, lengths, unit, remembered=None):
    """The options a new step starts with in a design in `unit`: `defaults`, the keys `lengths`
    in round numbers of the design's units, then what the last step was made with. The lengths
    of a step made in a design in other units are not taken over (5 mm is 0.19685 in)."""
    out = dict(defaults)
    for key in lengths:
        if isinstance(out.get(key), (int, float)) and not isinstance(out[key], bool):
            out[key] = start_length(out[key], unit)
    if remembered:
        inch = unit in INCH_UNITS
        same = (remembered.get(UNITS_KEY, "mm") in INCH_UNITS) == inch
        out.update(
            {k: v for k, v in remembered.items() if k != UNITS_KEY and (same or k not in lengths)}
        )
    return out


def drag_step(unit):
    """The smallest step (mm) of a value dragged with an arrow: the last decimal a value box of
    a design in `unit` shows (0.01 mm, 0.001 in)."""
    if unit not in INCH_UNITS:
        return 0.01
    return per_unit(unit) * 10.0 ** -LENGTH_DIGITS[unit]


def drag_round(mm, unit):
    """A dragged length as its value box shows it: 0.01 mm steps left 0.50039 in behind a box
    that said 0.500 in."""
    step = drag_step(unit)
    if step == 0.01:
        return round(mm, 2)
    return round(round(mm / step) * step, 6)


# -- whose units a running statement sets (design_units._asked_for) -----------------------------
_BASE_LOADS = ("LOAD_FAST", "LOAD_FAST_CHECK", "LOAD_NAME", "LOAD_GLOBAL", "LOAD_DEREF")
_UNKNOWN = object()


def store_target(frame, attribute="UnitSystem"):
    """(True, obj) when the statement running in Python frame `frame` is `obj.<attribute> =
    ...` and obj can be read back from the frame (a name, or a chain of attributes on one:
    `doc`, `self.doc`); (False, None) when it is no such statement or obj cannot be told.

    FreeCAD's window code writes the units of the document whose property changed into the
    ACTIVE design (design_units): a statement that sets ANOTHER document's units (a throw-away
    document's, a design in another tab) then changes the active design's too, with that very
    statement running. Telling which document the statement sets keeps the guard from taking
    that carried-over change for the person's or a script's own choice (fix-2)."""
    import builtins
    import dis

    if frame is None:
        return False, None
    try:
        code = frame.f_code
        if attribute not in code.co_names:
            return False, None
        seen = []
        for ins in dis.get_instructions(code):
            if ins.offset > frame.f_lasti:
                break
            seen.append(ins)
        if not seen or seen[-1].opname != "STORE_ATTR" or seen[-1].argval != attribute:
            return False, None
        chain = []
        for ins in reversed(seen[:-1]):
            if ins.opname == "LOAD_ATTR":
                chain.append(ins.argval)
                continue
            if ins.opname == "LOAD_FAST_LOAD_FAST":  # (Python 3.13: two loads in one)
                name = ins.argval[1]
            elif ins.opname in _BASE_LOADS:
                name = ins.argval
            else:
                return False, None
            break
        else:
            return False, None
        found = _UNKNOWN
        for space in (frame.f_locals, frame.f_globals, vars(builtins)):
            if name in space:
                found = space[name]
                break
        if found is _UNKNOWN:
            return False, None
        for attr in reversed(chain):
            found = getattr(found, attr)
        return True, found
    except Exception:
        return False, None


# -- lengths in a message -------------------------------------------------------------------------
LENGTH_DIGITS = {"mm": 2, "cm": 3, "m": 4, "in": 3, "ft": 4}  # (browser_core.length_text's)
_NUMBER = r"-?\d+(?:\.\d+)?"
_JOIN = r"(?: ?[x\u00d7/] ?| to | and | or |-| \+ )"
_ANY_JOIN = r"(?: ?[x\u00d7/] ?| ?[^\W\d_]{1,5} ?|-| \+ )"  # (the same in another language: "bis", "\u81f3")
_POINT = r"\(%s(?:, %s)+\)" % (_NUMBER, _NUMBER)  # "(12.7, 0, 3) mm"
# "11 mm", "7 x 3.5 mm", "0.5 to 2 mm", "12 mm\u00b2", "3 mm3"
_MM_TEXT, _MM_TEXT_ANY = [
    re.compile(
        r"(?<![\w.-])(%s|%s(?:%s%s)*) mm(\u00b2|\u00b3|\^?[23])?(?![\w\u00b2\u00b3^])"
        % (_POINT, _NUMBER, join, _NUMBER)
    )
    for join in (_JOIN, _ANY_JOIN)
]


def _digits_for(value, places):
    """Enough decimals that a small number does not read as 0."""
    while value and places < 9 and abs(value) < 10.0**-places:
        places += 1
    return places


def number_in(mm, unit, power=1):
    value = float(mm) / MM_PER_UNIT.get(unit, 1.0) ** power
    text = "%.*f" % (_digits_for(value, LENGTH_DIGITS.get(unit, 2)), value)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def length_in(mm, unit):
    """A length (mm) as a value box of a design in `unit` shows it: "0.394 in", "25.4 mm"
    (a very small one with the decimals it needs: "0.0004 in", not "0 in")."""
    return "%s %s" % (number_in(mm, unit), unit)


def size_in(a, b, unit, places=2):
    """Two lengths (mm) of a size: "130.79 x 20.00 mm", "5.149 x 0.787 in"."""
    if unit == "mm":
        return "%.*f x %.*f mm" % (places, a, places, b)
    return "%s x %s" % (length_in(a, unit).rsplit(" ", 1)[0], length_in(b, unit))


def mm_texts_in(text, unit):
    """A message's lengths written in millimetres ("the hole (25.40 mm) must be ...") in the
    design's unit, as its value boxes show them ("1 in"); unchanged in a millimetre design.
    The messages of most dialogs are written in mm (bug hunt 2026-12-18: an inch design's Boss
    said "25.40 mm" for the 1 in typed)."""
    if not text or unit == "mm" or unit not in MM_PER_UNIT or "mm" not in text:
        return text

    if isinstance(text, i18n.Text):  # (its translation too)
        return i18n.Text(_converted(text.english, unit, _MM_TEXT)[0], lambda: _shown_in(text, unit))
    return _converted(text, unit, _MM_TEXT)[0]


def _converted(text, unit, pattern):
    """(the text with its lengths in `unit`, the numbers that were converted)."""
    numbers = []

    def one(match):
        raised = match.group(2) or ""
        power = {"": 1, "\u00b2": 2, "\u00b3": 3}.get(raised) or int(raised[-1])

        def number(found):
            numbers.append((found.group(0), power))
            return number_in(found.group(0), unit, power)

        return "%s %s%s" % (re.sub(r"(?<![\d.])%s" % _NUMBER, number, match.group(1)), unit, raised)

    return pattern.sub(one, text), sorted(numbers)


def _shown_in(text, unit):
    """The translation with the same lengths converted as in the English; as it is (in millimetres, which is
    right too) when they cannot be told apart in it."""
    wanted = _converted(text.english, unit, _MM_TEXT)[1]
    for pattern in (_MM_TEXT, _MM_TEXT_ANY):
        found, numbers = _converted(text.shown, unit, pattern)
        if numbers == wanted:
            return found
    return text.shown
