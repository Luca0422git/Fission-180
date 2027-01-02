# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Scale for a body, as a step in the body's timeline. No GUI code: the Scale
dialog (scale_ui.py) and the golden-model builder both use this module.

The body's solid, as it is at this point of the timeline, is scaled about a point:
  Uniform      one factor for every direction (2 = twice as big)
  Non Uniform  one factor per direction (X, Y, Z of the body)
The point is the body's origin (the default, like an empty Point box), a corner of the
part (a vertex), or a construction point of the body. A point on the part follows later
edits of earlier steps, like every other step.

It is a PartDesign::FeaturePython, so it behaves like any PartDesign feature: later
steps build on it, editing earlier steps recomputes it, it shows in the timeline (kind
"scale") and its dialog opens with a double-click there. Saved documents store the
class path "fission180.scale.ScaleFeature": keep the name and the properties stable.

A uniform scale keeps the exact geometry (planes stay planes, circles circles). A non
uniform one turns every face into a NURBS surface: the shape is still exact, but FreeCAD
then measures the volume of curved NURBS faces only approximately (to about 1 %); Properties and the
AI measure it with mass_exact.py.
"""
import FreeCAD as App

from . import log, stood, warn
from .i18n import tr

TYPE = "PartDesign::FeaturePython"
KIND = "Scale"
MIN_FACTOR = 1e-3
MAX_FACTOR = 1e4


class ScaleError(ValueError):
    """The scale cannot be made; the message says why and what to try."""


def default_options():
    return {"uniform": True, "factor": 1.0, "factors": [1.0, 1.0, 1.0]}


def is_scale(obj):
    return (
        obj is not None
        and getattr(obj, "TypeId", "") == TYPE
        and getattr(obj, "Fission180Type", "") == KIND
    )


def factors_of(options):
    """(sx, sy, sz) the options ask for."""
    if options.get("uniform", True):
        f = float(options.get("factor", 1.0))
        return f, f, f
    values = list(options.get("factors", [1.0, 1.0, 1.0]))
    if len(values) != 3:
        raise ScaleError(tr("A non uniform scale needs three factors (X, Y, Z)."))
    return tuple(float(v) for v in values)


def check_factors(factors, uniform=True):
    names = (tr("Scale factor"),) if uniform else [tr("{axis} scale", axis=axis) for axis in "XYZ"]
    values = factors[:1] if uniform else factors
    for name, value in zip(names, values):
        if value <= 0:
            raise ScaleError(tr("{name} must be more than 0.", name=name))
        if value < MIN_FACTOR or value > MAX_FACTOR:
            raise ScaleError(
                tr(
                    "{name} {value} is out of range: use a value between {least} and {most}.",
                    name=name,
                    value="%g" % value,
                    least="%g" % MIN_FACTOR,
                    most="%g" % MAX_FACTOR,
                )
            )


def matrix(point, factors):
    """The matrix that scales by `factors` about `point`."""
    sx, sy, sz = factors
    m = App.Matrix()
    m.move(-point)
    scale = App.Matrix()
    scale.scale(sx, sy, sz)
    m = scale.multiply(m)
    back = App.Matrix()
    back.move(point)
    return back.multiply(m)


_KINDS = ("Face", "Edge", "Vertex")


def _no_faces(shape):
    """True for a shape without faces (counted: listing them takes long on a big part)."""
    return shape.countElement("Face") == 0


def _keep_names(shape, result):
    """FreeCAD's non-uniform transform gives a shape without element names, and the
    uniform one names its faces differently: a sketch on a face of the scaled part (or
    any later step using its faces) lost its face as soon as the factors were edited
    ("?Face6"). Both keep every face, edge and corner in the same order, so the part's
    own names carry over one to one, whatever the factors."""
    try:
        # (counted, not listed: listing every face, edge and corner of both took ~80 ms on a
        # 486-face part)
        if all(result.countElement(kind) == shape.countElement(kind) for kind in _KINDS):
            names = shape.ElementMap
            if names:
                result.ElementMap = names
                result.Tag = shape.Tag  # FreeCAD tags the names with it (one way for both)
    except Exception:
        pass


def scaled(shape, point, factors):
    """A scaled copy of `shape` about `point` (body coordinates). Raises ScaleError."""
    sx, sy, sz = factors
    if shape is None or shape.isNull() or _no_faces(shape):
        raise ScaleError(tr("Make a solid or a surface first (Create Sketch, then Extrude)."))
    open_body = not shape.Solids  # a surface body scales too (SURFACE > MODIFY, surface-4)
    try:
        if abs(sx - sy) < 1e-12 and abs(sx - sz) < 1e-12:
            result = shape.copy()
            result.scale(sx, point)  # exact: planes stay planes, circles stay circles
        else:
            result = shape.transformGeometry(matrix(point, factors))
        _keep_names(shape, result)
    except Exception as exc:
        raise ScaleError(tr("The part could not be scaled: {error}", error=str(exc)))
    if (
        result.isNull()
        or not result.isValid()
        or not (result.Faces if open_body else result.Solids)
    ):
        raise ScaleError(tr("Scaling made an invalid part. Try other factors."))
    return result


# -- the point --------------------------------------------------------------------------
def origin_point(body):
    """The body's origin point object (App::Point, role "Origin"), or None."""
    try:
        for feature in body.Origin.OriginFeatures:
            if getattr(feature, "Role", "") == "Origin" or feature.TypeId == "App::Point":
                return feature
    except Exception:
        pass
    return None


def point_of(ref):
    """The point (body coordinates) of a point reference (object, element name), or the
    origin for None. Raises ScaleError."""
    if ref is None or ref[0] is None:
        return App.Vector(0, 0, 0)
    obj, sub = ref
    if sub:
        sub = plain_name(sub)
        try:
            vertex = obj.Shape.getElement(sub)
        except Exception:
            raise ScaleError(_no_longer(sub))
        if not sub.startswith("Vertex"):
            raise ScaleError(tr("The scale point must be a corner (vertex) or a point."))
        return App.Vector(vertex.Point)
    if obj.TypeId == "App::Point":
        return App.Vector(obj.Placement.Base)
    if obj.TypeId == "PartDesign::Point":
        try:
            return App.Vector(obj.Shape.Vertexes[0].Point)
        except Exception:
            return App.Vector(obj.Placement.Base)
    raise ScaleError(tr("The scale point must be a corner (vertex) or a point."))


def _no_longer(point):
    return tr(
        "The scale point {point} no longer exists (an earlier step changed the part). Pick the point again.",
        point=point,
    )


def _still_there(obj):
    """Raises when the corner a Scale is about is gone from the part."""
    from . import some_picks

    gone = some_picks.lost_pick(obj, "Point")
    if gone:
        raise ScaleError(_no_longer(gone))


def plain_name(sub):
    """FreeCAD marks a reference it lost track of with "?" ("?Vertex6"): its naming loses
    the corners of a Pad when the Pad's length changes. The corner with the same number is
    then used, when it is surely that one (_still_there)."""
    return sub.lstrip("?") if sub else sub


def point_label(ref):
    if ref is None or ref[0] is None:
        return tr("Origin")
    obj, sub = ref
    if sub:
        return plain_name(sub)
    if obj.TypeId == "App::Point":
        return tr("Origin")
    return obj.Label


def is_point_object(obj):
    return obj is not None and obj.TypeId in ("App::Point", "PartDesign::Point")


# -- the feature -------------------------------------------------------------------------
class ScaleFeature:
    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, group="Scale"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        if add("App::PropertyEnumeration", "ScaleType", "One factor, or one per direction"):
            obj.ScaleType = ["Uniform", "NonUniform"]
        if add("App::PropertyFloat", "Factor", "Scale factor (Uniform)"):
            obj.Factor = 1.0
        for axis in "XYZ":
            if add("App::PropertyFloat", "Factor" + axis, "Scale factor along %s" % axis):
                setattr(obj, "Factor" + axis, 1.0)
        add(
            "App::PropertyLinkSub",
            "Point",
            "The point the part is scaled about (empty: the body's origin)",
        )
        if add("App::PropertyBool", "Refine", "Merge faces that end up in one plane, like Fusion"):
            obj.Refine = True
        # no-tr: end
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)  # hidden
            obj.Fission180Type = KIND
        ScaleFeature.show_used(obj)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def onChanged(self, obj, prop):
        if prop == "ScaleType":
            ScaleFeature.show_used(obj)

    @staticmethod
    def show_used(obj):
        """Only the factors the scale type uses are shown (property editor, Change
        Parameters), like the dialog's fields."""
        try:
            uniform = str(obj.ScaleType) == "Uniform"
            obj.setEditorMode("Factor", 0 if uniform else 2)
            for axis in "XYZ":
                obj.setEditorMode("Factor" + axis, 2 if uniform else 0)
        except Exception:
            pass

    def execute(self, obj):
        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or _no_faces(base.Shape):
            raise ScaleError(tr("Scale needs a solid or a surface before it in the timeline."))
        options = read_options(obj)
        factors = factors_of(options)
        check_factors(factors, options["uniform"])
        _still_there(obj)
        link = obj.Point
        ref = None
        if link and link[0] is not None:
            subs = [s for s in link[1] if s]
            ref = (link[0], subs[0] if subs else "")
            if ref[1] and ref[0] is not base:
                ref = (base, ref[1])  # the vertex of the step before (it may have moved)
        point = point_of(ref)
        result = _from_trial(base.Shape, point, factors)
        if result is None:
            result = scaled(base.Shape, point, factors)
        if obj.Refine:
            try:
                from . import merge_faces

                result = merge_faces.refined(result)
            except Exception:
                pass
        obj.Shape = result

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def read_options(obj):
    uniform = obj.ScaleType == "Uniform"
    return {
        "uniform": uniform,
        "factor": float(obj.Factor),
        "factors": [float(obj.FactorX), float(obj.FactorY), float(obj.FactorZ)],
    }


def _attach_view_provider(obj):
    try:
        if not App.GuiUp or obj.ViewObject is None:
            return
        from .scale_ui import ViewProviderScale

        ViewProviderScale(obj.ViewObject)
    except Exception:
        pass


def _set(feature, prop, value):
    from . import shelling

    shelling._set(feature, prop, value)


def apply(feature, base, point_ref, options, formulas=None):
    """Write the dialog's point and options onto the feature. `formulas` {"factor",
    "x", "y", "z": text} are parameter formulas typed in the fields ("" = a number)."""
    from . import shelling

    formulas = dict(formulas or {})
    if feature.BaseFeature is not base:
        feature.BaseFeature = base
    uniform = bool(options.get("uniform", True))
    _set(feature, "ScaleType", "Uniform" if uniform else "NonUniform")
    shelling._set_formula(feature, "Factor", formulas.get("factor", ""))
    _set(feature, "Factor", float(options.get("factor", 1.0)))
    values = list(options.get("factors", [1.0, 1.0, 1.0]))
    for axis, value in zip("XYZ", values):
        shelling._set_formula(feature, "Factor" + axis, formulas.get(axis.lower(), ""))
        _set(feature, "Factor" + axis, float(value))
    if point_ref is None or point_ref[0] is None:
        if feature.Point is not None and feature.Point[0] is not None:
            feature.Point = None
    else:
        obj, sub = point_ref
        old = feature.Point
        if not (old and old[0] is obj and [s for s in old[1] if s] == ([sub] if sub else [])):
            feature.Point = (obj, [sub] if sub else [""])
    if not feature.Refine:
        feature.Refine = True


def make(body, base, point_ref, options, name="Scale", formulas=None):
    """A new Scale at the end of `body`, on `base` (normally body.Tip). Not recomputed."""
    if base is None or base.Shape.isNull() or _no_faces(base.Shape):
        raise ScaleError(tr("Make a solid or a surface first (Create Sketch, then Extrude)."))
    obj = body.newObject(TYPE, name)
    ScaleFeature(obj)
    _attach_view_provider(obj)
    obj.BaseFeature = base
    body.Tip = obj  # newObject() does not always move the Tip for Python features
    apply(obj, base, point_ref, options, formulas)
    return obj


def read(feature):
    """(base, point_ref, options, formulas) of an existing Scale."""
    from . import shelling

    options = read_options(feature)
    link = feature.Point
    ref = None
    if link and link[0] is not None:
        subs = [s for s in link[1] if s]
        ref = (link[0], plain_name(subs[0]) if subs else "")
    formulas = {"factor": shelling.formula_of(feature, "Factor")}
    for axis in "XYZ":
        formulas[axis.lower()] = shelling.formula_of(feature, "Factor" + axis)
    return feature.BaseFeature, ref, options, formulas


# The last trial's part: the dialog (and the AI tools) build the scaled part to check it, then
# the step's recompute builds the same part again from the same shape, point and factors; it
# takes a copy of this one instead (_from_trial). Given up as soon as a step takes it.
_TRIAL = {}


def _trial_key(shape, point, factors):
    return (shape.hashCode(), shape.Tag, tuple(point), tuple(factors))


def trial(shape, point_ref, options):
    """Build and check without touching the document. Returns the shape."""
    factors = factors_of(options)
    check_factors(factors, bool(options.get("uniform", True)))
    point = point_of(point_ref)
    _TRIAL.clear()
    result = scaled(shape, point, factors)
    try:
        _TRIAL.update(key=_trial_key(shape, point, factors), shape=shape, result=result)
    except Exception:
        _TRIAL.clear()
    return result


def _from_trial(shape, point, factors):
    """A copy of the last trial's part when it was built from this very shape (kept alive, so
    the same hash code is the same shape), point and factors; else None."""
    if not _TRIAL:
        return None
    try:
        if _trial_key(shape, point, factors) != _TRIAL["key"]:
            return None  # (another part: kept for the step it was built for)
        same = shape.isSame(_TRIAL["shape"])
        result = _TRIAL["result"].copy() if same else None  # (a copy keeps names and tag)
    except Exception:
        result = None
    _TRIAL.clear()
    return result


def owner_body(obj):
    from . import shelling

    return shelling.owner_body(obj)


def remove(feature):
    from . import shelling

    shelling.remove(feature)  # with its steps in other bodies (modify_bodies)


def handle_spots(shape, point, options):
    """Where the blue arrows go: [{"what", "origin", "direction", "length"}] in body
    coordinates. Each sits on the side of the part farthest from the scale point and
    moves with that side: dragging it by d changes the factor by d / length."""
    try:
        box = shape.optimalBoundingBox(False, False)  # not the display triangles' box
    except Exception:
        box = shape.BoundBox
    spots = []
    if options.get("uniform", True):
        corners = [
            App.Vector(x, y, z)
            for x in (box.XMin, box.XMax)
            for y in (box.YMin, box.YMax)
            for z in (box.ZMin, box.ZMax)
        ]
        far = max(corners, key=lambda c: (c - point).Length)
        reach = far - point
        if reach.Length < 1e-9:
            return spots
        spots.append(
            {
                "what": "factor",
                "origin": far,
                "direction": reach.normalize() * 1.0,
                "length": (far - point).Length,
            }
        )
        return spots
    center = box.Center
    for i, axis in enumerate("xyz"):
        lo = (box.XMin, box.YMin, box.ZMin)[i]
        hi = (box.XMax, box.YMax, box.ZMax)[i]
        p = (point.x, point.y, point.z)[i]
        side = hi if abs(hi - p) >= abs(lo - p) else lo
        length = side - p
        if abs(length) < 1e-9:
            continue
        unit = App.Vector(*[1.0 if j == i else 0.0 for j in range(3)])
        origin = App.Vector(center)
        if i == 0:
            origin.x = side
        elif i == 1:
            origin.y = side
        else:
            origin.z = side
        spots.append(
            {
                "what": axis,
                "origin": origin,
                "direction": unit * (1.0 if length > 0 else -1.0),
                "length": abs(length),
            }
        )
    return spots


# -- several bodies in one step (modify-2) -------------------------------------------------
def spec_of(lead, target=None):
    """(point, factors) of a Scale step in `target`'s body coordinates: a follower in
    another body (modify_bodies.ScaleFollower) scales about the same point of the design."""
    from . import modify_bodies

    _still_there(lead)
    base, point_ref, options, _formulas = read(lead)
    if point_ref is not None and point_ref[1] and base is not None and point_ref[0] is not base:
        point_ref = (base, point_ref[1])  # the vertex of the step before (it may have moved)
    point = point_of(point_ref)
    factors = factors_of(options)
    check_factors(factors, bool(options.get("uniform", True)))
    if target is not None:
        point = modify_bodies.point_between(point, lead, target)
    return point, factors


def copied_from(body, chosen):
    """The body in `chosen` that `body`, a linked copy, repeats; None for another body."""
    from . import instances

    source = instances.source_body(body)
    if source is None:
        return None
    return source if any(source is b for b in chosen) else None


def _lay(obj, body, home):
    """The hidden step `obj` in `body` keeps where the scale's own body `home` stands, seen from there."""
    from . import instances, modify_bodies

    here = stood.place_of(body).inverse().toMatrix()
    there = stood.place_of(home).toMatrix()
    obj.Frame = here.multiply(there)
    if isinstance(obj.Proxy, modify_bodies.ScaleCopyFollower):
        with stood.of(None):  # (what the copy repeats goes with its original wherever that is moved)
            here = stood.place_of(body).inverse().toMatrix()
            there = stood.place_of(home).toMatrix()
            obj.Carried = here.multiply(instances.carried(body).multiply(there))
    obj.FrameSet = True


def frames_now(obj):
    """A scale's hidden step in another body takes the point from where it stands now (stood.use_now)."""
    from . import modify_bodies

    if isinstance(getattr(obj, "Proxy", None), modify_bodies.ScaleFollower):
        _lay(obj, owner_body(obj), owner_body(modify_bodies.lead_of(obj)))


def sync_bodies(lead, others):
    """The hidden steps of a Scale in the `others` bodies (modify_bodies.sync, with a step of its
    own kind for a linked copy whose original is scaled too). Returns them, in order."""
    from . import modify_bodies

    home = owner_body(lead)
    others = [b for b in others if b is not None and b is not home]
    chosen = [home] + others
    kinds = {}
    for body in others:
        copy = copied_from(body, chosen) is not None
        kinds[body.Name] = (
            modify_bodies.ScaleCopyFollower if copy else modify_bodies.ScaleFollower
        )
    places = stood.known(lead)
    for obj in modify_bodies.followers_of(lead):
        body = owner_body(obj)
        if body is None or type(obj.Proxy) is not kinds.get(body.Name):
            modify_bodies.remove(obj)
    found = []
    for body in others:
        kind = kinds[body.Name]
        obj = modify_bodies.follower_in(lead, body)
        if obj is None:
            obj = modify_bodies.add(body, lead, kind, "Scale")
            stood.enter(obj, places)
            with stood.of(obj):
                _lay(obj, body, home)
        found.append(obj)
    return found


# -- components (G-50) -----------------------------------------------------------------------
# Fusion's Scale takes components in a design without history (its help: "scale components,
# bodies, or sketches"; its API refuses non uniform factors for them). Fission 180 takes them in
# every design, as one step: every body in the component, the nested ones too, scaled about one
# point, so the whole assembly grows as it stands. A component's own origin stays where it is.
COMPONENT_UNIFORM = (
    tr("Components scale the same way in every direction (Uniform), as in Fusion. For one factor "
    "per direction pick the bodies themselves.")
)


def definition_of(component):
    """The component whose bodies are scaled for `component`: the original of a linked copy
    (every copy shows it), else itself."""
    from . import components, instances

    if instances.is_mirrored(component):
        return component
    return components.editable(component)


def bodies_of_component(component, also=()):
    """The bodies a Scale of `component` takes, the originals before their linked copies.
    `also`: bodies scaled with them. Raises ScaleError with the reason."""
    from . import bodies, components, design_insert, instances

    reason = design_insert.locked_reason(component)
    if reason:
        raise ScaleError(reason)
    found = [
        b
        for b in components.present_bodies_in(component.Document, component, recursive=True)
        if bodies.has_solid(b)
    ]
    if not found:
        raise ScaleError(tr("{component} has no solid body to scale.", component=component.Label))
    for body in found:
        reason = design_insert.locked_reason(body)
        if reason:
            raise ScaleError(reason)
        source = instances.source_body(body)
        if source is None:
            continue
        if not any(source is b for b in list(found) + list(also)):
            holder = components.component_of(body)
            original = components.component_of(source)
            raise ScaleError(
                tr(
                    "{copy} in {component} is a linked copy of {original}, which is not in {component}: a copy is as "
                    "big as its original, so pick {original} before it (or the component that holds both).",
                    copy=holder.Label,
                    component=component.Label,
                    original=original.Label if original is not None else source.Label,
                )
            )

    def depth(body, seen=0):
        source = instances.source_body(body)
        return seen if source is None or seen > 20 else depth(source, seen + 1)

    return sorted(found, key=depth)


# -- sketches (Fusion scales a sketch picked in the browser) --------------------------------
# Fusion's Scale takes sketches too (select the sketch in the browser; uniform only: "if the
# scaling is non-uniform, this collection cannot contain sketches", Fusion API). Fission 180
# scales the sketch's curves in place about the point (dimensions grow with them, so the
# sketch stays fully defined) and records a "Scale" step (SketchScaleFeature) that keeps the
# factor: editing it scales the sketch again by the change, deleting it scales the sketch
# back. Everything made from the sketch follows, as after a sketch edit.
SKETCH_KIND = "SketchScale"
SKETCH_TYPE = "App::FeaturePython"
DIMENSIONS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter")


def is_sketch(obj):
    try:
        return obj is not None and obj.TypeId == "Sketcher::SketchObject"
    except Exception:
        return False


def is_sketch_scale(obj):
    return obj is not None and getattr(obj, "Fission180Type", "") == SKETCH_KIND


def sketch_point(sketch, point=None):
    """A point (design coordinates, or None for the sketch's origin) in the sketch's own
    2D coordinates (on its plane)."""
    if point is None:
        return App.Vector(0, 0, 0)
    local = stood.place_of(sketch).inverse().multVec(App.Vector(point))
    return App.Vector(local.x, local.y, 0)


def _expression_bound(sketch, index, name):
    try:
        for path, _expr in sketch.ExpressionEngine:
            path = path.lstrip(".")  # (bound with or without the leading dot)
            if path == "Constraints[%d]" % index:
                return True
            if name and path == "Constraints.%s" % name:
                return True
    except Exception:
        pass
    return False


def scale_sketch(sketch, factor, center=None):
    """Scale every curve of `sketch` by `factor` about `center` (sketch coordinates, None
    the sketch origin); its dimensions are scaled with it. Returns the names of dimensions
    that follow a parameter (they keep their value)."""
    from . import sketch_geometry

    factor = float(factor)
    check_factors((factor, factor, factor), True)
    center = App.Vector(center) if center is not None else App.Vector(0, 0, 0)
    changes = {}
    for index, geo in enumerate(sketch.Geometry):
        copy = geo.copy()
        copy.scale(center, factor)
        changes[index] = copy
    dims = []
    kept = []
    for i, con in enumerate(sketch.Constraints):
        if con.Type not in DIMENSIONS:
            continue
        if con.Driving and _expression_bound(sketch, i, con.Name):
            kept.append(con.Name or "#%d" % (i + 1))
            continue
        # (a reference dimension too: FreeCAD solves its value with the curves, so one left
        # at its old value pulled the free curves of a sketch not fully constrained half way
        # back)
        dims.append((i, con.Value, bool(con.IsActive)))
    # The curves first, then every dimension's new value, the dimensions switched off
    # (inactive) meanwhile and switched on again together. FreeCAD solves after every new
    # value: with the other dimensions still at their old value in that solve, the mix
    # need not fit (an ellipse halved: its major axis 6 while the minor one is still 6;
    # a triangle's 10 side doubled while the 6 sides are still 6), FreeCAD refused the value
    # ("conflicting constraints") and the Scale dialog stayed open with the sketch half
    # scaled (wave 7, fix-7: sketch_geometry_keep S, scaling back the preview on OK). An
    # inactive dimension takes no part in a solve, so each solve only confirms the scaled
    # curves; the last one, with all of them on, too. (A dimension made a reference instead
    # still takes part: its value moves with the curves, which went half way back.)
    # (sketch_geometry: assigning sketch.Geometry made construction points normal ones
    # with new ids)
    off = [i for i, _value, active in dims if active]
    try:
        for i in off:
            sketch.setActive(i, False)
        sketch_geometry.set_geometry(sketch, changes)
        for i, value, _active in dims:
            sketch.setDatum(i, App.Units.Quantity(value * factor, App.Units.Unit("mm")))
    finally:
        for i in off:
            sketch.setActive(i, True)
    try:
        sketch.solve()
    except Exception:
        pass
    return kept


class SketchScaleFeature:
    """The "Scale" step of sketches scaled with Modify > Scale. It does nothing on a
    recompute: the curves were scaled when it was made or edited. Saved documents store
    "fission180.scale.SketchScaleFeature": keep the name and the properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, mode=0):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Scale", doc, mode)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLinkList", "Sketches", "The sketches scaled")
        if add("App::PropertyFloat", "Factor", "Scale factor"):
            obj.Factor = 1.0
        if add("App::PropertyFloat", "Applied", "The factor the sketches are scaled by now", 4):
            obj.Applied = 1.0
        add("App::PropertyVector", "Center", "The point scaled about (design coordinates)")
        if add("App::PropertyBool", "AtOrigin", "Scaled about each sketch's origin"):
            obj.AtOrigin = True
        add("App::PropertyString", "PointLabel", "What the point is (shown in the dialog)")
        # each sketch's curves before and after the scale (kept_curves / put_back)
        add("Part::PropertyGeometryList", "Before", tr("The sketches' curves before the scale"), 4)
        add("Part::PropertyGeometryList", "After", tr("The sketches' curves after the scale"), 4)
        add("App::PropertyIntegerList", "Counts", "How many curves each sketch has", 4)
        # no-tr: end
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)
            obj.Fission180Type = SKETCH_KIND

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        return None

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _center_of(record, sketch):
    if bool(record.AtOrigin):
        return App.Vector(0, 0, 0)
    return sketch_point(sketch, record.Center)


def _scale_all(record, factor):
    """Scale the record's sketches by `factor` and keep each one's curves before and after
    (put_back uses them). Returns the dimensions that kept their value."""
    kept, before, after = [], [], []
    for sketch in list(record.Sketches):
        if not is_sketch(sketch):
            before.append([])
            after.append([])
            continue
        before.append(list(sketch.Geometry))
        kept += scale_sketch(sketch, factor, _center_of(record, sketch))
        after.append(list(sketch.Geometry))
    try:
        record.Before = [g for curves in before for g in curves]
        record.After = [g for curves in after for g in curves]
        record.Counts = [len(curves) for curves in before]
    except Exception as exc:
        warn("scale: the sketches' curves are not kept for a delete (%s)" % exc)
    return kept


def _kept_curves(record):
    """[(curves before, curves after)] per sketch of the record ([] when not kept: a step
    from an older Fission 180)."""
    try:
        counts = list(record.Counts)
        before, after = list(record.Before), list(record.After)
    except Exception:
        return []
    if sum(counts) != len(before) or len(before) != len(after):
        return []
    out, at = [], 0
    for count in counts:
        out.append((before[at : at + count], after[at : at + count]))
        at += count
    return out


def _unscale_all(record, applied):
    """Each sketch back as it was before the step. A dimension that follows a parameter
    keeps its value while the curves are scaled, so the solve moves the sketch's free
    curves: scaling back by 1/applied does not bring them back where they were (7 mm off,
    more with every factor change in an edit). The curves kept before the scale are put
    back, when nothing changed the sketch since (else the plain scale back)."""
    from . import sketch_geometry

    kept = _kept_curves(record)
    for k, sketch in enumerate(list(record.Sketches)):
        if not is_sketch(sketch):
            continue
        before, after = kept[k] if k < len(kept) else (None, None)
        now = list(sketch.Geometry)
        exact = (
            bool(before)
            and len(now) == len(after) == len(before)
            and all(sketch_geometry.same_curve(a, b, 1e-6) for a, b in zip(now, after))
            and all(a.TypeId == b.TypeId for a, b in zip(now, before))
        )
        scale_sketch(sketch, 1.0 / applied, _center_of(record, sketch))  # the dimensions
        if not exact:
            if before:
                log("scale: %s was changed after the scale; scaled back" % sketch.Label)
            continue
        try:
            sketch_geometry.set_geometry(sketch, dict(enumerate(before)))
            sketch.solve()
        except Exception as exc:
            warn("scale: %s not put back exactly (%s)" % (sketch.Label, exc))


def make_sketch_scale(doc, sketches, factor, point=None, label="", name="Scale"):
    """Scale `sketches` by `factor` about `point` (design coordinates; None: each sketch's
    origin) and record it as a Scale step. Returns (step, dimensions that kept their value)."""
    sketches = [s for s in sketches if is_sketch(s)]
    if not sketches:
        raise ScaleError(tr("Pick the sketches to scale."))
    factor = float(factor)
    check_factors((factor, factor, factor), True)
    record = doc.addObject(SKETCH_TYPE, name)
    SketchScaleFeature(record)
    record.Sketches = sketches
    record.Factor = factor
    record.AtOrigin = point is None
    record.Center = App.Vector(point) if point is not None else App.Vector()
    record.PointLabel = label or ""
    kept = _scale_all(record, factor)
    record.Applied = factor
    _attach_sketch_view_provider(record)
    return record, kept


def edit_sketch_scale(record, factor, point=None, label=None, move_point=False):
    """Change a sketch Scale step: the sketches are put back as they were before it, then
    scaled by the new factor (about the new point when move_point)."""
    factor = float(factor)
    check_factors((factor, factor, factor), True)
    applied = float(record.Applied) or 1.0
    if abs(applied - 1.0) > 1e-12:
        _unscale_all(record, applied)
    record.Applied = 1.0
    if move_point:
        record.AtOrigin = point is None
        record.Center = App.Vector(point) if point is not None else App.Vector()
        if label is not None:
            record.PointLabel = label
    kept = _scale_all(record, factor)
    record.Factor = factor
    record.Applied = factor
    return kept


def unscale_sketches(record):
    """The sketches back as they were before the step (it is being deleted)."""
    applied = float(getattr(record, "Applied", 1.0)) or 1.0
    if abs(applied - 1.0) < 1e-12:
        return
    _unscale_all(record, applied)
    record.Applied = 1.0


class SketchScaleWatch:
    """Deleting a sketch Scale step (timeline, browser) scales its sketches back, in the same
    undo step (an undo / redo puts the curves back by itself)."""

    def slotDeletedObject(self, obj):
        try:
            if not is_sketch_scale(obj):
                return
            doc = obj.Document
            if getattr(doc, "Transacting", False) or getattr(doc, "Restoring", False):
                return
            unscale_sketches(obj)
        except Exception:
            pass


_WATCH = {"observer": None}


def install_sketch_watch():
    if _WATCH["observer"] is None:
        _WATCH["observer"] = SketchScaleWatch()
        App.addDocumentObserver(_WATCH["observer"])


def _attach_sketch_view_provider(obj):
    try:
        if not App.GuiUp or obj.ViewObject is None:
            return
        from .scale_ui import ViewProviderSketchScale

        ViewProviderSketchScale(obj.ViewObject)
    except Exception:
        pass
