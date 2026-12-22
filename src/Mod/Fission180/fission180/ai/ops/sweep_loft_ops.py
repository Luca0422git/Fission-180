# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design steps for Fusion's Sweep, Loft, Rib and Web, built with the same Fission 180 code
their dialogs use (fission180/sweep.py, loft.py, rib.py). Registered on core.Builder when
the package is imported.

  {"op": "sf_curves", "id": "p1", "plane": "XZ", "offset": 0,
   "curves": [{"line": [x1, y1, x2, y2]}, {"arc": [cx, cy, r, a0, a1]}, {"point": [x, y]},
              {"circle": [cx, cy, r]}, {"polyline": [[x, y], ...]}]}
      a sketch with open curves (paths, rails, rib curves) and points; arcs run counter-
      clockwise from a0 to a1 (degrees); a polyline stays open.

  {"op": "sf_sweep", "id": "w1", "profile": "s1" | "regions": [[x, y]] | "face": selector,
   "path": <curves>, "rail": <curves>, "type": "single" | "rail" | "surface",
   "surface": {"faces": selector} (Path + Guide Surface), "distance": 1,
   "distance2": 1, "taper": 0, "twist": 0, "orientation": "perpendicular" | "parallel",
   "scaling": "scale" | "stretch" | "none", "rail_extent": "perpendicular" | "full" (where a
   rail shorter than the path ends the sweep; step rules 10), "operation": "auto" | join | cut | intersect |
   new_body}
      <curves>  "p1"                             every curve of sketch p1
                {"sketch": "p1", "at": [x, y]}   the curve through that sketch point and
                                                 the curves joined to it smoothly (Fusion's
                                                 Chain Selection; "chain": false for just it);
                                                 a sweep's path and rail: round sharp corners
                                                 too (step rules 8)
                {"edge": selector}               edges of the part as it is now
      profile   a sketch step (its one area, like the dialog takes it; a sketch with several
                areas is taken whole), "regions" to click areas of "profile", or "face"

  {"op": "sf_sweep_edit", "target": "w1", "set": {"distance": 0.5, ...}}
      double-click the sweep in the timeline and change these options.

  {"op": "sf_loft", "id": "l1", "profiles": [<profile>, ...], "rails": [<curves>, ...],
   "centerline": <curves>, "guide": "rails" | "centerline", "closed": false,
   "operation": "auto" | join | cut | intersect | new_body}
      profiles in loft order: {"profile": "s1"} (its one area, else the whole sketch),
      {"profile": "s1", "region": [x, y]}, {"face": selector}, {"point": {"sketch": "p1",
      "at": [x, y]}} (a sketch point, first or last only). Each rails entry is one rail (any
      number of them). "start_points": [[x, y] | null, ...] one per profile, in its sketch (a
      face: [x, y, z] in the design): where its outline starts, against a twist.

  {"op": "sf_loft_edit", "target": "l1", "set": {"closed": true, ...}}

  {"op": "sf_rib", "id": "r1", "curves": <curves>, "kind": "rib" | "web", "thickness": 2,
   "thickness_side": "symmetric" | "one_side", "flip_side": false,
   "depth_type": "to_next" | "depth", "depth": 10, "flip": false, "extend": true,
   "draft_angle": 0, "pull": "XY" | {"face": selector}, "flip_pull": false,
   "thickness_at": "bottom" | "top", "fillet": 0}
      a Rib (one open curve, grows in the sketch plane) or a Web (open curves, grows out of
      the sketch plane); always joins the part. Draft tilts the sides along the pull (an
      origin plane or a face of the part; none: from the part to the curves), Fillet rounds
      where it meets the part.

  {"op": "sf_rib_edit", "target": "r1", "set": {"thickness": 3, ...}}
"""

import math

import FreeCAD as App
import Part

from . import selectors, step_rules
from .core import _PLANE_ROLE, Builder, BuildError, not_a_sketch

SWEEP_KEYS = (
    "type",
    "distance",
    "distance2",
    "taper",
    "twist",
    "orientation",
    "scaling",
    "rail_extent",
    "operation",
)


def draw_curves(sketch, curves, where="curves", construction=False, full=None):
    """Add open curves and points ({"line": [x1, y1, x2, y2]}, {"arc": [cx, cy, r, a0, a1]},
    {"circle": [cx, cy, r]}, {"point": [x, y]}, {"polyline": [[x, y], ...]}) to a sketch;
    the "sf_curves" step and the AI tool that draws in an existing sketch use it. Curves whose
    ends meet are joined, level and upright lines kept so (core.join_curves)."""
    first = len(sketch.Geometry)
    pieces = []
    for number, item in enumerate(curves):
        if "line" in item:
            x1, y1, x2, y2 = item["line"]
            geometry = [Part.LineSegment(App.Vector(x1, y1, 0), App.Vector(x2, y2, 0))]
        elif "arc" in item:
            cx, cy, r, a0, a1 = item["arc"]
            circle = Part.Circle(App.Vector(cx, cy, 0), App.Vector(0, 0, 1), r)
            geometry = [Part.ArcOfCircle(circle, math.radians(a0), math.radians(a1))]
        elif "circle" in item:
            cx, cy, r = item["circle"]
            geometry = [Part.Circle(App.Vector(cx, cy, 0), App.Vector(0, 0, 1), r)]
        elif "point" in item:
            x, y = item["point"]
            geometry = [Part.Point(App.Vector(x, y, 0))]
        elif "polyline" in item:
            pts = item["polyline"]
            geometry = [
                Part.LineSegment(App.Vector(a[0], a[1], 0), App.Vector(b[0], b[1], 0))
                for a, b in zip(pts, pts[1:])
            ]
        else:
            raise BuildError("%s: unknown curve %r" % (where, item))
        pieces.append((len(sketch.Geometry), len(geometry), number))
        for geo in geometry:
            sketch.addGeometry(geo, construction)
    if full is not None:  # (outlines.Full: joined, held and dimensioned once all is drawn)
        full.curves(pieces)
        return
    from . import core

    core.join_curves(sketch, first)


def op_sf_curves(self, step):
    sketch = self.body.newObject("Sketcher::SketchObject", step["id"])
    sketch.AttachmentSupport = (self._origin(_PLANE_ROLE[step["plane"]]), [""])
    sketch.MapMode = "FlatFace"
    if step.get("offset"):  # (rules 6: a plus on XZ goes to +Y: step_rules.offset_along)
        offset = step_rules.offset_along(step, step["plane"], step["offset"])
        sketch.AttachmentOffset = App.Placement(App.Vector(0, 0, offset), App.Rotation())
    full = self._full(step)
    draw_curves(sketch, step["curves"], "sf_curves %r" % step["id"], full=full)
    self._finish_full(sketch, step, full)
    self.objects[step["id"]] = sketch
    self.ops[step["id"]] = "sf_curves"
    self.doc.recompute()
    if "Invalid" in list(sketch.State):
        raise BuildError("sf_curves %r: the sketch is invalid" % step["id"])
    return sketch


def _sketch(builder, name, where):
    sketch = builder.objects.get(name)
    if sketch is None or builder.ops.get(name) not in ("sketch", "sf_curves"):
        raise not_a_sketch(name, sketch is not None, where)
    return sketch


def curves_of(builder, spec, where, corners=False):
    """Curve references for a path / rail / rib spec (see the module text). corners: a chain
    goes round a sketch's sharp corners too (step rules 8: a sweep's path and rail)."""
    from fission180 import curves, sketch3d

    if isinstance(spec, str):
        sketch = _sketch(builder, spec, where)
        in_space = sketch3d.curves_of(sketch)
        if in_space is not None and not sketch.Shape.Edges:
            sketch = in_space  # (a sketch of 3D curves only: sketch_in_space)
        return curves.normalize([(sketch, "")])
    if "edge" in spec:
        tip = builder._tip()
        names = selectors.select(tip.Shape, spec["edge"], "edges")
        if not names:
            raise BuildError("%s: the edge selector picks nothing" % where)
        return [(tip, n) for n in names]
    sketch = _sketch(builder, spec["sketch"], where)
    found = []
    for at in spec["at"] if isinstance(spec["at"][0], list) else [spec["at"]]:
        point = sketch.getGlobalPlacement().multVec(App.Vector(at[0], at[1], *(at[2:] or [0])))
        probe = Part.Vertex(point)
        hit = None
        owner = sketch
        if len(at) == 3:  # one of the sketch's 3D curves (sketch_in_space)
            owner = sketch3d.curves_of(sketch)
            if owner is None:
                raise BuildError("%s: %s has no 3D curves" % (where, spec["sketch"]))
        for i in range(1, len(owner.Shape.Edges) + 1):
            if curves.edge_of(owner, "Edge%d" % i).distToShape(probe)[0] < 1e-6:
                hit = "Edge%d" % i
                break
        if hit is None:
            raise BuildError("%s: no curve of %s through %s" % (where, spec["sketch"], at))
        names = [hit]
        if spec.get("chain", True):
            names = curves.path_chain(owner, hit) if corners else curves.chain(owner, hit)
        found += [(owner, n) for n in names]
    return curves.normalize(found)


def profiles_of(builder, step, where):
    from fission180 import extrude

    if "face" in step:
        tip = builder._tip()
        names = selectors.select(tip.Shape, step["face"], "faces")
        if len(names) != 1:
            raise BuildError("%s: 'face' must select one face" % where)
        return [(tip, names[0])]
    sketch = _sketch(builder, step["profile"], where)
    if "regions" in step:
        return [builder._region(step, [sketch], point) for point in step["regions"]]
    areas = extrude.regions(sketch)
    if len(areas) == 1:
        return [(sketch, areas[0][0])]
    return [(sketch, "")]


def _settle(builder, step, feature, owner_body):
    builder.objects[step["id"]] = feature
    builder.ops[step["id"]] = step["op"]
    body = owner_body(feature)
    if body is not None and body is not builder.body:
        # Fusion: a new body becomes the one you work on; a body of another component the
        # step cut or joined does not (rules 4: step_rules.works_in)
        builder.body = step_rules.works_in(builder.body, body, feature, step)
    builder._recompute(step, feature)
    return feature


def op_sf_sweep(self, step):
    from fission180 import curves, sweep

    where = "sf_sweep %r" % step["id"]
    profiles = profiles_of(self, step, where)
    corners = step_rules.chains_corners(step)
    path = curves_of(self, step["path"], where, corners)
    rail = curves_of(self, step["rail"], where, corners) if "rail" in step else []
    if "surface" in step:  # Path + Guide Surface: faces of the part
        tip = self._tip()
        names = selectors.select(tip.Shape, step["surface"]["faces"], "faces")
        rail = [(tip, n) for n in names]
    options = {k: step[k] for k in SWEEP_KEYS if k in step}
    options.setdefault("rail_extent", step_rules.rail_extent(step))
    if "bodies" in step:  # Objects To Cut: "auto" or step ids (as for Extrude)
        options["bodies"] = self._extrude_bodies(step)
    if "expressions" in step:  # {field: formula}: a parameter typed in that field
        options["expressions"] = dict(step["expressions"])
        filled = sweep.options_with_defaults(dict(options, operation="join"))
        worked_out = sweep.evaluate_formulas(self.doc, filled)
        for key in options["expressions"]:
            options[key] = worked_out[key]  # the values the formulas give now
    if options.get("operation", "auto") == "auto" and step_rules.auto_into(step):
        # (rules 2: every shown body counts, as in the dialog; step_rules.py)
        try:
            tool = sweep.tool_shape(profiles, path, rail, dict(options, operation="join"))
        except (sweep.SweepError, curves.CurveError) as exc:
            raise BuildError("%s: %s" % (where, exc))
        step_rules.choose_bodies(self.doc, tool, options, self.notes, self.body, step)
    elif options.get("operation", "auto") == "auto":
        tip = self.body.Tip
        base = None
        if tip is not None and not tip.Shape.isNull():
            base = curves.to_global(tip.Shape, tip)
        options["operation"] = sweep.auto_operation(base, profiles, path, rail, options)
    try:
        feature = sweep.make(profiles, path, options, rail, step["id"])
    except (sweep.SweepError, curves.CurveError) as exc:
        raise BuildError("%s: %s" % (where, exc))
    step_rules.keep_whole(step, feature)  # (rules 5: its areas, once more is drawn)
    return _settle(self, step, feature, sweep.owner_body)


def _edit(builder, step, op, module, error_types):
    target = builder.objects.get(step["target"])
    if target is None or builder.ops.get(step["target"]) != op:
        raise BuildError("%s_edit: %r is not a %s step" % (op, step["target"], op))
    try:
        feature = module.update(target, options=dict(step["set"]))
    except error_types as exc:
        raise BuildError("%s_edit %r: %s" % (op, step["target"], exc))
    builder.objects[step["target"]] = feature
    body = module.owner_body(feature)
    if body is not None:
        builder.body = body
    builder.doc.recompute()
    broken = [o.Label for o in builder.body.Group if "Invalid" in list(getattr(o, "State", []))]
    if broken:
        raise BuildError(
            "after editing %r these features broke: %s" % (step["target"], ", ".join(broken))
        )
    return feature


def op_sf_sweep_edit(self, step):
    from fission180 import curves, sweep

    return _edit(self, step, "sf_sweep", sweep, (sweep.SweepError, curves.CurveError))


def _loft_profile(builder, spec, where):
    """One loft profile: {"profile": sketch} (its one area, else the whole sketch),
    {"profile": sketch, "region": [x, y]}, {"face": selector}, {"point": {"sketch", "at"}}."""
    if "point" in spec:
        sketch = _sketch(builder, spec["point"]["sketch"], where)
        x, y = spec["point"]["at"]
        where_pt = sketch.getGlobalPlacement().multVec(App.Vector(x, y, 0))
        for i, vertex in enumerate(sketch.Shape.Vertexes, start=1):
            if (vertex.Point - where_pt).Length < 1e-6:
                return (sketch, "Vertex%d" % i)
        raise BuildError("%s: no point of %s at %s" % (where, spec["point"]["sketch"], [x, y]))
    if "region" in spec:
        sketch = _sketch(builder, spec["profile"], where)
        return builder._region({"id": where}, [sketch], spec["region"])
    return profiles_of(builder, spec, where)[0]


LOFT_KEYS = ("guide", "closed", "merge", "smooth_close", "operation") + (
    "start_condition",
    "start_weight",
    "start_angle",
    "end_condition",
    "end_weight",
    "end_angle",
)  # Fusion's end conditions of the first / last profile (fission180/loft_ends.py)


def _start_points(profiles, spots, where):
    """start_points: per profile [x, y] in its sketch (a face: [x, y, z] in the design), or
    null; the nearest place of its outline starts it."""
    from fission180 import loft

    if not spots:
        return None
    if len(spots) != len(profiles):
        raise BuildError(
            "%s: start_points needs one place (or null) per profile: %d for %d profiles"
            % (where, len(spots), len(profiles))
        )
    found = []
    for profile, spot in zip(profiles, spots):
        if spot is None:
            found.append(None)
            continue
        point = App.Vector(*[float(c) for c in spot])
        if len(spot) == 2:
            if not loft.is_sketch(profile[0]):
                raise BuildError("%s: a face's start point is [x, y, z] in the design" % where)
            point = profile[0].getGlobalPlacement().multVec(point)
        found.append(loft.start_at_point(profile, point))
    return found


def op_sf_loft(self, step):
    from fission180 import curves, loft

    where = "sf_loft %r" % step["id"]
    profiles = [_loft_profile(self, spec, where) for spec in step["profiles"]]
    rails = []
    for spec in step.get("rails", []):
        rails += curves_of(self, spec, where)
    line = curves_of(self, step["centerline"], where) if "centerline" in step else []
    options = {k: step[k] for k in LOFT_KEYS if k in step}
    if "bodies" in step:  # Objects To Cut: "auto" or step ids (as for Extrude)
        options["bodies"] = self._extrude_bodies(step)
    if "centerline" in step:
        options.setdefault("guide", "centerline")
    options.setdefault("smooth_close", step_rules.closes_smoothly(step))
    if step.get("start_points"):
        try:
            options["start_points"] = _start_points(profiles, step["start_points"], where)
        except loft.LoftError as exc:
            raise BuildError("%s: %s" % (where, exc))
    if options.get("operation", "auto") == "auto" and step_rules.auto_into(step):
        # (rules 2: every shown body counts, as in the dialog; step_rules.py)
        try:
            tool = loft.tool_shape(profiles, rails, line, dict(options, operation="join"))
        except (loft.LoftError, curves.CurveError) as exc:
            raise BuildError("%s: %s" % (where, exc))
        step_rules.choose_bodies(self.doc, tool, options, self.notes, self.body, step)
    elif options.get("operation", "auto") == "auto":
        tip = self.body.Tip
        base = None
        if tip is not None and not tip.Shape.isNull():
            base = curves.to_global(tip.Shape, tip)
        options["operation"] = loft.auto_operation(base, profiles, rails, line, options)
    try:
        feature = loft.make(profiles, options, rails, line, step["id"])
    except (loft.LoftError, curves.CurveError) as exc:
        raise BuildError("%s: %s" % (where, exc))
    step_rules.keep_whole(step, feature)  # (rules 5: its areas, once more is drawn)
    return _settle(self, step, feature, loft.owner_body)


def op_sf_loft_edit(self, step):
    from fission180 import curves, loft

    if step["set"].get("start_points"):
        target = self.objects.get(step["target"])
        if target is not None:
            where = "sf_loft_edit %r" % step["target"]
            spots = _start_points(loft.read(target)[0], step["set"]["start_points"], where)
            step = dict(step, set=dict(step["set"], start_points=spots))
    return _edit(self, step, "sf_loft", loft, (loft.LoftError, curves.CurveError))


RIB_KEYS = (
    "kind",
    "thickness",
    "thickness_side",
    "flip_side",
    "depth_type",
    "depth",
    "flip",
    "extend",
    "draft_angle",
    "flip_pull",
    "thickness_at",
    "fillet",
)


def _rib_pull(builder, pull, where):
    """The pull direction reference: an origin plane name, or {"face": selector} on the part."""
    if pull is None:
        return None
    if isinstance(pull, str):
        return (builder._origin(_PLANE_ROLE[pull]), "")
    base = builder._tip()
    names = selectors.select(base.Shape, pull["face"], "faces")
    if len(names) != 1:
        raise BuildError("%s: the pull selector must pick one face" % where)
    return (base, names[0])


def op_sf_rib(self, step):
    from fission180 import curves, rib

    where = "sf_rib %r" % step["id"]
    refs = curves_of(self, step["curves"], where)
    options = {k: step[k] for k in RIB_KEYS if k in step}
    if step_rules.front(step) and refs:
        # (rules 6: One Side on a Front plane sketch goes +Y, as the Rib dialog marks it)
        from fission180 import extrude

        extrude.adopt_fusion_side(refs[0][0])
    if "pull" in step:
        options["pull"] = _rib_pull(self, step["pull"], where)
    try:
        feature = rib.make(refs, options, step["id"])
    except (rib.RibError, curves.CurveError) as exc:
        raise BuildError("%s: %s" % (where, exc))
    return _settle(self, step, feature, rib.owner_body)


def op_sf_rib_edit(self, step):
    from fission180 import curves, rib

    return _edit(self, step, "sf_rib", rib, (rib.RibError, curves.CurveError))


Builder.op_sf_curves = op_sf_curves
Builder.op_sf_sweep = op_sf_sweep
Builder.op_sf_sweep_edit = op_sf_sweep_edit
Builder.op_sf_loft = op_sf_loft
Builder.op_sf_loft_edit = op_sf_loft_edit
Builder.op_sf_rib = op_sf_rib
Builder.op_sf_rib_edit = op_sf_rib_edit
