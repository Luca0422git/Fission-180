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
from . import flat_faces, merge_faces, seam_edges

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
    like Fusion's result. Other surfaces use OpenCASCADE's offset with fill. (A flat face
    is a plane whatever surface it has: a tapered extrude's B-spline wall, flat_faces.)"""
    kind = flat_faces.kind(face)
    try:
        if kind == "Plane":
            solid = face.extrude(face_normal(face) * distance)
        elif kind == "Cylinder":
            solid = _cylinder_slab(face, distance)
        elif kind == "Sphere" and _whole_sphere(face):
            solid = _sphere_slab(face, distance)
        elif kind == "Toroid" and _whole_torus(face):
            solid = _torus_slab(face, distance)
        elif kind == "Sphere" and _sphere_patch_slab(face, distance) is not None:
            solid = _sphere_patch_slab(face, distance)
        else:
            solid = _closed_solid(face.makeOffsetShape(distance, TOL, False, False, 0, 0, True))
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
    ring = profile.revolve(center, axis, sweep)
    if sweep < 360.0:
        # The ring must lie over the face: the middle of the face moved half way. Turned the
        # wrong way round (seen with a cylinder whose axis points down: a slot's round end
        # pulled out got the ring on the inside half, inside the part) it is turned back.
        normal = face.normalAt(um, vm)
        probe = point + normal * (distance / 2.0)
        if not ring.isInside(probe, 1e-6, True):
            other = profile.revolve(center, axis, -sweep)
            if other.isInside(probe, 1e-6, True):
                ring = other
    return ring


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


def _closed_solid(shape):
    """OpenCASCADE's offset with fill gives a closed shell, not a solid, for some faces (a
    piece of a sphere: a dome, a ball-shaped corner of a filleted box), turned inside out when
    the face's normal points into its sphere: make it a solid with a positive volume (it used
    to be read as "no material", so a dome or a rounded corner could not be moved)."""
    import Part

    if shape.isNull():
        return shape
    if not shape.Solids:
        shells = [s for s in shape.Shells if s.isClosed()]
        if len(shells) != 1:
            return shape
        from .shell_solid import solid_of

        shape = solid_of(shells[0])
    elif len(shape.Solids) == 1:
        shape = shape.Solids[0]
    if shape.Volume < 0:
        shape = shape.copy()
        shape.reverse()
    return shape


def _whole_torus(face):
    """True for a whole ring (a torus with no edge but its seams): no offset with fill."""
    return all(seam_edges.is_seam(edge, face) for edge in face.Edges)


def _torus_slab(face, distance):
    """The shell between a whole ring's surface and the ring `distance` further out (or in)."""
    import Part

    surf = face.Surface
    minor = surf.MinorRadius
    u, v = _middle(face)
    point = face.valueAt(u, v)
    axis = surf.Axis
    to_point = point - surf.Center
    radial = to_point - axis * axis.dot(to_point)
    radial.normalize()
    tube = point - (surf.Center + radial * surf.MajorRadius)
    outward_grows = face.normalAt(u, v).dot(tube) > 0
    new_minor = minor + distance if outward_grows else minor - distance
    if new_minor <= TOL or new_minor >= surf.MajorRadius:
        raise PressPullError(
            "Moving this ring by %g mm would make its tube %s. Use a smaller distance."
            % (distance, "vanish" if new_minor <= TOL else "fill its hole")
        )
    r_in, r_out = sorted((minor, new_minor))
    outer = Part.makeTorus(surf.MajorRadius, r_out, surf.Center, axis)
    return outer.cut(Part.makeTorus(surf.MajorRadius, r_in, surf.Center, axis))


_PATCH = {}  # the last sphere piece and distance -> its slab (slab() asks twice)


def _sphere_patch_slab(face, distance):
    """A piece of a sphere bounded by circles (a dome, the end of a rounded rod, the ball at
    a rounded corner): the shell between the sphere and the sphere `distance` further out,
    cut by the plane of each circle on the piece's side. Exact; the offset with fill gives
    the same volume with B-spline sides, which the boolean could not fuse with a dome on a
    cylinder ("Null shape"). None when an edge is not a circle or the volumes disagree."""
    import FreeCAD as App
    import Part

    key = (face.hashCode(), round(distance, 12))
    kept = _PATCH.get("last")
    if kept is not None and kept[0] == key and kept[1].isSame(face):
        return kept[2]
    _PATCH["last"] = (key, face, None)
    surf = face.Surface
    center = surf.Center
    radius = surf.Radius
    u, v = _middle(face)
    inside = face.valueAt(u, v)
    outward_grows = face.normalAt(u, v).dot(inside - center) > 0
    new_radius = radius + distance if outward_grows else radius - distance
    if new_radius <= TOL:
        return None
    r_in, r_out = sorted((radius, new_radius))
    size = 4.0 * r_out
    try:
        solid = Part.makeSphere(r_out, center).cut(Part.makeSphere(r_in, center))
        for edge in face.Edges:
            if seam_edges.is_seam(edge, face) or edge.Length < TOL:  # a seam, a pole
                continue
            if type(edge.Curve).__name__ != "Circle":
                return None
            circle = edge.Curve
            normal = circle.Axis
            if normal.dot(inside - circle.Center) < 0:
                normal = -normal
            # a box on the piece's side of the circle's plane
            box = Part.makeBox(2 * size, 2 * size, size, App.Vector(-size, -size, 0))
            box.Placement = App.Placement(circle.Center, App.Rotation(App.Vector(0, 0, 1), normal))
            solid = solid.common(box)
        if solid.isNull() or not solid.Solids:
            return None
        solid = solid.Solids[0] if len(solid.Solids) == 1 else solid
        check = _closed_solid(face.makeOffsetShape(distance, TOL, False, False, 0, 0, True))
        if abs(abs(check.Volume) - solid.Volume) > 1e-4 * max(1.0, solid.Volume):
            return None
    except Exception:
        return None
    _PATCH["last"] = (key, face, solid)
    return solid


def _middle(face):
    u0, u1, v0, v1 = face.ParameterRange
    return (u0 + u1) / 2.0, (v0 + v1) / 2.0


def press_pull(base, faces, distance, refine=True, report=None, pieces=None):
    """New shape: `base` with `faces` (Part.Face objects of base) moved by `distance` mm.
    (_press_pull does it; faces left on one freeform surface in two pieces, a side wall that
    was continued upward, are merged back into one: face_merge.py.)"""
    result = _press_pull(base, faces, distance, refine, report, pieces)
    if not refine or abs(distance) < TOL:
        return result
    from . import face_merge

    return face_merge.merge(result)


def _on_planes(base, faces):
    """(base, faces) with base's flat B-spline faces (a tapered extrude's or a loft's walls)
    rebuilt on their planes (flat_faces.as_planes): OpenCASCADE's defeaturing then carries
    the neighbours on exactly, and the result's walls are planes (a wall pulled 2 mm on
    Luca's tapered prism gave 9 faces before, its neighbours not carried on). Should
    OpenCASCADE refuse the planes, the faces as they are are tried (_press_pull)."""
    planar = flat_faces.as_planes(base)
    if planar is None or planar is base:
        return base, faces
    moved = []
    for face in faces:
        found = [i for i, f in enumerate(base.Faces) if f.isSame(face)]
        if len(found) != 1:
            return base, faces
        moved.append(planar.Faces[found[0]])
    return planar, moved


def _press_pull(base, faces, distance, refine=True, report=None, pieces=None):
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
    if not math.isfinite(distance):  # (OpenCASCADE never came back from "not a number")
        raise PressPullError("The distance is not a number.")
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
    base, faces = _baked(base, faces)
    planar, on = _on_planes(base, faces)
    if planar is not base:
        notes, made = [], []
        try:
            result = _moving(planar, on, distance, refine, notes, made)
        except Exception:
            result = None  # (OpenCASCADE refused the planes: the faces as they are, below)
        if result is not None:
            if report is not None:
                report.extend(notes)
            if pieces is not None:
                pieces.extend(made)
            return result
    return _moving(base, faces, distance, refine, report, pieces)


def _moving(base, faces, distance, refine, report, pieces):
    """_press_pull of a baked base."""
    if distance < 0:
        check_through(base, faces, distance)
    from . import presspull_blends

    try:
        rerounded = presspull_blends.change_radius(base, faces, distance, refine)
    except PressPullError:
        raise
    except Exception:
        rerounded = None
    if rerounded is not None:
        check_result(base, rerounded, distance)
        return rerounded

    # flat faces of an all-flat part (or every face of the part): their planes moved, the
    # neighbours carried on to meet them (presspull_planes.py; the slabs below left a step
    # along every edge of a polyhedron offset all over, and filled in a slanted neighbour)
    from . import presspull_planes

    try:
        flat = presspull_planes.press_pull(base, faces, distance)
        if flat is not None and refine:
            flat = merge_faces.refined(flat)
        if flat is not None:
            check_result(base, flat, distance)
            if pieces is not None:  # the material moved, for the dialog's red preview
                slabs = [slab(face, distance) for face in faces]
                pieces.append(slabs[0] if len(slabs) == 1 else slabs[0].multiFuse(slabs[1:]))
            return flat
    except presspull_planes.FaceGone as gone:
        return _face_gone(base, faces, distance, gone, refine, pieces)
    except PressPullError:
        pass
    except Exception:
        pass

    # many faces in separate places: piece by piece (presspull_local.py; a piece that needs a
    # note or cannot be done sends the whole part the plain way)
    from . import presspull_local

    try:
        local = presspull_local.press_pull(
            base,
            faces,
            distance,
            lambda shape, moved, value: press_pull(shape, moved, value, refine),
        )
    except PressPullError:
        local = None
    except Exception:
        local = None
    if local is not None:
        try:
            check_result(base, local, distance)
            if pieces is not None:  # the material moved, for the dialog's red preview
                slabs = [slab(face, distance) for face in faces]
                pieces.append(slabs[0] if len(slabs) == 1 else slabs[0].multiFuse(slabs[1:]))
            return local
        except PressPullError:
            pass

    def move(shape, moved, value):
        return _move(shape, moved, value, refine, None, pieces)

    try:
        rounded = presspull_blends.press_pull(base, faces, distance, move, refine)
    except PressPullError:
        rounded = None
    except Exception:
        rounded = None
    if rounded is not None:
        try:
            check_result(base, rounded, distance)
            return rounded
        except PressPullError:
            pass
        if pieces:
            del pieces[:]
    return _move(base, faces, distance, refine, report, pieces)


def _face_gone(base, faces, distance, gone, refine, pieces):
    """The moved faces shrink to nothing before `distance` (presspull_planes.FaceGone). A pocket
    filled, or a boss taken away, on the way there is right, however much further the faces were
    asked to go: the material moved is just that. Anything else (a chamfer pulled out past the
    sharp edge, the top of a roof pulled up past its ridge) is refused: it came back with a
    step sticking out of the part."""
    try:
        there = gone.net.result(distance)
        slabs = [slab(face, distance) for face in faces]
        tool = slabs[0] if len(slabs) == 1 else slabs[0].multiFuse(slabs[1:])
        plain = _combine(base, tool, distance)
        if abs(plain.Volume - there.Volume) < 1e-6 * max(1.0, abs(there.Volume)):
            if refine:
                there = merge_faces.refined(there)
            check_result(base, there, distance)
            if pieces is not None:
                pieces.append(tool)
            return there
    except Exception:
        pass
    raise PressPullError(
        "Moved by %.4g mm, nothing is left of %s: the faces next to %s meet. Use a smaller "
        "distance." % (
            math.copysign(gone.reach, distance),
            "this face" if len(faces) == 1 else "these faces",
            "it" if len(faces) == 1 else "them",
        )
    )


def check_through(base, faces, distance):
    """A flat face pushed in as deep as the part reaches behind it, or deeper, goes through
    the whole part: refused (Fusion refuses it too). The cut by its slab left whatever stood
    outside the face's outline (a drafted side's wedge: a plate pushed 500 mm down came back
    as a 0.9 mm sliver, "done"). How deep the part reaches is read off its bounding box (at
    least as deep as the part: only a push that surely goes through is refused)."""
    import itertools

    box = base.BoundBox
    corners = [
        (x, y, z)
        for x, y, z in itertools.product(
            (box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax)
        )
    ]
    for face in faces:
        if not flat_faces.flat(face) or not face.Vertexes:
            continue
        n = face_normal(face)
        p = face.Vertexes[0].Point
        depth = max((p.x - x) * n.x + (p.y - y) * n.y + (p.z - z) * n.z for x, y, z in corners)
        if -distance >= depth - 1e-7:
            raise PressPullError(
                "Pushing this face in by %g mm goes through the whole part: it is %.4g mm deep "
                "behind the face. Use a smaller distance, between -%.4g and 0."
                % (-distance, depth, depth)
            )


def _baked(base, faces):
    """`base` with its own placement put into the geometry (a revolve of a sketch on the Front
    plane comes turned), and the same faces of it. OpenCASCADE's offset of a face that carries
    a turn failed ("BRepOffsetAPI_MakeOffsetShape not done": a dome made by Revolve could not
    be pulled); the result of a boolean is in this form anyway."""
    place = base.Placement
    if place.isIdentity():
        return base, faces
    all_faces = base.Faces
    where = []
    for face in faces:
        for i, f in enumerate(all_faces):
            if f.isSame(face):
                where.append(i)
                break
        else:
            return base, faces  # a face not of this shape: left as it was
    baked = base.copy()
    baked.Placement = type(place)()
    baked.transformShape(place.toMatrix(), True)
    moved = baked.Faces
    return baked, [moved[i] for i in where]


def _move(base, faces, distance, refine=True, report=None, pieces=None):
    """press_pull without the rounds along the faces: slabs, then the steps removed."""
    slabs = [slab(face, distance) for face in faces]
    tool = slabs[0] if len(slabs) == 1 else slabs[0].multiFuse(slabs[1:])
    if pieces is not None:
        pieces.append(tool)
    try:
        result = _combine(base, tool, distance)
        if refine:
            result = merge_faces.refined(result)
    except Exception as exc:
        raise PressPullError("The kernel could not combine the result: %s" % exc)
    if abs(result.Volume - base.Volume) < 1e-3 * abs(tool.Volume):
        # The boolean came back with (almost) nothing added or taken: OpenCASCADE lost its way
        # on the surface the slab shares with the face (a wavy B-spline top pushed 2 mm in:
        # +0.003 mm^3, and that passed for a result). Freeform faces are cut by their moved
        # surface instead; otherwise it is an error, never a silent no-op.
        split = _split_off(base, faces, slabs, distance, refine) if distance < 0 else None
        if split is None and distance < 0 and freeform_corner(base, faces):
            split = _cut_down(base, faces, distance, refine)
            if split is not None and not 0.2 < (split.Volume - base.Volume) / -tool.Volume < 5.0:
                split = None
        if split is None and distance > 0:
            split = _add_clipped(base, faces, distance, refine)
        if split is None:
            raise PressPullError(
                "The kernel could not move these faces by %g mm. Try another distance." % distance
            )
        result = split
    steps = step_faces(base, faces, slabs, result)
    smooth = _tangent_neighbours(base, faces)
    from . import kernel_limit

    # The end of a thread, pulled: the thread's helicoids cannot be carried on (OpenCASCADE
    # tried for minutes, 2026-12-22): the end grows straight on, with the outline it has.
    wound = kernel_limit.winding_neighbours(base, faces) if steps else []
    corner = bool(steps) and not wound and freeform_corner(base, faces)
    if corner:
        # The faces of a loft or a finished form round a flat top: OpenCASCADE never came back
        # from carrying them on until they meet (2026-12-23). A push needs no carrying on: the
        # part is cut off along the moved plane. A pull goes straight on, and the note says so.
        whole = _cut_down(base, faces, distance, refine) if distance < 0 else None
        if whole is not None and _near_steps(result, whole, steps, distance):
            result, steps = whole, []
            if report is not None and _pushed_away(base, faces, distance):
                report.append(_ROUND_GONE)
    elif steps and not wound:
        healed = extend_neighbours(result, steps, refine)
        if healed is not None and not _near_steps(result, healed, steps, distance):
            healed = None
        # (a step can be left all the same: OpenCASCADE closed some gaps and not others)
        left = steps if healed is None else step_faces(base, faces, slabs, healed)
        if left:
            other = _split_off if distance < 0 else _add_clipped
            args = (base, faces, slabs) if distance < 0 else (base, faces)
            whole = other(*args, distance, refine)
            if whole is not None:
                healed, left = whole, []
        if healed is not None:
            result, steps = healed, left
        elif smooth and distance < 0:
            raise PressPullError(_TANGENT_PUSH % abs(distance))
    if smooth and distance > 0:
        result = _keep_inside_neighbours(base, result, faces, smooth, refine)
        if steps:  # the neighbour going on along its surface may have closed the step
            steps = step_faces(base, faces, slabs, result)
    exact = (wound or corner) and all(flat_faces.flat(face) for face in faces)  # (prisms: nothing to doubt)
    if steps and not exact and not _clean(result) and _clean(base):
        # the step's side runs through its neighbour (a wavy wall pulled out next to flat
        # ones): isValid() does not see it, but later steps go wrong on such a part
        raise PressPullError(
            "The faces next to the moved ones cannot be extended to meet them at %g mm. Try a "
            "smaller distance." % distance
        )
    if steps and report is not None:
        report.append(
            "The faces next to the moved ones could not be extended to meet them; "
            "the result keeps a step there."
        )
    check_result(base, result, distance)
    return result


def freeform_corner(base, faces):
    """Do two bounded freeform faces next to a moved face meet each other at a corner of it? To
    close a step there OpenCASCADE carries both on and looks for where they meet."""
    from . import presspull_blends

    try:
        index = presspull_blends._Index(base)
        moved = [index.which(f) for f in faces]
        near = {j for i in moved if i is not None for j, _edge in index.neighbours(i)} - set(moved)
        free = {
            j
            for j in near
            if type(index.faces[j].Surface).__name__ in ("BSplineSurface", "BezierSurface")
            and not flat_faces.flat(index.faces[j])
        }
        return any(k in free for j in free for k, _edge in index.neighbours(j) if k != j)
    except Exception:
        return False


def _cut_down(base, faces, distance, refine=True):
    """A push of flat faces between freeform ones: the part cut along the moved planes, without
    the pieces that carry the faces. The slab straight under a face is too narrow where the
    sides lean in towards it (the top of a loft), and left a rim standing. None when a face is
    not flat or the result is not believable (the step then stays, with the note)."""
    from . import split

    if not all(flat_faces.flat(face) for face in faces):
        return None
    try:
        size = 2.0 * base.BoundBox.DiagonalLength
        middle = base.BoundBox.Center
        sheets = []
        for face in faces:
            normal = face_normal(face)
            on = face.Vertexes[0].Point + normal * distance
            on = middle + normal * (on - middle).dot(normal)
            sheets.append(_square(on, normal, size))
        pieces = split.split_shape(base, sheets)
    except Exception:
        return None
    return _without(base, faces, pieces, refine)


_ROUND_GONE = (
    "The narrow faces round the moved one (a rounding, a bevel) are gone: it was pushed deeper than "
    "they reach. Put the Fillet or Chamfer after this step to have it on the new edge."
)


def _pushed_away(base, faces, distance):
    """Does a neighbour of a pushed flat face lie wholly above the face's new place?"""
    from . import presspull_blends

    try:
        index = presspull_blends._Index(base)
        moved = [index.which(f) for f in faces]
        for i in moved:
            normal = face_normal(index.faces[i])
            on = index.faces[i].Vertexes[0].Point + normal * distance
            for j, _edge in index.neighbours(i):
                if j not in moved and all(
                    (v.Point - on).dot(normal) > 1e-6 for v in index.faces[j].Vertexes
                ):
                    return True
    except Exception:
        pass
    return False


def _square(middle, normal, size):
    """A flat square face, `size` wide, round `middle`."""
    import FreeCAD as App
    import Part

    turn = App.Rotation(App.Vector(0, 0, 1), normal)
    corners = ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5), (-0.5, -0.5))
    points = [middle + turn.multVec(App.Vector(x * size, y * size, 0)) for x, y in corners]
    return Part.Face(Part.makePolygon(points))


_TANGENT_PUSH = (
    "A face next to this one runs smoothly into it and cannot reach it once it is pushed in "
    "by %g mm (it would have to grow back into the part). Turn on Tangent Chain to push "
    "them together, or pull instead."
)


def _tangent_neighbours(base, faces):
    """[(moved face, neighbour)] for every face that stays put and meets a moved face smoothly
    (tangent) along an edge: a cylinder under a dome, a flat side running into a round end."""
    from . import presspull_blends

    out = []
    try:
        index = presspull_blends._Index(base)
        moved = [index.which(f) for f in faces]
        if None in moved:
            return out
        for i in moved:
            for j, edge in index.neighbours(i):
                if j in moved or any(n is index.faces[j] for _f, n in out):
                    continue
                if presspull_blends.smooth(index.faces[i], index.faces[j], edge):
                    point = index.point(j)
                    if presspull_blends._on_surface(
                        index.faces[i], point
                    ) and presspull_blends._facing(index.faces[j], index.faces[i], point):
                        # the other part of a split face, on the very same surface: no
                        # neighbour to extend; the moved part leaves a step wall beside it
                        continue
                    out.append((index.faces[i], index.faces[j]))
    except Exception:
        return []
    return out


def _clean(shape):
    """OpenCASCADE's own check for booleans: False when faces cross each other."""
    try:
        shape.check(True)
        return True
    except Exception:
        return False


def _inside_of(face, size):
    """The material side of `face`'s whole surface, as a solid `size` across (planes,
    cylinders, spheres), or None for other surfaces."""
    import FreeCAD as App
    import Part

    surf = flat_faces.surface(face)
    kind = type(surf).__name__
    u, v = _middle(face)
    point = face.valueAt(u, v)
    normal = face.normalAt(u, v)
    big = Part.makeBox(2 * size, 2 * size, 2 * size, point - App.Vector(size, size, size))
    if kind == "Plane":
        # (made where it goes: translate() only sets the Placement, which the next line set)
        box = Part.makeBox(2 * size, 2 * size, size, App.Vector(-size, -size, -size))
        box.Placement = App.Placement(point, App.Rotation(App.Vector(0, 0, 1), normal))
        return box
    if kind == "Cylinder":
        axis = App.Vector(surf.Axis).normalize()
        foot = surf.Center + axis * axis.dot(point - surf.Center)
        solid = Part.makeCylinder(surf.Radius, 2 * size, foot - axis * size, axis)
        inside = normal.dot(point - foot) > 0  # normal away from the axis: material inside
        return solid if inside else big.cut(solid)
    if kind == "Sphere":
        ball = Part.makeSphere(surf.Radius, surf.Center)
        return ball if normal.dot(point - surf.Center) > 0 else big.cut(ball)
    return None


def _keep_inside_neighbours(base, result, faces, smooth, refine=True):
    """A pulled face with a neighbour tangent to it (a dome on a cylinder): the neighbour goes
    on along its own surface until it meets the moved face, as Fusion extends a face it keeps
    (the cylinder grows taller, the dome is a smaller cap of the larger ball). OpenCASCADE could
    take the other meeting point instead, the moved face grown back over its neighbour (the
    larger ball bulging past the cylinder). The material added next to each such neighbour is
    kept on the neighbour's side of its surface."""
    size = 2.0 * max(1.0, result.BoundBox.DiagonalLength)
    try:
        added = result.cut(base)
    except Exception:
        return result
    over = []
    for moved, neighbour in smooth:
        inside = _inside_of(neighbour, size)
        if inside is None:
            continue
        for piece in added.Solids:
            if piece.distToShape(moved)[0] > 1e-4:
                continue  # material added at another face
            try:
                extra = piece.cut(inside)
            except Exception:
                continue
            if not extra.isNull() and extra.Volume > TOL:
                over.append(extra)
    if not over:
        return result
    try:
        trimmed = result.cut(over[0].multiFuse(over[1:]) if len(over) > 1 else over[0])
        if refine:
            trimmed = merge_faces.refined(trimmed)
    except Exception:
        return result
    if trimmed.isNull() or not trimmed.isValid() or len(trimmed.Solids) != len(result.Solids):
        return result
    return trimmed


def _combine(base, tool, distance):
    """base + tool (pulled) or base - tool (pushed). A slab lies on the face it was made
    from; where that face is curved the plain boolean can fail on the shared surface (a dome
    pulled out: "Null shape"): it is tried again with a small fuzzy tolerance."""
    try:
        result = base.fuse(tool) if distance > 0 else base.cut(tool)
        if not result.isNull() and result.Solids:
            return result
    except Exception:
        pass
    fuzzy = 1e-5 * max(1.0, base.BoundBox.DiagonalLength)
    return base.fuse(tool, fuzzy) if distance > 0 else base.cut(tool, fuzzy)


def _same_surface(a, b, tol=1e-6):
    """True if two faces lie on the same plane or the same cylinder."""
    return _same_info(_surface_info(a), _surface_info(b), tol)


def _surface_info(face):
    """What _same_info compares, read once (face.Surface makes a new object every time:
    comparing every face of a filleted part with every other one cost 60 ms a preview).
    Directions and points are kept as plain (x, y, z) numbers: _same_info does the very sums
    FreeCAD's Vector does (x*x' + y*y' + z*z', in that order) without making a new Vector for
    every pair of faces it compares (S10-11)."""
    sa = flat_faces.surface(face)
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
    sa, sb = flat_faces.surface(a), flat_faces.surface(b)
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
        analytic = type(face.Surface).__name__ in _ANALYTIC
        walls = _split_edges(face, unmoved)
        for side in solid.Faces:
            if analytic and _parallel_surface(side, face):
                continue  # the slab's bottom (the face itself) or its top (the moved face)
            if not analytic and _cap_of(side, face):
                continue  # the same for a cone, a ring, a freeform face...
            if walls and _stands_on(side, walls):
                continue  # beside the rest of a split face: a wall, as in Fusion, no step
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
            if si[0] in _ANALYTIC:
                if _same_info(info, si) and _on_face(side, point):
                    steps.append(candidate)
                    break
            elif info[0] not in _ANALYTIC and _lies_on(candidate, point, side):
                # The side of the slab of a cone, a ring, a freeform face (OpenCASCADE makes
                # it a B-spline): compared point by point. Before, only planes, cylinders and
                # spheres were compared, so such a side stayed in the result as a step (a cone
                # pulled out got a lip at both ends instead of longer neighbours).
                if not _on_unmoved(candidate, point, unmoved_by_kind.get(info[0], ())):
                    steps.append(candidate)
                break
    return steps


_ANALYTIC = ("Plane", "Cylinder", "Sphere")


def _split_edges(face, unmoved):
    """Edges of `face` it shares with a face that stays and lies on the same surface (the
    other part of a split face): moved, the face leaves a wall there, which is no step."""
    out = []
    info = _surface_info(face)
    for other in unmoved:
        if not other.BoundBox.intersect(face.BoundBox):
            continue
        same = _same_info(info, _surface_info(other)) if info[0] in _ANALYTIC else False
        if not same:
            continue
        for edge in face.Edges:
            if any(edge.isSame(e) for e in other.Edges):
                out.append(edge)
    return out


def _stands_on(side, edges, tol=1e-6):
    """True if the slab side `side` contains one of `edges` (it rises from it)."""
    for edge in edges:
        mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
        if _on_face(side, mid, tol * 10) and any(
            (e.valueAt((e.FirstParameter + e.LastParameter) / 2.0) - mid).Length < 1e-5
            for e in side.Edges
        ):
            return True
    return False


def _cap_of(side, face):
    """True if `side`, a face of the slab of `face`, is its bottom (the face) or its top (the
    moved face) rather than one of its sides: a cap's normal follows the face's normal, a
    side (made along the face's normals) is square to it."""
    try:
        point = _inner_point(side)
        u, v = side.Surface.parameter(point)
        own = side.normalAt(u, v)
        fu, fv = face.Surface.parameter(point)
        across = face.Surface.normal(fu, fv)
    except Exception:
        return False
    return abs(own.dot(across)) > 0.7


def _lies_on(candidate, point, side, tol=1e-4):
    """True if `candidate` (a face of the result) lies on `side`: its inner point is on it and
    the two normals agree there."""
    if not _on_face(side, point, tol):
        return False
    try:
        u, v = side.Surface.parameter(point)
        cu, cv = candidate.Surface.parameter(point)
        return abs(side.Surface.normal(u, v).dot(candidate.Surface.normal(cu, cv))) > 0.999
    except Exception:
        return True


def _on_unmoved(candidate, point, unmoved_info):
    """True if `candidate` lies on the surface of a face that stays put (it continues it)."""
    for info in unmoved_info:
        face = info[-1] if len(info) > 4 else None
        if face is None:
            continue
        # on its surface, not only inside its edges (a column's side going on up a side wall
        # extruded from the same curve continues it, as a plane's does: it is no step)
        try:
            u, v = face.Surface.parameter(point)
            if (face.Surface.value(u, v) - point).Length > 1e-5:
                continue
            cu, cv = candidate.Surface.parameter(point)
            if abs(face.normalAt(u, v).dot(candidate.normalAt(cu, cv))) > 0.999:
                return True
        except Exception:
            if _lies_on(candidate, point, face):
                return True
    return False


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
    # a face of the part is matched with isSame first (a pick is a face of this very part);
    # same_face (kind, area, centre) only for what isSame did not find, each face read once:
    # with 100 holes picked it compared areas 5,000 times, 2.4 s of every preview
    hashes = {m.hashCode() for m in moved}
    by_hash = {}
    for f in base.Faces:
        by_hash.setdefault(f.hashCode(), []).append(f)
    left = [m for m in moved if not any(m.isSame(f) for f in by_hash.get(m.hashCode(), ()))]
    left_facts = [_Facts(m) for m in left]
    unmoved = []
    for f in base.Faces:
        if f.hashCode() in hashes and any(f.isSame(m) for m in moved):
            continue
        if left_facts:
            facts = _Facts(f)
            if any(_same_face(facts, m) for m in left_facts):
                continue
        unmoved.append(f)
    info = [_surface_info(u) for u in unmoved]
    # a freeform face also keeps the face itself: it is compared point by point
    info = [i if i[0] in _ANALYTIC else i + (u,) for i, u in zip(info, unmoved)]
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
    # a thin ring or strip the grid misses (a 0.5 mm ledge round a dome): the middle of the
    # largest triangle of the face's own mesh, projected onto the face
    try:
        points, triangles = face.tessellate(0.05 * max(1e-3, face.BoundBox.DiagonalLength))
        best = None
        for a, b, c in triangles:
            pa, pb, pc = points[a], points[b], points[c]
            area = (pb - pa).cross(pc - pa).Length
            if best is None or area > best[0]:
                best = (area, (pa + pb + pc) * (1.0 / 3.0))
        if best is not None:
            u, v = face.Surface.parameter(best[1])
            p = face.valueAt(u, v)
            if _on_face(face, p):
                return p
    except Exception:
        pass
    return center


def _near_steps(before, after, steps, distance):
    """False when taking the steps away changed far more than the wedges beside them: the
    neighbours were carried on to a place far away and something else went with them (a cone
    on a cone pushed 0.01 mm lost 137 mm3; a chamfered box got a chamfer filled in). A wedge
    is at most as wide as the step is high over the neighbour's slope: 20 times allows slopes
    down to a degree and a half."""
    room = 20.0 * abs(distance) * sum(step.Area for step in steps)
    return abs(after.Volume - before.Volume) <= room + 1e-6 * max(1.0, abs(before.Volume))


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
    if len(healed.Faces) == len(shape.Faces) and abs(healed.Volume - shape.Volume) < 1e-9 * max(
        1.0, abs(shape.Volume)
    ):
        # Defeaturing can give the shape back unchanged and call it done (a neighbour it
        # cannot extend: a bounded B-spline); that is no success: the step is still there
        return None
    if len(healed.Solids) != len(shape.Solids):
        return None
    return healed


def _extended_offset_sheet(face, distance, grow=0.5, count=24):
    """A sheet on `face`'s surface moved `distance` along its normal, reaching past the face's
    edges by `grow` of its size each way. Exact where the surface can be continued exactly (a
    B-spline surface, a B-spline extruded or turned: surface_extend.py): the offset surface of
    the continued surface, the very offset of the face inside its edges. Otherwise an
    interpolated B-spline through the moved points (1e-7 of the volume)."""
    import Part

    from . import surface_extend

    extended = surface_extend.extended_face(face, grow)
    if extended is not None:
        try:
            flip = -1.0 if face.Orientation == "Reversed" else 1.0
            offset = Part.OffsetSurface(extended.Surface, distance * flip)
            sheet = offset.toShape(*extended.ParameterRange)
            if sheet.isValid() and sheet.Area > TOL:
                return sheet
        except Exception:
            pass

    surf = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    du, dv = (u1 - u0) * grow, (v1 - v0) * grow
    flip = -1.0 if face.Orientation == "Reversed" else 1.0
    rows = []
    for i in range(count + 1):
        u = u0 - du + (u1 - u0 + 2 * du) * i / count
        row = []
        for j in range(count + 1):
            v = v0 - dv + (v1 - v0 + 2 * dv) * j / count
            row.append(surf.value(u, v) + surf.normal(u, v) * (distance * flip))
        rows.append(row)
    sheet = Part.BSplineSurface()
    sheet.interpolate(rows)
    return sheet.toShape()


def _split_off(base, faces, slabs, distance, refine=True):
    """A push into freeform faces (a B-spline, an extruded spline) whose edges lean over
    their neighbours: the moved face would have to grow past its edge to meet the neighbour,
    and OpenCASCADE cannot grow a bounded surface, so a sliver stayed under the step (an arch
    40 mm wide pushed 5 mm in kept 440 mm^3 too much). Instead the part is split by each
    face's surface moved by `distance` and continued past its edges, and the pieces on the
    faces are taken away. None when that does not give a believable result (the step then
    stays, with the note)."""
    from BOPTools import SplitAPI

    if any(type(f.Surface).__name__ in _ANALYTIC for f in faces):
        return None  # analytic surfaces are not bounded: they were not the trouble
    try:
        sheets = [_extended_offset_sheet(f, distance) for f in faces]
        pieces = SplitAPI.slice(base, sheets, "Split").Solids
    except Exception:
        return None
    # what goes is the slab and the slivers beside it, nothing more
    slab_volume = sum(abs(s.Volume) for s in slabs)
    area = sum(f.Area for f in faces)
    return _without(
        base, faces, pieces, refine, (0.5 * slab_volume, slab_volume + 0.5 * abs(distance) * area)
    )


def _without(base, faces, pieces, refine, between=None):
    """The pieces of `base`, cut along the moved faces, that do not carry the faces, as one
    shape; None when that is no sound solid, or when what goes is not `between` two volumes."""
    if len(pieces) < 2:
        return None
    points = [_vertex(_inner_point(f)) for f in faces]
    gone, kept = [], []
    for piece in pieces:
        touches = any(piece.distToShape(p)[0] < 1e-4 for p in points)
        (gone if touches else kept).append(piece)
    if not gone or not kept:
        return None
    if between is not None and not between[0] < sum(p.Volume for p in gone) < between[1]:
        return None
    try:
        result = kept[0].multiFuse(kept[1:]) if len(kept) > 1 else kept[0]
        if refine:
            result = merge_faces.refined(result)
    except Exception:
        return None
    if result.isNull() or not result.isValid() or len(result.Solids) != len(base.Solids):
        return None
    return result


def _add_clipped(base, faces, distance, refine=True):
    """A pull of freeform faces whose neighbours cannot be extended to meet them (the moved
    face would have to grow past its edge, a bounded B-spline cannot): the slab is made from
    the face continued past its edges (surface_extend: exactly), added, and what sticks out
    past the neighbours' surfaces (continued the same way) is cut away. None when a surface
    cannot be continued or the result is not believable."""
    from BOPTools import SplitAPI

    from . import presspull_blends, surface_extend

    if any(type(f.Surface).__name__ in _ANALYTIC for f in faces):
        return None
    try:
        index = presspull_blends._Index(base)
        moved = [index.which(f) for f in faces]
        if None in moved:
            return None
        neighbours = []
        for i in moved:
            for j, _edge in index.neighbours(i):
                if j not in moved and j not in neighbours:
                    neighbours.append(j)
        sheets = []
        for j in neighbours:
            sheet = surface_extend.neighbour_sheet(index.faces[j], 1.0)
            if sheet is None:
                return None
            sheets.append(sheet)
        big = []
        for face in faces:
            extended = surface_extend.extended_face(face, 0.5)
            if extended is None:
                return None
            # (the continued face is the bare surface, always forward: a reversed face's
            # outside is the other way)
            flip = -1.0 if face.Orientation == "Reversed" else 1.0
            big.append(
                _closed_solid(
                    extended.makeOffsetShape(distance * flip, TOL, False, False, 0, 0, True)
                )
            )
        grown = base.fuse(big)
        pieces = SplitAPI.slice(grown, sheets, "Split").Solids
    except Exception:
        return None
    kept = []
    for piece in pieces:
        try:
            inside = piece.common(base)
        except Exception:
            return None
        # the part and the slab over the face are one piece; what stuck out past a neighbour
        # is a piece of slab alone (it touches the face's edge, but holds none of the part)
        if not inside.isNull() and inside.Volume > TOL:
            kept.append(piece)
    if not kept:
        return None
    try:
        result = kept[0].multiFuse(kept[1:]) if len(kept) > 1 else kept[0]
        if refine:
            result = merge_faces.refined(result)
    except Exception:
        return None
    if result.isNull() or not result.isValid() or len(result.Solids) != len(base.Solids):
        return None
    slab_volume = sum(abs(slab(f, distance).Volume) for f in faces)
    added = result.Volume - base.Volume
    area = sum(f.Area for f in faces)
    if not (0.5 * slab_volume < added < slab_volume + 0.5 * abs(distance) * area):
        return None
    return result


def _vertex(point):
    import Part

    return Part.Vertex(point)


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
    # a pull adds material and a push takes it away: a result the other way round is wrong
    # (a slab turned inside out, a neighbour extended the wrong way), never shown as right
    slack = 1e-6 * max(1.0, abs(base.Volume))
    if (distance > 0 and result.Volume < base.Volume - slack) or (
        distance < 0 and result.Volume > base.Volume + slack
    ):
        raise PressPullError(
            "Moving these faces by %g mm did not give a sensible solid (it %s material). "
            "Try a smaller distance or fewer faces."
            % (distance, "lost" if distance > 0 else "gained")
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

    kind = flat_faces.kind(face)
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
