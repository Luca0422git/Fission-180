# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sizes of a Box, Cylinder, Sphere and Torus as model parameters: what MODIFY > Change
Parameters, formulas (d7 * 2), configurations and the AI tools read and write.

They are the ones the dialog shows: a cylinder's Diameter where FreeCAD's step holds a radius, a
height that is below 0 when the step goes under its plane, a torus's inner diameter. They are
read and written through primitives.read / update, as the dialog does.

A formula needs a property of the step to name. Where FreeCAD's own is not the number shown, the
step carries a hidden one that is (SHOWN: Fission180Diameter = Radius * 2). It is made with the
step; a step of an older design gets it when a formula first names it (ready)."""

from . import warn
from .i18n import tr

PATH = "primitive:"
# kind -> [(option of primitives.py, the dialog's name)]
FIELDS = {
    "box": (("length", tr("Length")), ("width", tr("Width")), ("height", tr("Height"))),
    "cylinder": (("diameter", tr("Diameter")), ("height", tr("Height"))),
    "sphere": (("diameter", tr("Diameter")),),
    "torus": (("inner_diameter", tr("Inner Diameter")), ("torus_diameter", tr("Torus Diameter"))),
}
OFFSET = ("offset", tr("Offset"))  # (how far above its plane it starts: only when it does)
# option -> the hidden property that holds the number shown (the others: FreeCAD's own)
SHOWN = {
    "height": "Fission180Height",
    "diameter": "Fission180Diameter",
    "inner_diameter": "Fission180InnerDiameter",
    "torus_diameter": "Fission180TorusDiameter",
    "offset": "Fission180Offset",
}
NATIVE = {"length": "Length", "width": "Width"}


def is_primitive(obj):
    from . import primitives

    try:
        return primitives.is_ours(obj)
    except Exception:
        return False


def _fields(kind, options):
    fields = list(FIELDS[kind])
    formula = (options.get("expressions") or {}).get("offset")
    if formula or abs(float(options.get("offset") or 0.0)) > 1e-9:
        fields.append(OFFSET)
    return fields


def rows(feature):
    """The model parameter rows of one step (parameters._object_rows)."""
    from . import primitives

    kind, _ref, options = primitives.read(feature)
    formulas = options.get("expressions") or {}
    return [
        {
            "owner": feature.Label,
            "object": feature.Name,
            "path": PATH + key,
            "label": label,
            "value": float(options[key]),
            "unit": "mm",
            "kind": "length",
            "expression": formulas.get(key, ""),
        }
        for key, label in _fields(kind, options)
    ]


def options_of(feature):
    """Its sizes and formulas now (to put them back after a refused change)."""
    from . import primitives

    kind, _ref, options = primitives.read(feature)
    kept = {key: options[key] for key, _label in _fields(kind, options)}
    kept["offset"] = options.get("offset", 0.0)
    kept["expressions"] = dict(options.get("expressions") or {})
    return kept


def put(feature, path, got):
    """One size typed in Change Parameters (got: what parameters.read made of the text)."""
    from . import primitives

    key = path[len(PATH) :]
    options = options_of(feature)
    if got.plain:
        options["expressions"].pop(key, None)
    else:
        options["expressions"][key] = got.formula
    options[key] = got.value
    primitives.update(feature, options=options)


def put_back(feature, options):
    from . import primitives

    primitives.update(feature, options=options)


# -- the property a formula names -----------------------------------------------------------------
def spelled(feature_name, path):
    """What stands for it in FreeCAD's formulas: Cylinder.Fission180Diameter."""
    key = path[len(PATH) :]
    return "%s.%s" % (feature_name, NATIVE.get(key) or SHOWN[key])


def path_of(prop):
    """The row's path of the property a formula names, or None."""
    for key, name in list(SHOWN.items()) + list(NATIVE.items()):
        if name == prop:
            return PATH + key
    return None


def _expressions(kind, options):
    """{option: the formula that keeps its hidden property right} (offset apart)."""
    if kind == "torus":
        ring = {"inside": "(.Radius1 + .Radius2) * 2", "outside": "(.Radius1 - .Radius2) * 2"}  # no-tr
        return {
            "inner_diameter": ring.get(options.get("position"), ".Radius1 * 2"),
            "torus_diameter": ".Radius2 * 2",
        }
    found = {}
    if kind in ("cylinder", "sphere"):
        found["diameter"] = ".Radius * 2"
    if kind in ("box", "cylinder"):
        below = float(options.get("height") or 0.0) < 0
        found["height"] = "-.Height" if below else ".Height * 1"
    return found


def _property(feature, key):
    prop = SHOWN[key]
    if prop not in feature.PropertiesList:
        # hidden (4) and an output (8): it says what the step is, it never makes it recompute
        feature.addProperty(
            "App::PropertyDistance", prop, "Fission180", "As the dialog says it", 12
        )
    return prop


def keep(feature, kind, options):
    """The hidden properties of the step as it is now (primitives._update, ready). Never raises."""
    try:
        engine = {str(k).lstrip("."): v for k, v in feature.ExpressionEngine}
        for key, text in _expressions(kind, options).items():
            prop = _property(feature, key)
            if engine.get(prop) != text:
                feature.setExpression(prop, text)
        formula = (options.get("expressions") or {}).get("offset", "")
        height = float(options.get("offset") or 0.0)
        if formula or abs(height) > 1e-9 or SHOWN["offset"] in feature.PropertiesList:
            prop = _property(feature, "offset")
            if formula:
                from . import preview

                preview.set_formula(feature, prop, formula)
            else:
                if prop in engine:
                    feature.setExpression(prop, None)
                setattr(feature, prop, height)
    except Exception as exc:
        warn("the sizes of %s for formulas: %s" % (getattr(feature, "Label", "a step"), exc))


def ready(doc, references):
    """A formula is about to name these (["Cylinder.Fission180Diameter", ...]): a step made before
    they existed gets them now."""
    from . import primitives

    names = set(SHOWN.values())
    for reference in references:
        owner, _dot, prop = reference.partition(".")
        feature = doc.getObject(owner) if prop in names else None
        if feature is None or prop in feature.PropertiesList:
            continue
        try:
            kind, _ref, options = primitives.read(feature)
        except Exception:
            continue
        keep(feature, kind, options)
        for one in SHOWN.values():  # (its value now: the formula that names it is worked out next)
            if one in feature.PropertiesList:
                _work_out(feature, one)


def _work_out(feature, prop):
    text = dict(feature.ExpressionEngine).get(prop)
    if text:
        try:
            setattr(feature, prop, feature.evalExpression(text))
        except Exception:
            pass
