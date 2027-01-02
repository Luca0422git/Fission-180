# SPDX-License-Identifier: LGPL-2.1-or-later
"""A pattern's sizes outside its dialog (no Qt): what Change Parameters lists for it, reads
and writes, and the formulas its dialog shows again.

Change Parameters wrote straight into FreeCAD's properties, which are not Fusion's fields:
a symmetric pattern of 3 has 5 Occurrences and a list of gaps worked out for them, a negative
distance is a positive Offset with Reversed on. A new spacing or quantity typed there put the
copies of a symmetric pattern in the wrong places without a word (hunt of 2026-12-21: spacing
30 gave 0, 20, 30, 60 for -60 ... 60). So the sizes of a pattern go through the same code as
its dialog's: pattern.read() and pattern._native_direction / _native_circular."""

import re

import FreeCAD as App

from . import pattern
from .i18n import tjoin, tr

# the properties of FreeCAD's own pattern features (pattern.NATIVE) -> the dialog's field
NATIVE_FIELDS = {
    "Occurrences": "quantity",
    "Length": "distance",
    "Offset": "distance",
    "Occurrences2": "quantity2",
    "Length2": "distance2",
    "Offset2": "distance2",
    "Angle": "angle",
}
# ... and of Fission 180's (PatternFeature, patterns of bodies and of components)
OWN_FIELDS = {
    "Quantity": "quantity",
    "Distance": "distance",
    "Quantity2": "quantity2",
    "Distance2": "distance2",
    "Angle": "angle",
    "StartPoint": "start_point",
}


def managed(obj):
    """True for one of FreeCAD's pattern features made by Fission 180's dialog code (its
    properties are worked out from the dialog's fields)."""
    try:
        return obj.TypeId in pattern.KIND_OF_TYPE and bool(getattr(obj, pattern.META, ""))
    except Exception:
        return False


def _own(obj):
    try:
        return obj.TypeId not in pattern.KIND_OF_TYPE and pattern.kind_of(obj) is not None
    except Exception:
        return False


def field_of(obj, prop):
    """The dialog's field that `prop` of a pattern holds, or None."""
    if managed(obj):
        if prop == "Offset" and pattern.kind_of(obj) == "circular":
            return "angle"
        return NATIVE_FIELDS.get(prop)
    if _own(obj):
        return OWN_FIELDS.get(prop)
    return None


def rows(obj):
    """[(property, label)] of a pattern's sizes, as its dialog names them; None when `obj` is
    no pattern of Fission 180's."""
    native = managed(obj)
    if not native and not _own(obj):
        return None
    kind = pattern.kind_of(obj)
    if kind == "mirror":
        return []
    meta = pattern.load_meta(obj)
    if native:
        count, count2 = "Occurrences", "Occurrences2"
        size = "Length" if getattr(obj, "Mode", "") == "Extent" else "Offset"
        size2 = "Length2" if getattr(obj, "Mode2", "") == "Extent" else "Offset2"
        spacing = meta.get("distribution") == "spacing"
        symmetric = meta.get("circular_type") == "symmetric"
        angle = "Offset" if symmetric and int(obj.Occurrences) > 1 else "Angle"
    else:
        count, count2, size, size2, angle = "Quantity", "Quantity2", "Distance", "Distance2", "Angle"
        spacing = pattern._enum_get(obj, "Distribution") == "spacing"
    found = [(count, tr("Quantity"))]
    if kind == "circular":
        return found + [(angle, tr("Angle"))]
    label = tr("Spacing") if spacing else tr("Distance")
    found.append((size, label))
    if kind == "rectangular" and obj.Direction2 is not None:
        label2 = tr("Spacing 2") if spacing else tr("Distance 2")
        found += [(count2, tr("Quantity 2")), (size2, label2)]
    elif kind == "path" and float(getattr(obj, "StartPoint", -1.0)) >= 0.0:
        found.append(("StartPoint", tr("Start Point")))
    return found


def value(obj, prop):
    """What the dialog shows for `prop` of a pattern (its sign, its own quantity)."""
    if not managed(obj):
        return getattr(obj, prop)
    key = field_of(obj, prop)
    if key is None:
        return getattr(obj, prop)
    # (the numbers alone: reading the formulas lists the design's sizes, which come here)
    options = pattern._read_native(obj, pattern.kind_of(obj), pattern.load_meta(obj))
    if key.startswith("quantity"):
        return int(options[key])
    return App.Units.Quantity("%r %s" % (float(options[key]), "deg" if key == "angle" else "mm"))


def plain(obj, prop):
    """True when FreeCAD's property holds what the dialog shows (a formula may name it)."""
    try:
        a, b = value(obj, prop), getattr(obj, prop)
        return abs(float(getattr(a, "Value", a)) - float(getattr(b, "Value", b))) < 1e-9
    except Exception:
        return False


# -- formulas ------------------------------------------------------------------------------------
def _inner(text, start):
    """What is between the bracket at `start` and its partner, when it ends the text there or
    only a division by the number of steps follows; else None."""
    depth = 0
    for i in range(start, len(text)):
        depth += text[i] == "("
        depth -= text[i] == ")"
        if depth == 0:
            rest = text[i + 1 :].strip()
            if rest and not re.match(r"^/\s*\d+$", rest):
                return None
            return text[start + 1 : i].strip()
    return None


_TURN = re.compile(r"^min\(\s*abs\((.*)\)\s*;\s*360\s*(?:deg|°)\s*\)(?:\s*/\s*\d+)?$")


def unwrapped(expr):
    """The formula a person typed, from the one a pattern's property holds: abs(gap),
    abs(gap) / 2 (a symmetric extent), min(abs(around); 360 deg), round(n), -(gap) (patterns made before 2026-12-21)."""
    text = (expr or "").strip()
    turn = _TURN.match(text)  # (a Total Angle's: once round is the most)
    if turn:
        return turn.group(1).strip()
    for lead in ("abs(", "round(", "-("):
        if text.startswith(lead):
            inner = _inner(text, len(lead) - 1)
            if inner is not None:
                return inner
    return text


def _property(feature, key):
    """The property that holds the formula of the dialog's field `key` now, or None."""
    engine = dict(feature.ExpressionEngine)
    table = NATIVE_FIELDS if feature.TypeId in pattern.KIND_OF_TYPE else OWN_FIELDS
    for prop in table:
        if prop in engine and (field_of(feature, prop) or table[prop]) == key:
            return prop
    return None


def formulas(feature, typed):
    """{field: formula} of a pattern for its dialog. `typed`: the formulas as they were
    typed there; one that was changed since in Change Parameters, or that names a parameter
    renamed since, is read back from the feature (OK in the dialog wrote the old text again:
    a name that is gone, and the value froze)."""
    from . import parameters, parameters_core

    out = {}
    engine = dict(feature.ExpressionEngine)
    names = None
    for key in ("distance", "distance2", "angle", "quantity", "quantity2", "start_point"):
        prop = _property(feature, key)
        if prop is None:
            continue
        held = unwrapped(engine[prop])
        text = (typed.get(key) or "").strip()
        if text:
            if names is None:
                names = parameters.user_names(feature.Document)
            try:
                wrote = parameters_core.to_freecad(text, names)
            except Exception:
                wrote = None
            if wrote is not None and _same(wrote, held):
                out[key] = text
                continue
        out[key] = parameters_core.from_freecad(held)
    return out


def failure(obj, text):
    """Why a pattern step failed, in words; with the parameter that made a size 0 (FreeCAD said
    "Pattern length too small", 2026-12-21). `text`: the step's own reason."""
    from . import parameters

    said = pattern.core.plain_failure(text)
    fields = pattern.core.ZERO.get(said)
    if not fields:
        return said
    try:
        engine = dict(obj.ExpressionEngine)
        for key in fields:
            prop = _property(obj, key)
            if prop is None:
                continue
            now = value(obj, prop)
            now = float(getattr(now, "Value", now))
            if now >= 1 if key.startswith("quantity") else abs(now) > 1e-6:
                continue  # (another size is the one that is 0)
            formula = parameters.core.from_freecad(unwrapped(engine[prop]))
            names = parameters.user_names(obj.Document)
            return tjoin(" ", [said, pattern.core.zero_from(formula, names)])
    except Exception:
        pass
    return said


def _same(a, b):
    def bare(text):
        return re.sub(r"\s+", "", text or "")

    return bare(a) == bare(b) or bare(a) == "(%s)" % bare(b)


# -- writing a size (Change Parameters) --------------------------------------------------------------
_SHAPE_OF = (
    "Occurrences",
    "Occurrences2",
    "Mode",
    "Mode2",
    "Length",
    "Length2",
    "Offset",
    "Offset2",
    "Angle",
    "Reversed",
    "Reversed2",
    "Spacings",
    "Spacings2",
    pattern.META,
)


class State:
    """Everything a size of a FreeCAD pattern feature is made of (its formulas apart), to put
    a refused change back."""

    def __init__(self, obj):
        have = set(obj.PropertiesList)
        self.values = [(p, getattr(obj, p)) for p in _SHAPE_OF if p in have]

    def restore(self, obj):
        engine = dict(obj.ExpressionEngine)
        for prop, held in self.values:
            if prop in engine:
                continue  # it follows its formula
            now = getattr(obj, prop)
            same = list(now) == list(held) if isinstance(held, (list, tuple)) else now == held
            if not same:
                setattr(obj, prop, held)


def put(obj, prop, number, text=""):
    """Write a size of a FreeCAD pattern feature as its dialog does: `number`, or the formula
    `text` with the value it has now."""
    from .parameters_core import ParameterError

    key = field_of(obj, prop)
    kind, options = pattern.read(obj)
    meta = pattern.load_meta(obj)
    if key.startswith("quantity"):
        symmetric = (
            options["circular_type"] if kind == "circular" else options["direction_type" + key[8:]]
        ) == "symmetric"
        if text and symmetric:
            raise ParameterError(
                tr("A symmetric pattern takes a formula for its quantity in its own dialog: "
                "double-click the pattern in the timeline.")
            )
        if text:
            from . import parameters, parameters_core

            expr = parameters_core.to_freecad(text, parameters.user_names(obj.Document))
            obj.setExpression(prop, "round(%s)" % expr)
            return
        whole = int(round(number))
        if abs(whole - number) > 1e-9:  # (as parameters._set_whole)
            raise ParameterError(tr("{number} is not a whole number: type one, for example {whole}.", number="%g" % number, whole=whole))
        number = whole
    options[key] = number
    options["expressions"].pop(key, None)
    if text:
        options["expressions"][key] = text
    if key == "angle" and options["circular_type"] == "full" and abs(number - 360.0) > 1e-9:
        options["circular_type"] = "angle"  # (no longer the whole turn)
    try:
        pattern.check(kind, options)
    except pattern.PatternError as exc:
        raise ParameterError(str(exc))
    if prop in dict(obj.ExpressionEngine):
        obj.setExpression(prop, None)
    if kind == "circular":
        pattern._native_circular(obj, options)
    else:
        pattern._native_direction(obj, options, "2" if key.endswith("2") else "")
    meta["circular_type"] = options["circular_type"]
    meta["quantity"] = int(options["quantity"])
    meta["quantity2"] = int(options["quantity2"])
    meta["expressions"] = {k: v for k, v in options["expressions"].items() if v}
    pattern._save_meta(obj, meta)


def quantity_changed(obj, prop):
    """A pattern of bodies or of components has as many copies as its quantity says after
    Change Parameters changed it (each copy is a body or a component of its own, which no
    recompute makes or removes)."""
    if field_of(obj, prop) not in ("quantity", "quantity2"):
        return
    if pattern.is_body_pattern(obj):
        pattern._match_copies(obj)
    elif pattern._is_component_pattern(obj):
        from . import component_pattern

        component_pattern.match_copies(obj)
    elif pattern._is_construction_pattern(obj):
        from . import construct_pattern

        construct_pattern.match_copies(obj)


def refuse_quantity(obj, prop, number):
    """Raise ParameterError when `number` is no quantity for this pattern of Fission 180's (0,
    or too many copies), before it is written."""
    key = field_of(obj, prop)
    if key not in ("quantity", "quantity2"):
        return
    from .parameters_core import ParameterError

    kind, options = pattern.read(obj)
    options[key] = int(round(number))
    try:
        if options[key] < 1:
            raise pattern.PatternError(tr("The quantity must be at least 1."))
        pattern.core.check_total(pattern.total_instances(kind, options))
    except pattern.PatternError as exc:
        raise ParameterError(str(exc))
