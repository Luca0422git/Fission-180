# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Rib and Web as one Fission 180 PartDesign feature (FreeCAD has neither). No GUI code:
the Rib / Web commands and the golden-model builder both call this module.

Rib: an open sketch curve (a chain of lines and arcs). The rib is `thickness` thick across
the sketch plane (Symmetric about it, or One Side) and grows in the sketch plane, square to
the curve's chord, from the curve to the part: To Next fills up to the nearest faces (a
gusset in a corner), Depth grows it that far. Its ends are carried on along the curve until
they meet the part, so a rib drawn short of the walls still meets them. Flip turns the
growing side round (by default it grows towards the part).

Web: a network of open sketch curves. Each curve is `thickness` thick in the sketch plane
(Symmetric about the curve, or One Side) and grows square to the sketch plane: To Next down
to the nearest faces, Depth that far. Extend Curves carries the free ends of the curves on
until they meet the part. Flip turns the growing direction round (by default towards the
part).

Both always join the body (Fusion's rib and web have no operation choice). What would not
touch the part, or To Next with nothing to stop at, is refused with the reason.

Draft and base fillet (Fusion's plastic options of Rib and Web): a Draft Angle tilts the two
side faces so the rib or web gets narrower along the pull direction (the way a mould comes
off it). The pull direction is a plane or flat face (its outward side, as for Draft), or by
default the way from the part to the curve; Flip Pull turns it round. The thickness is
measured at the bottom (where the rib meets the part) or, with Thickness At "top", at its far
end. Each side tilts by the angle about the rib's middle, so the rib keeps its centre. A
Rib's pull must run along its sketch plane, a Web's across it. The Fillet Radius rounds the
edges where the rib or web meets the part (0 = none).

Options (dict, see DEFAULTS): kind (rib | web), thickness, thickness_side (symmetric |
one_side), flip_side, depth_type (to_next | depth), depth, flip, extend, draft_angle (deg),
pull ((object, element) or None), flip_pull, thickness_at (bottom | top), fillet (radius).
"""

import math

import json

import FreeCAD as App

from . import bodies, curves, extrude, stood
from . import blend_beside, merge_faces
from .i18n import tjoin, tr

KINDS = ("rib", "web")
SIDES = ("symmetric", "one_side")
DEPTHS = ("to_next", "depth")
THICKNESS_AT = ("bottom", "top")
DEFAULTS = {
    "kind": "rib",
    "thickness": 2.0,
    "thickness_side": "symmetric",
    "flip_side": False,
    "depth_type": "to_next",
    "depth": 10.0,
    "flip": False,
    "extend": True,
    "chain": True,
    "draft_angle": 0.0,
    "pull": None,
    "flip_pull": False,
    "thickness_at": "bottom",
    "fillet": 0.0,
}
MAX_DRAFT = 30.0

META = "Fission180Rib"
FP_TYPE = "PartDesign::FeaturePython"
TOL = 1e-6

owner_body = extrude.owner_body
is_sketch = extrude.is_sketch


class RibError(ValueError):
    """The rib / web cannot be built as asked; the message says why and what to do."""


def options_with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in (options or {}).items() if v is not None})
    for name, allowed in (
        ("kind", KINDS),
        ("thickness_side", SIDES),
        ("depth_type", DEPTHS),
        ("thickness_at", THICKNESS_AT),
    ):
        if merged[name] not in allowed:
            raise RibError("unknown %s %r" % (name, merged[name]))  # no-tr
    for name in ("thickness", "depth", "draft_angle", "fillet"):
        merged[name] = float(merged[name])
    for name in ("flip_side", "flip", "extend", "chain", "flip_pull"):
        merged[name] = bool(merged[name])
    return merged


def check_options(options):
    if options["thickness"] <= 1e-6:
        raise RibError(tr("The thickness must be more than 0."))
    if options["depth_type"] == "depth" and options["depth"] <= 1e-6:
        raise RibError(tr("The depth must be more than 0."))
    if not -1e-9 <= options["draft_angle"] <= MAX_DRAFT:
        raise RibError(tr("The draft angle must be from 0 to {angle} degrees.", angle="%g" % MAX_DRAFT))
    if options["fillet"] < -1e-9:
        raise RibError(tr("The fillet radius cannot be less than 0."))


def _which(options, of_rib, of_web):
    """The text for a rib or the one for a web (whole sentences: languages bend both words)."""
    return of_web if options["kind"] == "web" else of_rib


# -- the curves and their plane ------------------------------------------------------------------
def sketch_of(refs):
    """The one sketch all curves belong to (its plane is the rib's plane)."""
    refs = curves.normalize(refs)
    if not refs:
        raise RibError(tr("Select a curve: click an open sketch line or arc."))
    objs = {obj.Name: obj for obj, _ in refs}
    if len(objs) != 1:
        raise RibError(tr("Pick curves of one sketch: they must lie in one plane."))
    obj = list(objs.values())[0]
    if not is_sketch(obj):
        raise RibError(tr("Pick sketch curves: a rib is drawn as an open line in a sketch."))
    return obj


def plane_of(sketch):
    """(a point, unit normal) of a sketch's plane, global. A sketch on the Front plane that
    counts Fusion's way (extrude.fusion_side) has its normal turned round, as for Extrude:
    One Side goes away from the front, where a positive extrude of such a sketch went."""
    placement = stood.place_of(sketch)
    normal = placement.Rotation.multVec(App.Vector(0, 0, 1))
    normal.normalize()
    return App.Vector(placement.Base), normal * extrude.fusion_side(sketch)


def base_shape(feature_or_body, before=None):
    """The part the rib joins (global), or None."""
    if before is not None:
        base = before
    else:
        base = feature_or_body.Tip if feature_or_body is not None else None
    if base is None or base.Shape.isNull() or not base.Shape.Solids:
        return None
    return curves.to_global(base.Shape, base)


def _hit_distance(shape, start, direction, reach):
    """Distance from `start` along `direction` to where the ray first enters `shape`, or None."""
    import Part

    if shape is None:
        return None
    try:
        segment = Part.LineSegment(start, start + direction * reach).toShape()
        common = shape.common(segment)
    except Exception:
        return None
    best = None
    for edge in common.Edges:
        if edge.Length < 1e-9:
            continue
        for vertex in edge.Vertexes:
            d = (vertex.Point - start).dot(direction)
            if d > -1e-9 and (best is None or d < best):
                best = max(0.0, d)
    return best


def _depth_to_part(base, points, direction, reach):
    """How deep a rib / web goes before it lands on the part: the farthest of the points'
    distances to it, or None when none of them finds it."""
    hits = _hit_distances(base, points, direction, reach)
    hits = [h for h in hits if h is not None and h > 1e-6]
    return max(hits) if hits else None


_FOUND = {"base": None, "reach": {}}  # the extensions of the last part looked at


def _extension(base, starts, out, direction, depth, reach):
    """_measured_extension, kept while the part is the same: one OK builds the tool two to
    four times (the check, the step, a drafted web on its plain one)."""
    numbers = [v for p in list(starts) + [out, direction] for v in (p.x, p.y, p.z)]
    key = tuple(round(float(v), 7) for v in numbers + [depth, reach])
    if _FOUND["base"] is None or not base.isSame(_FOUND["base"]):
        _FOUND.update(base=base, reach={})
    kept = _FOUND["reach"]
    if key not in kept:
        kept[key] = _measured_extension(base, starts, out, direction, depth, reach)
    return kept[key]


def _measured_extension(base, starts, out, direction, depth, reach):
    """How far a free end runs on along `out` until it meets the part everywhere over the
    `depth` it goes down, or None. A drafted wall leans away below the curve (every moulded
    part): stopping where the wall is nearest left a gap under it. Only a wall that runs on
    without a jump is followed: past a window or a step in it, another wall is not this one."""
    count = 12
    furthest = None
    steps = [depth * min(0.999, max(0.001, i / float(count))) for i in range(count + 1)]
    points = [start + direction * step for start in starts for step in steps]
    found_all = _hit_distances(base, points, out, reach)
    for number in range(len(starts)):
        hits = found_all[number * len(steps) : (number + 1) * len(steps)]
        found = [i for i, h in enumerate(hits) if h is not None]
        if not found:
            continue
        nearest = min(found, key=lambda i: hits[i])
        best = hits[nearest]
        jump = 1.5 * depth / count + 1e-3  # (a wall leaning up to 56 degrees)
        for way in (1, -1):
            i, last = nearest + way, hits[nearest]
            while 0 <= i <= count and hits[i] is not None and abs(hits[i] - last) <= jump:
                last = hits[i]
                best = max(best, last)
                i += way
        if furthest is None or best > furthest:
            furthest = best
    # (a hair into the wall: the samples stop just short of the depth's two ends)
    return furthest + 0.02 if furthest is not None else None


def _hit_distances(shape, starts, direction, reach):
    """_hit_distance of many rays that run the same way, in one boolean (one each took 15 ms
    on a small knob: 9 s for its three spokes)."""
    import Part

    best = [None] * len(starts)
    if shape is None or not starts:
        return best
    try:
        rays = [Part.LineSegment(p, p + direction * reach).toShape() for p in starts]
        common = shape.common(Part.Compound(rays))
    except Exception:
        return [_hit_distance(shape, p, direction, reach) for p in starts]
    for edge in common.Edges:
        if edge.Length < 1e-9:
            continue
        points = [v.Point for v in edge.Vertexes]
        for i, start in enumerate(starts):
            w = points[0] - start
            if (w - direction * w.dot(direction)).Length > 1e-6:
                continue
            d = max(0.0, min((p - start).dot(direction) for p in points))
            if best[i] is None or d < best[i]:
                best[i] = d
    return best


def _reach(base, items):
    box = App.BoundBox()
    for shape in [base] + list(items):
        if shape is None:
            continue
        try:
            box.add(shape.BoundBox)
        except Exception:
            pass
    return max(50.0, 3.0 * box.DiagonalLength)


def _end_tangents(path):
    """((start point, outward direction), (end point, outward direction)) of an open Path."""
    t0 = path.tangent_at(0.0)
    t1 = path.tangent_at(path.length)
    return (path.start, t0 * -1.0), (path.end, t1)


def _stub(point, direction, length):
    import Part

    return Part.LineSegment(point, point + direction * length).toShape()


def _keep_touching(pieces, touch, far, options):
    """Pieces of (region - part) that touch the curve; refuse ones that run off to the far
    end (nothing stopped them: To Next found no face)."""
    kept = []
    for piece in pieces:
        try:
            if piece.distToShape(touch)[0] > 1e-5:
                continue
        except Exception:
            continue
        if far is not None:
            try:
                if piece.distToShape(far)[0] < 1e-5:
                    raise RibError(
                        _which(
                            options,
                            tr("The rib does not reach a face of the part in this direction. Flip it, or use Depth."),
                            tr("The web does not reach a face of the part in this direction. Flip it, or use Depth."),
                        )
                    )
            except RibError:
                raise
            except Exception:
                pass
        kept.append(piece)
    return kept


# -- rib -----------------------------------------------------------------------------------------------
def _rib_tool(refs, options, base):
    import Part

    sketch = sketch_of(refs)
    origin, normal = plane_of(sketch)
    try:
        path = curves.Path(curves.refs_edges(refs))
    except curves.CurveError as exc:
        raise RibError(tr("Rib curve: {error}", error=str(exc)))
    if path.closed:
        raise RibError(tr("A rib curve must be open (a line or an arc, not a closed loop)."))
    chord = path.end - path.start
    if chord.Length < TOL:
        raise RibError(tr("The rib curve starts and ends at the same point. Draw an open curve."))
    chord.normalize()
    side = normal.cross(chord)
    side.normalize()
    reach = _reach(base, path.edges)
    mid = path.point_at(path.length / 2.0)
    direction = _toward_part(base, mid, side, reach)
    if options["flip"]:
        direction = direction * -1.0
    # carry the ends on along the curve until they meet the part, over the rib's whole depth
    edges = list(path.edges)
    depth = options["depth"]
    if options["depth_type"] == "to_next":
        along = [path.point_at(path.length * f) for f in (0.02, 0.25, 0.5, 0.75, 0.98)]
        depth = _depth_to_part(base, along, direction, reach) or 0.0
    for (point, out), at_start in zip(_end_tangents(path), (True, False)):
        hit = _hit_distance(base, point, out, reach)
        if hit is not None and options["depth_type"] == "to_next" and depth > 1e-6:
            starts = [point + normal * o for o in _across(options)]
            lower = _extension(base, starts, out, direction, depth, reach)
            hit = max(hit, lower) if lower is not None and lower <= hit + 1.5 * depth else hit
        if hit is not None and hit > 1e-6:
            stub = _stub(point, out, hit)
            edges = [stub] + edges if at_start else edges + [stub]
    length = reach if options["depth_type"] == "to_next" else options["depth"]
    extended = curves.Path(edges)
    wire = extended.wire()
    far = wire.copy()
    far.translate(direction * length)
    try:
        start_v, end_v = extended.start, extended.end
        loop = Part.Wire(
            Part.__sortEdges__(
                list(wire.Edges)
                + list(far.Edges)
                + [
                    Part.LineSegment(start_v, start_v + direction * length).toShape(),
                    Part.LineSegment(end_v, end_v + direction * length).toShape(),
                ]
            )
        )
        face = Part.Face(loop)
    except Exception as exc:
        raise RibError(tr("The rib's outline cannot be made from this curve ({error}).", error=str(exc)))
    touch = curves.Path(path.edges).wire()
    if options["depth_type"] == "to_next":
        # Like Fusion, the outline is found in the sketch plane: the band from the curve up to
        # where the plane cuts the part. (Cutting the thickened band by the part instead left
        # the rib unbounded wherever its thickness reached past the part's side.)
        if base is None:
            raise RibError(tr("To Next needs a part to grow to. Use Depth, or make the part first."))
        section = _plane_section(base, origin, normal, reach)
        if section is None:
            raise RibError(
                tr("The sketch plane does not cut the part, so there is nothing for the rib to "
                "reach. Draw the rib on a plane through the part, or use Depth.")
            )
        try:
            pieces = face.cut(section).Faces
        except Exception as exc:
            raise RibError(tr("The rib's outline cannot be found ({error}).", error=str(exc)))
        kept = _keep_touching(pieces, touch, far, options)
        if not kept:
            raise RibError(tr("The rib curve lies inside the part: there is nothing to fill. Flip it."))
        kept = _to_both_sides(base, origin, normal, reach, options, face, section, touch, far, kept)
        face = kept[0] if len(kept) == 1 else kept[0].fuse(kept[1:])
    if _drafted(options):
        pull = _pull(options, direction * -1.0, sketch)
        slab = _drafted_rib(face, normal, mid, pull, options, direction)
    else:
        slab = _thicken(face, normal, options)
    if options["depth_type"] == "depth" and base is not None:
        if slab.distToShape(base)[0] > 1e-5:
            raise RibError(tr("The rib does not touch the part. Move the curve onto the part."))
    return slab


def _across(options):
    """The rib's two sides and its middle, measured along its sketch plane's normal."""
    c, half = _centre_offset(options), options["thickness"] / 2.0
    return (0.0, c - 1.001 * half, c + 1.001 * half)  # (a hair past: no sliver left)


def _to_both_sides(base, origin, normal, reach, options, face, section, touch, far, kept):
    """The rib's outline, carried on to where both its sides meet the part too: on a round
    wall (a knob's hub) the sides meet it later than the sketch plane does, and stopping at the
    plane's outline left a gap there. `kept` as it is when that goes nowhere (a side past the
    part's edge)."""
    import Part

    common = section
    try:
        for offset in _across(options)[1:]:
            side = _plane_section(base, origin + normal * offset, normal, reach)
            if side is None:
                return kept
            side.translate(normal * -offset)
            common = common.common(side)
        if not common.Faces:
            return kept
        wider = _keep_touching(face.cut(common).Faces, touch, far, options)
        before = Part.Compound(kept)
        grown = sum(f.Area for f in wider) - before.Area
        # (a thin rim round the outline, not a way out through the part)
        rim = 0.5 * options["thickness"] * sum(e.Length for e in before.Edges)
        return wider if wider and 0.0 < grown <= rim else kept
    except RibError:
        return kept
    except Exception:
        return kept


def _plane_section(base, origin, normal, reach):
    """Faces where the plane (origin, normal) cuts the part, or None."""
    import Part

    # (the plane's square is centred on its origin, the sketch's: it must reach the part
    # wherever the part is, so its size counts the part's distance from that origin too)
    try:
        reach = reach + (base.BoundBox.Center - origin).Length
    except Exception:
        pass
    plane = Part.Plane(origin, normal).toShape(-reach, reach, -reach, reach)
    try:
        cut = base.common(plane)
    except Exception:
        return None
    faces = [f for f in cut.Faces if f.Area > 1e-9]
    if not faces:
        return None
    return faces[0] if len(faces) == 1 else Part.Compound(faces)


def _thicken(face, normal, options):
    """The in-plane outline made `thickness` thick across the plane."""
    t = options["thickness"]
    face = face.copy()
    if options["thickness_side"] == "symmetric":
        face.translate(normal * (-t / 2.0))
        solid = face.extrude(normal * t)
    else:
        sign = -1.0 if options["flip_side"] else 1.0
        solid = face.extrude(normal * (t * sign))
    solids = solid.Solids
    if not solids:
        raise RibError(tr("The rib cannot be made this thick."))
    return _fuse(solids)


# -- draft ---------------------------------------------------------------------------------------
def _drafted(options):
    return options.get("draft_angle", 0.0) > 1e-9


def _pull(options, default, sketch):
    """Unit pull direction (global): the picked plane / face's (drafting.pull_direction, in
    its body's coordinates), or `default` (from the part to the curve); Flip Pull turns it."""
    ref = options.get("pull")
    if ref is not None and ref[0] is not None:
        from . import drafting

        try:
            pull = drafting.pull_direction(tuple(ref))
        except drafting.DraftError as exc:
            raise RibError(tr("Pull direction: {error}", error=str(exc)))
        body = owner_body(sketch)
        if body is not None:
            pull = stood.place_of(body).Rotation.multVec(pull)
    else:
        pull = App.Vector(default)
    pull.normalize()
    return pull * -1.0 if options.get("flip_pull") else pull


def _h_range(shape, origin, d):
    """(lowest, highest) of (p - origin) . d over the shape's edges."""
    values = []
    for edge in shape.Edges:
        try:
            points = edge.discretize(Number=32)
        except Exception:
            points = [v.Point for v in edge.Vertexes]
        values.extend((p - origin).dot(d) for p in points)
    if not values:
        raise RibError(tr("The rib's outline is empty."))
    return min(values), max(values)


def _widths(options, low, high, part_low):
    """width(h): the thickness at height h along the pull, narrower the further along it.
    The thickness is the Thickness at the bottom (the end where the %s meets the part:
    `low` when `part_low`, else `high`) or, with Thickness At top, at the curve's end.
    Refuses a draft that would bring the narrow end to nothing."""
    t = options["thickness"]
    slope = 2.0 * math.tan(math.radians(options["draft_angle"]))
    at_part = options["thickness_at"] != "top"
    ref = low if part_low == at_part else high

    def width(h):
        return t - slope * (h - ref)

    if width(high) <= 0.02 * t:
        given = {
            "angle": "%g" % options["draft_angle"],
            "height": "%.2f" % (high - low),
            "thickness": "%.2f" % t,
        }
        if at_part:
            why = _which(
                options,
                tr("With a {angle} degree draft the rib would come to an edge before its end ({height} mm "
                   "high, {thickness} mm thick at the bottom).", **given),
                tr("With a {angle} degree draft the web would come to an edge before its end ({height} mm "
                   "high, {thickness} mm thick at the bottom).", **given),
            )
        else:
            why = _which(
                options,
                tr("With a {angle} degree draft the rib would come to an edge before its end ({height} mm "
                   "high, {thickness} mm thick at the top).", **given),
                tr("With a {angle} degree draft the web would come to an edge before its end ({height} mm "
                   "high, {thickness} mm thick at the top).", **given),
            )
        advice = _which(
            options,
            tr("Use a smaller draft angle, a thicker rib, or measure the thickness at the other end."),
            tr("Use a smaller draft angle, a thicker web, or measure the thickness at the other end."),
        )
        raise RibError(tjoin(" ", [why, advice]))
    return width


def _centre_offset(options):
    """Where the rib's middle lies across its plane: 0 (Symmetric), or half the thickness to
    the One Side."""
    if options["thickness_side"] == "symmetric":
        return 0.0
    t = options["thickness"]
    return -t / 2.0 if options["flip_side"] else t / 2.0


def _drafted_rib(face, normal, origin, pull, options, toward):
    """The rib's in-plane outline made thick with both side faces tilted by the draft angle
    along the pull: a slab as thick as the widest point, cut by the tapered region."""
    import Part

    d = pull - normal * pull.dot(normal)
    if d.Length < 0.2:
        raise RibError(
            tr("The pull direction runs across the rib's sketch plane: a rib's sides can only be "
            "drafted along it. Pick a plane or face square to the sketch plane, or set the "
            "draft to 0.")
        )
    d.normalize()
    low, high = _h_range(face, origin, d)
    width = _widths(options, low, high, part_low=toward.dot(d) < 0.0)
    c = _centre_offset(options)
    widest = max(width(low), width(high))
    slab = face.copy()
    slab.translate(normal * (c - widest / 2.0 - 0.01))
    slab = slab.extrude(normal * (widest + 0.02))
    margin = 0.5
    slope = 2.0 * math.tan(math.radians(options["draft_angle"]))
    top = high + min(margin, 0.25 * width(high) / max(1e-9, slope))
    pts = []
    for h, sign in ((low - margin, -1.0), (top, -1.0), (top, 1.0), (low - margin, 1.0)):
        pts.append(origin + d * h + normal * (c + sign * width(h) / 2.0))
    across = normal.cross(d)
    across.normalize()
    span = 3.0 * face.BoundBox.DiagonalLength + 10.0
    trapezoid = Part.Face(Part.makePolygon(pts + [pts[0]]))
    trapezoid.translate(across * -span)
    wedge = trapezoid.extrude(across * (2.0 * span))
    try:
        solid = slab.common(wedge)
    except Exception as exc:
        raise RibError(tr("The drafted rib cannot be made ({error}).", error=str(exc)))
    if not solid.Solids:
        raise RibError(tr("The drafted rib cannot be made: try a smaller draft angle."))
    return _fuse(solid.Solids)


def _toward_part(base, point, direction, reach):
    """`direction` or its opposite: the one where the part is nearer (default +)."""
    a = _hit_distance(base, point, direction, reach)
    b = _hit_distance(base, point, direction * -1.0, reach)
    if a is None and b is not None:
        return direction * -1.0
    if a is not None and b is not None and b < a - 1e-9:
        return direction * -1.0
    return App.Vector(direction)


# -- web -------------------------------------------------------------------------------------------------
def _fractions(edge):
    """Parameters along an edge: near its ends and between."""
    first, last = edge.FirstParameter, edge.LastParameter
    return [first + (last - first) * f for f in (0.02, 0.25, 0.5, 0.75, 0.98)]


def _band(edge, normal, left, right):
    """Face of the band around one edge in its plane, from `right` on one side to `left` on
    the other (in-plane normal = normal x tangent), with square ends. Lines and arcs are
    exact."""
    import Part

    kind = edge.Curve.TypeId
    a, b = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
    if kind in ("Part::GeomLine", "Part::GeomLineSegment"):
        tangent = b - a
        tangent.normalize()
        m = normal.cross(tangent)
        pts = [a - m * right, b - m * right, b + m * left, a + m * left]
        return Part.Face(Part.makePolygon(pts + [pts[0]]))
    if kind == "Part::GeomCircle":
        circle = edge.Curve
        center = App.Vector(circle.Center)
        r = circle.Radius
        axis = App.Vector(circle.Axis)
        # the in-plane normal points to the left of the curve's direction
        t0 = edge.tangentAt(edge.FirstParameter)
        m0 = normal.cross(t0)
        outward = (a - center).dot(m0) > 0  # left side is away from the centre
        r_left = r + left if outward else r - left
        r_right = r - right if outward else r + right
        if r_left <= 1e-6 or r_right <= 1e-6:
            raise RibError(tr("The thickness is bigger than an arc's radius. Make it thinner."))
        u0, u1 = edge.FirstParameter, edge.LastParameter
        inner = Part.Circle(center, axis, min(r_left, r_right))
        outer = Part.Circle(center, axis, max(r_left, r_right))
        e_in = inner.toShape(u0, u1)
        e_out = outer.toShape(u0, u1)
        caps = [
            Part.LineSegment(e_in.valueAt(u0), e_out.valueAt(u0)).toShape(),
            Part.LineSegment(e_in.valueAt(u1), e_out.valueAt(u1)).toShape(),
        ]
        return Part.Face(Part.Wire(Part.__sortEdges__([e_in, e_out] + caps)))
    if abs(left - right) > 1e-9:
        raise RibError(tr("One Side works with lines and arcs. Use Symmetric for this curve."))
    shape = Part.Wire([edge]).makeOffset2D(left, 2, True, True)
    faces = shape.Faces
    if not faces:
        raise RibError(tr("This curve cannot be thickened. Use lines and arcs."))
    return faces[0]


def _free_ends(edges):
    """[(edge index, at its start, point, outward direction)] of curve ends no other curve
    meets."""
    ends = []
    for i, edge in enumerate(edges):
        for param, sign in ((edge.FirstParameter, -1.0), (edge.LastParameter, 1.0)):
            p = edge.valueAt(param)
            shared = any(
                (other.valueAt(other.FirstParameter) - p).Length < 1e-6
                or (other.valueAt(other.LastParameter) - p).Length < 1e-6
                for j, other in enumerate(edges)
                if j != i
            )
            if shared:
                continue
            t = App.Vector(edge.tangentAt(param)) * sign
            if t.Length > 1e-12:
                t.normalize()
                ends.append((i, sign < 0, p, t))
    return ends


def _drafted_web(refs, options, base, pieces, normal, direction, length, sketch):
    """(prism, far end) of a drafted web: each curve's band lofted from its width where the
    web starts (the sketch plane) to its width at the far end, both sides tilted about the
    band's middle along the pull (which must run across the sketch plane)."""
    import Part

    pull = _pull(options, direction * -1.0, sketch)
    along = pull.dot(normal)
    if abs(along) < 0.2:
        raise RibError(
            tr("The pull direction runs along the web's sketch plane: a web's sides can only be "
            "drafted across it. Pick a plane or face parallel to the sketch plane, or set the "
            "draft to 0.")
        )
    for edge in pieces:
        if edge.Curve.TypeId not in ("Part::GeomLine", "Part::GeomLineSegment", "Part::GeomCircle"):
            raise RibError(tr("A drafted web takes lines and arcs only. Set the draft to 0."))
    d = normal * (1.0 if along > 0 else -1.0)  # heights are measured square to the plane
    plain = dict(options, draft_angle=0.0)
    undrafted = _web_tool(refs, plain, base)
    low, high = _h_range(undrafted, App.Vector(pieces[0].Vertexes[0].Point), d)
    if options["depth_type"] == "depth":
        reach_h = (direction * length).dot(d)
        low, high = min(0.0, reach_h), max(0.0, reach_h)
    origin = App.Vector(pieces[0].Vertexes[0].Point)
    width = _widths(options, low, high, part_low=direction.dot(d) < 0.0)
    c = _centre_offset(options)
    end_h = (direction * length).dot(d)

    def band_at(edge, h):
        w = width(h)
        b = _band(edge, normal, c + w / 2.0, -c + w / 2.0)
        b.translate(d * h)
        return b

    solids, far = [], []
    for edge in pieces:
        h0 = (edge.Vertexes[0].Point - origin).dot(d)  # 0: the curves lie in the plane
        near, end = band_at(edge, h0), band_at(edge, h0 + end_h)
        try:
            loft = Part.makeLoft([near.OuterWire, end.OuterWire], True, True)
        except Exception as exc:
            raise RibError(tr("The drafted web cannot be made ({error}).", error=str(exc)))
        solids.extend(loft.Solids)
        far.append(end)
    if not solids:
        raise RibError(tr("The drafted web cannot be made: try a smaller draft angle."))
    return _fuse(solids), Part.Compound(far)


def _web_tool(refs, options, base):
    import Part

    sketch = sketch_of(refs)
    _origin, normal = plane_of(sketch)
    edges = curves.refs_edges(refs)
    for edge in edges:
        if edge.isClosed():
            raise RibError(tr("Web curves must be open lines or arcs, not closed loops."))
    reach = _reach(base, edges)
    center = App.Vector()
    for e in edges:
        center += e.valueAt(e.FirstParameter + (e.LastParameter - e.FirstParameter) / 2.0)
    center = center * (1.0 / len(edges))
    direction = _toward_part(base, center, normal * -1.0, reach)
    if options["flip"]:
        direction = direction * -1.0
    length = reach if options["depth_type"] == "to_next" else options["depth"]
    t = options["thickness"]
    if options["thickness_side"] == "symmetric":
        left, right = t / 2.0, t / 2.0
    else:
        left, right = (0.0, t) if options["flip_side"] else (t, 0.0)
    pieces = list(edges)
    if options["extend"] and base is not None:
        # Carry free ends on until they meet the part, over the whole depth the web reaches.
        # Both sides of the band must reach the wall (a slanted wall is met later on one side);
        # what comes out behind the wall is left out below (sweep_loft_qa_web: 3 thick One Side
        # in a 2 mm tray wall).
        depth = length
        if options["depth_type"] == "to_next":
            along = [e.valueAt(p) for e in edges for p in _fractions(e)]
            depth = _depth_to_part(base, along, direction, reach) or length
        for i, at_start, point, out in _free_ends(edges):
            edge = edges[i]
            param = edge.FirstParameter if at_start else edge.LastParameter
            tangent = App.Vector(edge.tangentAt(param))
            if tangent.Length > 1e-12:
                tangent.normalize()
            side = normal.cross(tangent)
            starts = [point + offset for offset in (side * left, App.Vector(), side * -right)]
            stretch = _extension(base, starts, out, direction, depth, reach)
            if stretch is not None and stretch > 1e-9:
                stub = _stub(point, out, stretch)
                if at_start:
                    # run the stub the curve's way, so One Side stays on the curve's side
                    stub = _stub(point + out * stretch, out * -1.0, stretch)
                pieces.append(stub)
    bands = [_band(e, normal, left, right) for e in pieces]
    region = bands[0] if len(bands) == 1 else bands[0].fuse(bands[1:])
    try:
        region = merge_faces.refined(region)
    except Exception:
        pass
    far = None
    if _drafted(options):
        prism, far = _drafted_web(refs, options, base, pieces, normal, direction, length, sketch)
    else:
        prism = region.extrude(direction * length)
    if not prism.Solids:
        raise RibError(tr("The web cannot be made from these curves."))
    if options["depth_type"] == "depth":
        tool = _fuse(prism.Solids)
        if base is not None and tool.distToShape(base)[0] > 1e-5:
            raise RibError(tr("The web does not touch the part. Move the curves onto the part."))
        return _without_ends_behind(tool, base, edges, bands, direction * length)
    if base is None:
        raise RibError(tr("To Next needs a part to grow to. Use Depth, or make the part first."))
    start = Part.Compound([_band(e, normal, left, right) for e in edges])
    if far is None:
        far = region.copy()
        far.translate(direction * length)
    kept = _keep_touching(prism.cut(base).Solids, start, far, options)
    if not kept:
        raise RibError(tr("The web curves lie inside the part: there is nothing to fill. Flip it."))
    return _fuse(kept)


def _without_ends_behind(tool, base, edges, bands, move):
    """A Depth web without the bits its extended ends push out behind the wall they run into
    (the wall may be thinner than it leans over the web's depth)."""
    import Part

    if base is None or len(bands) == len(edges):
        return tool  # nothing was extended
    try:
        own = Part.Compound([b.extrude(move) for b in bands[: len(edges)]])
        pieces = tool.cut(base).Solids
        behind = [p for p in pieces if p.distToShape(own)[0] > 1e-5]
        if not behind:
            return tool
        trimmed = tool.cut(behind)
        return trimmed if trimmed.Solids else tool
    except Exception:
        return tool


def _fuse(solids):
    if len(solids) == 1:
        return solids[0]
    result = solids[0].multiFuse(solids[1:])
    try:
        result = merge_faces.refined(result)
    except Exception:
        pass
    return result


def tool_shape(refs, options, base):
    """The rib / web solid (global) that is added to `base` (global, or None)."""
    options = options_with_defaults(options)
    check_options(options)
    if options["kind"] == "web":
        tool = _web_tool(refs, options, base)
    else:
        tool = _rib_tool(refs, options, base)
    if base is not None:
        _check_joins(base, tool, options)
    return tool


def junction_edges(result, base, tool, tol=1e-6):
    """Edges of the joined part where the rib / web meets the part (on both)."""
    import Part

    found = []
    for edge in result.Edges:
        try:
            mid = Part.Vertex(edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0))
            if base.distToShape(mid)[0] < tol and tool.distToShape(mid)[0] < tol:
                found.append(edge)
        except Exception:
            continue
    return found


def join(base, tool, options, refine=True):
    """The part with the rib / web added, its base rounded by the Fillet Radius."""
    result = base.fuse(tool)
    if refine:
        try:
            result = merge_faces.refined(result)
        except Exception:
            pass
    radius = options.get("fillet", 0.0)
    if radius > 1e-9:
        edges = junction_edges(result, base, tool)
        if not edges:
            raise RibError(
                _which(
                    options,
                    tr("The rib meets the part nowhere a fillet can go."),
                    tr("The web meets the part nowhere a fillet can go."),
                )
            )
        try:
            rounded = blend_beside.round_edges(result, edges, radius)
            ok = rounded.isValid() and rounded.Solids and rounded.Volume > result.Volume - 1e-9
        except Exception:
            ok = False
        if not ok:
            size = "%g" % radius
            raise RibError(
                _which(
                    options,
                    tr("The {radius} mm fillet where the rib meets the part cannot be made: make it smaller "
                       "(or 0).", radius=size),
                    tr("The {radius} mm fillet where the web meets the part cannot be made: make it smaller "
                       "(or 0).", radius=size),
                )
            )
        result = rounded
    return result


def _check_joins(base, tool, options):
    """Refuse a rib / web that would only touch the part along an edge (e.g. One Side turned
    out of the part's side face): joined, it would be a separate piece."""
    try:
        joined = base.fuse(tool)
    except Exception:
        return
    if len(joined.Solids) > len(base.Solids):
        raise RibError(
            _which(
                options,
                tr("The rib only touches the part along an edge, so it would be a separate piece. "
                   "Change Flip Side or Symmetric, or draw it on a plane through the part."),
                tr("The web only touches the part along an edge, so it would be a separate piece. "
                   "Change Flip Side or Symmetric, or draw it on a plane through the part."),
            )
        )


# -- meta ------------------------------------------------------------------------------------------------
def load_meta(feature):
    try:
        text = getattr(feature, META, "")
        return json.loads(text) if text else {}
    except Exception:
        return {}


def _save_meta(feature, meta):
    if META not in feature.PropertiesList:
        feature.addProperty("App::PropertyString", META, "Fission180", "Fusion rib options", 0)
        feature.setEditorMode(META, 2)
    text = json.dumps(meta, sort_keys=True)
    if getattr(feature, META) != text:
        setattr(feature, META, text)


def is_rib(obj):
    return (
        obj is not None
        and obj.TypeId == FP_TYPE
        and getattr(obj, "Fission180Type", "") in ("Rib", "Web")
    )


class RibFeature:
    """Fission 180's Rib / Web step. Saved documents store "fission180.rib.RibFeature": keep the
    name stable."""

    def __init__(self, obj, kind="rib"):
        obj.Proxy = self
        self.ensure_properties(obj, kind)

    @staticmethod
    def ensure_properties(obj, kind=None):
        def add(prop_type, name, doc, group="Rib"):
            if name not in obj.PropertiesList:
                obj.addProperty(prop_type, name, group, doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLinkSubListGlobal", "Curves", "The sketch curves")
        if add("App::PropertyLength", "Thickness", "How thick"):
            obj.Thickness = DEFAULTS["thickness"]
        if add("App::PropertyEnumeration", "ThicknessOptions", "Symmetric or one side"):
            obj.ThicknessOptions = ["Symmetric", "One Side"]
        add("App::PropertyBool", "FlipSide", "One side: the other side")
        if add("App::PropertyEnumeration", "DepthOptions", "To the next face or a depth"):
            obj.DepthOptions = ["To Next", "Depth"]
        if add("App::PropertyLength", "Depth", "How far (Depth)"):
            obj.Depth = DEFAULTS["depth"]
        add("App::PropertyBool", "Flip", "Grow the other way")
        if add("App::PropertyBool", "ExtendCurves", "Web: carry free ends on to the part"):
            obj.ExtendCurves = True
        if add("App::PropertyBool", "Refine", "Merge coplanar faces, like Fusion"):
            obj.Refine = True
        add("App::PropertyAngle", "DraftAngle", "Tilt of the side faces along the pull (0 = none)")
        add("App::PropertyLinkSub", "PullDirection", "Plane or flat face (none: part to curve)")
        add("App::PropertyBool", "FlipPull", "Turn the pull direction round")
        if add("App::PropertyEnumeration", "ThicknessAt", "Where the thickness is measured"):
            obj.ThicknessAt = ["Bottom", "Top"]
        add("App::PropertyLength", "FilletRadius", "Round where it meets the part (0 = none)")
        # no-tr: end
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)
            obj.Fission180Type = "Web" if kind == "web" else "Rib"

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        base_feature = obj.BaseFeature
        base = None
        if base_feature is not None and not base_feature.Shape.isNull():
            if base_feature.Shape.Solids:
                base = curves.to_global(base_feature.Shape, base_feature)
        options = fp_options(obj)
        if base is None:
            raise RibError(
                _which(
                    options,
                    tr("A rib needs a part to join. Make the part first."),
                    tr("A web needs a part to join. Make the part first."),
                )
            )
        refs = _links(obj.Curves)
        options["pull"] = _pull_ref(obj)
        tool = tool_shape(refs, options, base)
        result = join(base, tool, options, refine=obj.Refine)
        body = owner_body(obj)
        if body is not None:
            inverse = stood.place_of(body).inverse()
            if not inverse.isIdentity():
                result = result.copy()
                result.transformShape(inverse.toMatrix(), True)
        if result.isNull() or not result.Solids:
            raise RibError(
                _which(
                    options,
                    tr("The rib could not be joined to the part."),
                    tr("The web could not be joined to the part."),
                )
            )
        bodies.set_shape(obj, result.Solids[0] if len(result.Solids) == 1 else result)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _links(value):
    found = []
    for linked, subs in value or []:
        if linked is None:
            continue
        for sub in subs or [""]:
            found.append((linked, sub))
    return found


def fp_options(obj):
    return {
        "kind": "web" if obj.Fission180Type == "Web" else "rib",
        "thickness": obj.Thickness.Value,
        "thickness_side": "symmetric" if obj.ThicknessOptions == "Symmetric" else "one_side",
        "flip_side": bool(obj.FlipSide),
        "depth_type": "to_next" if obj.DepthOptions == "To Next" else "depth",
        "depth": obj.Depth.Value,
        "flip": bool(obj.Flip),
        "extend": bool(obj.ExtendCurves),
        "draft_angle": float(getattr(obj, "DraftAngle", 0.0)),
        "flip_pull": bool(getattr(obj, "FlipPull", False)),
        "thickness_at": "top" if getattr(obj, "ThicknessAt", "Bottom") == "Top" else "bottom",
        "fillet": float(getattr(getattr(obj, "FilletRadius", None), "Value", 0.0) or 0.0),
        "pull": _pull_ref(obj),
    }


def _pull_ref(obj):
    link = getattr(obj, "PullDirection", None)
    if not link or link[0] is None:
        return None
    subs = link[1] or [""]
    return (link[0], subs[0] if subs else "")


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .rib_ui import ViewProviderRib

        ViewProviderRib(obj.ViewObject)
    except Exception:
        pass


# -- building ----------------------------------------------------------------------------------------------
@stood.asked_for("feature")
def build(refs, options, name=None, feature=None, hide=True):
    """Create the rib / web, or rebuild `feature` with new curves / options."""
    options = options_with_defaults(options)
    check_options(options)
    refs = curves.normalize(refs)
    sketch = sketch_of(refs)
    body = owner_body(sketch)
    if body is None:
        raise RibError(tr("The curve's sketch must belong to a body."))
    before = feature.BaseFeature if feature is not None else body.Tip
    base = None
    if before is not None and not before.Shape.isNull() and before.Shape.Solids:
        base = curves.to_global(before.Shape, before)
    if base is None:
        raise RibError(
            _which(
                options,
                tr("A rib needs a part to join: make the part first (Extrude)."),
                tr("A web needs a part to join: make the part first (Extrude)."),
            )
        )
    join(base, tool_shape(refs, options, base), options)  # fails early with the reason
    if feature is not None and owner_body(feature) is not body:
        raise RibError(
            _which(
                options,
                tr("The curves must be in the body of the rib."),
                tr("The curves must be in the body of the web."),
            )
        )
    if feature is None:
        feature = body.newObject(FP_TYPE, name or ("Web" if options["kind"] == "web" else "Rib"))
        RibFeature(feature, options["kind"])
        _attach_view_provider(feature)
        body.Tip = feature
    _update(feature, refs, options, hide)
    return feature


def _update(feature, refs, options, hide=True):
    feature.Curves = [(obj, [sub]) for obj, sub in refs]
    feature.Thickness = options["thickness"]
    side = "Symmetric" if options["thickness_side"] == "symmetric" else "One Side"  # no-tr
    if feature.ThicknessOptions != side:
        feature.ThicknessOptions = side
    if feature.FlipSide != options["flip_side"]:
        feature.FlipSide = options["flip_side"]
    depth = "To Next" if options["depth_type"] == "to_next" else "Depth"  # no-tr
    if feature.DepthOptions != depth:
        feature.DepthOptions = depth
    feature.Depth = options["depth"]
    if feature.Flip != options["flip"]:
        feature.Flip = options["flip"]
    if feature.ExtendCurves != options["extend"]:
        feature.ExtendCurves = options["extend"]
    RibFeature.ensure_properties(feature)
    feature.DraftAngle = options["draft_angle"]
    pull = options.get("pull")
    feature.PullDirection = (pull[0], [pull[1]] if pull[1] else []) if pull else None
    if feature.FlipPull != options["flip_pull"]:
        feature.FlipPull = options["flip_pull"]
    at = "Top" if options["thickness_at"] == "top" else "Bottom"
    if feature.ThicknessAt != at:
        feature.ThicknessAt = at
    feature.FilletRadius = options["fillet"]
    feature.Refine = True
    meta = load_meta(feature)
    meta.update({"v": 1, "chain": options["chain"], "curves": [[o.Name, s] for o, s in refs]})
    _save_meta(feature, meta)
    if hide:
        hide_sketches(refs)


def hide_sketches(refs):
    if not App.GuiUp:
        return
    for obj, _ in refs:
        if is_sketch(obj):
            try:
                obj.ViewObject.Visibility = False
            except Exception:
                pass


def remove(feature):
    body = owner_body(feature)
    was_tip = body is not None and body.Tip is feature
    doc = feature.Document
    try:
        if body is not None:
            body.removeObject(feature)
    except Exception:
        pass
    try:
        doc.removeObject(feature.Name)
    except Exception:
        pass
    if was_tip:
        extrude.show_tip(body)


def make(refs, options, name=None):
    return build(refs, options, name)


def update(feature, refs=None, options=None):
    old_refs, old_options = read(feature)
    merged = dict(old_options)
    merged.update(options or {})
    return build(refs if refs is not None else old_refs, merged, feature=feature)


def read(feature):
    """(curve refs, options) of an existing rib / web."""
    meta = load_meta(feature)
    options = dict(DEFAULTS)
    options.update(fp_options(feature))
    options["chain"] = bool(meta.get("chain", True))
    return _links(feature.Curves), options_with_defaults(options)
