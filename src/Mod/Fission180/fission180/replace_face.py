# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Replace Face (Modify > Replace Face): the document side, no Qt. replace_face_ui.py
is the dialog; the golden-model builder calls build() too.

Options (dict, see DEFAULTS):
  faces          (feature, ["FaceN", ...]): the source faces, on the body's current end
  tangent_chain  also the faces that continue them smoothly (Fusion's default: on)
  target         (object, "FaceN") a face of any body, or (plane, "") an origin or
                 construction plane: where the source faces go

What happens (Fusion: "the source faces are removed, the faces around them are extended or
trimmed to the target, the new face is stitched in"): the column of material straight over
the source faces (along their normal) is filled up to the target where the target lies
outside the part, and cut back to it where it lies inside; the steps the column's sides leave
next to sloped neighbours are healed by OpenCASCADE's defeaturing, which extends those
neighbours (the same healing as Press Pull, presspull_core). Flat targets are taken as their
whole plane, round and spherical ones as the whole cylinder / sphere (Fusion requires the
target to cross the whole region; Fission 180 extends it). Any other surface (a cone, a torus,
a free-form face) is taken as the face a quarter bigger where its surface goes on; the part
side is everything behind it along the faces' way, so it must cross that whole way.

What is built: a "Replace Face" step (Fission180Type "ReplaceFace", ReplaceFaceFeature) at the
history marker of the body: editable later, rebuilt when earlier steps change; the target
is linked, so moving the target face or plane moves the result (Fusion's Replace Face is
parametric the same way).
"""

import FreeCAD as App

from . import bodies, curves, presspull_core as pp, stood
from . import merge_faces
from .i18n import tjoin, tr

TYPE = "PartDesign::FeaturePython"
FISSION180_TYPE = "ReplaceFace"
PLANE_TYPES = ("App::Plane", "PartDesign::Plane", "Part::DatumPlane")
DEFAULTS = {"faces": None, "tangent_chain": True, "target": None}
TOL = 1e-6


class ReplaceFaceError(ValueError):
    """The faces cannot be replaced as asked; the message says why and what to do."""


class NeedsPick(ReplaceFaceError):
    """A selection box still waits for its click."""


def with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update(options or {})
    return merged


def is_replace_face(obj):
    return bodies.kind(obj) == FISSION180_TYPE


# -- geometry ----------------------------------------------------------------------------------
def _mean_normal(face):
    """A face's outward normal averaged over it (a flat face's normal for a flat face). The
    normal at the middle of its parameters was taken before: on a dome that is a point on its
    side, so the faces were moved sideways (a dome replaced by a plane above it kept a piece
    of the ball)."""
    if type(face.Surface).__name__ == "Plane":
        return pp.face_normal(face)
    u0, u1, v0, v1 = face.ParameterRange
    total = App.Vector()
    for i in range(1, 6):
        for j in range(1, 6):
            u, v = u0 + (u1 - u0) * i / 6.0, v0 + (v1 - v0) * j / 6.0
            point = face.valueAt(u, v)
            try:
                if not face.isInside(point, 1e-6, True):
                    continue
            except Exception:
                continue
            total += face.normalAt(u, v)
    if total.Length < TOL:
        return pp.face_normal(face)
    return total.normalize()


def _direction(faces, target=None):
    """The direction the faces are replaced along: the mean outward normal of the faces that
    face the same way as the first; onto a plane that faces about the same way, the plane's
    normal, for curved faces (a dome is moved straight up onto a flat top; flat faces keep their
    own normal, also onto a tilted plane)."""
    first = _mean_normal(faces[0])
    total = App.Vector()
    for face in faces:
        normal = _mean_normal(face)
        if normal.dot(first) > 0.1:
            total += normal * face.Area
    out = App.Vector(first).normalize() if total.Length < TOL else total.normalize()
    try:
        curved = any(type(f.Surface).__name__ != "Plane" for f in faces)
        if curved and target is not None and type(target.Surface).__name__ == "Plane":
            axis = App.Vector(target.Surface.Axis).normalize()
            if abs(axis.dot(out)) > 0.5:
                return axis if axis.dot(out) > 0 else -axis
    except Exception:
        pass
    return out


def _movable(faces, direction):
    """The faces a column along ``direction`` can replace (a wall parallel to it cannot: a
    Tangent Chain that reaches the side walls leaves them as they are)."""
    return [f for f in faces if _mean_normal(f).dot(direction) > 0.1]


def _crossing(target, point, direction, size):
    """Where the line through ``point`` along ``direction`` meets the target surface: the
    signed distance (the one nearest the face), or None."""
    import Part

    line = Part.LineSegment(point - direction * size, point + direction * size).toShape()
    try:
        section = line.section(target)
    except Exception:
        return None
    best = None
    for vertex in section.Vertexes:
        t = (vertex.Point - point).dot(direction)
        if best is None or abs(t) < abs(best):
            best = t
    return best


def target_surface(target, around, size):
    """The target as an extended face in the body's coordinates: a flat face or a plane is
    its whole plane, a round face its whole cylinder, a spherical face its whole sphere."""
    import Part

    kind = type(target.Surface).__name__
    if kind == "Plane":
        normal = pp.face_normal(target)
        plane = Part.Plane(target.CenterOfMass, normal)
        center = around.BoundBox.Center
        u, v = plane.parameter(center)
        return plane.toShape(u - size, u + size, v - size, v + size)
    if kind == "Cylinder":
        surf = target.Surface
        axis = App.Vector(surf.Axis).normalize()
        center = App.Vector(surf.Center)
        reach = size + (around.BoundBox.Center - center).Length
        return Part.makeCylinder(surf.Radius, 2 * reach, center - axis * reach, axis).Faces[0]
    if kind == "Sphere":
        surf = target.Surface
        return Part.makeSphere(surf.Radius, App.Vector(surf.Center)).Faces[0]
    return _extended(target)


# Any other surface (a cone, a torus, a free-form face of a loft or a patch...) is taken as
# the face itself, a little beyond its edges where its surface goes on (modify-2): the part
# side of it is everything behind it along the way the faces move, which needs the target to
# cross the whole way of the faces (Fusion's rule too: "the target must fully cross the
# region being extended or trimmed").
EXTEND_SHARE = 0.25


def _extended(face):
    """The face's own surface over its parameter range made a quarter bigger on every side
    where the surface allows it (a periodic direction is kept whole)."""
    surface = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    try:
        su0, su1, sv0, sv1 = surface.bounds()
    except Exception:
        su0, su1, sv0, sv1 = u0, u1, v0, v1
    du, dv = (u1 - u0) * EXTEND_SHARE, (v1 - v0) * EXTEND_SHARE

    def clamp(lo, hi, a, b):
        return max(lo, a), min(hi, b)

    try:
        if getattr(surface, "isUPeriodic", lambda: False)():
            u0, u1 = su0, su1
        else:
            u0, u1 = clamp(su0, su1, u0 - du, u1 + du)
        if getattr(surface, "isVPeriodic", lambda: False)():
            v0, v1 = sv0, sv1
        else:
            v0, v1 = clamp(sv0, sv1, v0 - dv, v1 + dv)
        if type(surface).__name__ == "Cone":
            # never past the apex (the surface goes on as the other half of a double cone)
            import math

            sin_a = math.sin(surface.SemiAngle)
            if abs(sin_a) > 1e-12:
                apex = -surface.Radius / sin_a
                lo, hi = face.ParameterRange[2:]
                if apex <= lo + 1e-9:
                    v0 = max(v0, apex)
                elif apex >= hi - 1e-9:
                    v1 = min(v1, apex)
        out = surface.toShape(u0, u1, v0, v1)
        if out.isValid() and out.Area > TOL:
            return out
    except Exception:
        pass
    return face.copy()


def _inner_region(target, kind, point_in, size, around, direction=None):
    """The solid on the part's side of the extended target (the side ``point_in`` is on)."""
    import Part

    if kind not in ("Plane", "Cylinder", "Sphere") and direction is not None:
        # Any other surface: everything behind it along the way the faces move.
        try:
            region = target.extrude(direction * (-4.0 * size))
            if region.isNull() or not region.Solids:
                raise ValueError("no solid")  # no-tr (instead of the kernel's words)
            if region.Volume < 0:
                region.reverse()
            return region
        except Exception as exc:
            raise ReplaceFaceError(
                tr("The target surface cannot be used here ({error}). Pick a target that lies "
                "straight across the faces' way.", error=str(exc) or "OpenCASCADE")
            )
    if kind == "Plane":
        normal = pp.face_normal(target)
        if (point_in - target.CenterOfMass).dot(normal) < 0:
            normal = normal * -1  # towards the part's side
        slab = target.copy()
        return slab.extrude(normal * size * 2)
    surf = target.Surface
    if kind == "Cylinder":
        axis = App.Vector(surf.Axis).normalize()
        center = App.Vector(surf.Center)
        reach = size + (around.BoundBox.Center - center).Length
        solid = Part.makeCylinder(surf.Radius, 2 * reach, center - axis * reach, axis)
    else:
        solid = Part.makeSphere(surf.Radius, App.Vector(surf.Center))
    if solid.isInside(point_in, TOL, True):
        return solid
    box = _big_box(around, size)
    return box.cut(solid)


def _big_box(around, size):
    import Part

    center = around.BoundBox.Center
    return Part.makeBox(
        4 * size, 4 * size, 4 * size, center - App.Vector(2 * size, 2 * size, 2 * size)
    )


def replace(base, sources, target, refine=True, report=None):
    """New shape: ``base`` with the faces ``sources`` (Part.Face objects of base) replaced by
    the target face ``target`` (a Part.Face, body coordinates). Raises ReplaceFaceError."""
    if not sources:
        raise ReplaceFaceError(tr("Select the faces to replace."))
    if not base.isNull() and base.Faces and not base.Solids:
        return _replace_open(base, sources, target)  # a surface body (surface-4)
    if base.isNull() or not base.Solids:
        raise ReplaceFaceError(tr("There is no solid before this step."))
    parallel = _as_press_pull(base, sources, target, refine, report)
    if parallel is not None:
        return parallel
    if len(sources) == 1 and _at_right_angles(sources[0], target):
        raise ReplaceFaceError(
            tr("The target stands at a right angle to the face: it does not lie in front of or "
            "behind it. Pick a target the face looks at, or turn the face less far.")
        )
    turned = _turned(base, sources, target, refine)
    if turned is not None:
        return turned
    direction = _direction(sources, target)
    faces = _movable(sources, direction)
    if not faces:
        raise ReplaceFaceError(
            tr("These faces cannot be moved onto the target. Pick the faces that face the target.")
        )
    size = max(base.BoundBox.DiagonalLength, 1.0) * 3.0 + 50.0
    kind = type(target.Surface).__name__
    surface = target_surface(target, base, size)
    center = faces[0].CenterOfMass
    t = _crossing(surface, center, direction, size * 2)
    if t is None:
        raise ReplaceFaceError(
            tr("The target does not lie in front of or behind the faces: pick a target the faces "
            "can be moved straight onto.")
        )
    meet = center + direction * t
    region = _inner_region(surface, kind, meet - direction * 0.01, size, base, direction)
    pulled = _pulled_and_cut(base, faces, surface, region, direction, size, refine)
    if pulled is not None:
        return pulled
    columns_out, columns_in = [], []
    for face in faces:
        columns_out.append(face.extrude(direction * size))
        back = face.copy()
        back.translate(direction * -size)
        columns_in.append(back.extrude(direction * size))
    try:
        out = _fuse_all(columns_out)
        column = out.fuse(_fuse_all(columns_in))
        add = out.common(region)
        if len(add.Solids) > 1:
            # a target curved towards the part (a valley) is met twice: only what is up to
            # the first meeting is added, not what lies beyond the cylinder or the ball
            near = [s for s in add.Solids if any(s.distToShape(f)[0] < 1e-6 for f in faces)]
            add = near[0] if len(near) == 1 else _compound(near)
        cut = column.cut(region)
        result = base
        if not add.isNull() and add.Volume > TOL:
            result = result.fuse(add)
        if not cut.isNull() and cut.Volume > TOL:
            result = result.cut(cut)
        if refine:
            result = merge_faces.refined(result)
    except Exception as exc:
        raise ReplaceFaceError(tr("The kernel could not move the faces there: {error}", error=str(exc)))
    steps = pp.step_faces(base, faces, columns_out + columns_in, result)
    if steps:
        healed = pp.extend_neighbours(result, steps, refine)
        if healed is not None and not pp._near_steps(
            result, healed, steps, max(s.BoundBox.DiagonalLength for s in steps)
        ):
            healed = None
        if healed is not None:
            result = healed
        elif report is not None:
            report.append(
                tr("The faces next to the replaced ones could not be extended to meet the "
                "target; the result keeps a step there.")
            )
    if result.isNull() or not result.Solids:
        raise ReplaceFaceError(tr("Moving the faces there would remove the whole body."))
    if len(result.Solids) > len(base.Solids):
        raise ReplaceFaceError(
            tr("Moving the faces there would cut the body into pieces. Pick a target that "
            "does not cross the whole body.")
        )
    if not result.isValid():
        raise ReplaceFaceError(tr("The result is not a valid solid. Try another target."))
    if refine:
        from . import face_merge

        result = face_merge.merge(result)  # a side wall gone on up in two pieces: one face
    return result


def _as_press_pull(base, sources, target, refine, report):
    """Flat faces onto a parallel plane are moved along their normal by the distance between
    the planes: that is a Press Pull, which keeps the rounds along the faces, extends sloped
    and tangent neighbours and leaves no step (the columns below left a lip of the old rounds:
    a box with rounded edges, its top replaced 5 mm higher, had 30 faces and 2400 mm^3 too
    little). None when the faces or the target are not so (the general way below)."""
    try:
        if type(target.Surface).__name__ != "Plane":
            return None
        normal = target.Surface.Axis
        origin = target.Surface.Position
        distances = []
        for face in sources:
            if type(face.Surface).__name__ != "Plane":
                return None
            n = pp.face_normal(face)
            if abs(abs(n.dot(normal)) - 1.0) > 1e-9:
                return None
            point = face.CenterOfMass
            distances.append((origin - point).dot(n))
        if max(distances) - min(distances) > 1e-7:
            return None  # faces at different heights reach it by different distances
        distance = sum(distances) / len(distances)
    except Exception:
        return None
    if abs(distance) < TOL:
        return base.copy()
    try:
        return pp.press_pull(base, list(sources), distance, refine=refine, report=report)
    except pp.PressPullError as exc:
        raise ReplaceFaceError(str(exc))


def _pulled_and_cut(base, faces, surface, region, direction, size, refine):
    """One flat face whose sides all stand square on it (a rod's end, the top of a box with
    rounded corners): pulled straight out past the target, then cut back to it. The sides grow
    in one piece; joined on from a column instead, they had to be merged where they end
    slanted, and that merge came out broken. None when it does not apply."""
    from . import presspull_planes

    if len(faces) != 1 or type(faces[0].Surface).__name__ != "Plane":
        return None
    try:
        baked, found = pp._baked(base, faces)
        face = found[0]
        if not presspull_planes.stands_alone(baked, face):
            return None
        column = face.extrude(direction * size)
        add = column.common(region)
        add = [s for s in add.Solids if s.distToShape(face)[0] < 1e-6]
        origin = face.Vertexes[0].Point

        def reach(shapes, way):
            points = [p for s in shapes for p in s.tessellate(0.1)[0]]
            return max([(p - origin).dot(way) for p in points] or [0.0])

        out = reach(add, direction)
        moved = baked
        if out > TOL:
            out += 0.01 * max(1.0, out)
            moved = pp.press_pull(baked, [face], out, refine=True)
        back = face.copy()
        back.translate(direction * out)
        whole = back.extrude(direction * -(out + size))
        beyond = whole.cut(region)
        beyond = [s for s in beyond.Solids if s.distToShape(back)[0] < 1e-6]
        if len(beyond) != 1:
            return None
        result = moved.cut(beyond[0])
        if refine:  # (the round target's seam can run across the new face)
            result = merge_faces.refined(result)
        if len(result.Solids) != 1 or not result.isValid() or not pp._clean(result):
            return None
        return result.Solids[0]
    except Exception:
        return None


def _at_right_angles(face, target):
    if any(type(f.Surface).__name__ != "Plane" for f in (face, target)):
        return False
    return abs(face.Surface.Axis.dot(target.Surface.Axis)) < 1e-6


def _turned(base, sources, target, refine):
    """One flat face onto a plane that leans: its plane is turned there, its neighbours carried
    on or cut back exactly (presspull_planes.turn_plane). The columns below left steps at the
    neighbours, or filled in a slanted one: a third of a set of random parts came out wrong, also
    for a turn of one degree. None when a neighbour is curved."""
    from . import presspull_planes

    if len(sources) != 1 or type(target.Surface).__name__ != "Plane":
        return None
    face = sources[0]
    if type(face.Surface).__name__ != "Plane":
        return None
    try:
        old = pp.face_normal(face)
        normal = App.Vector(target.Surface.Axis).normalize()
        if normal.dot(old) < 0:
            normal = -normal
        baked, faces = pp._baked(base, [face])
        level = normal.dot(target.Surface.Position)
        out = presspull_planes.turn_plane(baked, faces[0], normal, level)
        if out is not None and refine:
            out = merge_faces.refined(out)
        return out
    except presspull_planes.FaceGone:
        raise ReplaceFaceError(
            tr("Nothing is left of the face there: the faces next to it meet before it gets to the "
            "target. Move or turn it less far.")
        )
    except Exception:
        return None


def _replace_open(base, sources, target):
    """Replace Face on a surface body (SURFACE > MODIFY, surface-4): surfmod.replace_open."""
    from . import surfmod

    try:
        return surfmod.replace_open(base, sources, target)
    except surfmod.SurfaceModifyError as exc:
        raise ReplaceFaceError(str(exc))


def _compound(shapes):
    import Part

    return Part.makeCompound(shapes)


def _fuse_all(shapes):
    if len(shapes) == 1:
        return shapes[0]
    return shapes[0].multiFuse(shapes[1:])


# -- the step ----------------------------------------------------------------------------------
def _local_target(obj, sub, body):
    """The target face (or the plane, as a face) in ``body``'s coordinates."""
    import Part

    if obj is None:
        raise ReplaceFaceError(
            tr("Its target is gone (deleted?). Edit the Replace Face and pick a target.")
        )
    if obj.TypeId in PLANE_TYPES or (not sub and obj.TypeId.endswith("Plane")):
        place = stood.place_of(obj)
        normal = place.Rotation.multVec(App.Vector(0, 0, 1))
        face = Part.Plane(place.Base, normal).toShape(-1, 1, -1, 1)
    else:
        if not sub.startswith("Face"):
            raise ReplaceFaceError(tr("Pick a face or a plane as the target."))
        try:
            face = _global_face(obj, sub)
        except Exception:
            raise ReplaceFaceError(
                tr("The target face no longer exists (an earlier step changed the model). Edit the "
                "Replace Face and pick the target again.")
            )
    return bodies.to_local(face, body)


def _global_face(obj, sub):
    face = obj.Shape.getElement(sub).copy()
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        parent = None
    if parent is not None:
        place = stood.place_of(parent)
        if not place.isIdentity():
            face.transformShape(place.toMatrix(), True)
    return face


class ReplaceFaceFeature:
    """The Replace Face step. Saved as "fission180.replace_face.ReplaceFaceFeature"."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Replace Face", doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLinkSub", "Faces", "The faces replaced (source faces)")
        if add("App::PropertyBool", "TangentChain", "Also the faces that continue them smoothly"):
            obj.TangentChain = True
        add("App::PropertyLinkSubGlobal", "Target", "The face or plane they go to")
        if add("App::PropertyBool", "Refine", "Merge faces that end up in one plane"):
            obj.Refine = True
        # no-tr: end
        bodies.mark(obj, FISSION180_TYPE)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        try:
            self._build(obj)
        except Exception:
            bodies.pass_through(obj)  # the faces stay as they were, the step red
            raise

    def _build(self, obj):
        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Faces:
            raise ReplaceFaceError(tr("There is no solid or surface before this step."))
        curves.refind(obj, ("Faces",))
        link = obj.Faces
        if not link or not link[1]:
            raise ReplaceFaceError(tr("Select the faces to replace."))
        source, names = link[0], list(link[1])
        if obj.TangentChain:
            names = pp.tangent_chain(source.Shape, names)
        faces = []
        for name in names:
            try:
                faces.append(source.Shape.getElement(name))
            except Exception:
                raise ReplaceFaceError(
                    tr("The face {name} no longer exists (an earlier step changed the model). Edit "
                    "the Replace Face and pick the faces again.", name=name)
                )
        target = obj.Target
        if not target or target[0] is None:
            raise ReplaceFaceError(
                tr("Its target is gone (deleted?). Edit the Replace Face and pick a target.")
            )
        sub = (list(target[1]) or [""])[0]
        body = bodies.body_of(obj)
        face = _local_target(target[0], sub, body)
        notes = []
        obj.Shape = replace(base.Shape, faces, face, bool(obj.Refine), notes)
        curves.remember(obj, ("Faces",))
        self.note = tjoin(" ", notes)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def check(options):
    faces, target = options["faces"], options["target"]
    if not faces or not faces[1]:
        raise NeedsPick(tr("Select the faces to replace (faces of one body)."))
    if target is None:
        raise NeedsPick(tr("Select the target: a face of any body, or a plane."))


@stood.asked_for("feature")
def build(options, feature=None, name="ReplaceFace"):
    """Create the Replace Face step (or update ``feature``). Returns it."""
    options = with_defaults(options)
    check(options)
    source, names = options["faces"]
    body = bodies.body_of(source)
    if body is None:
        raise ReplaceFaceError(tr("The faces must be faces of a body."))
    if feature is not None and bodies.alive(feature) and bodies.body_of(feature) is not body:
        bodies.remove_step(feature)
        feature = None
    if feature is None or not bodies.alive(feature):
        feature = bodies.insert_after_tip(body, TYPE, name)
        ReplaceFaceFeature(feature)
        _attach_view_provider(feature)
    feature.Faces = (source, list(names))
    if bool(feature.TangentChain) != bool(options["tangent_chain"]):
        feature.TangentChain = bool(options["tangent_chain"])
    obj, sub = options["target"]
    current = feature.Target
    if not current or current[0] is not obj or (list(current[1]) or [""])[0] != sub:
        feature.Target = (obj, [sub])
    return feature


def read(feature):
    link = feature.Faces
    target = feature.Target
    return with_defaults(
        {
            "faces": (link[0], list(link[1])) if link else None,
            "tangent_chain": bool(feature.TangentChain),
            "target": (target[0], (list(target[1]) or [""])[0]) if target else None,
        }
    )


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .bodies_gui import StepViewProvider

        StepViewProvider(obj.ViewObject)
    except Exception:
        pass
