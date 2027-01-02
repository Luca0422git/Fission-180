# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pattern Compute Option "Adjust", and patterns of an extrude that changed several bodies
(no Qt: pattern.py's feature, the dialogs and the golden-model builder use it).

Fusion's Compute Option (Rectangular / Circular / Path Pattern, Mirror):
  Optimized  identical copies, fastest (Fusion copies the feature's faces)
  Identical  identical copies (the feature's result copied)
  Adjust     every copy is computed again where it lands, "almost as if it were a separate
             feature" (Autodesk Community, Jeff Strater): an extrude To Object ends on the
             object at every copy, a cut Through All goes through the part where the copy is
Fission 180 builds Optimized and Identical alike (the copies are the feature's tool, moved).
Adjust runs the feature again for every copy, the object it goes to left where it is:
  * an extrude: its profile moved to the copy, the same extent (Distance, To Object, All)
    (extrude_prism.build, the code of Fission 180's own extrude);
  * a hole with Extents To: as deep as that face or plane is from where the copy starts
    (hole_at; its head and its tip keep their size);
  * a revolve with Type To: turned as far as that object is from where the copy starts;
  * a plain fillet or an equal chamfer picked with one of those: put on the copy's own edges,
    where the copy really ends (_blends).
What ends nowhere else at another place (a hole of a set depth, one through all, a full revolve, a
hole with a modeled or tapered thread) has nothing to adjust: its copies stay identical.

A pattern of a multi-body extrude: the extrude is one step that changed several bodies
(its hidden follower steps cut the other bodies, extrude_bodies.py). Fusion repeats that
change in every body, so the pattern gets a PatternFollower (modify_bodies.py) in each
body the extrude cut: it cuts the copies of the extrusion from that body too.
"""

import FreeCAD as App
import Part

from . import bodies, modify_bodies
from . import merge_faces, stood
from .i18n import tr

PLANES = ("App::Plane", "PartDesign::Plane")
COMPUTE = ("optimized", "identical", "adjust")
COMPUTE_LABELS = {"optimized": "Optimized", "identical": "Identical", "adjust": "Adjust"}


class AdjustError(ValueError):
    """A copy cannot be computed where it lands; the message says which and why."""


# -- reading an extrude ------------------------------------------------------------------------
def _ref_shape(obj, sub):
    """The shape an extrude goes to (a face, a plane, a body), in its body's coordinates."""
    if obj is None:
        return None
    if obj.TypeId in PLANES:
        # (an origin plane has no shape, a construction plane an endless one the kernel cannot
        # cut a copy at: "Cannot create polygon...") a big square in its plane
        place = obj.Placement
        normal = place.Rotation.multVec(App.Vector(0, 0, 1))
        return Part.Plane(place.Base, normal).toShape(-1e4, 1e4, -1e4, 1e4)
    if sub:
        try:
            return obj.getSubObject(sub)
        except Exception:
            return None
    shape = getattr(obj, "Shape", None)
    if shape is not None and not shape.isNull():
        return shape
    try:  # an origin plane has no shape: a big square in its plane
        place = obj.Placement
        normal = place.Rotation.multVec(App.Vector(0, 0, 1))
        return Part.Plane(place.Base, normal).toShape(-1e3, 1e3, -1e3, 1e3)
    except Exception:
        return None


def _link_shape(link):
    if not link or link[0] is None:
        return None
    subs = list(link[1]) if len(link) > 1 and link[1] else [""]
    return _ref_shape(link[0], subs[0] if subs else "")


def _up_to_shape(value):
    """FreeCAD's UpToShape list [(obj, [faces])] as one compound of faces."""
    faces = []
    for item in value or []:
        obj, subs = item[0], list(item[1]) if len(item) > 1 else []
        for sub in subs or [""]:
            shape = _ref_shape(obj, sub)
            if shape is not None and not shape.isNull():
                faces += list(shape.Faces)
    if not faces:
        return None
    return faces[0] if len(faces) == 1 else Part.makeCompound(faces)


NATIVE_TYPES = {
    "Length": "Length",
    "UpToLast": "UpToLast",
    "ThroughAll": "ThroughAll",
    "UpToFace": "UpToFace",
    "UpToShape": "UpToFace",
}


def extrude_spec(feature):
    """(faces, wires, normal, spec, how) to build `feature`'s extrusion again, in its body's
    coordinates; how is "add" or "cut". None when it is no extrude Fission 180 can run again."""
    from . import extrude

    try:
        if extrude.is_intersect(feature):
            return _own_spec(feature)
        if feature.TypeId in ("PartDesign::Pad", "PartDesign::Pocket"):
            return _native_spec(feature)
    except Exception:
        return None
    return None


def _own_spec(feature):
    from . import extrude

    operation = getattr(feature, "Operation", "Intersect")
    if operation not in ("Join", "Cut"):
        return None
    thin = bool(getattr(feature, "Thin", False))
    faces, curves = [], []
    for linked, subs in feature.Profiles:
        for sub in subs or [""]:
            faces += extrude.local_faces(linked, sub)
            if thin:
                curves += extrude.local_curves(linked, sub)
    wires = extrude.chain_wires(curves)
    profiles = [(linked, (subs or [""])[0]) for linked, subs in feature.Profiles]
    normal = extrude._profile_normal_in_body(profiles, feature)
    spec = {
        "side_type": feature.SideType,
        "reversed": feature.Reversed,
        "start_offset": feature.StartOffset.Value,
        "type": feature.Type,
        "length": feature.Length.Value,
        "taper": feature.TaperAngle.Value,
        "target": _link_shape(feature.UpToFace),
        "type2": feature.Type2,
        "length2": feature.Length2.Value,
        "taper2": feature.TaperAngle2.Value,
        "target2": _link_shape(feature.UpToFace2),
        "holes": extrude.hole_rule(feature),
    }
    if thin:
        names = {v: k for k, v in extrude.WALL_NAMES.items()}
        spec["thin"] = {
            "location": names.get(feature.WallLocation, "side1"),
            "thickness": feature.WallThickness.Value,
            "location2": names.get(feature.WallLocation2, "side1"),
            "thickness2": feature.WallThickness2.Value,
        }
        if feature.SideType != "Two sides":
            spec["thin"]["location2"] = spec["thin"]["location"]
            spec["thin"]["thickness2"] = spec["thin"]["thickness"]
    return faces, wires, normal, spec, ("cut" if operation == "Cut" else "add")


def _native_spec(feature):
    from . import extrude

    if getattr(feature, "UseCustomVector", False):
        return None
    link = feature.Profile
    if not link or link[0] is None:
        return None
    obj, subs = link[0], list(link[1]) if link[1] else [""]
    faces = []
    for sub in subs or [""]:
        faces += extrude.local_faces(obj, sub)
    if not faces:
        return None
    sides = [("Type", "UpToFace", "UpToShape")]
    if feature.SideType == "Two sides":
        sides.append(("Type2", "UpToFace2", "UpToShape2"))
    # (FreeCAD's Pad / Pocket taper holes with the outline: "same as outer")
    spec = {"side_type": feature.SideType, "reversed": bool(feature.Reversed), "holes": "outer"}
    for i, (type_prop, face_prop, shape_prop) in enumerate(sides):
        method = NATIVE_TYPES.get(getattr(feature, type_prop))
        if method is None:
            return None  # UpToFirst: nothing to adjust Fission 180 can run again
        suffix = "" if i == 0 else "2"
        target = None
        if getattr(feature, type_prop) == "UpToFace":
            target = _link_shape(getattr(feature, face_prop))
        elif getattr(feature, type_prop) == "UpToShape":
            target = _up_to_shape(getattr(feature, shape_prop))
        if method == "UpToFace" and target is None:
            return None
        spec["type" + suffix] = method
        spec["length" + suffix] = getattr(feature, "Length" + suffix).Value
        spec["taper" + suffix] = getattr(feature, "TaperAngle" + suffix).Value
        spec["target" + suffix] = target
    normal = extrude._native_normal(feature)
    if feature.SideType == "One side" and spec["type"] == "UpToFace":
        # (FreeCAD goes to the face whatever Reversed says: the way its solid lies)
        from . import pattern

        way = pattern.add_sub_shape(feature).CenterOfGravity - faces[0].CenterOfMass
        spec["reversed"] = way.dot(App.Vector(normal)) < 0
    how = "cut" if feature.TypeId == "PartDesign::Pocket" else "add"
    return faces, [], normal, spec, how


# -- one copy, built again ---------------------------------------------------------------------
def _move_shape(shape, move):
    if isinstance(move, tuple):
        _tag, point, normal = move
        return shape.mirror(point, normal)
    out = shape.copy()
    out.transformShape(move.toMatrix())
    return out


def _move_vector(vector, move):
    if isinstance(move, tuple):
        _tag, _point, normal = move
        n = App.Vector(normal).normalize()
        return vector - n * (2.0 * vector.dot(n))
    return move.Rotation.multVec(vector)


def adjusted_tool(spec_tuple, move, reach):
    """The extrusion of one copy: the profile moved by `move`, the extent worked out again
    where the copy is (reach: the part it may run into). Raises AdjustError."""
    from . import extrude_prism as prism

    faces, wires, normal, spec, _how = spec_tuple
    moved = [_move_shape(f, move) for f in faces]
    moved_wires = [_move_shape(w, move) for w in wires]
    direction = _move_vector(App.Vector(normal), move)
    try:
        return prism.build(moved, direction, spec, reach=reach, wires=moved_wires)
    except prism.PrismError as exc:
        raise AdjustError(str(exc))
    except Exception as exc:
        raise AdjustError(str(exc) or tr("the geometry kernel failed"))


# -- a hole to a face, a revolve to an object ---------------------------------------------------
def _hole_spec(feature):
    """(tool, [(centre, direction)], depth, how far its head goes, radius, target) of a hole with
    Extents To, in its body's coordinates (the target: the pick); None for another hole."""
    import math

    from . import hole, pattern

    if not hole.is_hole(feature) or hole.goes_through(feature):
        return None
    options = hole.read(feature)
    if options["extent"] != "to" or options["tap_type"] == "taper":
        return None
    if options["tap_type"] == "tapped" and options.get("modeled"):
        return None  # (its thread cannot be stretched)
    radius = feature.Diameter.Value / 2.0
    head = 0.0
    if options["hole_type"] == "counterbore":
        head = options["cbore_depth"]
    elif options["hole_type"] == "countersink":
        wider = options["csink_diameter"] / 2.0 - radius
        head = wider / math.tan(math.radians(options["csink_angle"] / 2.0))
    into = hole.body_placement(feature).inverse()
    starts = [
        (into.multVec(point), into.Rotation.multVec(direction))
        for point, direction in hole.centres(feature)
    ]
    if not starts:
        return None
    return pattern.add_sub_shape(feature), starts, feature.Depth.Value, head, radius, options["to"]


def _hole_at(feature, spec, move):
    """The hole's tool at a copy: moved there, and its straight part made longer or shorter so
    that it ends on the face it goes to."""
    from . import hole

    tool, starts, depth, head, radius, target = spec
    place = hole.body_placement(feature)
    point, direction = starts[0]
    where = _move_point(point, move)
    way = _move_vector(direction, move)
    try:
        now = hole.depth_along(place.multVec(where), place.Rotation.multVec(way), target)
    except hole.HoleError as exc:
        raise AdjustError(str(exc))
    longer = now - depth
    moved = _move_shape(tool, move)
    if abs(longer) < 1e-9:
        return moved
    cut = head + 0.25 * (min(depth, now) - head)  # (through the straight part, near the head)
    if cut <= head or now - head < 1e-6:
        raise AdjustError(tr("The face is nearer than the hole's head is deep."))
    size = 4.0 * (moved.BoundBox.DiagonalLength + abs(longer) + 1.0)

    def below(at):
        """Everything of the way beyond `at` along the hole."""
        plane = Part.Plane(where + way * at, way)
        return plane.toShape(-size, size, -size, size).extrude(way * size)

    parts = [moved.cut(below(cut))]
    tip = moved.common(below(cut if longer > 0 else cut - longer))
    tip.translate(way * longer)
    parts.append(tip)
    if longer > 0:
        for start, _way in starts:
            parts.append(Part.makeCylinder(radius, longer, _move_point(start, move) + way * cut, way))
    return merge_faces.refined(parts[0].fuse(parts[1:]))


def _revolve_spec(feature):
    """(faces, point, direction, target, how) of a revolve with Type To, the faces and the axis
    in its body's coordinates; None for another step."""
    from . import revolve

    if not revolve.is_revolve(feature):
        return None
    profiles, axis, options = revolve.read(feature)
    if options.get("type") != "to" or options.get("operation") not in ("join", "cut", "new_body"):
        return None
    into = _global_place(feature).inverse()
    faces = []
    for face in revolve.global_faces(profiles):
        face = face.copy()
        face.transformShape(into.toMatrix())
        faces.append(face)
    if not faces:
        return None
    point, direction = revolve.axis_line(axis)
    how = "cut" if options["operation"] == "cut" else "add"
    return faces, into.multVec(point), into.Rotation.multVec(direction), options["to"], how


def _revolve_at(feature, spec, move):
    from . import revolve

    faces, point, direction, target, _how = spec
    place = _global_place(feature)
    moved = [_move_shape(face, move) for face in faces]
    where, way = _move_point(point, move), _move_vector(direction, move)
    outside = []
    for face in moved:
        face = face.copy()
        face.transformShape(place.toMatrix())
        outside.append(face)
    try:
        angle = revolve.stop_angle_about(
            outside, place.multVec(where), place.Rotation.multVec(way), target
        )
    except revolve.RevolveError as exc:
        raise AdjustError(str(exc))
    solids = [face.revolve(where, way, angle) for face in moved]
    return solids[0] if len(solids) == 1 else solids[0].fuse(solids[1:])


def _global_place(feature):
    from . import hole

    return hole.body_placement(feature)


def _move_point(point, move):
    if isinstance(move, tuple):
        _tag, on, normal = move
        n = App.Vector(normal).normalize()
        return point - n * (2.0 * (point - on).dot(n))
    return move.multVec(point)


def runner(feature):
    """(how, tool(move, reach)) that builds `feature` again at a copy, or None when it has nothing
    to adjust."""
    spec = extrude_spec(feature)
    if spec is not None:
        return spec[4], lambda move, reach: adjusted_tool(spec, move, reach)
    try:
        spec = _hole_spec(feature)
        if spec is not None:
            return "cut", lambda move, _reach: _hole_at(feature, spec, move)
        spec = _revolve_spec(feature)
        if spec is not None:
            return spec[4], lambda move, _reach: _revolve_at(feature, spec, move)
    except AdjustError:
        raise
    except Exception:
        return None
    return None


def adjusted_tools(feature, moves, base_shape):
    """[(solid, "add" | "cut") for each move]: `feature` built again at every copy, or None
    when it has nothing to adjust (its copies stay identical)."""
    run = runner(feature)
    if run is None:
        return None
    how, tool = run
    reach = [base_shape] if base_shape is not None and not base_shape.isNull() else []
    out = []
    for index, move in enumerate(moves, start=1):
        try:
            out.append((tool(move, reach), how))
        except AdjustError as exc:
            raise AdjustError(tr("Copy {number} of {step}: {error}", number=index, step=feature.Label, error=str(exc)))
    return out


# -- fillets and chamfers on the copies' own edges ----------------------------------------------
def _plain_size(blend_step):
    """("makeFillet" | "makeChamfer", size) of a plain one, else None."""
    if blend_step.TypeId == "PartDesign::Fillet":
        return "makeFillet", blend_step.Radius.Value
    if blend_step.TypeId == "PartDesign::Chamfer" and blend_step.ChamferType == "Equal distance":
        return "makeChamfer", blend_step.Size.Value
    return None


def _middle(edge):
    return edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)


def _on(shape, point):
    return shape.distToShape(Part.Vertex(point))[0] < 1e-5


def blend_plan(blend_step, runs, base_shape):
    """How to find the edges of `blend_step` on a copy: [(which run, "own" | "meet", number)]:
    edge `number` of that feature's tool, or where its face `number` meets the part. `runs`:
    [(feature, tool)] of the features built again. None when one of its edges is on none of
    them (its copies stay identical)."""
    from . import blend

    if _plain_size(blend_step) is None or not blend_step.Base or not runs:
        return None
    before = blend_step.Base[0].Shape
    here = [tool(App.Placement(), [base_shape]) for _feature, (_how, tool) in runs]
    plan = []
    for sub in blend_step.Base[1]:
        if not sub.startswith("Edge"):
            return None
        edge = before.getElement(sub)
        middle = _middle(edge)
        found = None
        for i, tool in enumerate(here):
            for k, own in enumerate(tool.Edges):
                if blend._same_curve(edge, own, 1e-5) and _on(own, middle):
                    found = (i, "own", k)
                    break
            if found is None:
                for k, face in enumerate(tool.Faces):
                    if _on(face, middle):
                        found = (i, "meet", k)
                        break
            if found is not None:
                break
        if found is None:
            return None
        plan.append(found)
    return plan, [(len(tool.Edges), len(tool.Faces)) for tool in here]


def blended(shape, base_shape, blend_step, plan, copies):
    """`shape` (the part with every copy) with `blend_step` on each copy's own edges. `copies`:
    for each run its tools, copy by copy."""
    from . import blend

    rows, counts = plan
    edges = []
    every = shape.Edges
    for number in range(len(copies[0]) if copies else 0):
        for run, kind, k in rows:
            tool = copies[run][number]
            if (len(tool.Edges), len(tool.Faces)) != counts[run]:
                raise AdjustError(
                    tr("Copy {number} of {step}: it ends another way there, so its edges cannot be told.", number=number + 1, step=blend_step.Label)
                )
            if kind == "own":
                own = tool.Edges[k]
                found = [e for e in every if blend._same_edge(own, e, 1e-5)]
            else:
                face = tool.Faces[k]
                found = [
                    e
                    for e in every
                    if _on(face, _middle(e))
                    and _on(base_shape, _middle(e))
                    and not any(blend._same_edge(own, e, 1e-5) for own in tool.Edges)
                ]
            if not found:
                raise AdjustError(
                    tr("Copy {number} of {step}: its edge is not there.", number=number + 1, step=blend_step.Label)
                )
            edges += [e for e in found if not any(e.isSame(one) for one in edges)]
    make, size = _plain_size(blend_step)
    try:
        result = getattr(shape, make)(size, edges)
    except Exception:
        result = None
    if result is None or result.isNull() or not result.isValid():
        raise AdjustError(tr("{step} does not fit on every copy.", step=blend_step.Label))
    return result


def apply_adjusted(base_shape, per_copy, refine=True):
    """The part with every copy's own tool joined or cut: per_copy [(solid, how)]."""
    adds = [tool for tool, how in per_copy if how == "add"]
    cuts = [tool for tool, how in per_copy if how == "cut"]
    result = base_shape.copy()
    if adds:
        result = result.fuse(adds)
    if cuts:
        result = result.cut(cuts)
    if refine:
        try:
            result = merge_faces.refined(result)
        except Exception:
            pass
    return result


# -- multi-body extrudes ------------------------------------------------------------------------
def _extrude_followers(feature):
    """The hidden steps a multi-body extrude drives in its other bodies (cuts only: a Join
    merged the other bodies into the extrude's body, so the pattern there has them)."""
    from . import extrude_bodies

    found = []
    for obj in extrude_bodies.followers_of(feature):
        if extrude_bodies.is_merge(obj):
            continue
        if getattr(obj, "Operation", "Cut") != "Cut":
            continue
        found.append(obj)
    return found


def changed_bodies(pattern_feature):
    """{body: [original extrudes that cut it]} of the bodies other than the pattern's own
    that its originals changed."""
    from . import pattern

    home = pattern.owner_body(pattern_feature)
    found = {}
    for original in list(getattr(pattern_feature, "Originals", None) or []):
        if not bodies.alive(original):
            continue
        for follower in _extrude_followers(original):
            body = bodies.body_of(follower)
            if body is None or body is home:
                continue
            found.setdefault(body, [])
            if original not in found[body]:
                found[body].append(original)
    return found


def sync_followers(pattern_feature):
    """Give the pattern a follower in every other body its extrudes cut (and drop the ones
    no longer needed). Returns the followers."""
    from . import pattern

    if pattern_feature is None or not bodies.alive(pattern_feature):
        return []
    wanted = {}
    try:
        if pattern.kind_of(pattern_feature) is not None and not pattern.is_body_pattern(
            pattern_feature
        ):
            wanted = changed_bodies(pattern_feature)
    except Exception:
        wanted = {}
    have = modify_bodies.followers_of(pattern_feature)
    places = stood.known(pattern_feature)
    kept = []
    for obj in have:
        body = bodies.body_of(obj)
        if body in wanted:
            kept.append(obj)
            wanted.pop(body)
        else:
            modify_bodies.remove(obj)
    for body in wanted:
        try:
            obj = modify_bodies.add(body, pattern_feature, modify_bodies.PatternFollower, "Pattern")
        except modify_bodies.FollowerError:
            continue
        stood.enter(obj, places)
        kept.append(obj)
    return kept


def _moves_of(lead):
    """(kind, options, moves) of a pattern step: the copies' transforms in its body."""
    from . import pattern

    kind, options = pattern.read(lead)
    options = pattern.with_defaults(options)
    tools = None
    center = None
    if kind == "path":
        center = pattern.objects_center(options)[0]
    moves = pattern.placements(kind, options, tools, center)
    return kind, options, moves


def follower_result(obj, lead, base_shape):
    """A PatternFollower's solid: its body with the copies of every original extrude that
    cut it cut again at each copy (in that body's coordinates)."""
    from . import extrude_bodies

    body = bodies.body_of(obj)
    _kind, options, moves = _moves_of(lead)
    adjust = options.get("compute", "optimized") == "adjust"
    originals = [
        o
        for o in list(getattr(lead, "Originals", None) or [])
        if bodies.alive(o) and not getattr(o, "Suppressed", False)
    ]
    cuts = []
    for original in originals:
        if not any(bodies.body_of(f) is body for f in _extrude_followers(original)):
            continue
        spec_tuple = extrude_spec(original) if adjust else None
        if spec_tuple is not None:
            # Every copy built again where it lands, reaching this body.
            reach = [modify_bodies.shape_between(base_shape, obj, original)]
            for index, move in enumerate(moves, start=1):
                try:
                    tool = adjusted_tool(spec_tuple, move, reach)
                except AdjustError as exc:
                    raise AdjustError(tr("Copy {number} of {step}: {error}", number=index, step=original.Label, error=str(exc)))
                cuts.append(modify_bodies.shape_between(tool, original, obj))
            continue
        # The extrusion as it cut this body (design coordinates), copied to every copy. The tool is worked out
        # where its part is now; moved since (stood.py), it is laid back to where that stood for this body.
        home = modify_bodies.placement_of(original)
        with stood.of(None):
            now = modify_bodies.placement_of(original)
        since = None if now.isSame(home, 1e-9) else now.multiply(home.inverse())
        before = bodies.global_shape(obj.BaseFeature)
        tool = extrude_bodies.follower_tool(original, before if since is None else bodies.moved_by(before, since))
        if since is not None:
            tool = bodies.moved_by(tool, since.inverse())
        for move in moves:
            if isinstance(move, tuple):
                _tag, point, normal = move
                moved = tool.mirror(home.multVec(point), home.Rotation.multVec(normal))
            else:
                moved = tool.copy()
                moved.transformShape(home.multiply(move).multiply(home.inverse()).toMatrix())
            cuts.append(bodies.to_local(moved, body))
    if not cuts:
        return base_shape
    result = base_shape.cut(cuts)
    solids = bodies.solids_of(result)
    if not solids:
        raise AdjustError(
            tr("The copies would take all of {body}.", body=body.Label)
            if body
            else tr("The copies would take all of it.")
        )
    return bodies.as_result(solids, refine=False)
