# SPDX-License-Identifier: LGPL-2.1-or-later
"""Snap Fit (PLASTIC > CREATE), the document side (FreeCAD, no Qt: the dialog, the golden-model
builder and headless tests all use it). The numbers and checks are in plastic_snap_core.py.

One Snap Fit is one timeline step, like Fusion's, built from PartDesign pieces:

  the lead      SnapFitFeature, a step of the hook body: the body with a hook joined at each
                sketch point (base block "To Next" or a distance into the body, a drafted,
                tapered beam, the catch, the base fillet)
  a follower    SnapGrooveFollower, a hidden step of the other body (modify_bodies'
                ModifyFollower: it rolls back, is suppressed, moved and deleted with the
                lead): the groove or slot cut there, or the loop joined there. It reads every
                size from the lead.

The points are the sketch's points (Automatic) or the ones picked (Manual: their geometry
indices). Values linked to the plastic rule (thickness, draft, fillet, clearance) follow the
component's rule until a value is typed (meta "linked").

Saved documents store "fission180.plastic_snap.SnapFitFeature" and
"fission180.plastic_snap.SnapGrooveFollower": keep the names and the properties.
"""

import FreeCAD as App

from . import bodies, log, modify_bodies, plastic, stood
from . import plastic_snap_core as core
from . import merge_faces, plastic_walls
from .i18n import known_text, tjoin, tr, trn

V = App.Vector
FP_TYPE = "PartDesign::FeaturePython"
KIND = "SnapFit"
FOLLOWER_KIND = "SnapFitGroove"
META = "Fission180SnapFit"
WARNING = "Fission180Warning"
FAR = 1000.0  # mm: how far "To Next" looks for the body

# property -> (option key, kind); kind: "length", "angle", "bool", or an enum's titles
# no-tr: begin (property descriptions stay English)
PROPS = [
    (
        "SnapType",
        "type",
        core.TYPE_TITLES,
        "Parallel / Perpendicular Hook and Groove, Hook and Loop",
    ),
    ("SelectionMode", "selection", core.SELECTION_TITLES, "All the sketch's points or picked ones"),
    ("RotationType", "rotation", core.ROTATION_TITLES, "One angle, one per snap, or aligned"),
    ("RotationAngle", "angle", "angle", "Turns the catch about the sketch normal"),
    ("Flip", "flip", "bool", "Hook on the other side of the sketch plane"),
    ("Hook", "hook", "bool", "Make the hook side"),
    ("ExtentType", "extent", core.EXTENT_TITLES, "The hook's base: to the body or a distance"),
    ("ExtentDistance", "extent_distance", "length", "Length of the base (Distance)"),
    ("BeamLength", "length", "length", "From the parting plane to the beam's end"),
    ("BeamWidth", "width", "length", "Width of the beam at its root"),
    ("RootThickness", "thickness", "length", "Thickness of the beam at its root"),
    ("TipThickness", "tip_thickness", "length", "Thickness of the beam at the catch"),
    ("CatchDepth", "catch_depth", "length", "How far the catch stands out"),
    ("CatchLength", "catch_length", "length", "Catch length along the beam"),
    ("InsertionAngle", "insertion_angle", "angle", "Lead-in face angle"),
    ("RetentionAngle", "retention_angle", "angle", "Retention face angle (90: permanent)"),
    ("DraftAngle", "draft", "angle", "Draft of the beam's sides"),
    ("BaseFillet", "fillet", "length", "Fillet at the hook's base"),
    ("Groove", "groove", "bool", "Make the groove / slot / loop on the other body"),
    ("Clearance", "clearance", "length", "Gap between the catch and the other body"),
    ("LoopThickness", "loop_thickness", "length", "Thickness of the loop's frame"),
]
# no-tr: end
PROP_OF = {key: prop for prop, key, _k, _d in PROPS}


class SnapError(ValueError):
    """A snap fit cannot be built; the message says why and what to try."""


# -- reading the sketch -------------------------------------------------------------------------
def sketch_points(sketch):
    """[(geometry index, point in design coordinates)] of the sketch's points."""
    import Part

    place = stood.place_of(sketch)
    found = []
    for i, geo in enumerate(sketch.Geometry):
        if isinstance(geo, Part.Point):
            found.append((i, place.multVec(V(geo.X, geo.Y, geo.Z))))
    return found


def sketch_axes(sketch):
    """(normal, x axis) of the sketch plane in design coordinates."""
    rot = stood.place_of(sketch).Rotation
    return rot.multVec(V(0, 0, 1)), rot.multVec(V(1, 0, 0))


def chosen_points(sketch, indices):
    """The points a snap fit uses: all (indices empty: Automatic) or the picked ones."""
    found = sketch_points(sketch)
    if indices:
        wanted = set(indices)
        found = [(i, p) for i, p in found if i in wanted]
    return found


def _geometry_ids(sketch, indices):
    """The sketch's own ids of the geometry at `indices` (they stay when other geometry is
    deleted, unlike the indices), or None when the sketch has none."""
    try:
        return [int(sketch.getGeometryId(int(i))) for i in indices]
    except Exception:
        return None


def remember_points(feature, sketch, indices):
    """Keep the picked points (Manual) by the sketch's geometry ids too."""
    meta = bodies.load_meta(feature, META)
    ids = _geometry_ids(sketch, indices) if indices and sketch is not None else None
    if meta.get("point_ids") != ids:
        meta["point_ids"] = ids
        bodies.save_meta(feature, META, meta)


def indices_of(feature):
    """The geometry indices of the picked points (Manual; [] for Automatic), followed through
    edits of the sketch: deleting a point before them shifts the indices, the ids stay."""
    indices = [int(i) for i in feature.PointIndices]
    if not indices:
        return []
    ids = bodies.load_meta(feature, META).get("point_ids")
    sketch = feature.Sketch
    if not ids or sketch is None or len(ids) != len(indices):
        return indices
    try:
        where = {int(sketch.getGeometryId(i)): i for i in range(len(sketch.Geometry))}
    except Exception:
        return indices
    found = [where[g] for g in ids if g in where]
    if not found:
        raise SnapError(
            tr("The points picked for this Snap Fit are gone from {sketch}: edit the Snap Fit and "
            "pick points.", sketch=sketch.Label)
        )
    return found


def frames(sketch, options, indices=()):
    """[(origin, (ex, ey, ez))] of every snap fit (App.Vectors, design coordinates)."""
    points = chosen_points(sketch, indices)
    normal, x_axis = sketch_axes(sketch)
    n = (normal.x, normal.y, normal.z)
    x = (x_axis.x, x_axis.y, x_axis.z)
    angles = core.angles_for(options, len(points))
    out = []
    ref = None
    if options.get("rotation") == "aligned" and points:
        ref = options.get("align_point")
        if ref is None:
            c = V()
            for _i, p in points:
                c = c + p
            c = c * (1.0 / len(points))
            ref = (c.x, c.y, c.z)
    line = options.get("align_line") if options.get("rotation") == "aligned" else None
    for k, (_i, p) in enumerate(points):
        if ref is not None:
            if line:
                ref = core.nearest_on_line((p.x, p.y, p.z), line[0], line[1])
            try:
                x_k = core.aligned_x((p.x, p.y, p.z), ref, n, not options.get("align_inward"))
                axes = core.frame(n, x_k, options["angle"], options["flip"])
            except ValueError:
                axes = core.frame(n, x, options["angle"], options["flip"])
        else:
            axes = core.frame(n, x, angles[k], options["flip"])
        out.append((p, tuple(V(*a) for a in axes)))
    return out


# -- geometry --------------------------------------------------------------------------------
def _matrix(origin, axes):
    ex, ey, ez = axes
    return App.Matrix(
        ex.x,
        ey.x,
        ez.x,
        origin.x,
        ex.y,
        ey.y,
        ez.y,
        origin.y,
        ex.z,
        ey.z,
        ez.z,
        origin.z,
        0,
        0,
        0,
        1,
    )


def _placed(shape, origin, axes):
    shape.transformShape(_matrix(origin, axes), True)
    return shape


def local_box(origin, axes, box):
    import Part

    x0, x1, y0, y1, z0, z1 = box
    solid = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))
    return _placed(solid, origin, axes)


def ray_hit(shape, origin, direction, far=FAR):
    """(distance to where the ray enters the solid, length it runs inside it) or None."""
    import Part

    if shape is None or shape.isNull() or not shape.Solids:
        return None
    d = V(direction)
    d.normalize()
    seg = Part.LineSegment(origin, origin + d * far).toShape()
    try:
        inside = shape.common(seg)
    except Exception:
        return None
    best = None
    for edge in inside.Edges:
        ends = [v.Point for v in edge.Vertexes]
        if not ends:
            continue
        near = min((p - origin).dot(d) for p in ends)
        if best is None or near < best[0]:
            best = (max(0.0, near), edge.Length)
    return best


def hook_solid(origin, axes, options, base_len, margin, block=None):
    """The hook of one snap fit (design coordinates): the base block from `base_len` behind
    the parting plane (plus `margin` into the body; `block`: cut to a sloped or curved wall
    already), the beam and the catch."""
    import Part

    o = options
    parts = []
    x0, x1, y0, y1 = core.base_footprint(o)
    back = base_len + margin
    if block is not None:
        parts.append(block)
    elif back > 1e-6:
        parts.append(local_box(origin, axes, (x0, x1, y0, y1, -back, 0.0)))
    root, tip = core.beam_sections(o)
    wires = [Part.makePolygon([V(*p) for p in sec + [sec[0]]]) for sec in (root, tip)]
    beam = Part.makeLoft(wires, True, True)
    parts.append(_placed(beam, origin, axes))
    w = core.tip_width(o) / 2.0
    outline = core.catch_profile(o)
    pts = [V(x, -w, z) for x, z in outline]
    face = Part.Face(Part.makePolygon(pts + [pts[0]]))
    catch = face.extrude(V(0, 2.0 * w, 0))
    parts.append(_placed(catch, origin, axes))
    result = parts[0]
    for piece in parts[1:]:
        result = result.fuse(piece)
    try:
        result = merge_faces.refined(result)
    except Exception:
        pass
    return result


def _root_edges(shape, origin, axes, options, base_len):
    """The edges where the hook's base meets the body (local z = -base_len), front first
    left out when `with_front` is False."""
    ex, ey, ez = axes
    t = options["thickness"]
    w = options["width"] / 2.0
    tol = 1e-4 + 1e-6 * t
    found = {"front": [], "other": []}
    for edge in shape.Edges:
        pts = [v.Point for v in edge.Vertexes] + [
            edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        ]
        local = [((p - origin).dot(ex), (p - origin).dot(ey), (p - origin).dot(ez)) for p in pts]
        if any(abs(z + base_len) > tol for _x, _y, z in local):
            continue
        if any(x < -t - tol or x > tol or abs(y) > w + tol for x, y, _z in local):
            continue
        xm, ym, _zm = local[-1]
        on_rect = abs(xm) < tol or abs(xm + t) < tol or abs(abs(ym) - w) < tol
        if not on_rect:
            continue
        found["front" if abs(xm) < tol else "other"].append(edge)
    return found


def base_on_wall(shape, origin, axes, options, base_len, margin):
    """The base block cut to the wall it runs to (To Next) where that wall is sloped or
    curved, or None on one square to the hook (the block then ends flat in it): a flat end
    hung in the air on one side and came out through the wall on the other."""
    if options["extent"] != "to_next" or base_len < 1e-3 or margin < 1e-6:
        return None
    import Part

    ex, ey, ez = axes
    down = ez * -1.0
    x0, x1, y0, y1 = core.base_footprint(options)
    centre = origin + ex * (0.5 * (x0 + x1))

    def build(end):
        return local_box(origin, axes, (x0, x1, y0, y1, -end, 0.0))

    def foot(end):
        points = [
            origin + ex * x + ey * y + down * end
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
        ]
        return Part.Face(Part.makePolygon(points + [points[0]]))

    hit = ray_hit(shape, centre, down)
    if hit is None:
        return None
    block, end = plastic_walls.grown(
        shape,
        build,
        foot,
        base_len + margin,
        centre,
        down,
        (hit[0], hit[0] + hit[1]),
        centre + down * (0.5 * min(base_len, 0.01)),
    )
    return block if end is not None else None


def _wall_edges(shape, old, origin, axes, options):
    """_root_edges on a sloped or curved wall: the edges of the hook's base on the inside of
    the part `old` it was joined to."""
    import Part

    ex, ey, ez = axes
    t = options["thickness"]
    w = options["width"] / 2.0
    tol = 1e-4 + 1e-6 * t
    found = {"front": [], "other": []}
    for edge in shape.Edges:
        span = edge.LastParameter - edge.FirstParameter
        points = [edge.valueAt(edge.FirstParameter + k * span) for k in (0.0, 0.5, 1.0)]
        local = [((p - origin).dot(ex), (p - origin).dot(ey), (p - origin).dot(ez)) for p in points]
        if any(z > -1e-3 for _x, _y, z in local):
            continue
        if any(x < -t - tol or x > tol or abs(y) > w + tol for x, y, _z in local):
            continue
        front = all(abs(x) < tol for x, _y, _z in local)
        back = all(abs(x + t) < tol for x, _y, _z in local)
        side = all(abs(abs(y) - w) < tol for _x, y, _z in local)
        if not (front or back or side):
            continue
        if old.distToShape(Part.Vertex(points[1]))[0] > 1e-4:
            continue
        found["front" if front else "other"].append(edge)
    return found


def fillet_roots(shape, hooks, options, old=None):
    """The base fillet on every hook's root edges (all round; else away from the catch
    side). Returns (shape, note)."""
    r = options["fillet"]
    if r <= 1e-6:
        return shape, ""
    edges_all, edges_back = [], []
    for origin, axes, base_len, on_wall in hooks:
        if on_wall:
            found = _wall_edges(shape, old, origin, axes, options)
        else:
            found = _root_edges(shape, origin, axes, options, base_len)
        edges_all += found["front"] + found["other"]
        edges_back += found["other"]
    for edges in (edges_all, edges_back):
        if not edges:
            continue
        try:
            out = shape.makeFillet(r, edges)
            if out.isValid() and out.Solids:
                return out, ""
        except Exception:
            continue
    return shape, tr("the base fillet ({radius} mm) could not be made there: try a smaller radius", radius="%.2f" % (r),)


def groove_tool(origin, axes, options):
    return local_box(origin, axes, core.groove_box(options))


def loop_solid(origin, axes, options, reach):
    frame_box, opening = core.loop_boxes(options, reach)
    return local_box(origin, axes, frame_box).cut(local_box(origin, axes, opening))


def loop_on_floor(shape, origin, axes, options, reach):
    """loop_solid down to the floor under it, also where that floor is sloped or curved: the
    loop then goes on through it, its part inside and below the floor taken off."""
    ez = axes[2]
    frame_box, opening = core.loop_boxes(options, reach)
    x0, x1, y0, y1, _z0, z1 = frame_box
    loop = loop_solid(origin, axes, options, reach)
    if abs(z1 - reach) > 1e-6:
        return loop  # (no floor under it that far down)
    import Part

    foot = Part.Face(
        Part.makePolygon(
            [
                origin + axes[0] * x + axes[1] * y + ez * z1
                for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))
            ]
        )
    )
    middle = origin + axes[0] * (0.5 * (x0 + x1))
    start_z = core.ledge_z(options) - 0.5 * options["loop_thickness"]
    hit = ray_hit(shape, middle + ez * start_z, ez)
    if hit is None:
        return loop
    hit = (start_z + hit[0], start_z + hit[0] + hit[1])
    end = plastic_walls.deep_enough(shape, lambda s: foot_at(foot, ez, s - z1), z1, middle, ez, hit)
    if end is None:
        return loop
    piece = plastic_walls.cut_to_wall(
        shape, loop_solid(origin, axes, options, end), middle + ez * start_z
    )
    return piece if piece is not None else loop


def foot_at(foot, direction, distance):
    moved = foot.copy()
    moved.translate(direction * distance)
    return moved


def loop_reach(origin, axes, options, shape):
    """Where the loop meets the loop body: the local z the frame runs down to (a little into
    the body), or None when nothing lies below it."""
    c = options["clearance"]
    t = options["loop_thickness"]
    ex, ey, ez = axes
    start_z = core.ledge_z(options)
    best = None
    for y in (-(options["width"] / 2.0 + c + 0.5 * t), options["width"] / 2.0 + c + 0.5 * t):
        start = origin + ex * (c + 0.5 * t) + ey * y + ez * start_z
        hit = ray_hit(shape, start, ez)
        if hit is None:
            return None
        reach = start_z + hit[0] + min(0.5 * t, 0.5 * hit[1])
        best = reach if best is None else max(best, reach)
    return best


# -- options on a feature -------------------------------------------------------------------------
def options_of(obj):
    meta = bodies.load_meta(obj, META)
    out = core.defaults()
    for prop, key, kind, _doc in PROPS:
        if prop not in obj.PropertiesList:
            continue
        value = getattr(obj, prop)
        if isinstance(kind, dict):
            titles = {v: k for k, v in kind.items()}
            out[key] = titles.get(value, out[key])
        elif kind in ("length", "angle"):
            out[key] = float(value.Value if hasattr(value, "Value") else value)
        else:
            out[key] = bool(value)
    out["angles"] = list(getattr(obj, "Angles", []) or [])
    out["linked"] = list(meta.get("linked", out["linked"]))
    if meta.get("align_point") is not None:
        out["align_point"] = tuple(meta["align_point"])
    if meta.get("align_line"):
        out["align_line"] = [tuple(q) for q in meta["align_line"]]
    out["align_inward"] = bool(meta.get("align_inward", False))
    return out


def _set(obj, prop, value):
    try:
        current = getattr(obj, prop)
        current = current.Value if hasattr(current, "Value") else current
        if current == value:
            return
    except Exception:
        pass
    setattr(obj, prop, value)


def write_options(obj, options):
    for prop, key, kind, _doc in PROPS:
        if key not in options:
            continue
        value = options[key]
        if isinstance(kind, dict):
            _set(obj, prop, kind[value])
        elif kind in ("length", "angle"):
            _set(obj, prop, float(value))
        else:
            _set(obj, prop, bool(value))
    angles = [float(a) for a in options.get("angles", [])]
    if list(obj.Angles) != angles:
        obj.Angles = angles
    meta = bodies.load_meta(obj, META)
    meta["linked"] = list(options.get("linked", []))
    meta["align_point"] = list(options["align_point"]) if options.get("align_point") else None
    line = options.get("align_line")
    meta["align_line"] = [list(q) for q in line] if line else None
    meta["align_inward"] = bool(options.get("align_inward", False))
    bodies.save_meta(obj, META, meta)


def rule_of(body):
    try:
        return plastic.rule_for_body(body)
    except Exception:
        return None


def assigned_rule(body):
    """The rule the body's component has, or None. A finished step follows only that one: with
    none assigned it followed the default rule of whoever opened the design, and changed shape
    when another was set as default (2026-12-22; Boss and Rest did not)."""
    try:
        return plastic.rule_for_body(body, fallback=False)
    except Exception:
        return None


def current_options(obj):
    """The feature's options with the rule-linked values from its component's rule."""
    options = options_of(obj)
    rule = assigned_rule(bodies.body_of(obj))
    return options if rule is None else core.follow_rule(options, rule)


def _and_note(note, more):
    return tjoin("; ", [note, more]) if note else more


def notes_in(note):
    """The notes a step's warning holds (a design keeps them in English, "; " between them), for people."""
    return [known_text(one) for one in note.split("; ") if one]


def _note(obj, text):
    try:
        if WARNING not in obj.PropertiesList:
            if not text:
                return
            obj.addProperty(
                "App::PropertyString", WARNING, "Fission180", "Timeline warning", 4 | 16
            )
        if getattr(obj, WARNING) != text:
            setattr(obj, WARNING, text)
    except Exception:
        pass


def assign_shape(obj, shape):
    """Give a step its solid (body coordinates, placement built in). FreeCAD puts the step's
    own Placement on the shape it is given during a recompute (a step after a primitive
    carries the primitive's), so the geometry goes in moved back by it."""
    out = bodies.baked(shape)
    place = obj.Placement
    if not place.isIdentity():
        out.transformShape(place.inverse().toMatrix(), True)
        out.Placement = place
    obj.Shape = out


def follower_execute(proxy, obj):
    """modify_bodies._Follower.execute with the shape put in as assign_shape does."""
    base = obj.BaseFeature
    body = bodies.body_of(obj)
    label = body.Label if body is not None else tr("this body", about="in place of a body's name")
    if base is None or base.Shape.isNull() or not base.Shape.Solids:
        bodies.pass_through(obj)
        raise modify_bodies.FollowerError(tr("{label} has no solid here for the step to act on.", label=label))
    lead = modify_bodies.lead_of(obj)
    if lead is None or getattr(obj, "Suppressed", False):
        assign_shape(obj, base.Shape)
        return
    try:
        shape = proxy.build(obj, lead, bodies.baked(base.Shape))
    except Exception as exc:
        bodies.pass_through(obj)
        raise modify_bodies.FollowerError(
            tr("{lead} cannot be applied to {label}: {error}", lead=lead.Label, label=label, error=str(exc))
        )
    if bool(getattr(obj, "Refine", True)):
        try:
            shape = merge_faces.refined(shape)
        except Exception:
            pass
    assign_shape(obj, shape)


class SnapFitFeature:
    """The Snap Fit step (in the hook body). Saved documents store
    "fission180.plastic_snap.SnapFitFeature": keep the name stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Snap Fit", doc)
                return True
            return False

        add("App::PropertyLinkGlobal", "Sketch", "The sketch with the points")  # no-tr
        add("App::PropertyIntegerList", "PointIndices", "Manual: the picked points")  # no-tr
        add("App::PropertyFloatList", "Angles", "Independent: an angle per snap fit")  # no-tr
        defaults = core.defaults()
        for prop, key, kind, doc in PROPS:
            if isinstance(kind, dict):
                if add("App::PropertyEnumeration", prop, doc):
                    setattr(obj, prop, list(kind.values()))
                    setattr(obj, prop, kind[defaults[key]])
            elif kind == "length":
                if add("App::PropertyLength", prop, doc):
                    setattr(obj, prop, defaults[key])
            elif kind == "angle":
                if add("App::PropertyAngle", prop, doc):
                    setattr(obj, prop, defaults[key])
            elif add("App::PropertyBool", prop, doc):
                setattr(obj, prop, defaults[key])
        if add("App::PropertyBool", "Refine", "Merge coplanar faces, like Fusion"):  # no-tr
            obj.Refine = True
        bodies.mark(obj, KIND)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            bodies.pass_through(obj)
            raise SnapError(tr("A Snap Fit needs a part to hold the hook: make the part first."))
        try:
            options = current_options(obj)
            sync_linked(obj, options)
            shape, note = build_hooks(obj, options, base)
        except Exception:
            bodies.pass_through(obj)
            raise
        _note(obj, note)
        assign_shape(obj, shape)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def sync_linked(obj, options):
    """Rule-linked values shown in the feature's properties follow the rule."""
    for key in options.get("linked", []):
        prop = PROP_OF.get(key)
        if prop is None:
            continue
        try:
            current = getattr(obj, prop)
            current = float(current.Value if hasattr(current, "Value") else current)
            if abs(current - options[key]) > 1e-9:
                setattr(obj, prop, options[key])
        except Exception:
            pass


def build_hooks(obj, options, base):
    """(the hook body's new solid in body coordinates, note)."""
    problems = core.validate(options)
    if problems:
        raise SnapError(problems[0])
    sketch = obj.Sketch
    if sketch is None or not bodies.alive(sketch):
        raise SnapError(tr("The Snap Fit's sketch is gone: edit the Snap Fit and pick a sketch."))
    placed = frames(sketch, options, indices_of(obj))
    if not placed:
        raise SnapError(tr("The sketch has no points: add sketch points where the snap fits go."))
    body = bodies.body_of(obj)
    shape = bodies.global_shape(base)
    if not options["hook"]:
        return base.Shape.copy(), ""
    hooks = []
    tools = []
    skipped = []
    first_error = None
    for k, (origin, axes) in enumerate(placed):
        try:
            base_len, margin = hook_base(shape, origin, axes, options, k)
        except SnapError as exc:
            # no part behind this point: skipped (the other points still get their hooks)
            skipped.append(k)
            first_error = first_error or exc
            continue
        block = base_on_wall(shape, origin, axes, options, base_len, margin)
        tools.append(hook_solid(origin, axes, options, base_len, margin, block))
        hooks.append((origin, axes, base_len, block is not None))
    _set_skipped(obj, skipped)
    if not tools:
        raise first_error
    result = shape
    for tool in tools:
        result = result.fuse(tool)
    try:
        result = merge_faces.refined(result)
    except Exception:
        pass
    result, note = fillet_roots(result, hooks, options, shape)
    if not result.Solids:
        raise SnapError(tr("The hooks could not be joined to the part."))
    if len(result.Solids) > len(shape.Solids):
        note = _and_note(note, tr("a hook does not touch the part"))
    if skipped:
        which = ", ".join(str(k + 1) for k in skipped)
        note = _and_note(
            note,
            trn(
                "snap fit {which} left out: no part behind its point",
                "snap fit {which} left out: no part behind their point",
                len(skipped),
                which=which,
            ),
        )
    out = bodies.to_local(result, body)
    if getattr(obj, "Refine", True):
        try:
            out = merge_faces.refined(out)
        except Exception:
            pass
    return out, note


SKIPPED = "Fission180Skipped"


def _set_skipped(obj, skipped):
    """Keep which snap fits (their order among the points) have no hook, so the other body
    gets no groove or loop for them either."""
    try:
        if SKIPPED not in obj.PropertiesList:
            if not skipped:
                return
            obj.addProperty(
                "App::PropertyIntegerList", SKIPPED, "Fission180", "Snap fits left out", 4 | 16
            )
        if list(getattr(obj, SKIPPED)) != list(skipped):
            setattr(obj, SKIPPED, list(skipped))
    except Exception:
        pass


def skipped_of(lead):
    try:
        return set(getattr(lead, SKIPPED, []) or [])
    except Exception:
        return set()


def hook_base(shape, origin, axes, options, k=0):
    """(length of the hook's base behind the parting plane, overlap into the body)."""
    ex, ey, ez = axes
    centre = origin - ex * (0.5 * options["thickness"])
    if options["extent"] == "distance":
        return options["extent_distance"], 0.0
    hit = ray_hit(shape, centre + ez * 1e-3, ez * -1.0)
    if hit is None:
        raise SnapError(
            tr("Snap fit {number}: no part behind the sketch point to hold the hook. Put the point "
            "against the hook body, or use Flip or a Distance extent.", number=k + 1)
        )
    distance, inside = hit
    distance = max(0.0, distance - 1e-3)
    margin = min(0.5 * options["thickness"], 0.5 * inside)
    return distance, margin


# -- the follower in the other body --------------------------------------------------------------
class SnapGrooveFollower(modify_bodies._Follower):
    """The groove, slot or loop a Snap Fit makes in the other body. Saved documents store
    "fission180.plastic_snap.SnapGrooveFollower": keep the name stable."""

    KIND = FOLLOWER_KIND

    @stood.step
    def execute(self, obj):
        follower_execute(self, obj)

    def build(self, obj, lead, base_shape):
        options = current_options(lead)
        problems = core.validate(options)
        if problems:
            raise SnapError(problems[0])
        if not options["groove"]:
            modify_bodies._set_note(obj, "")
            return base_shape
        body = bodies.body_of(obj)
        place = stood.place_of(body) if body is not None else App.Placement()
        shape = bodies.baked(base_shape)
        if not place.isIdentity():
            shape.transformShape(place.toMatrix(), True)
        result, note = other_side(lead, options, shape)
        modify_bodies._set_note(obj, note)
        if not place.isIdentity():
            result = result.copy()
            result.transformShape(place.inverse().toMatrix(), True)
        return result


HOLDS = 0.5  # of the catch's depth has to be in the wall


def _to_the_wall(tool, shape, origin, way):
    """mm from the beam's catch side to where the other body begins, along the catch."""
    points = [v.Point for v in tool.common(shape).Vertexes]
    return max(0.0, min((p - origin).dot(way) for p in points)) if points else 0.0


def other_side(lead, options, shape):
    """(the other body's solid with the grooves cut / loops joined, design coordinates; note)."""
    placed = list(enumerate(frames(lead.Sketch, options, indices_of(lead))))
    if options["hook"]:
        skipped = skipped_of(lead)
        placed = [(k, frame) for k, frame in placed if k not in skipped]
    result = shape
    missed, loose = 0, []
    for k, (origin, axes) in placed:
        if options["type"] == "loop":
            reach = loop_reach(origin, axes, options, shape)
            if reach is None:
                missed += 1
                continue
            result = result.fuse(loop_on_floor(shape, origin, axes, options, reach))
        else:
            tool = groove_tool(origin, axes, options)
            if tool.common(shape).Volume < 1e-9:
                missed += 1
                continue
            if options["type"] == "parallel" and options["hook"]:
                gap = _to_the_wall(tool, shape, origin, axes[0])
                if options["catch_depth"] - gap < HOLDS * options["catch_depth"]:
                    loose.append((k, gap))
            result = result.cut(tool)
    result = room_for_fillets(lead, placed, options, result)
    try:
        result = merge_faces.refined(result)
    except Exception:
        pass
    note = ""
    if missed:
        if options["type"] == "loop":
            note = tr(
                "{missed} of {count} snap fits found nothing of this body to stand the loop on",
                missed=missed,
                count=len(placed),
            )
        else:
            note = tr(
                "{missed} of {count} snap fits found nothing of this body to cut the groove in",
                missed=missed,
                count=len(placed),
            )
    if loose:
        # (a lid whose catches only touched the wall: "4 grooves in Box", and it fell off, 2026-12-23)
        gap = max(g for _k, g in loose)
        note = _and_note(
            note,
            tr(
                "the catch of snap fit {which} does not hold: it reaches {reach} mm into the wall, not its {depth}. "
                "Move the point {move} mm toward the wall (a point is the middle of the beam's catch side)",
                which=", ".join(str(k + 1) for k, _g in loose),
                reach="%.3g" % (round(max(0.0, options["catch_depth"] - gap), 3) + 0.0),
                depth="%.3g" % options["catch_depth"],
                move="%.3g" % (gap - options["clearance"]),
            ),
        )
    clashes = hooks_into(placed, options, result) if options["hook"] else []
    if clashes:
        # research 2.4 (G): a beam longer than the room it has is warned about
        note = _and_note(
            note,
            tr(
                "the hook of snap fit {which} runs into this body: shorten Beam Length or move the point",
                which=", ".join(str(k + 1) for k in clashes),
            ),
        )
    return result, note


CLASH = 1e-3  # mm3: less is the two touching


def room_for_fillets(lead, placed, options, shape):
    """`shape` (the other body) with a round taken off its rim where a hook's base fillet
    would stand in it, the clearance kept, as the Lip does with its Root Radius: the default
    snap fit stood 1 mm deep in the top of the wall it runs along, so the two parts could not
    close (2026-12-22)."""
    if not options["hook"] or options["fillet"] <= 1e-6:
        return shape
    try:
        base = bodies.global_shape(lead.BaseFeature)
        hooks = bodies.global_shape(lead)
    except Exception:
        return shape
    result = shape
    for k, (origin, axes) in placed:
        try:
            base_len = hook_base(base, origin, axes, options, k)[0]
            if base_len >= options["fillet"]:
                continue  # (the fillet stays behind the parting plane)
            room = fillet_room(origin, axes, options, base_len)
            if hooks.common(room).common(result).Volume > CLASH:
                result = result.cut(room)
        except Exception as exc:
            log("snap fit: no room made for a base fillet: %s" % exc)
    return result


def fillet_room(origin, axes, options, base_len):
    """The room the base fillet of a hook needs round its root, a clearance bigger."""
    r = options["fillet"]
    c = options["clearance"]
    x0, x1, y0, y1 = core.base_footprint(options)
    foot = local_box(origin, axes, (x0, x1, y0, y1, -base_len - r, -base_len + 2.0 * r))
    x0, x1, y0, y1 = x0 - c, x1 + c, y0 - c, y1 + c
    wide = 3.0 * r + 1.0
    plate = (x0 - wide, x1 + wide, y0 - wide, y1 + wide, -base_len - wide, -base_len)
    column = local_box(origin, axes, (x0, x1, y0, y1, -base_len - r, -base_len + wide))
    joined = local_box(origin, axes, plate).fuse(column)
    ez = axes[2]
    roots = []
    for edge in joined.Edges:
        if edge.Length > max(x1 - x0, y1 - y0) + 1e-6:
            continue
        if all(abs((v.Point - origin).dot(ez) + base_len) < 1e-6 for v in edge.Vertexes):
            roots.append(edge)
    rounded = joined.makeFillet(r, roots)
    above = local_box(origin, axes, (x0, x1, y0, y1, -base_len + r, -base_len + wide + 1.0))
    return rounded.cut([local_box(origin, axes, plate), above, foot])


def hooks_into(placed, options, shape):
    """[k] of the snap fits whose beam or catch overlaps `shape` (the other body with its
    grooves / loops): a beam longer than the room it has, a panel thicker than the catch's
    reach, a point on top of a wall."""
    out = []
    for k, (origin, axes) in placed:
        try:
            if hook_solid(origin, axes, options, 0.0, 0.0).common(shape).Volume > CLASH:
                out.append(k)
        except Exception:
            continue
    return out


def _before(lead, body):
    """`body`, or the step before `lead`'s follower in it (the body without its groove)."""
    if lead is None:
        return body
    follower = modify_bodies.follower_in(lead, body)
    if follower is not None and follower.BaseFeature is not None:
        return follower.BaseFeature
    return body


def find_groove_body(doc, hook_body, sketch, options, indices=(), lead=None):
    """The body the grooves / loops go in: the one the first groove box cuts most (parallel,
    perpendicular) or the first one under the loop (Hook and Loop); None when none. A body
    that already has `lead`'s groove is looked at as it was before it."""
    placed = frames(sketch, options, indices)
    if not placed:
        return None
    origin, axes = placed[0]
    best, best_value = None, 0.0
    for body in bodies.solid_bodies(doc):
        if body is hook_body:
            continue
        try:
            shape = bodies.global_shape(_before(lead, body))
        except Exception:
            continue
        if shape.isNull() or not shape.Solids:
            continue
        if options["type"] == "loop":
            reach = loop_reach(origin, axes, options, shape)
            value = 1.0 / (1.0 + reach) if reach is not None else 0.0
        else:
            try:
                value = groove_tool(origin, axes, options).common(shape).Volume
            except Exception:
                value = 0.0
        if value > best_value + 1e-12:
            best, best_value = body, value
    return best


def find_hook_body(doc, sketch, options, indices=()):
    """The body behind the first sketch point (on the hook side of the sketch plane)."""
    placed = frames(sketch, options, indices)
    if not placed:
        return None
    origin, axes = placed[0]
    ex, ey, ez = axes
    # from the parting plane itself: a start a hair on the other side would begin inside a
    # body touching the plane from there (a panel under a lid) and take it for the hook's
    centre = origin - ex * (0.5 * options["thickness"])
    best, best_d = None, None
    for body in bodies.solid_bodies(doc):
        try:
            hit = ray_hit(bodies.global_shape(body), centre, ez * -1.0)
        except Exception:
            hit = None
        if hit is not None and (best_d is None or hit[0] < best_d):
            best, best_d = body, hit[0]
    return best


# -- making and editing --------------------------------------------------------------------------
def is_snap_fit(obj):
    try:
        return (
            obj is not None and getattr(obj, "Fission180Type", "") == KIND and obj.TypeId == FP_TYPE
        )
    except Exception:
        return False


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .plastic_snap_ui import ViewProviderSnapFit

        ViewProviderSnapFit(obj.ViewObject)
    except Exception:
        pass


def _hide_sketch(sketch):
    if not App.GuiUp:
        return
    try:
        sketch.ViewObject.Visibility = False
    except Exception:
        pass


def _unlink_given(opts, given):
    """Values given for rule-linked fields end their link (a typed value), unless the caller
    passes "linked" itself."""
    if not given or "linked" in given:
        return opts
    for key in given:
        if key in core.RULE_FIELDS:
            opts = core.unlink(opts, key)
    return opts


def make(sketch, options=None, indices=(), hook_body=None, groove_body=None, name="SnapFit"):
    """A new Snap Fit at the sketch's points (all, or `indices`). The hook body and the other
    body are found when not given. Not recomputed. Returns the lead feature."""
    if sketch is None:
        raise SnapError(tr("Pick a sketch with points on the parting plane."))
    doc = sketch.Document
    if hook_body is None:
        rule = rule_of(bodies.body_of(sketch))
    else:
        rule = rule_of(hook_body)
    opts = core.defaults(rule)
    opts.update(options or {})
    opts = _unlink_given(opts, options)
    problems = core.validate(opts)
    if problems:
        raise SnapError(problems[0])
    if not chosen_points(sketch, indices):
        raise SnapError(tr("The sketch has no points: add sketch points where the snap fits go."))
    if hook_body is None:
        hook_body = find_hook_body(doc, sketch, opts, indices)
    if hook_body is None:
        raise SnapError(
            tr("No body lies behind the first point to hold the hook: put the sketch on the "
            "parting plane against the hook body (or use Flip).")
        )
    feature = bodies.insert_after_tip(hook_body, FP_TYPE, name)
    SnapFitFeature(feature)
    _attach_view_provider(feature)
    feature.Sketch = sketch
    feature.PointIndices = [int(i) for i in indices]
    write_options(feature, opts)
    remember_points(feature, sketch, list(indices))
    _hide_sketch(sketch)
    set_other_body(feature, groove_body, opts)
    log("snap fit '%s' made in %s" % (feature.Label, hook_body.Label))
    return feature


def set_other_body(feature, groove_body, options=None):
    """Make the follower in the other body (found when None); returns that body or None."""
    options = options or options_of(feature)
    hook_body = bodies.body_of(feature)
    if groove_body is None and options.get("groove", True):
        groove_body = find_groove_body(
            feature.Document,
            hook_body,
            feature.Sketch,
            options,
            indices_of(feature),
            lead=feature,
        )
    members = [(groove_body, None)] if groove_body is not None and options.get("groove") else []
    modify_bodies.sync(feature, members, SnapGrooveFollower, feature.Name + "Groove", as_it_stood=False)
    return groove_body


def other_body(feature):
    followers = modify_bodies.followers_of(feature)
    return bodies.body_of(followers[0]) if followers else None


def update(feature, sketch=None, options=None, indices=None, groove_body=False):
    """Change an existing Snap Fit (only what is given). groove_body False: keep the other
    body; None: find it again; a body: that one."""
    if sketch is not None:
        feature.Sketch = sketch
    if indices is not None:
        feature.PointIndices = [int(i) for i in indices]
    if sketch is not None or indices is not None:
        remember_points(feature, feature.Sketch, list(feature.PointIndices))
    merged = options_of(feature)
    merged.update(options or {})
    merged = _unlink_given(merged, options)
    problems = core.validate(merged)
    if problems:
        raise SnapError(problems[0])
    write_options(feature, merged)
    if groove_body is False:
        groove_body = other_body(feature)
        if groove_body is None and merged.get("groove"):
            groove_body = None
    set_other_body(feature, groove_body, merged)
    return feature


def read(feature):
    """(sketch, point indices, options, other body) of an existing Snap Fit."""
    try:
        indices = indices_of(feature)
    except SnapError:
        indices = []
    return feature.Sketch, indices, options_of(feature), other_body(feature)


def remove(feature):
    modify_bodies.remove_all(feature)
    bodies.remove_step(feature)
