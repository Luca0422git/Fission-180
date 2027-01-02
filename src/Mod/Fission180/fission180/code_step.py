# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Code step: a part written as a short program, kept in the timeline (SOLID > CREATE > Code; spec:
docs/fission180/dev/briefs/track-g.md). No GUI code: the dialog (code_ui.py) and the AI tool build with this.

The step keeps the text (Code), one property for each value the program asks for with param() (Value_...:
so Change Parameters, formulas and configurations see them), and the finished solid (Made) with what it was
made from (MadeFrom). Opening a design runs nothing. The program runs again only when its text or a value is
another than MadeFrom says, or a body or sketch it looks at is another than at its last run (Seen, SeenAs:
code_design.py). It runs in a program of its own (code_run.run); when an earlier step of the body changed, the
solid that is there is joined, cut or intersected again.

The program's (0, 0, 0) is the origin of the component it was made in (Place: where that is, seen from the
step's body). The other bodies it cuts or joins: primitives.build_step and primitive_bodies.py, as for a Box.

Saved documents store "fission180.code_step.CodeFeature": keep the name stable.
"""

import hashlib
import json
import re

import FreeCAD as App

from . import bodies, code_design, code_shapes, code_words, components, primitives, warn
from .extrude import owner_body
from .i18n import tfmt, tr, trn

TYPE = "PartDesign::FeaturePython"
KIND = "Code"
META = "Fission180Code"
PREFIX = "Value_"
OPERATIONS = ("new_body", "join", "cut", "intersect", "new_component")
PROPERTY = {
    "length": "App::PropertyDistance",
    "angle": "App::PropertyAngle",
    "number": "App::PropertyFloat",
    "truth": "App::PropertyBool",
    "text": "App::PropertyString",
}
DEFAULTS = {"operation": "new_body"}

QUIET = 4 | 16  # hidden, and no reason to compute the step again


def _pieces(count):
    return trn(
        "The part is in {n} separate pieces, and a new body is one piece. Let them overlap or touch, use a Code step for "
        "each piece, or pick Cut or Join.",
        "The part is in {n} separate pieces, and a new body is one piece. Let them overlap or touch, use a Code step for "
        "each piece, or pick Cut or Join.", count)


class CodeStepError(primitives.PrimitiveError):
    """Why the step cannot be made; `result`: how the run went (code_run.Result), when there was one."""

    def __init__(self, text, result=None):
        super().__init__(text)
        self.result = result


# -- the values ------------------------------------------------------------------------------------------
def params_of(step):
    """What the program asked for in its last run: [{"name", "kind", "unit", "start", "prop", ...}]. A record that is
    not whole (a file somebody changed) is passed over: a wrong "prop" could take another property away."""
    from . import code_run

    found = primitives.load_meta(step, META).get("params")
    return [one for one in found if code_run.param_fits(one) and str(one.get("prop")).startswith(PREFIX)
            and one["prop"] in step.PropertiesList and step.getTypeIdOfProperty(one["prop"]) == PROPERTY[one["kind"]]
            ] if isinstance(found, list) else []


def value_of(step, record):
    """The value a param has now: a length in mm, an angle in degrees, a number, True / False or a text."""
    value = getattr(step, record["prop"])
    return getattr(value, "Value", value)


def sizes(step):
    """[(property, name)] of the step's numbers, for Change Parameters."""
    return [(one["prop"], one["name"]) for one in params_of(step) if one["kind"] in ("length", "angle", "number")]


def same(a, b):
    if isinstance(a, (bool, str)) or isinstance(b, (bool, str)):
        return a == b
    return abs(a - b) <= 1e-9 * (1.0 + abs(b))


def values_of(step, ran=None):
    """{name: value} of the params that are not what the program itself says. `ran`: the values of a run in place
    of the step's own (a formula may not be worked out yet: what was made is then made again)."""
    from . import preview

    found = {}
    for one in params_of(step):
        value = value_of(step, one) if ran is None else ran[one["name"]]
        if not same(value, one["start"]) or preview.formula_of(step, one["prop"]):
            found[one["name"]] = value
    return found


def formulas_of(step):
    """{name: formula} of the params a formula drives."""
    from . import preview

    found = {one["name"]: preview.formula_of(step, one["prop"]) for one in params_of(step)}
    return {name: text for name, text in found.items() if text}


def key_of(text, values):
    """What a solid was made from."""
    return hashlib.sha1(json.dumps([code_words.LANGUAGE, text, sorted(values.items())]).encode("utf-8")).hexdigest()


def _prop_name(step, name, taken):
    plain = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")
    base = found = PREFIX + (plain or "value")
    number = 2
    while found in taken:
        found = "%s_%d" % (base, number)
        number += 1
    return found


def _keep_params(step, records, values, formulas=None):
    """The step's Value_ properties after a run: new ones added, those the program no longer asks for taken away,
    and each at the value the run had. `formulas`: {name: formula}, None: they stay as they are."""
    from . import preview

    meta = primitives.load_meta(step, META)
    old = {one["name"]: one for one in params_of(step)}
    taken, kept = set(), []
    for record in records:
        before = old.get(record["name"])
        if before is not None and before["kind"] == record["kind"]:
            prop = before["prop"]
            taken.add(prop)
        else:
            prop = None
        kept.append(dict(record, prop=prop))
    for one in old.values():
        if one["prop"] not in taken:
            step.setExpression(one["prop"], None)
            step.removeProperty(one["prop"])
    for one in kept:
        if one["prop"] is None:
            one["prop"] = _prop_name(step, one["name"], taken | set(step.PropertiesList))
            taken.add(one["prop"])
            step.addProperty(PROPERTY[one["kind"]], one["prop"], "Code", one["note"] or one["name"])
        formula = preview.formula_of(step, one["prop"])
        if formulas is not None and formulas.get(one["name"], "") != formula:
            formula = formulas.get(one["name"], "")
            preview.set_formula(step, one["prop"], formula)
        if not formula and not same(value_of(step, one), one["value"]):
            setattr(step, one["prop"], one["value"])
        one.pop("value")
        one.pop("line")
    if meta.get("params") != kept:
        meta["params"] = kept
        primitives.save_meta(step, meta, META)


# -- the step --------------------------------------------------------------------------------------------
class CodeFeature:
    """Saved in files as "fission180.code_step.CodeFeature": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, flags=0):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Code", doc, flags)
                return True
            return False

        # no-tr: begin (kept in the design)
        add("App::PropertyString", "Code", "The program")
        if add("App::PropertyString", "Operation", "join, cut or intersect", 4):
            obj.Operation = "join"
        add("App::PropertyPlacement", "Place", "The program's origin, seen from the body", 4)
        add("Part::PropertyPartShape", "Made", "The program's solid", QUIET)
        add("App::PropertyString", "MadeFrom", "What Made was made from", QUIET)
        # no-tr: end
        code_design.ensure_properties(obj)
        primitives.mark_type(obj, KIND)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        base = obj.BaseFeature
        solid = base is not None and not base.Shape.isNull() and bool(base.Shape.Solids)
        operation = obj.Operation or "join"
        if operation in ("cut", "intersect") and not solid:
            raise CodeStepError(tr("Cut needs a solid before it in the timeline.") if operation == "cut"
                                else tr("Intersect needs a solid before it in the timeline."))
        tool = self.tool(obj)
        if not solid:
            if len(tool.Solids) > 1:
                raise CodeStepError(_pieces(len(tool.Solids)))
            result = tool
        else:
            result = {"cut": base.Shape.cut, "intersect": base.Shape.common}.get(operation, base.Shape.fuse)(tool)
            result = code_shapes.refined(result)
        if result.isNull() or not result.Solids or result.Volume < 1e-7:
            raise CodeStepError(tr("Nothing is left: the program's part takes the whole body away.")
                                if operation == "cut" else
                                tr("The program's part does not overlap the body, so Intersect leaves nothing."))
        obj.Shape = _nameless(result.Solids[0] if len(result.Solids) == 1 else result)

    @staticmethod
    def tool(obj):
        """The program's solid in the coordinates of the step's body (primitive_bodies.lead_tool)."""
        made = made_solid(obj)
        if obj.Place.isIdentity():
            return made
        moved = made.copy()
        moved.transformShape(obj.Place.toMatrix(), True)
        return moved

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _nameless(shape):
    """The shape without element names. FreeCAD would name the program's edges after their numbers, and those are
    new whenever a value adds a hole: a fillet behind the step then went to another edge without a word. With no
    names the picks of later steps are followed by what and where they are (picks._renumbered)."""
    out = bodies.baked(shape)
    out.ElementMap = {}
    out.Tag = 0
    return out


def made_solid(obj):
    """The solid the step's program makes with its values as they are now: the one that is there, or run again."""
    from . import code_run

    values = values_of(obj)
    key = key_of(obj.Code, values)
    if obj.MadeFrom == key and not obj.Made.isNull() and owner_body(obj) is None:
        return obj.Made  # (being copied: not in its body yet)
    view = code_design.view_for(obj, where_of(obj))
    if obj.MadeFrom == key and not obj.Made.isNull():
        if not view.known:
            return obj.Made
        same = True
        for one in code_design.records_of(obj):
            try:
                view.give(one["kind"], one["name"])
            except code_design.NotThere as exc:
                line = code_design.line_of(obj.Code, one["kind"], one["name"])
                raise CodeStepError(
                    tr("line {line}: {message}", line=line, message=str(exc)) if line else str(exc))
            same = code_design.alike(view.seen_as(one["kind"], one["name"]), one["numbers"]) and same
        if same:
            code_design.keep(obj, view.records())
            return obj.Made
    result = code_run.run(obj.Code, values, design=view)
    if result.shape is None:
        raise CodeStepError(result.message, result)
    if [(one["name"], one["kind"]) for one in result.params] != [
            (one["name"], one["kind"]) for one in params_of(obj)]:
        _keep_params(obj, result.params, values)  # (a value the program asks for only now, as another one was changed)
        key = key_of(obj.Code, values_of(obj))
    code_design.keep(obj, result.seen)
    obj.Made = result.shape
    obj.MadeFrom = key
    return obj.Made


def where_of(step):
    """The program's origin in the design."""
    body = owner_body(step)
    return body.getGlobalPlacement().multiply(step.Place) if body is not None else App.Placement(step.Place)


def where_new(doc, options=None, component=None):
    """The same for a step that is still to be made (home_body, but nothing is made)."""
    asked = (options or {}).get("into")
    body = doc.getObject(asked) if isinstance(asked, str) else asked
    if bodies.is_body(body):
        return body.getGlobalPlacement()
    component = _component(doc, component)
    there = components.bodies_in(doc, component)
    body = next((b for b in there if bodies.is_empty(b)), there[0] if there else None)
    if body is not None:
        return body.getGlobalPlacement()
    return component.getGlobalPlacement() if component is not None else App.Placement()


def _component(doc, component):
    return components.active_component(doc) if component is None and App.GuiUp else component


def view(doc, step=None, options=None, component=None):
    """What a program sees of the design: in this step, or in a new one with these options."""
    if step is not None:
        return code_design.view_for(step, where_of(step))
    return code_design.View(doc, where_new(doc, options, component), None, _component(doc, component))


def is_code(obj):
    return obj is not None and getattr(obj, "Fission180Type", "") == KIND and "Code" in obj.PropertiesList


def _view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .bodies_gui import StepViewProvider

        StepViewProvider(obj.ViewObject)
    except Exception as exc:
        warn("code: view: %s" % exc)


# -- building --------------------------------------------------------------------------------------------
def typed_values(doc, params, given):
    """(values, formulas) from what a person or an AI typed for the params ({name: text or number}), read as each one's
    kind: "80", "3 in", "wall * 2". A bare number is in the unit the program gives the value. Raises CodeStepError."""
    from . import parameters, parameters_core

    known = {one["name"]: one for one in params}
    values, formulas = {}, {}
    for name, typed in (given or {}).items():
        one = known.get(name)
        if one is None:
            raise CodeStepError(
                tr("The program has no value called {name}. It has: {names}.", name=name, names=", ".join(known))
                if known else
                tr("The program has no value called {name}. It has: none (param(...) makes one).", name=name))
        if one["kind"] == "truth":
            if not isinstance(typed, bool):
                raise CodeStepError(tr("{name} is True or False.", name=name))
            values[name] = typed
        elif one["kind"] == "text":
            values[name] = str(typed)
        elif isinstance(typed, bool):
            raise CodeStepError(tr("{name} is a number.", name=name))
        elif isinstance(typed, (int, float)):
            from .code_lang import MM

            values[name] = float(typed) * MM.get(one["unit"], 1.0)
        else:
            try:
                read = parameters.read(doc, str(typed), one["kind"], unit=one["unit"] or None)
            except parameters_core.ParameterError as exc:
                raise CodeStepError(tfmt("{name}: {error}", name=name, error=str(exc)))
            values[name] = float(read.value)
            if not read.plain:
                formulas[name] = str(typed)
    return values, formulas


def with_defaults(options):
    found = dict(DEFAULTS)
    found.update({k: v for k, v in (options or {}).items() if v is not None})
    if found["operation"] not in OPERATIONS:
        raise CodeStepError(tr("The operation {operation} is not known.", operation=found["operation"]))
    return found


def home_body(doc, options, component=None):
    """The body whose origin is the program's origin: the one asked for, else the active component's own (a new
    one when it has none yet)."""
    asked = options.get("into")
    body = doc.getObject(asked) if isinstance(asked, str) else asked
    if bodies.is_body(body):
        return body, False
    component = _component(doc, component)
    there = components.bodies_in(doc, component)
    empty = next((b for b in there if bodies.is_empty(b)), None)
    if empty is not None:
        return empty, False
    if there:
        return there[0], False
    return components.new_body_in(doc, component), True


def in_design(shape, place):
    moved = shape.copy()
    if not place.isIdentity():
        moved.transformShape(place.toMatrix(), True)
    return moved


def build(doc, text, values=None, formulas=None, options=None, feature=None, result=None, component=None,
          name="Code"):
    """Makes the step, or changes `feature`. values: {param: value} (a length in mm); formulas: {param: formula},
    whose value is in `values` too. options: operation, "into" (the body for a Join, Cut, Intersect, and whose
    origin counts), "bodies" (the bodies it acts on: a list, "auto", None: only its own). result: the run of
    this text with these values, when the caller has it. Raises CodeStepError."""
    from . import code_run

    options = with_defaults(options)
    values = dict(values or {})
    if result is None:
        result = code_run.run(text, values, design=view(doc, feature, options, component))
    if result.shape is None:
        raise CodeStepError(result.message, result)
    made_new = False
    if feature is not None:
        home, place = owner_body(feature), feature.Place
        where = home.getGlobalPlacement().multiply(place)
    else:
        home, made_new = home_body(doc, options, component)
        where = home.getGlobalPlacement()
    try:
        if result.seen and not where.isSame(result.where, 1e-9):  # (it looked from another place than it stands at)
            result = code_run.run(text, values, design=code_design.View(
                doc, where, feature, components.container_of(home), result.seen))
            if result.shape is None:
                raise CodeStepError(result.message, result)
        step = _build(doc, home, where, text, values, formulas or {}, options, feature, result, name)
    except Exception:
        if made_new and bodies.alive(home) and not home.Group:
            bodies.remove_body(home)
        raise
    return step


def _build(doc, home, where, text, values, formulas, options, feature, result, name):
    asked = options["operation"]
    operating = dict(options, operation="join" if asked == "join" else asked)
    src, found, operating = primitives.bodies_for(
        feature, home, operating, lambda: in_design(result.shape, where), META, tr("program's part"))
    if operating["operation"] == "join" and found is None and primitives.joins_nothing(
            src, feature, in_design(result.shape, where)):
        operating["operation"] = "new_body"  # touching nothing: a new body, as the other CREATE commands do
    operation = operating["operation"]
    if operation in ("new_body", "new_component") and len(result.shape.Solids) > 1:
        raise CodeStepError(
            tr("line {line}: {message}", line=result.line, message=_pieces(len(result.shape.Solids))), result)

    def setup(step):
        CodeFeature(step)
        _view_provider(step)

    def update(step, body):
        if step.Code != text:
            step.Code = text
        _keep_params(step, result.params, values, formulas)
        place = body.getGlobalPlacement().inverse().multiply(where)
        if place.isIdentity(1e-12):
            place = App.Placement()
        if not step.Place.isSame(place, 1e-12):
            step.Place = place
        plain = operation if operation in ("cut", "intersect") else "join"
        if step.Operation != plain:
            step.Operation = plain
        key = key_of(text, values_of(step, {one["name"]: one["value"] for one in result.params}))
        looked = code_design.records_of(step)
        code_design.keep(step, result.seen)
        if step.MadeFrom != key or step.Made.isNull() or looked or result.seen:
            step.Made = result.shape
            step.MadeFrom = key
            step.touch()
        meta = primitives.load_meta(step, META)
        meta["options"] = {"operation": operation}
        primitives.save_meta(step, meta, META)

    return primitives.build_step(
        feature, src, operation, TYPE, name, update, setup, prop=META, participants=found)


def changes_nothing(step):
    """True for a cut that takes nothing away (its values moved it off the part)."""
    base = step.BaseFeature
    if step.Operation != "cut" or base is None or base.Shape.isNull() or step.Shape.isNull():
        return False
    from . import extrude_bodies

    before = base.Shape.Volume
    return abs(before - step.Shape.Volume) <= 1e-9 * max(1.0, before) and not extrude_bodies.followers_of(step)


def problem(step):
    """What is wrong with a computed step that FreeCAD accepts without a word, or ""."""
    from . import primitive_bodies

    said = primitives.problem(step, tr("the part"))
    if not said and changes_nothing(step):
        said = tr("The cut does not touch the body. Move the part into it (.move), or use Join or New Body.")
    if not said:
        kind, reason = primitive_bodies.problem(step)
        said = reason if kind == "error" else ""
    return said


def read(step):
    """{"code", "values", "formulas", "operation"} of a step, as the dialog shows them."""
    saved = primitives.made_operation(primitives.load_meta(step, META))
    return {
        "code": step.Code,
        "values": values_of(step),
        "formulas": formulas_of(step),
        "operation": step.Operation if step.Operation in ("cut", "intersect") else saved,
    }


def update(step, text=None, values=None, formulas=None, options=None, result=None):
    """Changes what is given of a step; the rest stays. Returns the step (another object when its body had to
    change)."""
    now = read(step)
    options = dict({"operation": now["operation"]}, **(options or {}))
    values = now["values"] if values is None else values
    formulas = now["formulas"] if formulas is None else formulas
    return build(step.Document, now["code"] if text is None else text, values, formulas, options, step, result)


def remove(step):
    body = owner_body(step)
    primitives.remove_step(step, keep_body=False, prop=META)
    primitives.show_tip(body)
