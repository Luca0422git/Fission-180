# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design steps for the PLASTIC steps (plastic rules, Boss, Rest), built with the same Fission 180
code the dialogs use, registered on core.Builder when the package is imported. The step format
is checked by Fission180Tests/golden/plastic_schema.py.

  {"op": "sf_plastic_rule", "rule": "PC 2 mm", "set": {"thickness": "2.5"}, "to": [null]}
      Assign Plastic Rule (a library rule is copied into the design), optionally editing the
      design's copy (Manage Plastic Rules > Edit). to: the components' names that get it (null:
      the root, the design itself; default the root).
  {"op": "sf_boss", "id": "b1", "plane": "XY", "offset": 20, "points": [[10, 10]],
   "screw": 3, "flip": false, "position": 0, "side1": {...}, "side2": {...},
   "fastener": {"create": true, "head": "pan", "length": 0}}
      A sketch with the points on the plane (offset along its normal), then the Boss (both
      sides find their bodies). side1 / side2 change that side's settings
      (plastic_boss.side_defaults keys). objects[id] is the head side's step (else the
      thread side's), objects[id + "_head"] / objects[id + "_thread"] each side's,
      objects[id + "_fastener"] the screws' step (in their own component).
  {"op": "sf_rest", "id": "r1", "plane": "XY", "offset": 22, "rect": [x0, y0, x1, y1],
   "thickness": 2, "draft": 0, "flip": false}
      A rectangle sketched on the plane, then the Rest on the current body; thickness /
      draft left out follow the plastic rule.
"""

import FreeCAD as App
import Part

from . import step_rules
from .core import Builder, BuildError
from .primitive_ops import _settle

_PLANE_ROLE = {"XY": "XY_Plane", "XZ": "XZ_Plane", "YZ": "YZ_Plane"}


def _sketch(builder, step, name):
    sketch = builder.body.newObject("Sketcher::SketchObject", name)
    plane = step.get("plane", "XY")
    if plane not in _PLANE_ROLE:
        raise BuildError("%s %r: plane must be XY, XZ or YZ" % (step["op"], step["id"]))
    sketch.AttachmentSupport = (builder._origin(_PLANE_ROLE[plane]), [""])
    sketch.MapMode = "FlatFace"
    if step.get("offset"):  # (rules 6: a plus on XZ goes to +Y: step_rules.offset_along)
        offset = step_rules.offset_along(step, plane, step["offset"])
        sketch.AttachmentOffset = App.Placement(App.Vector(0, 0, offset), App.Rotation())
    return sketch


def _rule_value(doc, rule, key, value):
    """A field of the rule as it stores it. A length given as a number is in mm (the tool says
    so), a text with its unit in that unit, an expression in Thickness as written."""
    from fission180 import parameters, plastic_core, sheetmetal_core, sheetmetal_formulas

    if key not in plastic_core.LENGTH_FIELDS:
        return str(value)
    units = rule["units"]
    if not isinstance(value, str):
        return repr(round(float(value) / sheetmetal_core.MM_PER_UNIT[units], 9))
    sheetmetal_formulas.forget(rule, key)
    if sheetmetal_formulas.put(doc, rule, key, value):
        return rule[key]  # (a parameter of the design: the rule follows it)
    return sheetmetal_core.rule_text(
        value, units, lambda text: parameters.read(doc, text, "length").value
    )


def op_sf_plastic_rule(self, step):
    from fission180 import plastic

    targets = [self.doc.getObject(name) if name else None for name in step.get("to") or [None]]
    try:
        for component in targets:
            plastic.assign_rule(self.doc, step["rule"], component)
        if step.get("set"):
            rule = plastic.find_rule(self.doc, step["rule"])
            rule.update({k: _rule_value(self.doc, rule, k, v) for k, v in step["set"].items()})
            plastic.save_rule(self.doc, rule)
        for component in targets:
            plastic.apply_material(self.doc, component)
    except ValueError as exc:
        raise BuildError("sf_plastic_rule: %s" % exc)
    self.doc.recompute()
    return None


def _mm(value):
    return ("%.3f" % float(value)).rstrip("0").rstrip(".")


def without_rule(doc, found):
    """What to say about bodies whose component has no plastic rule in a design that has one:
    their sizes and material are not the rule's. "" when there is nothing to say."""
    from fission180 import components, plastic

    if not plastic.plastic_components(doc):
        return ""
    names = []
    for body in found:
        if body is None:
            continue
        owner = components.container_of(body)
        if not plastic.assigned_rule_name(doc, owner):
            names.append(body.Label)
    if not names:
        return ""
    return (
        "%s %s in a component without a plastic rule (sizes from the library's default rule, "
        "material not set): plastic_rule with component gives it one."
        % (", ".join(names), "is" if len(names) == 1 else "are")
    )


def _boss_said(steps, options):
    """The sentences an AI wants after a Boss: which body got which side, in what sizes."""
    from fission180 import bodies, plastic_boss

    said, owners = [], []
    for feature in steps:
        side = plastic_boss.side_of(options, 1 if feature.Toward >= 0 else -1)
        body = bodies.body_of(feature)
        owners.append(body)
        s = plastic_boss.resolved_options(feature, body)["side%d" % side]
        hole = s.get("hole", "simple")
        which = "Head" if side == 1 else "Thread"
        text = "%s side in %s (step %s): " % (which, body.Label, feature.Name)
        if s.get("shape") == "constant_diameter":
            text += "%s mm across, " % _mm(s["diameter"])
        elif s.get("shape") == "constant_thickness":
            text += "%s mm walls, " % _mm(s["wall"])
        text += "hole %s mm" % _mm(s["hole_diameter"])
        if s.get("extent") == "through":
            text += " through"
        elif s.get("extent") == "from_top":
            text += ", %s mm deep" % _mm(s["hole_depth"])
        else:
            text += ", down to %s mm above the end" % _mm(s["hole_depth"])
        if hole != "simple":
            text += ", %s %s mm" % (hole, _mm(s["major_diameter"]))
        said.append(text + ".")
        notes = plastic_boss.notes_of(feature)
        if notes:
            said.append("%s: %s." % (body.Label, "; ".join(n.rstrip(".") for n in notes)))
    if len(steps) == 1:
        said.append("The other side found no body behind the points: only this one was made.")
    return said, owners


def op_sf_boss(self, step):
    from fission180 import plastic, plastic_boss

    sketch = _sketch(self, step, step["id"] + "_points")
    for x, y in step["points"]:
        sketch.addGeometry(Part.Point(App.Vector(float(x), float(y), 0)))
    self.doc.recompute()
    try:
        rule = plastic.rule_for_body(self.body)
        options = plastic_boss.default_options(rule, float(step.get("screw", 3.0)))
        options["flip"] = bool(step.get("flip", False))
        options["offset"] = float(step.get("position", 0.0))
        if "fastener" in step:
            options["fastener"].update(step["fastener"])
        for side in ("side1", "side2"):
            for key, value in (step.get(side) or {}).items():
                options[side][key] = value
                options["links"]["%s.%s" % (side, key)] = False
        refs = [(sketch, name) for name in plastic_boss.point_names(sketch)]
        steps = plastic_boss.make(refs, options)
    except plastic_boss.BossError as exc:
        raise BuildError("sf_boss %r: %s" % (step["id"], exc))
    head = thread = None
    for feature in steps:
        side = plastic_boss.side_of(options, 1 if feature.Toward >= 0 else -1)
        if side == 1:
            head = feature
        else:
            thread = feature
    if head is not None:
        self.objects[step["id"] + "_head"] = head
        self.ops[step["id"] + "_head"] = "sf_boss"
    if thread is not None:
        self.objects[step["id"] + "_thread"] = thread
        self.ops[step["id"] + "_thread"] = "sf_boss"
    self.doc.recompute()
    for feature in steps:
        self._recompute(step, feature)
    said, owners = _boss_said(steps, options)
    self.notes.extend(said)
    self.notes.extend(filter(None, [without_rule(self.doc, owners)]))
    from fission180 import plastic_boss_fastener

    fastener = plastic_boss_fastener.find(self.doc, steps[0].BossGroup)
    if fastener is not None:
        self.objects[step["id"] + "_fastener"] = fastener
        self.ops[step["id"] + "_fastener"] = "sf_boss"
        self._recompute(step, fastener)
    return _settle(self, step, head or thread, "sf_boss")


def op_sf_rest(self, step):
    from fission180 import plastic, plastic_rest

    sketch = _sketch(self, step, step["id"] + "_profile")
    x0, y0, x1, y1 = [float(v) for v in step["rect"]]
    pts = [App.Vector(x0, y0, 0), App.Vector(x1, y0, 0), App.Vector(x1, y1, 0)]
    pts.append(App.Vector(x0, y1, 0))
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    self.doc.recompute()
    try:
        options = plastic_rest.default_options(plastic.rule_for_body(self.body))
        for key in ("thickness", "draft"):
            if key in step:
                options[key] = float(step[key])
                options["links"][key] = False
        options["flip"] = bool(step.get("flip", False))
        feature = plastic_rest.make(self.body, [(sketch, "")], options, name=step["id"])
    except plastic_rest.RestError as exc:
        raise BuildError("sf_rest %r: %s" % (step["id"], exc))
    return _settle(self, step, feature, "sf_rest")


Builder.op_sf_plastic_rule = op_sf_plastic_rule
Builder.op_sf_boss = op_sf_boss
Builder.op_sf_rest = op_sf_rest


def op_sf_boss_fastener(self, step):
    """{"op": "sf_boss_fastener", "id": "f1", "boss": "b1", "head": "pan", "length": 0}:
    edit the boss and switch on its fastener (Create Component). objects[id] is the screws'
    step; the body worked on stays the boss's."""
    from fission180 import plastic_boss, plastic_boss_fastener

    target = self.objects.get(step["boss"])
    if target is None or not plastic_boss.is_boss(target):
        raise BuildError("sf_boss_fastener: %r is not a boss step" % step["boss"])
    try:
        refs, options, participants, steps = plastic_boss.read(target)
        options["fastener"] = {
            "create": True,
            "head": step.get("head", "pan"),
            "length": float(step.get("length", 0.0)),
        }
        steps = plastic_boss.make(refs, options, participants=participants, steps=steps)
    except (plastic_boss.BossError, plastic_boss_fastener.FastenerError) as exc:
        raise BuildError("sf_boss_fastener %r: %s" % (step["id"], exc))
    self.doc.recompute()
    fastener = plastic_boss_fastener.find(self.doc, steps[0].BossGroup)
    if fastener is None:
        raise BuildError("sf_boss_fastener %r: no fastener was made" % step["id"])
    self.objects[step["id"]] = fastener
    self.ops[step["id"]] = "sf_boss_fastener"
    self._recompute(step, fastener)
    return fastener


Builder.op_sf_boss_fastener = op_sf_boss_fastener
