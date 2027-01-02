# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Rest (PLASTIC > CREATE > Rest) as a Fission 180 step (no Qt: the Rest dialog, the
golden-model builder and headless tests call this module).

A rest is a flat landing on a curved plastic wall (for a label, a switch, a PCB standoff).
You draw a closed profile on a plane that cuts the wall; the rest makes the profile a flat
face on that plane, backed by a wall of the given thickness:

- where the body bulges past the plane inside the profile, the material is cut away;
- where the body lies below the plane, a pedestal fills the gap: a flat plate `thickness`
  thick under the face, with side walls `thickness` thick down to the old wall (drafted by
  the draft angle, wider towards the body); in a thin-walled (shelled) part the old wall
  inside the pedestal is removed, so the wall stays even and the inside stays open; in a
  solid part the pedestal is solid.

"Inside" is the side of the plane where the body's centre of mass lies; Flip turns it
round. Thickness and draft default to the plastic rule (and follow it until typed over).
"""

import math

import FreeCAD as App

from . import bodies, curves, extrude, stood, warn
from . import merge_faces
from .i18n import tr

FP_TYPE = "PartDesign::FeaturePython"
META = "Fission180Rest"
TYPE = "Rest"
TOL = 1e-6


class RestError(ValueError):
    """The rest cannot be built as asked; the message says why and what to try."""


def default_options(rule):
    return {
        "thickness": round(float(rule["thickness"]), 5),
        "draft": float(rule["draft_angle"]),
        "flip": False,
        "links": {"thickness": True, "draft": True},
    }


def apply_rule(options, rule):
    out = dict(options)
    links = options.get("links") or {}
    if links.get("thickness"):
        out["thickness"] = round(float(rule["thickness"]), 5)
    if links.get("draft"):
        out["draft"] = float(rule["draft_angle"])
    return out


def check_options(options):
    try:
        t = float(options["thickness"])
        d = float(options.get("draft", 0.0))
    except (TypeError, ValueError, KeyError):
        raise RestError(tr("Thickness and draft must be numbers."))
    if t <= TOL:
        raise RestError(tr("The thickness must be more than 0."))
    if not 0.0 <= d < 30.0:
        raise RestError(tr("The draft angle must be 0-30 degrees."))
    return options


def _prism(face, direction, length, draft=0.0):
    """`face` swept `length` along `direction`; with a draft the outline grows by
    length * tan(draft) on the far end (a ruled loft)."""
    import Part

    if draft <= 1e-9:
        return face.extrude(direction * length)
    if face.Wires and len(face.Wires) > 1:
        raise RestError(tr("A drafted rest needs a profile without holes: set the draft to 0."))
    grow = length * math.tan(math.radians(draft))
    wire = face.OuterWire
    try:
        far = wire.makeOffset2D(grow, 2)
    except Exception as exc:
        raise RestError(tr("The draft could not be applied to this profile ({error}).", error=str(exc)))
    far.translate(direction * length)
    if len(far.Edges) != len(wire.Edges):
        raise RestError(tr("The draft could not be applied to this profile: set it to 0."))
    solid = Part.makeLoft([wire, far], True, True)
    if solid.isNull() or not solid.isValid():
        raise RestError(tr("The draft could not be applied to this profile: set it to 0."))
    return solid


def _depth_range(shape, origin, inward):
    lo, hi = None, None
    points = [v.Point for v in shape.Vertexes]
    if any(f.Surface.TypeId != "Part::GeomPlane" for f in shape.Faces):
        points += shape.tessellate(0.1)[0]  # (a dished wall is deepest away from its corners)
    for p in points:
        d = (p - origin).dot(inward)
        lo = d if lo is None else min(lo, d)
        hi = d if hi is None else max(hi, d)
    return lo, hi


def _first_layer(piece, origin, inward):
    """The material the profile meets first going in. Behind a shelled box's near wall the
    profile's shadow also crosses the far wall; that wall's inside face looks out towards the
    plane like the outer skin, and the rest's walls then ran through the whole inside of the
    part (journey_plastic: a rest on the front wall filled the box up to the back wall)."""
    import Part

    solids = list(piece.Solids)
    if len(solids) < 2:
        return piece
    ranges = sorted((_depth_range(s, origin, inward), i) for i, s in enumerate(solids))
    first_hi = ranges[0][0][1]
    kept = [solids[i] for (lo, _hi), i in ranges if lo <= first_hi + 1e-6]
    return Part.makeCompound(kept)


def _face_normal(face):
    u0, u1, v0, v1 = face.ParameterRange
    return face.normalAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))


def _seen_from_plane(face, piece, origin, out):
    """No material stands between the plane and this face (piece: what lies under the
    profile). The underside of a closed box's lid faces the plane like the floor's outer skin
    does, joined to it by the side walls under the profile: the rest's walls then ran up
    through the whole box."""
    import Part

    points, triangles = face.tessellate(0.1)
    for a, b, c in triangles:
        point = (points[a] + points[b] + points[c]) / 3.0
        try:  # (onto the face itself: a mesh point of a round face lies in the material)
            point = face.Surface.value(*face.Surface.parameter(point))
        except Exception:
            pass
        depth = -(point - origin).dot(out)
        if depth <= 2e-3:
            return True  # (on the plane or out past it)
        sight = Part.makeLine(point + out * 1e-3, point + out * depth)
        inside = sight.common(piece)
        if inside.isNull() or sum(e.Length for e in inside.Edges) < 1e-3:
            return True
    return False


def _inner_skin(piece, origin, inward, limit):
    """The faces of the wall's inside (they look on into the part) that start by `limit`."""
    found = []
    for face in piece.Faces:
        try:
            if _face_normal(face).dot(inward) > 0.05:
                if _depth_range(face, origin, inward)[0] <= limit:
                    found.append(face)
        except Exception:
            continue
    return found


def inward_direction(base, origin, normal, flip=False):
    """The unit direction from the plane into the part (towards its centre of mass)."""
    centre = base.BoundBox.Center
    try:
        solids = list(base.Solids)
        total = sum(s.Volume for s in solids)
        if total > 1e-9:
            centre = App.Vector()
            for s in solids:
                centre = centre + s.CenterOfMass * (s.Volume / total)
    except Exception:
        pass
    side = (centre - origin).dot(normal)
    inward = App.Vector(normal) * (-1.0 if side < 0 else 1.0)
    if flip:
        inward = inward * -1.0
    return inward


def _near_wall(base, faces, origin, inward, reach):
    """What the profile's shadow meets first coming from outside the part: its near wall."""
    column = [f.translated(inward * -reach).extrude(inward * (2.0 * reach)) for f in faces]
    met = base.common(column)
    return _first_layer(met, origin, inward) if met.Solids else None


def _wall_is_past(base, faces, origin, inward, reach):
    """The wall over the profile lies wholly outside the plane (the plane is in the hollow)."""
    wall = _near_wall(base, faces, origin, inward, reach)
    return wall is not None and _depth_range(wall, origin, inward)[1] < 1e-6


def _pocket_walls(base, faces, origin, inward, reach, t):
    """Where a thin wall bulges so far past the plane that its inside skin is past the rest's
    plate: walls `t` thick round the profile, from the plate up to that skin (without them the
    cut left a slot into the hollow part)."""
    walls = []
    for face in faces:
        try:
            wide = face.makeOffset2D(t, 2)
            ring = wide.cut(face)
            near = _near_wall(base, ring.Faces, origin, inward, reach)
            skins = _inner_skin(near, origin, inward, t - 1e-6) if near is not None else []
            if not skins:
                continue
            past = near.common([f.extrude(inward * -reach) for f in ring.Faces])
            under = _inner_skin(past, origin, inward, 1e-6) if past.Solids else []
            if not under:
                continue  # (the wall is nowhere past the plane)
            columns = [
                f.translated(inward * -reach).extrude(inward * (reach + t)) for f in ring.Faces
            ]
            for faces_ in (skins, under):
                shadow = [f.extrude(inward * (2.0 * reach)) for f in faces_]
                shadow = shadow[0].fuse(shadow[1:]) if len(shadow) > 1 else shadow[0]
                columns = [w for c in columns for w in c.common(shadow).Solids]
            walls += [w for w in columns if w.Volume > 1e-9]
        except Exception as exc:
            warn("rest: the walls of its pocket were not made: %s" % exc)
    return walls


def rest_shape(base, faces, origin, normal, options):
    """The body (global) with the rest made on the profile faces (global, on the plane)."""
    # removeSplitter() on a result can corrupt the shapes it was made from (FreeCAD 1.1.4,
    # shared sub-shapes): work on a copy
    base = base.copy()
    t = float(options["thickness"])
    draft = float(options.get("draft", 0.0))
    inward = inward_direction(base, origin, normal, bool(options.get("flip")))
    out = inward * -1.0
    reach = max(50.0, 3.0 * base.BoundBox.DiagonalLength)
    zout = [f.extrude(out * reach) for f in faces]
    whole_in = [f.extrude(inward * reach) for f in faces]
    piece = base.common(whole_in)
    if piece.isNull() or not piece.Solids or piece.Volume < 1e-9:
        raise RestError(
            tr("The profile does not lie over the body: draw it on a plane that cuts the part "
            "(or flip the side).")
        )
    plate = [f.extrude(inward * t) for f in faces]
    pocket = _pocket_walls(base, faces, origin, inward, reach, t)
    if pocket and _wall_is_past(base, faces, origin, inward, reach):
        # the whole wall bulges past the plane: a recess, its floor on the plane
        return _joined(base.cut(zout), plate + pocket)
    piece = _first_layer(piece, origin, inward)
    # the old outer skin (faces looking out) and inner skin (faces looking in) under it
    outer_depth = None
    inner = []
    for f in piece.Faces:
        try:
            n = _face_normal(f)
        except Exception:
            continue
        lo, hi = _depth_range(f, origin, inward)
        if n.dot(out) > 0.05:
            if not _seen_from_plane(f, piece, origin, out):
                continue
            outer_depth = hi if outer_depth is None else max(outer_depth, hi)
    # (the inner skin past the plane too, or the rest's walls ran on under it to its depth)
    near = _near_wall(base, faces, origin, inward, reach)
    for f in _inner_skin(near, origin, inward, float("inf")) if near is not None else []:
        inner.append((f, *_depth_range(f, origin, inward)))
    if outer_depth is None:
        outer_depth = 0.0
    outer_depth = max(outer_depth, 0.0)
    walls = [f for f, lo, _hi in inner if lo <= outer_depth + 3.0 * t]
    cut = list(zout)
    if not walls:
        # a solid part: a solid pedestal down into it
        depth = outer_depth + t
        add = [_prism(f, inward, depth, draft) for f in faces]
    else:
        depth = max(hi for f, lo, hi in inner if lo <= outer_depth + 3.0 * t)
        depth = max(depth, t + 0.01)
        if draft > 1e-9:
            # the drafted walls end wider than the profile: the skin under all of them stops
            # them (they ran on past it there, out through the lid of a box)
            wide = [f.makeOffset2D(depth * math.tan(math.radians(draft)) + 0.01, 2) for f in faces]
            under = _near_wall(base, wide, origin, inward, reach)
            walls = _inner_skin(under, origin, inward, outer_depth + 3.0 * t)
        shadow = [f.extrude(inward * reach) for f in walls]
        shadow_shape = shadow[0].fuse(shadow[1:]) if len(shadow) > 1 else shadow[0]
        add = list(plate)
        for f in faces:
            envelope = _prism(f, inward, depth, draft)
            try:
                inner_face = f.makeOffset2D(-t, 2)
            except Exception as exc:
                raise RestError(tr("The profile is too small for this thickness ({error}).", error=str(exc)))
            if inner_face.isNull() or not inner_face.Faces or inner_face.Area < 1e-6:
                raise RestError(tr("The profile is too small for this thickness."))
            inner_face = inner_face.Faces[0]
            inner_face.translate(inward * t)
            hollow = _prism(inner_face, inward, max(depth - t, 0.02), draft)
            pedestal = envelope.cut(hollow)
            add.append(pedestal.cut(shadow_shape))
            cut.append(hollow.cut(shadow_shape))
    return _joined(base.cut(cut), add + pocket)


def _joined(result, add):
    result = result.fuse(add)
    try:
        result = merge_faces.refined(result)
    except Exception:
        pass
    if result.isNull() or not result.Solids or not result.isValid():
        raise RestError(tr("The rest could not be joined to the body."))
    return result


# -- the step --------------------------------------------------------------------------------------
def is_rest(obj):
    return bodies.alive(obj) and getattr(obj, "Fission180Type", "") == TYPE


def load_meta(obj):
    return bodies.load_meta(obj, META)


class RestFeature:
    """Fission 180's Rest step. Saved files store "fission180.plastic_rest.RestFeature": never
    rename."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, group="Rest"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc)
                return True
            return False

        add("App::PropertyLinkSubListGlobal", "Profiles", "The closed sketch profiles")  # no-tr
        if add("App::PropertyLength", "Thickness", "Wall thickness under the flat face"):  # no-tr
            obj.Thickness = 2.0
        if add("App::PropertyAngle", "Draft", "Draft of the side walls"):  # no-tr
            obj.Draft = 0.0
        add("App::PropertyBool", "Flip", "The other side of the plane is the inside")  # no-tr
        if add("App::PropertyBool", "Refine", "Merge coplanar faces, like Fusion"):  # no-tr
            obj.Refine = True
        bodies.mark(obj, TYPE)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        try:
            compute(obj)
        except Exception:
            bodies.pass_through(obj)
            raise

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _refs(obj):
    found = []
    for linked, subs in obj.Profiles or []:
        for sub in subs or [""]:
            found.append((linked, sub))
    return found


def options_of(obj):
    meta = load_meta(obj)
    options = {
        "thickness": obj.Thickness.Value,
        "draft": obj.Draft.Value,
        "flip": bool(obj.Flip),
        "links": dict(meta.get("links") or {}),
    }
    return options


def resolved(obj, body=None):
    """The rest's options, the values linked to the rule read from the body's rule now (a
    body without a rule keeps the values the rest was made with: a design never changes with
    the user's library settings)."""
    options = options_of(obj)
    if any((options.get("links") or {}).values()):
        try:
            from . import plastic

            rule = plastic.rule_for_body(body or curves.owner_body(obj), fallback=False)
            if rule is not None:
                options = apply_rule(options, rule)
        except Exception as exc:
            warn("rest: the plastic rule could not be read: %s" % exc)
    return options


def profile_plane(refs):
    sketch = refs[0][0]
    if not curves.is_sketch(sketch):
        raise RestError(tr("Pick a closed profile of a sketch."))
    placement = stood.place_of(sketch)
    normal = placement.Rotation.multVec(App.Vector(0, 0, 1))
    normal.normalize()
    return sketch, App.Vector(placement.Base), normal


def profile_faces(refs):
    if not refs:
        raise RestError(tr("Select a closed sketch profile for the rest."))
    if len({o.Name for o, _ in refs}) != 1:
        raise RestError(tr("The profiles of a rest must be in one sketch."))
    faces = extrude.global_faces(refs)
    if not faces:
        raise RestError(tr("The profile is not closed: a rest needs a closed sketch profile."))
    return faces


def compute(obj):
    import Part

    base_feature = obj.BaseFeature
    if base_feature is None or base_feature.Shape.isNull() or not base_feature.Shape.Solids:
        raise RestError(tr("A rest needs a body: make the part first."))
    base = curves.to_global(base_feature.Shape, base_feature)
    body = curves.owner_body(obj)
    options = check_options(resolved(obj, body))
    refs = _refs(obj)
    faces = profile_faces(refs)
    _sketch, origin, normal = profile_plane(refs)
    result = rest_shape(base, faces, origin, normal, options)
    if body is not None:
        result = bodies.to_local(result, body)
    if obj.Refine:
        try:
            result = merge_faces.refined(result)
        except Exception:
            pass
    solids = result.Solids
    obj.Shape = solids[0] if len(solids) == 1 else Part.makeCompound(solids)


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .plastic_rest_ui import ViewProviderRest

        ViewProviderRest(obj.ViewObject)
    except Exception as exc:
        warn("rest view provider: %s" % exc)


def write(obj, refs, options):
    by_obj = {}
    for linked, sub in refs:
        by_obj.setdefault(linked.Name, (linked, []))[1].append(sub)
    obj.Profiles = [(linked, subs) for linked, subs in by_obj.values()]
    obj.Thickness = float(options["thickness"])
    obj.Draft = float(options.get("draft", 0.0))
    if bool(obj.Flip) != bool(options.get("flip")):
        obj.Flip = bool(options.get("flip"))
    bodies.save_meta(obj, META, {"v": 1, "links": dict(options.get("links") or {})})


def make(body, refs, options, name="Rest", feature=None):
    """Create the rest in `body` (or rebuild `feature`)."""
    refs = extrude.normalize(list(refs))
    check_options(options)
    profile_faces(refs)
    if feature is None:
        if body is None:
            raise RestError(tr("A rest needs a body: make the part first."))
        before = body.Tip
        if before is None or before.Shape.isNull() or not before.Shape.Solids:
            raise RestError(tr("A rest needs a body with a solid: make the part first."))
        feature = bodies.insert_after_tip(body, FP_TYPE, name)
        RestFeature(feature)
        _attach_view_provider(feature)
    write(feature, refs, options)
    feature.touch()
    return feature


def read(feature):
    return _refs(feature), options_of(feature)


def body_under(doc, refs, flip=False):
    """The solid body the profile lies over: the nearest one in front of or behind the
    profile, or None.

    (wave 7, components-2) Until now the sketch's own body was taken whenever it had a
    solid. A sketch made with another component active sits in THAT component's body (new
    things go into the active component), and the rest went into it without a word: a pad
    drawn 3 mm in front of the Base's wall with the Lid active was built in the Lid, on a
    hook 46 mm behind it. Now the body nearest to the profile is taken; the sketch's own
    body when it is as near as any other (and when nothing lies under the profile at all,
    as before)."""
    try:
        faces = profile_faces(refs)
        _sketch, origin, normal = profile_plane(refs)
    except RestError:
        return None
    sketch_body = curves.owner_body(refs[0][0])
    if sketch_body is not None and not bodies.has_solid(sketch_body):
        sketch_body = None
    found = []  # (gap between the profile and the body under it, -volume under it, body)
    for body in bodies.solid_bodies(doc):
        shape = bodies.global_shape(body)
        try:
            pieces = [
                shape.common([f.extrude(normal * 1000.0) for f in faces]),
                shape.common([f.extrude(normal * -1000.0) for f in faces]),
            ]
            vol = sum(piece.Volume for piece in pieces)
        except Exception:
            continue
        if vol <= 1e-6:
            continue
        gap = 0.0
        try:
            gap = min(
                piece.distToShape(face)[0]
                for piece in pieces
                if piece.Volume > 1e-9
                for face in faces
            )
        except Exception:
            pass
        found.append((gap, -vol, body))
    if not found:
        return sketch_body
    nearest = min(entry[0] for entry in found)
    near = [entry for entry in found if entry[0] <= nearest + 1e-6]
    for _gap, _vol, body in near:
        if body is sketch_body:
            return body
    return min(near, key=lambda entry: entry[1])[2]
