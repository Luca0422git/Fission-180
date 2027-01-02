# SPDX-License-Identifier: LGPL-2.1-or-later
"""The solid an extrusion sweeps (no boolean with the body), built with Part only.

PartDesign's Pad and Pocket build this themselves for Join and Cut. Intersect, thin
extrudes and tapers PartDesign cannot make have no PartDesign feature, so Fission 180's own
extrude feature builds the same prism here and keeps, adds or removes it. The rules copy
Pad's, so switching an extrude between Join, Cut and Intersect keeps the same shape:

  - taper: positive widens the extrusion along its direction (Fusion: "outward"). Every
    wall leans away from the material, like a mold's draft (Fusion, checked by Luca
    2026-12-17): a hole's wall leans the other way, so a widening taper narrows the holes
    (one that would close is refused) and a narrowing taper widens them (HOLES "fusion"). Extrudes made before 2026-12-17
    keep the rule they were built with ("legacy": each loop as OpenCASCADE offsets it,
    holes following the outline in practice, like FreeCAD's Pad "same as outer"), so an
    old design opens unchanged (extrude.ExtrudeFeature.HoleTaper);
  - symmetric: the distance is the whole length, half on each side;
  - "to object": up to a flat face or plane (extended), a curved face (its whole surface)
    or a body (where the extrusion first meets it), like Fusion's To Object; a taper ends
    there too (Fusion tapers every extent). Fusion's Extend choices: To Adjacent Faces ends
    on the face and its neighbours as they are (a compound of faces, never extended),
    Through Body goes on through the body to where it leaves it; an offset moves the end
    that far along the extrusion (past the object; negative: short of it).

Thin extrude (Fusion's Extrude type "Thin Extrude"): a wall of a given thickness along the
profile's outline instead of the filled profile. Closed profiles (sketch areas, flat faces)
get a wall along every loop of their outline (a rectangle gives a rectangular tube, a ring
a wall at both circles); open sketch curves (a line, an L, an arc) get a wall along the
curve. Wall Location: "side1" (closed: into the profile; open: to the left of the curve,
seen from the sketch's normal), "side2" (the other side) or "center" (half on each side).
A taper tilts the wall and keeps its thickness (positive: towards side two, i.e. outward
for a closed profile; a wall along a hole's loop leans into the hole, as the hole's own wall
would).
"""

import math

import FreeCAD as App
import Part
from . import merge_faces
from .i18n import tr

TOL = 1e-7
LOCATIONS = ("side1", "center", "side2")
JOIN = 2  # makeOffset2D: "intersection" (sharp corners, like a wall drawn with lines)
# How a taper moves the loops of a profile (spec["holes"]): "fusion" every wall leans away
# from the material (the outline out and the holes in for a widening taper), "outer" every
# loop with the outline (FreeCAD's Pad and Pocket: "same as outer"), "legacy" each loop as
# OpenCASCADE's offset of it goes (Fission 180's own feature before 2026-12-17: kept as built).
HOLES = ("fusion", "outer", "legacy")


class PrismError(ValueError):
    pass


def big_length(shapes, point):
    """A length that reaches past everything in `shapes`, starting at `point`."""
    size = 1.0
    for shape in shapes:
        if shape is None or shape.isNull():
            continue
        box = shape.BoundBox
        size = max(size, box.DiagonalLength + (box.Center - point).Length)
    return 2.0 * size + 10.0


def tapered(face, vec, taper_deg, holes="legacy", band=None, closes=None):
    """Solid swept by `face` along `vec`, its walls tilted by `taper_deg` (HOLES: how the
    holes go). `band`: the face is a thin wall's band, True when it follows a hole's loop
    (its two loops then move together, with that loop: the wall keeps its thickness).
    `closes`: a list for a sweep longer than the extrusion (All, To Object): a hole that
    would close on the way ends where it closes, and that distance along `vec` is added to
    the list (the caller refuses the extrusion when it reaches that far); without it, a hole
    that closes is refused here."""
    if abs(taper_deg) < 1e-9:
        return face.extrude(vec)
    if abs(taper_deg) >= 89.9:
        raise PrismError(tr("The taper angle must be between -89.9 and 89.9 degrees."))
    length = vec.Length
    delta = length * math.tan(math.radians(taper_deg))
    outer = face.OuterWire
    if holes == "legacy":
        return _tapered_as_before(face, vec, delta, length)

    def drafted(wire, hole):
        sign = loop_sign(hole, band) if holes == "fusion" else 1
        top = _moved_loop(wire, sign * delta)
        if top is not None:
            top.translate(vec)
            return Part.makeLoft([wire, top], True, True)
        if sign * delta > 0:
            raise PrismError(_grown_together(length))
        if not hole:
            raise PrismError(_too_steep(length, band))
        if closes is None:
            raise PrismError(_closes(length, band))
        # (a sweep longer than the extrusion: the hole ends where it closes)
        part = _closing(wire, sign * delta)
        if part * length < TOL:
            closes.append(0.0)
            return None
        top = _moved_loop(wire, sign * delta * part)
        if top is None:
            closes.append(0.0)
            return None
        closes.append(part * length)
        top.translate(vec * part)
        return Part.makeLoft([wire, top], True, True)

    solid = drafted(outer, False)
    for wire in face.Wires:
        if wire.isSame(outer):
            continue
        cut = drafted(wire, True)
        if cut is not None:
            solid = solid.cut(cut)
    return solid


def _tapered_as_before(face, vec, delta, length):
    """The taper of extrudes made before 2026-12-17 ("legacy"): every loop offset by `delta`
    as OpenCASCADE gives it (a hole made of one edge, a circle, went the other way), kept so
    that their designs open unchanged."""
    outer = face.OuterWire

    def drafted(wire):
        try:
            top = wire.makeOffset2D(delta, JOIN, False, False, False)
        except Exception:
            raise PrismError(_too_steep(length, None))
        top.translate(vec)
        return Part.makeLoft([wire, top], True, True)

    solid = drafted(outer)
    for wire in face.Wires:
        if wire.isSame(outer):
            continue
        solid = solid.cut(drafted(wire))
    return solid


def loop_sign(hole, band=None):
    """+1 when a positive taper moves a loop away from what it encloses, -1 towards it
    (HOLES "fusion"): the outline +1, a hole -1; a thin wall's band moves its two loops with
    the loop it follows (-1 along a hole's loop). "legacy" loops: raw_sign."""
    if band is not None:
        return -1 if band else 1
    return -1 if hole else 1


def raw_sign(wire):
    """+1 when OpenCASCADE's offset of the lone loop `wire` by a positive distance grows it
    (what a "legacy" taper does with it), -1 when it shrinks it, 0 when that cannot be told."""
    try:
        small = 1e-3 * max(wire.BoundBox.DiagonalLength, 1e-3)
        top = wire.makeOffset2D(small, JOIN, False, False, False)
        before = abs(Part.Face(wire).Area)
        after = abs(Part.Face(top if top.ShapeType == "Wire" else Part.Wire(top.Edges)).Area)
        return 1 if after > before else -1
    except Exception:
        return 0


def _too_steep(length, band):
    if band is not None:
        return (
            tr("The taper is too steep for this wall over {length} mm: the wall would close up. Use a "
            "smaller angle or a shorter distance.", length="%.4g" % (length),)
        )
    return (
        tr("The taper angle is too steep for this profile over {length} mm: the profile would shrink "
        "to nothing. Use a smaller angle or a shorter distance.", length="%.4g" % (length),)
    )


def _grown_together(length):
    return (
        tr("The taper is too steep for this profile over {length} mm: parts of its outline would "
        "grow into each other. Use a smaller angle or a shorter distance.", length="%.4g" % (length),)
    )


def _closes(length, band):
    if band is not None:
        return _too_steep(length, band)
    return (
        tr("The taper closes a hole of the profile within {length} mm (its walls lean in, as a "
        "mold's draft does, and meet). Use a smaller angle or a shorter distance.", length="%.4g" % (length),)
    )


def _moved_loop(wire, distance):
    """The closed loop `wire` moved `distance` away from what it encloses (negative: towards
    it), or None when it cannot be: a loop that shrinks to nothing (or splits, or turns
    inside out) on the way."""
    if abs(distance) < TOL:
        return wire.copy()
    try:
        top = _loop_offset(wire, distance)
        if top is None or top.isNull() or not top.Edges:
            return None
        if top.ShapeType != "Wire":
            top = Part.Wire(top.Edges)
        before = abs(Part.Face(wire).Area)
        after = abs(Part.Face(top).Area)
    except Exception:
        return None
    if after < TOL or (after > before) != (distance > 0):
        return None
    return top


def _closing(wire, distance):
    """How far along a move of `distance` (towards what the loop encloses) the loop can go
    before it closes: a fraction 0..1, to about a ten-thousandth of a mm."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        if (hi - lo) * abs(distance) < 1e-4:
            break
        mid = 0.5 * (lo + hi)
        if _moved_loop(wire, distance * mid) is not None:
            lo = mid
        else:
            hi = mid
    return lo


def _loop_offset(wire, distance):
    """The closed loop `wire` moved `distance` away from what it encloses (negative: towards
    it), sharp corners kept. OpenCASCADE's offset of a lone wire of one edge (a circle) goes
    by which way the wire runs, and a hole's circle runs the other way: it shrank under a
    widening taper, so a thin wall around a circle lost its thickness and a narrowing one
    broke it (2026-12-17, found with the live picture's check). The way it went is checked by
    the area the loop encloses, as _offset_region does for faces."""
    top = wire.makeOffset2D(distance, JOIN, False, False, False)
    if abs(distance) < TOL:
        return top
    try:
        before = abs(Part.Face(wire).Area)
        after = abs(Part.Face(top if top.ShapeType == "Wire" else Part.Wire(top.Edges)).Area)
    except Exception:
        return top
    if (after > before) != (distance > 0):
        top = wire.makeOffset2D(-distance, JOIN, False, False, False)
    return top


PINCH = 1e-6  # mm: two corners of one outline closer than this are the same point


def unpinched(faces):
    """`faces` with every face whose outline passes through one of its corners twice replaced
    by the areas it holds, as one sketch's areas would be (the smallest pieces its lines
    enclose); other faces as they are.

    FreeCAD makes such a face where closed loops that share a side have their lines joined
    into one outline before the face is made: the hidden binder that carries several whole
    sketches into an extrude (two rectangles side by side, one per sketch, became one face
    whose outline ran up the shared side and back down it), and a whole sketch whose own
    loops share a side. OpenCASCADE's check calls that face self-intersecting, a point in one
    of its areas reads as outside, and its offset (a taper, a thin wall) returns nothing: a
    taper on two touching sketches failed with "too steep" where the same areas of one sketch
    built (2026-12-17). On any doubt (the areas found must add up to the face) the face is
    kept as it is."""
    found = []
    for face in faces:
        pieces = None
        try:
            if _pinched(face):
                pieces = _areas_of(face)
        except Exception:
            pieces = None
        found.extend(pieces or [face])
    return found


def unpinch_changes(faces):
    """True when unpinched(faces) gives other faces than these (one of them passes a corner
    twice and was split into its areas)."""
    found = unpinched(faces)
    return len(found) != len(faces) or any(a is not b for a, b in zip(found, faces))


def _corners(wire):
    """The corners of a closed wire in the order it runs (each one once per pass)."""
    points = [v.Point for v in _ordered_vertexes(wire)]
    if len(points) > 1 and (points[-1] - points[0]).Length < PINCH:
        points = points[:-1]
    return points


def _pinched(face):
    """True when one of the face's loops passes through one of its corners twice."""
    for wire in face.Wires:
        points = sorted(_corners(wire), key=lambda p: p.x)
        for i, p in enumerate(points):
            for q in points[i + 1 :]:
                if q.x - p.x > PINCH:
                    break
                if (q - p).Length < PINCH:
                    return True
    return False


def _loops(wire):
    """The simple loops of a closed wire: its edges in the order it runs, cut where it comes
    back to a corner it passed ([[edges], ...]; a line run up and back down is a loop of
    its own, with no area)."""
    edges = list(wire.OrderedEdges)
    points = _corners(wire)
    if len(edges) != len(wire.Edges) or len(points) != len(edges):
        raise PrismError(tr("the outline could not be followed"))
    loops, path, run = [], [points[0]], []
    for i, edge in enumerate(edges):
        end = points[(i + 1) % len(points)]
        run.append(edge)
        back = next((k for k, p in enumerate(path) if (p - end).Length < PINCH), None)
        if back is None:
            path.append(end)
            continue
        loops.append(run[back:])  # path[k] is where run[k] starts
        del run[back:]
        del path[back + 1 :]
    if run:
        raise PrismError(tr("the outline does not close"))
    return loops


def _areas_of(face):
    """The areas a pinched face holds (see unpinched), turned the way the face is, or None.
    The pieces come from the planar split of all its lines (sketch_regions.regions, the
    areas a sketch's curves enclose: the same whichever way OpenCASCADE walks the outline);
    a piece is kept when it lies inside an odd number of the outline's simple loops (a hole
    is inside two), which needs no inside test on the pinched face itself (unreliable)."""
    from . import sketch_regions

    surface = face.Surface
    if surface.TypeId != "Part::GeomPlane":
        return None
    loops = []
    for wire in face.Wires:
        for edges in _loops(wire):
            try:
                loop = Part.Face(Part.Wire(edges))
            except Exception:
                continue  # (a line run up and back down: no area)
            if loop.Area > TOL:
                loops.append(loop)
    # the split is worked out flat (z = 0) and the pieces put back on the face's plane
    place = App.Placement(
        App.Vector(surface.Position), App.Rotation(App.Vector(0, 0, 1), surface.Axis)
    )
    to_flat = place.inverse()
    flat = []
    for edge in face.Edges:
        edge = edge.copy()
        edge.Placement = to_flat.multiply(edge.Placement)
        flat.append(edge)
    normal = face.normalAt(0, 0)
    kept = []
    for piece in sketch_regions.regions(flat):
        piece.Placement = place.multiply(piece.Placement)
        point = sketch_regions.inner_point(piece)
        if point is None:
            return None
        if sum(1 for loop in loops if loop.isInside(point, 1e-6, True)) % 2 == 0:
            continue  # outside the face, or in one of its holes
        if piece.normalAt(0, 0).dot(normal) < 0:
            piece.reverse()
        kept.append(piece)
    area = sum(p.Area for p in kept)
    if not kept or abs(area - face.Area) > 1e-6 * max(1.0, face.Area):
        return None
    if not all(p.isValid() for p in kept):
        return None
    return kept


def merged_faces(faces):
    """`faces` (flat, in one plane) with the ones that touch joined into one outline. Fusion
    treats profiles that touch as one region (forum: adjacent squares picked together are
    extruded "like one giant square"), so a taper leans the outline of the whole, not each
    profile by itself: the book's thruster is a circle the rocket's projected edge splits
    in two, and its two halves tapered one by one could not take the -11 degrees the cone
    needs ("limited to -6.8"). Faces that do not touch stay as they are; on any doubt the
    faces are returned unchanged."""
    faces = list(faces)
    if len(faces) < 2:
        return faces
    try:
        fused = merge_faces.refined(faces[0].fuse(faces[1:]))
        found = list(fused.Faces)
        before = sum(f.Area for f in faces)
        after = sum(f.Area for f in found)
        if found and len(found) < len(faces) and abs(after - before) <= 1e-6 * max(1.0, before):
            return found
    except Exception:
        pass
    return faces


# -- thin walls ------------------------------------------------------------------------------
class Wall:
    """One piece of a thin extrude's cross-section: the band along one closed loop of a
    profile, or along one open curve. ``face`` is the band at the profile plane;
    ``extrude(vec, taper)`` sweeps it, keeping the wall's thickness under a taper."""

    def __init__(self, face, curve=None, thickness=0.0, on_left=True, normal=None, hole=False):
        self.face = face
        self.curve = curve  # an open wire (None for the band of a closed loop)
        self.thickness = thickness  # of the band of `curve`
        self.on_left = on_left  # the band lies on the curve's left (seen from `normal`)
        self.normal = normal
        self.hole = hole  # the band follows a hole's loop of the profile

    def extrude(self, vec, taper_deg, holes="legacy", closes=None):
        if abs(taper_deg) < 1e-9:
            return self.face.extrude(vec)
        if self.curve is None:
            # a closed band: both loops drafted alike, with the loop the band follows
            if holes == "legacy":
                return tapered(self.face, vec, taper_deg)
            band = bool(self.hole) and holes == "fusion"
            return tapered(self.face, vec, taper_deg, holes, band, closes)
        if abs(taper_deg) >= 89.9:
            raise PrismError(tr("The taper angle must be between -89.9 and 89.9 degrees."))
        delta = vec.Length * math.tan(math.radians(taper_deg))
        # A positive taper tilts the wall towards side two (the curve's right), like a
        # closed profile's wall tilts outward: the band at the top is the band of the curve
        # moved that far sideways (a ruled loft between the two keeps the thickness).
        moved = _shift_open(self.curve, -delta, self.normal)
        if moved is None:
            raise PrismError(
                tr("The taper is too steep for this curve over {length} mm. Use a smaller angle or "
                "a shorter distance.", length="%.4g" % (vec.Length),)
            )
        top = band_of_open(moved, self.thickness, self.on_left, self.normal)
        top.translate(vec)
        try:
            solid = Part.makeLoft([self.face.OuterWire, top.OuterWire], True, True)
        except Exception as exc:
            raise PrismError(tr("The tapered wall cannot be made: {error}", error=(str(exc) or "OCC error")))  # no-tr
        if solid.isNull() or solid.Volume < TOL:
            raise PrismError(tr("The tapered wall has no volume. Use a smaller angle."))
        return solid


def band_of_open(wire, thickness, on_left, normal):
    """The band `thickness` wide on the left (or right) of an open curve."""
    left = _side_sign(wire, normal, thickness)  # the offset distance that goes left
    return _open_band(wire, left if on_left else -left, normal)


def _ordered_vertexes(wire):
    """The vertexes of a wire in the order it runs (TopExp's order is not that order)."""
    try:
        found = list(wire.OrderedVertexes)
        if found:
            return found
    except Exception:
        pass
    return list(wire.Vertexes)


def _straight(wire):
    """(start, unit direction) when every edge of `wire` lies on one straight line."""
    edges = wire.Edges
    if not edges or any(
        e.Curve.TypeId not in ("Part::GeomLine", "Part::GeomLineSegment") for e in edges
    ):
        return None
    points = [v.Point for v in _ordered_vertexes(wire)]
    start = points[0]
    far = max(points, key=lambda p: (p - start).Length)
    d = far - start
    if d.Length < TOL:
        return None
    d.normalize()
    for p in points:
        off = p - start
        if (off - d * off.dot(d)).Length > 1e-7:
            return None
    return start, d


def _left(wire, normal):
    """The unit vector to the left of the curve at the middle of its first edge (seen from
    `normal`), and that point."""
    edge = wire.OrderedEdges[0] if hasattr(wire, "OrderedEdges") else wire.Edges[0]
    mid = (edge.FirstParameter + edge.LastParameter) / 2.0
    point = edge.valueAt(mid)
    tangent = edge.tangentAt(mid)
    if edge.Orientation == "Reversed":
        tangent = tangent * -1.0
    left = App.Vector(normal).cross(tangent)
    if left.Length < 1e-12:
        raise PrismError(tr("The curve does not lie in the sketch's plane."))
    left.normalize()
    return left, point


def _open_band(wire, signed, normal):
    """The band between an open curve and its offset by `signed` (makeOffset2D's sign
    convention for this wire, see _side_sign)."""
    line = _straight(wire)
    if line is not None:
        # A straight wire has no plane of its own for OpenCASCADE: built directly.
        start, d = line
        points = [v.Point for v in _ordered_vertexes(wire)]
        lo = min((p - start).dot(d) for p in points)
        hi = max((p - start).dot(d) for p in points)
        a, b = start + d * lo, start + d * hi
        left = App.Vector(normal).cross(d)
        left.normalize()
        shift = left * signed
        return Part.Face(Part.makePolygon([a, b, b + shift, a + shift, a]))
    try:
        band = wire.makeOffset2D(signed, JOIN, True, True)
    except Exception as exc:
        raise PrismError(
            tr("The wall cannot follow this curve: {error}. Try a thinner wall.", error=(str(exc) or "OCC"))
        )
    faces = band.Faces
    if len(faces) > 1:
        try:
            faces = merge_faces.refined(band).Faces
        except Exception:
            pass
    if len(faces) != 1 or band.Area < TOL:
        raise PrismError(tr("The wall cannot follow this curve. Try a thinner wall."))
    return faces[0]


def _side_sign(wire, normal, thickness):
    """The makeOffset2D distance that puts a band of `thickness` on the curve's left
    (OpenCASCADE's sign depends on the plane it finds for an open wire)."""
    if _straight(wire) is not None:
        return thickness  # _open_band builds straight bands with "left" = positive
    left, point = _left(wire, normal)
    probe = point + left * min(thickness * 0.5, 1e-3 + thickness * 0.25)
    try:
        band = wire.makeOffset2D(thickness, JOIN, True, True)
        if band.isInside(probe, 1e-6, True):
            return thickness
    except Exception:
        pass
    return -thickness


def _shift_open(wire, signed, normal):
    """The open curve moved sideways by `signed` towards its left (negative: right), or
    None when the offset collapses."""
    if abs(signed) < 1e-12:
        return wire.copy()
    line = _straight(wire)
    if line is not None:
        _start, d = line
        left = App.Vector(normal).cross(d)
        left.normalize()
        moved = wire.copy()
        moved.translate(left * signed)
        return moved
    sign = 1.0 if _side_sign(wire, normal, abs(signed)) > 0 else -1.0
    try:
        moved = wire.makeOffset2D(signed * sign, JOIN, False, True)
    except Exception:
        return None
    if moved.isNull() or not moved.Edges:
        return None
    return moved if moved.ShapeType == "Wire" else Part.Wire(moved.Edges)


TOO_THICK = (
    tr("The wall is too thick for this profile: it closes up inside it. Use a thinner wall or "
    "another Wall Location.")
)


def _offset_region(region, distance):
    """The flat face `region` grown (distance > 0) or shrunk (< 0) by |distance|. A face
    made from a hole's loop faces the other way, and OpenCASCADE then grows it for a
    negative distance: the direction is checked by the area."""
    bigger = distance > 0
    for d in (distance, -distance):
        try:
            found = region.makeOffset2D(d, JOIN)
        except Exception:
            continue
        if found.isNull() or not found.Faces:
            continue
        if (found.Area > region.Area) == bigger:
            return found
    raise PrismError(TOO_THICK)


def _closed_band(wire, outward, inward):
    """The band around a closed loop from `inward` inside it to `outward` outside it (mm,
    both >= 0), as a face with a hole. Worked out on a face of the loop alone (a face's
    offset grows it for a positive distance, whatever way its wire runs)."""
    region = Part.Face(Part.Wire(wire.OrderedEdges if hasattr(wire, "OrderedEdges") else wire))
    outer = _offset_region(region, outward) if outward > TOL else region
    inner = _offset_region(region, -inward) if inward > TOL else region
    if inner.Area < TOL:
        raise PrismError(TOO_THICK)
    band = outer.cut(inner)
    try:
        band = merge_faces.refined(band)
    except Exception:
        pass
    if (
        band.isNull()
        or band.Area < TOL
        or abs(band.Area - (outer.Area - inner.Area)) > 1e-6 * (1.0 + outer.Area)
    ):
        raise PrismError(TOO_THICK)
    return band


def thin_walls(faces, wires, normal, location, thickness):
    """The cross-section of a thin extrude: a Wall per closed loop of `faces` and per open
    curve of `wires`, `thickness` thick at `location` ("side1" | "center" | "side2")."""
    thickness = float(thickness)
    if thickness < 1e-6:
        raise PrismError(tr("The wall thickness must be more than zero."))
    if location not in LOCATIONS:
        raise PrismError("unknown wall location %r" % (location,))  # no-tr
    half = thickness / 2.0
    walls = []
    for face in faces:
        outer = face.OuterWire
        for wire in face.Wires:
            hole = not wire.isSame(outer)
            # side1 = into the profile: inward from the outline, outward from a hole.
            if location == "center":
                outward, inward = half, half
            elif (location == "side1") != hole:
                outward, inward = 0.0, thickness
            else:
                outward, inward = thickness, 0.0
            band = _closed_band(wire, outward, inward)
            for piece in band.Faces:
                walls.append(Wall(piece, normal=normal, hole=hole))
    for wire in wires:
        if wire.isClosed():
            face = Part.Face(wire)
            walls.extend(thin_walls([face], [], normal, location, thickness))
            continue
        sides = {"side1": [True], "side2": [False], "center": [True, False]}[location]
        size = half if location == "center" else thickness
        for on_left in sides:
            band = band_of_open(wire, size, on_left, normal)
            walls.append(Wall(band, wire, size, on_left, normal))
    if not walls:
        raise PrismError(tr("The profile has no outline to make a wall along."))
    return walls


# -- to object -----------------------------------------------------------------------------
ENDLESS = 1e9  # mm: no part reaches that far


def _plane_of(target):
    """(point, normal) of a flat face or a plane shape, or None for anything else."""
    surface = getattr(target, "Surface", None)
    if target.ShapeType == "Face" and surface is not None and hasattr(surface, "Axis"):
        if surface.TypeId == "Part::GeomPlane":
            middle = target.CenterOfMass
            if max(abs(middle.x), abs(middle.y), abs(middle.z)) > ENDLESS:
                # a construction plane has no edges and so no middle (5e99 mm): cut by a slab
                # that big, the kernel never came back (an Extrude to a tilted plane froze)
                middle = App.Vector(surface.Position)
            return middle, App.Vector(surface.Axis)
    if target.Solids:
        return None
    faces = target.Faces
    if len(faces) == 1 and faces[0].Surface.TypeId != "Part::GeomPlane":
        return None
    plane = target.findPlane() if hasattr(target, "findPlane") else None
    if plane is None:
        return None
    return App.Vector(plane.Position), App.Vector(plane.Axis)


def _span(shape):
    return shape.BoundBox.DiagonalLength


def _beyond(target, start, direction, size):
    """A big slab on the far side of `target`'s plane, seen from `start`."""
    point, normal = _plane_of(target)
    normal = App.Vector(normal).normalize()
    if abs(normal.dot(direction)) < 1e-9:
        raise PrismError(tr("The object is parallel to the extrusion direction; it cannot end there."))
    if (start - point).dot(normal) > 0:
        normal = normal * -1.0
    # Round where the profile meets the plane, not round the plane's own middle: a slab there,
    # sized by the way to go, did not reach a post 70 mm beside it, which came out too long.
    point = start + direction * ((point - start).dot(normal) / direction.dot(normal))
    # A square on the target plane, then pushed away from the profile.
    helper = App.Vector(1, 0, 0) if abs(normal.x) < 0.9 else App.Vector(0, 1, 0)
    u = normal.cross(helper).normalize()
    v = normal.cross(u).normalize()
    corners = [point + u * a * size + v * b * size for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    square = Part.Face(Part.makePolygon(corners + [corners[0]]))
    return square.extrude(normal * size)


def _bound(thing, way, room):
    """No point of `thing` lies farther along `way` than this: its box and `room` (the box of a face that was
    drawn is the one of its triangles, so a round one reaches out of it a little)."""
    box = thing.BoundBox
    size = (abs(way.x) * box.XLength + abs(way.y) * box.YLength + abs(way.z) * box.ZLength) / 2.0
    return box.Center.dot(way) + size + room


def _room(shape):
    """Drawn faces lie at most a two-thousandth of the shape's size inside the real ones (FreeCAD's
    Deviation); ten times that."""
    return max(shape.BoundBox.DiagonalLength * 5e-3, 0.05)


ROUND = ("Part::GeomCylinder", "Part::GeomCone", "Part::GeomSphere", "Part::GeomToroid")


def _sure_bound(face, way, bound):
    """_bound without room, where the kernel knows a face's box exactly once its triangles are left out
    (else `bound`)."""
    kind = face.Surface.TypeId
    if kind == "Part::GeomPlane":
        if any(not hasattr(edge.Curve, "Direction") and not hasattr(edge.Curve, "Center") for edge in face.Edges):
            return bound  # (a spline)
    elif kind not in ROUND:
        return bound
    return _bound(face.copy(False), way, 0.0)


def _ends_at(shape, way, least):
    """How far `shape` reaches along `way`, from the origin: its corners, and the points of a 0.05 mm mesh of the
    faces that can lie beyond them and beyond `least`. (The whole of each part was meshed for this: 20 s for an
    Extrude through All in an assembly of a hundred parts, at its opening and for each value typed, 2026-12-29.)"""
    best = max((v.Point.dot(way) for v in shape.Vertexes), default=-ENDLESS)
    faces, room = shape.Faces, _room(shape)
    for bound, i in sorted(((_bound(face, way, room), i) for i, face in enumerate(faces)), reverse=True):
        if bound <= max(best, least):
            break
        if _sure_bound(faces[i], way, bound) <= max(best, least) + 1e-6:
            continue
        # on a copy of the topology: a body's own shape may be passed as it is
        # (bodies.global_shape(copy=False)) and its faces must not keep this mesh
        points = faces[i].copy(False).tessellate(0.05)[0]
        WORK["meshed"] += 1
        best = max(best, max((p.dot(way) for p in points), default=best))
    return best


# How far the bodies a join through All measured reach (the `reach` of side()): the bodies before the step do
# not change between the step's own previews. The same shape (isSame: the same geometry where it was) reaches
# as far. Kept with a shape of its own (Part.Shape: the same geometry, a wrapper nobody else moves), which
# also keeps its identity from being reused.
_REACH = {}  # (hash, direction) -> (shape, how far)
WORK = {"meshed": 0}  # faces meshed to see how far they reach (tests)
REACHES = 500


def _reach(shape, way, least, keep):
    key = (shape.hashCode(), way.x, way.y, way.z)
    found = _REACH.get(key)
    if keep and found is not None and found[0].isSame(shape):
        return found[1]
    if _bound(shape, way, _room(shape)) <= least:
        return least  # (its box ends before another part does)
    far = _ends_at(shape, way, least if not keep else -ENDLESS)
    if keep:
        while len(_REACH) >= REACHES:
            _REACH.pop(next(iter(_REACH)))
        _REACH[key] = (Part.Shape(shape), far)
    return far


def farthest(shapes, start, direction, keep=False):
    """How far along `direction` (from `start`) the shapes reach: where a join through All
    ends (the part's last point that way, like PartDesign's "up to last"). `keep`: the
    shapes are the body's (side()'s reach), whose ends are kept for the next preview."""
    way, begin = App.Vector(direction), start.dot(direction)
    best = begin
    for shape in shapes:
        if shape is not None and not shape.isNull():
            best = max(best, _reach(shape, way, best, keep))
    return best - begin


def _section_faces(sections):
    return [s.face if isinstance(s, Wall) else s for s in sections]


def _sweep(sections, vec, taper, holes="legacy", closes=None):
    pieces = []
    for section in sections:
        if isinstance(section, Wall):
            pieces.append(section.extrude(vec, taper, holes, closes))
        else:
            pieces.append(tapered(section, vec, taper, holes, None, closes))
    if len(pieces) == 1:
        return pieces[0]
    apart = abs(taper) < 1e-9 and not any(isinstance(s, Wall) for s in sections)
    return _side_by_side(pieces) if apart else pieces[0].fuse(pieces[1:])


def _side_by_side(pieces):
    """The prisms of several areas of one sketch in one shape. They never reach into each other, so none of them can get
    lost, but OpenCASCADE's fuse does lose one: two round ones that touch along a line. Then they are put together one by
    one, and those that only touch stay beside each other."""
    whole = pieces[0].fuse(pieces[1:])
    if _is_sum(whole, pieces):
        return whole
    lumps = []
    for piece in pieces:
        for lump in list(lumps):
            both = lump.fuse(piece)
            if len(both.Solids) == 1 and _is_sum(both, [lump, piece]):
                lumps.remove(lump)
                piece = both
        lumps.append(piece)
    return lumps[0] if len(lumps) == 1 else Part.makeCompound([s for lump in lumps for s in lump.Solids])


def _is_sum(whole, pieces):
    from . import boolean_guard as guard

    for volume in (guard._volume, guard._exact_volume):
        size = sum(volume(p) for p in pieces)
        if abs(volume(whole) - size) <= guard.REL * size:
            return True
    return False


def _check_closes(closes, reached):
    """Refuses a sweep that reaches past where one of its holes closed (closes: where they
    close along it, `reached`: how far the extrusion really goes)."""
    if closes and reached > min(closes) + 1e-6:
        raise PrismError(_closes(reached, None))


def _starts(sections, direction):
    """Points just past the profile, one per section (which pieces of a trimmed prism
    hold the profile)."""
    found = []
    for face in _section_faces(sections):
        try:
            point = _inside_point(face)
        except Exception:
            point = face.CenterOfMass
        found.append(point + direction * 1e-3)
    return found


def _inside_point(face):
    """A point well inside a flat face (a band's centre of mass lies in its hole): the
    centre of its biggest triangle."""
    center = face.CenterOfMass
    if face.isInside(center, 1e-6, True):
        return center
    try:
        points, triangles = face.tessellate(0.1)
        best = None
        for a, b, c in triangles:
            pa, pb, pc = App.Vector(points[a]), App.Vector(points[b]), App.Vector(points[c])
            area = (pb - pa).cross(pc - pa).Length
            if best is None or area > best[0]:
                best = (area, (pa + pb + pc) * (1.0 / 3.0))
        if best is not None:
            return best[1]
    except Exception:
        pass
    return center


# what the extrusion ends on (_to_target): the words when it does not get there, ...
NOT_REACHED = {
    "body": tr("The extrusion does not reach the body in this direction. Pick another object or flip."),
    "face": tr("The extrusion does not reach the face in this direction. Pick another object or flip."),
    "faces": tr(
        "The extrusion does not reach the face and the faces next to it in this direction. Pick another "
        "object or flip."
    ),
}
# ... and when a part of the profile goes past it
MISSED = {
    "body": tr(
        "Part of the profile misses the body, so the extrusion would never end there. Pick another object, or "
        "a face that covers the whole profile."
    ),
    "face": tr(
        "Part of the profile misses the face, so the extrusion would never end there. Pick another object, or "
        "a face that covers the whole profile."
    ),
    "faces": tr(
        "Part of the profile misses the face and the faces next to it, so the extrusion would never end there. "
        "Pick another object, or a face that covers the whole profile."
    ),
}


def _keep_start(pieces, starts, what):
    """The pieces the profile starts in, as one; `what`: a key of NOT_REACHED."""
    kept = []
    for solid in pieces:
        if any(solid.isInside(p, 1e-6, True) for p in starts):
            kept.append(solid)
    if not kept:
        raise PrismError(NOT_REACHED[what])
    return kept[0] if len(kept) == 1 else kept[0].fuse(kept[1:])


def _surface_shape(face, size):
    """The whole surface a curved face lies on (a cylinder's face: the whole cylinder),
    big enough to cut a prism `size` long: Fusion's To Object ends on the face extended."""
    surface = face.Surface
    try:
        kind = surface.TypeId
        if kind in ("Part::GeomCylinder", "Part::GeomCone"):
            return surface.toShape(0.0, 2.0 * math.pi, -size, size)
        if kind in ("Part::GeomSphere", "Part::GeomToroid"):
            return surface.toShape()
    except Exception:
        pass
    return face  # a free-form face ends the extrusion where it is


def _to_shape(sections, direction, target, run_hint, taper, reach, through=False, holes="legacy"):
    """The prism up to a curved face or a whole body: a long prism, split by the target,
    keeping the pieces that hold the profile. Raises when part of the profile misses it.
    through: Fusion's Through Body, the prism goes on through the body to where it leaves
    it (with any gap inside the body on the way)."""
    import BOPTools.SplitAPI as split_api

    starts = _section_faces(sections)
    origin = starts[0].CenterOfMass
    run = big_length(list(reach) + [target] + starts, origin)
    closes = []
    prism = _sweep(sections, direction * run, taper, holes, closes)
    points = _starts(sections, direction)
    if target.Solids:
        what = "body"
        trimmed = prism.cut(target)
        pieces = trimmed.Solids
        kept = _keep_start(pieces, points, what)
        if through:
            inside = prism.common(target).Solids
            if not inside:
                raise PrismError(NOT_REACHED["body"])
            # gaps inside the body on the way: pieces that do not run on to the far end
            gaps = [
                p
                for p in pieces
                if not any(p.isInside(q, 1e-6, True) for q in points)
                and farthest([p], origin, direction) < run * 0.98
            ]
            kept = kept.fuse(inside + gaps)
            try:
                kept = merge_faces.refined(kept)
            except Exception:
                pass
    else:
        what = "face" if len(target.Faces) == 1 else "faces"
        tool = _surface_shape(target.Faces[0], run * 2.0) if len(target.Faces) == 1 else target
        try:
            pieces = split_api.slice(prism, [tool], "Split").Solids
        except Exception as exc:
            raise PrismError(tr("The extrusion cannot end on that face: {error}", error=(str(exc) or "OCC")))
        kept = _keep_start(pieces, points, what)
    reached = farthest([kept], origin, direction)
    if reached > run * 0.98:
        raise PrismError(MISSED[what])
    _check_closes(closes, reached)
    return kept


def side(
    faces,
    direction,
    method,
    length,
    taper,
    target=None,
    reach=(),
    extend="",
    offset=0.0,
    holes="legacy",
):
    """The prism of one side: method "Length" | "ThroughAll" | "UpToFace" | "UpToLast".
    `faces`: the profile faces, or the Walls of a thin extrude (thin_walls). UpToFace:
    `extend` "adjacent" (target is the face and its neighbours: never extended) or
    "through" (a body: on through it); `offset` moves the end along the extrusion. `holes`:
    how a taper moves the profile's holes (HOLES)."""
    direction = App.Vector(direction).normalize()
    if method == "UpToFace" and target is not None and abs(float(offset)) > TOL:
        target = target.copy()
        target.translate(direction * float(offset))
    flat = _section_faces(faces)
    start = flat[0].CenterOfMass
    if method == "Length":
        if length < TOL:
            raise PrismError(tr("The distance must not be zero."))
        run = length
    elif method == "UpToLast":
        run = farthest(reach, start, direction, keep=True)
        if run < TOL:
            raise PrismError(
                tr("The part does not go on past the profile this way, so All reaches nothing. "
                "Flip the direction or use Distance.")
            )
    elif method == "UpToFace":
        if target is None:
            raise PrismError(tr("Pick the face or plane the extrusion goes to."))
        if extend == "through" and target.Solids:
            return _to_shape(
                faces, direction, target, length, taper, reach, through=True, holes=holes
            )
        if extend == "adjacent" or _plane_of(target) is None:
            return _to_shape(faces, direction, target, length, taper, reach, holes=holes)
        run, exact = _run_to_plane(flat, direction, target)
    else:
        run = big_length(list(reach) + list(flat), start)
    # a sweep longer than the extrusion (All, an inclined plane): a hole may close past its
    # end (closes), refused only when the extrusion itself reaches that far
    longer = method == "ThroughAll" or (method == "UpToFace" and not exact)
    closes = [] if longer else None
    prism = _sweep(faces, direction * run, taper, holes, closes)
    if method == "UpToFace" and not exact:
        prism = prism.cut(_beyond(target, start, direction, run * 4.0 + 2.0 * _span(prism)))
        _check_closes(closes, farthest([prism], start, direction))
    elif method == "ThroughAll":
        _check_closes(closes, farthest(reach, start, direction, keep=True))
    return prism


def _run_to_plane(faces, direction, target):
    """(length, exact) to reach the target's plane from the profile along `direction`.
    A plane parallel to the profile is reached exactly (no trimming, so a taper ends
    right there); an inclined one is passed a little and the prism trimmed by it. The
    target's own size never matters (an origin plane is endless)."""
    point, normal = _plane_of(target)
    normal = App.Vector(normal).normalize()
    denom = direction.dot(normal)
    if abs(denom) < 1e-9:
        raise PrismError(tr("The object is parallel to the extrusion direction; it cannot end there."))
    points = []
    for face in faces:
        points += [v.Point for v in face.Vertexes]
        try:
            points += list(face.tessellate(0.05)[0])
        except Exception:
            pass
        points.append(face.CenterOfMass)
    runs = [(point - App.Vector(p)).dot(normal) / denom for p in points]
    if max(runs) < TOL:
        raise PrismError(
            tr("The object is behind the profile in this direction. Pick another one or flip.")
        )
    if abs(abs(denom) - 1.0) < 1e-9 and max(runs) - min(runs) < 1e-7:
        return max(runs), True
    return max(runs) * 1.05 + 1.0, False


def _moved(shapes, vec):
    moved = []
    for shape in shapes:
        shape = shape.copy()
        shape.translate(vec)
        moved.append(shape)
    return moved


def build(faces, normal, spec, reach=(), wires=()):
    """_build(). A face to end on that is a piece of a smooth skin (extrude_smooth; spec "wide", "wide2":
    functions that give (the whole skin, the piece), or None): the extrusion ends on the skin, where it
    meets it first. Only when the picked piece is not there (it is on the far side of the body) does
    it go on to that one and the faces beside it."""
    wide = {}
    for key in ("", "2"):
        found = spec["wide" + key]() if spec.get("wide" + key) and spec.get("target" + key) else None
        if found is not None:
            wide[key] = found
    if wide:
        skins = {"target" + key: skin for key, (skin, _piece) in wide.items()}
        try:
            made = _build(faces, normal, dict(spec, **skins), reach, wires)
            if all(_ends_on(made, piece, float(spec.get("offset" + key) or 0.0), normal)
                   for key, (_skin, piece) in wide.items()):  # fmt: skip
                return made
        except PrismError:
            pass
    return _build(faces, normal, spec, reach, wires)


def _ends_on(made, piece, offset, normal):
    """Whether a face of `made` lies on the face `piece` (moved by the offset past the object)."""
    import Part

    from . import extrude

    for face in made.Faces:
        try:
            spot = extrude.interior_point(face)
            for by in {offset, -offset}:
                at = App.Vector(spot) + App.Vector(normal).normalize() * by
                if piece.distToShape(Part.Vertex(at))[0] < 1e-4:
                    return True
        except Exception:
            continue
    return False


def _build(faces, normal, spec, reach=(), wires=()):
    """The full prism. spec keys: side_type ("One side" | "Two sides" | "Symmetric"),
    reversed, start_offset, type, length, taper, target, extend, offset, type2, length2,
    taper2, target2, extend2, offset2, within (Two sides that go the same way: what lies between
    their ends, with the taper and the wall of the side that goes further), holes (HOLES; "legacy" when not given), and for a thin
    extrude "thin": {"location", "thickness", "location2", "thickness2"} (`wires`: the open
    curves of a thin extrude's profile)."""
    normal = App.Vector(normal).normalize()
    offset = float(spec.get("start_offset", 0.0))
    faces = unpinched(faces)  # (touching whole sketches carried together: one pinched face)
    wires = list(wires or [])
    if abs(offset) > TOL:
        faces = _moved(faces, normal * offset)
        wires = _moved(wires, normal * offset)
    thin = spec.get("thin")
    holes = spec.get("holes", "legacy")
    if not faces and not (thin and wires):
        raise PrismError(tr("The profile has no closed area to extrude."))
    tapers = (spec.get("taper", 0.0), spec.get("taper2", 0.0))
    if not thin and len(faces) > 1 and any(abs(float(t or 0.0)) > 1e-9 for t in tapers):
        faces = merged_faces(faces)  # touching profiles taper as one outline (Fusion)

    def sections(second=False):
        if not thin:
            return faces
        location = thin.get("location2" if second else "location", "side1")
        thickness = thin.get("thickness2" if second else "thickness", 1.0)
        return thin_walls(faces, wires, normal, location, thickness)

    direction = normal * (-1.0 if spec.get("reversed") else 1.0)
    side_type = spec.get("side_type", "One side")  # no-tr
    if side_type == "Two sides" and spec.get("within"):
        return _between(sections, direction, spec, reach, holes)
    parts = []
    if side_type == "Symmetric":
        half = float(spec.get("length", 0.0)) / 2.0
        first = sections()
        for d in (direction, direction * -1.0):
            parts.append(
                side(
                    first,
                    d,
                    spec.get("type", "Length"),
                    half,
                    spec.get("taper", 0.0),
                    spec.get("target"),
                    reach,
                    holes=holes,
                )
            )
    else:
        parts.append(
            side(
                sections(),
                direction,
                spec.get("type", "Length"),
                float(spec.get("length", 0.0)),
                spec.get("taper", 0.0),
                spec.get("target"),
                reach,
                spec.get("extend", ""),
                spec.get("offset", 0.0),
                holes,
            )
        )
        if side_type == "Two sides":
            parts.append(
                side(
                    sections(second=True),
                    direction * -1.0,
                    spec.get("type2", "Length"),
                    float(spec.get("length2", 0.0)),
                    spec.get("taper2", 0.0),
                    spec.get("target2"),
                    reach,
                    spec.get("extend2", ""),
                    spec.get("offset2", 0.0),
                    holes,
                )
            )
    prism = parts[0] if len(parts) == 1 else parts[0].fuse(parts[1:])
    try:
        prism = merge_faces.refined(prism)
    except Exception:
        pass
    if prism.isNull() or prism.Volume < TOL:
        raise PrismError(tr("The extrusion has no volume."))
    return prism


def _between(sections, direction, spec, reach, holes):
    """Two Sides that go the same way (Fusion: 10 and -5): the longer one's prism without its
    start, up to where the shorter one ends."""
    second = float(spec.get("length2", 0.0))
    first = float(spec.get("length", 0.0))
    by_length = spec.get("type", "Length") == "Length"
    if by_length and abs(first - second) < TOL:
        raise PrismError(tr("Both sides end in the same place, so nothing is left between them."))
    if by_length and second > first:
        faces, near = sections(second=True), first
        whole = side(faces, direction, "Length", second, spec.get("taper2", 0.0), holes=holes)
    else:
        faces, near = sections(), second
        whole = side(
            faces,
            direction,
            spec.get("type", "Length"),
            first,
            spec.get("taper", 0.0),
            spec.get("target"),
            reach,
            spec.get("extend", ""),
            spec.get("offset", 0.0),
            holes,
        )
    start = _section_faces(faces)[0].CenterOfMass
    size = whole.BoundBox.DiagonalLength * 2.0 + near + 10.0
    u, v = _across(direction)
    corner = start + direction * near - (u + v) * size
    square = Part.makePolygon(
        [corner, corner + u * 2 * size, corner + (u + v) * 2 * size, corner + v * 2 * size, corner]
    )
    kept = whole.cut(Part.Face(square).extrude(direction * -(near + size)))
    if kept.isNull() or kept.Volume < TOL:
        raise PrismError(tr("Side one ends before the end of side two: nothing is left between them."))
    try:
        kept = merge_faces.refined(kept)
    except Exception:
        pass
    return kept


def _across(direction):
    """Two directions square to `direction` and to each other."""
    helper = App.Vector(1, 0, 0) if abs(direction.x) < 0.9 else App.Vector(0, 1, 0)
    u = direction.cross(helper).normalize()
    return u, direction.cross(u).normalize()
