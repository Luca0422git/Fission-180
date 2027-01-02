# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion-style parameter names and formulas. Pure Python, unit tested.

In Fusion you write `width * 2`. FreeCAD needs `Parameters.width * 2` (the user parameters
live in an App::VarSet object named "Parameters"). These helpers translate between the two,
leaving units, functions and other objects' properties alone.

Fusion also reads a number without a unit as the design's units wherever a length is meant
(`Arm_Length + 5`, `min(100; max(45; Arm_Length))`, `9 * 1.02` typed for a length) and shows
the formula with the unit added (`Arm_Length + 5 mm`). FreeCAD refuses such a formula ("Unit
mismatch"). read() works out which numbers of a formula are lengths or angles and gives them
their unit, so the formula FreeCAD stores is the one Fusion would show (wave 7, the book
parity report: the book's drone limits gave 0 mm).
"""

import difflib
import math
import keyword
import re
import unicodedata

from . import parameters_logic, typed_number
from .i18n import tjoin, tr, trn

CONTAINER = "Parameters"
_IDENT = re.compile(r"[^\W\d]\w*")  # (any language's letters: Gr\u00f6\u00dfe, \u00c9paisseur)

# millimetres in one of each length unit, degrees in one of each angle unit
LENGTH_UNITS = {
    "nm": 1e-6,
    "um": 1e-3,
    "\u00b5m": 1e-3,
    "mm": 1.0,
    "cm": 10.0,
    "dm": 100.0,
    "m": 1000.0,
    "km": 1e6,
    "in": 25.4,
    '"': 25.4,
    "ft": 304.8,
    "'": 304.8,
    "thou": 0.0254,
    "mil": 0.0254,
    "yd": 914.4,
    "mi": 1609344.0,
}
ANGLE_UNITS = {"deg": 1.0, "\u00b0": 1.0, "rad": 57.29577951308232, "gon": 0.9}
# Every word FreeCAD's formula reader takes for a unit or a constant (App/Expression.l): a
# property with one of these names cannot be named in a formula ("Parameters.W" does not
# parse), so a parameter called W, H, T, t, h, g, s... is kept under another property name
# (prop_name) and the person never sees it.
FREECAD_WORDS = set(
    # no-tr: begin
    """nm um mm cm dm m km l ml Hz kHz MHz GHz THz ug mg g kg t s min h A mA kA MA K mK uK mol
    mmol cd in ft thou mil yd mi mph sqft cft lb lbm oz st cwt lbf N mN kN MN Pa kPa MPa GPa
    bar mbar Torr mTorr uTorr psi ksi Mpsi W mW kW VA V kV mV MS kS S mS uS Ohm kOhm MOhm C T
    G Wb F mF uF nF pF H mH uH nH J mJ kJ Nm VAs CV Ws kWh eV keV MeV cal kcal deg rad gon M
    AS pi e None True true False false""".split()
    # no-tr: end
)
MANGLE = "F180_"  # the property of a parameter whose name FreeCAD reads as a unit

FUNCTIONS = {
    "abs",
    "acos",
    "asin",
    "atan",
    "atan2",
    "cath",
    "ceil",
    "cos",
    "cosh",
    "exp",
    "floor",
    "hypot",
    "log",
    "log10",
    "mod",
    "pow",
    "round",
    "sin",
    "sinh",
    "sqrt",
    "tan",
    "tanh",
    "trunc",
    "min",
    "max",
    "sum",
    "average",
    "count",
    "stddev",
    "create",
    "list",
    "tuple",
    "vector",
    "matrix",
    "rotation",
    "placement",
    "str",
    "hiddenref",
    "href",
}
# Names a parameter cannot have: the units and constants a person types in formulas, and
# the functions. (W, H, T, h, t, s, g... are fine: see FREECAD_WORDS.)
UNIT_NAMES = {"nm", "um", "mm", "cm", "dm", "m", "km", "in", "ft", "thou", "mil", "yd", "mi"}
UNIT_NAMES |= {"deg", "rad", "gon", "kg", "min", "Pa", "pi", "PI"}
RESERVED = UNIT_NAMES | FUNCTIONS | set(parameters_logic.LOGIC) | {"ln", "random", "None", "True", "true", "False", "false"}
# What the object that holds the parameters is made of itself (its own properties and methods):
# a parameter with one of these names would hide it (2026-12-21 hunt: one called Document or
# addProperty left the design with no parameters that could be listed or changed).
OBJECT_WORDS = set(
    # no-tr: begin
    """Document ExpressionEngine FullName InList Label Label2 Name OutList PropertiesList Proxy State
    TypeId ViewObject Visibility addExtension addProperty adjustRelativeLinks clearExpression
    dumpContent dumpPropertyContent evalExpression getAllDerivedFrom getDocumentationOfProperty
    getEditorMode getElementMapVersion getEnumerationsOfProperty getGroupOfProperty
    getLinkedObject getParent getParentGeoFeatureGroup getParentGroup getPathsByOutList
    getPlacementOf getPropertyByName getPropertyStatus getPropertyTouchList getStatusString
    getSubObject getSubObjectList getSubObjects getTypeIdOfProperty getTypeOfProperty
    hasChildElement hasExtension isAttachedToDocument isDerivedFrom isElementVisible isValid
    purgeTouched recompute removeProperty renameProperty resolve resolveSubElement
    restoreContent restorePropertyContent setDocumentationOfProperty setEditorMode
    setElementVisible setExpression setGroupOfProperty setPropertyStatus supportedProperties
    touch""".split()
    # no-tr: end
)


class ParameterError(ValueError):
    pass


class UnknownName(ParameterError):
    """A formula names something that is no parameter (`.name`)."""

    def __init__(self, message, name):
        super().__init__(message)
        self.name = name


class DoubtfulNumber(ParameterError):
    """A number that can be read two ways ("1,000"), or is written like none. Never handed to
    FreeCAD's own reader: that one made 1 of it in every value box."""


class UnknownSign(ParameterError):
    """A sign no formula has, in FreeCAD's spelling either ("w!", "5 $")."""


def sorted_rows(rows, column, down=False):
    """The rows of Change Parameters sorted by a column's title as its header is clicked (names as
    a person counts: d2 before d10; values by their size, texts after the numbers)."""

    def words(text):
        found = re.split(r"(\d+)", str(text or "").casefold())
        return [(0, int(w), "") if w.isdigit() else (1, 0, w) for w in found if w]

    def key(row):
        if column == "Value":
            value = row["value"]
            return (1, 0.0, words(value)) if isinstance(value, str) else (0, float(value), [])
        said = {"Name": "name", "Unit": "unit", "Expression": "shown", "Comment": "comment"}
        return words(row[said[column]])

    return sorted(rows, key=key, reverse=down)


def check_name(name, existing=()):
    """Raise ParameterError unless `name` can be a parameter name."""
    if not name:
        raise ParameterError(tr("Give the parameter a name."))
    if not _IDENT.fullmatch(name) or "\u00b5" in name:
        raise ParameterError(
            tr("'{name}' is not a valid name: use letters, digits and _, not a digit first.", name=name)
        )
    if keyword.iskeyword(name) or name in RESERVED or name.startswith(MANGLE):
        raise ParameterError(tr("'{name}' is a unit or function name; pick another name.", name=name))
    if name in OBJECT_WORDS or name.startswith(("__", "Fission180")):
        raise ParameterError(tr("'{name}' is a word Fission 180 needs itself; pick another name.", name=name))
    if name in existing:
        raise ParameterError(tr("A parameter named '{name}' already exists.", name=name))
    return name


def prop_name(name):
    """The property that holds the parameter `name` (see FREECAD_WORDS)."""
    if name.isascii():
        return MANGLE + name if name in FREECAD_WORDS else name
    # FreeCAD's property names have no accents: "Gr\u00f6\u00dfe" is kept as F180_Gr_xf6__xdf_e
    name = unicodedata.normalize("NFC", name)
    return MANGLE + "".join(c if c.isascii() else "_x%x_" % ord(c) for c in name)


def display_name(prop):
    """The parameter's name as the person typed it, from its property's name."""
    if not prop.startswith(MANGLE):
        return prop
    return _LETTER.sub(lambda m: chr(int(m.group(1), 16)), prop[len(MANGLE) :])


_LETTER = re.compile(r"_x([0-9a-f]{2,5})_")


def _replace(expr, fn):
    """Apply fn(identifier) to identifiers that are bare names (not after '.',
    not a function call, not inside quotes)."""
    out = []
    i = 0
    while i < len(expr):
        ch = expr[i]
        if ch in "'\"":
            end = expr.find(ch, i + 1)
            end = len(expr) if end < 0 else end + 1
            out.append(expr[i:end])
            i = end
            continue
        match = _IDENT.match(expr, i)
        if match and (i == 0 or not (expr[i - 1].isalnum() or expr[i - 1] in "_.")):
            word = match.group(0)
            after = expr[match.end() :].lstrip()
            marked = i > 0 and expr[i - 1] == "\x00"  # a unit (to_freecad)
            if after.startswith("(") or after.startswith(".") or marked:
                out.append(word)  # a function call or another object's property
            else:
                out.append(fn(word))
            i = match.end()
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def to_freecad(expr, names):
    """'width * 2' -> 'Parameters.width * 2' for the given parameter names. (Names only: a
    formula a person typed goes through read(), which also gives its numbers their units.)
    `names` from parameters.user_names() also say what kind each parameter is and the
    design's units: then the numbers of a sum or a min() get their unit here too
    (`Arm_Length + 5` -> `Parameters.Arm_Length + 5 mm`), for every dialog that stores a
    formula through this function."""
    kinds = getattr(names, "kinds", None)
    spelled = {}
    dimensions = None
    if names_a_dimension(expr, names):
        dimensions = getattr(names, "dimensions", None)
    if dimensions:
        # a sketch dimension named in the formula (d6, "d6 (Sketch 2)"): its own reference
        try:
            expr, extra, spelled = with_dimensions(expr, dimensions, set(names))
            kinds = dict(kinds or {}, **extra)
        except ParameterError:
            pass  # (a name two sketches share: the value box said so; left for FreeCAD)
    if kinds is not None:
        try:
            got = read(expr, kinds, getattr(names, "unit", "mm"), None, False, spelled=spelled)
            if got.freecad:
                return held_by(got.freecad, names)
        except ParameterError:
            pass  # something only FreeCAD reads: names only, as before
    holder = names
    names = set(names)
    expr = parameters_logic.logs_plain(expr)

    def qualified(word):
        if word in spelled:
            return spelled[word]
        return "%s.%s" % (CONTAINER, prop_name(word)) if word in names else word

    unit_names = [n for n in names if _is_unit(n)]
    if not unit_names:
        return held_by(_replace(expr, qualified), holder)
    # a parameter called like a unit (m, h, s): "5 m" is still five metres
    marked = re.sub(
        r"(\d\s*)(%s)(?![A-Za-z0-9_])" % "|".join(re.escape(n) for n in unit_names),
        lambda m: m.group(1) + "\x00" + m.group(2),
        expr,
    )
    return held_by(_replace(marked, qualified).replace("\x00", ""), holder)


def held_by(expr, names):
    """A formula in FreeCAD's spelling with the parameters of the design being edited in place
    (parameters.container): they are in an object of their own (Parameters001)."""
    holder = getattr(names, "holder", None) or CONTAINER
    if holder == CONTAINER:
        return expr
    return re.sub(r"(?<![A-Za-z0-9_.])%s(?=\.)" % CONTAINER, holder, expr)


# (Parameters001: those of a design edited in place)
_FROM = re.compile(
    r"(?<![A-Za-z0-9_.])(?:<<%s>>|%s\d*)\.([A-Za-z_][A-Za-z0-9_]*)" % (CONTAINER, CONTAINER)
)
_MANGLED = re.compile(r"(?<![A-Za-z0-9_.])%s([A-Za-z_][A-Za-z0-9_]*)" % MANGLE)


def without_minus(expr):
    """`expr` without the minus in front of all of it ("-(Parameters.W * 2)" or "-Parameters.W"),
    which a dimension measured leftwards, downwards or clockwise carries (sketch_mode); an
    expression whose minus belongs to its first part ("-2 mm + Parameters.W") as it is."""
    text = str(expr).strip()
    if not text.startswith("-"):
        return text
    body = text[1:].strip()
    if body.startswith("("):
        depth = 0
        for i, ch in enumerate(body):
            depth += {"(": 1, ")": -1}.get(ch, 0)
            if depth == 0:
                return body[1:-1].strip() if i == len(body) - 1 else text
        return text
    return text if re.search(r"[-+*/^%() ]", body) else body


def from_freecad(expr, owner=None):
    """'Parameters.width * 2' -> 'width * 2' (what the user typed); a sketch dimension's
    reference ('Sketch.Constraints[4]') -> its name ('d6', 'd6 (Sketch 2)') when the design
    side told how (set_reference_namer). `owner`: the name of the object that holds the
    formula (a sketch's formula names its own dimensions 'Constraints[4]')."""
    return parameters_logic.shown(_named_from_freecad(expr, owner), lambda t: _Parser(t).parse())


def _named_from_freecad(expr, owner=None):
    """from_freecad() but for the functions FreeCAD spells another way."""
    text = _MANGLED.sub(lambda m: display_name(m.group(0)), _FROM.sub(lambda m: display_name(m.group(1)), expr))
    namer = _NAMER.get("fn")
    if namer is None:
        return text
    text = _step_sizes_named(text)
    if "Constraints" not in text:
        return text

    def named(match, holder=None):
        index = match.group(3)
        try:
            name = namer(
                holder or match.group(1) or match.group(2),
                int(index) if index is not None else match.group(4),
            )
        except Exception:
            name = None
        return name or match.group(0)

    def sized(match):  # (a leftward dimension's size: parameters.dimension_entries)
        ref = match.group(1)
        found = _CONSTRAINT_REF.fullmatch(ref)
        name = named(found) if found else ref
        if name == ref and owner:
            found = _OWN_REF.fullmatch(ref)
            name = named(found, owner) if found else ref
        return match.group(0) if name == ref else name

    text = _SIZE_OF.sub(sized, text)
    text = _CONSTRAINT_REF.sub(named, text)
    if owner:
        text = _OWN_REF.sub(lambda m: named(m, owner), text)
    return text


def _step_sizes_named(text):
    """'Pad.Length * 2' -> 'd7 * 2': a step's size by its model parameter name, when the
    design side tells it (set_reference_namer)."""
    namer = _NAMER.get("fn")
    if namer is None or "." not in text:
        return text

    def named(match):
        try:
            name = namer(match.group(1) or match.group(2), (".", match.group(3)))
        except Exception:
            name = None
        return name or match.group(0)

    return _STEP_REF.sub(named, text)


# Another sketch's dimension in a formula, as FreeCAD writes it: Sketch.Constraints[4],
# <<Sketch 2>>.Constraints[4], Sketch.Constraints.Width
_CONSTRAINT_REF = re.compile(
    r"(?<![A-Za-z0-9_.])(?:<<([^<>]+)>>|([A-Za-z_][A-Za-z0-9_]*))\.Constraints"
    r"(?:\[(\d+)\]|\.([A-Za-z_][A-Za-z0-9_]*))"
)
# A step's size in a formula: Pad.Length, <<Offset Plane>>.AttachmentOffset.Base.z
_STEP_REF = re.compile(
    r"(?<![A-Za-z0-9_.])(?:<<([^<>]+)>>|([A-Za-z_][A-Za-z0-9_]*))"
    r"\.([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)(?![A-Za-z0-9_(\[.])"
)
# ...and a sketch's own, in its own formulas: Constraints[4], .Constraints[4]
_OWN_REF = re.compile(
    r"(?<![A-Za-z0-9_.>])()()\.?Constraints(?:\[(\d+)\]|\.([A-Za-z_][A-Za-z0-9_]*))"
)
# ...and the size of one that measures leftwards, downwards or clockwise: abs(Constraints[4])
_SIZE_OF = re.compile(r"(?<![A-Za-z0-9_.])abs\(\s*([^()]*?Constraints[^()]*?)\s*\)")
_NAMER = {"fn": None}


def set_reference_namer(fn):
    """fn(object name or label, constraint index or name) -> the name to show, or None
    (parameters.py tells how its design names its dimensions)."""
    _NAMER["fn"] = fn


# -- sketch dimensions named in a formula ----------------------------------------------------------
# A dimension's name (d6, or the name it was given) stands for its sketch's constraint
# (Sketch.Constraints[4] in FreeCAD, which renumbers it when a constraint before it goes). Old
# sketches can share a name: then only "d6 (Sketch 2)" says which.
_QUALIFIED = re.compile(r"(?<![A-Za-z0-9_.])([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*([^()]*?)\s*\)")
_D_NAME = re.compile(r"(?<![A-Za-z0-9_.])d\d+(?![A-Za-z0-9_])")
_WORD = re.compile(r"(?<![\w.])[^\W\d]\w*")


def names_a_dimension(text, known=None):
    """Can the formula name a sketch dimension: a d-number (d6), or (with `known`, the
    parameters' names) a word that is no parameter, unit, function or constant (a dimension
    that was given a name)? Only then are the dimensions looked up."""
    if _D_NAME.search(text or ""):
        return True
    if known is None:
        return False
    known = set(known)
    for word in _WORD.findall(text or ""):
        if word in known or word in FUNCTIONS or word in CONSTANTS or word in UNIT_NAMES:
            continue
        if _is_unit(word):
            continue
        return True
    return False


def either(names):
    """"d6 (Sketch 1) or d6 (Sketch 2)"."""
    said = ""
    for name in names:
        said = tr("{names} or {last}", names=said, last=name) if said else name
    return said


def with_dimensions(text, dimensions, own=()):
    """(text, {name: kind}, {name: FreeCAD spelling}) for a formula that may name sketch
    dimensions. `dimensions`: [{"name", "where": [what qualifies it], "kind", "spelled",
    "ambiguous"}] (parameters.dimension_entries); `own`: the user parameters' names (they
    win over a dimension of the same name). "d6 (Sketch 2)" becomes a name of its own; a
    bare name two sketches share is refused with a sentence."""
    kinds, spelled = {}, {}
    by_name = {}
    for entry in dimensions:
        by_name.setdefault(entry["name"], []).append(entry)
    own = set(own)

    def qualify(match):
        name, where = match.group(1), match.group(2)
        found = by_name.get(name, [])
        for entry in found:
            if where in entry["where"]:
                token = "F180dim_%s" % re.sub(r"\W", "_", entry["spelled"])
                kinds[token] = entry["kind"]
                spelled[token] = entry["spelled"]
                return token
        if found and name not in FUNCTIONS:
            raise ParameterError(
                tr(
                    "{name} is not a dimension of {where}: type {choices}.",
                    name=name,
                    where=where,
                    choices=either("%s (%s)" % (name, e["where"][0]) for e in found),
                )
            )
        return match.group(0)

    text = _QUALIFIED.sub(qualify, text)
    for name in sorted(set(_WORD.findall(text)) & set(by_name)):
        entries = by_name[name]
        if name in own:
            continue
        if len(entries) > 1:
            choices = either("%s (%s)" % (name, e["where"][0]) for e in entries)
            raise ParameterError(
                trn(
                    "{name} is the name of a dimension in {n} sketch: type {choices}.",
                    "{name} is the name of a dimension in {n} sketches: type {choices}.",
                    len(entries), name=name, choices=choices,
                )
            )
        kinds[name] = entries[0]["kind"]
        spelled[name] = entries[0]["spelled"]
    return text, kinds, spelled


UNITS = {"mm": "App::PropertyDistance", "deg": "App::PropertyAngle", "": "App::PropertyFloat"}
# The units a user parameter can be given (Fusion's Unit list, the ones a design uses) ->
# what kind of value it is. A length is kept in an App::PropertyDistance (it may be negative:
# FreeCAD holds an App::PropertyLength at 0 or more, bug 4 of the book parity report).
PARAMETER_UNITS = {
    "mm": "length",
    "cm": "length",
    "m": "length",
    "in": "length",
    "ft": "length",
    "deg": "angle",
    "rad": "angle",
    "": "number",
}
KIND_TYPES = {
    "length": "App::PropertyDistance",
    "angle": "App::PropertyAngle",
    "number": "App::PropertyFloat",
}
# what a field's unit ("mm", "deg", "") or a kind name means
KIND_OF = {"mm": "length", "deg": "angle", "": "number", None: None}
KIND_OF.update({k: k for k in ("length", "angle", "number")})
KIND_WORDS = {"length": tr("a length"), "angle": tr("an angle"), "number": tr("a number without a unit")}
KIND_EXAMPLES = {"length": "25", "angle": "30", "number": "3"}


def other_kind(text, found, wanted):
    """What to say when `text` is `found` ("an angle") and the box takes a `wanted` ("length")."""
    said = {"text": text, "found": found, "example": KIND_EXAMPLES[wanted]}
    if wanted == "length":
        return tr("'{text}' is {found}, not a length. Type a length, for example {example}.", **said)
    if wanted == "angle":
        return tr("'{text}' is {found}, not an angle. Type an angle, for example {example}.", **said)
    return tr(
        "'{text}' is {found}, not a number without a unit. Type a number without a unit, for example {example}.",
        **said,
    )


def property_type(unit):
    """The property type of a new parameter with this unit (see PARAMETER_UNITS)."""
    if unit not in PARAMETER_UNITS:
        raise ParameterError(
            tr("Unit must be one of: mm, cm, m, in, ft, deg, rad, or empty (no unit).")
        )
    return KIND_TYPES[PARAMETER_UNITS[unit]]


def kind_of_type(type_id):
    """'length' / 'angle' / 'number' for a parameter property's type."""
    if type_id in ("App::PropertyLength", "App::PropertyDistance"):
        return "length"
    if type_id == "App::PropertyAngle":
        return "angle"
    return "number"


def unit_of(type_id):
    """The base unit of a parameter property ("mm", "deg" or "")."""
    return {"length": "mm", "angle": "deg", "number": ""}[kind_of_type(type_id)]


def per_unit(unit):
    """How many mm (or degrees) one of `unit` is; 1 for no unit."""
    if unit in LENGTH_UNITS:
        return LENGTH_UNITS[unit]
    return ANGLE_UNITS.get(unit, 1.0)


# -- reading what a person typed -----------------------------------------------------------------
class _Token:
    __slots__ = ("kind", "text", "start", "end")

    def __init__(self, kind, text, start, end):
        self.kind, self.text, self.start, self.end = kind, text, start, end

    def __repr__(self):
        return "%s(%r)" % (self.kind, self.text)


_NUMBER = re.compile(r"(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?")
_NUMBER_COMMA = re.compile(r"(\d+,\d+|,\d+)([eE][-+]?\d+)?")
# "1,000", "12,500": one comma before exactly three digits
_THOUSANDS = re.compile(r"[1-9]\d{0,2},\d{3}(?![\d.,])")
# (their one argument has no comma to separate anything: "sqrt(2,5)" is the root of two and a half)
_ONE_ARGUMENT = {
    "abs", "acos", "asin", "atan", "ceil", "cos", "cosh", "exp", "floor", "ln", "log", "log10", "not", "round",
    "sign", "sin", "sinh", "sqrt", "tan", "tanh", "trunc",
}  # fmt: skip
_OPS = ("==", "!=", "<=", ">=", "<", ">", "+", "-", "*", "/", "^", "%", "(", ")", ";", ",")
_OPS += ("?", ":", ".", "[", "]")
_UNIT_SIGNS = ("µm", "°", '"', "'")
_NOT_UNITS = ("pi", "e", "None", "True", "true", "False", "false")


def _is_unit(word):
    return word in FREECAD_WORDS and word not in _NOT_UNITS


def _refuse_thousands(text, i):
    """"1,000" was read as 1 without a word, a thousandth of what was meant (2026-12-21 hunt):
    refused in every box, whatever the computer's language (typed_number)."""
    match = _THOUSANDS.match(text, i)
    if match is not None:
        raise DoubtfulNumber(typed_number.doubt(match.group(0)))
    spaced = typed_number.SPACED.match(text, i)
    if spaced is not None:
        raise DoubtfulNumber(typed_number.spaced(spaced.group(0)))


def _tokens(text):
    """The tokens of a formula. A comma between digits is a decimal comma, as FreeCAD reads
    it ("2,5"), unless it separates the arguments of a function written without ';'
    (`max(10,20)` is two numbers; FreeCAD read 10.20)."""
    out = []
    i = 0
    n = len(text)
    calls = []  # for each open bracket: True when it is a function's of several values, and has no ';'
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if text.startswith("<<", i):
            end = text.find(">>", i + 2)
            if end < 0:
                raise ParameterError(tr("The text after << is never closed with >>."))
            out.append(_Token("string", text[i : end + 2], i, end + 2))
            i = end + 2
            continue
        match = _IDENT.match(text, i)
        if match:
            out.append(_Token("name", match.group(0), i, match.end()))
            i = match.end()
            continue
        match = None
        if not (calls and calls[-1]):
            _refuse_thousands(text, i)
            match = typed_number.GROUPED.match(text, i) or _NUMBER_COMMA.match(text, i)
        match = match or _NUMBER.match(text, i)
        if match and not (calls and calls[-1]) and re.match(r"[.,]\d", text[match.end() :]):
            raise DoubtfulNumber(tr("'{text}' is not a number.", text=text.strip()))  # ("1,5,5", "1.5,5")
        if match:
            out.append(_Token("number", match.group(0), i, match.end()))
            i = match.end()
            continue
        for sign in _UNIT_SIGNS:
            if text.startswith(sign, i):
                out.append(_Token("name", sign, i, i + len(sign)))
                i += len(sign)
                break
        else:
            for op in _OPS:
                if text.startswith(op, i):
                    if op == "(":
                        is_call = bool(out) and out[-1].kind == "name"
                        several = is_call and out[-1].text not in _ONE_ARGUMENT
                        calls.append(several and not _has_semicolon(text, i))
                        if calls[-1]:
                            _refuse_mixed_commas(text, i)
                    elif op == ")" and calls:
                        calls.pop()
                    out.append(_Token("op", op, i, i + len(op)))
                    i += len(op)
                    break
            else:
                if ch == "=":
                    raise ParameterError(
                        tr("'=' can only start a formula or follow a new parameter's name "
                        "(Name = value).")
                    )
                # ('#' is FreeCAD's: another design's object, Design#Pad.Length)
                kind = ParameterError if ch == "#" else UnknownSign
                raise kind(tr("'{sign}' cannot be part of a value.", sign=ch))
    return out


def _refuse_mixed_commas(text, open_at):
    """"max(2,5, 3)": 2.5 and 3 for one person, 2, 5 and 3 for the next (it gave 5 without a word)."""
    level, close, spots = 0, len(text), []
    for j in range(open_at, len(text)):
        level += (text[j] == "(") - (text[j] == ")")
        if level == 0:
            close = j
            break
        if text[j] == "," and level == 1:
            spots.append(re.match(r"\d,\d", text[j - 1 : j + 2]) is not None)
    if len(set(spots)) > 1:
        raise DoubtfulNumber(
            tr("The commas in '{formula}' can be decimal signs or separate the values: write ; between the values, "
            "for example max(2.5; 3).", formula=text[open_at + 1 : close].strip())
        )


def _has_semicolon(text, open_at):
    """True when the bracket opened at `open_at` holds a ';' at its own level (then a comma
    between digits is a decimal comma)."""
    level = 0
    for j in range(open_at, len(text)):
        c = text[j]
        if c == "(":
            level += 1
        elif c == ")":
            level -= 1
            if level == 0:
                return False
        elif c == ";" and level == 1:
            return True
    return False


class _Node:
    """A piece of a formula: kind, where it is in the text, and its parts."""

    __slots__ = ("kind", "start", "end", "op", "parts", "name", "unit", "dim", "text")

    def __init__(self, kind, start, end, op=None, parts=(), name=None, unit=None, text=None):
        self.kind, self.start, self.end = kind, start, end
        self.op, self.parts, self.name, self.unit, self.text = op, list(parts), name, unit, text
        self.dim = None


class _Parser:
    def __init__(self, text):
        self.text = text
        self.tokens = _tokens(text)
        self.pos = 0

    def peek(self, offset=0):
        i = self.pos + offset
        return self.tokens[i] if i < len(self.tokens) else None

    def at(self, *ops):
        tok = self.peek()
        return tok is not None and tok.kind == "op" and tok.text in ops

    def take(self):
        tok = self.peek()
        self.pos += 1
        return tok

    def expect(self, op):
        if not self.at(op):
            tok = self.peek()
            text = self.text.strip()
            raise ParameterError(
                tr("'{text}' is not a value: '{sign}' is missing before the end.", text=text, sign=op)
                if tok is None
                else tr("'{text}' is not a value: '{sign}' is missing before '{next}'.", text=text, sign=op, next=tok.text)
            )
        return self.take()

    def parse(self):
        if not self.tokens:
            raise ParameterError(tr("Type a value."))
        node = self.cond()
        tok = self.peek()
        if tok is not None:
            if tok.kind == "name" and not _is_unit(tok.text):
                raise ParameterError(
                    tr(
                        "'{text}' is not a value: something is missing before '{name}' (a * or a +?).",
                        text=self.text.strip(),
                        name=tok.text,
                    )
                )
            raise ParameterError(
                tr("'{text}' is not a value: '{sign}' does not belong there.", text=self.text.strip(), sign=tok.text)
            )
        return node

    def cond(self):
        node = self.compare()
        if self.at("?"):
            self.take()
            yes = self.cond()
            self.expect(":")
            no = self.cond()
            node = _Node("cond", node.start, no.end, parts=[node, yes, no])
        return node

    def compare(self):
        node = self.add()
        while self.at("==", "!=", "<=", ">=", "<", ">"):
            op = self.take().text
            right = self.add()
            node = _Node("compare", node.start, right.end, op=op, parts=[node, right])
        return node

    def add(self):
        node = self.mul()
        while self.at("+", "-"):
            op = self.take().text
            right = self.mul()
            node = _Node("bin", node.start, right.end, op=op, parts=[node, right])
        return node

    def mul(self):
        node = self.unary()
        while self.at("*", "/", "%"):
            op = self.take().text
            right = self.unary()
            node = _Node("bin", node.start, right.end, op=op, parts=[node, right])
        return node

    def unary(self):
        if self.at("-", "+"):
            tok = self.take()
            child = self.unary()
            return _Node("unary", tok.start, child.end, op=tok.text, parts=[child])
        return self.power()

    def power(self):
        node = self.primary()
        if self.at("^"):
            self.take()
            right = self.unary()
            node = _Node("bin", node.start, right.end, op="^", parts=[node, right])
        return node

    def primary(self):
        tok = self.peek()
        if tok is None:
            raise ParameterError(tr("'{text}' is not a value: it ends too early.", text=self.text.strip()))
        if tok.kind == "number":
            self.take()
            node = _Node("number", tok.start, tok.end, text=tok.text)
            unit = self.peek()
            if unit is not None and unit.kind == "name" and _unit_here(unit, self.peek(1)):
                self.take()
                node.unit = unit.text
                node.end = unit.end
                if self.at("^") and self.peek(1) is not None and self.peek(1).kind == "number":
                    self.take()
                    power = self.take()
                    node.op = power.text  # the unit's power ("mm^2")
                    node.end = power.end
            return node
        if tok.kind == "string":
            self.take()
            return self.reference(tok.start)
        if tok.kind == "name":
            self.take()
            if self.at("("):
                self.take()
                args = []
                if not self.at(")"):
                    args.append(self.cond())
                    while self.at(";", ","):
                        self.take()
                        args.append(self.cond())
                close = self.expect(")")
                return _Node("call", tok.start, close.end, name=tok.text, parts=args)
            if self.at(".") or self.at("["):
                return self.reference(tok.start, tok.text)
            return _Node("name", tok.start, tok.end, name=tok.text)
        if tok.kind == "op" and tok.text == "(":
            self.take()
            inner = self.cond()
            close = self.expect(")")
            return _Node("paren", tok.start, close.end, parts=[inner])
        raise ParameterError(
            tr("'{text}' is not a value: '{sign}' does not belong there.", text=self.text.strip(), sign=tok.text)
        )

    def reference(self, start, first=None):
        """Another object's property (Sketch.Constraints.width, Pad.Length, <<Label>>.x,
        Sketch.Constraints[3]): left as it is. `Parameters.name` is the parameter."""
        end = self.tokens[self.pos - 1].end
        names = [first] if first else []
        while self.at(".", "["):
            tok = self.take()
            if tok.text == ".":
                part = self.peek()
                if part is None or part.kind not in ("name", "number"):
                    raise ParameterError(tr("'{text}' is not a value.", text=self.text.strip()))
                self.take()
                names.append(part.text)
                end = part.end
            else:
                level = 1
                while level and self.peek() is not None:
                    part = self.take()
                    if part.text == "[":
                        level += 1
                    elif part.text == "]":
                        level -= 1
                    end = part.end
                names.append("[]")
        if first and re.fullmatch(CONTAINER + r"\d*", first) and len(names) == 2 and names[1] != "[]":
            node = _Node("name", start, end, name=display_name(names[1]))
            node.op = "qualified"  # already in FreeCAD's spelling
            return node
        return _Node("ref", start, end)


def _unit_here(tok, after):
    """A name right after a number is its unit ("5 mm", '5 "'), unless it is a function."""
    if after is not None and after.kind == "op" and after.text == "(":
        return False
    return _is_unit(tok.text) or tok.text in _UNIT_SIGNS


def _dim_of_unit(unit):
    if unit in LENGTH_UNITS:
        return (1, 0)
    if unit in ANGLE_UNITS:
        return (0, 1)
    return None


NONE = (0, 0)
LENGTH = (1, 0)
ANGLE = (0, 1)
_KIND_DIM = {"length": LENGTH, "angle": ANGLE, "number": NONE}
_DIM_WORDS = {LENGTH: tr("a length"), ANGLE: tr("an angle"), NONE: tr("a number without a unit")}
_SAME_UNIT = {"min", "max", "hypot", "cath", "atan2", "mod"}  # arguments of one kind
_KEEP = {"abs", "round", "ceil", "floor", "trunc"}  # the result is of the argument's kind
_PLAIN = {"sin", "cos", "tan", "sinh", "cosh", "tanh", "exp", "log", "log10"}
_ANGLE = {"asin", "acos", "atan", "atan2"}
CONSTANTS = {"pi", "e", "PI"}


class _Reader:
    """Works out what kind of value each piece of a formula is and where a unit is missing."""

    def __init__(self, text, params, unit, strict=True, resolve=None, angle_unit="deg"):
        self.text = text
        self.params = params  # {name: "length" / "angle" / "number" / None}
        self.unit = unit  # the design's length unit
        self.angle_unit = angle_unit  # what an angle without a unit is in
        self.strict = strict
        self.resolve = resolve  # what kind another object's property is ("Pad.Length")
        self.edits = []  # (position, order, text to insert)
        self.swaps = []  # (start, end, text): a piece written another way for FreeCAD
        self.used = []  # the parameters the formula names

    # -- kinds --------------------------------------------------------------------------------
    def dim(self, node):
        node.dim = self._dim(node)
        return node.dim

    def _dim(self, node):
        kind = node.kind
        if kind == "number":
            plain = typed_number.dotted(node.text)
            if plain != node.text:
                end = node.start + len(node.text)
                self.swaps.append((node.start, end, plain))
            if node.unit is None:
                return NONE
            base = _dim_of_unit(node.unit)
            if base is None:
                return None
            power = 1
            if node.op:
                try:
                    power = int(node.op)
                except ValueError:
                    return None
            return (base[0] * power, base[1] * power)
        if kind == "name":
            return self._name(node)
        if kind == "ref":
            if self.resolve is None:
                return None
            try:
                return _KIND_DIM.get(self.resolve(self.text[node.start : node.end]))
            except Exception:
                return None
        if kind in ("paren", "unary"):
            return self.dim(node.parts[0])
        if kind == "bin":
            return self._bin(node)
        if kind == "compare":
            self._same(node.parts, "compares")
            return NONE
        if kind == "cond":
            self.dim(node.parts[0])
            return self._same(node.parts[1:], "chooses between")  # no-tr
        if kind == "call":
            return self._call(node)
        return None

    def _name(self, node):
        name = node.name
        if name in self.params:
            if name not in self.used:
                self.used.append(name)
            target = getattr(self, "spelled", {}).get(name)
            if target is None:
                target = "%s.%s" % (CONTAINER, prop_name(name))
            self.swaps.append((node.start, node.end, target))
            return _KIND_DIM.get(self.params[name])
        if node.op == "qualified":
            raise UnknownName(self._unknown(name), name)
        if name in CONSTANTS:
            if name == "PI":
                self.swaps.append((node.start, node.end, "pi"))
            return NONE
        if _is_unit(name) or name in _UNIT_SIGNS:
            return _dim_of_unit(name)  # a unit on its own: one of it
        if name in ("True", "true", "False", "false"):
            return NONE
        if not self.strict:
            return None
        raise UnknownName(self._unknown(name), name)

    def _unknown(self, name):
        close = difflib.get_close_matches(name, list(self.params), n=1, cutoff=0.6)
        if not close:
            lowered = {p.lower(): p for p in self.params}
            if name.lower() in lowered:
                close = [lowered[name.lower()]]
        said = [tr("There is no parameter named '{name}'.", name=name)]
        if close:
            said.append(tr("Did you mean {name}?", name=close[0]))
        return tjoin(" ", said)

    def _bin(self, node):
        left, right = node.parts
        op = node.op
        if op in ("+", "-"):
            return self._same(node.parts, "adds" if op == "+" else "subtracts")
        a, b = self.dim(left), self.dim(right)
        if op == "*":
            return None if a is None or b is None else (a[0] + b[0], a[1] + b[1])
        if op == "/":
            return None if a is None or b is None else (a[0] - b[0], a[1] - b[1])
        if op == "%":
            return a
        if op == "^":
            if a == NONE:
                return NONE
            power = _whole_number(right)
            if a is None or power is None:
                return None
            return (a[0] * power, a[1] * power)
        return None

    def _same(self, nodes, verb):
        """Pieces that must be of one kind (the sides of a +, the arguments of min): the
        ones without a unit take the kind of the others. Returns that kind."""
        dims = [self.dim(n) for n in nodes]
        known = [d for d in dims if d is not None and d != NONE]
        if not known:
            return None if any(d is None for d in dims) else NONE
        want = known[0]
        for d in known:
            if d != want:
                raise ParameterError(
                    self._two_kinds(
                        verb,
                        text=self.text.strip(),
                        first=_DIM_WORDS.get(want, tr("a value with one unit")),
                        second=_DIM_WORDS.get(d, tr("a value with another unit")),
                    )
                )
        if want in (LENGTH, ANGLE):
            for node, d in zip(nodes, dims):
                if d == NONE:
                    self.coerce(node, want)
        return want

    @staticmethod
    def _two_kinds(verb, **said):
        if verb == "adds":
            return tr("'{text}' adds {first} and {second}: give both the same kind of unit.", **said)
        if verb == "subtracts":
            return tr("'{text}' subtracts {first} and {second}: give both the same kind of unit.", **said)
        if verb == "chooses between":
            return tr("'{text}' chooses between {first} and {second}: give both the same kind of unit.", **said)
        if verb == "combines":
            return tr("'{text}' combines {first} and {second}: give both the same kind of unit.", **said)
        return tr("'{text}' compares {first} and {second}: give both the same kind of unit.", **said)

    def _call(self, node):
        name = node.name
        args = node.parts
        if name == "ln":  # the natural logarithm, as Fusion and Inventor spell it
            self.swaps.append((node.start, node.start + 2, "log"))
            name = "log"
        elif name == "log":  # (FreeCAD's log is the natural one: log(100) gave 4.605)
            self.swaps.append((node.start, node.start + 3, "log10"))
        if name in _SAME_UNIT:
            want = self._same(args, "compares" if name in ("min", "max") else "combines")
            return ANGLE if name == "atan2" else want
        dims = [self.dim(a) for a in args]
        if name in _KEEP:
            return dims[0] if dims else None
        if name in _PLAIN:
            return NONE
        if name in _ANGLE:
            return ANGLE
        if name == "sqrt":
            d = dims[0] if dims else None
            if d is None or d[0] % 2 or d[1] % 2:
                return None
            return (d[0] // 2, d[1] // 2)
        if name == "pow" and len(args) == 2:
            if dims[0] == NONE:
                return NONE
            power = _whole_number(args[1])
            if dims[0] is None or power is None:
                return None
            return (dims[0][0] * power, dims[0][1] * power)
        if name not in FUNCTIONS and self.strict:
            raise ParameterError(
                tr("'{name}' is not a function Fission 180 knows (if, min, max, abs, round, sqrt, sin...).", name=name)
            )
        return None

    # -- giving a piece without a unit its unit ---------------------------------------------------
    def unit_text(self, dim):
        return self.unit if dim == LENGTH else self.angle_unit

    def _insert(self, pos, text):
        self.edits.append((pos, len(self.edits), text))

    def literal(self, node):
        """True when `node` can take a unit on one of its own numbers."""
        kind = node.kind
        if kind == "number":
            return node.unit is None
        if kind in ("unary", "paren"):
            return self.literal(node.parts[0])
        if kind == "bin":
            left, right = node.parts
            if node.op in ("+", "-"):
                return self.literal(left) and self.literal(right)
            if node.op == "*":
                return self.literal(left) or self.literal(right)
            if node.op == "/":
                return self.literal(left)
            return False
        if kind == "cond":
            return self.literal(node.parts[1]) and self.literal(node.parts[2])
        if kind == "call":
            return (
                node.name in (_SAME_UNIT | _KEEP) - {"atan2", "mod"}
                and bool(node.parts)
                and all(self.literal(a) for a in node.parts)
            )
        return False

    def coerce(self, node, dim):
        """Make the piece `node` (no unit so far) a length or an angle."""
        unit = self.unit_text(dim)
        node.dim = dim
        if not self.literal(node):
            self._wrap(node, unit)
            return
        kind = node.kind
        if kind == "number":
            self._insert(node.end, " " + unit)
        elif kind in ("unary", "paren"):
            self.coerce(node.parts[0], dim)
        elif kind == "bin":
            left, right = node.parts
            if node.op in ("+", "-"):
                self.coerce(left, dim)
                self.coerce(right, dim)
            elif node.op == "*":
                self.coerce(left if self.literal(left) else right, dim)
            else:
                self.coerce(left, dim)
        elif kind == "cond":
            self.coerce(node.parts[1], dim)
            self.coerce(node.parts[2], dim)
        elif kind == "call":
            for arg in node.parts:
                self.coerce(arg, dim)

    def _wrap(self, node, unit):
        """`Count` -> `Count * 1 mm`, as Fusion writes a number used as a length."""
        if node.kind in ("name", "call", "paren", "number", "ref"):
            self._insert(node.end, " * 1 " + unit)
        else:
            self._insert(node.start, "(")
            self._insert(node.end, ") * 1 " + unit)

    # -- the result -----------------------------------------------------------------------------
    def freecad(self):
        """The formula in FreeCAD's spelling, with the units added."""
        text = self.text
        # (position, 0 for an insert / 1 for a swap, order, end, new text): at one position
        # what is added after a piece comes before the swap of the piece that starts there
        marks = [(start, 1, 0, end, new) for start, end, new in self.swaps]
        marks += [(pos, 0, order, pos, new) for pos, order, new in self.edits]
        out = []
        last = 0
        for start, _swap, _order, end, new in sorted(marks, key=lambda m: m[:3]):
            if start < last:
                continue
            out.append(text[last:start])
            out.append(new)
            last = end
        out.append(text[last:])
        return _separators("".join(out))


def _separators(text):
    """Arguments separated the way FreeCAD reads them everywhere: ';'."""
    try:
        tokens = _tokens(text)
    except ParameterError:
        return text
    out = []
    last = 0
    for tok in tokens:
        if tok.kind == "op" and tok.text == ",":
            out.append(text[last : tok.start])
            out.append(";")
            last = tok.end
    out.append(text[last:])
    return "".join(out)


def _whole_number(node):
    while node.kind == "paren":
        node = node.parts[0]
    if node.kind == "number" and node.unit is None:
        try:
            value = float(typed_number.dotted(node.text))
        except ValueError:
            return None
        return int(value) if value == int(value) else None
    return None


class Read:
    """What a person typed in a value box, understood (read())."""

    def __init__(self):
        self.plain = False  # one number ("25", "-2.5 mm", "1 in"): a value, no formula
        self.value = None  # the plain number's value (mm, degrees or a number)
        self.freecad = ""  # the formula in FreeCAD's spelling ("Parameters.w + 5 mm")
        self.formula = ""  # the formula as shown to the person ("w + 5 mm")
        self.kind = None  # "length" / "angle" / "number" / None (not known before computing)
        self.names = []  # the parameters it names

    def __repr__(self):
        return "Read(plain=%r, value=%r, formula=%r, kind=%r)" % (  # no-tr
            self.plain,
            self.value,
            self.formula,
            self.kind,
        )


_DIM_KIND = {LENGTH: "length", ANGLE: "angle", NONE: "number"}
_ASSIGN = re.compile(r"^\s*([^\W\d]\w*)\s*=(?!=)\s*(.*)$", re.S)


def split_assignment(text):
    """'Thickness = -2.5 mm' -> ('Thickness', '-2.5 mm'): Fusion's way to make a parameter
    while typing a value. (None, text without a leading '=') when it is no assignment."""
    text = typed_number.western(text).strip()
    while text.startswith("=") and not text.startswith("=="):
        text = text[1:].strip()  # ("=Width = 5": a leading = means "a formula follows")
    match = _ASSIGN.match(text)
    if match:
        return match.group(1), match.group(2).strip()
    return None, text


_UNIT_AFTER = r"""(?=\s*(?:"|'|(?:in|inch|inches|ft|foot|feet|mm|cm|m|um|thou|mil)(?![A-Za-z0-9_])))"""
_MIXED = re.compile(r"(?<![\w.)])(\d+)\s+(\d+)\s*/\s*(\d+)(?![\w.(])")
_FRACTION_UNIT = re.compile(r"(?<![\w.)/])(\d+)\s*/\s*(\d+)" + _UNIT_AFTER)


def _number(value):
    text = repr(float(value))
    return text[:-2] if text.endswith(".0") else text


# What a web page, a drawing or a phone's keyboard writes instead of the plain signs
_SIGNS = {
    "\u2212": "-", "\u2013": "-", "\u2014": "-", "\u00d7": "*", "\u00f7": "/", "\u00ba": "\u00b0",
    "\u201c": '"', "\u201d": '"', "\u2033": '"', "\u2018": "'", "\u2019": "'", "\u2032": "'",
    "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u03bc": "\u00b5",
}  # fmt: skip
_SIGNS = {ord(sign): plain for sign, plain in _SIGNS.items()}
_FRACTION_SIGNS = {
    "\u00bd": "1/2", "\u00bc": "1/4", "\u00be": "3/4", "\u2153": "1/3", "\u2154": "2/3",
    "\u215b": "1/8", "\u215c": "3/8", "\u215d": "5/8", "\u215e": "7/8",
}  # fmt: skip
_FRACTION_SIGN = re.compile(r"(?<![\w.)])(\d*)\s*([%s])(?![\w(])" % "".join(_FRACTION_SIGNS))
_UNIT_IN_WORDS = {
    "inch": "in", "inches": "in", "foot": "ft", "feet": "ft", "micron": "um", "microns": "um", "degree": "deg", "degrees": "deg",
    "millimeter": "mm", "millimeters": "mm", "millimetre": "mm", "millimetres": "mm",
    "centimeter": "cm", "centimeters": "cm", "centimetre": "cm", "centimetres": "cm",
}  # fmt: skip
_WORDED = re.compile(
    r"(?<![\w.])(\d+(?:[.,]\d*)?|[.,]\d+)(\s*)(%s)(?![A-Za-z0-9_])(?!\s*\()"
    % "|".join(sorted(_UNIT_IN_WORDS, key=len, reverse=True))
)
_FEET_INCHES = re.compile(
    r"""(?<![\w.,)])(\d+(?:[.,]\d+)?)\s*(?:'|ft(?![A-Za-z0-9_]))\s*"""
    r"""(\d+(?:[.,]\d+)?)\s*(?:"|in(?![A-Za-z0-9_]))"""
)


def _as_typed_by_people(text):
    """The plain signs for the ones pasted from a web page or a drawing (a minus, a times, an
    inch mark, "1\u00bd"), and a unit written out after a number ("5 inches")."""
    text = typed_number.western(unicodedata.normalize("NFC", text)).translate(_SIGNS)

    def fraction(match):
        top, bottom = _FRACTION_SIGNS[match.group(2)].split("/")
        return _number(int(match.group(1) or 0) + int(top) / float(bottom))

    text = _FRACTION_SIGN.sub(fraction, text)
    return _WORDED.sub(lambda m: m.group(1) + m.group(2) + _UNIT_IN_WORDS[m.group(3)], text)


def fractions(text):
    """What a person typed, its signs and unit words made plain (_as_typed_by_people), and
    feet with inches ("5' 6 1/2\\"") one length in inches. Fractions as an inch design types them, made numbers: a mixed number ("1 1/2",
    "1 3/8 in") and a fraction with a unit after it ("3/4 in", where the unit belongs to the
    whole fraction, not to the 4). Other fractions ("1/2", "Width/2") stay divisions."""

    def mixed(match):
        whole, top, bottom = (int(g) for g in match.groups())
        return _number(whole + top / float(bottom)) if bottom else match.group(0)

    def simple(match):
        top, bottom = (int(g) for g in match.groups())
        return _number(top / float(bottom)) if bottom else match.group(0)

    if "<<" in text:  # (another object's label: left as it is)
        return _FRACTION_UNIT.sub(simple, _MIXED.sub(mixed, text))
    text = _FRACTION_UNIT.sub(simple, _MIXED.sub(mixed, _as_typed_by_people(text)))
    return _FEET_INCHES.sub(
        lambda m: _number(typed_number.number(m.group(1)) * 12 + typed_number.number(m.group(2))) + " in", text
    )


_BRACKET_UNIT = re.compile(r"\)\s*(µm|[A-Za-z]+|°|\"|'(?!'))(?!\s*\()")


def _bracket_units(text):
    """A unit after a bracket is the unit of all of it: "2*(3 + 4) mm" is 14 mm."""
    if "<<" in text:
        return text
    return _BRACKET_UNIT.sub(
        lambda m: ") * 1 " + m.group(1)
        if _is_unit(m.group(1)) or m.group(1) in _UNIT_SIGNS
        else m.group(0),
        text,
    )


def read(
    text,
    params=None,
    unit="mm",
    expect=None,
    strict=True,
    resolve=None,
    angle_unit="deg",
    spelled=None,
):
    """Understand a value or formula typed Fusion's way.

    `params`: {parameter name: "length" / "angle" / "number"}; `unit`: the design's length
    unit; `expect`: what the box takes ("length", "angle", "number" or None for anything; a
    field's unit "mm" / "deg" / "" works too). A number without a unit is in the design's
    units where a length is meant and in degrees (`angle_unit`) where an angle is meant. Raises
    ParameterError with a sentence for the person. `strict`: an unknown name is refused
    (else it is left for FreeCAD to judge). `resolve(text)`: the kind of another object's
    property named in the formula ("Pad.Length" -> "length"), when the caller can tell.
    `spelled`: {name: FreeCAD text} of names that are no parameter (a sketch dimension's
    d6: Sketch.Constraints[4], with_dimensions)."""
    expect = KIND_OF.get(expect, expect)
    text = typed_number.western(text).strip()
    while text.startswith("="):
        text = text[1:].strip()
    if not text:
        raise ParameterError(tr("Type a value."))
    text = fractions(text)  # ("1 1/2", "3/4 in": numbers, as an inch design types them)
    text = _bracket_units(text)
    text = parameters_logic.to_plain(text, lambda t: _Parser(t).parse(), ParameterError)
    tree = _Parser(text).parse()
    if parameters_logic.if_in_condition(tree):
        raise ParameterError(
            tr("An if inside the condition of another if cannot be kept: give it a parameter of its "
            "own, or join the conditions with and(...) or or(...).")
        )
    reader = _Reader(text, dict(params or {}), unit, strict, resolve, angle_unit)
    reader.spelled = dict(spelled or {})
    dim = reader.dim(tree)
    want = _KIND_DIM.get(expect)
    if want is not None and dim is not None and dim != want:
        if dim == NONE and want in (LENGTH, ANGLE):
            reader.coerce(tree, want)
            dim = want
        else:
            raise ParameterError(other_kind(text, _DIM_WORDS.get(dim, tr("a value with another unit")), expect))
    out = Read()
    out.kind = _DIM_KIND.get(dim)
    out.names = list(reader.used)
    out.freecad = reader.freecad()
    out.formula = from_freecad(out.freecad)
    number = tree
    sign = 1.0
    while number.kind == "unary":
        sign = -sign if number.op == "-" else sign
        number = number.parts[0]
    if number.kind == "number" and not number.op and dim is not None:
        typed_unit = number.unit
        if typed_unit is None and dim in (LENGTH, ANGLE):
            typed_unit = reader.unit_text(dim)
        if typed_unit is None or typed_unit in LENGTH_UNITS or typed_unit in ANGLE_UNITS:
            out.plain = True
            out.value = sign * float(typed_number.dotted(number.text)) * per_unit(typed_unit)
            refuse_endless(text, out.value, out.kind)
    return out


MOST_LENGTH = 1e9  # mm (1000 km), and degrees: what a value box takes at most


def refuse_endless(text, value, kind=None):
    """Raise ParameterError when `value` is no finite number (2026-12-21 hunt: "1/0",
    "1e400" and "sqrt(-1)" were taken: the parameter became inf or nan, every step using it
    failed without a word on why, and an extrude by "10/0" never came back), or a length or an
    angle past what a value box holds ("1e300" was kept as 1000)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return
    if not math.isfinite(value):
        if "/" in text:
            why = tr("a division by 0")
        elif value != value:
            why = tr("it cannot be worked out (the root of a negative number?)")
        else:
            why = tr("the number is too big")
        raise ParameterError(tr("'{text}' has no finite value: {reason}.", text=text, reason=why))
    if kind == "length" and abs(value) > MOST_LENGTH:
        raise ParameterError(tr("'{text}' is too big a length (more than 1000 km).", text=text))
    if kind == "angle" and abs(value) > MOST_LENGTH:
        raise ParameterError(tr("'{text}' is too big an angle: check the number and its unit.", text=text))


# A formula typed for a value whose FreeCAD property holds it with another sign or doubled (a
# negative distance is a reversed extrude of the positive length, a symmetric one's Length is
# twice the half typed): what stands before it in the property's expression.
_FACTORS = {-1: "-", 2: "2 * ", -2: "-2 * "}


def with_factor(formula, factor):
    """The property's expression: `factor` (1, -1, 2 or -2) times the formula typed."""
    return "%s(%s)" % (_FACTORS[factor], formula) if factor in _FACTORS else formula


def without_factor(expression, factor):
    """The formula typed, from what with_factor made of it, also as FreeCAD writes it again
    without the brackets it does not need: "-(w)" comes back as "-w", "-(-w)" as "--w" and
    "2 * (w)" as "2 * w" (the step then grew a factor with every edit: an extrude by "-w"
    changed sides, a symmetric one doubled). An expression that is no such product any more
    (changed by hand) gives a formula of the same value."""
    head = _FACTORS.get(factor)
    if head is None:
        return expression
    text = expression.strip()
    if text.startswith(head):
        inner = text[len(head) :].strip()
        depth, whole, sum_ = 0, inner.startswith("("), False
        for i, char in enumerate(inner):
            depth += char == "("
            depth -= char == ")"
            if depth == 0 and i < len(inner) - 1:
                whole = False  # "-(a) + (b)": the first bracket closes before the end
                sum_ = sum_ or inner[i : i + 3] in (" + ", " - ")
        if whole:
            return inner[1:-1].strip()
        if inner and not sum_:
            return inner
    return {-1: "-(%s)", 2: "(%s) / 2", -2: "-(%s) / 2"}[factor] % text


def is_plain(text):
    """True for one number with or without a unit ('25', '-2,5 mm', '1 in', '30 deg')."""
    try:
        return read(text, strict=False).plain
    except ParameterError:
        return False
