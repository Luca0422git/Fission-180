# SPDX-License-Identifier: LGPL-2.1-or-later
"""The lengths of an answer's sentences in the unit of the design. In a design in inches a step
said "Fillet 12.7 mm ... at x 101.6" of what the person typed as 1/2 in: the AI worked every number
out again (blind round 3). A sentence says the unit with each number, so it can be given back as
it is ("17/64 in"); the JSON of an answer stays in mm (its person_unit says so). A design in mm
reads as before. All but unit() is pure."""

import re

NEAR = 2.5e-5  # inches: a value this near a 64th is that 64th (sentences round to 0.001 mm)
CATEGORIES = frozenset(
    ("sketch", "create", "modify", "parameters", "document", "assemble", "timeline", "surface",
     "construct", "sheet_metal", "plastic")
)  # fmt: skip  (a sheet of paper, a mesh, a printer and a mill are measured in mm)


def unit(doc=None):
    """(the design's length unit, its size in mm); ("mm", 1.0) for none or an unknown one."""
    try:
        import FreeCAD as App

        from .. import design_units, parameters_core

        doc = doc or App.ActiveDocument
        if doc is None:
            return "mm", 1.0
        name = design_units.length_unit(doc)
        return name, float(parameters_core.per_unit(name))
    except Exception:
        return "mm", 1.0


def inches(value):
    """"17/64", "2 1/8", "2.5", "0.7071": a 64th that takes more than two decimals as the
    fraction a person measured, else a decimal."""
    sign, value = ("-" if value < -NEAR else ""), abs(value)
    if abs(value * 100 - round(value * 100)) < NEAR * 100:
        return sign + "%.10g" % round(value, 2)
    parts = round(value * 64)
    if parts and abs(value - parts / 64.0) < NEAR:
        whole, rest = divmod(parts, 64)
        below = 64
        while rest % 2 == 0:
            rest, below = rest // 2, below // 2
        return "%s%s%d/%d" % (sign, "%d " % whole if whole else "", rest, below)
    return sign + "%.5g" % value


def number(mm, own, digits=6):
    """A length in mm as a number of the design's unit own = unit(): "12.7", "1/2"."""
    name, per = own
    if name == "in":
        return inches(mm / per)
    return "%.*g" % (digits, round(mm / per, 4) + 0.0)


def shown(text):
    """ "0.265625 in" (what Change Parameters shows) as "17/64 in"."""
    found = re.match(r"^(-?\d+(?:\.\d+)?) in$", text or "")
    return "%s in" % inches(float(found.group(1))) if found else text


_ONE = r"-?\d+(?:\.\d+)?(?:e-?\d+)?"
_LENGTHS = re.compile(
    r"(?<![\w.(])(%s(?:(?: x | to )%s)*|\[%s(?:, %s)*\]) mm(?![\w/])" % (_ONE, _ONE, _ONE, _ONE)
)
_AREA = re.compile(r"(?<![\w.(])(%s) mm([23])(?!\w)" % _ONE)


def sentences(text, own):
    """An answer's sentences (what stands before its JSON) with every "N mm" in the design's own
    unit; "(6.35 mm)" beside a value in inches stays."""
    name, per = own
    if name == "mm" or not isinstance(text, str):
        return text
    at = text.find("\n{")
    head, rest = (text, "") if at < 0 else (text[:at], text[at:])
    if head.startswith("{"):
        return text

    def lengths(match):
        said = re.sub(_ONE, lambda m: number(float(m.group(0)), own), match.group(1))
        return "%s %s" % (said, name)

    def area(match):
        power = int(match.group(2))
        return "%.5g %s%d" % (float(match.group(1)) / per**power, name, power)

    return _AREA.sub(area, _LENGTHS.sub(lengths, head)) + rest
