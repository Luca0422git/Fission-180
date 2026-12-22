# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design steps for INSERT > Hardware... (screws, nuts, washers, heat-set inserts,
magnets and the hole each needs), built with the same Fission 180 code as the dialog
(fission180/hardware.py). Registered on core.Builder when core.py is imported; the step
format is checked by Fission180Tests/golden/hardware_schema.py.

  {"op": "sf_hardware", "id": "hw1", "face": <face selector>, "at": [x, y, z],
   "standard": "iso4762", "size": "3", "length": 10, "make_hole": true, ...}
  {"op": "sf_hardware", "id": "hw1", "edge": <edge selector of one round edge>, ...}
  {"op": "sf_hardware", "id": "hw1", "wall": <face selector of a hole's wall, a countersink
   or a shaft's side>, "at": [x, y, z] (optional: where it was clicked), ...}
  {"op": "sf_hardware", "id": "hw1", "onto": <a screw put in by sf_hardware: its step id,
   its component's name or label>, "stack": "tip" | "head", "standard": "iso4032", ...}
      a nut or a washer onto that screw (the dialog's click on a screw): at its end, past
      the parts it holds and the washers on it, or (a washer, "stack": "head") under its
      head, the screw moving out by the washer's thickness; the screw's size; "similar":
      true puts one on every screw of that insert.
  {"op": "sf_hardware", "id": "hw1", "sketch": <sketch step id>, "point": [x, y], ...}
      on the sketch's point nearest [x, y] (sketch coordinates), along the sketch's normal,
      its hole made there when the point is on a face; the joint is on the point.
  {"op": "sf_hardware", "id": "hw1", ...}   (no place: the part comes in at the origin)
      Click a flat face of the current body at `at` (design coordinates), a round edge (a
      hole's rim) or a hole's wall: a new component with the part, and its Hole step in the
      current body. Options: standard (hardware_core.STANDARD_ORDER: iso4762, asme_shcs,
      iso4029, as568, bearing, din471 ...), size ("3", "1/4", "#10", "6x3", "012", "6202"),
      length (mm), thread ("" = coarse, or "1/4-28 UNF"), modeled (threads), variant (a
      bearing: open | zz | 2rs), flip, offset (along the axis), make_hole, fit (close |
      normal | loose), sink_head, hole_depth (all | length), clearance (a magnet's pocket).
      "auto": true: on a hole, a shaft or a round edge the part takes what the dialog
      takes from the place (Fusion's Size Automatic): its size from the diameter (unless
      "size" is given), no second hole (unless "make_hole" is given), the head seated in the
      counterbore or countersink (unless "sink_head" is given). "similar": true fills every
      hole like the one clicked on the same face (occurrences of the one part). "joint":
      true holds each to what it is placed on with a rigid joint on its hole's edge.
      "hardware_count": how many places the part ended up on.
      "hardware_bbox": [xmin, ymin, zmin, xmax, ymax, zmax] checks where the part ended up
      (design coordinates). The measured body stays the clicked one; expect_bodies with the
      step's id measures the part's own body.

  {"op": "sf_hardware_edit", "target": "hw1", "set": {"length": 16}}
      double-click the Hardware step in the timeline and change these options (its hole
      follows); "hardware_bbox" as above.
"""

from . import selectors
from .core import Builder, BuildError

HARDWARE_KEYS = (
    "standard",
    "size",
    "length",
    "thread",
    "modeled",
    "variant",
    "flip",
    "offset",
    "make_hole",
    "fit",
    "sink_head",
    "hole_depth",
    "clearance",
    "stack",
)
PLACES = ("face", "edge", "wall", "onto", "sketch")


def _options(step):
    from fission180 import hardware_core

    options = {k: step[k] for k in HARDWARE_KEYS if k in step}
    if "standard" in options:
        options["kind"] = hardware_core.kind_of(options["standard"])
    return options


def _check_bbox(step, feature):
    want = step.get("hardware_bbox")
    if want is None:
        return
    from fission180 import hardware

    shape = feature.Shape.copy()
    component = hardware.component_of(feature)
    if component is not None:
        shape.transformShape(component.getGlobalPlacement().toMatrix())
    box = shape.BoundBox
    have = [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]
    if any(abs(a - b) > 1e-4 for a, b in zip(have, want)):
        raise BuildError(
            "%s: the part's box is %s, expected %s"
            % (step.get("id", step.get("target")), [round(v, 6) for v in have], want)
        )


def _name_body(feature):
    """The body of a part the AI put in is called after its component ("Body1" said nothing, and
    the AI's next change was refused until it had given it a name of its own)."""
    from fission180 import hardware

    body, component = hardware.body_of(feature), hardware.component_of(feature)
    if body is not None and component is not None and body.Label.startswith("Body"):
        body.Label = "%s body" % component.Label


def _name_body(feature):
    """The body of a part the AI put in is called after its component ("Body1" said nothing, and
    the AI's next change was refused until it had given it a name of its own)."""
    from fission180 import hardware

    body, component = hardware.body_of(feature), hardware.component_of(feature)
    if body is not None and component is not None and body.Label.startswith("Body"):
        body.Label = "%s body" % component.Label


def _settle(self, step, feature):
    from fission180 import hardware

    if step["op"] == "sf_hardware":
        _name_body(feature)
    self.doc.recompute()
    for obj in (feature, hardware.hole_of(feature)):
        if obj is None:
            continue
        state = list(getattr(obj, "State", []))
        if "Invalid" in state or "Error" in state or obj.Shape.isNull():
            raise BuildError(
                "step %r (%s): %s failed: %s"
                % (step.get("id", step.get("target")), step["op"], obj.Label, state)
            )
    _check_bbox(step, feature)
    return feature


def _pick_names(self, tip, spec, element):
    """What a place selector picks, its numbers in design coordinates like `at`
    (selectors.select_in_design)."""
    from fission180 import bodies

    body = bodies.body_of(tip)
    place = body.getGlobalPlacement() if body is not None else None
    names, note = selectors.select_in_design(tip.Shape, spec, element, place)
    if note:
        _note(self, note)
    return names


def _note(self, text):
    notes = getattr(self, "notes", None)
    if notes is not None:
        notes.append(text)


def _say_where(self, feature, pick):
    """Notes for the AI's answer: what came in, where each one stands and points, what holds it,
    and what it runs into. "Done: Hardware iso4017" said none of it, and three screws went in from
    the wrong side unseen."""
    if getattr(self, "notes", None) is None:
        return
    import FreeCAD as App

    from fission180 import analysis, bodies, components, hardware, hardware_core, joints
    from fission180.ai import assembly_facts as facts

    options = hardware.read(feature)[1]
    parts = hardware.occurrences(feature)
    held = {joints.part1(j).Name: j for j in hardware.joints_of(feature) if joints.part1(j)}
    rows = []
    for part in parts[:12]:
        place = joints.global_placement(part)
        out = place.Rotation.multVec(App.Vector(0, 0, 1))
        text = "%s (component %s) at [%s], its outer side along [%s]" % (
            part.Label,
            part.Name,
            ", ".join("%g" % c for c in facts.xyz(place.Base)),
            ", ".join("%g" % c for c in facts.xyz(out, 3)),
        )
        joint = held.get(part.Name)
        home = components.container_of(part)
        if joint is not None:
            text += ", held to %s by a rigid joint (%s)" % (joints.part2(joint).Label, joint.Name)
        elif home is not None:
            text += ", inside the component %s and moving with it" % home.Label
        else:
            text += ", held by nothing (joint: true joins it)"
        rows.append(text)
    more = "" if len(parts) <= 12 else "; and %d more" % (len(parts) - 12)
    _note(
        self,
        "Put in %d x %s: %s%s." % (len(parts), hardware_core.name(options), "; ".join(rows), more),
    )
    # what it runs into, but for the part its hole is in and the screw it is on
    skip = {p.Name for p in parts}
    target = bodies.body_of(pick[0]) if pick is not None else None
    if target is not None:
        skip.add(target.Name)
    hits = []
    others = [
        b
        for b in bodies.present_bodies(self.doc)
        if bodies.has_solid(b)
        and b.Name not in skip
        and not any(components.is_inside(b, p) or components.container_of(b) is p for p in parts)
    ]
    for part in parts[:12]:
        for own in components.bodies_in(self.doc, part):
            shape = bodies.global_shape(own)
            for other in others:
                pairs = analysis.interference(
                    [(part.Label, shape), (other.Label, bodies.global_shape(other))]
                )
                hits += [(a, b, v) for a, b, v, _s in facts.split_pairs(pairs)[0]]
    if hits:
        _note(self, "Warning: %s." % facts.overlap_text(hits[:8]))


def op_sf_hardware(self, step):
    import FreeCAD as App

    from fission180 import hardware, hardware_core

    if not any(key in step for key in PLACES):
        # no place: the part comes in at the origin (Fusion's Insert McMaster-Carr Component)
        try:
            feature = hardware.make(self.doc, None, _options(step))
        except hardware_core.HardwareError as exc:
            raise BuildError("sf_hardware %r: %s" % (step["id"], exc))
        self.objects[step["id"]] = feature
        self.ops[step["id"]] = "sf_hardware"
        _settle(self, step, feature)
        _tell(self, feature, None)
        return feature
    if "onto" in step:
        pick = _onto(self, step)
    elif "sketch" in step:
        pick = _sketch_point(self, step)
    elif "edge" in step:
        tip = self._tip()
        names = _pick_names(self, tip, step["edge"], "edges")
        if len(names) != 1:
            raise BuildError(_one(step, "edge", names, "edges"))
        pick = (tip, names[0], None)
    elif "wall" in step:
        tip = self._tip()
        names = _pick_names(self, tip, step["wall"], "faces")
        if len(names) != 1:
            raise BuildError(_one(step, "wall", names, "faces"))
        pick = (tip, names[0], App.Vector(*step["at"]) if "at" in step else None)
    else:
        tip = self._tip()
        names = _pick_names(self, tip, step["face"], "faces")
        if len(names) != 1:
            raise BuildError(_one(step, "face", names, "faces"))
        pick = (tip, names[0], App.Vector(*step["at"]))
    try:
        options = _options(step)
        more = []
        if "sketch" in step and "make_hole" not in step:
            # (the dialog: a point off the part's faces has nothing to drill)
            if hardware.spot(*pick).get("face_point") is None:
                options["make_hole"] = False
        if step.get("auto") or step.get("similar") or "onto" in step:
            from fission180 import hardware_place

            place = hardware.spot(*pick, stack=options.get("stack", "auto"))
            if step.get("auto") or place.get("fastener"):
                options = hardware.fit_to_place(options, place, given=set(step))
            if place.get("fastener") and "size" in step and options.get("size") != step["size"]:
                # (onto a screw the screw's thread size is taken, whatever size was asked: say
                # so, the answer showed only the part's box)
                notes = getattr(self, "notes", None)
                if notes is not None:
                    notes.append(
                        "Size %s, not %s: a nut or a washer onto a screw takes the screw's thread."
                        % (options.get("size"), step["size"])
                    )
            if step.get("similar") and place.get("fastener"):
                more = hardware_place.similar_screws(pick[0], place)
            elif step.get("similar"):
                more = [(pick[0], sub, c) for sub, c in hardware_place.similar(pick[0], place)]
        feature = hardware.make(self.doc, pick, options, more=more)
    except hardware_core.HardwareError as exc:
        raise BuildError("sf_hardware %r: %s" % (step["id"], exc))
    self.objects[step["id"]] = feature
    self.ops[step["id"]] = "sf_hardware"
    _settle(self, step, feature)
    if step.get("joint"):
        try:
            hardware.join(feature)
            self.doc.recompute()
        except Exception as exc:
            raise BuildError("sf_hardware %r: no joint: %s" % (step["id"], exc))
    want = step.get("hardware_count")
    if want is not None and len(hardware.occurrences(feature)) != want:
        raise BuildError(
            "sf_hardware %r: the part stands on %d places, expected %d"
            % (step["id"], len(hardware.occurrences(feature)), want)
        )
    _tell(self, feature, pick)
    return feature


def _tell(self, feature, pick):
    try:
        _say_where(self, feature, pick)
    except Exception as exc:  # (the part is in; only its description is missing)
        from fission180 import warn

        warn("AI hardware: what was put in could not be described: %s" % exc)


def _one(step, key, names, element):
    """Why a place selector that picks other than one element is refused, and the fix."""
    from .selectors import count_hint

    text = "sf_hardware %r: %r picks %d %s (%s), the part goes on one" % (
        step["id"],
        key,
        len(names),
        element,
        ", ".join(names[:8]) + (", ..." if len(names) > 8 else "") if names else "nothing",
    )
    if len(names) > 1 and key != "face":
        text += " (similar: true then fills every hole like it)"
    return text + count_hint(len(names), 1, element, all_ok=False)


def _onto(self, step):
    """(object, element, point) of a click on the screw `onto` names (a nut or a washer
    goes onto it)."""
    from fission180 import bodies, components, hardware_place

    obj = self.objects.get(step["onto"])
    if obj is not None and components.is_component(obj):
        found = components.bodies_in(obj.Document, obj)
        obj = found[0] if found else None
    if obj is not None and bodies.is_body(obj):
        obj = obj.Tip
    if obj is None or not hardware_place.is_shank(obj):
        raise BuildError(
            "sf_hardware %r: 'onto' must name a screw put in by insert_hardware (its step id, "
            "or its component's name)" % step["id"]
        )
    return obj, "Face1", None


def _sketch_point(self, step):
    """(sketch, "VertexN", point) of the sketch's point nearest step["point"] ([x, y] in the
    sketch's own coordinates)."""
    import FreeCAD as App

    from fission180 import hardware_place

    sketch = self.objects.get(step["sketch"])
    if sketch is None or self.ops.get(step["sketch"]) != "sketch":
        raise BuildError("sf_hardware %r: 'sketch' must name a sketch" % step["id"])
    at = step.get("point")
    if not isinstance(at, (list, tuple)) or len(at) != 2:
        raise BuildError("sf_hardware %r: 'point' is [x, y] in the sketch" % step["id"])
    wanted = sketch.getGlobalPlacement().multVec(App.Vector(float(at[0]), float(at[1]), 0))
    shape = hardware_place.global_shape(sketch)
    best = None
    for i, vertex in enumerate(shape.Vertexes):
        gap = (vertex.Point - wanted).Length
        if best is None or gap < best[0]:
            best = (gap, "Vertex%d" % (i + 1), App.Vector(vertex.Point))
    if best is None or best[0] > 1e-3:
        raise BuildError(
            "sf_hardware %r: %s has no point at %s (draw a point there first)"
            % (step["id"], sketch.Label, list(at))
        )
    return sketch, best[1], best[2]


def op_sf_hardware_edit(self, step):
    from fission180 import hardware, hardware_core

    target = self.objects.get(step["target"])
    if target is None or self.ops.get(step["target"]) != "sf_hardware":
        raise BuildError("sf_hardware_edit: %r is not a hardware step" % step["target"])
    options = _options(step["set"])
    try:
        feature = hardware.update(target, options=options)
    except hardware_core.HardwareError as exc:
        raise BuildError("sf_hardware_edit %r: %s" % (step["target"], exc))
    _settle(self, step, feature)
    _tell(self, feature, hardware.pick_of(feature))
    return feature


Builder.op_sf_hardware = op_sf_hardware
Builder.op_sf_hardware_edit = op_sf_hardware_edit
