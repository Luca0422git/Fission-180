# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Convert to Sheet Metal (MODIFY), FreeCAD only, no Qt.

A solid of even thickness (made with Shell, Extrude or imported) becomes a sheet metal body:
its planar walls are the flanges, its cylindrical faces of constant thickness the bends.
The thickness is measured at the picked face (shown, never edited); the rule is either a
new "template" rule from that thickness or a rule of the design / library copied with the
thickness set to the detected value. A solid that is not one sheet of even thickness, or
whose walls meet at sharp corners (Fusion: "add fillets"), is refused with the reason.

    detect(shape, face)                  -> {"thickness", "bends", "radius"} or ConvertError
    as_sheet(shape, face)                -> (that, the shape to go on with): a part whose faces are
                                            all free-form surfaces (some STEP files) is built
                                            again from its flat walls and round bends first
    rules_for(doc, thickness, matching)  -> the rule names the dialog offers
    rule_for_conversion(doc, choice, thickness, radius) -> the rule dict to use
    make(body, base, face, choice)       -> the step (the body becomes sheet metal)
"""

import re

import FreeCAD as App

from . import bodies, components, log, sheetmetal, sheetmetal_core as core
from . import sheetmetal_unfold as unfolder
from .i18n import tr

CONVERT_TYPE = "ConvertToSheetMetal"
FP_TYPE = "PartDesign::FeaturePython"
TEMPLATE = tr("Template Rule")


class ConvertError(ValueError):
    """A refusal with the reason."""


def detect(shape, face):
    """Thickness and bends of the solid seen from face ('FaceN'), or ConvertError."""
    return as_sheet(shape, face)[0]


def as_sheet(shape, face):
    """(what detect says, the solid itself or the same solid made of real planes and cylinders
    when it only can be converted that way: true_faces)."""
    try:
        return _detect(shape, face), shape
    except ConvertError:
        from . import true_faces

        solid = true_faces.rebuilt(shape) if true_faces.has_splines(shape) else None
        found = true_faces.same_face(shape, face, solid) if solid is not None else None
        if found is None:
            raise
    return _detect(solid, found), solid


def from_any_wall(shape):
    """as_sheet, and the face it was seen from, for a step whose picked face FreeCAD has lost ("?Face3": the sketch was
    drawn anew). Its number may be the sheet's edge by now, and any wall says the same: the biggest flat faces are tried."""
    flat = [(-face.Area, index) for index, face in enumerate(shape.Faces, 1) if face.Surface.TypeId == "Part::GeomPlane"]
    said = None
    for _area, index in sorted(flat)[:6]:
        name = "Face%d" % index
        try:
            return as_sheet(shape, name) + (name,)
        except ConvertError as exc:
            said = said or exc  # (what the biggest one says)
    raise said or ConvertError(tr("the part has no flat wall any more"))


def _detect(shape, face):
    """Thickness and bends of the solid seen from face ('FaceN'): checks that it is one
    sheet of even thickness made of flat walls and round bends. Nothing is laid flat (a
    closed tube or box is still sheet metal: it needs a Rip before a flat pattern, not
    before the conversion)."""
    if shape is None or shape.isNull() or not shape.Solids:
        raise ConvertError(tr("there is no solid to convert"))
    try:
        result = unfolder.unfold(shape, face, 0.44, bends=[], check=True, lay_flat=False)
    except unfolder.UnfoldError as exc:
        # (QA: the unfolder's "or Rip it" sent a part that is not sheet metal yet to Rip,
        # which refuses it until it is converted: a loop for a beginner)
        raise ConvertError(_convert_after(str(exc)))
    bends = {}
    for fmap in result.maps:
        if fmap.kind != "kept":
            continue
        key = _axis_key(fmap)
        if key not in bends:
            bends[key] = fmap.inner_radius
    radii = sorted(set(round(r, 6) for r in bends.values()))
    return {
        "thickness": result.thickness,
        "bends": len(bends),
        "radius": radii[0] if radii else None,
        "radii": radii,
    }


def _convert_after(said):
    """The unfolder's reason, with converting where it says to Rip."""
    sharp = re.match(r"edge (\S+) is a sharp corner .* or Rip it$", said)  # no-tr
    if sharp is None:
        return said
    return tr(
        "edge {edge} is a sharp corner between two walls, not a bend: fillet it (inside "
        "with the bend radius, outside with radius + thickness), then convert it",
        edge=sharp.group(1),
    )


def _axis_key(fmap):
    """One key per bend axis (a bend split into two cylinder faces counts once)."""
    a = fmap.axis
    if a.x < -1e-9 or (abs(a.x) < 1e-9 and (a.y < -1e-9 or (abs(a.y) < 1e-9 and a.z < 0))):
        a = -a
    c = fmap.center - a * fmap.center.dot(a)
    return tuple(round(v, 4) for v in (a.x, a.y, a.z, c.x, c.y, c.z))


def rules_for(doc, thickness, matching=True):
    """[(label, key)] of the rules the dialog offers: the template first, then the design's
    rules, then the library's (with matching=True only those whose thickness is the
    detected one)."""
    out = [(TEMPLATE, TEMPLATE)]
    seen = set()
    for source, rules in (
        ("In This Design", sheetmetal.design_rules(doc)),  # no-tr (a part of the key)
        ("Library", core.LIBRARY),
    ):
        for rule in rules:
            name = rule["name"]
            key = "%s|%s" % (source, name)
            if name in seen and source == "Library":
                continue
            seen.add(name)
            if matching and not _same_thickness(rule, thickness):
                continue
            out.append((_from(name, source), key))
    return out


def _from(name, source):
    if source == "Library":
        return tr("{rule} (Library)", rule=core.rule_label(name))
    return tr("{rule} (In This Design)", rule=core.rule_label(name))


def _same_thickness(rule, thickness):
    try:
        return abs(core.evaluated(rule)["thickness"] - thickness) < 1e-4
    except ValueError:
        return False


def _format(value):
    text = ("%.4f" % value).rstrip("0").rstrip(".")
    return text or "0"


def _own_rule(doc, rule):
    """The design's rule of that name when it is still the same rule (thickness, bend radius),
    else `rule` under a free name. A second part converted, as thick but bent tighter, took the
    first one's rule over: the first part's next flanges had the other's radius."""
    name, taken = rule["name"], [r["name"] for r in sheetmetal.design_rules(doc)]
    want = core.evaluated(rule)
    for i in range(1, len(taken) + 2):
        found = sheetmetal.find_rule(doc, name) if name in taken else None
        if found is None:
            break
        have = core.evaluated(found)
        if all(abs(have[key] - want[key]) < 1e-4 for key in ("thickness", "bend_radius")):
            return dict(found)
        name = "%s (%d)" % (rule["name"], i + 1)
    return dict(rule, name=name)


def rule_for_conversion(doc, choice, thickness, radius=None):
    """The rule the converted body follows (a dict, not saved yet)."""
    if not choice or choice == TEMPLATE:
        base = core.library_rule(sheetmetal.default_rule_name(doc))
        scale = core.MM_PER_UNIT[base["units"]]  # (the rule in the design's units)
        name = "Converted %s %s" % (_format(thickness / scale), base["units"])  # no-tr (saved in the design)
        values = {"thickness": _format(thickness / scale)}
        if radius is not None:
            values["bend_radius"] = _format(radius / scale)
        rule = core.make_rule(name, units=base["units"], **values)
        for key in ("k_factor", "miter_gap", "bend_relief_shape"):
            rule[key] = base[key]
        return _own_rule(doc, rule)
    source, _sep, name = choice.partition("|")
    rule = sheetmetal.find_rule(doc, name) if source == "In This Design" else None
    rule = rule or core.library_rule(name)
    if rule is None:
        raise ConvertError(tr("there is no rule named {name}", name=name))
    if _same_thickness(rule, thickness):
        return dict(rule)
    copy = dict(rule)
    scale = core.MM_PER_UNIT[rule["units"]]
    copy["thickness"] = _format(thickness / scale)
    copy["name"] = "%s %s %s" % (name, _format(thickness / scale), rule["units"])
    return _own_rule(doc, copy)


def _is_sheet_metal_component(component):
    try:
        from . import sheetmetal_component

        return sheetmetal_component.is_sheet_metal(component)
    except ImportError:  # without sm-forming's component types: its own rule says so
        return bool(getattr(component, sheetmetal.RULE_PROP, ""))


def _make_sheet_metal_component(component, rule_name):
    try:
        from . import sheetmetal_component

        sheetmetal_component.make_sheet_metal(component, rule_name)
    except ImportError:
        sheetmetal.set_active_rule(component.Document, rule_name, component)


class ConvertFeature:
    """The timeline step of Convert to Sheet Metal (the shape passes through; it records
    the face and the thickness, and turns red when the body stops being sheet metal).
    Saved files store "fission180.sm_convert.ConvertFeature"."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        # no-tr: begin (saved in the design)
        if "Face" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLinkSub", "Face", "Convert", "The face picked")
        if "Thickness" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLength", "Thickness", "Convert", "Detected thickness")
            obj.setEditorMode("Thickness", 1)
        if "Rule" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Rule", "Convert", "The sheet metal rule")
            obj.setEditorMode("Rule", 1)
        # no-tr: end
        bodies.mark(obj, CONVERT_TYPE)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        base = obj.BaseFeature
        try:
            if base is None or base.Shape.isNull() or base.Shape.countElement("Solid") == 0:
                raise ConvertError(tr("Convert to Sheet Metal needs a solid before it"))
            face = ""
            if obj.Face:
                subs = obj.Face[1]
                subs = [subs] if isinstance(subs, str) else subs
                face = subs[0] if subs else ""
            if face.startswith("?"):
                info, sheet, face = from_any_wall(base.Shape)
                obj.Face = (base, [face])  # (so the timeline does not say that it is gone)
            else:
                info, sheet = as_sheet(base.Shape, face)
            if abs(info["thickness"] - obj.Thickness.Value) > 1e-4:
                raise ConvertError(
                    tr(
                        "the body is {thickness} mm thick now, its rule says {rule_thickness} mm",
                        thickness="%.3f" % info["thickness"],
                        rule_thickness="%.3f" % obj.Thickness.Value,
                    )
                )
        except Exception:
            bodies.pass_through(obj)
            raise
        obj.Shape = bodies.baked(sheet)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def make(body, base, face, choice=TEMPLATE, name="ConvertToSheetMetal"):
    """Convert body (its solid base) to sheet metal from face. Returns the step; raises
    ConvertError with the reason (nothing is changed then)."""
    if body is None or base is None:
        raise ConvertError(tr("pick a face of a solid body"))
    info = detect(base.Shape, face)
    doc = body.Document
    component = components.container_of(body)
    rule = None
    comp_rule = ""
    if component is not None and _is_sheet_metal_component(component):
        comp_rule = sheetmetal.active_rule_name(doc, component)
    if sheetmetal.is_sheet_metal_body(body):
        raise ConvertError(tr("{body} is sheet metal already", body=body.Label))
    if comp_rule:
        # Fusion: in a sheet metal component the component's active rule is used
        rule = sheetmetal.find_rule(doc, comp_rule) or core.library_rule(comp_rule)
    if rule is not None and not _same_thickness(rule, info["thickness"]):
        raise ConvertError(
            tr("the component's rule {rule} is not {thickness} mm thick: pick a body of that thickness or "
            "change the rule", rule=rule["name"], thickness=_format(info["thickness"]))
        )
    if rule is None:
        rule = rule_for_conversion(doc, choice, info["thickness"], info["radius"])
    sheetmetal.save_rule(doc, rule)
    step = bodies.insert_after_tip(body, FP_TYPE, name)
    ConvertFeature(step)
    step.BaseFeature = base
    step.Face = (base, [face])
    step.Thickness = info["thickness"]
    step.Rule = rule["name"]
    if App.GuiUp:
        try:
            from .unfold_ui import ViewProviderFlatStep

            ViewProviderFlatStep(step.ViewObject, "convert")
        except Exception:
            pass
    sheetmetal.make_sheet_metal_body(body, rule["name"])
    if component is not None and not comp_rule:
        # Fusion: the Standard component it is in becomes a Sheet Metal component (one way)
        _make_sheet_metal_component(component, rule["name"])
    log(
        "converted %s to sheet metal (%.3f mm, %d bends, rule %s)"
        % (body.Label, info["thickness"], info["bends"], rule["name"])
    )
    return step
