# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Thread as a parametric feature in the body's timeline. No Qt here: the golden
models and headless tests build exactly what the Thread dialog builds.

Pick cylindrical faces (a shaft: an external thread; a hole: an internal one). The size is
taken from the diameter (Fusion does the same), the thread runs the full length of the face
or a given length from one end. Two ways to show it, like Fusion's Modeled checkbox:

  cosmetic (Modeled off)  the part is not changed; the thread is recorded (size, length,
                          class, hand) and drawn as a dashed helix on the face (thread_ui).
  modeled  (Modeled on)   the real thread is cut: an ISO 68-1 groove swept along a helix
                          (thread_core.py has the numbers). The thread has its standard
                          size whatever the cylinder was, as Fusion's modeled threads have: a
                          shaft is turned down (or built up) to the thread's major diameter,
                          a hole bored up (or filled in) to its minor diameter. A pipe thread
                          (ISO pipe "G": the 55 degree form; NPT: on a cone of 1 in 16) is
                          cut the same way.

The picked faces are always faces of the step right before the thread (its BaseFeature). When
that step changes (the step before the thread deleted, the thread dragged to another place in
the timeline, a face's name lost) the same cylinder is found again by where it is (refind()).

The feature is a PartDesign::FeaturePython, so later steps build on it and editing earlier
steps recomputes it. Saved documents store "fission180.thread.ThreadFeature": keep that name.
"""

import json
import math

import FreeCAD as App

from . import stood, thread_core as core
from . import thread_tables as tables
from . import merge_faces
from .i18n import tr

TYPE = "PartDesign::FeaturePython"
KIND = "Thread"
TOL = 1e-7
SIZE_TOL = 1e-3  # mm: a cylinder this near the thread's own diameter is left as it is

DEFAULTS = {
    "standard": "iso",
    "size": "",  # "" = taken from the face's diameter
    "designation": "",
    "thread_class": "",  # "" = the standard's usual class (6g / 6H, 2A / 2B)
    "direction": "right",
    "modeled": False,
    "full_length": True,
    "length": 10.0,
    "offset": 0.0,
    # room for printing, mm: every face of a modeled thread this far away from the other part
    # (FaceOffset, the other way round); None = leave it as it is
    "clearance": None,
    # of a thread of no standard ("custom"): mm and degrees; 0 = as the metric profile has it
    "pitch": 0.0,
    "groove_depth": 0.0,
    "groove_angle": 0.0,
    "groove_root": 0.0,
}
CUSTOM_PROPS = {"pitch": "Pitch", "groove_depth": "GrooveDepth", "groove_angle": "GrooveAngle", "groove_root": "GrooveRoot"}


class ThreadError(ValueError):
    """The thread cannot be made as asked; the message says why and what to do."""


def options_with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in (options or {}).items() if v is not None})
    return merged


# -- the cylinders ------------------------------------------------------------------------------
class Cylinder:
    """A cylindrical face to thread, in the coordinates of the shape it came from."""

    def __init__(self, face):
        surface = face.Surface
        if surface.TypeId != "Part::GeomCylinder":
            raise ThreadError(tr("Pick a cylindrical face: the side of a shaft or the wall of a hole."))
        axis = App.Vector(surface.Axis)
        axis.normalize()
        self.axis = axis
        self.radius = float(surface.Radius)
        # Positions along the axis, measured from the surface's own base point.
        self.base = App.Vector(surface.Center)
        zs = []
        for edge in face.Edges:
            for p in edge.discretize(16):
                zs.append((p - self.base).dot(axis))
        if not zs:
            raise ThreadError(tr("That face has no length to thread."))
        self.z0, self.z1 = min(zs), max(zs)
        # Fusion: a shaft gets an outside thread, a hole an inside one. The face's normal
        # points out of the material: towards the axis for a hole.
        u0, u1, v0, v1 = face.ParameterRange
        point = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        normal = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        foot = self.base + axis * (point - self.base).dot(axis)
        out = point - foot
        self.internal = normal.dot(out) < 0
        # The whole circle? (a half cylinder cannot hold a thread the way Fusion makes one)
        self.full = abs((u1 - u0) - 2.0 * math.pi) < 1e-6 or len(face.Wires) >= 2

    @classmethod
    def of_record(cls, one):
        """The cylinder of a thread as its step wrote it down (ThreadFeature.execute)."""
        found = cls.__new__(cls)
        found.base, found.axis = App.Vector(*one["base"]), App.Vector(*one["axis"])
        found.radius, found.internal = float(one["radius"]), bool(one["internal"])
        found.z0, found.z1 = float(one["z0"]), float(one["z1"])
        found.full = True
        return found

    @property
    def length(self):
        return self.z1 - self.z0

    @property
    def diameter(self):
        return 2.0 * self.radius

    def at(self, z):
        return self.base + self.axis * z

    def same_as(self, other, tol=1e-6):
        return (
            abs(self.radius - other.radius) < tol
            and abs(abs(self.axis.dot(other.axis)) - 1.0) < 1e-9
            and abs(self.z0 - other.z0) < tol
            and abs(self.z1 - other.z1) < tol
            and (self.base - other.base).cross(self.axis).Length < tol
        )


def cylinder_of(shape, face_name):
    try:
        face = shape.getElement(face_name)
    except Exception:
        raise ThreadError(
            tr("The face {face} is gone (an earlier step changed the part). Edit the thread and pick "
            "the face again.", face=face_name)
        )
    return Cylinder(face)


def is_cylinder(face):
    return getattr(face.Surface, "TypeId", "") == "Part::GeomCylinder"


def refind(shape, record, tol=1e-6):
    """(Cylinder, "FaceN"): the full cylinder of `shape` that is the one a thread was on
    (`record`: what its last recompute stored: base, axis, radius, internal), or None. The
    one sharing most of the old length wins."""
    if not record:
        return None
    axis = App.Vector(*record["axis"])
    base = App.Vector(*record["base"])
    best, overlap_best = None, 0.0
    for index, face in enumerate(shape.Faces, start=1):
        if not is_cylinder(face):
            continue
        try:
            c = Cylinder(face)
        except ThreadError:
            continue
        if not c.full or c.internal != record.get("internal", c.internal):
            continue
        if abs(c.radius - record["radius"]) > tol or abs(abs(c.axis.dot(axis)) - 1.0) > 1e-9:
            continue
        if (c.base - base).cross(axis).Length > tol:
            continue  # parallel but another axis
        # Positions along the old axis of the new face's ends.
        a = (c.at(c.z0) - base).dot(axis)
        b = (c.at(c.z1) - base).dot(axis)
        lo, hi = min(a, b), max(a, b)
        overlap = min(hi, record["z1"]) - max(lo, record["z0"])
        if overlap > overlap_best + tol:
            best, overlap_best = (c, "Face%d" % index), overlap
    return best


# -- sizes --------------------------------------------------------------------------------------
def size_for(cylinder, standard):
    """The designation Fusion proposes for a cylinder: a shaft at its own (major) diameter, a
    hole at its tap drill."""
    return tables.closest(standard, cylinder.diameter, internal=cylinder.internal)


def resolve(options, cylinder):
    """The Designation the options ask for (picking it from the face when not given)."""
    o = options_with_defaults(options)
    if o["standard"] == tables.CUSTOM:
        return _custom(o, cylinder)
    d = tables.find(o["standard"], o["designation"]) if o["designation"] else None
    if d is None and o["size"]:
        found = tables.designations(o["standard"], o["size"])
        d = found[0] if found else None
    if d is None:
        d = size_for(cylinder, o["standard"])
    if d is None:
        raise ThreadError(tr("No standard thread fits this face."))
    return d


def _custom(o, cylinder):
    pitch, depth, angle, root = (float(o[key]) for key in CUSTOM_PROPS)
    if pitch <= 0:
        raise ThreadError(tr("The pitch must be more than 0."))
    if min(depth, angle, root) < 0:
        raise ThreadError(tr("The groove's depth, angle and root cannot be negative."))
    d = tables.custom(cylinder.diameter, pitch, depth, angle, root, cylinder.internal)
    try:
        core.groove(d.diameter / 2.0, pitch, cylinder.internal, d.form)
    except ValueError as exc:
        raise ThreadError(str(exc))
    if not cylinder.internal and d.minor(False) <= TOL:
        raise ThreadError(tr("The groove is as deep as the shaft is thick."))
    return d


def thread_class(options, internal):
    o = options_with_defaults(options)
    return thread_class_for(o["standard"], o["thread_class"], internal)


def thread_class_for(standard, wanted, internal):
    """The class a thread of this standard uses on a hole (internal) or a shaft: the one
    asked for, its counterpart ("6g" asked for a hole: "6H"), else the usual one."""
    o = {"standard": standard}
    wanted = wanted or ""
    known = tables.classes(o["standard"], internal)
    if wanted in known:
        return wanted
    # "6g" asked for a hole: the matching internal class ("6H"); else the usual one.
    swapped = wanted[:-1] + wanted[-1:].swapcase() if wanted else ""
    if o["standard"] == "ansi" and wanted[-1:] in ("A", "B"):
        swapped = wanted[:-1] + ("B" if internal else "A")
    if swapped in known:
        return swapped
    return tables.default_class(o["standard"], internal)


# -- the geometry -------------------------------------------------------------------------------
def _frame(cylinder):
    """Placement taking the thread's local frame (z = the axis) to the shape's coordinates."""
    rotation = App.Rotation(App.Vector(0, 0, 1), cylinder.axis)
    return App.Placement(cylinder.base, rotation)


def _sweep(spine, profile):
    """The groove swept along the helix (Frenet frame: the profile stays in a plane through
    the axis). OpenCASCADE's default tolerance (1e-4) leaves the swept surfaces off by enough
    to change a thread's volume by about 0.02 %; 1e-6 matches the formula and is as fast."""
    import Part

    try:
        maker = Part.BRepOffsetAPI.MakePipeShell(spine)
        maker.setFrenetMode(True)
        maker.setTolerance(1e-6, 1e-6, 1e-4)
        maker.add(profile)
        maker.build()
        maker.makeSolid()
        shape = maker.shape()
        if not shape.isNull() and shape.Solids:
            return shape
    except Exception:
        pass
    return spine.makePipeShell([profile], True, True)


# -- one face per side: the thread screwed as a whole (Fusion: one face per flank) ---------------
# A thread built the old way (a groove swept along Part.makeLongHelix) has one face per turn
# on each flank and on its root. Now the groove is screwed up the axis (_screw_groove): its
# sides are ruled surfaces between helices (each side of the groove, turned and lifted
# together, is a straight line between its corners at every angle: exactly the screwed
# side), one surface per side for the whole thread. FreeCAD's booleans still get one face per turn of each surface (each starting on
# the cylinders' seam, as the old faces did): a boolean on faces of many turns proved
# unreliable (a whole M33 groove lost, 2026-12-18). The faces of one surface are then joined
# (_join), keeping their edges one turn long: FreeCAD measures a volume with at most 61
# points along each edge, which is wrong on an edge of many turns (13 % on an M3 thread 40 mm
# long, 2026-12-18). A thread of more than TURNS_PER_FACE turns gets a few faces per side.
# The crest stays one face per turn: it is the turned cylinder, cut by its seam once a turn,
# and FreeCAD joins those pieces only together with their edges (as removeSplitter does),
# which brings the wrong volumes back. (Screwing the crest with the groove, a profile one
# pitch long that tiles the thread, gave solids FreeCAD's booleans got wrong, 2026-12-18.)
HELIX_DEGREE = 11  # the helices: degree 11, two spans per turn, C2 (as FreeCAD's own)
HELIX_MULTIPLICITY = 9
SPANS_PER_TURN = 2
SAMPLES_PER_SPAN = 16
TURNS_PER_FACE = 24
_FIT = []


def _solved(matrix, rows):
    """x of matrix * x = rows (Gauss with pivots; a handful of plain numbers)."""
    n = len(matrix)
    work = [list(matrix[i]) + list(rows[i]) for i in range(n)]
    for i in range(n):
        best = max(range(i, n), key=lambda k: abs(work[k][i]))
        work[i], work[best] = work[best], work[i]
        for k in range(n):
            if k != i:
                f = work[k][i] / work[i][i]
                work[k] = [a - f * b for a, b in zip(work[k], work[i])]
    return [[value / work[i][i] for value in work[i][n:]] for i in range(n)]


def _span_fit():
    """(samples, basis, solver) of one span of a helix: where on it (0..1) it is looked at,
    the 12 Bernstein polynomials there, and the matrix that gives its poles 3 to 8 from what
    the other six (its two ends with their first and second derivatives) leave over."""
    if not _FIT:
        n, m = HELIX_DEGREE, SAMPLES_PER_SPAN
        samples = [(1.0 - math.cos(math.pi * (k + 0.5) / m)) / 2.0 for k in range(m)]
        basis = [
            [math.comb(n, i) * t**i * (1.0 - t) ** (n - i) for i in range(n + 1)] for t in samples
        ]
        inner = [row[3:9] for row in basis]
        normal = [[sum(r[a] * r[b] for r in inner) for b in range(6)] for a in range(6)]
        solver = _solved(normal, [[r[a] for r in inner] for a in range(6)])
        _FIT.append((samples, basis, solver))
    return _FIT[0]


def _span_poles(r0, z0, pitch, grow, sign, a, width):
    """The 12 Bezier poles of a helix's span from turn `a`, `width` turns long."""
    n, w = HELIX_DEGREE, sign * 2.0 * math.pi
    g = grow * pitch

    def at(s):
        r, c, d = r0 + g * s, math.cos(w * s), math.sin(w * s)
        return (r * c, r * d, z0 + pitch * s), r, c, d

    def end(s, way):  # the pole at an end and the two next to it
        first, r, c, d = at(s)
        d1 = (g * c - r * w * d, g * d + r * w * c, pitch)
        d2 = (-2.0 * g * w * d - r * w * w * c, 2.0 * g * w * c - r * w * w * d, 0.0)
        step, curve = way * width / n, width * width / (n * (n - 1.0))
        second = [p + step * v for p, v in zip(first, d1)]
        third = [curve * k + 2.0 * q - p for p, q, k in zip(first, second, d2)]
        return [first, second, third]

    samples, basis, solver = _span_fit()
    low, high = end(a, 1.0), end(a + width, -1.0)
    ends = {0: low[0], 1: low[1], 2: low[2], 11: high[0], 10: high[1], 9: high[2]}
    left = []
    for t, row in zip(samples, basis):
        point = at(a + width * t)[0]
        left.append([point[k] - sum(row[i] * p[k] for i, p in ends.items()) for k in range(3)])
    inner = [[sum(f * l[k] for f, l in zip(row, left)) for k in range(3)] for row in solver]
    return low + inner + high[::-1]


def _helices(points, pitch, grow, sign, s0, s1):
    """The helices of the profile's points (r, z), from turn s0 to s1: one B-spline each, all
    with the same knots, within about 1e-9 of their radius of the true helix. Each half turn is
    fitted by itself, its ends with their first and second derivatives exact, so the spans
    join smoothly (C2). (One fit of the whole helix with numpy was as near, but took seconds
    on a busy computer: its many threads waited for each other.)"""
    import Part

    spans = max(1, int(round((s1 - s0) * SPANS_PER_TURN)))
    width = (s1 - s0) / float(spans)
    knots = [s0 + (s1 - s0) * k / float(spans) for k in range(spans + 1)]
    full = HELIX_DEGREE + 1
    mults = [full] + [HELIX_MULTIPLICITY] * (spans - 1) + [full]
    out = []
    for r0, z0 in points:
        poles, before = [], []
        for k in range(spans):
            span = _span_poles(r0, z0, pitch, grow, sign, knots[k], width)
            if k:  # (the pole over the joint: a knot of multiplicity 9 leaves one of each side's)
                poles.append([2.0 * q - p for p, q in zip(before[9], before[10])])
            poles.extend(span[2 if k else 0 : 10])
            before = span
        poles.extend(before[10:])
        curve = Part.BSplineCurve()
        curve.buildFromPolesMultsKnots(
            [App.Vector(*p) for p in poles], mults, knots, False, HELIX_DEGREE
        )
        out.append(curve)
    return out


def _ruled(first, second):
    """The surface of straight lines between two helices at equal parameters (a side of the
    profile screwed along the axis), u across it, v along the helices."""
    import Part

    surface = Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(
        [first.getPoles(), second.getPoles()],
        [2, 2],
        first.getMultiplicities(),
        [0.0, 1.0],
        first.getKnots(),
        False,
        False,
        1,
        first.Degree,
    )
    return surface


def _screw_groove(corners, pitch, turns, grow, left_hand):
    """The groove (corners: a closed polygon (r, z) at angle 0) screwed `turns` (a whole
    number) up the z axis, its radii growing `grow` per length (a taper thread): one face per
    side per turn, each starting at angle 0 (where a cylinder's seam is), the faces of a side
    (in pieces of at most TURNS_PER_FACE turns) on one surface, so that they can be joined
    into one face (_join)."""
    import Part

    sign = -1.0 if left_hand else 1.0
    pieces = max(1, int(math.ceil(turns / float(TURNS_PER_FACE))))
    bounds = [int(round(turns * k / float(pieces))) for k in range(pieces + 1)]
    count = len(corners)
    faces = []
    ends = []
    for k in range(pieces):
        s0, s1 = bounds[k], bounds[k + 1]
        helices = _helices(corners, pitch, grow, sign, s0, s1)
        for i in range(count):
            surface = _ruled(helices[i], helices[(i + 1) % count])
            for turn in range(s0, s1):
                faces.append(surface.toShape(0.0, 1.0, float(turn), float(turn + 1)))
        if k == 0:
            ends.append([h.value(float(s0)) for h in helices])
        if k == pieces - 1:
            ends.append([h.value(float(s1)) for h in helices])
    for points in ends:
        faces.append(Part.Face(Part.makePolygon(points + [points[0]])))
    shell = Part.makeShell(faces)
    shell.sewShape(1e-7)
    shells = [shell] if shell.ShapeType == "Shell" else shell.Shells
    if len(shells) != 1 or not shells[0].isClosed():
        raise ThreadError("the screwed groove did not close")  # no-tr
    solid = Part.Solid(shells[0])
    if solid.Volume < 0:
        solid.reverse()
    if not solid.isValid():
        raise ThreadError("the screwed groove is not a valid solid")  # no-tr
    return solid


def _crest_bands(corners, pitch, turns, grow, left_hand, internal, crest):
    """Surfaces lying exactly on the crest (a cylinder, or a cone for a taper thread, of
    radius `crest` at z = 0 growing `grow` per length), one per TURNS_PER_FACE turns as the
    groove's (_screw_groove): each a ruled surface between the helices where the crest meets
    the flanks, a little wider (into the grooves): [(surface, first turn, last turn)], in the
    profile's own frame (before _one_face_tool's move a pitch down), or [] when the crest
    does not cut both flanks."""
    if internal:
        root_low, root_up, open_low, open_up = corners[1], corners[2], corners[0], corners[3]
    else:
        root_low, root_up, open_low, open_up = corners[0], corners[3], corners[1], corners[2]

    def cross(a, b):  # z where the side a-b meets the crest's cone, or None
        (r0, z0), (r1, z1) = a, b
        span = (r1 - r0) - grow * (z1 - z0)
        if abs(span) < 1e-12:
            return None
        t = (crest + grow * z0 - r0) / span
        return z0 + t * (z1 - z0) if 1e-9 < t < 1.0 - 1e-9 else None

    top, bottom = cross(root_up, open_up), cross(root_low, open_low)
    if top is None or bottom is None:
        return []
    bottom += pitch  # the next groove's
    wide = 0.05 * (bottom - top)
    if wide <= 0.0:
        return []
    zs = (top - wide, bottom + wide)
    # (radii as _one_face_tool's: where the helices start, a pitch early)
    points = [(crest + grow * z - grow * pitch, z) for z in zs]
    sign = -1.0 if left_hand else 1.0
    pieces = max(1, int(math.ceil(turns / float(TURNS_PER_FACE))))
    bounds = [int(round(turns * k / float(pieces))) for k in range(pieces + 1)]
    out = []
    for k in range(pieces):
        first, second = _helices(points, pitch, grow, sign, bounds[k], bounds[k + 1])
        out.append((_ruled(first, second), bounds[k], bounds[k + 1]))
    return out


def _onto_bands(shape, bands):
    """`shape` with each face of a thread's crest (pieces of the turned cylinder, one per
    turn: its seam cuts it) put on the crest's own surface (_crest_bands), the same edges,
    so that _join makes one face of them. The pieces lie exactly on that surface: only the
    surface under them changes. `bands`: [{surface, origin, axis, crest, grow, z0, z1}] (z0
    to z1: the part of the thread's axis a surface covers, from origin). `shape` itself when
    nothing is to be done."""
    import Part

    pairs = []
    for face in shape.Faces:
        if face.Surface.__class__.__name__ not in ("Cylinder", "Cone") or len(face.Wires) != 1:
            continue
        for band in bands:
            axis = band["axis"]
            try:
                if abs(abs(App.Vector(face.Surface.Axis).normalize().dot(axis)) - 1.0) > 1e-9:
                    continue
            except Exception:
                continue
            heights = []
            for vertex in face.Vertexes:
                offset = vertex.Point - band["origin"]
                z = offset.dot(axis)
                radius = (offset - axis * z).Length
                if abs(radius - (band["crest"] + band["grow"] * z)) > 1e-5:
                    break
                heights.append(z)
            else:
                if not heights:
                    continue
                middle = sum(heights) / len(heights)
                if not band["z0"] - 1e-6 <= middle <= band["z1"] + 1e-6:
                    continue
                new = Part.Face(band["surface"], face.OuterWire)
                new.fix(1e-7, 1e-7, 1e-7)
                if new.isNull() or abs(new.Area - face.Area) > 1e-4 * face.Area + 1e-9:
                    break
                # the same side out as the piece it replaces
                point = face.Vertexes[0].Point
                if face.normalAt(*face.Surface.parameter(point)).dot(
                    new.normalAt(*new.Surface.parameter(point))
                ) < 0:
                    new.reverse()
                pairs.append((face, new))
                break
    if not pairs:
        return shape
    return shape.replaceShape(pairs)


def _join(shape):
    """The faces of the thread that lie on one surface joined into one face (their edges kept
    one turn long: see the note above TURNS_PER_FACE); the rest as removeSplitter leaves it."""
    return merge_faces.comes_back(shape, ["fission180.thread", "join_made"], lambda: join_made([shape]))


def join_made(shapes):
    import Part

    # (a copy: the merge changes the part it is given, and with it the cutter kept for the next thread)
    shape, keep = merge_faces.own_copy(shapes[0]), []
    for face in shape.Faces:
        if face.Surface.__class__.__name__ == "BSplineSurface":
            keep.extend(face.Vertexes)
    unify = Part.ShapeUpgrade.UnifySameDomain(shape, True, True, False)
    unify.keepShapes(keep)
    unify.build()
    return unify.shape()


def bop_check(shape):
    """shape.check(True), safe on a one-face thread: see bop_check.py."""
    from . import bop_check as checker

    return checker.bop_check(shape)


# True: the groove swept along FreeCAD's long helix, one face per turn (how threads were built
# before 0.1.0-beta.4.5.1). Kept for the tests that compare the two.
PER_TURN_FACES = False


def _per_turn_groove(corners, shift, pitch, height, start_major, designation, left_hand):
    """The groove swept along Part.makeLongHelix (one edge, so one face per side, per turn)."""
    import Part

    try:
        helix = Part.makeLongHelix(pitch, height, start_major, designation.taper, bool(left_hand))
    except Exception as exc:
        raise ThreadError(tr("This thread could not be built ({error}). Try another size.", error=str(exc)))
    profile = Part.makePolygon([App.Vector(r + shift, 0, z) for r, z in corners + [corners[0]]])
    sweep = _sweep(Part.Wire(helix), profile)
    if sweep.isNull() or not sweep.Solids:
        raise ThreadError(tr("This thread could not be built. Try another size or untick Modeled."))
    return sweep


def _wants_one_face(one_face):
    return (not PER_TURN_FACES) if one_face is None else bool(one_face)


def _one_face_tool(corners, pitch, length, grow, left_hand, reach):
    """The grooves of a thread screwed as a whole (_screw_groove), trimmed to the thread's
    length, in the build frame of parts(). Raises when they cannot be built."""
    import Part

    # Start a pitch early and end at least a pitch late, a whole number of turns: inside the
    # span every turn is complete.
    turns = int(math.ceil((length + 2.0 * pitch) / pitch - 1e-9))
    shift = -grow * pitch  # the profile sits where the helix starts, one pitch early
    solid = _screw_groove([(r + shift, z) for r, z in corners], pitch, turns, grow, left_hand)
    solid.translate(App.Vector(0, 0, -pitch))
    tool = solid.common(Part.makeCylinder(reach, length))
    if tool.isNull() or len(tool.Solids) != 1 or not tool.isValid():
        raise ThreadError("the trimmed grooves are not one valid solid")  # no-tr
    return tool.Solids[0]


def _round(r0, r1, z0, z1):
    """A solid of revolution around z from z0 to z1: a cylinder (r0 == r1) or a cone."""
    import Part

    if abs(r0 - r1) < 1e-9:
        return Part.makeCylinder(r0, z1 - z0, App.Vector(0, 0, z0))
    return Part.makeCone(r0, r1, z1 - z0, App.Vector(0, 0, z0))


def _taper_start(designation, internal):
    """(major radius, minor radius) of a taper pipe thread where it starts: an external
    thread at the pipe's end (its small end: ASME B1.20.1's E0, the pitch diameter there,
    is D - (0.05 D + 1.1) P), an internal one at the opening (its large end: the pitch
    diameter E1 one hand-tight engagement in from the pipe's end, hole_tables)."""
    d, p = designation.diameter, designation.pitch
    depth = core.thread_depth(p, designation.form)
    e0 = d - (0.05 * d / tables.INCH + 1.1) * p
    if not internal:
        return (e0 + depth) / 2.0, (e0 - depth) / 2.0
    from . import hole_tables

    row = hole_tables.taper_thread("npt", designation.size)
    if row is not None:
        return row.major / 2.0, row.minor / 2.0
    return (e0 + depth) / 2.0, (e0 - depth) / 2.0


def _profile(corners, pitch, internal, limit, face_offset):
    """thread_core.moved_profile() with a refusal in words."""
    try:
        return core.moved_profile(corners, pitch, internal, limit, face_offset)
    except ValueError:
        raise ThreadError(
            tr("The thread's faces cannot be moved this far: nothing would be left of the thread. "
            "Use a smaller distance.")
        )


class Layout:
    """Where a modeled thread's faces lie: its profile (`corners`, thread_core.groove(), and the
    radius of the `crest`) in a frame of its own (`place`: z = 0 at the thread's small end, its
    axis up), its `length`, `pitch`, hand (`left`) and `grow` (radius gained per length)."""

    __slots__ = (
        "corners", "crest", "major", "pitch", "internal", "length", "grow", "left", "place"
    )

    def side_at(self, point, tol=1e-3):
        """The side of the thread (thread_core.SIDES) that goes through `point`, or ""."""
        at = self.place.inverse().multVec(App.Vector(point))
        if not -tol <= at.z <= self.length + tol:
            return ""
        turn = (-1.0 if self.left else 1.0) * math.atan2(at.y, at.x) / (2.0 * math.pi)
        z = at.z - self.pitch * turn
        z -= self.pitch * round(z / self.pitch)  # from the middle of the groove at this angle
        radius = math.hypot(at.x, at.y) - self.grow * (at.z - z)
        crest = self.crest + self.grow * z
        return core.side_at(self.corners, self.pitch, self.internal, crest, radius, z, tol)


def layout(
    cylinder,
    designation,
    z0,
    z1,
    left_hand=False,
    thread_class="",
    from_end=False,
    face_offset=0.0,
):
    """The Layout of the thread _parts() makes of these."""
    if z1 - z0 <= TOL:
        raise ThreadError(tr("The thread length must be more than 0."))
    pitch = designation.pitch
    internal = cylinder.internal
    form = designation.form
    taper = math.radians(designation.taper)
    length = z1 - z0
    # Built in a frame of its own: z = 0 at the thread's small end, running up to its large
    # end at z = length (a parallel thread: its start). `grow`: radius gained per length.
    upward = True  # the build frame's z runs along the cylinder's own z
    z_small = z0
    if taper:
        grow = math.tan(taper)
        major, minor = _taper_start(designation, internal)
        if internal:  # the start (the opening) is its large end
            major, minor = major - grow * length, minor - grow * length
            if minor <= TOL:
                raise ThreadError(tr("This taper thread is too long for its size. Make it shorter."))
        limit = minor if internal else major
        # the thread runs from z0 up, or from z1 down (`from_end`); a hole's small end is
        # where the thread ends, a pipe's where it starts
        small_at_start = not internal
        upward = small_at_start != bool(from_end)
        z_small = z0 if upward else z1
    else:
        zone = tables.class_zone(designation, thread_class, internal)
        major, limit = core.class_radii(designation.diameter, internal, zone)
        grow = 0.0
    corners = core.groove(major, pitch, internal, form)
    if any(core.by_side(face_offset)):
        # the crest's cylinder moves with the thread's other faces: a shaft's in for a
        # negative offset, a hole's out
        corners, limit = _profile(corners, pitch, internal, limit, face_offset)
        if limit <= TOL:
            raise ThreadError(tr("Nothing is left of the thread at this offset. Use a smaller one."))
    # into place: the small end at z_small of the cylinder's frame, running up or down (a
    # half turn about an axis across the thread keeps its hand)
    if upward:
        local = App.Placement(App.Vector(0, 0, z_small), App.Rotation())
    else:
        local = App.Placement(App.Vector(0, 0, z_small), App.Rotation(App.Vector(1, 0, 0), 180.0))
    lay = Layout()
    lay.corners, lay.crest, lay.major, lay.pitch = corners, limit, major, pitch
    lay.internal, lay.length, lay.grow, lay.left = internal, length, grow, bool(left_hand)
    lay.place = _frame(cylinder).multiply(local)
    return lay


def _parts(
    cylinder,
    designation,
    z0,
    z1,
    left_hand=False,
    thread_class="",
    from_end=False,
    grooves=True,
    face_offset=0.0,
    one_face=None,
    report=None,
):
    """(add, cut): what a modeled thread adds to the part and what it removes from it
    (shape coordinates; `add` is None when nothing is added). The thread has its standard
    size whatever the cylinder was (Fusion: a threaded hole gets the thread's minor diameter,
    a shaft its major diameter): a hole wider than the minor diameter is filled in to it,
    a shaft narrower than the major diameter is built up to it. The tolerance class sets
    where the thread lies (thread_tables.class_zone: the profile moved out or in, the shaft
    turned / the hole bored to the middle of the class's diameters, like Fusion's modeled
    threads follow the class). A taper thread (NPT) starts at the end the thread starts
    from (`from_end`: the face's far end) and follows its cone of 1 in 16. `grooves` off:
    only the cylinder brought to the thread's diameter (`cut` is then None when nothing is
    turned or bored): the part under the thread (blank()). `face_offset`: every face of the
    thread moved that far, square to itself, as Offset Face moves faces (negative: into the
    material, the book's -0.25 mm for a printed thread that turns freely): the crest and
    the root by it along the radius, the flanks apart; or a distance for each side
    (thread_core.by_side). `one_face`: one face per side of the
    thread (None: unless PER_TURN_FACES; False: one face per turn, as threads saved before
    0.1.0-beta.4.5.1 were built). `report`: a list that gets True when the grooves were
    built with one face per side, False when one per turn."""
    import Part

    lay = layout(
        cylinder, designation, z0, z1, left_hand, thread_class, from_end, face_offset
    )
    pitch, internal, length, grow = lay.pitch, lay.internal, lay.length, lay.grow
    corners, limit = lay.corners, lay.crest
    major, taper, place = lay.major, bool(grow), lay.place
    end_limit = limit + grow * length
    tool = None
    bands = None  # the crest's surfaces of a one-face thread (_crest_bands)
    crest_at = limit
    if grooves:
        h = core.fundamental_height(pitch)
        reach = major + grow * length + h + cylinder.radius + 1.0
        if _wants_one_face(one_face):
            try:
                tool = _one_face_tool(corners, pitch, length, grow, left_hand, reach)
                crest = crest_at = limit
                if not taper and abs(cylinder.radius - limit) <= SIZE_TOL:
                    crest = crest_at = cylinder.radius  # at the thread's size: its own
                turns = int(math.ceil((length + 2.0 * pitch) / pitch - 1e-9))
                try:
                    bands = _crest_bands(corners, pitch, turns, grow, left_hand, internal, crest)
                except Exception:
                    bands = []
            except Exception as exc:  # the old way still gives the thread
                App.Console.PrintLog(
                    "[Fission 180] thread: one face per side not built (%s); one per turn\n" % exc
                )
                tool = None
        if tool is None:
            # Start one pitch early and end one late, so inside the span every turn is
            # complete.
            height = length + 2.0 * pitch
            start_major = major - grow * pitch
            shift = start_major - major  # the profile sits on the helix's start
            sweep = _per_turn_groove(
                corners, shift, pitch, height, start_major, designation, left_hand
            )
            sweep.translate(App.Vector(0, 0, -pitch))
            tool = sweep.common(Part.makeCylinder(reach, length))
            if report is not None:
                report.append(False)

    rings = []  # what turns the shaft / bores the hole: cut before the grooves (build())

    def also(more):
        rings.append(more)
        return tool

    add = None
    # A cylinder within SIZE_TOL of the thread's size is at that size already (a layer that
    # thin is not a solid the kernel can add or remove). A taper thread never adds material:
    # where its cone leaves the pipe or the hole the thread runs out, as a cut one does.
    if internal:
        if cylinder.radius < max(limit, end_limit) - SIZE_TOL:  # bore the hole up to the minor
            tool = also(_round(limit, end_limit, 0.0, length))
        if not taper and cylinder.radius > limit + SIZE_TOL:  # fill it in down to the minor
            add = Part.makeCylinder(cylinder.radius, length).cut(
                _round(limit, end_limit, 0.0, length)
            )
    else:
        if cylinder.radius > min(limit, end_limit) + SIZE_TOL:  # turn the shaft to the major
            outer = Part.makeCylinder(max(cylinder.radius, limit, end_limit) + 1.0, length)
            tool = also(outer.cut(_round(limit, end_limit, 0.0, length)))
        if not taper and cylinder.radius < limit - SIZE_TOL:  # build it up to the major
            add = _round(limit, end_limit, 0.0, length).cut(
                Part.makeCylinder(cylinder.radius, length)
            )
    if add is not None and (add.isNull() or not add.Solids or add.Volume < 1e-9):
        add = None
    if rings and bands is not None:
        # a one-face thread: a compound of the cutting solids, cut one after the other
        # (build(), fillet_robust._cut_grooves): fusing them first took half a second
        tool = Part.makeCompound(rings + [tool])
    else:
        # one face per turn (threads saved before): fused as they always were, so that they
        # come out exactly as before
        for ring in rings:
            tool = ring if tool is None else tool.fuse(ring)
    if tool is not None:
        tool.Placement = place.multiply(tool.Placement)
    if add is not None:
        add.Placement = place.multiply(add.Placement)
    if report is not None and grooves and bands is not None:
        # the crest's surfaces where the tool's are: moved as _one_face_tool moves the
        # groove, then into place
        placed = []
        origin = place.Base
        axis = place.Rotation.multVec(App.Vector(0, 0, 1))
        for surface, s0, s1 in bands:
            try:
                surface.translate(App.Vector(0, 0, -pitch))
                surface.transform(place.toMatrix())
                placed.append(
                    {
                        "surface": surface,
                        "origin": origin,
                        "axis": axis,
                        "crest": crest_at,
                        "grow": grow,
                        "z0": max(0.0, (s0 - 1) * pitch),
                        "z1": min(length, (s1 - 1) * pitch),
                    }
                )
            except Exception:
                pass
        report.append(placed)
    return add, tool


_PARTS = []  # [(key, (add, tool, reported))], newest first: parts() made with the same inputs
KEEP_PARTS = 16


def parts(
    cylinder,
    designation,
    z0,
    z1,
    left_hand=False,
    thread_class="",
    from_end=False,
    grooves=True,
    face_offset=0.0,
    one_face=None,
    report=None,
):
    """_parts(), kept for the same inputs: a thread's solids depend only on its cylinder and
    its settings, and the same ones are asked for again and again (the Thread step, then the
    chamfer after it built on the part under the thread: fillet_robust.thread_twin; every
    move of a step in the timeline). The solids handed out are not to be changed."""
    try:
        key = (
            tuple(round(x, 9) for x in cylinder.base),
            tuple(round(x, 12) for x in cylinder.axis),
            round(cylinder.radius, 9),
            bool(cylinder.internal),
            round(float(z0), 9),
            round(float(z1), 9),
            designation.standard,
            designation.label,
            thread_class,
            bool(left_hand),
            bool(from_end),
            bool(grooves),
            tuple(round(x, 9) for x in core.by_side(face_offset)),
            _wants_one_face(one_face),
        )
    except Exception:
        key = None
    for known, found in _PARTS:
        if key is not None and known == key:
            add, tool, reported = found
            if report is not None:
                report.extend(reported)
            return add, tool
    reported = []
    add, tool = _parts(
        cylinder,
        designation,
        z0,
        z1,
        left_hand,
        thread_class,
        from_end,
        grooves,
        face_offset,
        one_face,
        reported,
    )
    if report is not None:
        report.extend(reported)
    if key is not None:
        _PARTS.insert(0, (key, (add, tool, reported)))
        del _PARTS[KEEP_PARTS:]
    return add, tool


def cutter(cylinder, designation, z0, z1, left_hand=False, thread_class="", from_end=False):
    """The solid a modeled thread removes from the part (shape coordinates): parts()[1]."""
    return parts(cylinder, designation, z0, z1, left_hand, thread_class, from_end)[1]


def build(
    base_shape,
    cylinders,
    designation,
    z_spans,
    left_hand=False,
    refine=True,
    thread_class="",
    from_end=False,
    grooves=True,
    face_offset=0.0,
    one_face=None,
):
    """base_shape with modeled threads cut (one cylinder and span per face); `thread_class`
    is the class asked for (the right one for a hole or a shaft is used, see
    thread_class()). `grooves` off: the cylinders at the thread's diameter only. `one_face`:
    see parts()."""
    adds, tools, kinds = [], [], []
    for c, (z0, z1) in zip(cylinders, z_spans):
        wanted = thread_class_for(designation.standard, thread_class, c.internal)
        add, tool = parts(
            c,
            designation,
            z0,
            z1,
            left_hand,
            wanted,
            from_end,
            grooves,
            face_offset,
            one_face,
            kinds,
        )
        if add is not None:
            adds.append(add)
        if tool is not None:
            tools.append(tool)
    result = base_shape
    for add in adds:
        result = result.fuse(add)
    for tool in tools:
        for piece in tool.Solids if tool.ShapeType == "Compound" else [tool]:
            result = result.cut(piece)
    if refine:
        try:
            if kinds and all(k is not False for k in kinds):
                bands = [b for k in kinds for b in k]
                joined = _join(result)
                if bands:
                    try:
                        swapped = _join(_onto_bands(result, bands))
                        if (
                            swapped.isValid()
                            and len(swapped.Solids) == len(joined.Solids)
                            and abs(swapped.Volume - joined.Volume) <= 1e-6 * joined.Volume
                        ):
                            joined = swapped
                    except Exception as exc:
                        App.Console.PrintLog(
                            "[Fission 180] thread: crest kept one face per turn (%s)\n" % exc
                        )
                result = joined
            else:
                result = merge_faces.refined(result)
        except Exception:
            pass
    solids = result.Solids
    if not solids:
        raise ThreadError(tr("Nothing is left of the part here."))
    if len(solids) > 1:
        raise ThreadError(tr("This thread cuts the part into pieces. Make it shorter or smaller."))
    return solids[0]


# -- the feature --------------------------------------------------------------------------------
class ThreadFeature:
    """Saved documents store "fission180.thread.ThreadFeature": keep the name and properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)
        obj.OneFacePerSide = True  # a new thread: one face per flank, root and crest


    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, group="Thread"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc)
                return True
            return False

        add("App::PropertyLinkSub", "Faces", "The cylindrical faces that are threaded")  # no-tr
        add("App::PropertyString", "Standard", "iso (ISO Metric profile) or ansi (Unified)")  # no-tr
        add("App::PropertyString", "Designation", "The thread, e.g. M6x1 or 1/4-20 UNC")  # no-tr
        add("App::PropertyString", "ThreadClass", "Tolerance class, e.g. 6g / 6H, 2A / 2B")  # no-tr
        if add("App::PropertyBool", "LeftHanded", "Left-hand thread"):  # no-tr
            obj.LeftHanded = False
        if add("App::PropertyBool", "Modeled", "Cut the real thread (off: cosmetic only)"):  # no-tr
            obj.Modeled = False
        if add("App::PropertyBool", "FullLength", "Thread the whole face"):  # no-tr
            obj.FullLength = True
        add("App::PropertyDistance", "Length", "Thread length when not full length")  # no-tr
        add("App::PropertyDistance", "Offset", "Distance from the face's end to the thread")  # no-tr
        add("App::PropertyDistance", "Pitch", "Custom thread: how far one turn climbs")  # no-tr
        add("App::PropertyDistance", "GrooveDepth", "Custom thread: depth of the groove (0: metric)")  # no-tr
        add("App::PropertyAngle", "GrooveAngle", "Custom thread: angle between the flanks (0: 60)")  # no-tr
        add("App::PropertyDistance", "GrooveRoot", "Custom thread: width of the groove's root (0: metric)")  # no-tr
        add(
            "App::PropertyDistance",
            "FaceOffset",
            "How far every face of the modeled thread is moved, square to itself (Offset Face "  # no-tr
            "or Press Pull on the thread; negative: into the material, a looser thread)",
        )
        # which faces that is ("": all of them, else e.g. "lower,upper": the flanks), and how
        # far each was moved before by pulls of other faces (JSON {side: mm}): thread_pull.py
        for name in ("OffsetSides", "SideOffsets"):
            if name not in obj.PropertiesList:
                obj.addProperty("App::PropertyString", name, "Thread", "", 4)  # hidden
        if add("App::PropertyBool", "FromEnd", "Measure from the face's other end"):  # no-tr
            obj.FromEnd = False
        if add("App::PropertyBool", "Refine", "Merge faces that end up coplanar, like Fusion"):  # no-tr
            obj.Refine = True
        # Off for threads saved before 0.1.0-beta.4.5.1: they keep their faces (one per turn),
        # so that the steps after them still find the faces they were made on.
        if add(
            "App::PropertyBool",
            "OneFacePerSide",
            "A modeled thread with one face per flank, root and crest (off: one per turn, as "  # no-tr
            "threads saved before 0.1.0-beta.4.5.1)",
        ):
            obj.OneFacePerSide = False
        # What execute() found (read by the dialog and the cosmetic drawing; not user input).
        add("App::PropertyString", "Computed", "Where the threads are (JSON)", "Thread (result)")  # no-tr
        obj.setEditorMode("Computed", 1)
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)  # hidden
            obj.Fission180Type = KIND

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            raise ThreadError(tr("A thread needs a solid before it in the timeline."))
        link = obj.Faces
        before = computed(obj).get("threads", [])
        # The faces are faces of the step right before the thread. The link can point
        # elsewhere, or nowhere: the step it was picked on was deleted (FreeCAD empties the
        # link: the book's chamfer deleted under its thread) or the thread was moved in the
        # timeline. The same cylinders are then found again on the step before it.
        source = link[0] if link else None
        names = list(link[1]) if link and link[1] else []
        moved = source is not base
        if not names and not before:
            raise ThreadError(tr("Pick a cylindrical face to thread."))
        shape = base.Shape
        cylinders, found_names = [], []
        for i in range(max(len(names), len(before)) if moved else len(names)):
            name = names[i] if i < len(names) else None
            record = before[i] if i < len(before) else None
            found = None
            if moved and record is not None:
                found = refind(shape, record)  # by where it is: the name is another step's
            if found is None and name is not None and not (moved and record is not None):
                try:
                    found = (cylinder_of(shape, name), name)
                except ThreadError:
                    # An earlier step changed the part and FreeCAD lost the face's name:
                    # find the same cylinder again by where it is (Fusion keeps the thread
                    # on it).
                    found = refind(shape, record)
            if found is None:
                raise ThreadError(
                    tr("The face of this thread is gone (an earlier step changed the part). "
                    "Edit the thread and pick the face again.")
                )
            cylinders.append(found[0])
            found_names.append(found[1])
        if not cylinders:
            raise ThreadError(tr("Pick a cylindrical face to thread."))
        if moved or found_names != names:
            # Point the link at the face found, so FreeCAD stops reporting the lost name on
            # every recompute (changes made inside execute() are not a new change).
            obj.Faces = (base, found_names)
        options = read(obj)
        designation = resolve(options, cylinders[0])
        spans = [
            core.span(
                c.z0,
                c.z1,
                obj.FullLength,
                obj.Length.Value,
                obj.Offset.Value,
                obj.FromEnd,
            )
            for c in cylinders
        ]
        for z0, z1 in spans:
            if z1 - z0 <= TOL:
                raise ThreadError(
                    tr("The thread is 0 long here: make it longer or the offset smaller.")
                )
        spans_found = []
        for c, (z0, z1) in zip(cylinders, spans):
            if not c.full:
                raise ThreadError(tr("Pick a full cylinder (not part of one) to thread."))
            spans_found.append(
                {
                    "base": list(c.base),
                    "axis": list(c.axis),
                    "radius": c.radius,
                    "z0": z0,
                    "z1": z1,
                    "internal": c.internal,
                    # the whole face (the thread is found again by it when it is not full
                    # length: the face may be longer than the thread)
                    "f0": c.z0,
                    "f1": c.z1,
                }
            )
        record = {
            "threads": spans_found,
            "designation": designation.label,
            "pitch": designation.pitch,
            "major": designation.diameter,
            "left": bool(obj.LeftHanded),
        }
        if obj.Modeled:
            obj.Shape = build(
                base.Shape,
                cylinders,
                designation,
                spans,
                obj.LeftHanded,
                refine=obj.Refine,
                thread_class=obj.ThreadClass,
                from_end=obj.FromEnd,
                face_offset=offsets(obj),
                one_face=one_face_of(obj),
            )
        else:
            obj.Shape = in_place(base.Shape)
        text = json.dumps(record, sort_keys=True)
        if obj.Computed != text:
            obj.Computed = text
        from .plastic_snap import _note

        _note(obj, through_words(base.Shape, layouts(obj)))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


LEFT = 0.25  # of a thread's depth has to be left of the wall behind its root


def through_words(shape, lays):
    """What to say when a thread takes (nearly) all of the wall it is cut into, "" when it does not. (A
    bottle's neck of 2 mm got an M30x3.5, whose groove is 1.9 mm deep: it looked right, with 0.1 mm of wall
    winding round it, 2026-12-23.)"""
    for lay in lays:
        try:
            radii = [corner[0] for corner in lay.corners]
            root = max(radii) if lay.internal else min(radii)
            depth = abs(root - lay.crest)
            out = 1.0 if lay.internal else -1.0
            thin = []
            for k in range(9):
                angle, z = 2.0 * math.pi * k / 9.0 + 0.1, lay.length * (0.3 + 0.05 * k)

                def inside(deep, angle=angle, z=z):
                    r = lay.crest + out * deep + lay.grow * z
                    at = App.Vector(r * math.cos(angle), r * math.sin(angle), z)
                    return shape.isInside(lay.place.multVec(at), 1e-6, False)

                if inside(0.02 * depth) and not inside((1.0 + LEFT) * depth):
                    thin.append(inside)
            if len(thin) < 5:  # (a hole or a slot across the thread is meant)
                continue
            solid, gone = 0.02 * depth, (1.0 + LEFT) * depth
            for _step in range(20):
                middle = (solid + gone) / 2.0
                solid, gone = (middle, gone) if thin[0](middle) else (solid, middle)
            if solid <= depth:
                return tr(
                    "The thread is {depth} mm deep and the wall it is cut into {wall} mm thick: it comes out on the "
                    "other side. Choose a finer thread, or make the wall thicker.",
                    depth="%.2f" % depth,
                    wall="%.2f" % solid,
                )
            return tr(
                "The thread is {depth} mm deep and the wall it is cut into {wall} mm thick: only {left} mm of it is "
                "left. Choose a finer thread, or make the wall thicker.",
                depth="%.2f" % depth,
                wall="%.2f" % solid,
                left="%.2g" % (solid - depth),
            )
        except Exception:
            continue
    return ""


def in_place(shape):
    """A copy of `shape` with its placement taken into its geometry (the placement itself
    left at none): the shape a modeled thread's boolean gives too. A cosmetic thread copied
    its step before as it was: a step whose own placement is not none (an extrude of a
    sketch on a face or a side plane) came out turned by it, the whole body with it (the
    book's Tesla Turbine: the housing turned a quarter turn at the inlet's pipe thread)."""
    out = shape.copy()
    plc = out.Placement
    if not plc.isIdentity():
        out.Placement = App.Placement()
        out.transformShape(plc.toMatrix(), True)  # (a copy of the geometry, moved: no location)
    return out


def one_face_of(obj):
    """True when the Thread step `obj` is built with one face per side (OneFacePerSide)."""
    try:
        return bool(obj.OneFacePerSide)
    except Exception:
        return False


def is_thread(obj):
    return getattr(obj, "Fission180Type", "") == KIND


def layouts(obj):
    """[Layout] of a computed, modeled Thread step: one for each threaded face, in the step's
    own coordinates."""
    record = computed(obj)
    designation = tables.find(obj.Standard or "iso", record.get("designation", ""))
    found = []
    for one in record.get("threads", []) if designation is not None and obj.Modeled else []:
        cylinder = Cylinder.of_record(one)
        wanted = thread_class_for(designation.standard, obj.ThreadClass, cylinder.internal)
        found.append(
            layout(
                cylinder,
                designation,
                one["z0"],
                one["z1"],
                bool(record.get("left")),
                wanted,
                obj.FromEnd,
                offsets(obj),
            )
        )
    return found


def _recorded(obj, shape):
    """(designation, cylinders, spans) of a computed Thread step, its cylinders found again
    on `shape` (the part before the thread) by where they are."""
    record = computed(obj)
    designation = tables.find(obj.Standard or "iso", record.get("designation", ""))
    if designation is None or not record.get("threads"):
        raise ThreadError(tr("This thread has not been computed yet."))
    cylinders, spans = [], []
    for one in record["threads"]:
        found = refind(shape, one)
        if found is None:
            raise ThreadError(tr("The face of this thread is gone."))
        cylinders.append(found[0])
        spans.append((one["z0"], one["z1"]))
    return designation, cylinders, spans


def blank(obj, base_shape=None):
    """The part under a modeled Thread step: its base (or `base_shape`, the same part) with
    the threaded cylinders at the thread's diameter, but without the grooves. A fillet or
    chamfer after the thread is built on it and the grooves are cut again
    (fillet_robust.py): the kernel cannot blend an edge the grooves cut through."""
    shape = base_shape if base_shape is not None else obj.BaseFeature.Shape
    designation, cylinders, spans = _recorded(obj, shape)
    return build(
        shape,
        cylinders,
        designation,
        spans,
        obj.LeftHanded,
        refine=True,
        thread_class=obj.ThreadClass,
        from_end=obj.FromEnd,
        grooves=False,
        face_offset=offsets(obj),
    )


def crest_bands(obj):
    """The surfaces the crest of a modeled Thread step lies on (_onto_bands' `bands`), [] for a
    thread with one face per turn."""
    if not one_face_of(obj):
        return []
    designation, cylinders, spans = _recorded(obj, obj.BaseFeature.Shape)
    kinds = []
    for c, (z0, z1) in zip(cylinders, spans):
        wanted = thread_class_for(designation.standard, obj.ThreadClass, c.internal)
        parts(
            c,
            designation,
            z0,
            z1,
            obj.LeftHanded,
            wanted,
            obj.FromEnd,
            True,
            offsets(obj),
            one_face=True,
            report=kinds,
        )
    return [band for kind in kinds if kind for band in kind]


def tidied(shape, bands):
    """`shape`, a part whose grooves were cut again (fillet_robust), with the crest of each
    modeled thread (`bands`: crest_bands) as the Thread step has it: one face on a surface of its own. Left
    as pieces of a cylinder, the next Refine merged them into one cylinder face that went
    round six times: a cylinder is round only once, so that face lay over itself, and later
    steps went wrong without a word (an M20 bolt chamfered after its thread: a slot across it
    took nothing away, 2026-12-22)."""
    if not bands:
        return shape
    done = _join(_onto_bands(shape, bands))
    if (
        done.isNull()
        or not done.isValid()
        or len(done.Solids) != len(shape.Solids)
        or abs(done.Volume - shape.Volume) > 1e-6 * abs(shape.Volume)
    ):
        return shape
    return done.Solids[0] if shape.ShapeType == "Solid" and done.ShapeType != "Solid" else done


def grooves(obj, base_shape=None):
    """What a modeled Thread step cuts out of the part under it (blank()): its own cutting
    solids, one for each threaded face, as build() makes them. (The difference "blank minus
    threaded part" is the same solid in theory; the kernel gives back the whole blank, or
    nothing, when the two share every face but the grooves: the Pizza Cutter's 1/4-20 on a
    quarter-inch shank.)"""
    shape = base_shape if base_shape is not None else obj.BaseFeature.Shape
    designation, cylinders, spans = _recorded(obj, shape)
    tools = []
    for c, (z0, z1) in zip(cylinders, spans):
        wanted = thread_class_for(designation.standard, obj.ThreadClass, c.internal)
        # the Thread step's own tool: parts() keeps it, so a drag of the thread before its
        # chamfer builds it once (a compound, cut piece by piece: fillet_robust._cut_grooves)
        _add, tool = parts(
            c,
            designation,
            z0,
            z1,
            obj.LeftHanded,
            wanted,
            obj.FromEnd,
            True,
            offsets(obj),
            one_face=one_face_of(obj),
        )
        if tool is not None and one_face_of(obj):
            # a copy, each face on its own surface: what the grooves are cut into keeps one
            # face per turn as it always did. On the shared surfaces, a Refine after the blend
            # (removeSplitter) joined their edges too (volumes 6e-4 off, 13 % on an M3 40 mm
            # long), and a joined face made OpenCASCADE's check run for minutes (bop_check).
            tool = tool.copy()
        if tool is not None:
            tools.append(tool)
    return tools


def cut_diameters(obj):
    """[(inside?, major, minor)] of the threads a modeled Thread step cut, as they are (its
    class, its faces moved): the major one is a hole's grooves' bottom or a shaft's crests. A
    taper thread is left out (it has other ones at every height)."""
    found = []
    for lay in layouts(obj):
        if lay.grow:
            continue
        radii = [radius for radius, _z in lay.corners]
        root = max(radii) if lay.internal else min(radii)
        small, large = sorted((2.0 * lay.crest, 2.0 * root))
        found.append((lay.internal, large, small))
    return found


def slack(obj):
    """How far (mm) a modeled Thread step moved the surface of its cylinders (a shaft turned
    to the thread's major diameter, a hole brought to its minor diameter): an edge of the
    part before the thread is found again on the threaded part within this distance."""
    record = computed(obj)
    designation = tables.find(obj.Standard or "iso", record.get("designation", ""))
    if designation is None:
        return 0.0
    most = 0.0
    for one in record.get("threads", []):
        internal = bool(one.get("internal"))
        if designation.taper:
            most = max(most, 2.0 * designation.pitch)
            continue
        wanted = thread_class_for(designation.standard, obj.ThreadClass, internal)
        zone = tables.class_zone(designation, wanted, internal)
        _major, limit = core.class_radii(designation.diameter, internal, zone)
        most = max(most, abs(float(one["radius"]) - limit) + abs(offsets(obj)[0]))
    return most


def face_offset(obj):
    """How far the faces of this modeled thread are moved (Offset Face / Press Pull on the
    thread), mm; 0 for a thread saved before there was such a thing."""
    try:
        return float(obj.FaceOffset.Value)
    except Exception:
        return 0.0


def offset_sides(obj):
    """The sides of the thread that face_offset() moves (thread_core.SIDES)."""
    wanted = str(getattr(obj, "OffsetSides", "") or "").split(",")
    return tuple(side for side in core.SIDES if side in wanted) or core.SIDES


def offsets(obj):
    """(crest, root, lower, upper): how far each side of this modeled thread is moved."""
    try:
        before = json.loads(getattr(obj, "SideOffsets", "") or "{}")
    except Exception:
        before = {}
    now, sides = face_offset(obj), offset_sides(obj)
    return tuple(
        float(before.get(side, 0.0)) + (now if side in sides else 0.0) for side in core.SIDES
    )


def own_face(obj, face, tol=1e-6):
    """True when `face` (a face of the solid of the modeled Thread step `obj`, or of a later
    step that left it alone) is one of the thread's own: a flank or a root of its grooves, or
    the crest between them (the threaded cylinder at the thread's diameter). False for every
    other face of the part."""
    try:
        if not is_thread(obj) or not obj.Modeled:
            return False
        if face.Surface.__class__.__name__ == "Plane":
            return False  # an end face (also where a groove runs out of it)
        record = computed(obj)
        # a point of the face: the middle of its parameters (a turn of a flank goes all the
        # way round, so its centre of mass lies on the axis)
        u0, u1, v0, v1 = face.ParameterRange
        point = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        pitch = float(record.get("pitch", 0.0))
        for one in record.get("threads", []):
            base = App.Vector(*one["base"])
            axis = App.Vector(*one["axis"])
            along = (point - base).dot(axis)
            if along < one["z0"] - tol or along > one["z1"] + tol:
                continue
            radial = ((point - base) - axis * along).Length
            if abs(radial - float(one["radius"])) <= pitch + slack(obj) + tol:
                return True
    except Exception:
        return False
    return False


def computed(obj):
    """What the last recompute found: {"threads": [...], "designation", "pitch", ...}."""
    try:
        return json.loads(obj.Computed) if obj.Computed else {}
    except Exception:
        return {}


def owner_body(obj):
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return None
    return parent if parent is not None and parent.TypeId == "PartDesign::Body" else None


def apply(obj, faces, options):
    """Write the dialog's options (and the picked faces: (feature, ["FaceN", ...]))."""
    o = options_with_defaults(options)
    if faces is not None:
        source, names = faces
        if list(obj.Faces[1] if obj.Faces else []) != list(names) or (
            obj.Faces and obj.Faces[0] is not source
        ):
            obj.Faces = (source, list(names))
    for prop, value in (
        ("Standard", o["standard"]),
        ("Designation", o["designation"] or ""),
        ("ThreadClass", o["thread_class"] or ""),
        ("LeftHanded", o["direction"] == "left"),
        ("Modeled", bool(o["modeled"])),
        ("FullLength", bool(o["full_length"])),
        ("FromEnd", bool(o.get("from_end", False))),
    ):
        if getattr(obj, prop) != value:
            setattr(obj, prop, value)
    ThreadFeature.ensure_properties(obj)
    numbers = [("Length", o["length"]), ("Offset", o["offset"])]
    if o["standard"] == tables.CUSTOM:
        numbers += [(prop, o[key]) for key, prop in CUSTOM_PROPS.items()]
    for prop, value in numbers:
        if abs(getattr(obj, prop).Value - float(value)) > 1e-12:
            setattr(obj, prop, float(value))
    if o.get("clearance") is not None:
        _set_clearance(obj, float(o["clearance"]))
    _apply_formulas(obj, o)
    if obj.Modeled and faces is not None:
        from . import drawing_light

        drawing_light.prepare(owner_body(obj), axes_in_design(obj))
    if not o["full_length"] and float(o["length"]) <= 0:
        raise ThreadError(tr("The thread length must be more than 0."))
    if float(o["offset"]) < 0:
        raise ThreadError(tr("The offset cannot be negative."))


def axes_in_design(obj):
    """The directions of the axes of the faces this thread is on."""
    found = []
    try:
        source, names = obj.Faces
        turn = stood.place_of(owner_body(obj)).Rotation
        for name in names:
            found.append(turn.multVec(source.Shape.getElement(name.lstrip("?")).Surface.Axis))
    except Exception:
        pass
    return found


def clearance(obj):
    """The room a modeled thread was given (all its faces moved away from the other part by this
    much), mm; None when its sides are moved by different amounts, or towards the other part."""
    moved = offsets(obj)
    if not obj.Modeled or max(moved) - min(moved) > 1e-9 or moved[0] > 0:
        return None
    return -moved[0] + 0.0


def _set_clearance(obj, value):
    if value < 0:
        raise ThreadError(tr("The clearance cannot be negative: it is room between the two parts."))
    if clearance(obj) == value and obj.Modeled:
        return  # (a formula it follows stays)
    if not obj.Modeled and value == 0:
        return
    from . import thread_pull

    thread_pull.aim(obj, core.SIDES)
    if any(path == "FaceOffset" for path, _text in obj.ExpressionEngine):
        obj.setExpression("FaceOffset", None)
    obj.SideOffsets = ""
    obj.FaceOffset = -value


# Value fields that take a parameter or a formula, and the property each one drives.
FORMULAS = dict({"length": "Length", "offset": "Offset"}, **CUSTOM_PROPS)


def _apply_formulas(obj, options):
    """Formulas typed in Thread Length / Offset become expressions on the feature (it then
    follows the parameter); a full-length thread uses neither."""
    from . import parameters, parameters_core

    typed = options.get("expressions") or {}
    names = parameters.user_names(obj.Document)
    engine = dict(obj.ExpressionEngine)
    for key, prop in FORMULAS.items():
        used = options["standard"] == tables.CUSTOM if key in CUSTOM_PROPS else not options["full_length"]
        text = typed.get(key) if used else ""
        if text:
            expr = parameters_core.to_freecad(text, names)
            if engine.get(prop) != expr:
                obj.setExpression(prop, expr)
        elif prop in engine:
            obj.setExpression(prop, None)


def formulas_of(obj):
    from . import parameters_core

    try:
        engine = dict(obj.ExpressionEngine)
    except Exception:
        return {}
    return {
        key: parameters_core.from_freecad(engine[prop])
        for key, prop in FORMULAS.items()
        if engine.get(prop)
    }


def read(obj):
    """The dialog's options of an existing thread."""
    own = {key: getattr(obj, prop).Value for key, prop in CUSTOM_PROPS.items() if hasattr(obj, prop)}
    return {
        **own,
        "standard": obj.Standard or "iso",
        "size": "",
        "designation": obj.Designation,
        "thread_class": obj.ThreadClass,
        "direction": "left" if obj.LeftHanded else "right",
        "modeled": bool(obj.Modeled),
        "full_length": bool(obj.FullLength),
        "length": obj.Length.Value,
        "offset": obj.Offset.Value,
        "from_end": bool(obj.FromEnd),
        "clearance": clearance(obj),
        "expressions": formulas_of(obj),
    }


def make(body, base, face_names, options=None, name="Thread"):
    """A Thread after `base` (normally body.Tip) on faces `face_names` of `base`. The
    designation is filled in from the face when the options leave it open."""
    if base is None or base.Shape.isNull() or not base.Shape.Solids:
        raise ThreadError(tr("A thread needs a solid. Extrude a sketch first."))
    o = options_with_defaults(options)
    cylinders = [cylinder_of(base.Shape, n) for n in face_names]
    check_faces(cylinders)
    if not o["designation"] or o["standard"] == tables.CUSTOM:
        d = resolve(o, cylinders[0])
        o["designation"] = d.label if o["standard"] != tables.CUSTOM else ""
        o["size"] = d.size
    if not o["thread_class"]:
        o["thread_class"] = tables.default_class(o["standard"], cylinders[0].internal)
    obj = body.newObject(TYPE, name)
    ThreadFeature(obj)
    obj.BaseFeature = base
    apply(obj, (base, list(face_names)), o)
    body.Tip = obj
    attach_view(obj)
    return obj


def attach_view(obj):
    try:
        if App.GuiUp and obj.ViewObject is not None:
            from .thread_ui import ViewProviderThread

            if not isinstance(getattr(obj.ViewObject, "Proxy", None), ViewProviderThread):
                ViewProviderThread(obj.ViewObject)
    except Exception:
        pass


def check_faces(cylinders):
    """All faces of one thread take the same size (Fusion threads them alike)."""
    if not cylinders:
        raise ThreadError(tr("Pick a cylindrical face to thread."))
    first = cylinders[0]
    for c in cylinders[1:]:
        if abs(c.radius - first.radius) > 1e-6 or c.internal != first.internal:
            raise ThreadError(
                tr("All faces of one thread need the same diameter and side (all shafts or all "
                "holes). Make a second thread for the others.")
            )
    for c in cylinders:
        if not c.full:
            raise ThreadError(tr("Pick a full cylinder (not part of one) to thread."))


def remove(obj):
    body = owner_body(obj)
    base = obj.BaseFeature
    was_tip = body is not None and body.Tip is obj
    doc = obj.Document
    try:
        if body is not None:
            body.removeObject(obj)
    except Exception:
        pass
    try:
        doc.removeObject(obj.Name)
    except Exception:
        pass
    if was_tip and base is not None:
        try:
            body.Tip = base
        except Exception:
            pass
    if was_tip:
        show_tip(body)


def show_tip(body):
    """A feature removed by code left the step before it hidden (FreeCAD hides it when a
    feature is added): show the body's Tip again, or the part vanishes from the view."""
    if body is None or not App.GuiUp:
        return
    try:
        tip = body.Tip
        if tip is not None and tip.ViewObject is not None:
            tip.ViewObject.Visibility = True
    except Exception:
        pass
