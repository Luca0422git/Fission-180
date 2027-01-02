# SPDX-License-Identifier: LGPL-2.1-or-later
"""Volumes, areas and mass properties of shapes with free-form geometry, measured exactly.

Luca's NREAL AIR HMD benchmark (2026-11-23): OpenCASCADE's default measuring (BRepGProp, what
FreeCAD's Volume, Area, CenterOfMass and MatrixOfInertia use) integrates each face with a
fixed number of points per span of its curves; on a spline wall that is 1e-4 to 3e-4 off,
and differently for the two kinds of the same wall (an extruded sketch spline, a STEP file's
B-spline surface): a rebuilt temple housing read 2903.63 mm3 against the original's 2902.63
mm3 although their faces lie within 0.22 um. FreeCAD has no Python call for OpenCASCADE's
adaptive measuring. Cut into slabs, each face spans less of its splines and the same fixed
integration is exact: a 40 x 6 mm spline wall was 2.7e-4 off in one piece, 2e-11 in four
(0.03 s).

First volume_exact reads the faces one by one, along their knots: 0.1 s for a finished form of 20 faces,
right to 1e-8 (the slabs below stayed 2e-3 off there, 2026-12-23). Where it cannot (a kind of surface it does
not know, faces that do not close), the slabs do it.

FreeCAD's own number is no judge of that reading. Its points on a face do not grow with the face's length, and a
hose or a spring that is one long face can come out at anything from a ninth to twice its volume; the right reading
was thrown away then for being too far from it (until 2026-12-30). What the reading says of itself is asked first:
the faces close, and the volume is the same along x, y and z (volume_exact). `signed` is for who judges a result
by its volume.

The slabs:

A shape with free-form geometry (a surface other than plane, cylinder, cone, sphere and
torus, or an edge other than a line or circle) is cut by planes across the longest side of its
box into 4, then 8 (then 16) pieces, until a count agrees with the one before (the first with
FreeCAD's own number, else across the two longest sides at once: most shapes with a text, a thread's cone or a tapered wall were right
already, and need one count, not two). A solid with only a few free-form faces has those cut,
not the whole solid: a coil took 1.2 to 3 s, and its volume moved by 1e-7 with where the
planes met it, because a solid's cut is closed only to the kernel's tolerance; now 0.4 s and
the same each time. A shape without free-form geometry, a
shape of more than MAX_FACES faces, a cut that fails, or pieces that do not add up to within
1 % of FreeCAD's own number keep FreeCAD's own number. Needs FreeCAD (Part); no Qt.
"""

import collections
import time

ANALYTIC_SURFACES = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")
ANALYTIC_CURVES = ("Line", "LineSegment", "Circle", "ArcOfCircle")
COUNTS = (4, 8, 16)  # pieces tried, until two counts agree
WRONG_WAY = 1e-6  # relative: cuts in both directions say something else than in one
AGREE = 1e-8  # relative (numbers are shown to 6 digits)
MAX_FACES = 400  # (each count is a General Fuse of the whole shape)
MOST_FACES = 5000  # read along its knots, face by face (a housing of 450 faces: FreeCAD's own number 3 % off)
FEW_FACES = 8  # a solid with at most so many free-form faces has only those cut (a gear's
# 82 took 1.2 s one by one, 0.25 s in one piece)
SLOW_S = 2.0  # a count that took longer than this is the last one tried
SANE = 0.01  # the pieces must add up to FreeCAD's own number within 1 %
NEAR = 0.001  # ... and within 0.1 % when no two counts agreed (FreeCAD's own number is at most
# 3e-4 off; the neck of a jar with a modeled thread read 0.8 % too much, 2026-12-22: a cut
# lost a piece of a flank, it took longer than SLOW_S and nothing checked it)
GRID_FACES = 60  # stretched round solids (_grid): at most so many faces
GRID_COUNTS = (4, 6)  # cuts across each side of the box (0.4 and 0.8 s for a cylinder)
GRID_OFF = 0.037  # ... this part of a slab off the even places
GRID_AGREE = 1e-6
_GRIDS = {}  # the last solid cut so and its pieces: volume, area and mass ask one after another
KEEP_SOLIDS = 300
_SOLIDS = collections.OrderedDict()  # shape_id.Itself -> {"solid", "volume", "area", "all"}
_KNOTS = {}  # the solid read last along its knots (volume_exact) and what came of it
OWN_SANE = 0.1  # (volume_exact checks itself: its faces must close. FreeCAD's number of what a ball and a ring share
# was 2 % off, and the area of a face of it 4 %)
GRID_SANE = 0.03  # (OpenCASCADE's own number there is up to 1 % off)


def free_form(shape):
    """The shape has a face or an edge OpenCASCADE's fixed integration does not measure
    exactly."""
    try:
        for face in shape.Faces:
            if type(face.Surface).__name__ not in ANALYTIC_SURFACES:
                return True
        return _free_edge(shape)
    except Exception:
        return False


def _free_edge(shape):
    for edge in shape.Edges:
        try:
            if type(edge.Curve).__name__ not in ANALYTIC_CURVES:
                return True
        except Exception:
            continue  # (a degenerate edge has no curve)
    return False


def _worth_it(shape, most=MAX_FACES):
    try:
        return not shape.isNull() and shape.countElement("Face") <= most and free_form(shape)
    except Exception:
        return False


def _planes(shape, count, turn=0):
    """count - 1 planes across the longest side of the shape's box (turn 1: the second longest),
    evenly spaced, each far bigger than the shape."""
    import FreeCAD as App
    import Part

    box = shape.BoundBox
    lengths = (box.XLength, box.YLength, box.ZLength)
    axis = sorted(range(3), key=lambda k: -lengths[k])[turn]
    size = 2.0 * (1.0 + box.DiagonalLength)
    lo = (box.XMin, box.YMin, box.ZMin)[axis]
    hi = (box.XMax, box.YMax, box.ZMax)[axis]
    normal = App.Vector(*[1.0 if k == axis else 0.0 for k in range(3)])
    out = []
    for i in range(1, count):
        at = App.Vector(box.Center)
        setattr(at, "xyz"[axis], lo + (hi - lo) * i / count)
        plane = Part.makePlane(size, size, App.Vector(0, 0, 0), normal)
        plane.translate(at - plane.CenterOfMass)
        out.append(plane)
    return out


def _split(shape, count, both=False):
    """The shape's own pieces, cut by the planes in one General Fuse (a common per slab took
    ten times as long: 2.5 s on a forged lever of 409 faces, 0.25 s this way)."""
    _result, pieces = shape.generalFuse(
        _planes(shape, count) + (_planes(shape, count, 1) if both else [])
    )
    return list(pieces[0])


def _converged(shape, measure, plain):
    return _slabs(shape, measure, plain)[:2]


class _Uncut(ValueError):
    """The planes left the shape whole."""


def _slabs(shape, measure, plain):
    """(value, pieces, agreed): measure(pieces) of the shape cut into pieces, cut finer until a
    count agrees with the one before (`plain`, FreeCAD's own number, before the first); (plain,
    None, False) when it cannot be done. shape: one solid, one face or a list of faces (the
    General Fuse names the pieces of those, not of a compound's or a shell's).

    Cut across the longest side. Where the first counts do not agree that way, once across the
    two longest at once: when that says something else, the longest side was the wrong way (a
    wave of 20 x 20 cut along its crests stayed 7e-5 off however fine, 2026-12-23) and the cuts
    in both go on."""
    began = time.perf_counter()

    def cut(count, both=False):
        ways = (True,) if both else ()
        if isinstance(shape, list):
            pieces = [piece for face in shape for piece in _split(face, count, *ways)]
        else:
            pieces = _split(shape, count, *ways)
        if len(pieces) <= (len(shape) if isinstance(shape, list) else 1):
            raise _Uncut  # (a plane right through a stretched round wall's seam)
        total = measure(pieces)
        if abs(total - plain) > SANE * max(1.0, abs(plain)):
            raise ValueError("a cut that lost or doubled material")  # no-tr
        return total, pieces

    def apart(a, b):
        return abs(a - b) / max(1.0, abs(a))

    value, pieces, agreed, unsettled, last = plain, None, False, 0.0, plain
    try:
        for k, count in enumerate(COUNTS):
            try:
                value, pieces = cut(count)
            except _Uncut:
                continue
            if apart(value, last) <= AGREE:
                agreed = True
                break
            if time.perf_counter() - began > SLOW_S:
                break
            unsettled, last = apart(value, last), value
            if k == 1 and unsettled > WRONG_WAY / 2.0:  # (less: a thread, 3e-7, is as it is)
                try:
                    other = cut(COUNTS[0], True)
                    if apart(other[0], value) > WRONG_WAY:
                        value, pieces = cut(COUNTS[1], True)
                        break
                except Exception:
                    pass  # (these cuts failed: the ones in one direction stand)
    except Exception:
        return plain, None, False
    if not agreed and abs(value - plain) > NEAR * max(1.0, abs(plain)):
        return plain, None, False
    return value, pieces, agreed


def _rational(solid):
    """The solid has few faces and one of them is a rational spline: a round face stretched by
    different factors (Scale, Non Uniform)."""
    try:
        if solid.countElement("Face") > GRID_FACES:
            return False
        for face in solid.Faces:
            surface = face.Surface
            if type(surface).__name__ == "BSplineSurface" and (
                surface.isURational() or surface.isVRational()
            ):
                return True
    except Exception:
        pass
    return False


def _grid(solid, measure, plain):
    """(value, pieces) with the solid cut across all three sides of its box, for a stretched round
    solid whose slabs did not settle, or were not cut at all: OpenCASCADE's own number of a
    cylinder made oval is 0.9 % off, the same after slabs along its axis; this one 1e-6 (a ball
    4e-5). The planes keep off the middle: there the seams are. (plain, None) when it fails."""
    import FreeCAD as App
    import Part

    box = solid.BoundBox
    lengths = (box.XLength, box.YLength, box.ZLength)
    low = (box.XMin, box.YMin, box.ZMin)
    size = 2.0 * (1.0 + box.DiagonalLength)
    value, pieces = plain, None
    if _GRIDS.get("solid") is None or not _GRIDS["solid"].isSame(solid):
        _GRIDS.clear()
        _GRIDS["solid"] = solid
    try:
        for count in GRID_COUNTS:
            planes = []
            for axis in range(3):
                normal = App.Vector(*[1.0 if k == axis else 0.0 for k in range(3)])
                for i in range(1, count):
                    at = App.Vector(box.Center)
                    at[axis] = low[axis] + lengths[axis] * (i + GRID_OFF) / count
                    plane = Part.makePlane(size, size, App.Vector(0, 0, 0), normal)
                    plane.translate(at - plane.CenterOfMass)
                    planes.append(plane)
            cut = _GRIDS.get(count)
            if cut is None:
                cut = _GRIDS[count] = list(solid.generalFuse(planes)[1][0])
            total = measure(cut)
            if len(cut) < 2 or abs(total - plain) > GRID_SANE * max(1.0, abs(plain)):
                break
            settled = pieces is not None and abs(total - value) <= GRID_AGREE * abs(total)
            value, pieces = total, cut
            if settled:
                break
    except Exception:
        pass
    return value, pieces


def _solid_converged(solid, measure, plain):
    if _stretched(solid):
        found = _grid(solid, measure, plain)
        if found[1]:
            return found
    value, pieces, agreed = _slabs(solid, measure, plain)
    if not agreed and _rational(solid):
        found = _grid(solid, measure, plain)
        if found[1]:
            return found
    return value, pieces


def _stretched(solid):
    """Every face is a spline and one a rational one: a body Scale made of a round one. The slabs
    never settle on it (4 s wasted), the grid measures it at once."""
    try:
        return _rational(solid) and all(
            type(face.Surface).__name__ == "BSplineSurface" for face in solid.Faces
        )
    except Exception:
        return False


def _by_face(solid):
    """(the solid's free-form faces, its others) when so few are free-form that they alone are
    cut, else None. A solid's volume and area are sums over its faces."""
    free, others = [], []
    for face in solid.Faces:
        (free if free_form(face) else others).append(face)
        if len(free) > FEW_FACES:
            return None
    return free, others


def _volumes(pieces):
    return sum(s.Volume for piece in pieces for s in piece.Solids)


def _outside_area(pieces):
    """The pieces' faces without the cuts: a face two pieces share is a cut (measured the same
    on both sides, so taking both away leaves exactly the original faces' area)."""
    seen = {}
    for piece in pieces:
        for face in piece.Faces:
            key = face.hashCode()
            entry = seen.setdefault(key, [face, 0])
            entry[1] += 1
    return sum(face.Area for face, n in seen.values() if n == 1)


def _face_area(face):
    from . import face_facts

    def work():
        plain = face.Area
        if plain <= 0 or not _worth_it(face):
            return plain
        from . import volume_exact

        own = volume_exact.face_area(face)
        # (a whole patch has no outline that could be read wrong: a hose's FreeCAD's own was 12 % off)
        if own is not None and (face_facts.known(face, "sane") or abs(own - plain) <= OWN_SANE * plain):
            return own  # (a ring cut by a ring: FreeCAD's 8e-4 off)
        return _converged(face, lambda pieces: sum(p.Area for p in pieces), plain)[0]

    return face_facts.kept(face, "area", work)


def plain_numbers(shape, name):
    """shape.Volume or shape.Area to tell two shapes apart, from what is kept of their faces: a form's are
    summed anew by FreeCAD in 0.3 s each. None: ask FreeCAD."""
    if shape.ShapeType not in ("Solid", "Compound", "CompSolid") or not _worth_it(shape):
        return None
    solids = shape.Solids
    if not solids or sum(len(s.Faces) for s in solids) != len(shape.Faces):
        return None
    total = 0.0
    for solid in solids:
        own = _by_knots(solid)
        if own is None:
            return None
        total += own.area if name == "Area" else own.volume
    return total


def _by_knots(solid, plain=None, either_way=False):
    """volume_exact's numbers for a solid, or None; kept for the one asked last (volume, area and mass
    are asked one after another). either_way: also those of a solid that is inside out."""
    from . import volume_exact

    last = _KNOTS.get("solid")
    if last is None or not last.isSame(solid) or last.Orientation != solid.Orientation:
        found = volume_exact.measure(solid, either_way=True)
        # (FreeCAD's number is no judge of a long bent tube: it was 8 times too small for one, and twice too large for
        # another. Who sums up to the same volume along x, y and z has read all of the faces, each once)
        if found is not None and not found.sane and found.apart > volume_exact.APART:
            plain = solid.Volume if plain is None else plain
            if abs(found.volume - plain) > OWN_SANE * abs(plain):
                found = None
        _KNOTS.update(solid=solid, found=found)
    found = _KNOTS["found"]
    return found if found is None or either_way or found.volume > 0 else None


def signed(solid):
    """solid.Volume (below 0 for one that is inside out), to judge a result by: FreeCAD's own number, but the exact one
    where FreeCAD's can be far off. Its places on a face are few and do not grow with the face's length: a hose that
    is one face came out at anything from a ninth to twice its volume (2026-12-30)."""
    if not any(_doubtful(face) for face in solid.Faces):
        return solid.Volume
    return _kept(solid, "signed", _signed_of)  # (also when it cannot be read: each boolean asks again)


def _signed_of(solid):
    own = _by_knots(solid, either_way=True)
    return solid.Volume if own is None else own.volume


def _doubtful(face):
    """A swept face (a high degree, or rational) of three stretches or more."""
    surface = face.Surface
    if type(surface).__name__ != "BSplineSurface" or max(surface.NbUKnots, surface.NbVKnots) < 4:
        return False
    return max(surface.UDegree, surface.VDegree) > 5 or surface.isURational() or surface.isVRational()


def _known(solid):
    """(what is kept of a solid wherever it stands: {"solid": it at its own origin, name: number ...}, its place).
    (Every copy of a part, and every part in a component that was moved, was measured anew: seconds in a big
    assembly each time its middle was asked for.)"""
    from . import shape_id

    own, place = shape_id.at_home(solid)
    key = shape_id.Itself(own)
    found = _SOLIDS.get(key)
    if found is None:
        found = _SOLIDS[key] = {"solid": own.Solids[0]}
        while len(_SOLIDS) > KEEP_SOLIDS:
            _SOLIDS.popitem(last=False)
    else:
        _SOLIDS.move_to_end(key)
    return found, place


def _kept(solid, name, work):
    """work(the solid at its own origin), or what it gave before."""
    try:
        found, _place = _known(solid)
    except Exception:
        return work(solid)
    if name not in found:
        found[name] = work(found["solid"])
    return found[name]


def _solid_area(solid):
    return _kept(solid, "area", _area_of)


def _solid_volume(solid):
    return _kept(solid, "volume", _volume_of)


def _area_of(solid):
    own = _by_knots(solid) if _worth_it(solid, MOST_FACES) else None
    if own is not None:
        return own.area
    plain = solid.Area
    if plain <= 0 or not _worth_it(solid):
        return plain
    parted = None if _stretched(solid) else _by_face(solid)
    if parted:
        rest = sum(face.Area for face in parted[1])
        value, _pieces, agreed = _slabs(
            parted[0], lambda pieces: rest + sum(p.Area for p in pieces), plain
        )
        if agreed or not _rational(solid):
            return value
    return _solid_converged(solid, _outside_area, plain)[0]


def _volume_of(solid):
    own = _by_knots(solid) if _worth_it(solid, MOST_FACES) else None
    if own is not None:  # (FreeCAD's own numbers are only asked for where they are needed: 0.3 s on 40 patches)
        return own.volume
    plain = solid.Volume
    if plain <= 0 or not _worth_it(solid):
        return plain
    parted = None if _stretched(solid) else _by_face(solid)
    if parted:
        import Part

        # (all faces in one compound: each face's share of the volume is counted from one
        # point, the middle of the compound's corners)
        value, _pieces, agreed = _slabs(
            parted[0], lambda pieces: Part.Compound(parted[1] + pieces).Volume, plain
        )
        if agreed or not _rational(solid):
            return value
    return _solid_converged(solid, _volumes, plain)[0]


def read_ahead(shape):
    """What volume() and area() of a shape need, face by face (a generator, see volume_exact.read_ahead):
    a body of 28 faces with a few cut through free-form patches took seconds in one go."""
    from . import volume_exact

    try:
        for solid in [shape] if shape.ShapeType == "Face" else shape.Solids:
            if shape.ShapeType != "Face":
                found, _place = _known(solid)
                if "volume" in found and "area" in found:
                    continue
                solid = found["solid"]  # (that is the one volume() and area() measure)
            if _worth_it(solid, MOST_FACES):
                yield from volume_exact.read_ahead(solid)
            yield
    except Exception:  # (volume() and area() have their own ways out)
        return


def volume(shape):
    """The volume of the shape's solids (mm3), exact for free-form ones."""
    try:
        return sum(_solid_volume(s) for s in shape.Solids)
    except Exception:
        try:
            return shape.Volume  # (a number all the same: a weight of 0 would be a lie)
        except Exception:
            return 0.0


def area(shape):
    """The area of the shape's faces (mm2), exact for free-form ones."""
    try:
        kind = shape.ShapeType
        if kind == "Face":
            return _face_area(shape)
        if kind == "Solid":
            return _solid_area(shape)
        solids = shape.Solids
        if solids and sum(len(s.Faces) for s in solids) == len(shape.Faces):
            return sum(_solid_area(s) for s in solids)
        return sum(_face_area(f) for f in shape.Faces)
    except Exception:
        try:
            return shape.Area
        except Exception:
            return 0.0


def _rows(matrix):
    return [
        [matrix.A11, matrix.A12, matrix.A13],
        [matrix.A21, matrix.A22, matrix.A23],
        [matrix.A31, matrix.A32, matrix.A33],
    ]


def solid_properties(solid):
    """{volume, area, center (x, y, z), inertia (3 x 3 rows, mm^5: density 1, about the
    centre, OpenCASCADE's signs)} of one solid, exact for a free-form one."""
    import FreeCAD as App

    own = _kept(solid, "all", _properties)
    place = App.Placement(solid.Placement)
    if place.isIdentity():
        return dict(own, inertia=[list(row) for row in own["inertia"]])
    turn, inertia = _rows(place.Rotation.toMatrix()), own["inertia"]
    half = [[sum(turn[i][k] * inertia[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return dict(
        own,
        center=tuple(place.multVec(App.Vector(*own["center"]))),
        inertia=[[sum(half[i][k] * turn[j][k] for k in range(3)) for j in range(3)] for i in range(3)],
    )


def _properties(solid):
    own = _by_knots(solid) if _worth_it(solid, MOST_FACES) else None
    if own is not None:
        return {"volume": own.volume, "area": own.area, "center": own.center, "inertia": own.inertia}
    plain = {
        "volume": solid.Volume,
        "area": solid.Area,
        "center": tuple(solid.CenterOfMass),
        "inertia": _rows(solid.MatrixOfInertia),
    }
    if plain["volume"] <= 0 or not _worth_it(solid):
        return plain
    total, pieces = _solid_converged(solid, _volumes, plain["volume"])
    if not pieces or total <= 0:
        return plain
    parts = []
    for piece in pieces:
        for s in piece.Solids:
            v = s.Volume
            if v > 0:
                parts.append((v, s.CenterOfMass, _rows(s.MatrixOfInertia)))
    if not parts:
        return plain
    weight = sum(v for v, _c, _m in parts)
    centre = [sum(v * c[k] for v, c, _m in parts) / weight for k in range(3)]
    inertia = [[0.0] * 3 for _ in range(3)]
    for v, c, m in parts:
        d = [c[k] - centre[k] for k in range(3)]
        dd = d[0] * d[0] + d[1] * d[1] + d[2] * d[2]
        for i in range(3):
            for j in range(3):
                # (the parallel axis theorem; the products carry OpenCASCADE's minus sign)
                inertia[i][j] += m[i][j] + v * ((dd if i == j else 0.0) - d[i] * d[j])
    return {
        "volume": total,
        "area": _solid_area(solid),
        "center": tuple(centre),
        "inertia": inertia,
    }
