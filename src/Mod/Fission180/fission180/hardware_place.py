# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a click puts a hardware part (INSERT > Hardware...). No Qt.

Fusion's Insert Fastener takes "a circular edge, a cylindrical or conical face" (Autodesk's
Insert Fastener reference); for a countersunk fastener the edge of the cone. So does this:

  a round edge       of a hole (its rim, the edge between a countersink and the hole, the
                     edge of a counterbore's floor) or of a boss / shaft end
  a hole's wall      the cylinder of a hole, a counterbore or a tapped hole
  a countersink or a chamfer on a hole's rim   (the cone)
  a shaft's side     the part goes to the shaft's end nearest the click
  a flat face        the part goes where it was clicked, square to the face
  a screw            (any face or edge of a screw put in by Hardware, a nut or a washer
                     being placed) the part goes onto the screw: on its axis, past the
                     parts the screw holds and the washers already on it, facing the tip
                     (Insert Fastener takes "another fastener")
  a sketch point     the part stands on the point, along the sketch's normal (out of the
                     face the sketch is on); Flip turns it round (Insert Fastener takes "a
                     sketch point")

Whatever part of a hole was clicked, the whole hole is read: every round face on its axis,
from the opening nearest the click inwards (its "stack": countersink, counterbore, the hole
itself). The part goes on the axis at that opening, out of the part is +z, and the caller
learns the hole's own diameter (the size is taken from it: Fusion's Size Automatic), how
deep a counterbore is and how wide and steep a countersink is (the head seats in it).

The report this fixes (book parity report, Hot End): "my attempt to place an M3x20
countersunk screw on the chamfered rim did not pick the rim": only the top edge of a rim on
a flat face was taken; a click that landed on the chamfer's face, on its lower edge or on
the hole's wall was refused.
"""

import math

import FreeCAD as App

from . import bodies, hole
from .hardware_core import HardwareError
from .i18n import tr

TOL = 1e-6
PROBE = 0.05  # mm beside a rim where the material is looked for
ROUND = ("Part::GeomCylinder", "Part::GeomCone")
WAITING = (
    tr("Click a hole (its rim, its wall or its countersink), a round edge, a shaft, a flat "
    "face of the part or a sketch point (a nut or a washer: a screw).")
)
SHANK_GAP = 0.02  # mm around a screw's shank the parts it holds are looked for from
SKETCH = "Sketcher::SketchObject"


def global_shape(obj):
    """`obj`'s shape in design coordinates (copied only when it must be moved there: a copy
    of a plate with hundreds of holes takes tens of milliseconds). Never changed in place."""
    shape = obj.Shape
    parent = obj.getParentGeoFeatureGroup()
    if parent is not None:
        place = parent.getGlobalPlacement()
        if not place.isIdentity():
            shape = shape.copy()
            shape.transformShape(place.toMatrix())
    return shape


def _perpendicular(axis):
    other = App.Vector(1, 0, 0) if abs(axis.x) < 0.9 else App.Vector(0, 1, 0)
    side = axis.cross(other)
    side.normalize()
    return side


def _inside(shape, point):
    try:
        if not shape.BoundBox.isInside(point):
            return False  # (a classifier of the whole solid is built on every isInside)
        return shape.isInside(point, 1e-7, False)
    except Exception:
        return False


def _on_face(shape, point, normal, tol=1e-6, faces=None):
    """True when `point` lies on a flat face of `shape` (of `faces`, when given) square to
    `normal`."""
    import Part

    vertex = Part.Vertex(point)
    for face in shape.Faces if faces is None else faces:
        try:
            box = face.BoundBox  # (first: most faces are far away)
            box.enlarge(1e-3)
            if not box.isInside(point):
                continue
            if face.Surface.TypeId != "Part::GeomPlane":
                continue
            if abs(hole.face_normal_at(face, point).dot(normal)) < 1.0 - 1e-9:
                continue
            if face.distToShape(vertex)[0] <= tol:
                return True
        except Exception:
            continue
    return False


def _type(thing, attr):
    return getattr(getattr(thing, attr, None), "TypeId", "")


def _axis_of(surface):
    """(a point on the axis, its direction) of a cylinder or a cone."""
    axis = App.Vector(surface.Axis)
    axis.normalize()
    if surface.TypeId == "Part::GeomCone":
        return App.Vector(surface.Apex), axis
    return App.Vector(surface.Center), axis


def _on_line(point, origin, axis, tol=1e-6):
    return (point - origin).cross(axis).Length <= tol


def _internal(face):
    """True for the wall of a hole: the face's normal points towards its axis."""
    origin, axis = _axis_of(face.Surface)
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    point = face.valueAt(u, v)
    out = point - (origin + axis * (point - origin).dot(axis))
    return face.normalAt(u, v).dot(out) < 0


def _rings(face, origin, axis):
    """[(position along the axis, radius)] of the round edges of a face, lowest first."""
    found = []
    for edge in face.Edges:
        if _type(edge, "Curve") != "Part::GeomCircle":
            continue
        centre = App.Vector(edge.Curve.Center)
        if not _on_line(centre, origin, axis, 1e-5):
            continue
        found.append(((centre - origin).dot(axis), float(edge.Curve.Radius)))
    if face.Surface.TypeId == "Part::GeomCone" and len({round(z, 6) for z, _r in found}) < 2:
        found.append(((App.Vector(face.Surface.Apex) - origin).dot(axis), 0.0))  # a pointed end
    return sorted(found)


class _Piece:
    """One round face (or the two halves of one) on a hole's axis: from z0 (radius r0) to z1
    (radius r1) along the axis."""

    def __init__(self, face, name, origin, axis):
        rings = _rings(face, origin, axis)
        self.face, self.name = face, name
        self.cone = face.Surface.TypeId == "Part::GeomCone"
        self.ok = len(rings) >= 2 and rings[-1][0] - rings[0][0] > TOL
        if self.ok:
            (self.z0, self.r0), (self.z1, self.r1) = rings[0], rings[-1]


def _stack(shape, origin, axis, internal):
    """The round faces on this axis (holes' walls when `internal`, else shafts' sides)."""
    found = []
    for i, face in enumerate(shape.Faces):
        try:
            surface = face.Surface  # (read once: each read makes a new object)
        except Exception:
            continue
        if surface.TypeId not in ROUND:
            continue
        base, direction = _axis_of(surface)
        if abs(abs(direction.dot(axis)) - 1.0) > 1e-9 or not _on_line(base, origin, axis, 1e-5):
            continue
        try:
            if _internal(face) != internal:
                continue
        except Exception:
            continue
        piece = _Piece(face, "Face%d" % (i + 1), origin, axis)
        if piece.ok:
            found.append(piece)
    return found


def _chain(pieces, seed):
    """The pieces that touch end to end with `seed` (one hole; another hole further along
    the same axis is another chain)."""
    chain = [seed]
    lo, hi = seed.z0, seed.z1
    rest = [p for p in pieces if p is not seed]
    grown = True
    while grown:
        grown = False
        for p in list(rest):
            if p.z0 <= hi + 1e-5 and p.z1 >= lo - 1e-5:
                chain.append(p)
                rest.remove(p)
                lo, hi = min(lo, p.z0), max(hi, p.z1)
                grown = True
    return chain, lo, hi


def _flat_beside(shape, centre, axis, radius, normal):
    """A point on the flat face around an opening (just outside its rim), or None."""
    side = _perpendicular(axis)
    other = axis.cross(side)
    near = _faces_near(shape, centre, radius + 2.0 * PROBE)  # (once, not per probe)
    for k in range(8):
        a = math.pi / 4.0 * k
        point = centre + (side * math.cos(a) + other * math.sin(a)) * (radius + PROBE)
        if _on_face(shape, point, normal, faces=near):
            return point
    return None


def _faces_near(shape, point, reach):
    """The faces of `shape` whose boxes come within `reach` of `point`."""
    found = []
    for face in shape.Faces:
        try:
            box = face.BoundBox
            box.enlarge(reach + 1e-3)
            if box.isInside(point):
                found.append(face)
        except Exception:
            continue
    return found


def _hole_place(shape, body, seed, ref, every=False):
    """The place a click on a hole gives (seed: one of its walls; ref: where it was
    clicked); `every`: the places at each of its openings (the hole read once), nearest
    first."""
    origin, axis = _axis_of(seed.Surface)
    pieces = _stack(shape, origin, axis, True)
    mine = [p for p in pieces if p.face.isSame(seed)]
    if not mine:
        raise HardwareError(tr("That hole could not be read. Click its rim on a flat face."))
    chain, lo, hi = _chain(pieces, mine[0])
    ends = []
    for z, out in ((lo, axis * -1.0), (hi, axis)):
        point = origin + axis * z
        if not _inside(shape, point + out * PROBE):  # open: no material beyond it
            ends.append((abs((ref - origin).dot(axis) - z), z, out))
    if not ends:
        raise HardwareError(tr("That hole is closed at both ends: nothing can be put into it."))
    ends.sort(key=lambda e: e[0])
    if every:
        found = []
        for _gap, z, normal in ends:
            try:
                found.append(_opening(shape, body, chain, origin, axis, z, normal))
            except HardwareError:
                continue
        return found
    _gap, z_open, normal = ends[0]
    return _opening(shape, body, chain, origin, axis, z_open, normal)


def _opening(shape, body, chain, origin, axis, z_open, normal):
    """The place at one opening of a hole (chain: its round faces on the axis)."""
    centre = origin + axis * z_open

    def depth(z):
        return abs(z - z_open)

    # the pieces from the opening inwards: (depth at the top, depth at the bottom, radius at
    # the top, radius at the bottom, a cone?)
    steps = {}
    for p in chain:
        top = (p.z0, p.r0) if depth(p.z0) < depth(p.z1) else (p.z1, p.r1)
        bottom = (p.z1, p.r1) if top[0] == p.z0 else (p.z0, p.r0)
        key = (round(depth(top[0]), 5), round(depth(bottom[0]), 5))
        steps[key] = (depth(top[0]), depth(bottom[0]), top[1], bottom[1], p.cone, p.name)
    order = [steps[k] for k in sorted(steps)]
    first = order[0]
    if first[0] > 1e-5:
        raise HardwareError(tr("That hole could not be read. Click its rim on a flat face."))
    top_diameter = 2.0 * first[2]
    place = {
        "center": centre,
        "normal": normal,
        "body": body,
        "rim": True,
        "diameter": top_diameter,
        "is_hole": True,
        "face_point": _flat_beside(shape, centre, axis, first[2], normal),
        "hole_diameter": top_diameter,
        "cbore_depth": None,
        "cone": None,
        "face": first[5],
    }
    after = order[1] if len(order) > 1 else None
    if first[4]:  # a countersink or a chamfer: the hole is what comes below it
        height = first[1] - first[0]
        place["cone"] = {
            "top_diameter": top_diameter,
            "bottom_diameter": 2.0 * first[3],
            "depth": height,
            "half_angle": math.degrees(math.atan2(first[2] - first[3], height)),
        }
        place["hole_diameter"] = 2.0 * first[3]
        if after is not None and not after[4] and after[2] < first[3] - 1e-6:
            place["hole_diameter"] = 2.0 * after[2]
    elif after is not None and not after[4] and after[2] < first[2] - 1e-6:
        place["cbore_depth"] = first[1] - first[0]  # a counterbore over a narrower hole
        place["hole_diameter"] = 2.0 * after[2]
    return place


def hole_ends(obj, sub):
    """The places of a hole's wall `sub` (a cylinder or a cone of a hole) at each opening of
    its hole, nearest first to nothing in particular: the hole is read once (the preview
    under the pointer keeps them and takes the one nearer the pointer). [] for anything
    else."""
    try:
        body = bodies.body_of(obj)
        shape = global_shape(obj)
        face = shape.getElement(sub)
        if body is None or _type(face, "Surface") not in ROUND or not _internal(face):
            return []
        return _hole_place(shape, body, face, face.CenterOfMass, every=True)
    except HardwareError:
        return []
    except Exception:
        return []


def _shaft_place(shape, body, seed, ref):
    """A click on a shaft's side: the part goes to the shaft's end nearest the click (a free
    end: out of the shaft; an end at a shoulder: away from the shoulder)."""
    origin, axis = _axis_of(seed.Surface)
    piece = _Piece(seed, "", origin, axis)
    if not piece.ok or piece.cone:
        raise HardwareError(tr("Click a round edge, a hole or the side of a round shaft."))
    radius = piece.r0
    ends = []
    for z, out in ((piece.z0, axis * -1.0), (piece.z1, axis)):
        point = origin + axis * z + _perpendicular(axis) * (radius - PROBE)
        free = not _inside(shape, point + out * PROBE)
        ends.append((abs((ref - origin).dot(axis) - z), z, out if free else out * -1.0, free))
    _gap, z_end, normal, free = min(ends, key=lambda e: e[0])
    centre = origin + axis * z_end
    side = _perpendicular(axis)
    face_point = None
    for r in (radius - PROBE, radius + PROBE):
        if _on_face(shape, centre + side * r, normal):
            face_point = centre + side * r
            break
    return {
        "center": centre,
        "normal": normal,
        "body": body,
        "rim": True,
        "diameter": 2.0 * radius,
        "is_hole": False,
        "face_point": face_point,
        "hole_diameter": 2.0 * radius,
        "cbore_depth": None,
        "cone": None,
        "face": "",
        "shoulder": not free,
    }


def _edge_place(shape, body, edge):
    """A round edge without a hole's wall beside it (a boss's or a shaft's edge, a rim cut
    by a fillet): on its axis, out of the part the side with no material."""
    curve = edge.Curve
    center = App.Vector(curve.Center)
    axis = App.Vector(curve.Axis)
    axis.normalize()
    r = curve.Radius
    side = _perpendicular(axis)
    rim = center + side * r
    outside = rim + side * PROBE
    inside = rim - side * PROBE
    if _inside(shape, outside - axis * PROBE) or _inside(shape, inside - axis * PROBE):
        normal = axis
    else:
        normal = axis * -1.0
    # a hole's rim has material outside the circle (under the face) and none inside it; the
    # foot of a boss has material on both sides (and the boss above): a shaft at a shoulder
    below_out = _inside(shape, outside - normal * PROBE)
    below_in = _inside(shape, inside - normal * PROBE)
    is_hole = below_out and not below_in
    face_point = None
    for point in (outside, inside):
        if _on_face(shape, point, normal):
            face_point = point
            break
    return {
        "center": center,
        "normal": normal,
        "body": body,
        "rim": True,
        "diameter": 2.0 * r,
        "is_hole": is_hole,
        "face_point": face_point,
        "hole_diameter": 2.0 * r,
        "cbore_depth": None,
        "cone": None,
        "face": "",
        "shoulder": below_out and below_in,
    }


# -- a screw put in by Hardware: a nut or a washer goes onto it --------------------------------
def fastener_at(obj):
    """(Hardware step, its options, the clicked body) when `obj` is (in) a part put in by
    INSERT > Hardware, or one of its occurrences; else None."""
    import json

    try:
        body = bodies.body_of(obj) if obj is not None else None
        if body is None:
            return None
        source = body
        try:
            from . import instances

            source = instances.source_body(body) or body
        except Exception:
            source = body
        for step in source.Group:
            if getattr(step, "Fission180Type", "") == "Hardware":
                meta = json.loads(getattr(step, "Fission180Hardware", "") or "{}")
                return step, meta.get("options", {}), body
    except Exception:
        return None
    return None


def fastener_step(body):
    """The Hardware step a screw's body (or an occurrence's body) repeats, or None."""
    found = fastener_at(body)
    return found[0] if found is not None else None


def is_shank(obj):
    """True for a screw put in by Hardware (what a nut or a washer goes onto)."""
    found = fastener_at(obj)
    if found is None:
        return False
    from . import hardware_core as core

    return core.with_defaults(found[1])["kind"] in core.SHANK_KINDS


def _screw_line(options, body):
    """(point under the head, direction towards the tip, shank length, thread radius) of a
    screw in design coordinates."""
    from . import hardware, hardware_core as core

    o = core.with_defaults(options)
    step = fastener_step(body)
    lift = hardware.lift_of(step) if step is not None else 0.0
    own = body.getGlobalPlacement().multiply(hardware.local_placement(o, lift))
    bottom, _top = core.extent(o)
    tip = own.Rotation.multVec(App.Vector(0, 0, -1))
    radius = 0.5 * float(core.thread_diameter(o["standard"], o["size"]))
    return App.Vector(own.Base), tip, -float(bottom), radius


def _solid_bodies(doc, skip_bodies):
    for obj in doc.Objects:
        if obj.TypeId != "PartDesign::Body" or obj.Name in skip_bodies:
            continue
        try:
            if obj.Shape.isNull() or not obj.Shape.Solids:
                continue
        except Exception:
            continue
        yield obj


def _spans(shape, origin, direction):
    """(least, most) of `shape` along a line through origin in direction (its corners and
    points along its edges)."""
    values = [(v.Point - origin).dot(direction) for v in shape.Vertexes]
    for edge in shape.Edges:
        try:
            values += [(p - origin).dot(direction) for p in edge.discretize(12)]
        except Exception:
            continue
    return (min(values), max(values)) if values else None


def stack_intervals(doc, head, tip, length, radius, skip_bodies=()):
    """[(start, end)] along the screw (0 under the head, towards the tip) of the solids in a
    ring around its shank (the parts it holds, washers on it), every body but
    `skip_bodies` (names)."""
    import Part

    reach = max(2.0 * radius, radius + 1.0)
    span = length + 2.0 * reach
    start = head - tip * reach
    outer = Part.makeCylinder(reach, span, start, tip)
    inner = Part.makeCylinder(radius + SHANK_GAP, span, start, tip)
    ring = outer.cut(inner)
    box = ring.BoundBox
    found = []
    for body in _solid_bodies(doc, set(skip_bodies)):
        try:
            shape = global_shape(body)
            if not shape.BoundBox.intersect(box):
                continue
            common = shape.common(ring)
            if common.isNull() or common.Volume < 1e-9:
                continue
            for solid in common.Solids or [common]:
                found_span = _spans(solid, head, tip)
                if found_span is not None:
                    found.append(found_span)
        except Exception:
            continue
    return found


def screw_side(found, point):
    """Which side of a screw a click at `point` is on: "head" on its head (at or above the
    underside of the head), else "tip"."""
    if point is None:
        return "tip"
    _step, options, body = found
    head, tip, _length, _radius = _screw_line(options, body)
    return "head" if (App.Vector(point) - head).dot(tip) <= 1e-6 else "tip"


def _fastener_place(found, skip=(), point=None, stack="auto", lifted=0.0):
    """A nut or a washer put onto a screw. At the end (stack "tip", and always for a nut):
    on the screw's axis, past the parts it holds and the washers already on it
    (stack_end), facing the screw's tip. Under the head (stack "head", or auto and the click
    on the head; a washer only): right under the head, facing it (the caller moves the screw
    out by the washer's thickness: Fusion's top stack); `lifted`: how far this part has
    already moved the screw out (its own place stays where the head was)."""
    from . import components, hardware_core as core

    step, options, body = found
    o = core.with_defaults(options)
    if o["kind"] not in core.SHANK_KINDS:
        raise HardwareError(tr("A nut or a washer goes onto a screw: click a screw."))
    head, tip, length, radius = _screw_line(o, body)
    side = screw_side(found, point) if stack == "auto" else stack
    place = {
        "body": body,
        "rim": True,
        "diameter": 2.0 * radius,
        "is_hole": False,
        "face_point": None,
        "hole_diameter": 2.0 * radius,
        "cbore_depth": None,
        "cone": None,
        "face": "",
        "shoulder": False,
        "fastener": {k: o[k] for k in ("kind", "standard", "size", "thread", "length")},
        "screw": step.Name,
        "side": side,
        "too_short": False,
    }
    if side == "head":
        out = tip * -1.0
        place.update(center=head - out * float(lifted or 0.0), normal=out)
        return place
    skip_bodies = {body.Name}
    for part in skip or ():
        try:
            skip_bodies.update(b.Name for b in components.bodies_in(part.Document, part))
        except Exception:
            continue
    spans = stack_intervals(body.Document, head, tip, length, radius, skip_bodies)
    end = core.stack_end(spans)
    place.update(center=head + tip * end, normal=App.Vector(tip), too_short=end > length + 1e-6)
    return place


def similar_screws(obj, place, point=None):
    """Fusion's fastener group: the other occurrences of the screw a nut or a washer was put
    on (a part on one goes on all, as on every screw of one insert): [(object, element,
    point)], the point where the click was, moved onto each."""
    found = fastener_at(obj)
    if found is None or not place.get("fastener"):
        return []
    from . import components, instances

    step, _options, body = found
    try:
        source = components.container_of(bodies.body_of(step))  # the screw as inserted
    except Exception:
        return []
    mine = components.container_of(body)
    at = App.Vector(point) if point is not None else App.Vector(place["center"])
    to_mine = body.getGlobalPlacement().inverse()
    out = []
    for part in [source] + list(instances.instances_of(source)):
        if part is None or part is mine:
            continue
        try:
            bodies_here = components.bodies_in(part.Document, part)
            if not bodies_here or bodies_here[0].Tip is None:
                continue
            other = bodies_here[0]
            moved = other.getGlobalPlacement().multVec(to_mine.multVec(at))
            out.append((other.Tip, "Face1", moved))
        except Exception:
            continue
    out.sort(key=lambda f: (round(f[2].x, 5), round(f[2].y, 5), round(f[2].z, 5)))
    return out


# -- a sketch point ------------------------------------------------------------------------------
def is_sketch_point(obj, sub):
    return obj is not None and getattr(obj, "TypeId", "") == SKETCH and sub.startswith("Vertex")


def _sketch_place(obj, sub):
    """A sketch's point: the part stands on it along the sketch's normal (out of the face the
    sketch is on); its hole can be made when a flat face of the sketch's body is there."""
    try:
        vertex = global_shape(obj).getElement(sub)
    except Exception:
        raise HardwareError(tr("That sketch point is gone. Click the point again."))
    if vertex is None or not hasattr(vertex, "Point"):
        raise HardwareError(WAITING)
    point = App.Vector(vertex.Point)
    normal = obj.getGlobalPlacement().Rotation.multVec(App.Vector(0, 0, 1))
    normal.normalize()
    body = bodies.body_of(obj)
    face_point = None
    try:
        if body is not None and not body.Shape.isNull() and body.Shape.Solids:
            if _on_face(global_shape(body), point, normal, 1e-5):
                face_point = App.Vector(point)
    except Exception:
        face_point = None
    return {
        "center": point,
        "normal": normal,
        "body": body,
        "rim": False,
        "diameter": None,
        "is_hole": False,
        "face_point": face_point,
        "hole_diameter": None,
        "cbore_depth": None,
        "cone": None,
        "face": "",
        "sketch": True,
    }


def spot(obj, sub, point=None, skip=(), stack="auto", lifted=None):
    """Where a click puts the part: {"center", "normal" (out of the part), "body", "rim"
    (round: a hole, a shaft or a round edge), "diameter" (of the opening), "is_hole",
    "face_point" (a point on the flat face the hole is drilled from, None when there is
    none), "hole_diameter" (of the hole itself, below a counterbore or a countersink),
    "cbore_depth", "cone" ({"top_diameter", "bottom_diameter", "depth", "half_angle"}),
    "face" (a wall of the hole, to find it again)}, all in design coordinates; on a screw
    also "fastener" (the screw's options), "screw" (its Hardware step) and "side" ("head":
    under its head, "tip"), on a sketch point "sketch". `skip`: components left out of a
    screw's stack (the part being placed and its occurrences); `stack`: the side on a screw
    ("auto": by the click); `lifted`: {screw step name: mm} this part moved screws out by.
    Raises HardwareError when the click is nothing a part can go on."""
    import Part

    if obj is None or not sub:
        raise HardwareError(WAITING)
    if is_sketch_point(obj, sub):
        return _sketch_place(obj, sub)
    found = fastener_at(obj)
    if found is not None:
        by = (lifted or {}).get(found[0].Name, 0.0)
        return _fastener_place(found, skip, point, stack, by)
    body = bodies.body_of(obj)
    if body is None or obj.Shape.isNull() or not obj.Shape.Solids:
        raise HardwareError(tr("Click a hole, a round edge or a flat face of a solid body."))
    shape = global_shape(obj)
    try:
        element = shape.getElement(sub)
    except Exception:
        raise HardwareError(tr("That edge or face is gone. Click the part again."))
    if sub.startswith("Edge"):
        if _type(element, "Curve") != "Part::GeomCircle":
            raise HardwareError(
                tr("That edge is not round. Click a hole, a round edge or a flat face.")
            )
        ref = App.Vector(element.Curve.Center)
        walls = []
        for face in shape.ancestorsOfType(element, Part.Face):
            if _type(face, "Surface") in ROUND and _on_line(ref, *_axis_of(face.Surface), 1e-5):
                walls.append(face)
        holes = [f for f in walls if _internal(f)]
        if holes:
            try:
                return _hole_place(shape, body, holes[0], ref)
            except HardwareError:
                pass  # a hole cut into by something else: its rim alone, as a round edge
        return _edge_place(shape, body, element)
    if not sub.startswith("Face"):
        raise HardwareError(WAITING)
    kind = _type(element, "Surface")
    if kind in ROUND:
        ref = App.Vector(point) if point is not None else element.CenterOfMass
        if _internal(element):
            return _hole_place(shape, body, element, ref)
        if kind == "Part::GeomCylinder":
            return _shaft_place(shape, body, element, ref)
        raise HardwareError(
            tr("That cone is not a hole's countersink. Click a hole, a round edge or a flat face.")
        )
    if kind != "Part::GeomPlane":
        raise HardwareError(tr("That face is curved. Click a hole, a round edge or a flat face."))
    if point is None:
        point = element.CenterOfMass
    point = hole.snap_to_face(element, point)
    normal = hole.face_normal_at(element, point)
    return {
        "center": App.Vector(point),
        "normal": normal,
        "body": body,
        "rim": False,
        "diameter": None,
        "is_hole": False,
        "face_point": App.Vector(point),
        "hole_diameter": None,
        "cbore_depth": None,
        "cone": None,
        "face": "",
    }


def _same(a, b, tol=1e-4):
    if (a is None) != (b is None):
        return False
    return a is None or abs(a - b) <= tol


def similar(obj, place):
    """Fusion's Select Similar: every other hole like the one clicked that opens on the same
    face: [(sub, centre)] (a wall of each hole and where it opens), in a steady order."""
    if not place.get("is_hole") or not place.get("face"):
        return []
    shape = global_shape(obj)
    normal = place["normal"]
    centre = place["center"]
    seen = [centre]
    found = []
    for i, face in enumerate(shape.Faces):
        if _type(face, "Surface") not in ROUND:
            continue
        try:
            origin, axis = _axis_of(face.Surface)
            if abs(abs(axis.dot(normal)) - 1.0) > 1e-9 or not _internal(face):
                continue
            at = origin + axis * (centre - origin).dot(axis)  # its axis in the opening's plane
            if any((at - p).Length < 1e-5 for p in seen):
                continue
            other = _hole_place(shape, place["body"], face, at)
        except HardwareError:
            continue
        except Exception:
            continue
        if abs((other["center"] - centre).dot(normal)) > 1e-5:
            continue  # it opens on another level
        if other["normal"].dot(normal) < 1.0 - 1e-9:
            continue
        if not _same(other["diameter"], place["diameter"]):
            continue
        if not _same(other["hole_diameter"], place["hole_diameter"]):
            continue
        if not _same(other["cbore_depth"], place["cbore_depth"]):
            continue
        if (other["cone"] is None) != (place["cone"] is None):
            continue
        seen.append(other["center"])
        found.append((other["face"] or "Face%d" % (i + 1), other["center"]))
    found.sort(key=lambda f: (round(f[1].x, 5), round(f[1].y, 5), round(f[1].z, 5)))
    return found


def thread_of_hole(place, tol=1e-3):
    """(thread type, size) of the Thread step on the hole a click found ("ansi", "1/4" for a
    1/4-20 UNC on its wall), or None. A threaded hole says what goes in it: the hole's own
    diameter is the thread's minor diameter (or the tap drill, or what the person drilled),
    and a size read from it alone took the counterbore of a #5 head for the book's Tesla
    Turbine wall's 1/4-20 holes (0.241 in)."""
    try:
        from . import thread, thread_tables

        body = place.get("body")
        centre = App.Vector(place["center"])
        radius = 0.5 * float(place.get("hole_diameter") or place.get("diameter") or 0.0)
        if body is None or radius <= 0.0:
            return None
        plc = body.getGlobalPlacement()
        for step in body.Group:
            if not thread.is_thread(step):
                continue
            record = thread.computed(step)
            for one in record.get("threads", []):
                if not one.get("internal"):
                    continue
                base = plc.multVec(App.Vector(*one["base"]))
                axis = plc.Rotation.multVec(App.Vector(*one["axis"]))
                off = (centre - base) - axis * (centre - base).dot(axis)
                if off.Length > max(tol, 0.05 * radius):
                    continue
                if abs(float(one.get("radius", 0.0)) - radius) > max(0.1 * radius, 0.2):
                    continue
                standard = step.Standard or "iso"
                found = thread_tables.find(standard, record.get("designation", ""))
                if found is not None:
                    return standard, found.size
    except Exception:
        return None
    return None
