# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design steps for the PLASTIC steps (Snap Fit, Lip and Groove), built with the same Fission 180
code the dialogs use (fission180/plastic_snap.py, fission180/plastic_lip.py), registered on
core.Builder when the package is imported. The step format is checked by
Fission180Tests/golden/plastic2_schema.py.

  {"op": "sf_snap_fit", "id": "sf1", "plane": "XY", "offset": 20, "points": [[58, 20]],
   "options": {"type": "parallel", "length": 12, "fillet": 0}, "hook": "e2", "other": "e1"}
      Sketch points on the (offset) plane, then Snap Fit at them. options: the dialog's
      fields (plastic_snap_core.defaults; values given end their link to the plastic rule);
      hook / other: a step id whose body gets the hooks / the grooves (default: found as the
      dialog finds them). The model is measured on the hook body from then on.
  {"op": "sf_snap_fit_edit", "target": "sf1", "set": {"length": 14}}
      double-click the Snap Fit in the timeline and change these options

  {"op": "sf_lip", "id": "l1", "of": "sh1", "edges": selector, "options": {...},
   "mate": "e2"}
      Lip on the edges of the step `of` (default: the current body's last step); options:
      plastic_lip_core.defaults' fields; mate: the touching body (default: found). The model
      is measured on the picked edges' body from then on.
  {"op": "sf_lip_edit", "target": "l1", "set": {"swap": true}}
"""

from . import step_rules
from .core import Builder, BuildError
from . import selectors

PLANE_ROLE = {"XY": "XY_Plane", "XZ": "XZ_Plane", "YZ": "YZ_Plane"}


def _body_of_step(self, step_id, what):
    from fission180 import bodies

    obj = self.objects.get(step_id)
    if obj is None:
        raise BuildError("%s: no step %r" % (what, step_id))
    body = bodies.body_of(obj)
    if body is None:
        raise BuildError("%s: step %r is in no body" % (what, step_id))
    return body


def _point_sketch(self, step):
    import FreeCAD as App
    import Part

    sketch = self.body.newObject("Sketcher::SketchObject", step["id"] + "Points")
    sketch.AttachmentSupport = (self._origin(PLANE_ROLE[step.get("plane", "XY")]), [""])
    sketch.MapMode = "FlatFace"
    if step.get("offset"):  # (rules 6: a plus on XZ goes to +Y: step_rules.offset_along)
        offset = step_rules.offset_along(step, step.get("plane", "XY"), step["offset"])
        sketch.AttachmentOffset = App.Placement(App.Vector(0, 0, offset), App.Rotation())
    for x, y in step["points"]:
        sketch.addGeometry(Part.Point(App.Vector(x, y, 0)), False)
    self.doc.recompute()
    return sketch


def _stay(self, step, feature, was):
    """The body worked on after a step that was made in another one: with "stay" (the AI
    tools) the one before, as Fusion keeps the active component, whatever a command was aimed
    at (a sketch after a Lip on the base's rim went into the base, not into the lid)."""
    from fission180 import bodies

    self.body = bodies.body_of(feature)
    if step.get("stay") and was is not None and bodies.alive(was):
        self.body = was


def _snap_said(self, step, feature):
    """The sentences an AI wants after a Snap Fit: who got the hooks, who the grooves."""
    from fission180 import bodies, plastic_snap
    from .plastic_ops import _mm, without_rule

    o = plastic_snap.current_options(feature)
    hook, other = bodies.body_of(feature), plastic_snap.other_body(feature)
    skipped = plastic_snap.skipped_of(feature)
    count = len(step["points"]) - len(skipped)
    plural = "" if count == 1 else "s"
    if o["hook"]:
        self.notes.append(
            "%d hook%s on %s: beam %s long x %s wide x %s thick, catch %s deep (mm)."
            % (
                (count, plural, hook.Label)
                + tuple(_mm(o[k]) for k in ("length", "width", "thickness", "catch_depth"))
            )
        )
    if o["groove"]:
        what = "loop" if o["type"] == "loop" else "groove"
        if other is None:
            self.notes.append(
                "No %s was made: no other body was found where the catch goes." % what
            )
        else:
            self.notes.append("%d %s%s in %s." % (count, what, plural, other.Label))
    self.notes.extend(_warned(feature))
    self.notes.extend(filter(None, [without_rule(self.doc, [hook, other])]))


def rim_edges(self, source, body, mate, rim, face=None):
    """The names of the edges of a rim's inside or outside outline ("inner" / "outer"): of
    the flat face `face` picks, else of the one where `body` rests on `mate` (or on any other
    body). A small opening in the rim (a boss's hole) is not its inside: the widest one is."""
    from fission180 import bodies

    shape = bodies.global_shape(source)
    faces = {
        "Face%d" % i: f
        for i, f in enumerate(shape.Faces, 1)
        if type(f.Surface).__name__ == "Plane" and len(f.Wires) > 1
    }
    if face is not None:
        name = selectors.select(source.Shape, face, "faces")[0]
        if name not in faces:
            raise BuildError("face is not a flat rim: a flat face with an opening in it")
        found = faces[name]
    else:
        others = [mate] if mate is not None else bodies.solid_bodies(self.doc)
        whole = [bodies.global_shape(b) for b in others if b is not body]
        touching = []
        for f in faces.values():
            probe = f.extrude(f.normalAt(0, 0) * 0.02)
            near = [s for s in whole if s.BoundBox.intersect(probe.BoundBox)]
            area = sum(probe.common(s).Volume for s in near) / 0.02
            if area > 1e-3:
                touching.append((area, f))
        if touching:
            found = max(touching, key=lambda t: t[0])[1]
        elif len(faces) == 1:
            found = list(faces.values())[0]
        else:
            raise BuildError(
                "rim needs face here (the flat rim face): no other body rests on this one, and "
                "%s of its flat faces have an opening" % (len(faces) or "none")
            )
    wire = found.OuterWire
    if rim == "inner":
        inner = [w for w in found.Wires if not w.isSame(found.OuterWire)]
        wire = max(inner, key=lambda w: w.BoundBox.DiagonalLength)
    names = []
    for edge in wire.Edges:
        names.extend("Edge%d" % i for i, e in enumerate(shape.Edges, 1) if e.isSame(edge))
    return names


def _warned(feature):
    """What the step itself warns about, in each body it changes (the timeline's warning)."""
    from fission180 import modify_bodies, plastic_snap

    said = []
    for obj in [feature] + list(modify_bodies.followers_of(feature) or []):
        text = str(getattr(obj, plastic_snap.WARNING, "") or "").strip().rstrip(".")
        if text and text not in said:
            said.append(text)
    return [text[0].upper() + text[1:] + "." for text in said]


def op_sf_snap_fit(self, step):
    from fission180 import plastic_snap

    was = self.body
    sketch = _point_sketch(self, step)
    hook = _body_of_step(self, step["hook"], "sf_snap_fit") if "hook" in step else None
    other = _body_of_step(self, step["other"], "sf_snap_fit") if "other" in step else None
    try:
        feature = plastic_snap.make(
            sketch,
            dict(step.get("options", {})),
            hook_body=hook,
            groove_body=other,
            name=step["id"],
        )
    except plastic_snap.SnapError as exc:
        raise BuildError("sf_snap_fit %r: %s" % (step["id"], exc))
    self.objects[step["id"]] = feature
    self.ops[step["id"]] = "sf_snap_fit"
    _stay(self, step, feature, was)
    self._recompute(step, feature)
    _snap_said(self, step, feature)
    return feature


def op_sf_snap_fit_edit(self, step):
    from fission180 import bodies, plastic_snap

    target = self.objects.get(step["target"])
    if target is None or self.ops.get(step["target"]) != "sf_snap_fit":
        raise BuildError("sf_snap_fit_edit: %r is not a snap fit step" % step["target"])
    try:
        plastic_snap.update(target, options=dict(step["set"]))
    except plastic_snap.SnapError as exc:
        raise BuildError("sf_snap_fit_edit %r: %s" % (step["target"], exc))
    self.body = bodies.body_of(target)
    self._recompute(step, target)
    return target


def _lip_said(self, feature):
    from fission180 import bodies, plastic_lip
    from .plastic_ops import _mm, without_rule

    o = plastic_lip.current_options(feature)
    own, mate = bodies.body_of(feature), plastic_lip.mate_of(feature)
    lip = "lip %s wide x %s high" % (_mm(o["lip_width"]), _mm(o["lip_height"]))
    # (of Lip And Groove it follows from the lip and the clearance, not from its own two sizes)
    (a, b), _bottom, deep = plastic_lip.core.groove_section(o)
    groove = "groove %s wide x %s deep" % (_mm(b - a), _mm(deep))
    if o["type"] == "lip_and_groove":
        first, second = (groove, lip) if o["swap"] else (lip, groove)
        if mate is None:
            self.notes.append(
                "On %s: %s (mm). No other body rests on this rim: no %s was made."
                % (own.Label, first, second.split(" ")[0])
            )
        else:
            self.notes.append("On %s: %s; on %s: %s (mm)." % (own.Label, first, mate.Label, second))
    else:
        self.notes.append("On %s: %s (mm)." % (own.Label, lip if o["type"] == "lip" else groove))
    self.notes.extend(_warned(feature))
    self.notes.extend(filter(None, [without_rule(self.doc, [own, mate])]))


def op_sf_lip(self, step):
    from fission180 import bodies, plastic_lip

    source = self.objects.get(step["of"]) if "of" in step else self._tip()
    if source is None:
        raise BuildError("sf_lip %r: no step %r" % (step["id"], step.get("of")))
    body = bodies.body_of(source)
    if body is not None and body.Tip is not None:
        source = body.Tip
    was = self.body
    mate = _body_of_step(self, step["mate"], "sf_lip") if "mate" in step else None
    if step.get("rim"):
        names = rim_edges(self, source, body, mate, step["rim"], step.get("face"))
    else:
        names = selectors.select(source.Shape, step["edges"], "edges")
    try:
        feature = plastic_lip.make(
            source, names, dict(step.get("options", {})), mate=mate, name=step["id"]
        )
    except plastic_lip.LipError as exc:
        why = str(exc)
        if "outer or the inner outline" in why:
            why += ' rim: "inner" or "outer" instead of edges does it.'
        raise BuildError("sf_lip %r: %s" % (step["id"], why))
    self.objects[step["id"]] = feature
    self.ops[step["id"]] = "sf_lip"
    _stay(self, step, feature, was)
    self._recompute(step, feature)
    _lip_said(self, feature)
    return feature


def op_sf_lip_edit(self, step):
    from fission180 import bodies, plastic_lip

    target = self.objects.get(step["target"])
    if target is None or self.ops.get(step["target"]) != "sf_lip":
        raise BuildError("sf_lip_edit: %r is not a lip step" % step["target"])
    try:
        plastic_lip.update(target, options=dict(step["set"]))
    except plastic_lip.LipError as exc:
        raise BuildError("sf_lip_edit %r: %s" % (step["target"], exc))
    self.body = bodies.body_of(target)
    self._recompute(step, target)
    return target


Builder.op_sf_snap_fit = op_sf_snap_fit
Builder.op_sf_snap_fit_edit = op_sf_snap_fit_edit
Builder.op_sf_lip = op_sf_lip
Builder.op_sf_lip_edit = op_sf_lip_edit
