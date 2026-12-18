# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press/Pull geometry (outline 7.0, 9.1). Needs FreeCAD's Part module, no GUI.

What the selection means, as in Fusion's Press Pull:
  faces         -> move the faces along their normals by `distance`
                   (positive = outward = add material, negative = remove)
  edges         -> fillet the edges, `distance` is the radius
  a fillet face -> edit that fillet's radius

How faces are moved: the slab of material between each face and its offset
copy (exact prisms for planes, rings for cylinders, OpenCASCADE's offset with
fill for other surfaces) is fused to / cut from the body. Where a slab's side
does not continue a face that stays put, it leaves a "step": a sloped
neighbour, or the corner between two moved faces that share an edge. Fusion
extends the neighbours instead; Fission 180 does the same by removing the step
faces with OpenCASCADE's defeaturing (BRepAlgoAPI_Defeaturing), which extends
the adjacent faces until they meet. Spike 9.1 compared the alternatives:
BRepOffsetAPI_MakeOffsetShape (join Intersection) offsets every face of the
solid and per-face values (SetOffsetOnFace) are not reachable from Python;
LocOpe/BRepFeat need a profile; defeaturing works on the B-rep FreeCAD already
has and gives exact planes (golden models pp_multi_face_corner and
pp_slanted_neighbours).
"""
import math
from . import merge_faces

TOL = 1e-6


class PressPullError(ValueError):
    """The edit would not give a valid solid; the message says why and what to try."""


def face_normal(face):
    u0, u1, v0, v1 = face.ParameterRange
    return face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)


def slab(face, distance):
    """Solid between a face and its copy offset by `distance` along its outward normal.

    Planes and cylinders are built exactly (prism / revolved ring) so their side
    and end faces are true planes that merge with the neighbours when refined,
    like Fusion's result. Other surfaces use OpenCASCADE's offset with fill."""
    kind = type(face.Surface).__name__
    try:
        if kind == "Plane":
            solid = face.extrude(face_normal(face) * distance)
        elif kind == "Cylinder":
            solid = _cylinder_slab(face, distance)
        elif kind == "Sphere" and _whole_sphere(face):
            solid = _sphere_slab(face, distance)
        else:
            solid = face.makeOffsetShape(distance, TOL, False, False, 0, 0, True)
    except PressPullError:
        raise
    except Exception as exc:
        raise PressPullError(
            "This face cannot be offset by %g mm (%s). Try a smaller distance." % (distance, exc)
        )
    if solid.isNull() or solid.Volume < TOL:
        raise PressPullError("Offsetting this face by %g mm gives no material." % distance)
    return solid


def _cylinder_slab(face, distance):
    import FreeCAD as App
    import Part

    surf = face.Surface
    axis = App.Vector(surf.Axis).normalize()
    center = App.Vector(surf.Center)
    radius = surf.Radius
    u0, u1, v0, v1 = face.ParameterRange
    # Which way is "outward" for this face: away from the axis (a boss) or towards it (a hole)?
    um, vm = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    point = face.valueAt(um, vm)
    radial = point - (center + axis * axis.dot(point - center))
    outward_grows = face.normalAt(um, vm).dot(radial) > 0
    new_radius = radius + distance if outward_grows else radius - distance
    if new_radius <= TOL:
        raise PressPullError(
            "Pushing this round face by %g mm would shrink its radius (%g mm) to nothing. "
            "Use a distance smaller than the radius." % (distance, radius)
        )
    r_in, r_out = sorted((radius, new_radius))
    start = face.valueAt(u0, vm)
    direction = start - (center + axis * axis.dot(start - center))
    direction.normalize()
    bottom = center + axis * axis.dot(face.valueAt(u0, v0) - center)
    top = center + axis * axis.dot(face.valueAt(u0, v1) - center)
    profile = Part.Face(
        Part.makePolygon(
            [
                bottom + direction * r_in,
                bottom + direction * r_out,
                top + direction * r_out,
                top + direction * r_in,
                bottom + direction * r_in,
            ]
        )
    )
    sweep = math.degrees(u1 - u0)
    if sweep >= 360.0 - 1e-6:
        sweep = 360.0
    return profile.revolve(center, axis, sweep)


def _whole_sphere(face):
    """True for a full sphere (a ball): OpenCASCADE cannot offset it ("no closed bounds")."""
    radius = face.Surface.Radius
    return abs(face.Area - 4.0 * math.pi * radius * radius) < 1e-6 * max(1.0, face.Area)


def _sphere_slab(face, distance):
    """The shell between a ball's sphere and the sphere `distance` further out (or in)."""
    import Part

    surf = face.Surface
    center = surf.Center
    radius = surf.Radius
    point = face.valueAt(*_middle(face))
    outward_grows = face.normalAt(*_middle(face)).dot(point - center) > 0
    new_radius = radius + distance if outward_grows else radius - distance
    if new_radius <= TOL:
        raise PressPullError(
            "Pushing this ball by %g mm would shrink its radius (%g mm) to nothing. "
            "Use a distance smaller than the radius." % (distance, radius)
        )
    r_in, r_out = sorted((radius, new_radius))
    return Part.makeSphere(r_out, center).cut(Part.makeSphere(r_in, center))


def _middle(face):
    u0, u1, v0, v1 = face.ParameterRange
    return (u0 + u1) / 2.0, (v0 + v1) / 2.0


def press_pull(base, faces, distance, refine=True, report=None, pieces=None):
    """New shape: `base` with `faces` (Part.Face objects of base) moved by `distance` mm.

    Like Fusion, the faces next to the moved ones are extended (or trimmed) to meet them:
    a sloped side keeps its slope, two pulled faces that share an edge meet in a filled
    corner. The slabs give the moved faces; where a slab's side does not merge with an
    unmoved face it is a "step", and OpenCASCADE's defeaturing removes it by extending
    the neighbours until they meet (BRepAlgoAPI_Defeaturing). `report`, a list, gets a
    note when the neighbours could not be extended (the step then stays). `pieces`, a list,
    gets the material added or taken away (the slabs fused into one solid)."""
    if not faces:
        raise PressPullError("Select one or more faces to push or pull.")
    if abs(distance) < TOL:
        out = base.copy()
        place = out.Placement
        if not place.isIdentity():
            # The base's own placement (a primitive's) goes into the geometry: the feature's
            # Shape takes the feature's placement and would drop it (at 0, while the dialog
            # opens, the body jumped to the origin and a decal on it with it).
            out.Placement = type(place)()
            out.transformShape(place.toMatrix(), True)
        return out
    slabs = [slab(face, distance) for face in faces]
    tool = slabs[0] if len(slabs) == 1 else slabs[0].multiFuse(slabs[1:])
    if pieces is not None:
        pieces.append(tool)
    try:
        result = base.fuse(tool) if distance > 0 else base.cut(tool)
        if refine:
            result = merge_faces.refined(result)
    except Exception as exc:
        raise PressPullError("The kernel could not combine the result: %s" % exc)
    steps = step_faces(base, faces, slabs, result)
    if steps:
        healed = extend_neighbours(result, steps, refine)
        if healed is not None:
            result = healed
        elif report is not None:
            report.append(
                "The faces next to the moved ones could not be extended to meet them; "
                "the result keeps a step there."
            )
    check_result(base, result, distance)
    return result


def _same_surface(a, b, tol=1e-6):
    """True if two faces lie on the same plane or the same cylinder."""
    return _same_info(_surface_info(a), _surface_info(b), tol)


def _surface_info(face):
    """What _same_info compares, read once (face.Surface makes a new object every time:
    comparing every face of a filleted part with every other one cost 60 ms a preview).
    Directions and points are kept as plain (x, y, z) numbers: _same_info does the very sums
    FreeCAD's Vector does (x*x' + y*y' + z*z', in that order) without making a new Vector for
    every pair of faces it compares (S10-11)."""
    sa = face.Surface
    kind = type(sa).__name__
    if kind == "Plane":
        return (kind, _xyz(sa.Axis), _xyz(sa.Position), 0.0)
    if kind == "Cylinder":
        return (kind, _xyz(sa.Axis), _xyz(sa.Center), sa.Radius)
    if kind == "Sphere":
        return (kind, None, _xyz(sa.Center), sa.Radius)
    return (kind, None, None, 0.0)


def _xyz(vector):
    return (vector.x, vector.y, vector.z)


def _same_info(ia, ib, tol=1e-6):
    kind = ia[0]
    if kind != ib[0]:
        return False
    if kind == "Plane":
        (ax, ay, az), (bx, by, bz) = ia[1], ib[1]
        if abs(abs(ax * bx + ay * by + az * bz) - 1.0) > tol:
            return False
        (px, py, pz), (qx, qy, qz) = ia[2], ib[2]
        return abs((qx - px) * ax + (qy - py) * ay + (qz - pz) * az) < 1e-5
    if kind == "Cylinder":
        if abs(ia[3] - ib[3]) > 1e-5:
            return False
        (ax, ay, az), (bx, by, bz) = ia[1], ib[1]
        if abs(abs(ax * bx + ay * by + az * bz) - 1.0) > tol:
            return False
        (px, py, pz), (qx, qy, qz) = ia[2], ib[2]
        ox, oy, oz = qx - px, qy - py, qz - pz
        along = ox * ax + oy * ay + oz * az
        rx, ry, rz = ox - ax * along, oy - ay * along, oz - az * along
        return math.sqrt(rx * rx + ry * ry + rz * rz) < 1e-5
    if kind == "Sphere":
        (px, py, pz), (qx, qy, qz) = ia[2], ib[2]
        dx, dy, dz = qx - px, qy - py, qz - pz
        return abs(ia[3] - ib[3]) < 1e-5 and math.sqrt(dx * dx + dy * dy + dz * dz) < 1e-5
    return False


def _parallel_surface(a, b, tol=1e-6):
    """Parallel planes, or cylinders on the same axis (any radius): a face and its offset."""
    sa, sb = a.Surface, b.Surface
    kind = type(sa).__name__
    if kind != type(sb).__name__:
        return False
    if kind == "Plane":
        return abs(abs(sa.Axis.dot(sb.Axis)) - 1.0) < tol
    if kind == "Cylinder":
        if abs(abs(sa.Axis.dot(sb.Axis)) - 1.0) > tol:
            return False
        offset = sb.Center - sa.Center
        return (offset - sa.Axis * offset.dot(sa.Axis)).Length < 1e-5
    if kind == "Sphere":
        return (sb.Center - sa.Center).Length < 1e-5
    return _same_surface(a, b)


def _on_face(face, point, tol=1e-5):
    try:
        return face.isInside(point, tol, True)
    except Exception:
        return False


def step_faces(base, moved, slabs, result):
    """Faces of `result` left by the side of a slab that does not continue a face which
    stays where it is: they have to go (the neighbours are extended instead)."""
    unmoved, unmoved_info = _unmoved(base, moved)
    sides = []
    for face, solid in zip(moved, slabs):
        for side in solid.Faces:
            if _parallel_surface(side, face):
                continue  # the slab's bottom (the face itself) or its top (the moved face)
            sides.append(side)
    side_info = [_surface_info(side) for side in sides]
    # The unmoved faces by surface kind: a face is only ever on the same surface as one of
    # its own kind, so the others are not compared at all (S10-11)
    unmoved_by_kind = {}
    for u in unmoved_info:
        unmoved_by_kind.setdefault(u[0], []).append(u)
    steps = []
    for candidate in result.Faces:
        info = _surface_info(candidate)
        if any(_same_info(info, u) for u in unmoved_by_kind.get(info[0], ())):
            continue
        point = _inner_point(candidate)
        for side, si in zip(sides, side_info):
            if _same_info(info, si) and _on_face(side, point):
                steps.append(candidate)
                break
    return steps


_UNMOVED = {}  # the last base and moved faces -> (base, unmoved faces, their surfaces)


def _unmoved(base, moved):
    """The faces of `base` that stay, with their surfaces. Every preview of a drag asks
    this for the same base and faces: kept for the last one."""
    try:
        key = (base.hashCode(), tuple(m.hashCode() for m in moved))
    except Exception:
        key = None
    kept = _UNMOVED.get("last")
    if key is not None and kept is not None and kept[0] == key and kept[1].isSame(base):
        return kept[2], kept[3]
    unmoved = [f for f in base.Faces if not any(f.isSame(m) or same_face(f, m) for m in moved)]
    info = [_surface_info(u) for u in unmoved]
    if key is not None:
        _UNMOVED["last"] = (key, base, unmoved, info)
    return unmoved, info


def _inner_point(face):
    center = face.CenterOfMass
    if _on_face(face, center):
        return center
    u0, u1, v0, v1 = face.ParameterRange
    for i in range(1, 8):
        for j in range(1, 8):
            p = face.valueAt(u0 + (u1 - u0) * i / 8.0, v0 + (v1 - v0) * j / 8.0)
            if _on_face(face, p):
                return p
    return center


def extend_neighbours(shape, steps, refine=True):
    """`shape` without the step faces, its neighbours extended to close the gap
    (OpenCASCADE defeaturing). None if that fails or gives an invalid solid."""
    try:
        healed = shape.defeaturing(steps)
        if refine:
            healed = merge_faces.refined(healed)
    except Exception:
        return None
    if healed.isNull() or not healed.Solids or not healed.isValid():
        return None
    if len(healed.Solids) != len(shape.Solids):
        return None
    return healed


def check_result(base, result, distance):
    if result.isNull() or not result.Solids:
        raise PressPullError(
            "Pushing by %g mm would remove the whole body. Use a smaller distance." % distance
        )
    if len(result.Solids) > len(base.Solids):
        raise PressPullError(
            "Pushing by %g mm would cut the part into separate pieces (the offset collapses a "
            "wall). Use a smaller distance." % distance
        )
    if not result.isValid():
        raise PressPullError(
            "The result is not a valid solid. Try a smaller distance or fewer faces."
        )


def same_face(a, b, tol=1e-6):
    """Geometric identity check that survives re-computation (same surface, size, position)."""
    return _same_face(_Facts(a), _Facts(b), tol)


_UNREAD = object()


class _Facts:
    """What same_face and _same_surface read about one face, each read at most once. A pick
    compares one face with every face of the part: it is read once instead of once per face
    (S10-12). Each value is read only when first asked for, as same_face always did."""

    __slots__ = ("face", "_kind", "_area", "_center", "_info")

    def __init__(self, face):
        self.face = face
        self._kind = self._area = self._center = self._info = _UNREAD

    def kind(self):
        if self._kind is _UNREAD:
            self._kind = type(self.face.Surface)
        return self._kind

    def area(self):
        if self._area is _UNREAD:
            self._area = self.face.Area
        return self._area

    def center(self):
        if self._center is _UNREAD:
            self._center = self.face.CenterOfMass
        return self._center

    def info(self):
        if self._info is _UNREAD:
            self._info = _surface_info(self.face)
        return self._info


def _same_face(fa, fb, tol=1e-6):
    """same_face on two faces' _Facts."""
    if fa.face.isSame(fb.face):
        return True
    if fa.kind() is not fb.kind():
        return False
    if abs(fa.area() - fb.area()) > tol * max(1.0, fa.area()):
        return False
    return (fa.center() - fb.center()).Length < 1e-5


def face_names(shape, faces):
    """Element names ("Face3") in `shape` of the given faces, matched geometrically."""
    names = []
    for face in faces:
        for i, candidate in enumerate(shape.Faces, start=1):
            if same_face(face, candidate):
                names.append("Face%d" % i)
                break
        else:
            raise PressPullError("A selected face is not on the current end of the body.")
    return names


def is_round_blend(face):
    return type(face.Surface).__name__ in (
        "Cylinder",
        "Toroid",
        "SurfaceOfRevolution",
        "BSplineSurface",
        "OffsetSurface",
    )


def owning_fillet(body, face, fission180=False):
    """The Fillet/Chamfer feature of `body` that created `face`, or None.
    fission180: Fission 180's own fillet / chamfer step (fillet_sets.py) counts too.

    A face was made by a fillet if it exists in the fillet's result but not in
    the fillet's input (BaseFeature)."""
    kinds = ("FilletSets", "ChamferSets") if fission180 else ()
    known = _Facts(face)  # the clicked face, read once for every step it is compared in
    for feature in reversed(body.Group):
        if feature.TypeId not in ("PartDesign::Fillet", "PartDesign::Chamfer") and (
            getattr(feature, "Fission180Type", "") not in kinds
        ):
            continue
        base = feature.BaseFeature
        if base is None or feature.Shape.isNull():
            continue
        made_here = any(_same_face(known, _Facts(f)) for f in feature.Shape.Faces) and not any(
            _same_face(known, _Facts(f)) for f in base.Shape.Faces
        )
        if made_here:
            return feature
    return None


def describe(distance):
    return "%+.3g mm" % distance if not math.isnan(distance) else "?"


# -- picking faces while the preview shows the result --------------------------------------
def moved_surface(face, distance):
    """A face whose surface is `face`'s surface moved by `distance` (for matching clicks
    on the preview), or None for surfaces that are not planes or cylinders."""
    import Part

    kind = type(face.Surface).__name__
    try:
        if kind == "Plane":
            moved = face.copy()
            moved.translate(face_normal(face) * distance)
            return moved
        if kind == "Cylinder":
            surf = face.Surface
            u0, u1, v0, v1 = face.ParameterRange
            um, vm = (u0 + u1) / 2.0, (v0 + v1) / 2.0
            point = face.valueAt(um, vm)
            axis = surf.Axis
            radial = point - (surf.Center + axis * axis.dot(point - surf.Center))
            grows = face.normalAt(um, vm).dot(radial) > 0
            radius = surf.Radius + (distance if grows else -distance)
            if radius <= TOL:
                return None
            return Part.Cylinder(surf.Center, surf.Center + axis, radius).toShape()
        if kind == "Sphere":
            u, v = _middle(face)
            grows = face.normalAt(u, v).dot(face.valueAt(u, v) - face.Surface.Center) > 0
            radius = face.Surface.Radius + (distance if grows else -distance)
            if radius <= TOL:
                return None
            return Part.makeSphere(radius, face.Surface.Center)
    except Exception:
        return None
    return None


def match_pick(base, picked, point, selected=(), distance=0.0):
    """Which face of `base` a click on `picked` (a face of the preview) means: the base face
    on the same surface under the click point, else on the same surface, else a selected
    face whose moved copy was clicked. Returns "FaceN" or None."""
    known = _Facts(picked)  # the clicked face, read once for every face it is compared with
    for i, face in enumerate(base.Faces, start=1):
        if _same_face(_Facts(face), known):
            return "Face%d" % i  # the very same face: the part before any change
    candidates = []
    for i, face in enumerate(base.Faces, start=1):
        if _same_info(_surface_info(face), known.info()):
            candidates.append(("Face%d" % i, face))
    if point is not None:
        for name, face in candidates:
            if _on_face(face, point, 1e-4):
                return name
    if candidates:
        return candidates[0][0]
    for name in selected:
        try:
            moved = moved_surface(base.getElement(name), distance)
        except Exception:
            moved = None
        if moved is not None and _same_info(_surface_info(moved), known.info()):
            return name
    return None


def _normal_near(face, point):
    u, v = face.Surface.parameter(point)
    return face.normalAt(u, v)


def tangent_chain(shape, names):
    """The faces of `shape` reached from `names` across smooth (tangent) edges, like
    Fusion's Tangent Chain: picking one face of a filleted run picks the whole run."""
    faces = shape.Faces
    index = {"Face%d" % i: face for i, face in enumerate(faces, start=1)}
    # Each face's edges are listed once, and every edge is filed under its hashCode()
    # (the same for two edges that isSame), so finding the faces that share an edge is one
    # look-up instead of comparing every edge of every face (S10-04). The faces and edges are
    # still tried in the same order as before, so the chain comes out the same.
    edges_of = {name: face.Edges for name, face in index.items()}
    by_hash = {}
    for other_name, edges in edges_of.items():
        for e in edges:
            by_hash.setdefault(e.hashCode(), []).append((other_name, e))
    found = list(names)
    queue = list(names)
    while queue:
        name = queue.pop(0)
        face = index[name]
        # The edges of `face` that each other face shares, in face.Edges order
        shared = {}
        for edge in edges_of[name]:
            for other_name, e in by_hash.get(edge.hashCode(), ()):
                if other_name != name and edge.isSame(e):
                    mine = shared.setdefault(other_name, [])
                    if not mine or mine[-1] is not edge:
                        mine.append(edge)
        for other_name, other in index.items():
            if other_name in found or other_name not in shared:
                continue
            for edge in shared[other_name]:
                mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                try:
                    a = _normal_near(face, mid)
                    b = _normal_near(other, mid)
                except Exception:
                    continue
                if a.getAngle(b) < math.radians(1.0):
                    found.append(other_name)
                    queue.append(other_name)
                    break
    return found
