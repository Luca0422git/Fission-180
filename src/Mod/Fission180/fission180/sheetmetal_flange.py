# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Flange as a Fission 180 step (document side, no Qt): the dialog
(sheetmetal_flange_ui.py), the golden-model builder (ai/ops/sheetmetal_ops.py) and the AI
tools all call make() / update().

A flange is one ``PartDesign::FeaturePython`` (FlangeFeature, timeline type
"Fission180::Flange") in a sheet metal body's history (sheetmetal.py: a body with a rule):

- Base flange: closed sketch profiles -> a plate of the rule's thickness. New Body (default),
  New Component (a Sheet Metal component with that rule active) or Join (a plate added to a
  sheet metal body, in that body's rule).
- Contour flange: an open chain of sketch lines and arcs -> a bent strip, every sharp corner
  bent with the rule's radius.
- Edge flange: edges of a sheet metal body -> a bend and a wall on each, with the Height
  Datum, Bend Position, Angle, Flip, width types, bend reliefs, mitred corners and the rule
  overrides of Fusion's dialog (geometry in sheetmetal_form.py).

Every computation reads the body's rule (sheetmetal.rule_for_body) when the step runs, so
editing the rule recomputes every flange that follows it.
"""

import FreeCAD as App

from . import bodies, curves, log, preview, sheetmetal, stood, warn
from . import sheetmetal_since
from . import sheetmetal_core as core
from . import sheetmetal_form as form
from .sheetmetal_form import FormError
from .i18n import tr

TYPE = "PartDesign::FeaturePython"
FISSION180_TYPE = "Flange"
META = "Fission180Flange"
KINDS = ("base", "contour", "edge")
OPERATIONS = ("new_body", "new_component", "join")
# A base or contour flange made from a sketch on the Front plane goes to +Y, as an extrude of that
# sketch does (extrude.FRONT tells why). A flange made before 2026-12-22, or by an older step list,
# has no note and keeps to FreeCAD's side, -Y.
FRONT = "Fission180FrontSide"

# option value <-> the enumeration text the property shows (Fusion's words)
LABELS = {
    "kind": {"base": "Base", "contour": "Contour", "edge": "Edge"},
    "orientation": {"side1": tr("Side 1"), "side2": tr("Side 2"), "centered": tr("Centered")},
    "direction": {"one_side": tr("One Side"), "symmetric": tr("Symmetric"), "two_sides": tr("Two Sides")},
    "extent": {"distance": tr("Distance"), "to_object": tr("To Object")},
    "datum": {"inner": tr("Inner Faces"), "outer": tr("Outer Faces"), "tangent": tr("Tangent To Bend")},
    "position": {
        "inside": tr("Inside"),
        "outside": tr("Outside"),
        "adjacent": tr("Adjacent"),
        "tangent": tr("Tangent"),
    },
    "width_type": {
        "full": tr("Full Edge"),
        "symmetric": tr("Symmetric"),
        "two_sides": tr("Two Sides"),
        "two_offsets": tr("Two Offsets"),
    },
    "relief_shape": {
        "straight": tr("Straight", about="shape of a cut-out at a bend"),
        "tear": tr("Tear", about="relief shape: no cut, the sheet tears"),
        "round": tr("Round", about="shape of a cut-out at a bend"),
    },
    "corner_shape": {
        "round": tr("Round", about="shape of a cut-out at a bend"),
        "square": tr("Square", about="shape of a cut-out at a bend"),
        "tear": tr("Tear", about="relief shape: no cut, the sheet tears"),
        "trim_to_bend": tr("Trim To Bend"),
        "linear_weld": tr("Linear Weld"),
        "arc_weld": tr("Arc Weld"),
        "laser_weld": tr("Laser Weld"),
    },
    "corner_placement": {"intersection": tr("Intersection"), "tangent": tr("Tangent")},
    "corner3_shape": {
        "no_replacement": tr("No Replacement"),
        "intersection": tr("Intersection"),
        "full_round": tr("Full Round"),
        "round_with_radius": tr("Round With Radius"),
    },
}
# option -> (property, property type, group, tooltip)
ENUMS = {
    "kind": ("FlangeType", "Flange"),
    "orientation": ("Orientation", "Flange"),
    "direction": ("Direction", "Flange"),
    "extent": ("HeightExtent", "Flange"),
    "datum": ("HeightDatum", "Flange"),
    "position": ("BendPosition", "Flange"),
    "width_type": ("WidthType", "Flange"),
    "relief_shape": ("ReliefShape", "Overrides"),
    "corner_shape": ("CornerReliefShape", "Overrides"),
    "corner_placement": ("CornerReliefPlacement", "Overrides"),
    "corner3_shape": ("Corner3ReliefShape", "Overrides"),
}
LENGTHS = {
    "height": ("Height", "Flange", 10.0),
    "distance": ("Distance", "Flange", 10.0),
    "distance2": ("Distance2", "Flange", 10.0),
    "width": ("Width", "Flange", 10.0),
    "distance1": ("Width1", "Flange", 5.0),
    "width2": ("Width2", "Flange", 5.0),
    "target_offset": ("TargetOffset", "Flange", 0.0),
    "bend_radius": ("BendRadius", "Overrides", 1.0),
    "relief_width": ("ReliefWidth", "Overrides", 1.0),
    "relief_depth": ("ReliefDepth", "Overrides", 0.5),
    "relief_remnant": ("ReliefRemnant", "Overrides", 2.0),
    "corner_size": ("CornerReliefSize", "Overrides", 4.0),
    "corner3_radius": ("Corner3ReliefRadius", "Overrides", 4.0),
}
BOOLS = {
    "flip": ("Flip", "Flange"),
    "override_bend_radius": ("OverrideBendRadius", "Overrides"),
    "override_bend_relief": ("OverrideBendRelief", "Overrides"),
    "override_corner_relief": ("OverrideCornerRelief", "Overrides"),
    "override_corner3_relief": ("OverrideCorner3Relief", "Overrides"),
}

DEFAULTS = {
    "kind": "base",
    "orientation": "side1",
    "direction": "one_side",
    "distance": 10.0,
    "distance2": 10.0,
    "flip": False,
    "extent": "distance",
    "height": 10.0,
    "datum": "inner",
    "position": "inside",
    "angle": 90.0,
    "width_type": "full",
    "width": 10.0,
    "distance1": 5.0,
    "width2": 5.0,
    "target_offset": 0.0,
    "override_bend_radius": False,
    "bend_radius": 1.0,
    "override_bend_relief": False,
    "relief_shape": "round",
    "relief_width": 1.0,
    "relief_depth": 0.5,
    "relief_remnant": 2.0,
    "override_corner_relief": False,
    "corner_shape": "round",
    "corner_placement": "intersection",
    "corner_size": 4.0,
    "override_corner3_relief": False,
    "corner3_shape": "round_with_radius",
    "corner3_radius": 4.0,
}


def defaults(kind="base", rule=None):
    """The dialog's starting options; override values start at the rule's (lengths in mm)."""
    out = dict(DEFAULTS, kind=kind)
    if rule is not None:
        out["bend_radius"] = rule["bend_radius"]
        out["relief_shape"] = rule["bend_relief_shape"]
        out["relief_width"] = rule["bend_relief_width"]
        out["relief_depth"] = rule["bend_relief_depth"]
        out["relief_remnant"] = rule["bend_relief_remnant"]
        out["corner_shape"] = rule["corner_relief_2bend_shape"]
        out["corner_placement"] = rule["corner_relief_2bend_placement"]
        out["corner_size"] = rule["corner_relief_2bend_size"]
        out["corner3_shape"] = rule["corner_relief_3bend_shape"]
        out["corner3_radius"] = rule["corner_relief_3bend_radius"]
    return out


def check_options(options):
    """Raise FormError for a choice that is not one of Fusion's."""
    for key, labels in LABELS.items():
        if key in options and options[key] not in labels:
            raise FormError("%s must be one of %s" % (key, ", ".join(labels)))  # no-tr


def is_flange(obj):
    return obj is not None and bodies.kind(obj) == FISSION180_TYPE and obj.TypeId == TYPE


class FlangeFeature:
    """Fission 180's Flange step. Saved documents store "fission180.sheetmetal_flange.
    FlangeFeature": never rename the module or the class."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)
        sheetmetal_since.made(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(prop_type, name, group, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(prop_type, name, group, doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLinkSubListGlobal", "Profiles", "Flange", "Sketch profiles or curves")
        add("App::PropertyLinkSubList", "Edges", "Flange", "Edges of the sheet metal body")
        add(
            "App::PropertyLinkSubListGlobal",
            "SourceEdges",
            "Flange",
            "New Body: the edge of the other sheet metal body the flange starts from",
        )
        add("App::PropertyLinkSubGlobal", "Target", "Flange", "To Object: face or plane")
        add("App::PropertyLinkSubGlobal", "OffsetRef1", "Flange", "Two Offsets: first reference")
        add("App::PropertyLinkSubGlobal", "OffsetRef2", "Flange", "Two Offsets: second reference")
        if add("App::PropertyLinkGlobal", "Fission180Rules", "Base", "The design's rules"):
            obj.setEditorMode("Fission180Rules", 2)
        for key, (prop, group) in ENUMS.items():
            if add("App::PropertyEnumeration", prop, group, key):
                setattr(obj, prop, list(LABELS[key].values()))
                setattr(obj, prop, LABELS[key][DEFAULTS[key]])
        for key, (prop, group, value) in LENGTHS.items():
            if add("App::PropertyLength", prop, group, key):
                setattr(obj, prop, value)
        if add("App::PropertyAngle", "Angle", "Flange", "Bend angle"):
            obj.Angle = 90.0
        for key, (prop, group) in BOOLS.items():
            add("App::PropertyBool", prop, group, key)
        if add("App::PropertyBool", "Refine", "Base", "Merge coplanar faces, like Fusion"):
            obj.Refine = True
        # no-tr: end
        bodies.mark(obj, FISSION180_TYPE)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        sheetmetal_since.opened(obj)

    @stood.step
    def execute(self, obj):
        show_rule_values(obj)
        try:
            shape = compute(obj)
        except Exception:
            bodies.pass_through(obj)
            raise
        obj.Shape = shape

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _value(obj, key):
    prop = LENGTHS[key][0]
    return float(getattr(obj, prop).Value)


RULE_VALUES = {  # check box -> the values it unlocks: the rule's while it is off
    "override_bend_radius": ("bend_radius",),
    "override_bend_relief": ("relief_shape", "relief_width", "relief_depth", "relief_remnant"),
    "override_corner_relief": ("corner_shape", "corner_placement", "corner_size"),
    "override_corner3_relief": ("corner3_shape", "corner3_radius"),
}


def show_rule_values(obj):
    """An override that is off holds the rule's value, the one the flange is bent with (the
    step went on saying "Bend Radius 1 mm" for a 1.5 mm bend, whatever the rule)."""
    try:
        body = owner_body(obj)
        if body is None:
            return
        rule = defaults(rule=sheetmetal.rule_for_body(body))
        formulas = {path.lstrip(".") for path, _text in obj.ExpressionEngine}
        now = options_of(obj)
        for flag, keys in RULE_VALUES.items():
            if now[flag]:
                continue
            for key in keys:
                table = LENGTHS if key in LENGTHS else ENUMS
                prop = table[key][0]
                same = (
                    abs(now[key] - rule[key]) < 1e-9 if key in LENGTHS else now[key] == rule[key]
                )
                if prop not in formulas and not same:
                    setattr(obj, prop, rule[key] if key in LENGTHS else LABELS[key][rule[key]])
    except Exception as exc:
        warn("flange %s: the rule's values were not shown (%s)" % (obj.Name, exc))


def options_of(obj):
    """The options dict of a flange step (the same keys the dialog and golden steps use)."""
    out = {}
    for key, (prop, _group) in ENUMS.items():
        text = getattr(obj, prop, None)
        reverse = {v: k for k, v in LABELS[key].items()}
        out[key] = reverse.get(text, DEFAULTS[key])
    for key in LENGTHS:
        out[key] = _value(obj, key)
    out["angle"] = float(obj.Angle.Value)
    for key, (prop, _group) in BOOLS.items():
        out[key] = bool(getattr(obj, prop, False))
    return out


# what each kind of flange uses (the rest is hidden in the property view and in Change
# Parameters, which skips hidden properties)
USES = {
    "base": {"Orientation"},
    "contour": {"Orientation", "Distance", "Distance2", "Direction", "Flip", "BendRadius"},
    "edge": {
        "Height",
        "HeightExtent",
        "HeightDatum",
        "BendPosition",
        "Angle",
        "Flip",
        "WidthType",
        "Width",
        "Width1",
        "Width2",
        "TargetOffset",
        "BendRadius",
        "ReliefShape",
        "ReliefWidth",
        "ReliefDepth",
        "ReliefRemnant",
        "CornerReliefShape",
        "CornerReliefPlacement",
        "CornerReliefSize",
        "Corner3ReliefShape",
        "Corner3ReliefRadius",
    },
}


def _editor_modes(obj, kind):
    props = [p for p, _g in ENUMS.values() if p != "FlangeType"]
    props += [p for p, _g, _d in LENGTHS.values()] + ["Angle", "Flip"]
    for prop in props:
        try:
            obj.setEditorMode(prop, 0 if prop in USES.get(kind, ()) else 2)
        except Exception:
            pass


def apply_options(obj, options):
    """Write options into the step's properties (only what changed)."""
    check_options(options)
    if "kind" in options:
        _editor_modes(obj, options["kind"])
    for key, (prop, _group) in ENUMS.items():
        if key in options:
            text = LABELS[key][options[key]]
            if getattr(obj, prop) != text:
                setattr(obj, prop, text)
    for key, (prop, _group, _default) in LENGTHS.items():
        if key in options and options[key] is not None:
            value = float(options[key])
            if abs(getattr(obj, prop).Value - value) > 1e-12:
                setattr(obj, prop, value)
    if "angle" in options and abs(obj.Angle.Value - float(options["angle"])) > 1e-12:
        obj.Angle = float(options["angle"])
    for key, (prop, _group) in BOOLS.items():
        if key in options and bool(getattr(obj, prop)) != bool(options[key]):
            setattr(obj, prop, bool(options[key]))


def form_options(options):
    """The edge flange options sheetmetal_form wants (overrides None when not ticked)."""
    out = {
        "height": options["height"],
        "extent": options["extent"],
        "datum": options["datum"],
        "position": options["position"],
        "angle": options["angle"],
        "flip": options["flip"],
        "width_type": options["width_type"],
        "width": options["width"],
        "distance1": options["distance1"],
        "distance2": options["width2"],
        "target_offset": options["target_offset"],
    }
    if options.get("override_bend_radius"):
        out["bend_radius"] = options["bend_radius"]
    if options.get("override_bend_relief"):
        out["relief_shape"] = options["relief_shape"]
        out["relief_width"] = options["relief_width"]
        out["relief_depth"] = options["relief_depth"]
        out["relief_remnant"] = options["relief_remnant"]
    return out


def owner_body(obj):
    return curves.owner_body(obj)


def _sketch_plane(sketch):
    place = stood.place_of(sketch)
    rot = place.Rotation
    return form.Plane2D(
        place.Base, rot.multVec(App.Vector(1, 0, 0)), rot.multVec(App.Vector(0, 1, 0))
    )


def front_side(step, sketch):
    """-1.0 when the flange goes against its sketch's own normal (FRONT), else 1.0."""
    from . import extrude

    if getattr(step, FRONT, False) and extrude.on_front_plane(sketch):
        return -1.0
    return 1.0


def _follow_front(step, kind, refs):
    """A flange being made goes where a new extrude of its sketch would go."""
    from . import extrude

    back = False
    if kind != "edge" and refs:
        back = extrude.new_extrude_side(refs[0][0]) < 0
        extrude.adopt_fusion_side(refs[0][0], lead=step)
    if back == bool(getattr(step, FRONT, False)):
        return
    if FRONT not in step.PropertiesList:
        text = "Its sketch is on the Front plane, and it goes away from the front, as in Fusion"  # no-tr
        step.addProperty("App::PropertyBool", FRONT, "Flange", text, 4)
    setattr(step, FRONT, back)


def _profile_faces(refs):
    from . import extrude

    faces, normal = [], None
    for sketch, sub in refs:
        found = dict(extrude.regions(sketch))
        if sub not in found:
            raise FormError(tr("A profile of {sketch} is gone: pick the profile again.", sketch=sketch.Label))
        faces.append(found[sub])
        if normal is None:
            normal = _sketch_plane(sketch).n
    return faces, normal


def _links(value):
    found = []
    for linked, subs in value or []:
        if linked is None:
            continue
        for sub in subs or [""]:
            found.append((linked, sub))
    return found


def _target_plane(obj):
    """(point, normal) in design coordinates of the To Object pick, or None."""
    return _plane_of(obj.Target)


def _plane_of(target):
    """(point, normal) in design coordinates of a face / plane link value, or None."""
    if not target:
        return None
    linked, subs = target[0], list(target[1]) if len(target) > 1 else []
    sub = subs[0] if subs else ""
    if sub:
        face = linked.Shape.getElement(sub)
        face = curves.to_global(face, linked)
        face = bodies.baked(face)
        if face.ShapeType != "Face":
            raise FormError(tr("Pick a flat face or a plane."))
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        return face.valueAt(u, v), face.normalAt(u, v)
    place = stood.place_of(linked)
    return place.Base, place.Rotation.multVec(App.Vector(0, 0, 1))


def _corner_reliefs(obj, body, result, base, names, rule, opts, options):
    """The edge flange with its mitred corners' 2-bend relief cut into the folded part: the
    flange's Corner Relief override, else the rule's. Round / Square: the hole on the flat at
    its Relief Placement, mapped onto the plate, both bends and both walls
    (sheetmetal_relief). Linear / Laser Weld: the closed corner's seam made straight
    (sheetmetal_weld; Arc Weld is the mitred corner as it is). Tear and Trim To Bend leave the
    corner as the flange makes it. Every corner gets its relief, also one a later Corner
    Closure closes: the closure puts it back first (sheetmetal_corner), so the part is built
    the same way at every recompute and the faces keep their names (a flange that skipped
    the relief once a closure existed broke a sketch on the closed wall after a rule edit).
    Raises FormError with the reason."""
    from . import sheetmetal_relief as relief
    from . import sheetmetal_weld as weld
    from . import sheetmetal_weld_core as weld_core

    override = options["override_corner_relief"]
    shape = options["corner_shape"] if override else rule["corner_relief_2bend_shape"]
    if shape not in weld_core.CUT_WELDS and shape not in relief.SHAPES:
        return result
    corners = form.mitred_corners(base, names, rule, opts)
    if not corners:
        return result
    eff = form.effective_rule(rule, opts)
    T = rule["thickness"]
    # an L-shaped plate's inside corner: its two flanges cross, no flat sheet makes it (the
    # flat pattern refuses it) and Fusion's relief there is not documented: left as it is
    corners = [c for c in corners if c.get("convex", True)]
    if not corners:
        return result
    if shape in weld_core.CUT_WELDS:
        todo = [
            {"point": c["point"], "normal": c["up"], "shape": shape, "gap": eff["miter_gap"]}
            for c in corners
        ]
        try:
            return weld.weld_corners(result, todo, T, rule["k_factor"])
        except weld.WeldError as exc:
            raise FormError(
                tr("{shape} corner relief: {error}. Try Arc Weld, or another corner relief.", shape=weld_core.LABELS[shape], error=str(exc))
            )
    size = float(options["corner_size"] if override else rule["corner_relief_2bend_size"])
    placement = (
        options["corner_placement"] if override else rule["corner_relief_2bend_placement"]
    )
    tips = rule.get("corner_tips", True)
    todo = [
        {
            "point": c["point"],
            "normal": c["up"],
            "shape": shape,
            "size": size,
            "placement": placement,
            "tips": tips,
        }
        for c in corners
    ]
    try:
        return relief.cut_corners(result, todo, T, rule["k_factor"])
    except relief.ReliefError as exc:
        raise FormError(
            tr("{shape} corner relief: {error}. Try a smaller size, another placement or another corner "
            "relief.", shape=LABELS["corner_shape"].get(shape, shape), error=str(exc))
        )


def relief_material(step, point, reach, line=None):
    """The material this edge flange's corner relief took within reach of point (or of the
    line through point along `line`), body coordinates, or None: what a later Corner Closure
    at that corner puts back before closing it (in Fusion a Corner Closure decides its
    corner's relief)."""
    import Part

    if options_of(step)["kind"] != "edge" or step.Shape.isNull():
        return None
    try:
        whole = compute(step, corner_reliefs=False)
    except Exception as exc:
        warn("flange %s without its corner reliefs: %s" % (step.Label, exc))
        return None
    taken = whole.cut(step.Shape)
    if taken.isNull() or taken.Volume < 1e-9:
        return None
    if line is None:
        zone = Part.makeSphere(reach, point)
    else:
        length = 2.0 * (step.Shape.BoundBox.DiagonalLength + reach)
        zone = Part.makeCylinder(reach, length, point - line * (length / 2.0), line)
    near = taken.common(zone)
    return near if near.Volume > 1e-9 else None


def compute(obj, corner_reliefs=True):
    """The step's solid in its body's own coordinates (corner_reliefs=False: an edge flange's
    mitred corners without their 2-bend relief, what a Corner Closure at such a corner starts
    from)."""
    body = owner_body(obj)
    if body is None:
        raise FormError(tr("A flange must be in a body."))
    rule = sheetmetal_since.rule_for(obj, sheetmetal.rule_for_body(body))
    options = options_of(obj)
    base_feature = obj.BaseFeature
    base = None
    if base_feature is not None and not base_feature.Shape.isNull() and base_feature.Shape.Solids:
        base = bodies.baked(curves.to_global(base_feature.Shape, base_feature))
    kind = options["kind"]
    source = source_feature(obj)
    if kind == "edge" and source is not None:
        # New Body: the flange starts from another body's edge and is a body of its own;
        # that body is left as it is (what the flange adds, nothing it would take away)
        if source.Shape.isNull() or not source.Shape.Solids:
            raise FormError(tr("The body the flange starts from has no solid any more."))
        base = bodies.baked(curves.to_global(source.Shape, source))
    if kind == "edge":
        names = [sub for _o, sub in _links(obj.SourceEdges if source is not None else obj.Edges)]
        if source is not None and len(names) != 1:
            raise FormError(tr("New Body takes one edge: pick a single edge, or use Join for several."))
        if base is None:
            raise FormError(tr("An edge flange needs a sheet metal body: make a base flange first."))
        opts = form_options(options)
        if options["extent"] == "to_object":
            opts["target"] = _target_plane(obj)
        if options["width_type"] == "two_offsets":
            planes = [_plane_of(obj.OffsetRef1), _plane_of(obj.OffsetRef2)]
            if any(planes) and not all(planes):
                raise FormError(tr("Two Offsets: pick the second face or plane."))
            if all(planes):
                opts["offset_planes"] = planes
        result = form.edge_flange(base, names, rule, opts)
        if corner_reliefs and source is None:
            result = _corner_reliefs(obj, body, result, base, names, rule, opts, options)
        if source is not None:
            piece = form._clean(result.cut(base))
            solids = [x for x in piece.Solids if x.Volume > 1e-6]
            if len(solids) != 1:
                raise FormError(tr("The flange cannot be made a body of its own here: use Join."))
            return bodies.to_local(solids[0], body)
    else:
        refs = _links(obj.Profiles)
        if not refs:
            raise FormError(tr("Pick a sketch profile for the flange."))
        if kind == "base":
            faces, normal = _profile_faces(refs)
            normal = normal * front_side(obj, refs[0][0])
            result = form.base_flange(faces, normal, rule["thickness"], options["orientation"])
        else:
            edges = curves.refs_edges(refs)
            plane = _sketch_plane(refs[0][0])
            radius = rule["bend_radius"]
            if options["override_bend_radius"]:
                radius = options["bend_radius"]
            attached = (
                form.contour_attachment(base, edges, plane, rule["thickness"])
                if base is not None
                else None
            )
            if attached is not None:
                # drawn from the end of a sheet edge: it runs along that edge, bent out of
                # the sheet, and joins it (the Distance options do not apply)
                eff = form.effective_rule(rule, form_options(options))
                result = form.contour_on_edge(
                    base,
                    edges,
                    plane,
                    rule["thickness"],
                    radius,
                    attached[0],
                    attached[1],
                    width=(
                        options["width_type"],
                        options["width"],
                        options["distance1"],
                        options["distance2"],
                    ),
                    relief=eff,
                )
                return bodies.to_local(result, body)
            result = form.contour_flange(
                edges,
                plane,
                rule["thickness"],
                radius,
                options["distance"],
                options["orientation"],
                options["direction"],
                options["distance2"],
                options["flip"] != (front_side(obj, refs[0][0]) < 0),
            )
        if base is not None:
            # Join: the new sheet goes beside the body's sheet, never on top of it (a doubled
            # thickness is no sheet metal), and it must touch it
            stacked = base.common(result).Volume > 1e-3
            if kind == "base" and not stacked:
                # lying on the sheet's top or bottom face: half a thickness up or down it
                # would sink into the sheet (beside it, it slides along the sheet's edge)
                for sign in (1.0, -1.0):
                    moved = result.copy()
                    moved.translate(normal * (sign * rule["thickness"] / 2.0))
                    if base.common(moved).Volume > 1e-3:
                        stacked = True
                        break
            if stacked:
                raise FormError(
                    tr("The new sheet lies on the body's sheet (that would double its thickness): "
                    "draw the profile beside it, against one of its edges.")
                )
            # standing on the sheet or across its edge: a sharp corner between two sheets,
            # which no flat pattern can unfold (a corner needs a bend) (QA)
            if kind == "base" and not _in_sheet_plane(base, result, normal):
                raise FormError(
                    tr("The new sheet does not lie in the plane of the body's sheet: a corner "
                    "between two sheets needs a bend. Draw the profile in the sheet's plane, "
                    "against one of its edges, or use an edge or contour flange.")
                )
            if kind == "contour" and not any(
                _in_sheet_plane(base, result, d) for d in _wall_normals(result, plane.n)
            ):
                raise FormError(
                    tr("The contour flange does not carry on a sheet of the body in its own "
                    "plane: a corner between two sheets needs a bend. Draw the line from the "
                    "end of a sheet edge (or in the sheet's plane against its edge), or make it "
                    "a New Body.")
                )
            joined = form._clean(base.fuse(result))
            if len(joined.Solids) > len(base.Solids):
                raise FormError(
                    tr("The new sheet does not touch the sheet metal body: draw it against an "
                    "edge of the body, or make it a New Body.")
                )
            result = joined
    if result.isNull() or not result.Solids:
        raise FormError(tr("The flange made no solid."))
    if base is None and len(result.Solids) > 1:
        # a body holds one solid (Fission 180's Extrude says the same; the flat pattern
        # unfolds one sheet): separate plates are refused, not kept as one body (QA)
        raise FormError(
            tr("These profiles make separate plates, and a body holds one solid: pick profiles "
            "that touch each other, or make the plates one at a time.")
        )
    return bodies.to_local(result, body)


def _in_sheet_plane(base, plate, normal):
    """True when the plate (a base flange for Join) carries a sheet of the body on in its
    own plane: both of the plate's faces square to `normal` (its top and bottom) lie in the
    plane of a face of the body that faces the same way, and touch it (a plate standing on
    the sheet flush with its edge has only one)."""
    n = App.Vector(normal)
    if n.Length < 1e-12:
        return True
    n.normalize()

    def flat(shape):
        out = []
        for face in shape.Faces:
            if face.Surface.__class__.__name__ != "Plane":
                continue
            u0, u1, v0, v1 = face.ParameterRange
            normal_here = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
            if abs(abs(normal_here.dot(n)) - 1.0) < 1e-6:
                out.append((face, normal_here))
        return out

    body_faces = flat(base)
    sides = set()
    for face, nf in flat(plate):
        point = face.Vertexes[0].Point
        for other, no in body_faces:
            if nf.dot(no) < 1.0 - 1e-6:
                continue
            if abs((other.Vertexes[0].Point - point).dot(no)) > 1e-6:
                continue
            if face.distToShape(other)[0] < 1e-6:
                sides.add(nf.dot(n) > 0)
                break
    return len(sides) == 2


def _wall_normals(shape, along):
    """The directions of the planar faces of `shape` square to `along` (a contour's walls
    and end caps; one per opposite pair)."""
    a = App.Vector(along)
    if a.Length > 1e-12:
        a.normalize()
    found = []
    for face in shape.Faces:
        if face.Surface.__class__.__name__ != "Plane":
            continue
        u0, u1, v0, v1 = face.ParameterRange
        n = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        if abs(n.dot(a)) > 1e-6:
            continue
        if not any(abs(abs(n.dot(m)) - 1.0) < 1e-6 for m in found):
            found.append(n)
    return found


# -- making and editing -------------------------------------------------------------------------
def _attach_view_provider(step):
    if not App.GuiUp:
        return
    try:
        from .sheetmetal_flange_ui import ViewProviderFlange

        ViewProviderFlange(step.ViewObject)
    except Exception as exc:
        warn("flange view: %s" % exc)


def new_sheet_body(doc, rule_name, operation="new_body", component=None):
    """A new sheet metal body following rule_name, in `component` (None: the active one when
    the GUI runs, else the root), or in a new Sheet Metal component (New Component)."""
    from . import components

    if component is None and App.GuiUp:
        component = components.active_component(doc)
    if operation == "new_component":
        component = components.new_component(doc, parent=component)
        sheetmetal.set_active_rule(doc, rule_name, component)
        mark_sheet_metal_component(component)
    body = components.new_body_in(doc, component)
    sheetmetal.make_sheet_metal_body(body, rule_name)
    return body


def mark_sheet_metal_component(component):
    """Fusion's component Type: Sheet Metal (one way: a sheet metal component stays one)."""
    if "Fission180ComponentKind" not in component.PropertiesList:
        component.addProperty(
            "App::PropertyString", "Fission180ComponentKind", "SheetMetal", "Standard or SheetMetal"
        )
    component.Fission180ComponentKind = "SheetMetal"


def is_sheet_metal_component(component):
    return getattr(component, "Fission180ComponentKind", "") == "SheetMetal"


def default_rule_name(doc, component=None):
    """The rule a new flange starts with: the component's active rule (Fusion)."""
    return sheetmetal.active_rule_name(doc, component)


def source_feature(step):
    """New Body edge flange: the other body's step whose edge it starts from, else None."""
    links = getattr(step, "SourceEdges", None) or []
    for obj, _subs in links:
        if obj is not None:
            return obj
    return None


def _set_refs(step, kind, refs, target=None):
    if kind == "edge":
        grouped = {}
        for obj, sub in refs:
            grouped.setdefault(obj.Name, (obj, []))[1].append(sub)
        linked = [(obj, subs) for obj, subs in grouped.values()]
        if refs and owner_body(refs[0][0]) is not owner_body(step):
            step.SourceEdges = linked  # New Body: an edge of another body
            step.Edges = []
        else:
            step.Edges = linked
            if "SourceEdges" in step.PropertiesList:
                step.SourceEdges = []
        step.Profiles = []
    else:
        grouped = {}
        for obj, sub in refs:
            grouped.setdefault(obj.Name, (obj, []))[1].append(sub)
        step.Profiles = [(obj, subs) for obj, subs in grouped.values()]
        step.Edges = []
    if target:
        step.Target = (target[0], [target[1]] if target[1] else [])
    else:
        step.Target = None


def _link(pick):
    return (pick[0], [pick[1]] if pick[1] else []) if pick else None


def set_offset_refs(step, refs):
    """The two Two Offsets references [(object, sub) or None, (object, sub) or None]."""
    refs = list(refs or []) + [None, None]
    step.OffsetRef1 = _link(refs[0])
    step.OffsetRef2 = _link(refs[1])


def offset_refs_of(step):
    out = []
    for value in (step.OffsetRef1, step.OffsetRef2):
        if value:
            subs = list(value[1]) if len(value) > 1 else []
            out.append((value[0], subs[0] if subs else ""))
        else:
            out.append(None)
    return out


def make(
    doc,
    kind,
    refs,
    options=None,
    rule_name=None,
    operation="new_body",
    body=None,
    name=None,
    target=None,
    hide=True,
    offset_refs=None,
    edge_operation="join",
    front=False,
):
    """Make a flange step. kind: base / contour / edge. refs: [(sketch, "InternalFaceN")]
    (base), [(sketch, "EdgeN")] (contour) or [(feature, "EdgeN")] (edge, the body's last
    step). operation (base/contour): new_body, new_component or join (into `body`, a sheet
    metal body). edge_operation (edge): join (the edge's body) or new_body (Fusion: one edge
    only; a sheet metal body of its own, with the edge's body's rule, that body left as it
    is). front: a sketch on the Front plane goes to +Y, as the dialog makes it (FRONT). Returns
    the step; raises FormError with the reason (nothing is left behind)."""
    if kind not in KINDS:
        raise FormError("kind must be base, contour or edge")  # no-tr
    opts = dict(DEFAULTS)
    opts.update(options or {})
    opts["kind"] = kind
    check_options(opts)
    made_body = None
    marked = None
    if kind == "edge":
        body = owner_body(refs[0][0]) if refs else body
        if body is None or not sheetmetal.is_sheet_metal_body(body):
            raise FormError(
                tr("An edge flange goes on a sheet metal body: pick an edge of one (make it with a "
                "base flange first).")
            )
        if edge_operation == "new_body":
            if len(refs) != 1:
                raise FormError(
                    tr("New Body takes one edge: pick a single edge, or use Join for several.")
                )
            made_body = new_sheet_body(doc, sheetmetal.body_rule_name(body), "new_body")
            body = made_body
    elif operation == "join":
        if body is None or not sheetmetal.is_sheet_metal_body(body):
            raise FormError(tr("Join adds the flange to a sheet metal body: pick or make one first."))
    else:
        rule_name = rule_name or default_rule_name(doc)
        if sheetmetal.find_rule(doc, rule_name) is None and core.library_rule(rule_name) is None:
            raise FormError(tr("There is no sheet metal rule named '{name}'.", name=core.rule_label(rule_name)))
        host = owner_body(refs[0][0]) if refs else None
        if operation == "new_body" and host is not None and _empty(host):
            # the sketch's own body has no solid yet (Create Sketch made it): it becomes the
            # sheet metal body, as an Extrude's first solid goes into the sketch's body
            sheetmetal.make_sheet_metal_body(host, rule_name)
            body = host
            marked = host
        else:
            made_body = new_sheet_body(doc, rule_name, operation)
            body = made_body
    step = bodies.insert_after_tip(body, TYPE, name or "Flange")
    FlangeFeature(step)
    _attach_view_provider(step)
    made = "new" if made_body is not None else ("marked" if marked is not None else "existing")
    # a rule edit (and its undo) recomputes the flange: it depends on the design's rule store
    step.Fission180Rules = sheetmetal.rules_object(doc, create=True)
    bodies.save_meta(step, META, {"body": made})
    try:
        _set_refs(step, kind, refs, target)
        if front:
            _follow_front(step, kind, refs)
        if offset_refs:
            set_offset_refs(step, offset_refs)
        apply_options(step, opts)
        preview.recompute(doc)
        problem = problem_of(step)
        if problem:
            raise FormError(problem)
    except Exception:
        _undo_make(step, made_body)
        if marked is not None:
            setattr(marked, sheetmetal.RULE_PROP, "")
        raise
    if hide:
        hide_sketches(refs if kind != "edge" else [])
    log("flange (%s) %s made in %s" % (kind, step.Name, body.Label))
    return step


def discard(step):
    """Take a flange made in an open dialog away again (its picks changed kind or were
    cleared): with the body it made, or the sheet metal mark it gave the sketch's body."""
    if not bodies.alive(step):
        return
    made = bodies.load_meta(step, META).get("body", "existing")
    body = owner_body(step)
    if made == "new" and body is not None:
        _undo_make(step, body)
        return
    bodies.remove_step(step)
    if made == "marked" and body is not None:
        setattr(body, sheetmetal.RULE_PROP, "")


def made_body(step):
    """True when the step made its body a sheet metal body (a base or contour flange made
    as New Body / New Component)."""
    return bodies.load_meta(step, META).get("body") in ("new", "marked")


def _empty(body):
    """True when a body has no solid step yet (only sketches / planes)."""
    for obj in bodies.solid_steps(body):
        if not obj.Shape.isNull():
            return False
    return True


def _undo_make(step, made_body):
    try:
        if made_body is not None:
            from . import components

            container = components.container_of(made_body)
            bodies.remove_body(made_body)
            if container is not None:
                components.drop_if_empty(container)
        else:
            bodies.remove_step(step)
    except Exception as exc:
        warn("could not take the failed flange away: %s" % exc)


def problem_of(step):
    """The reason a step did not compute, or ""."""
    try:
        state = list(step.State)
    except Exception:
        state = []
    if "Invalid" in state or "Error" in state:
        try:
            compute(step)
        except Exception as exc:
            return str(exc)
        return tr("The flange could not be computed.")
    return ""


def update(step, refs=None, options=None, target=None, offset_refs=None, front=False):
    """Change a flange's picks and/or options (the caller recomputes). front: as for make (a
    flange still being made; one edited later stays on its side)."""
    if offset_refs is not None:
        set_offset_refs(step, offset_refs)
    opts = options_of(step)
    opts.update(options or {})
    kind = opts["kind"]
    if refs is not None:
        _set_refs(step, kind, refs, target)
        if front:
            _follow_front(step, kind, refs)
    elif target is not None:
        step.Target = (target[0], [target[1]] if target[1] else [])
    apply_options(step, opts)
    sheetmetal_since.made(step)


def hide_sketches(refs):
    if not App.GuiUp:
        return
    for obj, _sub in refs:
        if curves.is_sketch(obj):
            try:
                obj.ViewObject.Visibility = False
            except Exception:
                pass


def picks_of(step):
    """[(object, sub)] of the step's profiles or edges."""
    if options_of(step)["kind"] == "edge":
        if source_feature(step) is not None:
            return _links(step.SourceEdges)
        return _links(step.Edges)
    return _links(step.Profiles)


def corner_reliefs(step):
    """The 2-bend corner reliefs an edge flange asks for, for the flat pattern to cut
    (sheetmetal_form.mitred_corners plus the relief: the rule's, or the flange's override):
    each dict also has shape, placement, size (mm; Round: the diameter), bend_radius,
    thickness, k_factor and angle. [] for other flanges."""
    options = options_of(step)
    if options["kind"] != "edge" or step.BaseFeature is None:
        return []
    body = owner_body(step)
    rule = sheetmetal.rule_for_body(body)
    base = bodies.baked(curves.to_global(step.BaseFeature.Shape, step.BaseFeature))
    names = [sub for _o, sub in _links(step.Edges)]
    opts = form_options(options)
    corners = form.mitred_corners(base, names, rule, opts)
    eff = form.effective_rule(rule, opts)
    override = options["override_corner_relief"]
    for corner in corners:
        corner.update(
            shape=options["corner_shape"] if override else rule["corner_relief_2bend_shape"],
            placement=(
                options["corner_placement"] if override else rule["corner_relief_2bend_placement"]
            ),
            size=options["corner_size"] if override else rule["corner_relief_2bend_size"],
            bend_radius=eff["bend_radius"],
            thickness=rule["thickness"],
            k_factor=rule["k_factor"],
            angle=options["angle"],
        )
    return corners


def attachment(refs, body, base_obj=None):
    """(edge name, point) when the contour chain `refs` starts at the end of a sheet edge of
    `body` (a sheet metal body: `base_obj`, else its last solid step), else None: the dialog
    then joins the flange to that edge (sheetmetal_form.contour_attachment)."""
    if body is None or not sheetmetal.is_sheet_metal_body(body) or not refs:
        return None
    tip = base_obj if base_obj is not None else body.Tip
    if tip is None or tip.Shape.isNull() or not tip.Shape.Solids:
        return None
    try:
        shape = bodies.baked(curves.to_global(tip.Shape, tip))
        edges = curves.refs_edges(refs)
        plane = _sketch_plane(refs[0][0])
        return form.contour_attachment(
            shape, edges, plane, sheetmetal.rule_for_body(body)["thickness"]
        )
    except Exception:
        return None


def thickness_of(body):
    """The rule thickness of a sheet metal body (mm), or None."""
    try:
        return sheetmetal.rule_for_body(body)["thickness"]
    except Exception:
        return None


__all__ = [
    "FlangeFeature",
    "FormError",
    "make",
    "update",
    "options_of",
    "defaults",
    "core",
]
