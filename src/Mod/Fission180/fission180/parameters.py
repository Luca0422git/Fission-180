# SPDX-License-Identifier: LGPL-2.1-or-later
"""User and model parameters (outline 7.4). No GUI code.

User parameters are properties of an App::VarSet named "Parameters" in the
document, so they are saved with it and any expression can use them
(FreeCAD spelling `Parameters.width`; the dialog lets you write `width`).
Model parameters are the dimensions already in the design: feature values
(extrude length, fillet radius, ...) and sketch dimensions.
"""

import functools
import math
import re

import FreeCAD as App

from . import parameters_core as core, parameters_text
from . import params_recompute, primitive_sizes, saved_formulas, transactions, typed_number
from .i18n import Text, known_text, language, shown, tfmt, tjoin, tr

GROUP = "Parameters"
DERIVED_GROUP = "Derived"  # parameters a Derive brought in (derive.py): read-only, linked

# Feature type -> [(property, label)] shown as model parameters.
FEATURE_PROPS = {
    "PartDesign::Pad": [("Length", tr("Distance")), ("Length2", tr("Distance 2")), ("TaperAngle", tr("Taper"))],
    "PartDesign::Pocket": [
        ("Length", tr("Distance")),
        ("Length2", tr("Distance 2")),
        ("TaperAngle", tr("Taper")),
    ],
    "PartDesign::Revolution": [("Angle", tr("Angle"))],
    "PartDesign::Groove": [("Angle", tr("Angle"))],
    "PartDesign::Fillet": [("Radius", tr("Radius"))],
    "PartDesign::Chamfer": [("Size", tr("Distance")), ("Size2", tr("Distance 2")), ("Angle", tr("Angle"))],
    "PartDesign::Thickness": [("Value", tr("Thickness"))],
    "PartDesign::Hole": [
        ("Diameter", tr("Diameter")),
        ("Depth", tr("Depth")),
        ("HoleCutDiameter", tr("Counterbore Diameter")),
        ("HoleCutDepth", tr("Counterbore Depth")),
        ("HoleCutCountersinkAngle", tr("Countersink Angle")),
        ("DrillPointAngle", tr("Tip Angle")),
    ],
    "PartDesign::LinearPattern": [("Occurrences", tr("Quantity")), ("Offset", tr("Spacing"))],
    "PartDesign::PolarPattern": [("Occurrences", tr("Quantity")), ("Angle", tr("Angle"))],
    "PartDesign::Draft": [("Angle", tr("Angle"))],
}
# Fission 180's own features (their Fission180Type) -> [(property, label)], shown the same way.
FISSION180_PROPS = {
    "PressPull": [("Distance", tr("Distance"))],
    "OffsetFace": [("Distance", tr("Distance"))],
    "Shell": [("InsideThickness", tr("Inside Thickness")), ("OutsideThickness", tr("Outside Thickness"))],
    "Scale": [
        ("Factor", tr("Scale Factor")),
        ("FactorX", tr("X Scale")),
        ("FactorY", tr("Y Scale")),
        ("FactorZ", tr("Z Scale")),
    ],
    "SketchText": [("TextHeight", tr("Text Height")), ("CharacterSpacing", tr("Character Spacing"))],
    "Emboss": [
        ("Depth", tr("Depth")),
        ("HorizontalDistance", tr("Horizontal Distance")),
        ("VerticalDistance", tr("Vertical Distance")),
        ("RotationAngle", tr("Rotation Angle")),
    ],
}
# Fission 180's own Fillet / Chamfer step (fillet_sets.py): one size per selection set (row)
FISSION180_PROPS["FilletSets"] = [("Size%d" % i, tr("Set {number} Size", number=i)) for i in range(1, 13)]
for _i in range(1, 13):  # a Variable set's own sizes
    FISSION180_PROPS["FilletSets"] += [
        ("StartRadius%d" % _i, tr("Set {number} Start Radius", number=_i)),
        ("EndRadius%d" % _i, tr("Set {number} End Radius", number=_i)),
    ]
    for _k in range(1, 13):
        FISSION180_PROPS["FilletSets"] += [
            ("PointRadius%d_%d" % (_i, _k), tr("Set {number} Point {point} Radius", number=_i, point=_k)),
            ("PointPosition%d_%d" % (_i, _k), tr("Set {number} Point {point} Position", number=_i, point=_k)),
        ]
FISSION180_PROPS["ChamferSets"] = [
    item
    for i in range(1, 13)
    for item in (
        ("Size%d" % i, tr("Set {number} Distance", number=i)),
        ("SizeB%d" % i, tr("Set {number} Distance 2", number=i)),
        ("Angle%d" % i, tr("Set {number} Angle", number=i)),
    )
]
FISSION180_PROPS["Thread"] = [
    ("Length", tr("Length")),
    ("Offset", tr("Offset")),
    ("FaceOffset", tr("Face Offset")),  # (its faces moved: Offset Face on the thread, its clearance)
]
# Move/Copy (move.py): the values its move type uses, by the dialog's names (the properties
# are there only for the values its type uses)
FISSION180_PROPS["MoveCopy"] = [
    ("FormulaDx", tr("X Distance")),
    ("FormulaDy", tr("Y Distance")),
    ("FormulaDz", tr("Z Distance")),
    ("FormulaDistance", tr("Distance")),
    ("FormulaRx", tr("X Angle")),
    ("FormulaRy", tr("Y Angle")),
    ("FormulaRz", tr("Z Angle")),
    ("FormulaAngle", tr("Angle")),
    ("FormulaPx", tr("X Position")),
    ("FormulaPy", tr("Y Position")),
    ("FormulaPz", tr("Z Position")),
]
# Volumetric Lattice (lattice.py): the numbers its rows show now (lattice.uses)
FISSION180_PROPS["Lattice"] = [
    ("CellSize", tr("Cell Size")),
    ("CellSizeX", tr("Cell Size X")),
    ("CellSizeY", tr("Cell Size Y")),
    ("CellSizeZ", tr("Cell Size Z")),
    ("Solidity", tr("Solidity")),
    ("Thickness", tr("Thickness")),
    ("EndSolidity", tr("Solidity at the End")),
    ("EndThickness", tr("Thickness at the End")),
    ("GradeLength", tr("Change Within")),
    ("Skin", tr("Skin Thickness")),
    ("Blend", tr("Blend Distance")),
    ("DrainDiameter", tr("Hole Diameter")),
    ("MoveX", tr("Move X")),
    ("MoveY", tr("Move Y")),
    ("MoveZ", tr("Move Z")),
    ("TurnX", tr("Turn about X")),
    ("TurnY", tr("Turn about Y")),
    ("TurnZ", tr("Turn about Z")),
]
DIMENSION_TYPES = {"Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle"}
# A coil's sizes as its dialog shows them (coil.py keeps each in more than one property and
# works some out from the others: they are read and written through coil.read / coil.update)
COIL_FIELDS = (
    ("diameter", tr("Diameter"), "length"),
    ("revolutions", tr("Revolutions"), "number"),
    ("height", tr("Height"), "length"),
    ("pitch", tr("Pitch"), "length"),
    ("angle", tr("Angle"), "angle"),
    ("section_size", tr("Section Size"), "length"),
)
COIL_PATH = "coil:"


def container(doc, create=False):
    """The object that holds the parameters of the design worked on: `doc`'s, or while a component
    inserted from another design is edited in place and active, that design's (Fusion shows
    and changes the parameters of the design that is edited)."""
    edited = _edited_in_place(doc)
    if edited is not None:
        from . import design_insert

        return design_insert.parameters_in(edited, create)
    obj = doc.getObject(core.CONTAINER)
    if obj is None and create:
        obj = doc.addObject("App::VarSet", core.CONTAINER)
        obj.Label = "Parameters"
    return obj


def _edited_in_place(doc):
    """The active component of `doc`, or the one it is in, that is edited in place; or None."""
    try:
        from . import components, design_insert

        part = components.active_component(doc)
        while part is not None:
            if design_insert.in_place(part):
                return part
            part = components.container_of(part)
    except Exception:
        pass
    return None


def _in_group(doc, groups):
    obj = container(doc)
    if obj is None:
        return []
    names = [
        core.display_name(p) for p in obj.PropertiesList if obj.getGroupOfProperty(p) in groups
    ]
    order = {name: i for i, name in enumerate(_list(obj, ORDER_PROP))}
    if order:  # the order the person made them in, also after a rename (FreeCAD moves the
        # renamed property to the end)
        names.sort(key=lambda n: order.get(n, len(order)))
    return names


class Names(list):
    """The parameter names of a design, with what parameters_core.to_freecad needs to give
    the numbers of a formula their units: each parameter's kind and the design's units, and
    the sketch dimensions a formula can name (dimension_entries)."""

    kinds = None
    unit = "mm"
    doc = None
    holder = core.CONTAINER  # the name of the object they are in

    @property
    def dimensions(self):
        """dimension_entries of the design, worked out the first time they are asked for
        (to_freecad asks only when the formula names a d-number)."""
        found = getattr(self, "_dimensions", None)
        if found is None:
            found = self._dimensions = dimension_entries(self.doc) if self.doc else []
        return found


def user_names(doc):
    """Every parameter a formula can name: the user's own and the derived ones."""
    held = _in_group(doc, (GROUP, DERIVED_GROUP))
    names = Names(name for name in held if not parameters_text.is_text(doc, name))
    obj = container(doc)
    try:
        names.kinds = {
            n: core.kind_of_type(obj.getTypeIdOfProperty(core.prop_name(n))) for n in names
        }
        names.unit = design_unit(doc)
        names.holder = obj.Name if obj is not None else core.CONTAINER
    except Exception:
        names.kinds = None
    # (the sketch dimensions a formula can name too: to_freecad spells them)
    names.doc = doc
    return names


def own_names(doc):
    """The user's own parameters (the ones Change Parameters edits), texts too."""
    return _in_group(doc, (GROUP, parameters_text.TEXT_GROUP))


def derived_names(doc):
    return _in_group(doc, (DERIVED_GROUP,))


def kinds(doc):
    """{parameter name: "length" / "angle" / "number"} of every parameter a formula can name."""
    obj = container(doc)
    out = {}
    for name in user_names(doc):
        out[name] = core.kind_of_type(obj.getTypeIdOfProperty(core.prop_name(name)))
    return out


def design_unit(doc):
    """The design's length unit ("mm", "in"...): what a number without a unit means."""
    try:
        from . import browser_core

        return browser_core.doc_length_unit(doc)
    except Exception:
        return "mm"


# -- what the container remembers beside the values ------------------------------------------------
FORMER_PROP = "Fission180FormerNames"  # {a name it had: the parameter's name now}
UNITS_PROP = "Fission180Units"  # {parameter: the unit it is shown in ("in", "rad")}
FAVORITES_PROP = "Fission180Favorites"  # user parameter names and model "Object:path" keys
ORDER_PROP = "Fission180Order"  # the user parameters in the order they were made
# {"Sketch:.Constraints[n]": what that dimension is (_constraint_print)}: a starred sketch
# dimension keeps its star when an earlier constraint goes and it is renumbered
PRINTS_PROP = "Fission180FavoritePrints"
# {parameter: its comment} of the comments changed since the parameter was made. FreeCAD keeps the
# comment a parameter is made with as the property's documentation, which no undo step holds
# (2026-12-21 hunt: Cancel kept a changed comment, Undo took back the step before it).
COMMENTS_PROP = "Fission180Comments"


def _list(obj, prop):
    try:
        return list(getattr(obj, prop)) if obj is not None and prop in obj.PropertiesList else []
    except Exception:
        return []


def _remember(doc, prop, kind, value):
    obj = container(doc, create=True)
    if prop not in obj.PropertiesList:
        obj.addProperty(kind, prop, "Fission180", "Fission 180", 4)  # hidden
    if getattr(obj, prop) != value:
        setattr(obj, prop, value)


def comment_of(obj, prop):
    """The comment of the parameter whose property is `prop` on the container `obj`."""
    try:
        if COMMENTS_PROP in obj.PropertiesList:
            changed = dict(getattr(obj, COMMENTS_PROP))
            if core.display_name(prop) in changed:
                return changed[core.display_name(prop)]
    except Exception:
        pass
    return obj.getDocumentationOfProperty(prop)


def _reaching(change):
    """A change of the parameters after which only the steps that it reaches are computed again. The window's designs have
    that from params_recompute's watcher; without a window (AI apps) FreeCAD does not say that it is about to compute, and
    one parameter computed every step that uses any (a large design: 131 s in place of 8, 2026-12-24)."""

    @functools.wraps(change)
    def changed(doc, *args, **kwargs):
        try:
            return change(doc, *args, **kwargs)
        finally:
            if not App.GuiUp:
                try:
                    params_recompute.settle(doc)
                except Exception:
                    pass  # (then every step is computed, as FreeCAD would)

    return changed


@_reaching
def set_comment(doc, name, text):
    """Change a user parameter's comment (part of the undo step it is done in)."""
    if name not in own_names(doc):
        raise core.ParameterError(tr("There is no parameter named '{name}'.", name=name))
    obj = container(doc)
    comments = dict(getattr(obj, COMMENTS_PROP)) if COMMENTS_PROP in obj.PropertiesList else {}
    comments[name] = text or ""
    _remember(doc, COMMENTS_PROP, "App::PropertyMap", comments)


def unit_of_parameter(doc, name):
    """The unit a user parameter is shown and typed in: the one it was made with, else the
    design's units (a length), degrees (an angle) or none."""
    obj = container(doc)
    if obj is None:
        return ""
    prop = core.prop_name(name)
    if prop not in obj.PropertiesList:
        return ""
    if parameters_text.is_text(doc, name):
        return parameters_text.UNIT
    kind = core.kind_of_type(obj.getTypeIdOfProperty(prop))
    try:
        unit = (
            dict(getattr(obj, UNITS_PROP)).get(name) if UNITS_PROP in obj.PropertiesList else None
        )
    except Exception:
        unit = None
    if unit is not None and core.PARAMETER_UNITS.get(unit) == kind:
        return unit
    return {"length": design_unit(doc), "angle": "deg", "number": ""}[kind]


def favorites(doc):
    """The favourites: user parameter names and model parameter keys ("Pad:Length"). A
    starred sketch dimension is found again by what it is when the constraints before it
    changed (2026-12-18: the star stayed on its old number: a dimension deleted before it
    took the star away, and the next dimension made at that number had it)."""
    return _resolved(doc)[0]


def _resolved(doc):
    """(the favourites as they are now, {key: print}) (favorites)."""
    obj = container(doc)
    keys = _list(obj, FAVORITES_PROP)
    prints = {}
    try:
        if obj is not None and PRINTS_PROP in obj.PropertiesList:
            prints = dict(getattr(obj, PRINTS_PROP))
    except Exception:
        prints = {}
    out, now_prints = [], {}
    for key in keys:
        place = _constraint_key(key)
        if place is None or key not in prints:
            out.append(key)
            continue
        found = _find_print(doc, place, prints[key])
        if found is None:
            continue  # the dimension is gone: so is its star
        if found not in out:
            out.append(found)
            now_prints[found] = prints[key]
    return out, now_prints


def _constraint_key(key):
    """(sketch name, constraint index) of a starred sketch dimension's key, else None."""
    import re

    match = re.match(r"^([^:]+):\.?Constraints\[(\d+)\]$", key or "")
    return (match.group(1), int(match.group(2))) if match else None


def _constraint_print(sketch, index):
    """What a sketch constraint is: its type and the curves it holds (by the curves' own
    ids, which stay when curves before them go), or None."""
    try:
        c = sketch.Constraints[index]
        ids = [f.Id for f in sketch.GeometryFacadeList]
        parts = [c.Type]
        for geo, pos in ((c.First, c.FirstPos), (c.Second, c.SecondPos), (c.Third, c.ThirdPos)):
            parts.append("g%d" % ids[geo] if 0 <= geo < len(ids) else "x%d" % geo)
            parts.append(str(int(pos)))
        return "|".join(parts)
    except Exception:
        return None


def _find_print(doc, place, wanted):
    """The key of the sketch constraint whose print is `wanted`: at its old index when it is
    still there, else the nearest index that has it; None when none has."""
    name, index = place
    sketch = doc.getObject(name)
    if sketch is None:
        return None
    count = len(sketch.Constraints)
    order = sorted(range(count), key=lambda i: abs(i - index))
    for i in order:
        if _constraint_print(sketch, i) == wanted:
            return "%s:.Constraints[%d]" % (name, i)
    return None


def model_key(row):
    return "%s:%s" % (row["object"], row["path"])


@_reaching
def set_favorite(doc, key, on=True):
    """Star or unstar a user parameter (its name) or a model parameter (model_key(row))."""
    now, prints = _resolved(doc)
    if on and key not in now:
        now = now + [key]
        place = _constraint_key(key)
        sketch = doc.getObject(place[0]) if place is not None else None
        made = _constraint_print(sketch, place[1]) if sketch is not None else None
        if made is not None:
            prints[key] = made
    elif not on and key in now:
        now = [k for k in now if k != key]
        prints.pop(key, None)
    else:
        return
    _remember(doc, FAVORITES_PROP, "App::PropertyStringList", now)
    _remember(doc, PRINTS_PROP, "App::PropertyMap", prints)


def number_text(value, digits=6):
    """A number as the Parameters dialog writes it: no trailing zeros, never '-0'."""
    text = ("%." + str(digits) + "f") % float(value)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def value_text(value, unit):
    """A value in base units (mm, degrees, a number) written in `unit`: '4 in', '30 deg'."""
    number = number_text(float(value) / core.per_unit(unit))
    return "%s %s" % (number, unit) if unit else number


def _row_of(doc, obj, name, expressions, derived=False):
    prop = core.prop_name(name)
    if parameters_text.is_text(doc, name):
        return parameters_text.row(doc, obj, name)
    value = getattr(obj, prop)
    base = value.Value if hasattr(value, "Value") else float(value)
    kind = core.kind_of_type(obj.getTypeIdOfProperty(prop))
    unit = unit_of_parameter(doc, name)
    formula = "" if derived else core.from_freecad(expressions.get(prop, ""))
    return {
        "name": name,
        "unit": unit,
        "kind": kind,
        "expression": formula,
        # what the Expression column shows: the formula, or the value with its unit
        "shown": formula or value_text(base, unit),
        "value": base,  # in mm / degrees
        "display": number_text(base / core.per_unit(unit)),  # in the parameter's unit
        "comment": comment_of(obj, prop),
        "favorite": name in _list(obj, FAVORITES_PROP),
    }


_LEGACY_KEYS = ("name", "unit", "expression", "value", "comment")


def _legacy(row):
    """A row as scripts and the AI tools have always got it: its value in mm / degrees and
    `unit` saying which of the two ("mm", "deg" or ""), whatever unit the person sees it in."""
    out = {key: row[key] for key in _LEGACY_KEYS}
    out["unit"] = {"length": "mm", "angle": "deg"}.get(row["kind"], "")
    if row["unit"] != out["unit"]:  # what the person reads in Change Parameters ("1.5 in")
        out["shown"] = value_text(row["value"], row["unit"])
    return out


def derived_rows(doc):
    """The parameters a Derive brought in, as user_rows() gives the user's own (Fusion
    shows them greyed: they change in their source design)."""
    obj = container(doc)
    return [_row_of(doc, obj, name, {}, derived=True) for name in derived_names(doc)]


def derived_parameters(doc):
    """[{name, unit, expression, value, comment}] of the parameters a Derive brought in."""
    return [_legacy(row) for row in derived_rows(doc)]


def user_rows(doc):
    """[{name, unit, kind, expression, shown, value, display, comment, favorite}] of the
    user parameters in the order they were made, for the Parameters dialog. `unit` is the
    unit the parameter is shown and typed in (mm, in, rad...), `value` is in mm / degrees,
    `display` the number in that unit, `shown` what the Expression column shows."""
    obj = container(doc)
    if obj is None:
        return []
    expressions = dict(obj.ExpressionEngine)
    return [_row_of(doc, obj, name, expressions) for name in own_names(doc)]


def user_parameters(doc):
    """[{name, unit, expression, value, comment}] in creation order: the value in mm /
    degrees and `unit` "mm", "deg" or "" (scripts and the AI tools: the same answer as
    before a parameter could be shown in inches), with `shown` ("1.5 in") for one the person
    sees in another unit. Texts are not in it (text_parameters)."""
    return [_legacy(row) for row in user_rows(doc) if row["unit"] != parameters_text.UNIT]


def own_values(doc, names):
    """{name: what it is worth now, in mm or degrees} of those of `names` that are number parameters of the user's own:
    user_parameters' values without reading the whole table (18 ms with 84 of them, for each sketch computed)."""
    obj, out = container(doc), {}
    held = set(obj.PropertiesList) if obj is not None else ()
    for name in names:
        prop = core.prop_name(name)
        if prop in held and obj.getGroupOfProperty(prop) == GROUP and not parameters_text.is_text(doc, name, obj):
            value = getattr(obj, prop)
            out[name] = value.Value if hasattr(value, "Value") else float(value)
    return out


def text_parameters(doc):
    """[{name, text, expression, comment}] of the parameters that hold a text."""
    return [
        {"name": r["name"], "text": r["value"], "expression": r["expression"], "comment": r["comment"]}
        for r in user_rows(doc)
        if r["unit"] == parameters_text.UNIT
    ]


@_reaching
def add_user(doc, name, unit="mm", text="1", comment="", favorite=True, taken=None):
    """A new user parameter. `unit`: mm, cm, m, in, ft, deg, rad or "" (no unit): what it is
    shown in, and what a number typed for it without a unit means. `taken`: dimension_entries(doc),
    for who adds several (a design of 300 parts: 0.4 s each time)."""
    core.check_name(name, existing=set(user_names(doc)))
    _not_a_model_name(doc, name, taken)
    if not str("" if text is None else text).strip():
        raise core.ParameterError(tr("Type a value or a formula for '{name}'.", name=name))
    texts = unit == parameters_text.UNIT
    kind = parameters_text.PROPERTY if texts else core.property_type(unit)
    obj = container(doc, create=True)
    group = parameters_text.TEXT_GROUP if texts else GROUP
    obj.addProperty(kind, core.prop_name(name), group, comment)
    units = dict(getattr(obj, UNITS_PROP)) if UNITS_PROP in obj.PropertiesList else {}
    units[name] = unit
    _remember(doc, UNITS_PROP, "App::PropertyMap", units)
    _remember(doc, ORDER_PROP, "App::PropertyStringList", own_names(doc))
    try:
        set_user(doc, name, text)
    except Exception:
        _forget(doc, name)  # no half-made parameter left behind
        raise
    if favorite:  # Fusion lists a new user parameter under Favorites
        set_favorite(doc, name, True)
    return obj


def _not_a_model_name(doc, name, entries=None):
    """Raise ParameterError when a model parameter has the name `name` (d7, or the name one
    was given): a formula could not tell them apart. A name like d7 is looked for only."""
    if name in parameters_text.names(doc):
        raise core.ParameterError(tr("A parameter named '{name}' already exists.", name=name))
    try:
        if not name or name in user_names(doc):
            return
        entries = dimension_entries(doc) if entries is None else entries
    except Exception:
        return
    for entry in entries:
        if entry["name"] == name:
            raise core.ParameterError(
                tr("'{name}' is the name of a model parameter ({step}); pick another name.",
                   name=name, step=entry["where"][0])
            )


def _forget(doc, name, new=None):
    """Drop (or rename to `new`) a parameter in what the container remembers beside it."""
    obj = container(doc)
    prop = core.prop_name(name)
    if new is None and prop in obj.PropertiesList:
        obj.removeProperty(prop)
    if UNITS_PROP in obj.PropertiesList:
        units = dict(getattr(obj, UNITS_PROP))
        unit = units.pop(name, None)
        if new is not None and unit is not None:
            units[new] = unit
        _remember(doc, UNITS_PROP, "App::PropertyMap", units)
    if COMMENTS_PROP in obj.PropertiesList:
        comments = dict(getattr(obj, COMMENTS_PROP))
        if name in comments:
            comment = comments.pop(name)
            if new is not None:
                comments[new] = comment
            _remember(doc, COMMENTS_PROP, "App::PropertyMap", comments)
    for prop_list in (FAVORITES_PROP, ORDER_PROP):
        now = _list(obj, prop_list)
        if name in now:
            swapped = [new if k == name else k for k in now if new is not None or k != name]
            _remember(doc, prop_list, "App::PropertyStringList", swapped)


@_reaching
def remove_user(doc, name):
    if name in derived_names(doc):
        raise core.ParameterError(
            tr("'{name}' comes from another design (Derive): untick it in the Derive to remove it.", name=name)
        )
    users = _users_of(doc, name)
    try:
        from . import configurations

        users = users + configurations.parameter_users(doc, name)
    except Exception as exc:
        App.Console.PrintWarning("[Fission 180] parameters: configurations: %s\n" % exc)
    if users:
        raise core.ParameterError(
            tr("'{name}' is used by: {users}. Change those first.", name=name, users=tjoin(", ", users))
        )
    _forget(doc, name)
    from . import configurations

    configurations.forget_deleted(doc)  # (its column of the configuration table)


@_reaching
def rename_user(doc, name, new):
    """Rename a user parameter; every formula that names it follows (Fusion does the same)."""
    if name == new:
        return
    if name in derived_names(doc):
        raise core.ParameterError(
            tr("'{name}' comes from another design (Derive): rename it there.", name=name)
        )
    if name not in own_names(doc):
        raise core.ParameterError(tr("There is no parameter named '{name}'.", name=name))
    core.check_name(new, existing=set(user_names(doc)))
    _not_a_model_name(doc, new)
    obj = container(doc)
    order = own_names(doc)
    obj.renameProperty(core.prop_name(name), core.prop_name(new))
    _remember(doc, ORDER_PROP, "App::PropertyStringList", [new if n == name else n for n in order])
    _follow_name(doc, name, new)


def former_names(doc):
    """{a name a parameter had: the name it has now}: a Derive of this design finds it again."""
    held = dict(getattr(container(doc), FORMER_PROP, None) or {})
    return {was: now for was, now in held.items() if core.prop_name(now) in container(doc).PropertiesList}


def rename_derived(doc, name, new):
    """A derived parameter takes the name its own design gave it. False when that is taken."""
    if new in user_names(doc):
        return False
    try:
        _not_a_model_name(doc, new)
    except core.ParameterError:
        return False
    container(doc).renameProperty(core.prop_name(name), core.prop_name(new))
    _follow_name(doc, name, new)
    return True


def _follow_name(doc, name, new):
    """What names a parameter that was renamed, beside FreeCAD's own formulas."""
    held = {was: new if now == name else now for was, now in dict(getattr(container(doc), FORMER_PROP, None) or {}).items()}
    held[name] = new
    held.pop(new, None)
    _remember(doc, FORMER_PROP, "App::PropertyMap", held)
    _forget(doc, name, new)
    from . import sketch_named_dimensions

    sketch_named_dimensions.renamed(doc, name, new)
    parameters_text.renamed(doc, name, new)
    _renamed_in_configurations(doc, name, new)
    saved_formulas.renamed(doc, name, new)


def _renamed_in_configurations(doc, name, new):
    """The formulas in the cells of a configured design's table follow a rename too."""
    from . import configurations

    configurations.parameter_renamed(doc, name, new)


@_reaching
def set_unit(doc, name, unit):
    """Change the unit a user parameter is shown and typed in (Fusion's Unit column). The
    same kind of unit (mm -> in): the size stays, it is only written in the other unit.
    Another kind (a length made an angle or a number): its number stays ("10 mm" becomes
    "10 deg"), and a formula must still give the new kind."""
    if name not in own_names(doc):
        raise core.ParameterError(tr("There is no parameter named '{name}'.", name=name))
    if unit not in core.PARAMETER_UNITS and unit != parameters_text.UNIT:
        raise core.ParameterError(
            tr("Unit must be one of: mm, cm, m, in, ft, deg, rad, No Units, Text.")
        )
    if parameters_text.UNIT in (unit, unit_of_parameter(doc, name)):
        _to_or_from_text(doc, name, unit)
        return
    obj = container(doc)
    prop = core.prop_name(name)
    old_unit = unit_of_parameter(doc, name)
    old_kind = core.kind_of_type(obj.getTypeIdOfProperty(prop))
    new_kind = core.PARAMETER_UNITS[unit]
    units = dict(getattr(obj, UNITS_PROP)) if UNITS_PROP in obj.PropertiesList else {}
    if new_kind == old_kind:
        units[name] = unit
        _remember(doc, UNITS_PROP, "App::PropertyMap", units)
        return
    users = _users_of(doc, name)
    if users:
        # (2026-12-18) A length used by an Extrude made an angle: the dialog took it, the
        # Extrude broke without a word (red in the timeline, its depth left as it was)
        told, old_words = tr("'{name}' is used by: {users}.", name=name, users=tjoin(", ", users)), core.KIND_WORDS[old_kind]
        if new_kind == "length":
            why = tr("It cannot become a length while they use it as {kind}: change those first.", kind=old_words)
        elif new_kind == "angle":
            why = tr("It cannot become an angle while they use it as {kind}: change those first.", kind=old_words)
        else:
            why = tr("It cannot become a number without a unit while they use it as {kind}: change those first.",
                     kind=old_words)
        raise core.ParameterError(told + " " + why)
    row = [r for r in user_rows(doc) if r["name"] == name][0]
    order = own_names(doc)
    favorite = row["favorite"]
    text = row["expression"] or row["display"]
    comment = row["comment"]
    obj.removeProperty(prop)
    obj.addProperty(core.property_type(unit), prop, GROUP, comment)
    units[name] = unit
    _remember(doc, UNITS_PROP, "App::PropertyMap", units)
    try:
        set_user(doc, name, text)
    except Exception as exc:
        # back to what it was: a formula of the old kind cannot give the new one
        obj.removeProperty(prop)
        obj.addProperty(core.property_type(old_unit), prop, GROUP, comment)
        units[name] = old_unit
        _remember(doc, UNITS_PROP, "App::PropertyMap", units)
        set_user(doc, name, row["expression"] or value_text(row["value"], old_unit))
        said = {"name": name, "error": str(exc)}
        raise core.ParameterError(
            tr("{name} cannot be a length: {error}", **said) if new_kind == "length" else
            tr("{name} cannot be an angle: {error}", **said) if new_kind == "angle" else
            tr("{name} cannot be a number without a unit: {error}", **said))
    finally:
        _remember(doc, ORDER_PROP, "App::PropertyStringList", order)
        set_favorite(doc, name, favorite)


def _to_or_from_text(doc, name, unit):
    """set_unit between a text and a number: 12 mm becomes the text '12', the text '12' 12 mm."""
    old = unit_of_parameter(doc, name)
    if old == unit:
        return
    users = _users_of(doc, name)
    if users:
        raise core.ParameterError(
            tr("'{name}' is used by: {users}. It cannot change between a text and a number while they use it: "
               "change those first.", name=name, users=tjoin(", ", users))
        )
    row = [r for r in user_rows(doc) if r["name"] == name][0]
    text = row["display"] if parameters_text.UNIT in (old, unit) else row["shown"]
    if unit != parameters_text.UNIT:
        try:
            read(doc, text, core.PARAMETER_UNITS[unit], unit=unit or None, skip=name)
        except core.ParameterError as exc:
            raise core.ParameterError(tr("{name} cannot be a number: {error}", name=name, error=str(exc)))
    order = own_names(doc)
    _forget(doc, name)
    add_user(doc, name, unit, text, row["comment"], row["favorite"])
    _remember(doc, ORDER_PROP, "App::PropertyStringList", order)


def _named_in_formulas(doc, prop):
    """(the parameter as other objects' formulas name it, as the container's own do)."""
    holder = container(doc)
    named = holder.Name if holder is not None else core.CONTAINER
    whole = re.compile(
        r"(?<![A-Za-z0-9_.])(?:<<%s>>|%s)\.%s(?![A-Za-z0-9_])" % (core.CONTAINER, named, prop)
    )
    # Another parameter's formula ("half = w / 2") lives in the container itself, where
    # FreeCAD writes the reference without the container's name ("w / 2"): look for the bare
    # name there (before, deleting w left half with a broken formula).
    bare = re.compile(r"(?<![A-Za-z0-9_.])%s(?![A-Za-z0-9_])" % re.escape(prop))
    return whole, bare


def keep_values_without(doc, name):
    """The parameter `name` is about to go (a derived one unticked, its Derive deleted): what a
    formula with it drove keeps the value it has, as a plain number, like a deleted step's sizes
    (keep_values_of). It went on naming a parameter that was gone (2026-12-22). How many."""
    prop = core.prop_name(name)
    whole, bare = _named_in_formulas(doc, prop)
    holder = container(doc)
    count = 0
    for obj in doc.Objects:
        for path, expr in obj.ExpressionEngine:
            if whole.search(expr) or (obj is holder and path != prop and bare.search(expr)):
                set_expression(obj, path, None)
                count += 1
    return count


def _users_of(doc, name):
    prop = core.prop_name(name)
    needle = ".%s" % prop
    whole, bare = _named_in_formulas(doc, prop)
    holder = container(doc)
    labels = _step_names(doc)
    found = []
    for obj in doc.Objects:
        for path, expr in obj.ExpressionEngine:
            if obj is holder and path != prop and (bare.search(expr) or whole.search(expr)):
                found.append(tr("the parameter {name}", name=core.display_name(path)))
                continue
            if obj is not holder and needle in expr and whole.search(expr):
                # a construction's formula lives on its hidden helper ("Plane1 frame"): the
                # person knows the construction (2026-12-18: "used by: Plane1 frame")
                target = _construction_of(obj)
                step = labels.get(target.Name) or target.Label
                if step not in found:
                    found.append(step)
                break
    return found + [user for user in parameters_text.users(doc, name) if user not in found]


def _construction_of(obj):
    """The construction plane, axis or point whose hidden helper `obj` is, else `obj`."""
    try:
        from . import construct

        if construct.is_helper(obj):
            datums = construct.users_of(obj)
            if datums:
                return datums[0]
    except Exception:
        pass
    return obj


def keep_values_of(doc, gone):
    """The objects named `gone` are about to be deleted: every formula elsewhere that names a
    size of theirs goes, and what it drove keeps the value it has, as a plain number
    (2026-12-21 hunt: it went on naming a step that was gone and never worked again). Returns
    how many. Never raises."""
    count = 0
    try:
        words = []
        for name in gone:
            obj = doc.getObject(name)
            if obj is not None:
                words += [re.escape(name), re.escape("<<%s>>" % obj.Label)]
        if not words:
            return 0
        named = re.compile(r"(?<![\w.])(?:%s)\." % "|".join(words))
        for obj in doc.Objects:
            if obj.Name in gone:
                continue
            for path, expr in obj.ExpressionEngine:
                if not named.search(expr):
                    continue
                set_expression(obj, path, None)
                count += 1
                from . import log

                log(
                    "parameters: %s of %s was %s, whose step is deleted: it keeps its value"
                    % (core.display_name(path.lstrip(".")), obj.Label, expr)
                )
    except Exception as exc:
        from . import warn

        warn("parameters: the formulas of a deleted step: %s" % exc)
    return count


def users_of(doc, name):
    """What uses the user parameter `name` (other parameters, steps), as the timeline and
    the Parameters dialog name them."""
    return _users_of(doc, name)


@_reaching
def set_user(doc, name, text):
    """A number ('25', '25 mm') or an expression ('width / 2')."""
    if name in derived_names(doc):
        raise core.ParameterError(
            tr("'{name}' comes from another design (Derive): change it there and update the Derive.", name=name)
        )
    obj = container(doc)
    prop = core.prop_name(name)
    if obj is None or prop not in obj.PropertiesList:
        raise core.ParameterError(tr("There is no parameter named '{name}'.", name=name))
    if parameters_text.is_text(doc, name):
        parameters_text.put(doc, name, text)
        return
    before = _snapshot(obj, prop)
    try:
        _set(obj, prop, text, user_names(doc), unit=unit_of_parameter(doc, name))
    except core.ParameterError as exc:
        way = _way_round(doc, name, text) if str(exc).endswith(ROUND) else ""
        raise core.ParameterError(
            tr("'{name}' cannot be worked out from itself: {way}.", name=name, way=way)) if way else exc
    _refuse_endless(doc, obj, name, prop, before)


ROUND = "cannot be worked out from itself, not even through another value."  # no-tr (_bind says it)


def _way_round(doc, name, text):
    """How the formula `text` leads back to the parameter `name` through other parameters: "Cc uses
    Bb, Bb uses Aa"; "" when it goes through a step of the design."""
    uses = {row["name"]: _names_in(row["expression"]) for row in user_rows(doc)}
    ways = [[first] for first in user_names(doc) if first in _names_in(text)]
    seen = set()
    while ways:
        way = ways.pop(0)
        if way[-1] == name:
            return tjoin(", ", [tr("{name} uses {other}", name=a, other=b) for a, b in zip(way, way[1:])])
        if way[-1] not in seen:
            seen.add(way[-1])
            ways += [way + [n] for n in uses if n in uses.get(way[-1], ())]
    return ""


def _refuse_endless(doc, obj, name, prop, before):
    """(2026-12-21 hunt) A parameter that another one divides by set to 0 (`h = 100 mm / k`,
    k = 0) made h infinite: every step using h then failed with no word on why. The
    parameters are worked out again at once; one that is no finite number any more puts the
    change back and is named."""
    if not obj.ExpressionEngine:  # (its own formula counts: 100 mm / (k - 5) with k = 5)
        return
    try:
        obj.recompute()
    except Exception:
        return
    bad = []
    for other in user_names(doc):
        try:
            value = getattr(obj, core.prop_name(other))
            if not math.isfinite(float(getattr(value, "Value", value))):
                bad.append(other)
        except Exception:
            continue
    if not bad:
        return
    _put_back(obj, prop, before)
    try:
        obj.recompute()
    except Exception:
        pass
    raise core.ParameterError(
        tr("With that value {names} would have no finite value (a division by 0?): {name} keeps its "
           "value.", names=", ".join(bad), name=name)
    )


# -- a sketch dimension's formula ----------------------------------------------------------------


# -- a sketch dimension's formula ----------------------------------------------------------------
# Bug 3 of the book parity report: "Deleting a sketch constraint mis-wires parameter links
# (Support_Width / 2 jumped onto another constraint; Array out of bound: 34, 31)."
# FreeCAD does renumber the formulas of a sketch's dimensions when a constraint before them
# is deleted (PropertyConstraintList::applyValues tells the sketch which `Constraints[n]`
# became which), but only formulas bound under the path `Constraints[n]`. Fission 180 bound
# them under `.Constraints[n]` (a leading dot: "this object's own property"), which FreeCAD
# computes the same way but does not match when it renumbers: the formula stayed at its old
# number and so sat on whatever dimension had that number after the delete. Reproduced with
# sketch.delConstraint, delGeometry and Undo; with the path spelled without the dot all
# three keep every formula on its own dimension (scenario book_params_delete).
#
# So: formulas are bound without the dot (set_expression), the ones designs already hold are
# re-bound when a design is opened (fix_document), and Fission 180's own code keeps naming a
# dimension ".Constraints[n]" in its rows and reads formulas through expressions_of(), which
# gives that spelling whatever the design holds.
def _is_constraint_path(path):
    return path.lstrip(".").startswith("Constraints")


def _index_path(obj, path):
    """A sketch dimension's path by its place ("Constraints[4]", no leading dot), also when the
    design holds it by the dimension's name ("Constraints.base.width": FreeCAD writes the
    formula of a named one so, however it was bound); the path itself when it is no name."""
    bare = path.lstrip(".")
    if not bare.startswith("Constraints."):
        return bare
    name = bare[len("Constraints.") :]
    try:
        for index, c in enumerate(obj.Constraints):
            if c.Name == name:
                return "Constraints[%d]" % index
    except Exception:
        pass
    return bare


def expressions_of(obj):
    """{path: formula} of an object's formulas, a sketch dimension's path always spelled
    `.Constraints[n]`, however the design holds it (a named dimension's by its name: a number
    typed over its formula left the formula there, and the next recompute put the old value
    back: 2026-12-21)."""
    out = {}
    for path, expr in obj.ExpressionEngine:
        if _is_constraint_path(path):
            path = "." + _index_path(obj, path)
        out[path] = expr
    return out


def set_expression(obj, path, expr):
    """obj.setExpression(path, expr), a sketch dimension bound the way FreeCAD renumbers it
    (no leading dot); a formula left under the old spelling is dropped. A formula that names
    the value itself, or a value worked out from it, is refused (ParameterError): FreeCAD
    said "Constraints[5] reference creates a cyclic dependency" (d6 typed into d6's box)."""
    if not _is_constraint_path(path):
        _bind(obj, path, expr)
        return
    bare = _index_path(obj, path)
    held = dict(obj.ExpressionEngine)
    if "." + bare in held:
        obj.setExpression("." + bare, None)
    if expr is None and not any(
        _is_constraint_path(p) and _index_path(obj, p) == bare for p in held
    ):
        return
    try:
        _bind(obj, bare, expr)
    except Exception:
        if "." + bare in held:  # (refused: the formula it had stays)
            obj.setExpression("." + bare, held["." + bare])
        raise
    keep_dotted_formulas(obj)


def _bind(obj, path, expr):
    try:
        obj.setExpression(path, expr)
    except Exception as exc:
        if expr is None or "cyclic" not in str(exc).lower():
            raise
        name = None
        if path.startswith("Constraints["):
            from . import sketch_dimension_names

            name = sketch_dimension_names.name_of(obj, int(path[len("Constraints[") : -1]))
        raise core.ParameterError(
            tr("{name} cannot be worked out from itself, not even through another value.", name=name) if name
            else tr("This value cannot be worked out from itself, not even through another value.")
        )


def fix_constraint_paths(sketch):
    """Re-bind the formulas a sketch holds under `.Constraints...` without the dot. Returns
    how many were re-bound."""
    moved = 0
    try:
        held = list(sketch.ExpressionEngine)
    except Exception:
        return 0
    # (".Constraints[n]" only: by its name, ".Constraints.width", is how FreeCAD writes a
    # named one itself; a name with a dot in it could not even be bound again so)
    held = [(path, expr) for path, expr in held if path.startswith(".Constraints[")]
    if not held:
        return 0  # nothing to re-bind (most sketches)
    touched = "Touched" in sketch.State  # (read before the first formula is re-bound)
    for path, expr in held:
        sketch.setExpression(path, None)
        sketch.setExpression(path[1:], expr)
        moved += 1
    if moved and not touched:
        try:
            sketch.purgeTouched()  # the same formulas on the same dimensions: nothing to rebuild
        except Exception:
            pass
    return moved


# -- the formula of a dimension called with a dot (base.width) -------------------------------------
# FreeCAD writes the formula of a named dimension into the file under its name,
# ".Constraints.base.width", and reads that back as "width" of "base", finds none and drops the
# formula without a word: the width the AI tools' rectangles have (create_sketch names them so)
# followed its parameter until the design was saved and opened, and never after (the AI sketch
# hunt, 2026-12-21). So such formulas are also kept in a hidden property of the sketch, and
# bound again when the design is opened.
FORMULAS_PROP = "Fission180Formulas"
_kept = set()  # the designs whose formulas are the live ones (made, saved or opened here)


def _dotted(sketch):
    """{dimension name: formula} of the sketch's formulas FreeCAD cannot read back."""
    out = {}
    for path, expr in sketch.ExpressionEngine:
        bare = path.lstrip(".")
        if bare.startswith("Constraints.") and "." in bare[len("Constraints.") :]:
            out[bare[len("Constraints.") :]] = expr
    return out


def keep_dotted_formulas(sketch):
    """Write the sketch's formulas on dimensions with a dot in their name into its hidden
    property. Never raises; the design is not marked as changed by it."""
    try:
        wanted = _dotted(sketch)
        there = FORMULAS_PROP in sketch.PropertiesList
        if there or wanted:
            _kept.add(sketch.Document.Name)
        if dict(getattr(sketch, FORMULAS_PROP)) == wanted if there else not wanted:
            return
        gui_doc = _gui_document(sketch.Document)
        was = bool(gui_doc.Modified) if gui_doc is not None else True
        if not there:
            # (hidden 4, an output 8: keeping a formula never makes the sketch recompute)
            sketch.addProperty(
                "App::PropertyMap", FORMULAS_PROP, "Fission180", "Formulas of dimensions", 12
            )
        setattr(sketch, FORMULAS_PROP, wanted)
        if gui_doc is not None and not was and gui_doc.Modified:
            gui_doc.Modified = False
    except Exception as exc:
        from . import warn

        warn("parameters: formulas not kept for %s: %s" % (sketch.Name, exc))


def _gui_document(doc):
    if not App.GuiUp:
        return None
    import FreeCADGui as Gui

    return Gui.getDocument(doc.Name)


def _bind_dotted(sketch):
    """Bind the kept formulas again that FreeCAD dropped as the design was opened. Returns how
    many."""
    if FORMULAS_PROP not in sketch.PropertiesList:
        return 0
    kept = dict(getattr(sketch, FORMULAS_PROP))
    missing = {name: expr for name, expr in kept.items() if name not in _dotted(sketch)}
    if not missing:
        return 0
    touched = "Touched" in sketch.State
    places = {c.Name: index for index, c in enumerate(sketch.Constraints) if c.Name}
    bound = 0
    for name, expr in missing.items():
        if name not in places:
            continue
        try:
            sketch.setExpression("Constraints[%d]" % places[name], expr)
            bound += 1
        except Exception as exc:
            from . import warn

            warn("parameters: %s of %s no longer follows %s: %s" % (name, sketch.Label, expr, exc))
    if bound and not touched:
        try:
            sketch.purgeTouched()  # (the values are the saved ones: nothing to rebuild)
        except Exception:
            pass
    return bound


def fix_document(doc):
    """fix_constraint_paths and _bind_dotted for every sketch of a design (when it is
    opened; the kept formulas only then: later the sketch's own are the true ones)."""
    moved = 0
    try:
        # only the sketches are asked, not every object of the design (each activation)
        found = doc.findObjects("Sketcher::SketchObject")
    except Exception:
        found = doc.Objects
    for obj in found:
        if obj.TypeId == "Sketcher::SketchObject":
            try:
                if doc.Name not in _kept:
                    moved += _bind_dotted(obj)
                moved += fix_constraint_paths(obj)
            except Exception:
                pass
    if any(FORMULAS_PROP in obj.PropertiesList for obj in found):
        _kept.add(doc.Name)
    return moved


class _Opened:
    """A design that was opened: its sketch formulas are re-bound. FreeCAD 1.1.4 has no "a
    file finished loading" signal for Python (a `slotFinishRestoreDocument` method is never
    called: App/DocumentObserverPython.cpp has no such slot). It activates a design when it
    is made (still empty) and again once it has loaded, so every activation looks (a design
    with nothing to re-bind costs one look at each of its sketches)."""

    seen = set()  # the designs whose names were kept as they were opened (model_names)

    def slotActivateDocument(self, doc):
        try:
            if getattr(doc, "Restoring", False):
                return  # (activated again once loaded)
            self._rebind(doc)
        except Exception as exc:
            from . import warn

            warn("parameters: sketch formulas not re-bound: %s" % exc)
        try:
            from . import model_names

            # every model parameter of the design gets its name (d7) now: an older design's
            # sketches keep the names they showed, its steps get the next numbers
            opening = doc.Name not in self.seen
            self.seen.add(doc.Name)
            if not opening and App.getActiveTransaction():
                return  # (brought back in front under a dialog: not into its undo step; that one's end keeps them)
            model_names.keep_all(doc, opening=opening)
        except Exception as exc:
            from . import warn

            warn("parameters: model parameter names: %s" % exc)

    def slotCreatedDocument(self, doc):
        """A design made or opened (a closed one's name can come back): not seen yet."""
        try:
            self.seen.discard(doc.Name)
            _kept.discard(doc.Name)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            self.seen.discard(doc.Name)
            _kept.discard(doc.Name)
        except Exception:
            pass

    def slotStartSaveDocument(self, doc, _filename):
        """The formulas FreeCAD would not read back go into the file in the sketch's own
        property (keep_dotted_formulas), as they are now: a dimension may have been renamed or
        deleted since they were bound."""
        try:
            for sketch in doc.findObjects("Sketcher::SketchObject"):
                keep_dotted_formulas(sketch)
        except Exception as exc:
            from . import warn

            warn("parameters: formulas not kept: %s" % exc)

    def _rebind(self, doc):
        try:
            name = doc.Name
            gui_doc = None
            modified = None
            if App.GuiUp:
                import FreeCADGui as Gui

                gui_doc = Gui.getDocument(name)
                modified = bool(gui_doc.Modified) if gui_doc is not None else None
            moved = fix_document(doc)
            if moved:
                from . import log

                log(
                    "parameters: %d sketch formula(s) of %s bound FreeCAD's way"
                    % (moved, doc.Label)
                )
                if modified is False:
                    gui_doc.Modified = False  # opening a design does not change it
        except Exception as exc:
            from . import warn

            warn("parameters: sketch formulas not re-bound: %s" % exc)


_opened = {"observer": None}


def watch_opened_designs():
    """Re-bind sketch formulas of every design opened from now on, and of the open ones."""
    if _opened["observer"] is not None:
        return
    _opened["observer"] = _Opened()
    App.addDocumentObserver(_opened["observer"])
    for doc in App.listDocuments().values():
        try:
            fix_document(doc)
        except Exception:
            pass


# -- reading what a person typed, in this design -------------------------------------------------
def _host(doc):
    """An object that can compute a formula for this design (FreeCAD computes them in the
    context of an object), or None in a design with no objects."""
    host = container(doc)
    if host is None and doc.Objects:
        host = doc.Objects[0]
    return host


def compute(doc, expr, host=None):
    """The value of a formula in FreeCAD's spelling: a Quantity, a number or a bool."""
    host = host or _host(doc)
    if host is not None:
        return host.evalExpression(expr)
    return App.Units.Quantity(expr)  # an empty design: arithmetic only


_SIZE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?) ([A-Za-z]+)(?![\w(])")


def _sum_of(expr, kind):
    """The value of a sum of sizes that is a length or an angle as a whole ("1 mm/2"), in a design
    with nothing in it: FreeCAD's reader of quantities takes no sum with units, and "1/2" typed for
    the first size of a new design was "not a value"."""
    number = _SIZE.sub(lambda m: "(%s*%r)" % (m.group(1), core.per_unit(m.group(2))), expr)
    unit = {"length": "mm", "angle": "deg"}[kind]
    return App.Units.Quantity("%r %s" % (typed_number.worked_out(number), unit))


def _kind_of_value(value):
    unit = getattr(value, "Unit", None)
    if unit is None or unit == App.Units.Unit():
        return "number"
    if unit == App.Units.Quantity("1 mm").Unit:
        return "length"
    if unit == App.Units.Quantity("1 deg").Unit:
        return "angle"
    return str(getattr(unit, "Type", "") or "other").lower()


def _resolver(doc):
    def resolve(text):
        kind = _kind_of_value(compute(doc, text))
        return kind if kind in ("length", "angle", "number") else None

    return resolve


def check_new(doc, name):
    """Raise ParameterError unless `Name = value` typed in a value box can make `name`."""
    if name in user_names(doc) or name in parameters_text.names(doc):
        raise core.ParameterError(
            tr("A parameter named '{name}' already exists: type {name} to use it, or change its "
               "value in MODIFY > Change Parameters.", name=name)
        )
    core.check_name(name)


def read(doc, text, expect=None, create=False, unit=None, skip=None, comment=""):
    """Understand what a person typed in a value box of this design: a number ("25",
    "1 in"), a parameter or formula Fusion's way ("Head_Length", "Arm_Length + 5",
    "min(100; max(45; Arm_Length))"), or `Name = value`, which makes the user parameter
    `Name` and uses it (`create`; Fusion's quick way to make a parameter).

    `expect`: what the box takes ("length", "angle", "number", or a field's unit "mm" /
    "deg" / ""; None for anything). `unit`: what a length without a unit is in (the design's
    units when None). `skip`: a parameter the formula may not name (itself).
    Returns parameters_core.Read with `.value` computed (mm, degrees or a number) and
    `.created` (the parameter made, or None). Raises ParameterError with the reason, in
    words for the person."""
    expect = core.KIND_OF.get(expect, expect)
    name, rest = core.split_assignment(text)
    if name is not None:
        if not create:
            raise core.ParameterError(
                tr("'{name}' cannot be made here: add it in MODIFY > Change Parameters.", name=name)
            )
        check_new(doc, name)
        first = read(doc, rest, expect, unit=unit)
        kind = first.kind if first.kind in ("length", "angle", "number") else expect
        new_unit = {"length": unit or design_unit(doc), "angle": "deg"}.get(kind, "")
        add_user(doc, name, new_unit, rest, comment)
        _work_out(doc, name)
        out = read(doc, name, expect, unit=unit)
        out.created = name
        return out
    every = kinds(doc)  # (worked out once: it lists every parameter)
    params = dict(every)
    if skip is not None:
        params.pop(skip, None)
    length_unit = unit if unit in core.LENGTH_UNITS else design_unit(doc)
    angle_unit = unit if unit in core.ANGLE_UNITS else "deg"
    # a sketch dimension named in the formula (d6 * 2, "d6 (Sketch 2)"): its constraint
    typed = rest
    extra, spelled = {}, {}
    if core.names_a_dimension(rest, every):
        rest, extra, spelled = core.with_dimensions(rest, dimension_entries(doc), set(every))
        primitive_sizes.ready(doc, spelled.values())
    params.update(extra)
    try:
        out = core.read(
            rest, params, length_unit, expect, True, _resolver(doc), angle_unit, spelled=spelled
        )
    except core.ParameterError as mine:
        # (only when that is what is wrong: "w +" typed for w ends too early)
        if skip is not None and skip in every and getattr(mine, "name", None) == skip:
            raise core.ParameterError(tr("'{name}' cannot be worked out from itself.", name=skip))
        # something FreeCAD's formulas can do that Fission 180's reader does not know. (Not a
        # bare word: FreeCAD would take it for a property of whatever object works the formula
        # out: "Visibility" was 1 mm, "Label" a raw error, 2026-12-21 hunt.)
        try:
            # Nor a sign no formula has: FreeCAD's reader leaves it out ("w!" was w).
            if isinstance(mine, (core.UnknownName, core.UnknownSign, core.DoubtfulNumber)):
                raise mine
            names = user_names(doc)
            if skip is not None and skip in names:
                names.remove(skip)
            expr = core.to_freecad(typed, names)
            compute(doc, expr)
        except Exception:
            if isinstance(mine, core.UnknownName) and mine.name in parameters_text.names(doc):
                raise core.ParameterError(
                    tr("'{name}' is a text, and a size needs a number. A text goes in a sketch's Text "
                       "or in another text.", name=mine.name)
                )
            if isinstance(mine, core.UnknownName) and not every:
                raise core.ParameterError(
                    str(mine) + " " + tr("This design has no user parameters yet (MODIFY > Change Parameters, "
                                         "or type {name} = a value).", name=mine.name)
                )
            raise mine
        out = core.Read()
        out.freecad, out.formula = expr, core.from_freecad(expr)
    out.created = None
    if every and out.freecad:
        out.freecad = core.held_by(out.freecad, user_names(doc))
    if out.plain:
        core.refuse_endless(typed, out.value, out.kind)
        return out
    try:
        try:
            value = compute(doc, out.freecad)
        except Exception:
            if _host(doc) is not None or out.kind not in ("length", "angle"):
                raise
            value = _sum_of(out.freecad, out.kind)
    except Exception as exc:
        dotted = _dotted_dimension(doc, typed)
        if dotted:
            raise core.ParameterError(dotted)
        raise core.ParameterError(tr("'{typed}' is not a value here: {error}", typed=typed, error=_reason(exc)))
    found = _kind_of_value(value)
    if expect is not None and found != expect:
        if found == "number" and out.kind is None and expect in ("length", "angle"):
            # a formula on other objects' values without a unit: in the design's units
            out.freecad = "(%s) * 1 %s" % (
                out.freecad,
                length_unit if expect == "length" else "deg",
            )
            out.formula = core.from_freecad(out.freecad)
            try:
                value = compute(doc, out.freecad)
            except Exception:  # (a text, a list, a shape: "None", "str(5)")
                raise core.ParameterError(tr("'{typed}' is not a number.", typed=typed))
            found = expect  # (it is one now: 1e300 was no length, and passed a length's limit)
        else:
            raise core.ParameterError(core.other_kind(
                typed, core.KIND_WORDS.get(found) or tr("a value in {unit}", unit=found), expect))
    out.kind = found if found in ("length", "angle", "number") else out.kind
    try:
        out.value = float(getattr(value, "Value", value))
    except Exception:
        raise core.ParameterError(tr("'{typed}' is not a number.", typed=typed))
    core.refuse_endless(typed, out.value, out.kind)
    return out


def _work_out(doc, name):
    """A parameter just made from a formula (`Hgt = Wid / 2` typed in a value box) gets its
    value now: FreeCAD works a formula out at the next recompute, and until then the
    parameter read 0 (the box refused "The value must be more than 0", a dimension bound to
    it would have been made 0). Only the Parameters object is recomputed."""
    obj = container(doc)
    if obj is None:
        return
    prop = core.prop_name(name)
    if any(path.lstrip(".") == prop for path, _expr in obj.ExpressionEngine):
        obj.recompute()


# -- the parameters an open dialog's value boxes made ---------------------------------------------
# A dialog (taskui.Panel) holds one undo step open while it is open; `Name = value` typed in one
# of its boxes makes the parameter inside that step (Cancel takes it back with the step, OK keeps
# it). Two things were left over: a value refused after its parameter was made (a preview that
# cannot be built: "too big", "must not be 0") kept the parameter, so typing `Name = other` in
# the box said "already exists" and the box was stuck; and a parameter a box made, then replaced
# by another value in that box, stayed behind unused after OK. So the dialog remembers what its
# boxes made and what each box holds now (read_in_dialog), and its end (dialog_ended) removes a
# parameter it made that no box names any more and nothing uses (OK), or every one it made
# that is still there (Cancel: one made outside the dialog's undo step too).
_DIALOG = {}  # document name -> {"made": {name: box}, "texts": {box: text}}


def dialog_started(doc):
    """A dialog opened its undo step: nothing made by its boxes yet."""
    try:
        _DIALOG[doc.Name] = {"made": {}, "texts": {}}
    except Exception:
        pass


def read_in_dialog(doc, text, expect=None, box=None):
    """read(create=True) for a value box of an open dialog (`box`: the box, any object).
    `Name = value` makes the parameter inside the dialog's undo step, remembered as this
    dialog's; typed again in this dialog for a name it made, the parameter takes the new value
    (its first one was refused, or changed) instead of "already exists"."""
    state = _DIALOG.setdefault(doc.Name, {"made": {}, "texts": {}})
    name, rest = core.split_assignment(text)
    if name is not None and name in state["made"] and name in user_names(doc):
        read(doc, rest, expect)  # (the new value is checked first: refused, nothing changes)
        set_user(doc, name, rest)
        _work_out(doc, name)
        out = read(doc, name, expect)
        out.created = name
    else:
        out = read(doc, text, expect, create=True)
        if out.created:
            state["made"][out.created] = box
    state["texts"][box] = text
    return out


def dialog_ended(doc, ok):
    """The dialog closes its undo step (OK: call it before the step is committed, so what it
    removes is in that step; Cancel: after the step was taken back). OK: a parameter its boxes
    made that no box names now and nothing uses is removed; the others stay. Cancel: every one
    it made that is still there is removed. Returns the names removed."""
    try:
        state = _DIALOG.pop(doc.Name, None)
    except Exception:
        return []
    if not state or not state["made"]:
        return []
    named = set()
    for text in state["texts"].values():
        named |= _names_in(text)
    gone = []
    for name in state["made"]:
        try:
            if name not in user_names(doc):
                continue  # (taken back with the dialog's undo step)
            if ok and (name in named or _users_of(doc, name)):
                continue
            remove_user(doc, name)
            gone.append(name)
        except Exception:
            continue  # (used after all: it stays)
    if gone:
        from . import log

        log(
            "parameters: %s made in the dialog and %s: removed"
            % (", ".join(gone), "no longer used" if ok else "the dialog was cancelled")
        )
    return gone


def read_typed(doc, text, expect=None, check=None):
    """read() for a value box that has no undo step of its own open (a box of a sketch
    drawing tool): `Name = value` makes the parameter in an undo step of its own.
    `check(got)`: the box's own limits (raises with the reason: "more than 0"), tried inside
    that step, so a value the box refuses makes no parameter (`Len=0mm` left Len behind,
    known issue): the parameter and its value are one step, as in the dimension box."""
    name, _rest = core.split_assignment(text)
    if name is None:
        got = read(doc, text, expect)
        if check is not None:
            check(got)
        return got
    doc.openTransaction("Add Parameter")  # no-tr
    try:
        got = read(doc, text, expect, create=True)
        if check is not None:
            check(got)
    except Exception:
        transactions.close(doc, abort=True)
        raise
    transactions.close(doc)
    return got


_LENGTH_CONSTRAINTS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter")


def bind_typed(sketch, first, fields):
    """A sketch tool made a shape from values typed in its boxes: the dimensions it added
    (constraints from index `first`) for the boxes that took a parameter or a formula
    (`field.formula`, FreeCAD's spelling; `field.typed`, its value in mm or radians) get
    that formula, so they follow the parameter like a dimension typed afterwards. Returns
    how many dimensions were bound."""
    engine = expressions_of(sketch)
    constraints = sketch.Constraints
    taken = set()
    for field in fields:
        formula = getattr(field, "formula", None)
        typed = getattr(field, "typed", None)
        if not formula or typed is None:
            continue
        angle = getattr(field, "kind", "") == "angle"
        for i in range(first, len(constraints)):
            c = constraints[i]
            path = ".Constraints[%d]" % i
            if i in taken or path in engine or not c.Driving:
                continue
            if angle != (c.Type == "Angle") or (not angle and c.Type not in _LENGTH_CONSTRAINTS):
                continue
            value = c.Value
            if abs(abs(value) - abs(typed)) < 1e-6:
                expr = formula
            elif c.Type == "Radius" and abs(abs(value) * 2 - abs(typed)) < 1e-6:
                expr = "(%s) / 2" % formula  # a diameter typed, a radius dimension made
            elif c.Type == "Diameter" and abs(abs(value) / 2 - abs(typed)) < 1e-6:
                expr = "(%s) * 2" % formula
            else:
                continue
            if value * typed < 0:
                expr = "-(%s)" % expr  # FreeCAD keeps a dimension's direction in its sign
            set_expression(sketch, path, expr)
            taken.add(i)
            break
    return len(taken)


def _names_in(text):
    import re

    return set(re.findall(r"[^\W\d]\w*", text or ""))


def _dotted_dimension(doc, text):
    """Why a formula cannot use a sketch dimension called with a dot (base.width, as the AI
    tools name a shape's), when `text` names one; else "". FreeCAD spells a reference to it
    Sketch.Constraints.base.width once a constraint is deleted, cannot read that back, and the
    formula stops following and is gone when the design is opened again (2026-12-21)."""
    names = re.findall(r"(?<![\w.])[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", text or "")
    if not names:
        return ""
    try:
        for sketch in doc.findObjects("Sketcher::SketchObject"):
            held = {c.Name for c in sketch.Constraints if c.Name}
            for name in names:
                if name in held:
                    return (
                        tr("'{name}' is a dimension of {sketch}, and a formula cannot use a name with a dot "
                           "in it. Make a parameter for that size (MODIFY > Change Parameters), give "
                           "'{name}' the parameter as its value, and use the parameter here.",
                           name=name, sketch=sketch.Label)
                    )
    except Exception:
        pass
    return ""


def _reason(exc):
    """FreeCAD's words for a formula it cannot compute, in plain language."""
    text = str(exc).strip().splitlines()[0] if str(exc).strip() else exc.__class__.__name__
    low = text.lower()
    if "unit mismatch" in low or "same unit" in low or "not matching unit" in low:
        return tr("its values do not have the same kind of unit (a length with an angle or a number).")
    if "failed to parse" in low or "syntax error" in low:
        return tr("it is not a formula Fission 180 can read.")
    missing = re.search(r"property '([^']*)' not found in '([^']*)'", text, re.I)
    if missing:
        return tr("there is no parameter, dimension or step called '{name}'.", name=missing.group(2))
    if "divisible by root" in low:
        return (
            tr("a root needs a number or an area in it, not a length (sqrt(A * B), or "
            "sqrt(A / 1 mm) * 1 mm).")
        )
    if "out of bound" in low:
        return tr("there is no constraint with that number (get_sketch lists them).")
    if "division by zero" in low or "divide by zero" in low or "modulo" in low:
        return tr("it divides by zero.")
    return text


def value_of(doc, text, expect=None):
    """The value typed ("25", "Arm_Length / 2"): a float in mm, degrees or a number."""
    return read(doc, text, expect).value


# -- sketch dimensions named in formulas (d6 * 2) -------------------------------------------------
def dimension_entries(doc, features=True):
    """The model parameters a formula can name: [{"name": "d6", "where": [the step's timeline
    name, its label, its object name], "kind": "length" / "angle" / "number", "spelled":
    "Sketch.Constraints[4]" or "Pad.Length", "ambiguous": two parameters have the name,
    "shown": "d6" or "d6 (Sketch 2)", "sketch" and "index" (a sketch dimension) or "object"
    and "path" (a step's size, model_names)}]. A dimension that was given a name (FreeCAD's
    constraint Name: Change Parameters lists it by it) is named by it, when it is a word a
    formula can hold ("Hole1.diameter" is not); it is spelled by its place too (FreeCAD
    reads Sketch.Constraints.h as hours). `features`: the steps' sizes too (not needed to
    show a sketch dimension's name: quicker)."""
    from . import sketch_dimension_names

    out = []
    try:
        all_names = sketch_dimension_names.doc_names(doc)
    except Exception:
        return out
    steps = _LazySteps(doc)
    for sketch_name, found in all_names.items():
        sketch = doc.getObject(sketch_name)
        if sketch is None:
            continue
        try:
            constraints = sketch.Constraints
        except Exception:
            continue
        for index, name in sorted(found.items()):
            c = constraints[index]
            if c.Type not in DIMENSION_TYPES or not _IDENTIFIER.match(name or ""):
                continue
            out.append(
                {
                    "name": name,
                    "where": _where(sketch, steps),
                    "kind": "angle" if c.Type == "Angle" else "length",
                    # (FreeCAD holds one that measures leftwards, downwards or clockwise as a
                    # negative number: its name stands for its size, as Change Parameters
                    # shows it; "d1 * 2" gave -66 for a 33 mm one)
                    "spelled": ("abs(%s.Constraints[%d])" if c.Value < 0 else "%s.Constraints[%d]")
                    % (sketch.Name, index),
                    "sketch": sketch.Name,
                    "index": index,
                    "object": None,
                    "path": None,
                }
            )
    if features:
        from . import model_names

        rows = feature_rows(doc)
        names, _new = model_names.names(doc, rows, all_names)
        _LISTED.get(doc.Name, {}).update(names=names, sketch_names=all_names)
        for row in rows:
            name = names.get((row["object"], row["path"]))
            spelled = _spelled(doc, row)
            if not spelled or not _IDENTIFIER.match(name or "") or row["kind"] is None:
                continue
            owner = doc.getObject(row["step"])
            out.append(
                {
                    "name": name,
                    "where": _where(owner, steps),
                    "kind": row["kind"],
                    "spelled": spelled,
                    "sketch": None,
                    "index": None,
                    "object": row["object"],
                    "path": row["path"],
                }
            )
    counts = {}
    for entry in out:
        counts[entry["name"]] = counts.get(entry["name"], 0) + 1
    for entry in out:
        entry["ambiguous"] = counts[entry["name"]] > 1
        entry["shown"] = (
            "%s (%s)" % (entry["name"], entry["where"][0]) if entry["ambiguous"] else entry["name"]
        )
    return out


class _LazySteps:
    """_step_names(doc), worked out the first time a name is asked for."""

    def __init__(self, doc):
        self.doc, self.found = doc, None

    def get(self, name):
        if self.found is None:
            self.found = _step_names(self.doc)
        return self.found.get(name)


def _where(obj, steps):
    """[the timeline's name of `obj`, its label, its object name] (what "d6 (...)" takes)."""
    step = steps.get(obj.Name) or obj.Label
    return [step] + [w for w in (obj.Label, obj.Name) if w != step]


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _name_reference(owner, which):
    """parameters_core's namer: the name to show for a sketch dimension's reference
    (owner: the sketch's object name or label, which: the constraint index or name)."""
    try:
        docs = [App.ActiveDocument] + list(App.listDocuments().values())
        for doc in docs:
            if doc is None:
                continue
            sketch = doc.getObject(owner)
            if sketch is None:
                found = doc.getObjectsByLabel(owner)
                sketch = found[0] if found else None
            if sketch is not None and isinstance(which, tuple):
                return _step_size_name(doc, sketch, which[1])
            if sketch is None or not sketch.TypeId.startswith("Sketcher::SketchObject"):
                continue
            if isinstance(which, str):  # (FreeCAD writes a named one by its name)
                found = [i for i, c in enumerate(sketch.Constraints) if c.Name == which]
                if not found:
                    return None
                which = found[0]
            entries = _ENTRIES.get(doc.Name)
            if entries is None:
                entries = dimension_entries(doc, features=False)
            for entry in entries:
                if entry["sketch"] == sketch.Name and entry["index"] == which:
                    return entry["shown"]
            return None
    except Exception:
        return None
    return None


def _step_size_name(doc, obj, path):
    """The name to show for a step size named in a formula (Pad.Length: d7), or None."""
    spelled = "%s.%s" % (obj.Name, path)
    entries = _ENTRIES.get(doc.Name)
    if entries is not None:
        for entry in entries:
            if entry["spelled"] == spelled:
                return entry["shown"]
        return None
    from . import model_names

    names = model_names.stored(obj)
    name = names.get("." + path if path == OFFSET_PATH[1:] else path)
    name = name or names.get(primitive_sizes.path_of(path))
    return name if name and _IDENTIFIER.match(name) else None


core.set_reference_namer(_name_reference)


_CONSTRAINT_REFS = re.compile(
    r"(?<![A-Za-z0-9_.])(?:<<([^<>]+)>>|([A-Za-z_][A-Za-z0-9_]*))?\.?Constraints"
    r"(?:\[(\d+)\]|\.([A-Za-z_][A-Za-z0-9_]*))"
)


def _sketch_refs(sketch, obj, expr):
    """The constraint indices of `sketch` that the formula `expr` of `obj` names."""
    names = {sketch.Name, sketch.Label}
    by_name = {}
    try:
        by_name = {c.Name: i for i, c in enumerate(sketch.Constraints) if c.Name}
    except Exception:
        pass
    names |= set(by_name)
    out = []
    for match in _CONSTRAINT_REFS.finditer(expr):
        owner = match.group(1) or match.group(2)
        if owner is None:
            if obj is not sketch:
                continue  # (".Constraints[n]": that object's own)
        elif owner not in names:
            continue
        index = match.group(3)
        index = int(index) if index is not None else by_name.get(match.group(4))
        if index is not None:
            out.append(index)
    return out


def _dimension_refs(doc, sketch, indices):
    """[(constraint index, object, formula path, who)] of the formulas (another step,
    another sketch's dimension, a user parameter, another dimension of the same sketch)
    that name the sketch's dimensions `indices`; `who` as the timeline names it."""
    wanted = set(indices)
    if not wanted:
        return []
    labels = None
    holder = container(doc)
    out = []
    for obj in doc.Objects:
        try:
            engine = obj.ExpressionEngine
        except Exception:
            continue
        for path, expr in engine:
            if "Constraints" not in expr:
                continue
            for index in _sketch_refs(sketch, obj, expr):
                if index not in wanted:
                    continue
                if obj is sketch and path.lstrip(".") == "Constraints[%d]" % index:
                    continue  # (its own formula)
                if labels is None:
                    labels = _step_names(doc)
                if obj is holder:
                    who = tr("the parameter {name}", name=core.display_name(path.lstrip(".")))
                elif obj is sketch:
                    who = tr("another dimension of {sketch}", sketch=labels.get(sketch.Name) or sketch.Label)
                else:
                    who = labels.get(_construction_of(obj).Name) or _construction_of(obj).Label
                out.append((index, obj, path, who))
    return out


def dimension_users(doc, sketch, indices):
    """{constraint index: [what uses it]} of the sketch dimensions `indices` named in another
    formula (another step, another sketch's dimension, a user parameter, or another
    dimension of the same sketch), as the timeline names them."""
    found = {}
    for index, _obj, _path, who in _dimension_refs(doc, sketch, indices):
        found.setdefault(index, [])
        if who not in found[index]:
            found[index].append(who)
    return found


def _used_sentence(parts):
    """[(name, [who])] -> "d6 is used by: Extrude 1, the parameter A. Change those first." """
    return tfmt(
        "{uses}. {advice}",
        uses=tjoin("; ", [tr("{name} is used by: {users}", name=name, users=tjoin(", ", who)) for name, who in parts]),
        advice=tr("Change those first."),
    )


def refuse_dimension_delete(sketch, indices):
    """The sentence that refuses deleting the dimensions `indices` of `sketch` when a
    formula names one (as a used parameter is refused), or ""."""
    users = dimension_users(sketch.Document, sketch, indices)
    if not users:
        return ""
    from . import sketch_dimension_names

    names = sketch_dimension_names.names(sketch)
    return _used_sentence(
        [(names.get(index, "d%d" % (index + 1)), who) for index, who in sorted(users.items())]
    )


def dimension_uses(sketch):
    """What formulas use the sketch's dimensions now: {name: {"type", "value", "who",
    "refs": [(object name, formula path)]}} (taken_away compares a step with it)."""
    from . import sketch_dimension_names

    try:
        names = sketch_dimension_names.names(sketch)
        constraints = sketch.Constraints
        out = {}
        for index, obj, path, who in _dimension_refs(sketch.Document, sketch, list(names)):
            name = names.get(index)
            if name is None or index >= len(constraints):
                continue
            c = constraints[index]
            use = out.setdefault(
                name, {"type": c.Type, "value": c.Value, "who": [], "refs": []}
            )
            if who not in use["who"]:
                use["who"].append(who)
            use["refs"].append((obj.Name, path))
        return out
    except Exception:
        return {}


def taken_away(sketch, before):
    """The sentence that refuses a change of the sketch (a Trim, a Break, a curve deleted
    with its dimensions...) that took away a dimension a formula used, as Delete refuses it;
    "" when none went. `before`: dimension_uses(sketch) before the change. A formula that
    still names a dimension of the same kind and size (FreeCAD moved it to the curve left)
    is fine; FreeCAD would otherwise point the formula at the next dimension without a word,
    or leave it broken."""
    if not before:
        return ""
    from . import sketch_dimension_names

    try:
        present = set(sketch_dimension_names.names(sketch).values())
        doc = sketch.Document
        gone = []
        for name, use in before.items():
            if name in present or _still_named(doc, sketch, use):
                continue
            gone.append((name, use["who"]))
        return _used_sentence(gone) if gone else ""
    except Exception:
        return ""


def _still_named(doc, sketch, use):
    """Every formula that named the dimension `use` names one of the same kind and size."""
    return _pointed(doc, sketch, use) is not None


def _pointed(doc, sketch, use):
    """{constraint index} of the dimensions of the same kind and size as `use` that the
    formulas which named it name now; None when one of them names none."""
    constraints = sketch.Constraints
    found = set()
    for obj_name, path in use["refs"]:
        obj = doc.getObject(obj_name)
        expr = dict(obj.ExpressionEngine).get(path) if obj is not None else None
        if not expr:
            continue  # (the formula went with the change: nothing names it any more)
        same = [
            i
            for i in _sketch_refs(sketch, obj, expr)
            if 0 <= i < len(constraints)
            and constraints[i].Type == use["type"]
            and abs(constraints[i].Value - use["value"]) < 1e-9
        ]
        if not same:
            return None
        found.update(same)
    return found


def carry_names(sketch, before):
    """A change that moved a dimension a formula uses onto the curves left (FreeCAD keeps
    the height of a deleted or broken side on what is left) keeps its name: Height stays
    Height, not a new number. `before`: dimension_uses(sketch) before the change. Returns
    how many names were carried. Never raises."""
    if not before:
        return 0
    from . import sketch_dimension_names

    try:
        mapping = sketch_dimension_names._stored(sketch)
        if mapping is None:
            return 0
        present = set(sketch_dimension_names.names(sketch).values())
        keys = dict(sketch_dimension_names._keys(sketch))
        carried = 0
        for name, use in before.items():
            if name in present:
                continue
            found = _pointed(sketch.Document, sketch, use)
            if not found or len(found) != 1:
                continue
            key = keys.get(found.pop())
            if key is not None:
                mapping[key] = name
                carried += 1
        if carried:
            setattr(sketch, sketch_dimension_names.PROP, mapping)
        return carried
    except Exception:
        return 0


def model_parameters(doc):
    """[{owner, object, path, label, value, unit, expression, shown, favorite, kind}] for
    every dimension in the design. `value` is in mm / degrees; `shown` is what the Expression
    column shows (the formula, or the value in the design's units)."""
    # the sketch dimensions' names are worked out once for the whole list (each formula that
    # names one asks for them again: _name_reference)
    _LISTED[doc.Name] = {"rows": {}}
    try:
        entries = _ENTRIES[doc.Name] = dimension_entries(doc)
        return _model_parameters(doc, entries)
    finally:
        _ENTRIES.pop(doc.Name, None)
        _LISTED.pop(doc.Name, None)


_ENTRIES = {}  # design name: its dimension_entries, while model_parameters lists it
# design name: what was read of it, while model_parameters lists it: "rows" {object: its rows, the formulas as FreeCAD
# holds them}, "names" (model_names.names) and "sketch_names" (sketch_dimension_names.doc_names)
_LISTED = {}


def _model_parameters(doc, entries):
    rows = []
    stars = set(favorites(doc))
    length_unit = design_unit(doc)
    all_names = _LISTED[doc.Name].get("sketch_names")
    shown_names = {(e["sketch"], e["index"]): e["shown"] for e in entries if e["sketch"]}
    step_names = {(e["object"], e["path"]): e["shown"] for e in entries if not e["sketch"]}
    step_names_raw = _LISTED[doc.Name].get("names")
    # (the groups keep the objects' labels: scenarios and scripts find them by it)
    for obj in doc.Objects:
        found = []
        if obj.TypeId == "Sketcher::SketchObject":
            expressions = expressions_of(obj)
            from . import sketch_dimension_names

            # (each dimension's name kept with the sketch: d6 stays d6 when d5 is deleted; a
            # name two old sketches share is shown with its sketch: "d6 (Sketch 2)")
            if all_names is None:
                all_names = sketch_dimension_names.doc_names(doc)
            dimension_names = all_names.get(obj.Name, {})
            for i, constraint in enumerate(obj.Constraints):
                if constraint.Type not in DIMENSION_TYPES or not constraint.Driving:
                    continue
                if constraint.InVirtualSpace:
                    continue  # the unseen ties of a sketch pattern or offset: not parameters
                path = ".Constraints[%d]" % i
                label = (
                    shown_names.get((obj.Name, i))
                    or constraint.Name
                    or dimension_names.get(i)
                    or "d%d" % (i + 1)
                )
                quantity = obj.getDatum(i)
                expr = expressions.get(path, "")
                if not expr and constraint.Name:
                    expr = expressions.get(".Constraints.%s" % constraint.Name, "")
                row = _row(obj, path, label, quantity, expr)
                row["name"] = label
                row["parameter"] = DIMENSION_WORDS.get(constraint.Type) or tr("Dimension")
                # (_leftward's answer, without the list of all dimensions made again for each)
                row["leftward"] = constraint.Type in SIGNED + ("Angle",) and quantity.Value < 0
                found.append(row)
        else:
            found = _shown_rows(doc, obj)
            for row in found:
                key = (row["object"], row["path"])
                name = step_names.get(key)
                if name is None:  # (a size no formula can name: its name all the same)
                    if step_names_raw is None:
                        from . import model_names

                        step_names_raw = model_names.names(doc, sketch_names=all_names)[0]
                    name = step_names_raw.get(key, "")
                row["name"] = name
                row["parameter"] = row["label"]
        for row in found:
            row["owner"] = obj.Label
            unit = {"length": length_unit, "angle": "deg"}.get(row["kind"], "")
            row["display_unit"] = unit
            size, formula = row["value"], row["expression"]
            if row.get("leftward"):  # (the size: its minus is the direction, _set keeps it)
                size, formula = abs(size), core.without_minus(formula)
            row["size"], row["typed"] = size, formula  # (what the AI tools give and take)
            row["shown"] = formula or value_text(size, unit)
            row["display"] = value_text(size, unit)
            row["favorite"] = model_key(row) in stars
        rows.extend(found)
    return rows


# What a sketch dimension is, in Change Parameters' Parameter column (**Guess**: Fusion's words)
DIMENSION_WORDS = {
    "Distance": tr("Linear Dimension"),
    "DistanceX": tr("Horizontal Dimension"),
    "DistanceY": tr("Vertical Dimension"),
    "Radius": tr("Radial Dimension"),
    "Diameter": tr("Diameter Dimension"),
    "Angle": tr("Angular Dimension"),
}


def _object_rows(obj, expressions, raw=False):
    """The model parameter rows of a step that is no sketch (its sizes). `raw`: formulas as
    FreeCAD holds them (not shown the person's way: quicker, for the names alone)."""
    if obj.TypeId in _ORIGINS:
        return []
    if _is_construction(obj):
        return _construction_rows(obj, raw)
    if getattr(obj, "Fission180Type", "") == "Coil":
        return _coil_rows(obj)
    if getattr(obj, "Fission180Pipe", ""):
        return _pipe_rows(obj, raw)
    if primitive_sizes.is_primitive(obj):
        return primitive_sizes.rows(obj)
    sizes = _pattern_sizes(obj)
    if sizes is not None:
        return [
            _row(
                obj,
                prop,
                label,
                sizes.value(obj, prop),
                sizes.unwrapped(expressions.get(prop, "")),
                raw,
            )
            for prop, label in sizes.rows(obj)
        ]
    return [
        _row(obj, prop, label, getattr(obj, prop), expressions.get(prop, ""), raw)
        for prop, label in _props_of(obj)
    ]


# (each part and body has eight of them, most of the objects of a big design. CONSTRUCT's own are PartDesign::Plane ...)
_ORIGINS = {"App::Origin", "App::Plane", "App::Line", "App::Point"}


def _raw_rows(obj):
    """_object_rows with the formulas as FreeCAD holds them: made once for a whole list of model_parameters."""
    listed = _LISTED.get(obj.Document.Name)
    if listed is None:
        return _object_rows(obj, expressions_of(obj), raw=True)
    kept = listed["rows"]
    if obj.Name not in kept:
        kept[obj.Name] = _object_rows(obj, expressions_of(obj), raw=True)
    return [dict(row) for row in kept[obj.Name]]


def _shown_rows(doc, obj):
    """_object_rows with the formulas as a person writes them."""
    if getattr(obj, "Fission180Type", "") == "Coil" or primitive_sizes.is_primitive(obj):
        # (they give their formulas the person's way themselves, by the names of the sizes: those kept in _LISTED were
        # read before the names were known, "Cylinder.Fission180Diameter * 2" for "d3 * 2")
        return _object_rows(obj, expressions_of(obj))
    rows = _raw_rows(obj)
    for row in rows:
        row["expression"] = core.from_freecad(row["expression"], row["object"])
    return rows


def _pattern_sizes(obj):
    """pattern_sizes when `obj` is a pattern whose sizes go through it, else None."""
    if not getattr(obj, "Fission180Type", ""):
        return None
    from . import pattern

    if pattern.kind_of(obj) is None:
        return None
    from . import pattern_sizes

    return pattern_sizes if pattern_sizes.rows(obj) is not None else None


def feature_rows(doc, objs=None):
    """The model parameter rows of every step that is no sketch (or of `objs`), in the timeline's
    order, each with "step": the object it is listed under (model_names numbers them)."""
    rows = []
    for obj in doc.Objects if objs is None else objs:
        if obj.TypeId == "Sketcher::SketchObject":
            continue
        try:
            found = _raw_rows(obj)
        except Exception:
            continue
        for row in found:
            row["step"] = obj.Name
        rows.extend(found)
    return rows


def _spelled(doc, row):
    """FreeCAD's spelling of a step size in a formula (Pad.Length), or None."""
    path = row["path"]
    if path == OFFSET_PATH:
        return "%s%s" % (row["object"], OFFSET_PATH)
    if path.startswith(primitive_sizes.PATH):
        return primitive_sizes.spelled(row["object"], path)
    if path.startswith(COIL_PATH):
        try:
            from . import coil, primitives

            feature = doc.getObject(row["object"])
            section = None
            for name in primitives.load_meta(feature, coil.META).get("helpers", []):
                helper = doc.getObject(name)
                if helper is not None and isinstance(
                    getattr(helper, "Proxy", None), coil.CoilSection
                ):
                    section = helper
            _ref, options = coil.read(feature)
            targets = coil._formula_targets(feature, section, options["type"])
            obj, prop = targets[path[len(COIL_PATH) :]][0]
            return "%s.%s" % (obj.Name, prop)
        except Exception:
            return None
    if not _IDENTIFIER.match(path):
        return None
    obj = doc.getObject(row["object"])
    sizes = _pattern_sizes(obj) if obj is not None else None
    if sizes is not None and not sizes.plain(obj, path):
        return None  # (FreeCAD's property is not the number shown: no formula may name it)
    return "%s.%s" % (row["object"], path)


# Properties every object has, or that are no size of a step: never listed.
_NOT_PARAMETERS = {
    "Label",
    "Label2",
    "Placement",
    "Visibility",
    "AttachmentOffset",
    "MapPathParameter",
}
_NUMBER_TYPES = (
    "App::PropertyLength",
    "App::PropertyDistance",
    "App::PropertyAngle",
    "App::PropertyQuantity",
    "App::PropertyQuantityConstraint",
    "App::PropertyInteger",
    "App::PropertyIntegerConstraint",
    "App::PropertyFloat",
    "App::PropertyFloatConstraint",
)
_QUIET_GROUPS = {"Base", "Fission180", "Attachment", "Part Design", "Refine"}  # no-tr


def _words(prop):
    """'InsideThickness' -> 'Inside Thickness'."""
    import re

    moved = re.fullmatch(r"Formula([DR])([xyz])", prop)  # (a Move's formulas: move.NUMBERS)
    if moved:
        return "%s %s" % (moved.group(2).upper(), {"D": "Distance", "R": "Angle"}[moved.group(1)])
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", prop)


def _label(prop):
    """_words, with the translation of them that there is (looked for only when it is shown: this runs for every step)."""
    said = _words(prop)
    return said if language() == "en" else Text(said, lambda: shown(known_text(said)))


def _joint_props(joint):
    """The limits of a joint that are switched on (Fusion: "each change you make to joint limits
    has a parameter associated with it"). FreeCAD's joint has seven numbers whatever its type;
    the others do nothing, and were listed as 0."""
    from . import joints

    if not joints.is_joint(joint):
        return []  # (a helper: the slot of a Pin-Slot, a member of a rigid group)
    on = joints.limits(joint)
    return [
        (prop, label)
        for (kind, key), label in (
            (("angle", "min"), tr("Minimum Angle")),
            (("angle", "max"), tr("Maximum Angle")),
            (("slide", "min"), tr("Minimum Distance")),
            (("slide", "max"), tr("Maximum Distance")),
        )
        for prop in (joints.LIMIT_PROPS[(kind, key)],)
        if kind in joints.motions_of(joint) and on[kind][key] is not None
    ]


def _props_of(obj):
    """[(property, label)] of the sizes of a step shown as model parameters: the known ones
    by their Fusion names, and for Fission 180's own steps (a coil, an offset plane, a
    thread, a hole, a pattern, a primitive...) every number the step has and shows."""
    known = FEATURE_PROPS.get(obj.TypeId)
    kind = getattr(obj, "Fission180Type", "")
    if "JointType" in obj.PropertiesList:
        return _joint_props(obj)
    if kind == "Code":  # (the values its program asks for, by the program's names for them)
        from . import code_step

        return code_step.sizes(obj)
    if known is None:
        known = FISSION180_PROPS.get(kind)
    if known is not None:
        have = set(obj.PropertiesList)  # (read once, not once per size)
        return [
            (prop, label)
            for prop, label in known
            # hidden or read-only for this feature's mode: not a size of it now
            if prop in have
            and not obj.getEditorMode(prop)
            and not (kind == "Thread" and not _thread_uses(obj, prop))
            and not (kind == "Lattice" and not _lattice_uses(obj, prop))
        ]
    if not (kind or _is_construction(obj)):
        return []
    out = []
    for prop in obj.PropertiesList:
        if prop in _NOT_PARAMETERS or prop.startswith("Fission180"):
            continue
        try:
            if obj.getTypeIdOfProperty(prop) not in _NUMBER_TYPES or obj.getEditorMode(prop):
                continue
            if obj.getGroupOfProperty(prop) in _QUIET_GROUPS:
                continue
            status = obj.getPropertyStatus(prop)
            if "Hidden" in status or "ReadOnly" in status or "Output" in status:
                continue
        except Exception:
            continue
        out.append((prop, _label(prop)))
    return out


def _thread_uses(obj, prop):
    """A full-length thread has no length or offset of its own, a drawn one no faces to move."""
    if prop == "FaceOffset":
        return bool(getattr(obj, "Modeled", False))
    return not getattr(obj, "FullLength", False)


def _lattice_uses(obj, prop):
    from . import lattice

    return lattice.uses(obj, prop)


def _is_construction(obj):
    """A construction plane / axis / point made by CONSTRUCT (its sizes: Offset, Angle)."""
    try:
        from . import construct

        return getattr(obj, construct.PROP_KEY, None) is not None
    except Exception:
        return False


OFFSET_PATH = ".AttachmentOffset.Base.z"  # where an offset plane on a face keeps its distance


def _construction_rows(datum, raw=False):
    """The size of a construction plane, axis or point (CONSTRUCT): an Offset Plane's
    Distance, a Plane at Angle's Angle, the distance along a path. It is kept on the datum
    itself (an offset from a flat face) or on its hidden helper frame."""
    from . import construct

    spec = construct.SPECS.get(getattr(datum, construct.PROP_KEY, "") or "")
    which = spec.get("value") if spec else None
    if not which:
        return []
    helper = construct.helper_of(datum)
    if which == "frame":
        if helper is None:
            return []
        engine = dict(helper.ExpressionEngine)
        return [
            _row(helper, prop, label, getattr(helper, prop), engine.get(prop, ""), raw)
            for _name, label, prop, _kind in construct.FRAME_VALUES
        ]
    if helper is None:
        if which != "distance":
            return []
        expr = dict(datum.ExpressionEngine).get(OFFSET_PATH, "")
        value = App.Units.Quantity("%r mm" % float(datum.AttachmentOffset.Base.z))
        return [_row(datum, OFFSET_PATH, tr("Distance"), value, expr, raw)]
    if which == "angle":
        prop, label = "Angle", tr("Angle")
    elif which == "path" and getattr(helper, "DistanceType", "") != "physical":
        prop, label = "Fraction", tr("Distance (0 to 1)")
    else:
        prop, label = "Distance", tr("Distance")
    expr = dict(helper.ExpressionEngine).get(prop, "")
    return [_row(helper, prop, label, getattr(helper, prop), expr, raw)]


def _pipe_rows(feature, raw=False):
    """A pipe's sizes (Section Size, a hollow one's Thickness, Distance): they are kept on the
    hidden section and path it is swept from."""
    from . import pipe

    out = []
    for helper in pipe.size_holders(feature):
        for prop, label in (
            ("SectionSize", tr("Section Size")),
            ("Thickness", tr("Section Thickness")),
            ("Distance", tr("Distance (0 to 1)")),
        ):
            if prop not in helper.PropertiesList:
                continue
            if prop == "Thickness" and not helper.Hollow:
                continue
            expr = dict(helper.ExpressionEngine).get(prop, "")
            out.append(_row(helper, prop, label, getattr(helper, prop), expr, raw))
    return out


def _coil_rows(feature):
    """A coil's sizes (Diameter, Revolutions, Height, Pitch, Angle, Section Size: the ones
    its type uses), read the way its dialog reads them."""
    from . import coil

    try:
        if not coil.is_ours(feature):
            return []
        _ref, options = coil.read(feature)
        uses = set(coil.USES[options["type"]]) | {"diameter", "section_size"}
    except Exception:
        return []
    formulas = options.get("expressions") or {}
    rows = []
    for key, label, kind in COIL_FIELDS:
        if key not in uses:
            continue
        rows.append(
            {
                "owner": feature.Label,
                "object": feature.Name,
                "path": COIL_PATH + key,
                "label": label,
                "value": float(options[key]),
                "unit": {"length": "mm", "angle": "deg"}.get(kind, ""),
                "kind": kind,
                "expression": formulas.get(key, ""),
            }
        )
    return rows


def _coil_options(feature):
    """A coil's sizes and formulas now (to put them back after a refused change)."""
    from . import coil

    _ref, options = coil.read(feature)
    kept = {key: options[key] for key, _label, _kind in COIL_FIELDS if key in options}
    kept["expressions"] = dict(options.get("expressions") or {})
    return kept


def _coil_set(feature, key, got):
    """One size of a coil typed in Change Parameters: through coil.update, like its dialog."""
    from . import coil

    options = _coil_options(feature)
    if got.plain:
        options["expressions"].pop(key, None)
    else:
        options["expressions"][key] = got.formula
    options[key] = got.value
    coil.update(feature, options=options)


def _value_at(obj, path):
    """What `path` of `obj` holds (a property, a sketch dimension, an offset plane's distance)."""
    if path.startswith(COIL_PATH):
        return _coil_options(obj)
    if path.startswith(primitive_sizes.PATH):
        return primitive_sizes.options_of(obj)
    if path.startswith(".Constraints["):
        return obj.getDatum(int(path[len(".Constraints[") : -1]))
    if path == OFFSET_PATH:
        return App.Units.Quantity("%r mm" % float(obj.AttachmentOffset.Base.z))
    sizes = _pattern_sizes(obj)
    if sizes is not None and sizes.managed(obj):
        return sizes.State(obj)
    return getattr(obj, path)


def _put_value(obj, path, value):
    if path.startswith(COIL_PATH):
        from . import coil

        coil.update(obj, options=value)
    elif path.startswith(primitive_sizes.PATH):
        primitive_sizes.put_back(obj, value)
    elif path == OFFSET_PATH:
        offset = obj.AttachmentOffset
        number = float(getattr(value, "Value", value))
        obj.AttachmentOffset = App.Placement(
            App.Vector(offset.Base.x, offset.Base.y, number), offset.Rotation
        )
    elif hasattr(value, "restore"):
        value.restore(obj)
    else:
        setattr(obj, path, value)
        _count_copies(obj, path)


def _row(obj, path, label, value, expr, raw=False):
    number = value.Value if hasattr(value, "Value") else value
    unit = str(value.Unit) if hasattr(value, "Unit") else ""
    kind = "angle" if "Angle" in unit else ("length" if "Length" in unit else "number")
    return {
        "owner": obj.Label,
        "object": obj.Name,
        "path": path,
        "label": label,
        "value": number,
        "unit": "deg" if kind == "angle" else ("mm" if kind == "length" else ""),
        "kind": kind,
        "expression": expr if raw else core.from_freecad(expr, obj.Name),
    }


def set_model(doc, row, text, unit="mm"):
    """Set a model parameter. `unit`: what a number without a unit is in. Scripts and the AI
    tools work in millimetres (the default); the Parameters dialog passes the design's
    unit, like every value box a person types in."""
    obj = doc.getObject(row["object"])
    names = user_names(doc)
    if getattr(obj, "Fission180Type", "") == "MoveCopy":
        from . import move

        move.keep_values_on_properties(obj)  # (an older Move: a number set must move it too)
    _set(obj, row["path"], text, names, unit=unit)
    for other in _move_siblings(obj, row["path"]):
        _set(other, row["path"], text, names, unit=unit)


def _move_siblings(obj, path):
    """The other steps of a Move of several bodies (one Fusion feature: a value set on one
    of them is set on all)."""
    try:
        kind = getattr(obj, "Fission180Type", "")
        if kind not in ("MoveCopy", "MoveFace") or not getattr(obj, "MoveId", ""):
            return []
        from . import move, move_face

        faces = kind == "MoveFace"
        return [
            o
            for o in (move_face.steps_of(obj) if faces else move.steps_of(obj.MoveId, obj.Document))
            if o is not obj and path in o.PropertiesList
        ]
    except Exception:
        return []


def is_plain_number(text):
    """'25', '25 mm', '1.5 in', '30 deg', '-2,5' -> True; 'width * 2', '9 * 1.02',
    'Sketch.x' -> False (a formula: Fusion keeps what was typed)."""
    return core.is_plain(text)


def kind_of_path(obj, path):
    if path.startswith(".Constraints["):
        kind = obj.Constraints[int(path[len(".Constraints[") : -1])].Type
        return "angle" if kind == "Angle" else "length"
    if path == OFFSET_PATH:
        return "length"
    if path.startswith(COIL_PATH):
        return {key: kind for key, _label, kind in COIL_FIELDS}[path[len(COIL_PATH) :]]
    if path.startswith(primitive_sizes.PATH):
        return "length"
    type_id = obj.getTypeIdOfProperty(path)
    if "Integer" in type_id or type_id in ("App::PropertyFloat", "App::PropertyFloatConstraint"):
        return "number"
    if type_id in ("App::PropertyQuantity", "App::PropertyQuantityConstraint"):
        found = _kind_of_value(getattr(obj, path))
        return found if found in ("length", "angle", "number") else None
    return core.kind_of_type(type_id)


def _count_copies(obj, path):
    """A pattern of bodies or components whose quantity was changed here gets that many
    copies (pattern_sizes.quantity_changed)."""
    if path in ("Quantity", "Quantity2"):
        sizes = _pattern_sizes(obj)
        if sizes is not None:
            sizes.quantity_changed(obj, path)


def _leftward(obj, path):
    """`path` is a sketch dimension FreeCAD holds as a negative number: it measures leftwards,
    downwards or clockwise, and the minus is that direction (sketch_mode's box: _sign)."""
    if not path.startswith(".Constraints["):
        return False
    try:
        index = int(path[len(".Constraints[") : -1])
        kind = obj.Constraints[index].Type
        return kind in SIGNED + ("Angle",) and obj.getDatum(index).Value < 0
    except Exception:
        return False


def _set(obj, path, text, names=None, unit="mm"):
    """Plain numbers set the value; anything else becomes an expression. A number without a
    unit is in `unit` (millimetres for scripts and the AI tools, whatever the design's
    units; a user parameter's own unit; the design's unit for what a person types in the
    Parameters dialog), also inside a formula."""
    text = (text or "").strip()
    if not text:
        set_expression(obj, path, None)
        return
    doc = obj.Document
    holder = container(doc)
    skip = core.display_name(path) if obj is holder else None
    kind = kind_of_path(obj, path)
    got = read(doc, text, kind, unit=unit, skip=skip)
    if path.startswith(COIL_PATH):
        _coil_set(obj, path[len(COIL_PATH) :], got)
        return
    if path.startswith(primitive_sizes.PATH):
        primitive_sizes.put(obj, path, got)
        return
    sizes = _pattern_sizes(obj)
    if sizes is not None and sizes.managed(obj) and sizes.field_of(obj, path):
        sizes.put(obj, path, got.value, "" if got.plain else got.formula)
        return
    if sizes is not None and got.plain:
        sizes.refuse_quantity(obj, path, got.value)
    # (a new size keeps its direction: 40 typed for a 33 mm one that goes left flipped the shape)
    leftward = _leftward(obj, path)
    if not got.plain:
        turned = leftward and got.value > 0
        set_expression(obj, path, "-(%s)" % got.freecad if turned else got.freecad)
        return
    set_expression(obj, path, None)
    if path.startswith(".Constraints["):
        value = -abs(got.value) if leftward else got.value
        obj.setDatum(
            int(path[len(".Constraints[") : -1]),
            App.Units.Quantity("%r %s" % (value, "mm" if kind == "length" else "deg")),
        )
        return
    if path == OFFSET_PATH:
        _put_value(obj, path, got.value)
        return
    type_id = obj.getTypeIdOfProperty(path)
    if "Integer" in type_id:
        _set_whole(obj, path, text, got.value)
        _count_copies(obj, path)
        return
    value = got.value
    if kind == "angle" and _is_frame(obj):
        from . import construct

        value = construct.within_a_turn(value)  # (400 became 360: the plane stood at 0)
    setattr(obj, path, value)
    held = getattr(obj, path)
    held = held.Value if hasattr(held, "Value") else float(held)
    if abs(held - got.value) > 1e-9 and obj is holder:
        # FreeCAD holds this kind of property inside limits (an App::PropertyLength of an
        # older design at 0 or more, an angle within one turn): a formula is not held back
        suffix = {"length": " mm", "angle": " deg"}.get(kind, "")
        set_expression(obj, path, "%r%s" % (got.value, suffix))


def _is_frame(obj):
    """`obj` is the hidden helper of a construction plane, axis or point."""
    try:
        from . import construct

        return construct.is_helper(obj)
    except Exception:
        return False


def _set_whole(obj, path, text, value):
    """A quantity (a pattern's copies): a whole number the step can take. FreeCAD made 0 and -2
    copies 1, and 2.6 became 3, without a word (2026-12-21 hunt)."""
    whole = int(round(value))
    before = getattr(obj, path)
    if abs(whole - value) <= 1e-9:
        setattr(obj, path, whole)
        if getattr(obj, path) == whole:
            return
        setattr(obj, path, before)
        raise core.ParameterError(tr(
            "'{typed}' is out of range: type a whole number this step can take, for example {example}.",
            typed=text, example=before))
    raise core.ParameterError(
        tr("'{typed}' is not a whole number: type one, for example {example}.", typed=text, example=whole))


# -- Change Parameters checked on a trial ------------------------------------------------------
# Fusion's idea, CADCraft's habit (docs/fission180/dev/cadcraft-lessons.md, idea 1): a parameter
# change that would break the design is refused with the step and the dimension it would break,
# and nothing changes. The change is made, the design recomputed, and when a step that was fine
# is now broken (a feature fails, a sketch's constraints conflict, a sketch length or radius
# becomes 0 or less), the change is put back and the design recomputed again. Change Parameters
# keeps everything in one transaction until OK, so the change is undone by hand, not aborted.
SKIP_TYPES = (
    "PartDesign::Body",
    "App::Part",
    "App::Origin",
    "App::DocumentObjectGroup",
)
SIGNED = ("DistanceX", "DistanceY")  # FreeCAD keeps their sign: it is their direction


def broken_steps(doc, signs=None, typed=None):
    """{object name: reason} of the steps that are broken now, in document order (the first
    problem of each, see broken_problems for `signs` and `typed`)."""
    return {
        name: next(iter(found.values()))
        for name, found in broken_problems(doc, signs, typed).items()
    }


def broken_problems(doc, signs=None, typed=None, empty=None):
    """{object name: {problem key: reason}} of the steps that are broken now: every problem
    of a step, so that a step already broken in one way (a sketch's dimension of 0 written
    before) still shows a new problem (review X2: one old problem hid every new one).
    `signs` (from signs_of): a horizontal/vertical sketch dimension whose sign is not the one
    it had has turned inside out (the profile flips), which breaks its sketch too. `typed`
    ({"Parameters.width": -5.0}): a value typed for a length parameter that FreeCAD held
    at 0 (a length is never negative to it), for the formulas that use it. `empty`
    (change_checked): what tells whether a solid step is empty, given the step and its shape
    (by default its volume)."""
    from . import made_bodies

    out = {}
    away = made_bodies.empty_steps(doc)
    for obj in doc.Objects:
        if obj.TypeId in SKIP_TYPES or obj.Name in away:
            continue
        try:
            found = _problems(obj, signs, typed, empty)
        except Exception:
            found = []
        if found:
            out[obj.Name] = dict(found)
    return out


def signs_of(doc):
    """{(sketch name, constraint index): +1/-1} of the horizontal/vertical dimensions."""
    out = {}
    for obj in doc.Objects:
        if obj.TypeId != "Sketcher::SketchObject":
            continue
        for i, c in enumerate(obj.Constraints):
            if c.Type in SIGNED and c.Driving and abs(c.Value) > 1e-7:
                out[(obj.Name, i)] = 1 if c.Value > 0 else -1
    return out


def _right_way_round(obj, index, value):
    """The formula of a size gives more than 0, whatever sign it had until now: a width of -20 mm that
    becomes 60 is put right, not turned. (-(...) in front of all of it: drawn leftwards.)"""
    expr = expressions_of(obj).get(".Constraints[%d]" % index)
    return bool(expr) and (value < 0) == (core.without_minus(expr) != str(expr).strip())


def _formula_value(obj, index, value, typed=None):
    """The value a sketch dimension's formula gives (FreeCAD stores 0 for a length whose
    formula gives less: the message says what it gave, with the values `typed`)."""
    import re

    expr = expressions_of(obj).get(".Constraints[%d]" % index)
    if not expr:
        return value
    for ref, number in (typed or {}).items():
        expr = re.sub(r"(?<![\w.])%s(?![\w])" % re.escape(ref), "(%r mm)" % number, expr)
    try:
        got = obj.evalExpression(expr)
        return float(got.Value) if hasattr(got, "Value") else float(got)
    except Exception:
        return value


def _broken(obj, signs=None, typed=None):
    found = _problems(obj, signs, typed)
    return found[0][1] if found else ""


def _problems(obj, signs=None, typed=None, empty=None):
    """[(key, reason)] of what is broken in `obj`, the first being what _broken says."""
    from . import sketch_explain_core as explain_core

    if obj.TypeId == "App::VarSet":
        # a parameter whose formula cannot be computed (an unknown name): it keeps its old
        # value, and every dimension that uses it silently stops following
        out = []
        for prop, expr in dict(obj.ExpressionEngine).items():
            try:
                obj.evalExpression(expr)
            except Exception:
                reason = tr(
                    "the formula {formula} of {name} cannot be computed (a name in it is unknown)",
                    formula=core.from_freecad(expr),
                    name=prop.lstrip("."),
                )
                out.append((("formula", prop), reason))
        return out
    out = []
    if obj.TypeId == "Sketcher::SketchObject":
        from . import sketch_explain

        curve_names, _kinds = sketch_explain.names(obj)
        for i, c in enumerate(obj.Constraints):
            if not c.Driving or c.Type not in explain_core.LENGTHS:
                continue
            value = _formula_value(obj, i, c.Value, typed)
            # an offset between two points (a shape placed at the origin: 'g0.x' = 0) may be 0
            # and may change sides; a size may not (review X2)
            offset = explain_core.is_offset(c.Type, c.First, c.Second)
            flipped = (
                signs is not None
                and not offset
                and c.Type in SIGNED
                and (obj.Name, i) in signs
                and value * signs[(obj.Name, i)] < 0
                and not _right_way_round(obj, i, value)
            )
            if flipped or explain_core.bad_size(c.Type, value, offset):
                info = sketch_explain.constraint_info(obj, i, c)
                info["value"] = value
                out.append((("size", i), explain_core.bad_size_reason(info, curve_names)))
        conflicting = [i - 1 for i in obj.ConflictingConstraints]
        if conflicting:
            text, _count = sketch_explain.words(obj, conflicting)
            reason = (tr("its constraints would conflict: {constraints}", constraints=text) if text
                      else tr("its constraints would conflict"))
            out.append((("conflict",), reason))
        if obj.MalformedConstraints:
            out.append((("malformed",), tr("its constraints would break")))
        for i, g in enumerate(obj.Geometry):
            if sketch_explain.collapsed(g):
                reason = (tr("its {curve} would shrink to nothing", curve=curve_names[i]) if i in curve_names
                          else tr("its curve would shrink to nothing"))
                out.append((("collapsed", i), reason))
        if out:
            return out
    state = list(obj.State)
    if "Invalid" in state or "Error" in state:
        if obj.TypeId == "Sketcher::SketchObject":
            try:
                from . import failed_steps

                failed = "solving the sketch failed" in failed_steps.why(obj).lower()
            except Exception:
                failed = False
            if failed:  # the solver found no solution (no conflict list to name)
                return [(("state",), NO_FIT)]
        from . import timeline_ops

        _kind, reason = timeline_ops.problem(obj)
        return [(("state",), reason or tr("it could not be computed"))]
    if obj.TypeId.startswith("PartDesign::") and obj.TypeId not in NOT_SOLID_STEPS:
        shape = getattr(obj, "Shape", None)
        if empty(obj, shape) if empty is not None else _solid_empty(shape):
            return [(("empty",), tr("its solid would be empty"))]
    if obj.TypeId.startswith("Mesh::"):
        # (a step of the MESH tab, or a lattice, that cannot be done shows the body as it was
        # before it and is up to date for FreeCAD: a lattice with too thick a skin is a solid
        # block, and was exported as one without a word)
        from . import mesh

        reason = mesh.problem(obj)
        if reason:
            return [(("mesh",), reason)]
    return []


def _solid_empty(shape):
    """True when a solid step's shape is empty (none, or no volume). A surface is not: it has no volume to lose, and
    an open one reads any, below nothing too (2026-12-30: with one in the design every configuration "has a step that
    fails"). What a cut takes away whole leaves no faces."""
    if shape is None:
        return False
    return shape.isNull() or (shape.Volume < 1e-6 and not _is_surface(shape))


def _is_surface(shape):
    from . import surface

    return surface.is_surface_shape(shape)


class _EmptyLater:
    """change_checked's test for empty solid steps, measured only where it can give a new
    problem. Measuring a volume integrates the whole body at that step, and the design was
    measured twice per change (before and after) for every solid step. Now the pass before
    the change keeps each solid step's shape (`keep`) instead of its volume; the pass after
    (`new_empty`) finds a step whose shape is the very same one exactly as empty as before
    (no new problem, nothing measured), and measures the old shape only when the new one is
    empty. The answers are the ones the two full passes gave."""

    def __init__(self):
        self.kept = {}  # {step name: its shape before the change}

    def keep(self, obj, shape):
        self.kept[obj.Name] = shape
        return False  # (not known yet: never a problem of the "before" list)

    def new_empty(self, obj, shape):
        """True when the step's solid is empty now and was not before the change."""
        name = obj.Name
        if name in self.kept and _same_shape(shape, self.kept[name]):
            return False  # the same shape: empty now only if it was before
        from . import in_pieces_ui

        in_pieces_ui.look()  # (each volume takes hundredths of a second, and there is one for every later step)
        if not _solid_empty(shape):
            return self._solid_lost(name, shape)
        if name not in self.kept:
            return True  # before, the step had another problem or was not measured
        try:
            return not _solid_empty(self.kept[name])
        except Exception:
            return True  # (its volume could not be measured before: no problem then)

    def _solid_lost(self, name, shape):
        """Only faces are left where there was a solid."""
        try:
            was = self.kept.get(name)
            return was is not None and _is_surface(shape) and was.countElement("Solid") > 0 and shape.Volume < 1e-6
        except Exception:
            return False


def _same_shape(a, b):
    """True when `a` and `b` are the very same shape (geometry, place and orientation)."""
    if a is None or b is None:
        return a is None and b is None
    try:
        return a.isEqual(b)
    except Exception:
        return False


# PartDesign objects that are no solid step (a solid step whose solid is empty is broken)
NOT_SOLID_STEPS = (
    "PartDesign::Plane",
    "PartDesign::Line",
    "PartDesign::Point",
    "PartDesign::CoordinateSystem",
    "PartDesign::ShapeBinder",
    "PartDesign::SubShapeBinder",
)


def _step_names(doc):
    """{object name: what the timeline calls it} ("Sketch 1", "Extrude 2")."""
    try:
        from . import timeline_ops

        return {item.name: item.display for item in timeline_ops.timeline(doc, deps=False).items}
    except Exception:
        return {}


def _snapshot(obj, path):
    """What `path` of `obj` holds now (its expressions and its value), to put it back."""
    return expressions_of(obj), _value_at(obj, path)


def _sketch_shots(doc):
    """{sketch name: its curves} of every sketch (sketch_geometry.snapshot), to put them
    back after a refused change: with the value back, the solver starts from where the
    change moved the curves, and a sketch that is not fully constrained stayed moved (a
    rectangle with only its width set came back shifted and twice as tall)."""
    from . import sketch_geometry

    shots = {}
    for obj in doc.Objects:
        if obj.TypeId == "Sketcher::SketchObject":
            try:
                shots[obj.Name] = sketch_geometry.snapshot(obj)
            except Exception:
                pass
    return shots


def keep_circles(doc, shots, compute=True):
    """The circles about one centre that changed places with the parameter, put back in order
    (sketch_rings) in every sketch of `shots`; the design recomputed when one was (`compute`: else they wait)."""
    from . import sketch_rings

    names = [n for n, shot in shots.items() if sketch_rings.keep_order(doc.getObject(n), shot)]
    for name in names:
        doc.getObject(name).touch()
    if names and compute:
        doc.recompute()


def _fixed_moved(doc, shots):
    """[(sketch name, reason)] of the sketches where a curve with a Fix on it is no longer where
    `shots` has it: a size that follows the parameter pulled it along, Fix or not (the sketch
    refuses that in its own dimension box too)."""
    from . import sketch_explain, sketch_geometry

    out = []
    for name, shot in shots.items():
        sketch = doc.getObject(name)
        try:
            fixed = [
                c.First
                for c in sketch.Constraints
                if c.Type == "Block" and getattr(c, "IsActive", True)
            ]
            if not fixed or len(sketch.Geometry) != len(shot):
                continue
            was, now = sketch_geometry.curves(shot), sketch.Geometry
            moved = [i for i in fixed if not sketch_geometry.same_curve(was[i], now[i], 1e-5)]
            if moved:
                curve = sketch_explain.names(sketch)[0].get(moved[0])
                out.append((name, tr("{curve} has a Fix and would move", curve=curve) if curve
                            else tr("a curve has a Fix and would move")))
        except Exception:
            continue
    return out


def keep_sketches(doc, shots, signs=None):
    """For a change made outside change_checked (the AI's tools): keep_circles, then "" or why
    the change cannot stand (a fixed curve it pulled along; with `signs`, of signs_of before it, a
    size that is less than 0 now: the sketch is turned inside out)."""
    keep_circles(doc, shots)
    for name in sorted({name for name, _i in signs or ()}):
        obj = doc.getObject(name)
        turned = [why for key, why in _problems(obj, signs) if key[0] == "size"] if obj else []
        turned = [why for why in turned if why not in [w for k, w in _problems(obj) if k[0] == "size"]]
        if turned:
            return tfmt("{step}: {reason}.", step=_step_names(doc).get(name) or obj.Label, reason=turned[0])
    held = _fixed_moved(doc, shots)
    return tfmt("{step}: {reason}.", step=doc.getObject(held[0][0]).Label, reason=held[0][1]) if held else ""


def _put_back_sketches(doc, shots):
    """Every sketch's curves where they were before the change (construction flags and ids
    kept); only sketches whose curves moved are touched."""
    from . import sketch_geometry

    for name, shot in shots.items():
        sketch = doc.getObject(name)
        if sketch is None or len(sketch.Geometry) != len(shot):
            continue
        try:
            if not sketch_geometry.moved(sketch, shot):
                continue
            sketch_geometry.restore(sketch, shot)
            sketch.touch()
        except Exception as exc:
            from . import warn

            warn("parameters: %s not put back as it was: %s" % (sketch.Label, exc))


def _put_back(obj, path, snapshot):
    expressions, value = snapshot
    now = expressions_of(obj)
    for key in now:
        if key not in expressions:
            set_expression(obj, key, None)
    for key, expr in expressions.items():
        if now.get(key) != expr:
            set_expression(obj, key, expr)
    if path in expressions:
        return  # its formula is back: the value follows it
    if path.startswith(".Constraints["):
        index = int(path[len(".Constraints[") : -1])
        try:
            obj.setDatum(index, value)
        except Exception:
            # the sketch cannot solve until the value is back: through a formula, which
            # sets the value without asking the solver first, then the formula goes again
            set_expression(obj, path, str(value))
            obj.recompute()
            set_expression(obj, path, None)
    else:
        _put_value(obj, path, value)


# a sketch whose solver finds no solution with the new value (no conflict list to name)
NO_FIT = tr("that value does not fit its other dimensions and constraints")

# FreeCAD's setDatum words for a value its solver cannot take (SketchObjectPyImp.cpp): -1 no
# solution ("Invalid constraint index", the index itself is valid here), -2 redundant, -3
# conflicting, -4 over-constrained or negative ("Negative datum"), -5 zero
# no-tr: begin (FreeCAD's words)
SOLVER_WORDS = (
    "invalid constraint index",
    "is invalid",
    "conflicting constraints",
    "negative datum",
    "zero is not a valid datum",
)
# no-tr: end


def _solver_refusal(obj, path, exc, what):
    """Why the sketch could not take a typed dimension value (setDatum raised), in words:
    a size of 0 or less, what it conflicts with, or that it does not fit. "" when `exc` is
    something else (a formula FreeCAD cannot read)."""
    if obj.TypeId != "Sketcher::SketchObject" or not path.startswith(".Constraints["):
        return ""
    if not any(w in str(exc).lower() for w in SOLVER_WORDS):
        return ""
    from . import sketch_explain
    from . import sketch_explain_core as explain_core

    index = int(path[len(".Constraints[") : -1])
    c = obj.Constraints[index]
    typed = _typed_number(what)
    if typed is not None and c.Type in explain_core.LENGTHS and typed <= 1e-7:
        info = sketch_explain.constraint_info(obj, index, c)
        info["value"] = typed
        curve_names, _kinds = sketch_explain.names(obj)
        return explain_core.bad_size_reason(info, curve_names)
    try:
        # FreeCAD's failed solve still knows what fought the value
        culprits = sketch_explain.conflict_culprits(obj, [index])
        text, _count = sketch_explain.words(obj, culprits)
    except Exception:
        text = ""
    if text:
        return tr("that value conflicts with {constraints}", constraints=text)
    return NO_FIT


def _typed_number(what, unit=""):
    """The plain number typed in a change named "width = -5", in mm / degrees (None for a
    formula). `unit`: what a number without a unit is in ("" when only its sign matters)."""
    if " = " not in what:
        return None
    try:
        got = core.read(
            what.split(" = ", 1)[1],
            unit=unit if unit in core.LENGTH_UNITS else "mm",
            expect=core.PARAMETER_UNITS.get(unit) if unit else None,
            strict=False,
            angle_unit=unit if unit in core.ANGLE_UNITS else "deg",
        )
        return got.value if got.plain else None
    except Exception:
        return None


def _held_back(obj, path, what):
    """{"Parameters.width": -5.0} when the number typed for a length parameter is not what it
    holds now (FreeCAD keeps a length at 0 or more), else {}."""
    try:
        if obj.TypeId != "App::VarSet" or path in dict(obj.ExpressionEngine):
            return {}
        # (in the parameter's own unit: 2 typed for a parameter in inches is 50.8 mm. Read as
        # 2 mm, it refused good values in every inch design, 2026-12-21 hunt)
        number = _typed_number(what, unit_of_parameter(obj.Document, core.display_name(path)))
        held = getattr(obj, path)
        held = held.Value if hasattr(held, "Value") else float(held)
        if number is not None and abs(number - held) > 1e-9:
            return {"%s.%s" % (obj.Name, path): number}
    except Exception:
        pass
    return {}


def change_checked(doc, obj, path, apply, what):
    """Make a parameter change (`apply()`), recompute, and take it back when it breaks a step
    that was fine before. `obj`/`path`: the property `apply` changes (a user parameter: the
    Parameters container and its name; a model parameter: the object and its path); `what`
    names the change in the message ("width = 5 mm"). Returns "" when the change stands, else
    the message (and the design is as it was). A person who stops it (in_pieces_ui.operate) keeps the value: the
    steps that were not computed wait, and whether one of them breaks is seen when they are."""
    from . import design_units, in_pieces, log
    from .ai import compute
    from . import sketch_explain_core as explain_core

    # the empty-solid test is done once, after the change, and only where it can matter
    # (_EmptyLater: the same answers, far fewer volumes measured)
    empties = _EmptyLater()
    before = broken_problems(doc, empty=empties.keep)
    signs = signs_of(doc)
    snapshot = _snapshot(obj, path)
    shots = _sketch_shots(doc)
    try:
        apply()
    except Exception as exc:
        # refused half-way (a formula FreeCAD cannot read, a value the sketch's solver cannot
        # reach): what it did is put back too
        reason = _solver_refusal(obj, path, exc, what)
        try:
            _put_back(obj, path, snapshot)
            _put_back_sketches(doc, shots)
        except Exception:
            pass
        if not reason:
            raise
        doc.recompute()
        labels = _step_names(doc)
        reason = design_units.in_design_units(reason, doc)
        problem = (labels.get(obj.Name) or obj.Label, reason)
        log("parameters: refused %s: %s: %s" % (what, problem[0], reason))
        return explain_core.parameter_refusal(what, [problem])
    compute.recompute(doc)
    if in_pieces.stopped(doc):
        keep_circles(doc, shots, compute=False)
        return ""
    keep_circles(doc, shots)
    new = []
    after = broken_problems(doc, signs, _held_back(obj, path, what), empties.new_empty)
    for name, found in after.items():
        fresh = [reason for key, reason in found.items() if key not in before.get(name, {})]
        if fresh:
            new.append((name, fresh[0]))
    broken = {name for name, _reason in new}
    new += [(name, why) for name, why in _fixed_moved(doc, shots) if name not in broken]
    if not new:
        return ""
    labels = _step_names(doc)
    problems = []
    for name, reason in new:
        found = doc.getObject(name)
        reason = design_units.in_design_units(reason, doc)
        problems.append((labels.get(name) or (found.Label if found else name), reason))
    message = explain_core.parameter_refusal(what, problems)
    log("parameters: refused %s: %s" % (what, "; ".join("%s: %s" % p for p in problems)))
    _put_back(obj, path, snapshot)
    _put_back_sketches(doc, shots)  # (the recompute then solves them from where they were)
    compute.recompute(doc)
    return message


try:
    watch_opened_designs()
except Exception:
    pass
try:
    from . import model_names as _model_names

    _model_names.watch()  # (a new step's sizes get their names as it is made)
except Exception:
    pass


def rename_model(doc, row, new):
    """Give a model parameter (a row of model_parameters) another name, as Fusion's Change
    Parameters does when its name is typed over: every formula that uses it shows the new
    name (they hold where the value is, not its name). Raises ParameterError."""
    from . import model_names

    old = row.get("name")
    model_names.rename(doc, row, new)
    if old:
        _renamed_in_configurations(doc, old, new)
        saved_formulas.renamed(doc, old, new)
