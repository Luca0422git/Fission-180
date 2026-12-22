# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design steps for the SURFACE tab, built with the same Fission 180 code the dialogs use
(fission180/surface.py: surface.build), registered on core.Builder when the package is
imported.

  {"op": "sf_surface", "id": "w1", "kind": "extrude", "refs": [ref, ...], "refs2": [...],
   "options": {...}, "remove": [{"step": id, "at": [x, y, z]}], "cells": [[x, y, z]],
   "bodies": [step ids], "target": step id}
      kind: a SURFACE tool (surface_core.KINDS: extrude, revolve, sweep, loft, patch,
      ruled, offset, boundary_fill, thicken, trim, untrim, extend, stitch, unstitch,
      reverse_normal); refs / refs2 / refs3: what the dialog's boxes hold, in its order
      (surface_ui.py: profile / path / axis / tools ...):
        {"sketch": id, "at": [x, y]}     the sketch curve through that sketch point,
                                         chained like Chain Selection ("chain": false: just
                                         it; "tangent": true: through tangent joints only)
        {"sketch": id}                    every curve of the sketch
        {"plane": "XY"} / {"axis": "Z"}   an origin plane / axis
        {"step": id}                      that step's body, whole (Stitch, Trim, Fill tools)
        {"step": id, "faces": selector}   faces / edges of that step's body as it is now
        {"step": id, "edges": selector}
      remove: Trim's pieces (a point on each, in the body of `step`); cells: Boundary
      Fill's cells (a point inside each); bodies: Reverse Normal's bodies; target: the
      solid body a Thicken / Boundary Fill joins, cuts or intersects.
      The body the step is in becomes the one the model measures (Fusion: the body you
      work on).
  {"op": "sf_surface_edit", "target": "w1", "set": {options}}
      double-click the step in the timeline and change its fields
"""

import FreeCAD as App
import Part

from . import selectors, step_rules
from .core import _AXIS_ROLE, _PLANE_ROLE, Builder, BuildError, not_a_sketch, unknown_step

REF_KEYS = ("refs", "refs2", "refs3")


def _body(builder, name, where):
    from fission180 import bodies

    obj = builder.objects.get(name)
    if obj is None:
        raise unknown_step(name, where + ": ")
    body = obj if bodies.is_body(obj) else bodies.body_of(obj)
    if body is None:
        raise BuildError("%s: step %r is in no body" % (where, name))
    return body


def _sketch_curve(builder, spec, where):
    from fission180 import curves

    sketch = builder.objects.get(spec["sketch"])
    if sketch is None or builder.ops.get(spec["sketch"]) not in ("sketch", "sf_curves"):
        raise not_a_sketch(spec["sketch"], sketch is not None, where)
    if "at" not in spec:
        return [(sketch, "")]
    at = spec["at"]
    point = sketch.getGlobalPlacement().multVec(App.Vector(at[0], at[1], 0))
    probe = Part.Vertex(point)
    hit = None
    for i, edge in enumerate(sketch.Shape.Edges, start=1):
        if edge.distToShape(probe)[0] < 1e-6:
            hit = "Edge%d" % i
            break
    if hit is None:
        raise BuildError("%s: no curve of %s through %s" % (where, spec["sketch"], at))
    if not spec.get("chain", True):
        return [(sketch, hit)]
    return [(sketch, n) for n in curves.chain(sketch, hit, tangent=bool(spec.get("tangent")))]


def _refs(builder, specs, where):
    out = []
    for spec in specs or []:
        if "sketch" in spec:
            out += _sketch_curve(builder, spec, where)
        elif "plane" in spec:
            out.append((builder._origin(_PLANE_ROLE[spec["plane"]]), ""))
        elif "axis" in spec:
            out.append((builder._origin(_AXIS_ROLE[spec["axis"]]), ""))
        elif "faces" in spec or "edges" in spec:
            body = _body(builder, spec["step"], where)
            what = "faces" if "faces" in spec else "edges"
            names = selectors.select(body.Tip.Shape, spec[what], what)
            if not names:
                raise BuildError("%s: the %s selector picks nothing" % (where, what))
            out += [(body.Tip, n) for n in names]
        elif "step" in spec:
            out.append((_body(builder, spec["step"], where), ""))
        else:
            raise BuildError("%s: unknown reference %r" % (where, spec))
    return out


def _broken(doc):
    return {
        o.Name
        for o in doc.Objects
        if "Invalid" in list(getattr(o, "State", [])) or "Error" in list(getattr(o, "State", []))
    }


def _finish(builder, step, feature, where, before=()):
    """Recompute; steps this one broke fail it (steps broken before it are not its doing:
    an AI working on a design with one broken step can still use the SURFACE tools)."""
    from fission180 import bodies

    builder.doc.recompute()
    broken = []
    for name in sorted(_broken(builder.doc) - set(before)):
        obj = builder.doc.getObject(name)
        why = ""
        try:
            why = str(obj.getStatusString() or "").strip()
        except Exception:
            pass
        # the reason with the name (before, an AI only learned "Surface1 failed")
        broken.append("%s (%s)" % (obj.Label, why) if why and why != "Valid" else obj.Label)
    if broken:
        raise BuildError("%s: these steps failed: %s" % (where, ", ".join(broken)))
    body = bodies.body_of(feature)
    if body is not None:
        builder.body = body  # Fusion: the body you work on
    return feature


def _loft_starts(builder, step, options, flat, where):
    """start_points of a surface loft: per profile [x, y, z] (design coordinates) or null."""
    from fission180 import loft_skin, surface

    spots = options.get("start_points") or []
    if not spots:
        return []
    groups = surface.loft_groups(flat, options["groups"])
    if len(spots) != len(groups):
        raise BuildError(
            "%s: start_points needs one place (or null) per profile: %d for %d profiles"
            % (where, len(spots), len(groups))
        )
    found = []
    for group, spot in zip(groups, spots):
        shape = surface.section_shape(group)
        if spot is None or shape.ShapeType == "Vertex":
            found.append(None)
            continue
        if len(spot) != 3:
            raise BuildError("%s: a start point is [x, y, z] in the design" % where)
        found.append(loft_skin.start_at(loft_skin.Profile(shape), App.Vector(*spot)))
    return found


def op_sf_surface(self, step):
    from fission180 import bodies, surface
    from fission180 import surface_core as core

    where = "sf_surface %r" % step["id"]
    before = _broken(self.doc)
    kind = step["kind"]
    refs = {key: _refs(self, step.get(key), where) for key in REF_KEYS}
    options = dict(step.get("options") or {})
    if kind == "loft":
        groups = []
        for spec in step.get("refs") or []:
            groups.append(len(_refs(self, [spec], where)))
        options["groups"] = groups
        options.setdefault("smooth_close", step_rules.closes_smoothly(step))
        options.setdefault("fine_rails", step_rules.fine_rails(step))
        options["start_points"] = _loft_starts(self, step, options, refs["refs"], where)
    if "remove" in step:
        options["cells"] = [
            [_body(self, r["step"], where).Name, [float(c) for c in r["at"]]]
            for r in step["remove"]
        ]
    if "cells" in step:
        options["cells"] = [[float(c) for c in p] for p in step["cells"]]
    if "bodies" in step:
        options["bodies"] = [_body(self, name, where) for name in step["bodies"]]
    if "target" in step:
        options["target"] = _body(self, step["target"], where)
    if kind == "trim" and not refs["refs2"]:
        # the dialog lists the other surfaces the tool cuts (TrimPanel._candidates)
        refs["refs2"] = [
            (_body(self, r["step"], where), "")
            for r in step.get("remove") or []
            if _body(self, r["step"], where) not in [o for o, _s in refs["refs"]]
        ]
    try:
        feature = surface.build(kind, refs, options, name=step["id"])
    except core.SurfaceError as exc:
        raise BuildError("%s: %s" % (where, exc))
    self.objects[step["id"]] = feature
    self.ops[step["id"]] = "sf_surface"
    _finish(self, step, feature, where, before)
    if feature.Shape.isNull() or not bodies.alive(feature):
        raise BuildError("%s: no shape" % where)
    return feature


def op_sf_surface_edit(self, step):
    from fission180 import surface
    from fission180 import surface_core as core

    where = "sf_surface_edit %r" % step["target"]
    target = self.objects.get(step["target"])
    if target is None or self.ops.get(step["target"]) != "sf_surface":
        raise BuildError("%s: not a sf_surface step" % where)
    before = _broken(self.doc)
    kind, refs, options = surface.read(target)
    change = dict(step["set"])
    if kind == "loft" and change.get("start_points"):  # places in the design, as when made
        spots = dict(options, start_points=change["start_points"])
        change["start_points"] = _loft_starts(self, step, spots, refs["refs"], where)
    options.update(change)
    try:
        feature = surface.build(kind, refs, options, target)
    except core.SurfaceError as exc:
        raise BuildError("%s: %s" % (where, exc))
    self.objects[step["target"]] = feature
    return _finish(self, step, feature, where, before)


Builder.op_sf_surface = op_sf_surface
Builder.op_sf_surface_edit = op_sf_surface_edit
