# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Shell, without GUI code: the Shell dialog (shell_ui.py) and the golden-model
builder both use this module, so a model built by the test suite is built exactly like
one made with the mouse.

What the user picks (Fusion's "Faces/Body" box) on the body's last solid:
  faces    those faces are taken away and the rest of the part becomes a wall
  nothing  (the body itself) the part becomes hollow: a closed wall with a void inside

Options, like Fusion's dialog:
  {"inside": mm, "outside": mm, "direction": "inside" | "outside" | "both",
   "shell_type": "sharp" | "rounded", "tangent": bool}
"inside" is the wall inside the part's surface (used by Inside and Both), "outside" the
wall outside it (Outside and Both). Sharp gives sharp corners where walls meet outside
the part, Rounded rounds them (FreeCAD's Join "Arc"). Tangent Chain is a picking aid:
faces that continue a picked face smoothly are picked with it.

The feature that is made:
  faces taken away, Inside or Outside  -> PartDesign::Thickness (FreeCAD's own shell)
  a hollow body, or Both               -> ShellFeature, a PartDesign::FeaturePython:
                                          FreeCAD's Thickness cannot hollow a closed body
                                          or make a wall on both sides of the surface.
update() swaps one for the other when the options change; the step keeps its place and
name in the timeline and later steps are moved over to the new one.

Too-thick walls: OpenCASCADE either refuses ("BRep_API: command not done") or quietly
returns a wrong part (a solid box, a broken solid sticking out of the part, or a wall turned
inside out: thin_spot()). build() checks every result and raises ShellError with a
plain-language reason, so the dialog can say why and keep the last good preview.

A wall exactly as thick as rounds that meet at a sharp edge (a box's rounded top edges) is
refused before OpenCASCADE is asked (collapse()): it never returned there, and crashed FreeCAD
a millionth of a mm off. Everything that builds a shell goes through build(): the dialog's
preview, OK and limit search, the AI's shell steps and limit search, a shell step's
recompute. FreeCAD's own Thickness feature recomputes in C++ without it (see
docs/fission180/dev/lessons.md).
"""
import itertools
import json
import math
import time

import numpy as np

from . import kernel_offset
from . import edge_faces, edge_kind
from . import flat_faces
from . import face_facts, inside_solid, merge_faces, near_faces, shape_checks
from .i18n import known_text, tjoin, tr

NATIVE = "PartDesign::Thickness"
FP_TYPE = "PartDesign::FeaturePython"
KIND = "Shell"
META = "Fission180Shell"  # hidden JSON on the feature: what FreeCAD's Thickness cannot hold
TOL = 1e-7


def no_longer(face):
    return tr("The face {face} no longer exists (an earlier step changed the part). Pick the faces again.", face=face)


NO_LONGER = no_longer("%s")  # (for modify_bodies.py, which puts the name in itself)
# Wall tags (see _tagged): far from FreeCAD's object ids, and small enough for a C "long"
# on Windows (32 bits there: 1 << 40 failed every Shell Both with "Python int too large
# to convert to C long" in the Windows build, 2026-10-12).
TAG_BASE = 1 << 30
TAG_MAX = (1 << 31) - 1
RIM_SPOTS = (0.5, 0.375, 0.625, 0.25, 0.75, 0.125, 0.875, 0.0)  # where an arrow may sit
# thin_spot(): a point this near the part's surface (mm, plus twice its own tolerance) is on
# it; one nearer than the wall's thickness by more than that is in a wall thinner than asked
ON_SURFACE = 1e-4
CURVE_SPOTS = (1 / 6.0, 2 / 6.0, 3 / 6.0, 4 / 6.0, 5 / 6.0)  # along a curved edge (a line: 1/2)
MANY_EDGES = 150  # edges from which on three places along a curved one do (a finished form's inside has hundreds)
SMOOTH = math.radians(1.0)
# collapse(): a wall this near (mm) the radius of a round is refused before OpenCASCADE is
# asked. Measured 2026-12-16 (a box with 3 mm rounds on its top edges, 3 mm inside): exactly
# the radius never returned, 0.0000003 to 0.000001 mm off it crashed FreeCAD, 0.000002 mm
# and more was answered at once. The margin is a hundred times that; values typed or dragged
# (0.01 mm) meet it only at the radius itself.
COLLAPSE_TOL = 1e-4
DIRECTIONS = ("inside", "outside", "both")
SHELL_TYPES = ("sharp", "rounded")


class ShellError(ValueError):
    """The shell cannot be made; the message says why and what to try."""


class Unshelled(ShellError):
    """OpenCASCADE gave a wall back as the part itself, unshelled, with no error (its sharp
    join does this on a half pipe; a too-thick inside wall does it with either join)."""


class KernelGaveUp(ShellError):
    """OpenCASCADE's thick solid raised an error for this wall (no result at all)."""


class FormFolds(ShellError):
    """A finished form that has no such wall (form_shell): its own words, nothing else is tried."""


class LeftLoose(ShellError):
    """The walls can be made, and are not one part any more: its own words, nothing else helps."""


def falls_apart(wall, pieces):
    return tr("With a {thickness} mm wall the shell falls into {count} pieces: a wall inside it (round a hole, or of a post) "
              "would hang on nothing. Try a thicker wall, or leave the face on that holds it.",
              thickness="%g" % wall, count=int(pieces))


SHARP_UNSHELLED = (
    tr("Sharp corners cannot be built here: FreeCAD's geometry kernel gives the part back "
    "unshelled. Choose Shell Type Rounded.")
)


def default_options():
    return {
        "inside": 1.0,
        "outside": 1.0,
        "direction": "inside",
        "shell_type": "sharp",
        "tangent": True,
    }


def with_defaults(options):
    opts = default_options()
    opts.update({k: v for k, v in (options or {}).items() if v is not None})
    if opts["direction"] not in DIRECTIONS:
        raise ShellError(tr("Direction must be Inside, Outside or Both."))
    if opts["shell_type"] not in SHELL_TYPES:
        raise ShellError(tr("Shell Type must be Sharp or Rounded."))
    return opts


def is_own(obj):
    return (
        obj is not None
        and getattr(obj, "TypeId", "") == FP_TYPE
        and getattr(obj, "Fission180Type", "") == KIND
    )


def is_shell(obj):
    return obj is not None and (getattr(obj, "TypeId", "") == NATIVE or is_own(obj))


def needs_own_feature(names, options, shape=None):
    """True when FreeCAD's Thickness cannot make this shell (hollow body, or Both, or, given
    the part's `shape`, walls its kernel call gives up on where Fission 180 builds them
    another way: _rim)."""
    if not names or options.get("direction") == "both":
        return True
    return shape is not None and _native_breaks(shape, names, options)


_BREAKS = {}  # (shape, faces, options) -> _native_breaks' answer (the last few asked)


def _native_breaks(shape, names, options):
    """True when OpenCASCADE's thick solid (what FreeCAD's Thickness computes) does not give
    a sound shell of `shape` with faces `names` taken away (build() then cuts the walls out
    another way, which only Fission 180's own shell step does)."""
    from . import shape_id

    opts = with_defaults(options)
    inside, outside = thicknesses(opts)
    offset = -inside if opts["direction"] == "inside" else outside
    try:
        solid = solid_of(shape)
        key = (
            shape_id.of(solid),
            round(shape_checks.volume(solid), 9),
            tuple(names),
            round(offset, 9),
            opts["shell_type"],
        )
    except Exception:
        return False
    if key in _BREAKS:
        return _BREAKS[key]
    try:
        faces = [shape.getElement(n.lstrip("?")) for n in names]
        plan = _form_plan(solid, faces, opts)
        if plan is not None and plan.fades:
            _BREAKS[key] = True  # (a crease that runs out: see form_shell)
            return True
        if offset < 0 and _smooth_faces(solid) >= SMOOTH_MANY and _skin(solid, faces, offset) is not None:
            _BREAKS[key] = True  # (OpenCASCADE takes twenty times as long over all of a finished form)
            return True
        if plan is not None and _skin_folds(solid, offset):
            _BREAKS[key] = True
            return True
        if collapse(_kept(solid, faces), offset) is not None or (
            offset < 0 and _small_rounds(solid, faces, -offset)
        ):
            # A wall at least as thick as a round: OpenCASCADE must not be asked (it loops or
            # crashes FreeCAD); only build() makes it (_without_rounds).
            _BREAKS[key] = True
            return True
        # (as FreeCAD's Thickness computes it: without _baked's second try)
        result = _kernel_thick(solid, faces, offset, _join(opts), bake=False)
        broken = (
            not _sound(result, solid, max(offset, 0.0))
            or _unchanged(solid, result)
            or misplaced(solid, _kept(solid, faces), result, offset, False, faces) is not None
            or _stops_half_way(solid, faces, result, opts, _join(opts))
        )
        if plan is not None and not broken:
            _not_folded(result)
    except Exception:
        broken = True
    if len(_BREAKS) > 16:
        _BREAKS.clear()
    _BREAKS[key] = broken
    return broken


def thicknesses(options):
    """(inside, outside) wall thickness in mm that the direction uses (0 = no wall)."""
    direction = options.get("direction", "inside")
    inside = float(options.get("inside", 0.0)) if direction in ("inside", "both") else 0.0
    outside = float(options.get("outside", 0.0)) if direction in ("outside", "both") else 0.0
    return inside, outside


# -- picking ----------------------------------------------------------------------
def _normal_at(face, point):
    u, v = face.Surface.parameter(point)
    normal = face.normalAt(u, v)  # already points out of the solid
    if normal.Length > 0:
        normal.normalize()
    return normal


class _Normals:
    """_normal_at for many points of the same faces: each face's surface is read once (on the
    top of a plate with 280 holes FreeCAD goes over its 1,100 edges for every normal)."""

    def __init__(self):
        self._of = {}  # id(face) -> (the face, kept so its id stays its own, its function)

    def __call__(self, face, point):
        known = self._of.get(id(face))
        if known is None:
            known = self._of[id(face)] = (face, edge_faces.normal_function(face))
        normal = known[1](point)
        if normal.Length > 0:
            normal.normalize()
        return normal


def smooth_edge(face, other, edge, normal_at=_normal_at):
    """True if the two faces meet smoothly (tangent) along `edge`."""
    try:
        mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
        return normal_at(face, mid).getAngle(normal_at(other, mid)) < SMOOTH
    except Exception:
        return False


def tangent_faces(shape, names):
    """`names` plus every face of `shape` reached from them across smooth edges (Fusion's
    Tangent Chain: picking one face of a filleted run picks the whole run)."""
    by_name = {"Face%d" % i: face for i, face in enumerate(shape.Faces, start=1)}
    around = {}  # edge hash -> [(face name, face, edge)]
    for name, face in by_name.items():
        for edge in face.Edges:
            around.setdefault(edge.hashCode(), []).append((name, face, edge))
    found = [n for n in names if n in by_name]
    queue = list(found)
    while queue:
        name = queue.pop()
        face = by_name[name]
        for edge in face.Edges:
            for other_name, other, other_edge in around.get(edge.hashCode(), []):
                if other_name in found or not other_edge.isSame(edge):
                    continue
                if smooth_edge(face, other, edge):
                    found.append(other_name)
                    queue.append(other_name)
    return found


def removable(shape, name):
    """True if face `name` of `shape` exists (any face of a solid can be taken away)."""
    if not name.startswith("Face"):
        return False
    try:
        shape.getElement(name)
        return True
    except Exception:
        return False


# -- the geometry -------------------------------------------------------------------
def _join(options):
    return 2 if options.get("shell_type", "sharp") == "sharp" else 0  # Intersection / Arc


def too_thick(what, value):
    size = "%g" % value
    if what == "inside":
        return tr("A {thickness} mm inside wall is too thick for this part: the walls run into each other. "
                  "Try a thinner wall.", thickness=size)
    if what == "outside":
        return tr("A {thickness} mm outside wall is too thick for this part: the walls run into each other. "
                  "Try a thinner wall.", thickness=size)
    # (the AI's shell on both sides)
    said = "A %s mm %s wall is too thick for this part: the walls run into each other. Try a thinner wall."  # no-tr
    return said % (size, what)


def _unchanged(solid, result):
    """True when `result` is `solid` as it was (same faces, same volume): no wall made."""
    try:
        return len(result.Faces) == len(solid.Faces) and abs(
            shape_checks.grown(solid, result)
        ) <= 1e-9 * max(1.0, abs(shape_checks.volume(solid)))
    except Exception:
        return False


def as_thick_as_rounds(what, value, radius):
    """The refusal of a wall as thick as rounds that meet at a sharp edge (collapse()). Not a
    "too thick" refusal (value_limits.is_limit_error is False): a thicker wall may fit, so the
    dialog does not hold the value below it, and the AI is not told a largest value."""
    step = 0.1 if value > 0.5 else 0.01
    sizes = {
        "thickness": "%g" % value,
        "radius": "%g" % radius,
        "thinner": "%g" % round(value - step, 2),
        "thicker": "%g" % round(value + step, 2),
    }
    if what == "inside":
        return tr(
            "A {thickness} mm inside wall is exactly as thick as the part's {radius} mm rounds: FreeCAD's geometry "
            "kernel cannot build a wall of exactly that size here (it would freeze). Use another "
            "thickness, for example {thinner} or {thicker} mm.", **sizes
        )
    return tr(
        "A {thickness} mm outside wall is exactly as thick as the part's {radius} mm rounds: FreeCAD's geometry "
        "kernel cannot build a wall of exactly that size here (it would freeze). Use another "
        "thickness, for example {thinner} or {thicker} mm.", **sizes
    )


def _collapse_radius(face, offset):
    """The radius that an offset of `face` by `offset` (mm along the part's outward normal:
    below 0 inward) shrinks to nothing, or None: a round (cylinder), a ball (sphere) or a
    torus's tube offset toward its own centre by its radius becomes a line, a point or a
    circle, no longer a surface (within COLLAPSE_TOL). A convex round (an outside edge's
    round: the part's side faces its centre) does so with an inside wall, a concave one (an
    inside corner's round) with an outside wall."""
    try:
        surface = face.Surface
        kind = surface.__class__.__name__
        if kind not in ("Cylinder", "Sphere", "Toroid"):
            return None
        radius = float(surface.MinorRadius if kind == "Toroid" else surface.Radius)
        if abs(abs(offset) - radius) > max(COLLAPSE_TOL, 1e-5 * radius):
            return None
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        point = face.valueAt(u, v)
        normal = face.normalAt(u, v)  # out of the part
        if kind == "Sphere":
            centre = surface.Center
        else:
            origin = surface.Center
            axis = surface.Axis
            if axis.Length <= 0:
                return None
            axis = axis.normalize()
            along = (point - origin).dot(axis)
            centre = origin + axis * along  # on a cylinder's axis
            if kind == "Toroid":
                # the tube's centre: on the circle of the major radius, beside the point
                flat = point - centre
                if flat.Length <= 1e-12:
                    return None
                centre = origin + flat.normalize() * float(surface.MajorRadius)
        outward = (point - centre).dot(normal)  # > 0: the part's side faces the centre
    except Exception:
        return None
    if (outward > 0 and offset < 0) or (outward < 0 and offset > 0):
        return radius
    return None


def collapse(faces, offset):
    """(face, other face, radius) when two of `faces` (the faces an offset of `offset` moves)
    shrink to nothing at that offset (_collapse_radius) and meet at a sharp edge, else None.

    OpenCASCADE then intersects two offsets that are no longer surfaces (two lines where two
    rounds of a box's top edges meet at its corner) and never returns (gdb: a loop in
    IntWalk_PWalking), or crashes FreeCAD a millionth of a mm off (2.999999 mm: a segfault in
    BRepOffset_Tool::Inter3D). Found 2026-12-16 with a 3 mm wall inside a box whose top edges
    have 3 mm rounds, the top taken away (AI shell, and the Shell dialog with Tangent Chain
    off), and hollow; the same with the bottom edges rounded, or only two edges that meet.
    Rounds that meet smoothly (a ball at the corner, a box rounded all round: a sharp box
    inside, correct) or meet only flat faces are built at that size, quickly: not refused."""
    shrinking = []
    for face in faces:
        radius = _collapse_radius(face, offset)
        if radius is not None:
            shrinking.append((face, radius))
    if len(shrinking) < 2:
        return None
    by_edge = {}  # edge hash -> [(face, radius, edge)]
    for face, radius in shrinking:
        for edge in face.Edges:
            by_edge.setdefault(edge.hashCode(), []).append((face, radius, edge))
    for found in by_edge.values():
        for i, (face, radius, edge) in enumerate(found):
            for other, _other_radius, other_edge in found[i + 1 :]:
                if face.isSame(other) or not edge.isSame(other_edge):
                    continue
                if edge_kind.is_degenerate(edge) or smooth_edge(face, other, edge):
                    continue
                return face, other, radius
    return None


def _refuse_collapse(faces, offset, what):
    found = collapse(faces, offset)
    if found is not None:
        raise ShellError(as_thick_as_rounds(what, abs(offset), found[2]))


def gave_up(offset, what):
    size = "%g" % abs(offset)
    if what == "inside":
        return tr("The shell cannot be made with a {thickness} mm inside wall here. Try a thinner wall or "
                  "take away other faces.", thickness=size)
    return tr("The shell cannot be made with a {thickness} mm outside wall here. Try a thinner wall or "
              "take away other faces.", thickness=size)


def _thick(solid, faces, offset, join, what, first=False):
    if offset < 0:
        # A wall at least as thick as a round: the round's offset collapses (OpenCASCADE then
        # loops, crashes or turns the wall inside out); Fusion gives the inside a sharp corner
        # there. Built as the shell of the part without those rounds, kept where the part is.
        built = _without_rounds(solid, faces, offset, join, what)
        if built is not None:
            return built
    _refuse_collapse(_kept(solid, faces), offset, what)  # (before OpenCASCADE: see collapse)
    built = _skin(solid, faces, offset)
    if first and built is None and _skin_folds(solid, offset):
        raise ShellError(FOLDS)  # (a form makes its own wall then: see _walls)
    built = built or _past(solid, faces, offset) or _free_form(solid, faces, offset)
    if built is not None:
        return built
    try:
        result = _kernel_thick(solid, faces, offset, join)
        if _sound(result, solid, offset) and not _unchanged(solid, result):
            if misplaced(solid, _kept(solid, faces), result, offset, False, faces) is not None:
                result = None  # (a part of the inside left solid)
    except Exception:
        result = None
    if (
        (result is None or not _sound(result, solid, offset) or _unchanged(solid, result))
        and join == 2
        and offset < 0
        and not _sharp_edges(solid, concave=True)
    ):
        # Moved in, outside corners overlap and inside ones open up: on a part with no inside
        # corner the rounded join is the same solid, and OpenCASCADE builds it more often (a
        # drafted box with rounded top edges, open at the bottom: the sharp join gave up).
        try:
            other = _kernel_thick(solid, faces, offset, 0)
            if _sound(other, solid, offset) and not _unchanged(solid, other):
                if misplaced(solid, _kept(solid, faces), other, offset, False, faces) is None:
                    result = other
        except Exception:
            pass
    if not first and (result is None or not _sound(result, solid, offset) or _unchanged(solid, result)):
        # OpenCASCADE's thick solid gives up where the opening meets a round smoothly (a box
        # with rounded top edges, open at the bottom or the top: the everyday enclosure).
        # The same walls are cut out of the part another way where that is exact (_rim; an
        # outside sharp wall: _outside_sharp).
        rimmed = _rim(solid, faces, offset, join) or _outside_sharp(solid, faces, offset, join)
        if rimmed is None and offset < 0:
            from . import shell_between

            rimmed = shell_between.shelled(solid, faces, -offset)
        if rimmed is None:
            rimmed = _by_splitting(solid, faces, offset, join)
        if rimmed is None:
            rimmed = _outside_trimmed(solid, faces, offset, join, what)
        if rimmed is not None:
            return rimmed
    if result is None:
        raise KernelGaveUp(gave_up(offset, what))
    if _unchanged(solid, result):
        # No error and a "valid" part, but nothing shelled (plastic-1: a half pipe with
        # Join Intersection). Both used to fuse it with the other wall: the part came back
        # whole. build() says why.
        raise Unshelled(too_thick(what, abs(offset)))
    return result


# -- curved faces split in two -------------------------------------------------------------
# OpenCASCADE's offset loses its way at a corner where two flat faces meet a curved one, when
# the curved face runs on to another such corner: a half-round block (any profile of a curve
# closed by a straight line, extruded), a round post with a flat cut on it, a slanted cut part
# way across a cylinder. It gave up ("Null shape") at every thickness, or left a part of the
# inside solid and called the result valid (a post r 10 with a flat on its upper half: hollow
# below, solid above). The same part with each such curved face split along its middle, the
# surface the same, is offset right (measured 2026-12-21 on 13 parts; split in three where two
# went wrong). The step's Refine merges the halves again.
#
# A curved face that meets one flat face along two edges (the half-round block) is worse than
# refused: OpenCASCADE's sharp offset crashed FreeCAD on it (5.99 mm outside, 8.05 mm inside, a
# segfault in BRepOffset_Inter2d), a thickness typed or tried by the search for the thickest
# wall. Such a part is never offset sharp as it is (_kernel_offset, _kernel_thick), only split.
# In three only where the curve is a cylinder, a cone, a ball or a torus: a spline side in three
# came out wrong at every thickness, and crashed at 7.3 mm inside.
# What comes back is measured before it is taken: a boss that hangs over the edge of a plate
# comes back as the plate alone, or as two solids, all called valid (refused, as before).
SPLITS = ((0.5,), (1 / 3.0, 2 / 3.0))
ELEMENTARY = ("Cylinder", "Cone", "Sphere", "Toroid")
MANY_FACES = 40
FILL_SPOTS = ((0.5, 0.5), (0.25, 0.25), (0.75, 0.75), (0.25, 0.75), (0.75, 0.25))
ROOM_SPOTS = FILL_SPOTS + tuple((a / 12.0, b / 12.0) for a in range(1, 12) for b in range(1, 12))


_CORNERS = []  # [(part, its _corner_faces)], newest first


def _corner_faces(solid):
    """The curved faces of `solid` with a corner where two of their sharp edges meet, or that
    meet one other face along two edges, one of them sharp (the round on the top edge of a
    half-round block, which meets the straight edge's round at both its ends). Kept for the
    last few parts: one wall asks several times, the search for the thickest a dozen walls."""
    for known, faces in _CORNERS:
        if known.isSame(solid):
            return faces
    around, found = None, []
    for face in solid.Faces:
        try:
            if flat_faces.flat(face):
                continue
            if around is None:
                around = _around(solid)
            corners, met = [], []
            for edge in face.Edges:
                if edge_kind.is_degenerate(edge):
                    continue
                if len(edge.Vertexes) != 2:
                    continue
                beside = _beside(around, face, edge)
                if len(beside) != 1:
                    continue  # (a seam has none; FreeCAD's isSeam calls a half cylinder's
                    # straight edge one)
                sharp = not smooth_edge(face, beside[0], edge)
                met.append((beside[0], sharp))
                if sharp:
                    corners.extend(v.Point for v in edge.Vertexes)
            twice = any(
                (one or two) and a.isSame(b)
                for i, (a, one) in enumerate(met)
                for b, two in met[:i]
            )
            if twice or any((a - b).Length < 1e-6 for i, a in enumerate(corners) for b in corners[:i]):
                found.append(face)
        except Exception:
            continue
    _CORNERS.insert(0, (solid, found))
    del _CORNERS[4:]
    return found


def _meets_twice(solid):
    """True when a curved face with such a corner meets one other face along two edges."""
    around = None
    for face in _corner_faces(solid):
        if around is None:
            around = _around(solid)
        beside = []
        for edge in face.Edges:
            if edge_kind.is_degenerate(edge):
                continue
            for other in _beside(around, face, edge):
                if _taken(other, beside):
                    return True
                beside.append(other)
    return False


def _curved_meet(solid):
    """True when one of the _corner_faces meets another curved face at a sharp edge."""
    around = None
    for face in _corner_faces(solid):
        if around is None:
            around = _around(solid)
        for edge in face.Edges:
            if edge_kind.is_degenerate(edge):
                continue
            for other in _beside(around, face, edge):
                if not flat_faces.flat(other) and not smooth_edge(face, other, edge):
                    return True
    return False


def _kernel_offset(solid, offset, join):
    """OpenCASCADE's offset of the whole of `solid`; raises where it must not be asked."""
    if join == 2 and _meets_twice(solid):
        raise ShellError("not offset as it is")  # no-tr (crashes FreeCAD: see above)
    return kernel_offset.offset(solid, offset, TOL, False, False, 0, join, False)


def _split_curved(solid, faces, cuts):
    """(`solid` with its _corner_faces cut at `cuts`, shares of their length, `faces` on it), or
    None. The same part: only its faces are divided."""
    lines = []
    for face in _corner_faces(solid):
        if len(cuts) > 1 and face.Surface.__class__.__name__ not in ELEMENTARY:
            return None
        u0, u1, v0, v1 = face.ParameterRange
        for share in cuts:
            lines.append(face.Surface.uIso(u0 + (u1 - u0) * share).toShape(v0, v1))
    if not lines:
        return None
    try:
        split = solid.generalFuse(lines)[0].Solids
        if len(split) != 1 or not split[0].isValid():
            return None
        split = split[0]
        if len(split.Faces) <= len(solid.Faces):
            return None
        if abs(split.Volume - solid.Volume) > 1e-5 * solid.Volume:
            return None
        chosen = []
        for wanted in faces:
            on = [f for f in split.Faces if _lies_on(f, wanted)]
            if abs(sum(f.Area for f in on) - wanted.Area) > 1e-5 * wanted.Area:
                return None
            chosen.extend(on)
        return split, chosen
    except Exception:
        return None


def _lies_on(piece, face):
    """True when `piece` is `face` or a part of it (three points inside it are on it)."""
    points = list(itertools.islice(_each_spot(piece), 3))
    return bool(points) and all(
        face.distToShape(_vertex(point))[0] < 1e-6 for point, _normal in points
    )


def _face_spots(face, places=FILL_SPOTS):
    """[(point, outward normal)] at a few `places` inside `face`."""
    return list(_each_spot(face, places))


def _each_spot(face, places=FILL_SPOTS):
    """The same one by one, for who needs only the first that will do (whether a place is inside a face of many
    edges takes the kernel a millisecond)."""
    try:
        u0, u1, v0, v1 = face.ParameterRange
        domain = inside_solid.Domain(face)
        for a, b in places:
            u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
            if domain.holds(u, v):
                normal = face.normalAt(u, v)
                if normal.Length > 0.5:
                    yield face.valueAt(u, v), normal.normalize()
    except Exception:
        return


def _past_opening(point, openings, within):
    """True when `point` lies outside a flat opening's plane, or an opening is not flat and
    `point` is `within` of it: no outside wall is made there."""
    for face in openings:
        normal = _plane_normal(face)
        if normal is not None:
            if (point - face.CenterOfMass).dot(normal) > -1e-6:
                return True
        elif face.distToShape(_vertex(point))[0] < within:
            return True
    return False


def misplaced(solid, kept, result, offset, hollow=False, openings=()):
    """Where `result` has not the wall it should, or None: a point just beyond the wall over
    the middle of a kept face that is still solid (the kernel left the inside solid there),
    or one half way into a wall that is empty (a boss left out). thin_spot() measures only the walls
    that were made. `result`: the part with the wall `offset` (below 0 inside); `hollow`: the
    solid offset by `offset` itself (a closed body's inside, or its outside); `openings`: the
    faces taken away.

    Only for a part with _corner_faces: every wall found misplaced was on one, and asking a
    solid of 200 faces takes 3.5 ms a point (4 s for each wall that fits, on a plate with 36
    holes and 25 bosses). A part of many faces is asked at fewer places on each."""
    if not _corner_faces(solid) or offset < 0 and _all_moved(solid, kept, result, -offset, openings):
        return None
    places = FILL_SPOTS if len(kept) <= MANY_FACES else FILL_SPOTS[:2]
    depth, side = abs(offset), 1.0 if offset > 0 else -1.0
    beyond = depth + max(1e-3, 0.01 * depth)
    shell = None
    in_result, in_solid = inside_solid.Inside(result, many=True).holds, _reader(solid).holds
    for face in kept:
        for point, normal in _each_spot(face, places):
            far, near = point + normal * (side * beyond), point + normal * (side * depth / 2.0)
            # (is the wall's far side solid? inside a hollow body's inner solid it should be)
            wrong = in_result(far, 1e-6, False) != (hollow and offset < 0)
            if wrong:
                if (offset < 0) != in_solid(far, 1e-6, False):
                    continue  # (through the part and out again, or into another part of it)
                if shell is None:
                    import Part

                    shell = Part.Compound(list(kept))
                if shell.distToShape(_vertex(far))[0] >= beyond - 1e-6 - face.Tolerance:
                    if offset > 0 or not _behind_a_corner(solid, kept, depth, far):
                        return far
            if offset < 0 and in_result(near, 1e-6, False) == hollow:
                if hollow or in_solid(near, 1e-6, False):
                    return near
            if offset > 0 and not in_result(near, 1e-6, False):
                if not in_solid(near, 1e-6, True) and not _past_opening(near, openings, depth):
                    return near
    return None


def _behind_a_corner(solid, kept, wall, point):
    """Does `point` lie behind an inside corner of the part, where its two walls go on until they meet? There the wall
    is thicker than `wall`, and right (a boss that stands 0.07 mm out over the plate's side: a Shell was refused for it;
    random part 466 of seed 23, 2027-01-01)."""
    from . import flat_faces, shell_cells

    if any(flat_faces.kind(face) not in shell_cells.KINDS for face in kept):
        return False
    faces = shell_cells._Faces(kept, wall, shell_cells._Rim(solid, kept, wall))
    return min(faces.corner_depths(point), default=math.inf) <= wall


def _reader(solid):
    """inside_solid.Inside of the part, kept: every wall tried asks about the same one."""
    if not _READERS or not _READERS[0][0].isSame(solid):
        _READERS[:] = [(solid, inside_solid.Inside(solid, many=True))]
    return _READERS[0][1]


_READERS = []  # [(the last part, its reader)]


def _all_moved(solid, kept, result, depth, openings):
    """True when every one of a free-form part's `kept` faces has its own copy inside, `depth` from the
    part's surface: then nothing is left out. (To ask whether a point lies in such a part takes 40 ms, how
    far it is from its faces a tenth of that: 8 s became 1 s for a knob of 42 faces.)"""
    if not _curved(solid):
        return False
    try:
        old = _by_hash(solid.Faces)
        planes = [(f.CenterOfMass, n) for f in openings for n in (_plane_normal(f),) if n is not None]
        new = []
        for face in result.Faces:
            if _known(face, old):
                continue
            normal = _plane_normal(face)
            if normal is None or not any(
                abs(abs(normal.dot(n)) - 1.0) < 1e-9 and abs((face.CenterOfMass - c).dot(n)) < 1e-6
                for c, n in planes
            ):
                new.append(face)  # (not a rim)
        if len(new) != len(kept):
            return False
        skin = near_faces.Near(kept, _padded_box)
        if len(skin.faces) != len(kept):
            return False
        for face in new:
            off = [skin.distance(p) - depth for p, _normal in _face_spots(face)]
            if not off or min(off) < -ON_SURFACE or min(off) > ON_SURFACE:
                return False
        return True
    except Exception:
        return False


def _has_room(kept, faces, offset):
    """True when the offset by `offset` of every one of `faces` is somewhere on the result: over
    a place on it, a point that far off is no nearer to any face of `kept`. (OpenCASCADE is
    not asked for a wall that has none: too thick, and what it does then is not known.)"""
    depth, side = abs(offset), 1.0 if offset > 0 else -1.0
    near = near_faces.Near(kept, near_faces.padded)  # (the whole shell measured for each place: 3 s for a wheel)
    for face in faces:
        if all(
            near.within(point + normal * (side * depth), depth - 1e-6)
            for point, normal in _each_spot(face, ROOM_SPOTS)
        ):
            return False
    return True


def _by_splitting(solid, faces, offset, join):
    """The wall `offset` of `solid` with `faces` taken away (none: `solid` offset by it), made
    on the part with its curved faces split (see above) and measured; None when it is not
    built so."""
    kept = _kept(solid, faces)
    curved = [f for f in _corner_faces(solid) if not _taken(f, faces)]
    if not curved or not _has_room(kept, curved, offset):
        return None
    joins = [join]
    if join == 2 and offset < 0 and not _sharp_edges(solid, concave=True):
        joins.append(0)  # (with no inside corner the same solid, and built more often)
    if 2 in joins and _curved_meet(solid):
        # (two crossing cylinders, one split, sharp: a segfault in BRepClass3d_SClassifier)
        joins.remove(2)
    for cuts in SPLITS:
        split = _split_curved(solid, faces, cuts)
        if split is None:
            continue
        part, chosen = split
        for one in joins:
            try:
                result = _split_wall(part, chosen, offset, one)
                if len(result.Solids) != 1 or _torn_corner(result) or not _sound(result, solid, offset):
                    continue
                result = result.Solids[0]
                if abs(result.Volume - solid.Volume) <= 1e-9 * solid.Volume:
                    continue
                if misplaced(solid, kept, result, offset, not faces, faces) is not None:
                    continue
                if thin_spot(solid, kept, faces, result, abs(offset)) is None:
                    return result
            except Exception:
                continue
    return None


def _split_wall(part, chosen, offset, join):
    """OpenCASCADE's wall of the split `part`. Where a corner moves past a line the part was split along it can crash on
    the sharp one, or never come back (a rod with a slot, a cone cut half way: mostly walls thicker than a third of the
    radius), and nothing about the part says so before: tries_outside.vetted."""
    from . import tries_outside

    def work():
        if chosen:
            return kernel_offset.thickness(part, chosen, offset, TOL, False, False, 0, join)
        return kernel_offset.offset(part, offset, TOL, False, False, 0, join, False)

    if join != 2:
        return work()
    places = [i for i, face in enumerate(part.Faces) if any(face.isSame(f) for f in chosen)]
    size = (part.Volume, part.Area) + tuple(part.CenterOfMass)
    key = "wall %s %s %r %s" % (["%.9g" % s for s in size], places, offset, [len(part.Faces), len(part.Edges)])  # no-tr
    return tries_outside.vetted(key, ["fission180.shelling", "split_wall_made", [part], [places, offset]], work)


CORNER_GAP = 0.01  # mm


def _torn_corner(shape):
    """True when an edge of `shape` ends beside its corner. A corner of the part on the very line the round is split
    along, or on its seam (a rod cut exactly half way), moves off that line with the wall: OpenCASCADE leaves the edges
    apart, by as much as the wall is thick, and widens the corner over the gap. That is "valid", and its volume is about
    right, but half of the wall was missing from its picture and from a 3MF of it."""
    import Part

    for vertex in shape.Vertexes:
        if vertex.Tolerance <= CORNER_GAP:
            continue
        for edge in shape.ancestorsOfType(vertex, Part.Edge):
            if edge_kind.is_degenerate(edge):
                continue
            ends = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
            if min((end - vertex.Point).Length for end in ends) > CORNER_GAP:
                return True
    return False


def split_wall_made(shapes, places, offset):
    """Makes that wall in the program beside this one, only to see that OpenCASCADE comes back from it."""
    part = shapes[0]
    try:
        if places:
            kernel_offset.thickness(part, [part.Faces[i] for i in places], offset, TOL, False, False, 0, 2)
        else:
            kernel_offset.offset(part, offset, TOL, False, False, 0, 2, False)
    except Exception:
        pass


def _outside_trimmed(solid, faces, offset, join, what):
    """The outside wall of `solid` with flat `faces` taken away, made as the wall of the closed
    part, cut flush with each opening: where the whole part lies on one side of every
    opening's plane that is the same wall. OpenCASCADE's thick solid gives up on it for
    everyday parts with rounded corners outside (an L, a T, a shaft with a keyway, a tapered box
    open at its foot). None otherwise."""
    if offset <= 0 or not faces:
        return None
    import FreeCAD as App
    import Part

    try:
        half = 2.0 * (_box(solid).DiagonalLength + offset * REACH_MOST)
        beyond = []  # everything past each opening's plane
        for face in faces:
            normal = _plane_normal(face)
            if normal is None:
                return None
            slab = Part.makeBox(2 * half, 2 * half, 2 * half, App.Vector(-half, -half, 0))
            turn = App.Rotation(App.Vector(0, 0, 1), normal)
            slab.Placement = App.Placement(face.CenterOfMass, turn)
            if solid.common(slab).Volume > 1e-9 * solid.Volume:
                return None
            beyond.append(slab)
        wall = _offset(solid, offset, join, what).cut(solid)
        for slab in beyond:
            wall = wall.cut(slab)
        if wall.isNull() or len(wall.Solids) != 1:
            return None
        wall = wall.Solids[0]
        if not _sound(wall, solid, offset) or _unchanged(solid, wall):
            return None
        if misplaced(solid, _kept(solid, faces), wall, offset, False, faces) is not None:
            return None
        return wall
    except Exception:
        return None


# -- walls thicker than the part's rounds -------------------------------------------------------
# Moved in by t, a round of radius r <= t (an outside round, between two faces it meets
# smoothly) leaves the sharp corner the two faces would make without it: every point of the
# part at least t from the round's faces is at least t from the sharp corner's faces too, and
# the other way round. So the inside is that of the part with the round taken off (FreeCAD's
# defeaturing: the faces beside it grown to meet), and the walls are the shell of that part,
# kept where the part itself is (its outside keeps the round).
ROUND_SURFACES = ("Cylinder", "Toroid", "Sphere")


def _round_radius(face):
    """The radius of a round face (cylinder, torus tube, sphere), or None."""
    try:
        surface = face.Surface
        kind = surface.__class__.__name__
        if kind == "Cylinder" or kind == "Sphere":
            return float(surface.Radius)
        if kind == "Toroid":
            return float(surface.MinorRadius)
    except Exception:
        pass
    return None


def _round_centre(face, point):
    """The centre of curvature of a round face nearest `point` (its axis, tube or centre)."""
    import FreeCAD as App

    surface = face.Surface
    kind = surface.__class__.__name__
    if kind == "Sphere":
        return App.Vector(surface.Center)
    centre, axis = App.Vector(surface.Center), App.Vector(surface.Axis)
    along = (point - centre).dot(axis)
    if kind == "Cylinder":
        return centre + axis * along
    radial = point - centre - axis * along  # Toroid: the tube's centre circle
    if radial.Length < 1e-12:
        return None
    radial.normalize()
    return centre + radial * float(surface.MajorRadius)


def _around(solid):
    """{edge hash: [(face number, face, edge)]} of `solid`, in the order of its faces: the
    faces beside an edge are looked up (_beside), not searched for among every edge of every
    face (on a plate with 36 holes and 25 bosses that took most of a refused wall's 3 to 9 s,
    and the search for the thickest wall that fits builds a dozen)."""
    around = {}
    for number, face in enumerate(solid.Faces):
        for edge in face.Edges:
            around.setdefault(edge.hashCode(), []).append((number, face, edge))
    return around


def _beside(around, face, edge):
    """The faces beside `face` at `edge` (every face with that edge but `face` itself), in
    the order of the part's faces. The same edge has the same hash in every face (`isSame`
    confirms it)."""
    found, seen = [], set()
    for number, other, other_edge in around.get(edge.hashCode(), ()):
        if number in seen or not edge.isSame(other_edge) or other.isSame(face):
            continue
        seen.add(number)
        found.append(other)
    return found


def _blend_side(solid, face, around=None):
    """1 for an outside round (convex), -1 for an inside one (concave), 0 for any other face.
    A round meets the faces beside it smoothly along at least two of its edges (a fillet's two
    sides; a corner patch all round). A pin's or a boss's round side does not: it meets its
    ends square. `around`: _around(solid), when the caller has it."""
    try:
        u0, u1, v0, v1 = face.ParameterRange
        point = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        normal = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        centre = _round_centre(face, point)
        if centre is None:
            return 0
        side = 1 if (point - centre).dot(normal) > 0 else -1  # (inside: centre outside)
    except Exception:
        return 0
    if around is None:
        around = _around(solid)
    smooth = 0
    for edge in face.Edges:
        if edge_kind.is_degenerate(edge):
            continue
        beside = _beside(around, face, edge)
        if beside and smooth_edge(face, beside[0], edge):
            smooth += 1
    return side if smooth >= 2 else 0


def _is_blend(solid, face, around=None):
    """True when `face` is an outside round (see _blend_side)."""
    return _blend_side(solid, face, around) == 1


def _rounds(solid, faces=(), side=1):
    """The rounds of `solid` on `side` (1 outside, -1 inside), not among `faces`."""
    removed = _by_hash(list(faces))
    around = _around(solid)
    return [
        f
        for f in solid.Faces
        if not _known(f, removed)
        and _round_radius(f) is not None
        and _blend_side(solid, f, around) == side
    ]


# -- rounds put back on a part offset without them ------------------------------------------
# Offset by t without its outside rounds (sharp), a part gets its rounds back at radius r + t
# (outward) or r - t (inward, r > t): the offset of a round about its own axis. Each round is
# found on the offset part as the edge it became: a straight edge along a round's axis (the
# nearest), or a circle about a round's axis; a corner patch where rounds meet comes back by
# itself with them (FreeCAD's fillet builds it).
def _edge_for_round(shape, face):
    import FreeCAD as App

    surface = face.Surface
    kind = surface.__class__.__name__
    axis, centre = App.Vector(surface.Axis), App.Vector(surface.Center)
    best = None
    for edge in shape.Edges:
        try:
            curve = edge.Curve
            name = curve.__class__.__name__
            middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
            if kind == "Cylinder" and name == "Line":
                if abs(abs(App.Vector(curve.Direction).dot(axis)) - 1.0) > 1e-9:
                    continue
                v = middle - centre
                distance = (v - axis * v.dot(axis)).Length
            elif kind == "Toroid" and name == "Circle":
                if abs(abs(App.Vector(curve.Axis).dot(axis)) - 1.0) > 1e-9:
                    continue
                v = App.Vector(curve.Center) - centre
                if (v - axis * v.dot(axis)).Length > 1e-6:
                    continue  # (not about the round's axis)
                distance = abs(float(curve.Radius) - float(surface.MajorRadius)) + abs(
                    v.dot(axis) - (middle - centre).dot(axis)
                )
            else:
                continue
        except Exception:
            continue
        if best is None or distance < best[0] - 1e-9:
            best = (distance, edge)
        elif abs(distance - best[0]) <= 1e-9:
            best = (distance, None)  # (two as near: not told apart)
    return best[1] if best else None


def _corner_patch(solid, face):
    """True when every edge of round `face` meets another round (a corner where they meet)."""
    around = _around(solid)
    for edge in face.Edges:
        if edge_kind.is_degenerate(edge):
            continue
        beside = _beside(around, face, edge)
        if beside and _round_radius(beside[0]) is None:
            return False
    return True


def _reround(solid, rounds, shape, radius_of):
    """`shape` (`solid` without `rounds`, offset) with each round put back on the edge it
    became, at radius_of(its radius); None when an edge is not found or the fillet fails."""
    groups = {}
    for face in rounds:
        kind = face.Surface.__class__.__name__
        edge = _edge_for_round(shape, face) if kind in ("Cylinder", "Toroid") else None
        if edge is None:
            if kind != "Cylinder" and _corner_patch(solid, face):
                continue  # (comes back with the rounds it joins)
            return None
        radius = round(radius_of(_round_radius(face)), 9)
        if radius <= 0:
            return None
        groups.setdefault(radius, [])
        if not any(edge.isSame(e) for e in groups[radius]):
            groups[radius].append(edge)
    if len(groups) != 1:
        return None  # (rounds of several sizes: put back one size at a time, not exact)
    (radius, edges), = groups.items()
    try:
        result = shape.makeFillet(radius, edges)
    except Exception:
        return None
    if result is None or result.isNull() or len(result.Solids) != 1 or not result.isValid():
        return None
    return result.Solids[0]


def _sharp_outward(solid, depth):
    """`solid` offset `depth` outward with sharp corners where OpenCASCADE's sharp offset gives
    up on its outside rounds: offset without them, the rounds put back at r + depth. Checked
    to lie between the rounded offset and the sharp one without rounds. None otherwise."""
    rounds = _rounds(solid)
    if not rounds or _rounds(solid, side=-1):
        return None  # (inside rounds shrink outward: not built this way)
    try:
        plain = solid.defeaturing(_with_corners(solid, rounds))
        if plain is None or plain.isNull() or len(plain.Solids) != 1:
            return None
        plain = plain.Solids[0]
        if not plain.isValid() or solid.cut(plain).Volume > 1e-6 * max(1.0, solid.Volume):
            return None
        grown = _kernel_offset(plain, depth, 2)
        if grown is None or grown.isNull() or len(grown.Solids) != 1 or not grown.isValid():
            return None
        grown = grown.Solids[0]
        outer = _reround(solid, rounds, grown, lambda r: r + depth)
        if outer is None:
            return None
        tol = 1e-6 * max(1.0, outer.Volume)
        try:
            arc = _kernel_offset(solid, depth, 0)
            if arc is not None and not arc.isNull() and arc.cut(outer).Volume > tol:
                return None  # (a sharp offset holds the rounded one)
        except Exception:
            pass
        if outer.cut(grown).Volume > tol or outer.Volume <= solid.Volume:
            return None
        return outer
    except Exception:
        return None


def _outside_sharp(solid, faces, offset, join):
    """The outside wall (`offset` > 0, sharp) of `solid` with flat `faces` taken away, made as
    the part grown with sharp corners (_sharp_outward) minus the part, cut flush with each
    opening (exact where _rim_exact says so). None otherwise."""
    if offset <= 0 or join != 2 or not faces:
        return None
    try:
        normals = _rim_exact(solid, faces)
        if normals is None:
            return None
        outer = _sharp_outward(solid, offset)
        if outer is None:
            return None
        wall = outer.cut(solid)
        for face, normal in zip(faces, normals):
            caps = []
            for cap in outer.Faces:
                cap_normal = _plane_normal(cap)
                if cap_normal is None or cap_normal.getAngle(normal) > 1e-6:
                    continue
                if abs((cap.CenterOfMass - face.CenterOfMass).dot(normal) - offset) > 1e-5:
                    continue
                if cap.distToShape(_vertex(face.CenterOfMass + normal * offset))[0] > 1e-5:
                    continue
                caps.append(cap)
            if len(caps) != 1:
                return None
            wall = wall.cut(caps[0].extrude(normal * -offset))
        if wall is None or wall.isNull() or len(wall.Solids) != 1:
            return None
        wall = wall.Solids[0]
        if not _sound(wall, solid, offset):
            return None
        return wall
    except Exception:
        return None


def _with_corners(solid, rounds, around=None):
    """`rounds` with the corner patches between them that are free surfaces: where the bottom's
    round goes round the corner of drafted walls, FreeCAD makes a spline there, which has no
    radius. The straight rounds taken off without those corners never came back from OpenCASCADE's
    defeaturing: a drafted box with 5 mm corners and a 2 mm round at the bottom, shelled 2 mm,
    stopped the program (2026-12-23); with them it takes 0.1 s."""
    mine = _by_hash(rounds)
    corners = []
    for face in solid.Faces:
        if _known(face, mine) or face.Surface.TypeId not in FREE_SURFACES:
            continue
        if around is None:
            around = _around(solid)
        joined = 0
        for edge in face.Edges:
            if edge_kind.is_degenerate(edge):
                continue
            beside = [f for f in _beside(around, face, edge) if _known(f, mine)]
            if beside and smooth_edge(face, beside[0], edge):
                joined += 1
        if joined >= 2:
            corners.append(face)
    return list(rounds) + corners


FREE_SURFACES = ("Part::GeomBSplineSurface", "Part::GeomBezierSurface")


def _inward_rerounded(solid, depth):
    """`solid` offset `depth` inward where OpenCASCADE's offset fails just under the size of
    its outside rounds (2.99 mm under 3 mm: a 0.01 mm round inside): offset without them,
    the rounds put back at r - depth. None otherwise."""
    rounds = _rounds(solid)
    if not rounds or any(_round_radius(f) <= depth for f in rounds):
        return None
    try:
        plain = solid.defeaturing(_with_corners(solid, rounds))
        if plain is None or plain.isNull() or len(plain.Solids) != 1:
            return None
        plain = plain.Solids[0]
        if not plain.isValid() or solid.cut(plain).Volume > 1e-6 * max(1.0, solid.Volume):
            return None
        shrunk = _kernel_offset(plain, -depth, 2)
        if shrunk is None or shrunk.isNull() or len(shrunk.Solids) != 1 or not shrunk.isValid():
            return None
        inner = _reround(solid, rounds, shrunk.Solids[0], lambda r: r - depth)
        if inner is None or solid.common(inner).Volume < inner.Volume * (1 - 1e-9):
            return None  # (the inside must lie in the part)
        return inner
    except Exception:
        return None


def _small_rounds(solid, faces, depth):
    """The outside rounds of `solid` (not taken away) no larger than a wall `depth` thick."""
    removed = _by_hash(faces)
    around = None  # (made when first needed: most parts have no small round)
    found = []
    for face in solid.Faces:
        if _known(face, removed):
            continue
        radius = _round_radius(face)
        if radius is None or radius > depth + COLLAPSE_TOL:
            continue
        if around is None:
            around = _around(solid)
        if _is_blend(solid, face, around):
            found.append(face)
    return found


def _same_plane_face(shape, face):
    """The flat face of `shape` lying in `face`'s plane, facing the same way, that covers
    `face`'s middle (where it grew when the rounds beside it were taken off), or None."""
    normal = _plane_normal(face)
    if normal is None:
        return None
    middle = face.CenterOfMass
    for other in shape.Faces:
        other_normal = _plane_normal(other)
        if other_normal is None or other_normal.getAngle(normal) > 1e-6:
            continue
        if abs((other.CenterOfMass - middle).dot(normal)) > 1e-6:
            continue
        try:
            if other.distToShape(_vertex(middle))[0] <= 1e-6:
                return other
        except Exception:
            continue
    return None


def _plain(solid, depth, faces=()):
    """`solid` with its outside rounds no larger than `depth` taken off (the faces beside
    them grown to meet), checked: it holds the whole part and has no such round left. None
    when FreeCAD's defeaturing cannot do that."""
    try:
        plain = solid.defeaturing(_with_corners(solid, _small_rounds(solid, list(faces), depth)))
        if plain is None or plain.isNull() or len(plain.Solids) != 1:
            return None
        plain = plain.Solids[0]
        if not plain.isValid() or plain.Volume < solid.Volume - 1e-9 * solid.Volume:
            return None
        if solid.cut(plain).Volume > 1e-6 * max(1.0, solid.Volume):
            return None  # (the part must lie inside the part without its rounds)
        if _small_rounds(plain, [], depth):
            return None  # (rounds the defeaturing kept: not built this way)
        return plain
    except Exception:
        return None


def _without_rounds(solid, faces, offset, join, what):
    """The inside wall (`offset` < 0) of `solid` with `faces` taken away, where it is at least
    as thick as some of the part's rounds (see above); None when there are none, or it is not
    built that way."""
    depth = -offset
    if not _small_rounds(solid, faces, depth):
        return None
    try:
        plain = _plain(solid, depth, faces)
        if plain is None:
            return None
        opened = []
        for face in faces:
            grown = _same_plane_face(plain, face)
            if grown is None:
                return None
            opened.append(grown)
        wall = _thick(plain, opened, offset, join, what)
        result = solid.common(wall)
        if result is None or result.isNull() or len(result.Solids) != 1:
            return None
        result = result.Solids[0]
        if not _sound(result, solid, 0.0) or _unchanged(solid, result):
            return None
        return result
    except ShellError:
        raise
    except Exception:
        return None


def _kernel_thick(solid, faces, offset, join, bake=True):
    """OpenCASCADE's thick solid: what FreeCAD's own Thickness step computes. When it gives
    up on a part whose faces carry their own placement, it is tried once more on the same
    part with those placements worked into the faces (_baked)."""
    if join == 2 and _meets_twice(solid):
        raise ShellError("not shelled as it is")  # no-tr (its sharp offset crashes FreeCAD)
    result = _as_it_is(solid, faces, offset, join, again=bake)
    if bake and (result is None or result.isNull() or not _sound(result, solid, offset)):
        baked = _baked(solid, faces)
        if baked is not None:
            try:
                again = kernel_offset.thickness(baked[0], baked[1], offset, TOL, False, False, 0, join)
                if again is not None and not again.isNull() and _sound(again, solid, offset):
                    return again
            except Exception:
                pass
    if result is None or result.isNull():
        raise ShellError("no result")  # no-tr
    return result


_THICK = []  # [(solid, faces, offset, join, what OpenCASCADE made of them)], newest first


def _as_it_is(solid, faces, offset, join, again):
    """OpenCASCADE's own answer, None when it gave up. `again` False: the last ones are remembered, for walls that are
    only looked at (_native_breaks: can FreeCAD's own step make them). Not for walls to keep: a step's names and the
    width of its edges (_lasting) are written into them."""
    for part, gone, moved, corners, made in () if again else _THICK:
        if (moved, corners, len(gone)) == (offset, join, len(faces)) and part.isSame(solid):
            if all(a.isSame(b) for a, b in zip(gone, faces)):
                return made
    try:
        made = kernel_offset.thickness(solid, faces, offset, TOL, False, False, 0, join)
    except Exception:
        made = None
    _THICK.insert(0, (solid, list(faces), offset, join, made))
    del _THICK[2:]
    return made


_BAKED = []  # [(solid, faces, what _bake made of them)]: the last ones
BAKED_KEPT = 3


def _baked(solid, faces):
    """_bake(solid, faces), remembered for the last parts: a Shell that OpenCASCADE refuses
    tries several thicknesses and corners, each with the same part (9 s each time on a plate
    of 1700 faces). The part and its faces are only read."""
    for known, chosen, made in _BAKED:
        if (
            known.isSame(solid)
            and known.Orientation == solid.Orientation
            and len(chosen) == len(faces)
            and all(a.isSame(b) for a, b in zip(chosen, faces))
        ):
            return made
    made = _bake(solid, faces)
    _BAKED.insert(0, (solid, list(faces), made))
    del _BAKED[BAKED_KEPT:]
    return made


def _bake(solid, faces):
    """(the part, the faces to take away) with every face's own placement worked into its
    geometry; None when no face has one. A hole's drill point is made at the origin and
    placed there, an Offset Face moves its face the same way: OpenCASCADE's thick solid gave
    up on such a cone ("The shell cannot be made with a 1.5875 mm inside wall here": a plate
    with one 1/4 in hole, opened at the bottom, units hunt), and shelled the same part made
    in place."""
    if not any(not face.Placement.isIdentity() for face in solid.Faces):
        return None
    try:
        import Part

        made, chosen = [], []
        for index, face in enumerate(solid.Faces):
            copy = face.copy()
            place = copy.Placement
            if not place.isIdentity():
                copy.Placement = place.__class__()
                copy.transformShape(place.toMatrix(), True)
            made.append(copy)
            if any(face.isSame(f) for f in faces):
                chosen.append(index)
        if len(chosen) != len(faces):
            return None
        part = Part.Solid(Part.Shell(made))
        if len(part.Faces) != len(made) or not part.isValid():
            return None
        if abs(part.Volume - solid.Volume) > 1e-6 * max(1.0, solid.Volume):
            return None
        return part, [part.Faces[i] for i in chosen]
    except Exception:
        return None


def _sound(result, solid, offset):
    """True when `result` is a closed, valid solid inside the part's box (grown by an outside
    wall). Closed and the box first: isValid() can crash on open shells (see _check)."""
    try:
        if not result.Solids or not _closed(result):
            return False
        if not _within(result, solid, max(offset, 0.0)):
            return False
        return _valid(result)
    except Exception:
        return False


def _valid(shape):
    """shape.isValid(), remembered for the last ones: a wall is looked at when it is made and as the whole
    (a second each time for 90 smooth faces). Only for closed shapes: see _check."""
    for known, answer in _VALID:
        if known.isSame(shape):
            return answer
    # A solid has one shell round it and the others round its hollows, turned inward. OpenCASCADE's wall sometimes has
    # torn pieces beside the part, turned outward as it is: never valid, and its check of them crashed FreeCAD.
    shells = shape.Shells
    pieces = len(shells) > 1 and sum(shell.Volume > 0 for shell in shells) > len(shape.Solids)
    answer = not pieces and not _through_its_tip(shape) and shape.isValid()
    _VALID.insert(0, (shape, answer))
    del _VALID[3:]
    return answer


def _through_its_tip(shape):
    """Does a cone of `shape` go on past its tip and get wider again? The inside of a tapered post thinner than two walls
    at its foot ends in the post; OpenCASCADE let its cone run on through the floor as a needle, and called that valid
    (random parts, 2026-12-31)."""
    for face in shape.Faces:
        cone = face.Surface
        if cone.TypeId != "Part::GeomCone":
            continue
        tip = -cone.Radius / math.sin(cone.SemiAngle)
        _u0, _u1, low, high = face.ParameterRange
        if low + 1e-4 < tip < high - 1e-4:
            return True
    return False


_VALID = []  # [(a shape, is it valid)], newest first


# -- the walls cut out of the part (when OpenCASCADE's thick solid gives up) ----------------
# An inside wall of thickness t with flat faces taken away is the part minus its inside: the
# part shrunk by t (every face moved in), and over each opening the slab between that face
# moved in and the face itself. That is exactly the thick solid when every edge round an
# opening meets a face that stays either smoothly (a round: its moved edge lies straight
# under the edge) or square and outward (a side wall: its moved face rises straight to the
# opening). Elsewhere (a slanted or inside corner at the opening, two openings that meet, a
# curved opening) it is not, and the part is left to OpenCASCADE alone.
RIM_PARALLEL = 1e-6  # |cos| of the angle between a side wall and the opening's normal
RIM_ALONG = (0.1, 0.5, 0.9)  # where along an opening's edge the faces are compared
RIM_ABOVE = 0.01  # mm: the slab over an opening reaches this far past it (into the air)


def _plane_normal(face):
    """The outward unit normal of a flat face, or None for any other face."""
    try:
        if face.Surface.__class__.__name__ != "Plane":
            return None
        u0, u1, v0, v1 = face.ParameterRange
        normal = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        if normal.Length <= 0:
            return None
        normal.normalize()
        return normal
    except Exception:
        return None


def _concave(solid, face, other, point, edge=None, normal_at=_normal_at):
    """True when the part's material wraps round the edge between `face` and `other` at
    `point` (an inside corner); False for an outside corner. From `point`, the direction
    into `face` (across the edge) leans out of `other` at an outside corner and into the air
    beside `other` at an inside one: the sign of its dot product with `other`'s normal.
    `edge` as `face.Edges` gives it: the face lies on its left (seen with the outward normal
    up), so its orientation tells which way is into the face. (A probe point's distance to the
    face told it before: 8 ms on a face of 1,100 edges, and the Shell dialog of such a plate
    asked thousands of times, minutes without an answer.)"""
    try:
        if edge is None:
            return True  # (not known: not exact)
        a, b = normal_at(face, point), normal_at(other, point)
        into = a.cross(edge.tangentAt(_param(edge, point)))
        if into.Length < 1e-12:
            return True
        into.normalize()
        if edge.Orientation == "Reversed":
            into = into * -1.0
        return into.dot(b) > 1e-9
    except Exception:
        return True  # (not known: not exact)


def _vertex(point):
    import Part

    return Part.Vertex(point)


def _param(edge, point):
    try:
        return edge.Curve.parameter(point)
    except Exception:
        return (edge.FirstParameter + edge.LastParameter) / 2.0


def _sharp_edges(solid, concave):
    """True when `solid` has an edge between two faces that is not smooth and is an inside
    corner (`concave`) or an outside one (not `concave`)."""
    around = {}
    normal_at = _Normals()
    for face in solid.Faces:
        for edge in face.Edges:
            around.setdefault(edge.hashCode(), []).append((face, edge))
    for found in around.values():
        for i, (face, edge) in enumerate(found):
            for other, other_edge in found[i + 1 :]:
                if face.isSame(other) or not edge.isSame(other_edge):
                    continue
                if edge_kind.is_degenerate(edge) or smooth_edge(face, other, edge, normal_at):
                    continue
                mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                if _concave(solid, face, other, mid, edge, normal_at) == concave:
                    return True
    return False


def _rim_exact(solid, faces):
    """{opening index: outward normal} when cutting the inside out of `solid` is exactly its
    shell with `faces` taken away (see above), else None."""
    normals = []
    for face in faces:
        normal = _plane_normal(face)
        if normal is None:
            return None
        normals.append(normal)
    removed = _by_hash(faces)
    around = _around(solid)
    normal_at = _Normals()
    for face, normal in zip(faces, normals):
        for edge in face.Edges:
            if edge_kind.is_degenerate(edge):
                continue
            neighbours = _beside(around, face, edge)
            if len(neighbours) != 1 or _known(neighbours[0], removed):
                return None  # two openings meet, or a seam: not exact
            other = neighbours[0]
            t0, t1 = edge.FirstParameter, edge.LastParameter
            for k in RIM_ALONG:
                point = edge.valueAt(t0 + (t1 - t0) * k)
                try:
                    side = normal_at(other, point)
                except Exception:
                    return None
                if side.getAngle(normal) < SMOOTH:
                    continue  # a round meets the opening smoothly
                if abs(side.dot(normal)) > RIM_PARALLEL:
                    return None  # a slanted face at the opening
                if _concave(solid, face, other, point, edge, normal_at):
                    return None  # an inside corner at the opening
    return normals


def _rim(solid, faces, offset, join):
    """The inside wall (`offset` < 0) of `solid` with `faces` taken away, made as the part
    minus its inside (see above), checked; None where that is not exact or not built."""
    if offset >= 0 or not faces:
        return None
    try:
        normals = _rim_exact(solid, faces)
        if normals is None:
            return None
        inner = None
        joins = [join]
        if join == 2 and not _sharp_edges(solid, concave=True):
            # Moved in, outside corners overlap and inside ones open up: with no inside corner
            # the rounded join (which OpenCASCADE builds more often) is the same solid.
            joins.append(0)
        for j in joins:
            try:
                inner = _kernel_offset(solid, offset, j)
            except Exception:
                inner = None
            if inner is not None and _sound(inner, solid, 0.0) and len(inner.Solids) == 1:
                break
            inner = None
        if inner is None:
            return None
        return _opened(solid, faces, normals, inner.Solids[0], offset)
    except Exception:
        return None


def _opened(solid, faces, normals, inner, offset, loose=None):
    """`solid` without its inside `inner` (`offset` < 0), which goes on through the openings `faces`: checked, or None.
    `loose`: a list that gets the number of pieces when it falls into several."""
    try:
        depth = -offset
        slabs = []
        for face, normal in zip(faces, normals):
            found = []
            for low in inner.Faces:
                low_normal = _plane_normal(low)
                if low_normal is None or low_normal.getAngle(normal) > 1e-6:
                    continue
                gap = (face.CenterOfMass - low.CenterOfMass).dot(normal)
                if abs(gap - depth) > 1e-5:
                    continue
                if face.distToShape(_moved(low.CenterOfMass, normal, depth))[0] > 1e-5:
                    continue
                found.append(low.extrude(normal * (depth + RIM_ABOVE)))
            if not found:
                return None
            slabs.extend(found)
        inside = inner
        for slab in slabs:
            inside = inside.fuse(slab)
        result = solid.cut(inside)
        if result is None or result.isNull() or len(result.Solids) != 1:
            if loose is not None and result and min((one.Volume for one in result.Solids), default=0.0) > SMALLEST_PIECE * solid.Volume:
                loose.append(len(result.Solids))
            return None
        result = result.Solids[0]
        if not _sound(result, solid, 0.0) or _unchanged(solid, result):
            return None
        if misplaced(solid, _kept(solid, faces), result, offset, False, faces) is not None:
            return None
        return result
    except Exception:
        return None


def _moved(point, normal, depth):
    import Part

    return Part.Vertex(point + normal * depth)


def _offset(solid, offset, join, what, first=False):
    if offset < 0 and _small_rounds(solid, [], -offset):
        # (rounds no larger than the wall: the inside of the part without them; see
        # _without_rounds)
        plain = _plain(solid, -offset)
        if plain is not None:
            return _offset(plain, offset, join, what, first)
    _refuse_collapse(solid.Faces, offset, what)  # (before OpenCASCADE: see collapse)
    try:
        return _offset_kernel(solid, offset, join, what)
    except Unshelled:
        raise
    except ShellError:
        if first:
            raise
        # where OpenCASCADE gives up: sharp outside corners over rounds, or an inside just
        # under the rounds' size (see _sharp_outward, _inward_rerounded)
        if offset > 0 and join == 2:
            other = _sharp_outward(solid, offset)
        elif offset < 0:
            other = _inward_rerounded(solid, -offset)
        else:
            other = None
        if other is None and offset < 0:
            from . import shell_between

            other = shell_between.inside(solid, -offset)
        if other is None:
            other = _by_splitting(solid, [], offset, join)
        if other is None:
            raise
        if offset < 0 and thin_spot(solid, list(solid.Faces), [], other, -offset) is not None:
            raise
        return other


def _offset_kernel(solid, offset, join, what):
    if join == 2 and offset < 0 and _curved(solid) and not _sharp_edges(solid, concave=True):
        # Moved in with no inside corner, the rounded join is the same solid. OpenCASCADE builds it on
        # free-form faces; the sharp one gives up there, or comes back wrong and "valid": a finished form
        # with a flat bottom lost a fifth of its walls (2026-12-23).
        join = 0
    try:
        result = _kernel_offset(solid, offset, join)
    except Exception:
        raise ShellError(too_thick(what, abs(offset)))
    if result is None or result.isNull() or not result.Solids:
        raise ShellError(too_thick(what, abs(offset)))
    if offset < 0 and not _in_its_box(result, solid):
        # before isValid(): see _check()
        raise ShellError(too_thick(what, abs(offset)))
    if not _closed(result) or not _valid(result) or result.Volume <= TOL:
        raise ShellError(too_thick(what, abs(offset)))
    if _unchanged(solid, result):
        raise Unshelled(too_thick(what, abs(offset)))
    if thin_spot(solid, list(solid.Faces), [], result, abs(offset)) is not None:
        raise ShellError(too_thick(what, abs(offset)))  # turned inside out (a round part)
    if misplaced(solid, list(solid.Faces), result, offset, True) is not None:
        raise ShellError(too_thick(what, abs(offset)))  # (a part of the inside left solid)
    return result.Solids[0]


SMOOTH_MANY = 12  # free-form faces from which on a part's skin is moved in before anything else is tried


def _spline(face):
    try:
        return face.Surface.TypeId == "Part::GeomBSplineSurface"
    except Exception:  # (FreeCAD knows no name for some surfaces of imported parts)
        return False


def _smooth_faces(solid):
    return sum(map(_spline, solid.Faces))


def _curved(solid):
    """Has `solid` a free-form face?"""
    return any(map(_spline, solid.Faces))


def _hollow(outer, inner):
    """`outer` with the space `inner`, which lies all inside it (measured before), as a cut makes it with the
    same names for its faces: but nothing is intersected, which took eight seconds between the 42 smooth
    faces of a knob and those of its inside."""
    import Part

    if len(outer.Solids) != 1 or len(inner.Solids) != 1:
        return outer.cut(inner)
    outer, inner = outer.Solids[0], inner.Solids[0]
    made = Part.Solid(Part.Compound(list(outer.Shells) + [s.reversed() for s in inner.Shells]))
    if shape_checks.volume(made) <= 0 or shape_checks.grown(outer, made) >= 0:
        return outer.cut(inner)
    made.mapSubElement([outer, inner])
    return made


def _kept(solid, faces):
    """The faces of `solid` that stay: all but `faces` (the ones taken away)."""
    return [f for f in solid.Faces if not any(f.isSame(r) for r in faces)]


def _taken(face, faces):
    return any(face.isSame(f) for f in faces)


def _by_hash(elements):
    found = {}
    for element in elements:
        found.setdefault(element.hashCode(), []).append(element)
    return found


def _known(element, by_hash):
    return any(element.isSame(o) for o in by_hash.get(element.hashCode(), ()))


def _spots(solid, wall):
    """(point, tolerance) at the corners of `wall` and along its edges that are not the
    part's own (OpenCASCADE keeps the faces that stay, and their edges and corners, as they
    were: those are on the part's surface)."""
    old_corners, old_edges = _by_hash(solid.Vertexes), _by_hash(solid.Edges)
    spots = [(v.Point, v.Tolerance) for v in wall.Vertexes if not _known(v, old_corners)]
    edges = wall.Edges
    curve = CURVE_SPOTS if len(edges) <= MANY_EDGES else CURVE_SPOTS[::2]
    for edge in edges:
        if edge_kind.is_degenerate(edge) or _known(edge, old_edges):
            continue
        along = (0.5,) if edge_kind.is_line(edge) else curve
        try:
            t0, t1 = edge.FirstParameter, edge.LastParameter
            spots.extend((edge.valueAt(t0 + (t1 - t0) * k), edge.Tolerance) for k in along)
        except Exception:
            continue
    return spots


def _padded_box(face):
    """(xmin, ymin, zmin, xmax, ymax, zmax) around `face`, sure to hold all of it: FreeCAD's
    quick box (the exact one took most of a Both shell's time, 2026-12-16), made bigger by
    what a box from the display triangles can lack (a 28.5 degree step on a circle falls
    3 % of its radius short; 10 % of the box is added) and by the face's tolerance. Only a
    filter: a face it keeps is measured exactly."""
    try:
        b = face.BoundBox
        pad = 0.1 * b.DiagonalLength + face.Tolerance + 1e-3
    except Exception:
        return None
    return (b.XMin - pad, b.YMin - pad, b.ZMin - pad, b.XMax + pad, b.YMax + pad, b.ZMax + pad)


def _lower_bound(face):
    """point -> a distance `face` cannot be nearer than: the distance to its whole plane,
    cylinder or sphere (cheap, where measuring the face itself is not: a plate's face with
    100 holes); None for other surfaces (the box decides)."""
    try:
        surface = face.Surface
        kind = surface.__class__.__name__
        if kind == "Plane":
            origin, normal = surface.Position, surface.Axis
            return lambda p: abs((p - origin).dot(normal))
        if kind == "Cylinder":
            centre, axis, radius = surface.Center, surface.Axis, surface.Radius

            def cylinder(p):
                v = p - centre
                along = v.dot(axis)
                return abs(math.sqrt(max(v.dot(v) - along * along, 0.0)) - radius)

            return cylinder
        if kind == "Sphere":
            centre, radius = surface.Center, surface.Radius
            return lambda p: abs((p - centre).Length - radius)
    except Exception:
        pass
    return None


def _on_surface(surface, point, tol):
    try:
        u, v = surface.parameter(point)
        return (surface.value(u, v) - point).Length <= tol
    except Exception:
        return False


LOOSE = 1e-5  # mm


def _free_form(solid, faces, offset):
    """The thick solid of a part with free-form faces (a finished Form cut open). With no inside corner
    the rounded join gives the same solid as the sharp one, moved in, and takes half a second where that
    one takes nine; and where two such walls run on into each other, OpenCASCADE finds the line between
    them to a hundredth of a micrometre (LOOSE), not to TOL: there it gave up on every thickness.
    Measured like the other ways. None: not such a part, or not built."""
    if offset >= 0:
        return None
    try:
        kept = _kept(solid, faces)
        if not any(f.Surface.TypeId == "Part::GeomBSplineSurface" for f in kept):
            return None
        if _sharp_edges(solid, concave=True):
            return None
    except Exception:
        return None
    for within in (TOL, LOOSE):
        try:
            result = kernel_offset.thickness(solid, faces, offset, within, False, False, 0, 0)
            if (
                len(result.Solids) == 1
                and _sound(result, solid, offset)
                and not _unchanged(solid, result)
                and misplaced(solid, kept, result, offset, False, faces) is None
                and thin_spot(solid, kept, faces, result, -offset) is None
            ):
                return result
        except Exception:
            continue
    return None


def _past(solid, faces, offset):
    """The inside wall of a part with free-form faces that lean at the opening (shell_past), measured like
    the other ways. None: not such a part, or not built."""
    if offset >= 0 or not faces or not _curved(solid):
        return None
    from . import shell_past

    kept = _kept(solid, faces)
    try:
        result = shell_past.walls(solid, kept, faces, -offset)
        if result is None or not _sound(result, solid, offset) or _unchanged(solid, result):
            return None
        if misplaced(solid, kept, result, offset, False, faces) is not None:
            return None
        return result if thin_spot(solid, kept, faces, result, -offset) is None else None
    except Exception:
        return None


def _skin(solid, faces, offset):
    """The inside wall of a part with free-form faces (a finished Form): its skin without the
    openings moved in, the gap at the rims closed. OpenCASCADE's thick solid of the whole part
    gives up on such faces (they run on into each other smoothly, where it looks for a line to
    trim them at) or turns the inside out; its skin alone goes well, in half a second. Only
    where the walls stand square or smooth at the openings (_rim_exact: else the rims would
    slant), and measured like the other ways. None: not such a part, or not built."""
    if offset >= 0 or not faces:
        return None
    for known, gone, wall, result in _SKINS:
        if known.isSame(solid) and wall == offset and len(gone) == len(faces):
            if all(a.isSame(b) for a, b in zip(gone, faces)):
                return None if result is FOLDED else result
    result = _skin_made(solid, faces, offset)
    _SKINS.insert(0, (solid, list(faces), offset, result))
    del _SKINS[2:]
    return None if result is FOLDED else result


def _skin_folds(solid, offset):
    """Did _skin, asked last, find that the wall folds over itself?"""
    return bool(_SKINS) and _SKINS[0][0].isSame(solid) and _SKINS[0][2:] == (offset, FOLDED)


FOLDED = "folded"
_SKINS = []  # [(a part, the faces taken away, the wall, what _skin said)]: asked for by two in a row


def _skin_made(solid, faces, offset):
    try:
        import Part

        kept = _kept(solid, faces)
        if not any(f.Surface.TypeId == "Part::GeomBSplineSurface" for f in kept):
            return None
        if _rim_exact(solid, faces) is None:
            return None
        result = kernel_offset.offset(Part.Shell(kept), offset, TOL, False, False, 0, 0, True)
        if len(result.Solids) != 1 or not _sound(result, solid, offset):
            return None
        result = result.Solids[0]
        if _unchanged(solid, result) or shape_checks.grown(solid, result) >= 0:
            return None
        from . import form_shell

        if form_shell.folds_over(result):  # (before it is measured: that took 43 s on a bottle with a handle)
            return FOLDED
        if misplaced(solid, kept, result, offset, False, faces) is not None:
            return None
        if thin_spot(solid, kept, faces, result, -offset) is not None:
            return None
        return result
    except Exception:
        return None


def thin_spot(solid, kept, removed, wall, thickness):
    """Where `wall` is thinner than `thickness`: (point, its distance to the part's surface),
    or None. `wall` is the shell (or one of its walls, or the offset solid of a hollow body)
    made from `solid` with the faces `removed` taken away; `kept` are its other faces.

    OpenCASCADE offsets a round face by more than its radius through its centre and out the
    other side, and calls the result valid (2026-12-16): a 12 mm inside wall in a cup of
    radius 10 came back as a hole of radius 2 (side walls 8 mm thick), and so on up to 20 mm;
    the dialog held 30 typed at 19.99 mm (a 0.01 mm side wall) and the AI built 12 mm. Every
    new corner and edge of a wall as thick as asked is on the part's surface, on an opening
    (the surface of a removed face: the rims) or at least `thickness` from the surface (sharp
    corners further); one nearer than that is in a wall turned inside out."""
    for known in _MEASURED:
        if known[0].isSame(solid) and known[1].isSame(wall) and known[2:4] == (thickness, len(removed)):
            return known[4]
    found = _thin_spot(solid, kept, removed, wall, thickness)
    _MEASURED.insert(0, (solid, wall, thickness, len(removed), found))
    del _MEASURED[2:]
    return found


_MEASURED = []  # the last answers of thin_spot (one wall is asked about when made and when checked)


def _thin_spot(solid, kept, removed, wall, thickness):
    import Part

    spots = _spots(solid, wall)
    if not spots:
        return None
    around = near_faces.Near(kept, _padded_box)
    bounds = [_lower_bound(face) for face in around.faces]
    openings = []
    for face in removed:
        try:
            openings.append(face.Surface)
        except Exception:
            pass
    rims = None  # (made when first needed)
    for point, tol in spots:
        touch = ON_SURFACE + 2.0 * tol
        limit = thickness - touch
        if limit <= touch:
            continue  # (a wall about as thin as the point's own tolerance: nothing to tell)
        far = around.bounds(point)
        # (distance to its box, face): the faces that may be nearer than limit
        near = [(far[i], around.faces[i]) for i in np.nonzero(far < limit)[0].tolist()
                if bounds[i] is None or bounds[i](point) < limit]  # fmt: skip
        if not near or any(_on_surface(s, point, touch) for s in openings):
            continue
        near.sort(key=lambda item: item[0])
        vertex = Part.Vertex(point)
        nearest = None
        for _d2, face in near:
            try:
                d = face.distToShape(vertex)[0]
            except Exception:
                nearest = None  # (not measured: maybe on that face; never a reason to refuse)
                break
            nearest = d if nearest is None else min(nearest, d)
            if nearest <= touch:
                break  # on the surface
        if nearest is not None and touch < nearest < limit:
            if rims is None:
                rims = _rim_edges(removed)
            if rims is not None and _at_rim(rims, vertex, nearest + touch):
                continue  # on the rim of an opening that a round meets smoothly
            return point, nearest
    return None


def _rim_edges(removed):
    """The edges round the openings, as one shape (None: no opening)."""
    import Part

    edges = [e for face in removed for e in face.Edges if not edge_kind.is_degenerate(e)]
    return Part.Compound(edges) if edges else None


def _at_rim(rims, vertex, within):
    """True when `vertex` is no further than `within` from an opening's edge: it is on the
    wall's rim, which runs from that edge into the part (where a round meets the opening
    smoothly the rim stands across the wall, not in the opening's plane), not in a wall too
    thin."""
    try:
        return rims.distToShape(vertex)[0] <= within
    except Exception:
        return False


def _closed(shape):
    """True when every shell of every solid of `shape` is closed (a valid solid's are). Asked
    before isValid(), which crashed FreeCAD (segfault in BRepCheck_Solid) on the solids with
    an open shell that some walls far too thick give (see _check)."""
    try:
        return all(shell.isClosed() for solid in shape.Solids for shell in solid.Shells)
    except Exception:
        return False


def _box(shape):
    """The exact bounding box. shape.BoundBox comes from the display triangles once the
    part has been drawn: a round part's box is then a little too small (a cylinder of
    radius 10 measured 9.997), and a 1 mm cup wall looked like "sticking out of the part"
    (it was refused as too thick). Remembered for the last shapes: measuring free-form faces takes
    a second, and every try at a wall asks for the part's again. Where the exact one cannot be had (a round as large as
    the wall is thick, moved in: OpenCASCADE finds no direction there, after a tenth of a second), FreeCAD's own is
    remembered: it was looked for five times in one try."""
    for known, box in _BOXES:
        if known.isSame(shape):
            return box
    try:
        box = shape.optimalBoundingBox(False, False)
    except Exception:
        box = shape.BoundBox
    _BOXES.insert(0, (shape, box))
    del _BOXES[4:]
    return box


_BOXES = []  # [(a shape, its exact box)], newest first


def _inside_box(inner, outer, margin):
    tol = margin + 1e-6 * max(1.0, outer.DiagonalLength)
    return (
        inner.XMin >= outer.XMin - tol
        and inner.YMin >= outer.YMin - tol
        and inner.ZMin >= outer.ZMin - tol
        and inner.XMax <= outer.XMax + tol
        and inner.YMax <= outer.YMax + tol
        and inner.ZMax <= outer.ZMax + tol
    )


def _within(result, solid, outside, solid_box=None):
    """True when `result` lies in the part's box grown by its outside wall. A corner sharper
    than square reaches further out than the wall is thick (a tapered box's or a cone's foot
    1.5 mm outside: 1.76 mm; its rim too, cut flush with an opening): with the plain box no
    tapered part got an outside wall with sharp corners, at any thickness."""
    if _plainly_within(result, solid, outside):
        return True
    around = solid_box or _box(solid)
    if _surely_within(result, solid, around, outside):
        return True
    box = _box(result)
    if _inside_box(box, around, outside):
        return True
    if outside <= 0 and shape_checks.volume(result) > shape_checks.volume(solid) * (1 - 1e-6):
        # Too large, and nothing was taken away. A wall just thicker than a round pipe's radius turns what is in it inside
        # out: "valid", and its triangles (_drawn_within) never came to an end: the window stood still for good.
        return False
    if _drawn_within(result, box, around, outside):
        return True
    # (half as much again: between curved faces a corner runs on further than the faces'
    # directions at the corner itself say, a horn left by a round bite: 2.65 mm for 2.50)
    return outside > 0 and _inside_box(box, around, outside * 1.5 * _corner_reach(solid))


def _in_its_box(inner, solid):
    """True when `inner`, the part moved in, lies in the part's box."""
    if _plainly_within(inner, solid, 0.0):
        return True
    around = _box(solid)
    return _surely_within(inner, solid, around, 0.0) or _inside_box(_box(inner), around, 0.0)


def _surely_within(result, solid, around, grow):
    """True when boxes sure to hold the result's new faces lie in the part's box `around`: then its exact box does
    too, and the kernel need not measure it (it was asked to twice and more for each thickness that the search for
    the thickest one tries). False says nothing."""
    try:
        old = _by_hash(solid.Faces)
        new = [f for f in result.Faces if not _known(f, old)]
        if not new or not all(map(_surely_boxed, new)):
            return False
        import Part

        # (without their triangles: a drawn face's box is that of its triangles, smaller than a round face)
        box = Part.Compound(new).copy(False).BoundBox
        return box.isValid() and _inside_box(box, around, grow)
    except Exception:
        return False


BOXED_FACES = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid", "BSplineSurface", "BezierSurface")


def _surely_boxed(face):
    """True when OpenCASCADE's quick box of `face` holds all of it: that of an offset surface or of one swept along
    a curve is made from places on it, and may be a little small."""
    kind = type(face.Surface).__name__
    if kind not in BOXED_FACES:
        return False
    return kind != "Plane" or all(  # (a flat face's box is that of its edges)
        edge_kind.curve_name(e) in edge_kind.KINDS or edge_kind.is_degenerate(e) for e in face.Edges
    )


def _plainly_within(result, solid, grow):
    """True when a quick look is enough on a part with free-form faces: 50 places on each of the result's new
    faces lie in the box of such places on the part. (The exact boxes of 90 smooth faces took ten seconds of a
    bottle's shell, its walls a third of one.)"""
    try:
        if not _curved(solid):
            return False
        old = _by_hash(solid.Faces)
        new = [f for f in result.Faces if not _known(f, old)]
        around = next((box for known, box in _SMALL if known.isSame(solid)), None)
        if around is None:
            around = _small_box(solid.Faces)
            _SMALL.insert(0, (solid, around))
            del _SMALL[2:]
        return bool(new) and _inside_box(_small_box(new), around, grow + 1e-4 * around.DiagonalLength)
    except Exception:
        return False


def _small_box(faces):
    """The box of places on `faces`: a little smaller than their own."""
    import FreeCAD as App

    def of(face):
        box = App.BoundBox()
        for edge in face.Edges:
            if not edge_kind.is_degenerate(edge):
                for point in edge.discretize(9):
                    box.add(point)
        if not flat_faces.flat(face):
            u0, u1, v0, v1 = face.ParameterRange
            for i in range(1, 8):
                for j in range(1, 8):
                    u, v = u0 + (u1 - u0) * i / 8.0, v0 + (v1 - v0) * j / 8.0
                    if face.isPartOfDomain(u, v):
                        box.add(face.valueAt(u, v))
        return box

    box = App.BoundBox()
    for face in faces:
        box.add(face_facts.kept(face, "small box", lambda face=face: of(face)))  # no-tr
    return box


_SMALL = []  # [(a part, its _small_box)], newest first
DRAWN_FINE = 0.01  # mm: how close the triangles measured keep to the surfaces
DRAWN_EXCESS = 0.1  # of the part's diagonal: a box further out than this is not looked at again


def _drawn_within(result, box, around, outside):
    """The box check again on points that lie on `result` itself, when its box is only a little
    too large. A twisted wall moved in is an offset spline surface trimmed along a slanted edge,
    and OpenCASCADE's "exact" box takes in the surface beyond that edge: a twisted vase's shell
    reached 0.93 mm above its rim, where nothing is, and was refused at every thickness."""
    if not _inside_box(box, around, outside + DRAWN_EXCESS * around.DiagonalLength):
        return False
    try:
        return _inside_box(_drawn_box(result), around, outside + DRAWN_FINE)
    except Exception:
        return False


_DRAWN = []  # [(shape, its _drawn_box)]: the last ones (one wall is asked about several times)
DRAWN_KEPT = 4


def _drawn_box(shape):
    """The box round points that lie on `shape` (its triangles' corners, fine ones)."""
    import FreeCAD as App

    for known, box in _DRAWN:
        if known.isSame(shape):
            return box
    box = App.BoundBox()
    # (a copy: the triangles stay in a shape, and its BoundBox is then theirs)
    for point in shape.copy().tessellate(DRAWN_FINE)[0]:
        box.add(point)
    if not box.isValid():
        raise ValueError("nothing drawn")  # no-tr
    _DRAWN.insert(0, (shape, box))
    del _DRAWN[DRAWN_KEPT:]
    return box


REACH_MOST = 20.0  # (two faces that meet at under 6 degrees: no real part's foot)


def _corner_reach(solid):
    """How much further than a wall's thickness its sharp corners can reach outside `solid`:
    the longest way from a corner, or a place on an edge, to the point one thickness off
    every face there."""
    most = 1.0
    corners = {}  # vertex hash -> (point, [normals])
    for faces in _around(solid).values():
        edge = faces[0][2]
        if len(faces) < 2 or edge_kind.is_degenerate(edge):
            continue
        first, last = edge.FirstParameter, edge.LastParameter
        for k in (0.0, 0.25, 0.5, 0.75, 1.0):
            point = edge.valueAt(first + (last - first) * k)
            try:
                a, b = _normal_at(faces[0][1], point), _normal_at(faces[1][1], point)
            except Exception:
                continue
            most = max(most, _reach([a, b]))
            if k in (0.0, 1.0):
                key = tuple(round(c, 5) for c in point)
                found = corners.setdefault(key, [])
                for normal in (a, b):
                    if all(normal.getAngle(n) > SMOOTH for n in found):
                        found.append(normal)
    for normals in corners.values():
        for i, a in enumerate(normals):
            for j, b in enumerate(normals[:i]):
                for c in normals[:j]:
                    most = max(most, _reach([a, b, c]))
    return most


def _reach(normals):
    """The length of the way that goes 1 along each of 2 or 3 unit `normals` (at most
    REACH_MOST)."""
    a, b = normals[0], normals[1]
    if len(normals) == 2:
        both = 1.0 + a.dot(b)
        way = (a + b) * (1.0 / both) if both > 1e-9 else None
    else:
        c = normals[2]
        volume = a.dot(b.cross(c))
        if abs(volume) < 1e-6:
            return 1.0  # (three faces round one direction: no corner of their own)
        way = (b.cross(c) + c.cross(a) + a.cross(b)) * (1.0 / volume)
    return REACH_MOST if way is None else min(REACH_MOST, way.Length)


def solid_of(shape):
    """The one solid a shell is made from, or raises ShellError."""
    if shape is None or shape.isNull() or not shape.Solids:
        raise ShellError(tr("Make a solid first (Create Sketch, then Extrude)."))
    if len(shape.Solids) > 1:
        raise ShellError(
            tr("Shell works on a body made of one solid; this one has {count}.", count=len(shape.Solids))
        )
    return shape if shape.ShapeType == "Solid" else shape.Solids[0]


def _tagged(shapes, tags):
    """Give the two walls that are joined their own tags. Both come from the same solid
    with the same history, so without it FreeCAD's naming had to tell their faces apart
    by an index that changed with every thickness: a later step (a Press Pull on the
    outside wall, a sketch on it) lost its face whenever the shell was edited."""
    if not tags:
        return
    for shape, tag in zip(shapes, tags):
        if not 0 < int(tag) <= TAG_MAX:
            continue  # FreeCAD would fail the whole step on a tag it cannot hold
        try:
            shape.Tag = int(tag)
        except Exception:
            pass


def wall_tags(feature):
    """The tags build() gives the walls of `feature` (stable: saved with the design)."""
    try:
        ident = int(feature.ID)
    except Exception:
        return None
    tags = (TAG_BASE + 2 * ident, TAG_BASE + 2 * ident + 1)
    return tags if tags[1] <= TAG_MAX else None


_SOUND_WALLS = []  # [(part, inside, outside, volume)]: walls build() measured, newest first
SOUND_KEPT = 4


def known_sound(shape, inside, outside, volume):
    """True when build() has just made and measured the wall of this volume on this part: the
    Thickness step computed right after it is the same solid, not measured again (2.5 s on a
    twisted vase, for every value shown)."""
    return any(
        part.isSame(shape)
        and abs(ins - inside) < 1e-9
        and abs(out - outside) < 1e-9
        and abs(vol - volume) <= 1e-7 * max(1.0, vol)
        for part, ins, out, vol in _SOUND_WALLS
    )


_REFUSED = []  # [[build()'s key, the ShellError, the one that says why or None]], newest first: a dialog asks
REFUSED_KEPT = 16  # again for the reason, and when its search ends


def _refusal(refused, shape, names, opts, explain):
    """The ShellError to raise for a wall that cannot be made."""
    _key, said, why = refused
    if explain and why is None:
        try:
            _look_into(said, shape, names, opts)
            why = said
        except ShellError as better:
            why = _again(better)
        refused[2] = why
    return _again(why if explain else said)


def _again(refusal):
    """Another one like it: one that was raised holds the shapes of all it went through."""
    out = type(refusal)(*refusal.args)
    out.checked = getattr(refusal, "checked", False)
    return out


def build(shape, names, options, tags=None, explain=True):
    """The shelled shape of `shape` (not refined), with faces `names` taken away (none:
    hollow). Checked: raises ShellError with a plain-language reason. `tags`: see
    _tagged() (the feature passes its own; trials do not need them). `explain` False: a
    refusal is not looked into (is it Rounded that works, does any thickness work: up to
    three more builds), for a caller that only asks whether the wall can be built. The walls
    accepted and refused are the same, only the words of a refusal differ."""
    opts = with_defaults(options)
    inside, outside = thicknesses(opts)
    # (two walls joined carry the step's tags: _tagged)
    key = _key(shape, names, opts, tags if inside > 0 and outside > 0 else None)
    if key == _BUILT.get("key"):
        return _BUILT["walls"]
    refused = _refused(key)
    if refused is not None:
        raise _refusal(refused, shape, names, opts, explain)
    _SAID["note"] = ""
    late = _after_form(shape)
    try:
        walls = _built(shape, names, opts, inside, outside, tags)
    except FormFolds:
        raise
    except ShellError as exc:
        # (the reasons and the thickest wall were looked for for a minute, and the one thing that helps
        # was not said)
        if late and inside + outside > 0:
            raise FormFolds(_form_late(inside, outside))
        refused = [key, _again(exc), None]
        if not late:
            _REFUSED.insert(0, refused)
            del _REFUSED[REFUSED_KEPT:]
        raise _refusal(refused, shape, names, opts, explain and not late)
    _lasting(walls)
    _BUILT.update(key=key, walls=walls, note=_SAID["note"])
    return walls


GAP_PLACES = 24  # in each piece of an edge's curve: they get shorter towards its ends, and there the gaps are


def _lasting(shape):
    """The edges' and corners' tolerances as wide as their gaps, and a thousandth wider. OpenCASCADE's offset
    measures the gap between an edge and its line on a face in few places (0.0000026 mm written, 0.000024
    there: its check of a part for booleans finds fault), and writes exactly that: a saved file keeps eleven
    digits of it, and a sound knob was a faulty part (isValid False) once its design was closed and opened.
    Off its moved faces, those of the least size (1e-7) are no measured gaps."""
    try:
        for face in shape.Faces:
            surface = face.Surface
            moved = surface.TypeId == "Part::GeomOffsetSurface"
            for edge in face.Edges:
                size = edge.Tolerance
                found = face.curveOnSurface(edge) if moved or size > 1.5e-7 else None
                if found is None:
                    continue
                line, first, last = found[0], found[-2], found[-1]
                curve, gap = edge.Curve, 0.0
                knots = curve.getKnots() if hasattr(curve, "getKnots") else ()
                ends = [first, *(t for t in knots if first < t < last), last]
                for t in [a + (b - a) * k / GAP_PLACES for a, b in zip(ends, ends[1:]) for k in range(GAP_PLACES + 1)]:
                    at = line.value(t)
                    gap = max(gap, (surface.value(at.x, at.y) - edge.valueAt(t)).Length)
                if max(size, 1e-7) < 1.1 * gap < 1e-3:  # (a wider one is no small fault to be written over)
                    for part in [edge] + edge.Vertexes:
                        part.limitTolerance(max(part.Tolerance, 1.1 * gap))
    except Exception as exc:
        from . import warn

        warn("the gaps along the shell's edges were not measured: %s" % exc)
    for part in shape.Edges + shape.Vertexes:
        size = part.Tolerance
        if size > 1.5e-7:
            part.limitTolerance(size * 1.001)


# The shell built last: the try before the step is changed, the step's own computing and the
# recompute after it asked for the same walls three times (2026-12-22).
_BUILT = {}
_SAID = {"note": ""}  # what a person should know about the walls being made (form_shell: not quite even)


def _built(shape, names, opts, inside, outside, tags):
    if opts["direction"] in ("inside", "both") and inside <= 0:
        raise ShellError(tr("The inside thickness must be more than 0 mm."))
    if opts["direction"] in ("outside", "both") and outside <= 0:
        raise ShellError(tr("The outside thickness must be more than 0 mm."))
    solid = solid_of(shape)
    join = _join(opts)
    faces = []
    for name in names:
        try:
            # "?Face3": a reference FreeCAD lost track of; the face with the same number
            faces.append(shape.getElement(name.lstrip("?")))
        except Exception:
            raise ShellError(no_longer(name))
    try:
        walls = _walls(solid, faces, opts, join, tags)
    except ShellError:
        if _wound(solid, faces):  # (no other try: each takes as long, and none of them can work)
            raise ShellError(WOUND)
        raise
    _SOUND_WALLS.insert(0, (shape, inside, outside, shape_checks.volume(walls)))
    del _SOUND_WALLS[SOUND_KEPT:]
    return walls


def _more_to_say(refusal):
    return (
        getattr(refusal, "checked", False)
        or isinstance(refusal, (Unshelled, KernelGaveUp))
        or "run into each other" in str(refusal)
    )


def _look_into(refusal, shape, names, opts):
    """Raises a better reason than `refusal` when there is one, after up to two more tries."""
    if not _more_to_say(refusal):
        return
    checked, too_thick_here = getattr(refusal, "checked", False), "run into each other" in str(refusal)
    solid, join = solid_of(shape), _join(opts)
    faces = [shape.getElement(name.lstrip("?")) for name in names]
    if checked:
        _sharp_gives_up(shape, names, opts, join)
    if isinstance(refusal, Unshelled):
        if join == 2 and _rounded_works(shape, names, opts):
            raise ShellError(SHARP_UNSHELLED)
    elif isinstance(refusal, KernelGaveUp):
        # "Try a thinner wall" is wrong when no thinner sharp wall is built either but the
        # rounded one is (an outside wall on a box with rounded top edges, open at the
        # bottom): say what works.
        _sharp_gives_up(shape, names, opts, join)
    elif not too_thick_here:
        return
    elif not faces:
        _sharp_gives_up(shape, names, opts, join)
    _no_thickness_works(shape, solid, faces, names, opts, join)


WOUND = (
    tr("Walls cannot follow the thread (or another face that winds round) of this part. Shell the "
    "part before the thread is made: drag this step to the left of the Thread in the timeline, "
    "or roll back to before it and shell there.")
)


def _wound(solid, removed):
    """Does a face that would get a wall wind round, as a modeled thread's do?"""
    from . import kernel_limit

    return any(
        face.Surface.TypeId == "Part::GeomBSplineSurface"
        and not any(face.isSame(f) for f in removed)
        and kernel_limit.winds(face)
        for face in solid.Faces
    )


# The thinnest wall asked of OpenCASCADE to tell "too thick" from "cannot offset this part".
PROBE = 0.01  # mm


def _kernel_cannot(thinnest):
    return tr(
        "FreeCAD's geometry kernel cannot offset the faces of this part: it gives up even for a "
        "{thickness} mm wall, so no wall thickness works here: the thickness is not the problem. It "
        "happens where flat faces meet a curved face at a corner, as an Intersect or a cut across "
        "a curved side leaves them. Shell the part before that step, or shell its pieces and "
        "join them.",
        thickness="%g" % thinnest,
    )


def _form_late(inside, outside):
    if inside > 0 and outside > 0:
        return tr(
            "No {inside} mm and {outside} mm wall can be made here after the holes and roundings of this sculpted "
            "body. Make the Shell before them: drag the timeline's marker back to just after the Form step, make "
            "it there, and drag the marker to the end again.",
            inside="%g" % inside,
            outside="%g" % outside,
        )
    return tr(
        "No {thickness} mm wall can be made here after the holes and roundings of this sculpted body. Make the "
        "Shell before them: drag the timeline's marker back to just after the Form step, make it there, and drag "
        "the marker to the end again.",
        thickness="%g" % max(inside, outside),
    )


FOLDS = tr("The form bends more tightly than this wall is thick.")
FORM_FIRST = tr("Of a finished form: put the Shell right after the form, before its holes and roundings.")
_PROBED = {}  # (part, faces, join, walls) -> True when OpenCASCADE gave up at PROBE as well
PROBED_KEPT = 16


def _no_thickness_works(shape, solid, faces, names, opts, join):
    """A wall refused as too thick (or OpenCASCADE's error) when no wall at all can be made
    on this part, not even a PROBE mm one: raises ShellError saying that. A display-stack
    envelope (spline sides cut by flat faces) was refused as "too thick: the walls run into
    each other" at every thickness, the AI told "tried down to 0.01 mm" (2026-12-20, issue
    4): OpenCASCADE's offset gives up on such a part whatever the thickness."""
    from . import shape_id

    inside, outside = thicknesses(opts)
    probe = dict(opts)
    if inside > 0:
        probe["inside"] = min(PROBE, inside / 2.0)
    if outside > 0:
        probe["outside"] = min(PROBE, outside / 2.0)
    thinnest = min(t for t in thicknesses(probe) if t > 0) if inside > 0 or outside > 0 else 0
    if not thinnest:
        return
    try:
        key = (shape_id.of(shape), tuple(names), join, thicknesses(probe))
    except Exception:
        return
    cannot = _PROBED.get(key)
    if cannot is None:
        try:
            _walls(solid, faces, probe, join, None)
            cannot = False
        except ShellError:
            cannot = True
        except Exception:
            cannot = False  # (not known: the refusal stays as it was)
        while len(_PROBED) >= PROBED_KEPT:
            _PROBED.pop(next(iter(_PROBED)))
        _PROBED[key] = cannot
    if cannot:
        form = _smooth_faces(solid) >= SMOOTH_MANY
        raise ShellError(tjoin(" ", [_kernel_cannot(thinnest)] + [FORM_FIRST] * form))


def _patches(shape):
    """What tells the free-form faces of a shape apart, however they are trimmed: a few of their poles."""
    out = set()
    for face in shape.Faces:
        surface = face.Surface
        if surface.TypeId == "Part::GeomBSplineSurface":
            u, v = surface.NbUPoles, surface.NbVPoles
            spots = [surface.getPole(i, j) for i, j in ((1, 1), (u, v), ((u + 1) // 2, (v + 1) // 2))]
            out.add((u, v, *(round(x, 5) + 0.0 for p in spots for x in p)))
    return out


def _after_form(shape):
    """True for the body of a finished form with steps after it: free-form faces of the form are there, but it
    is not the form as it was finished."""
    try:
        import FreeCAD as App

        from . import form

        steps = [o for doc in App.listDocuments().values() for o in doc.Objects if form.is_form(o)]
        if not steps:
            return False
        mine = _patches(shape)
        for step in steps:
            if step.Shape.isSame(shape):
                return False
            if mine and mine & _patches(step.Shape):
                own = step.Shape
                return (len(own.Faces), len(own.Edges)) != (len(shape.Faces), len(shape.Edges))
    except Exception as exc:
        from . import warn

        warn("not known whether this part was a form: %s" % exc)
    return False


def _form_plan(solid, faces, opts):
    """form_shell's Plan when `solid` is a finished form (None: any other part)."""
    if not _curved(solid):
        return None
    from . import form_shell

    inside, outside = thicknesses(opts)
    return form_shell.plan(solid, faces, inside, outside, _join(opts) != 2)


def _not_folded(walls):
    from . import form_shell

    if form_shell.folds_over(walls):
        raise ShellError(FOLDS)
    return walls


def _walls(solid, faces, opts, join, tags):
    """The shell. A finished form that OpenCASCADE does not offset gets walls made from its own cage."""
    plan = _form_plan(solid, faces, opts)
    if plan is None:
        try:
            made = _cut_walls(solid, faces, opts, join, tags)
            if not _stops_half_way(solid, faces, made, opts, join):
                return made
            refusal = KernelGaveUp(gave_up(thicknesses(opts)[0], "inside"))
        except ShellError as exc:
            refusal = exc
        made = _piece_by_piece(solid, faces, opts, join)
        if made is None:
            raise refusal
        return made
    if not plan.fades:
        try:
            return _not_folded(_cut_walls(solid, faces, opts, join, tags, True))
        except ShellError:
            pass
    why = plan.folds()
    if why:
        raise FormFolds(why)
    inside, outside = thicknesses(opts)
    if hasattr(plan, "stuck"):  # (form_shell_after: holes and roundings since the form)
        try:
            made = plan.make(tags)
            _check(solid, made, inside, outside)
            return made
        except (ShellError, ValueError) as exc:
            why = plan.stuck or str(exc)
        try:  # (the ways round about, as for any other part)
            return _not_folded(_cut_walls(solid, faces, opts, join, tags))
        except ShellError:
            raise FormFolds(why)
    try:
        made = plan.make(tags)
    except Exception as exc:
        raise FormFolds(tr("The walls of this form could not be made: {error}", error=str(exc)))
    _SAID["note"] = plan.uneven()
    _check(solid, made, inside, outside)
    return made


def _stops_half_way(solid, faces, made, opts, join):
    """Is OpenCASCADE's inside wall somewhere not as thick as asked, though sound? (Asked where another way is left.)"""
    inside, outside = thicknesses(opts)
    if inside <= 0 or outside > 0 or (join != 2 and _sharp_edges(solid, concave=True)):
        return False
    from . import shell_cells

    try:
        return shell_cells.not_where_it_should_be(solid, _kept(solid, faces), faces, made, inside) is not None
    except Exception:
        return False


def _piece_by_piece(solid, faces, opts, join):
    """The inside wall made the longest way, when no other works (shell_cells.py), measured like any other; or None.
    Raises LeftLoose when it is the right wall, in pieces."""
    inside, outside = thicknesses(opts)
    if inside <= 0 or outside > 0 or (join != 2 and _sharp_edges(solid, concave=True)):
        return None  # (its walls are the sharp ones)
    from . import shell_cells

    try:
        kept, loose, closed = _kept(solid, faces), 0, None
        if _smooth_opening(solid, faces):
            return _opened_pieces(solid, faces, kept, inside)
        for made in shell_cells.shelled(solid, kept, inside):
            if len(made.Solids) > 1:
                if min(piece.Volume for piece in made.Solids) > SMALLEST_PIECE * made.Volume:
                    loose = loose or len(made.Solids)
                continue
            if faces and _nothing_opened(made, faces):
                if closed is not None and abs(made.Volume - closed) < 1e-6 * solid.Volume:
                    return None  # (two ways of making it say so: nor do the others open anything)
                closed = made.Volume
                continue
            try:
                _check(solid, made, inside, 0.0, kept if faces else None, faces)
            except ShellError:
                continue
            if shell_cells.not_where_it_should_be(solid, kept, faces, made, inside) is None:
                return made
        if loose:
            raise LeftLoose(falls_apart(inside, loose))
        return None
    except LeftLoose:
        raise
    except shell_cells.AllWall:
        raise ShellError(too_thick("inside", inside)) from None
    except Exception:
        return None


def _smooth_opening(solid, faces):
    """Does a face that stays run smoothly into an opening (a rounded rim)? No moved face ends its wall there."""
    around, normal_at = _around(solid), _Normals()
    for face in faces:
        normal = _plane_normal(face)
        for edge in face.Edges:
            if normal is None or edge_kind.is_degenerate(edge):
                continue
            point = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
            for other in _beside(around, face, edge):
                if normal_at(other, point).getAngle(normal) < SMOOTH:
                    return True
    return False


def _opened_plain(solid, faces, kept, inside):
    """The inside of a part that is open from the start: without its rounds that are no larger than the wall, and with
    the wall ending straight under the edge of a larger one (shell_cells._Rim). So what stands up through the height of
    the closed inside's ceiling keeps its shape (the tip of a drilled hole's wall: pulled up from that height it was a
    post; random part 1109, seed 21), and nothing is missing over what comes nearly as high (a notch below the round;
    1000022, seed 23). Or None."""
    from . import shell_cells

    plain = _plain(solid, inside) if _small_rounds(solid, faces, inside) else solid  # (one taken away has no wall)
    if plain is None:
        return None
    gone = faces if plain is solid else [
        other for face in faces for other in plain.Faces if _on_the_same_plane(face, other)
    ]
    if len(gone) != len(faces):
        return None
    stay = [face for face in plain.Faces if not any(face.isSame(other) for other in gone)]
    for _walls, hollow in shell_cells.pieces(plain, stay, inside):
        for cut in (shell_cells.at_once, shell_cells.one_by_one, shell_cells.as_one):
            made = cut(solid, hollow)
            if len(made.Solids) != 1 or not made.isValid() or not _sound(made.Solids[0], solid, 0.0):
                continue
            made = made.Solids[0]
            if misplaced(solid, kept, made, -inside, False, faces) is None and (
                shell_cells.not_where_it_should_be(solid, kept, faces, made, inside) is None
            ):
                return made
    return None


def _on_the_same_plane(face, other):
    one, two = _plane_normal(face), _plane_normal(other)
    return (
        one is not None and two is not None and one.getAngle(two) < 1e-6
        and abs((other.CenterOfMass - face.CenterOfMass).dot(one)) < 1e-6 and other.distToShape(face)[0] < 1e-6
    )


def _opened_pieces(solid, faces, kept, inside):
    """The closed inside made piece by piece, and opened (as _rim does with OpenCASCADE's). Raises LeftLoose when the
    right wall falls into pieces: that of a hole that is not deep, and hangs from the face that is taken away."""
    import Part

    from . import shell_cells

    made = _opened_plain(solid, faces, kept, inside)
    if made is not None:
        return made
    normals = _rim_exact(solid, faces)
    if normals is None:
        return None
    for closed in shell_cells.shelled(solid, list(solid.Faces), inside):
        rooms = [Part.Solid(shell.reversed()) for shell in closed.Shells if shell.Volume < 0]
        if len(rooms) != 1 or shell_cells.not_where_it_should_be(solid, list(solid.Faces), [], closed, inside) is not None:
            continue
        loose = []
        made = _opened(solid, faces, normals, rooms[0], -inside, loose)
        if loose:
            raise LeftLoose(falls_apart(inside, loose[0]))
        if made is not None and shell_cells.not_where_it_should_be(solid, kept, faces, made, inside) is None:
            return made
    return None


SMALLEST_PIECE = 1e-6  # of the whole: what is smaller is no piece, but a fault of the cutting


def _cut_walls(solid, faces, opts, join, tags, first=False):
    """The shell from OpenCASCADE's offset. first: only its own two ways, not the ones round about. A refusal says
    `checked` when walls were made and found wrong (see _look_into)."""
    inside, outside = thicknesses(opts)
    kept = None  # the faces that stay, when the result's wall thickness is still to be measured
    solid_box = None
    if faces:
        kept = _kept(solid, faces)
        walls = []
        if inside > 0:
            walls.append(_thick(solid, faces, -inside, join, "inside", first))
        if outside > 0:
            walls.append(_thick(solid, faces, outside, join, "outside", first))
        result = walls[0]
        if len(walls) == 2:
            # Each wall checked as the shell of its own direction is: joined, the other wall
            # hid an inside wall that filled the part (a box 10 mm high, open at the top, with
            # 10 mm inside and outside came back as a block in a skin, no room inside) or a
            # wall turned inside out.
            solid_box = _box(solid)
            try:
                _check(solid, walls[0], inside, 0.0, kept, faces, solid_box)
                _check(solid, walls[1], 0.0, outside, kept, faces, solid_box)
            except ShellError as exc:
                exc.checked = True
                raise
            kept = None
            _tagged(walls, tags)
            try:
                result = walls[0].fuse(walls[1])
            except Exception:
                raise ShellError(tr("The inside and outside walls could not be joined here."))
    else:
        inner = _offset(solid, -inside, join, "inside", first) if inside > 0 else solid
        outer = _offset(solid, outside, join, "outside", first) if outside > 0 else solid
        if inside > 0 and not _in_its_box(inner, solid):
            raise ShellError(too_thick("inside", inside))
        if inside > 0 and outside > 0:
            _tagged((outer, inner), tags)
        try:
            result = _hollow(outer, inner) if _curved(outer) else outer.cut(inner)
        except Exception:
            raise ShellError(tr("The hollow part could not be made with these walls."))
        if len(result.Shells) != len(outer.Shells) + len(inner.Shells):
            # (the inside does not touch the outside: both must come back whole)
            raise ShellError(tr("The hollow part could not be made with these walls."))
    try:
        _check(solid, result, inside, outside, kept, faces, solid_box)
    except ShellError as exc:
        exc.checked = bool(faces)
        raise
    return result


def _sharp_gives_up(shape, names, opts, join):
    """OpenCASCADE's sharp (intersection) walls give up on some parts where rounded ones work
    (a narrow slot open at the side): raises ShellError saying so instead of "too thick"."""
    if join == 2 and _rounded_works(shape, names, opts):
        raise ShellError(
            tr("Sharp corners cannot be made with these walls here (FreeCAD's geometry kernel "
            "gives up). Choose Shell Type Rounded, or try another thickness.")
        )


def _rounded_works(shape, names, opts):
    try:
        build(shape, names, dict(opts, shell_type="rounded"), explain=False)
        return True
    except Exception:
        return False


def _check(solid, result, inside, outside, kept=None, removed=(), solid_box=None):
    """Raises ShellError when `result` (the shell of `solid`, or one wall of it) is not a sound
    shell with these walls. `kept` (the faces that stay, `removed` the ones taken away): also
    measure the result's walls (thin_spot), for a result with one wall. `solid_box`: _box(solid)
    when the caller has it."""
    biggest = inside if inside >= outside else outside
    what = "inside" if inside >= outside else "outside"
    if result is None or result.isNull() or not result.Solids:
        raise ShellError(too_thick(what, biggest))
    if len(result.Solids) > 1:
        raise ShellError(
            tr("These walls would split the part into {count} pieces. Try a thinner wall.", count=len(result.Solids))
        )
    # The cheap checks first: OpenCASCADE's validity check crashed FreeCAD (segfault in
    # BRepCheck_Solid) on some walls far too thick, whose result has an open shell and often
    # sticks out of the part (a plate with holes and bosses, 8 or 25 mm inside: review finding
    # L3). The limit search tries such values nobody typed.
    if not _closed(result):
        raise ShellError(too_thick(what, biggest))
    if not _within(result, solid, outside, solid_box):
        raise ShellError(too_thick(what, biggest))
    volume = shape_checks.volume(result)
    if volume <= TOL:
        raise ShellError(too_thick(what, biggest))
    if not _valid(result):
        raise ShellError(too_thick(what, biggest))
    if outside <= 0 and shape_checks.grown(solid, result) >= -1e-9 * shape_checks.volume(solid):
        # OpenCASCADE gave the solid part back: the walls filled the whole inside.
        raise ShellError(too_thick("inside", inside))
    if outside <= 0 and removed and _nothing_opened(result, removed):
        raise ShellError(too_thick("inside", inside))
    if kept is not None and thin_spot(solid, kept, removed, result, biggest) is not None:
        raise ShellError(too_thick(what, biggest))  # a wall turned inside out (a round part)


def _nothing_opened(result, removed):
    """Is every face that was taken away still there? The walls met under it, as in one half of a slotted rod's end: what
    is hollow further down has no way out."""
    sizes = [(face.Area, face.CenterOfMass) for face in result.Faces]
    return all(
        any(abs(size - face.Area) <= 1e-6 * face.Area and (at - face.CenterOfMass).Length < 1e-5 for size, at in sizes)
        for face in removed
    )


def trial(shape, names, options, explain=True):
    """Build and check without touching the document (the dialog calls this before it
    changes the feature). Returns the shape or raises ShellError. `explain`: see build()."""
    return build(shape, names, options, explain=explain)


def fits(shapes, picks, options):
    """Raises when one of the shapes cannot have these walls (tries_outside: asked in a program beside this one)."""
    for shape, names in zip(shapes, picks):
        trial(shape, names, options, explain=False)


def looked_into(shapes, picks, options):
    """The same, with the reason a person reads (up to two more tries)."""
    for shape, names in zip(shapes, picks):
        trial(shape, names, options)


def look_into(shapes, picks, options, said):
    """Raises that reason for a refusal already known: `said`, as refusal() gives it."""
    kind, words, checked = said
    found = {"Unshelled": Unshelled, "KernelGaveUp": KernelGaveUp}.get(kind, ShellError)(words)
    found.checked = checked
    _look_into(found, shapes[0], picks[0], with_defaults(options))
    raise found


def _key(shape, names, opts, tags=None):
    from . import shape_id

    return (shape_id.of(shape), shape.Tag, tuple(names), tuple(sorted(opts.items())), tags)


def _refused(key):
    return next((entry for entry in _REFUSED if entry[0] == key), None)


def refusal(shape, names, options):
    """What build() said of walls it refused: (kind, words, checked)."""
    said = _refused(_key(shape, names, with_defaults(options)))[1]
    return [type(said).__name__, str(said), bool(getattr(said, "checked", False))]


def answer_known(shape, names, options, why):
    """build() needs no try for these walls; `why`: nor for the reason of their refusal."""
    key = _key(shape, names, with_defaults(options))
    entry = _refused(key)
    if entry is None:
        return key == _BUILT.get("key")
    return not why or entry[2] is not None or not _more_to_say(entry[1])


def reason_heard(shape, names, options, words):
    """These walls were refused in another program, for this reason ("": it did not come back from them)."""
    opts = with_defaults(options)
    key = _key(shape, names, opts)
    entry = _refused(key)
    if not words:
        inside, outside = thicknesses(opts)
        what = "inside" if inside >= outside else "outside"
        words = str(entry[1]) if entry is not None else too_thick(what, max(inside, outside))
    if entry is None:
        entry = [key, ShellError(known_text(words)), None]
        _REFUSED.insert(0, entry)
        del _REFUSED[REFUSED_KEPT:]
    entry[2] = ShellError(known_text(words))


def asked_outside(shape, names, options):
    """Can another program answer for this part? (Not for a finished form: its walls are made from its step's cage.)"""
    try:
        faces = [shape.getElement(name.lstrip("?")) for name in names]
        return _form_plan(solid_of(shape), faces, with_defaults(options)) is None and not _after_form(shape)
    except Exception:
        return False


def max_thickness(shape, names, options, which, upper, budget=0.6):
    """Largest `which` ("inside"/"outside") thickness that still works (bisection), or
    None. Stops after `budget` seconds: it is a hint for the message, not an exact limit."""
    lo, hi = 0.0, float(upper)
    start = time.time()
    trials = dict(options)
    for _ in range(14):
        if time.time() - start > budget:
            break
        mid = (lo + hi) / 2.0
        trials[which] = mid
        try:
            build(shape, names, trials, explain=False)
            lo = mid
        except ShellError:
            hi = mid
    return lo if lo > 0 else None


# -- drag arrows -----------------------------------------------------------------------
def arrow_spots(shape, names, options, toward=None):
    """Where the blue thickness arrows go: [{"what", "point", "direction", "lift"}] in the
    shape's coordinates. With faces taken away the arrows sit on the rim of the first
    opening, pointing into the wall (inside) or out of it (outside); a hollow body gets
    them on the face turned most toward the viewer, pointing out of the part (dragging
    away from the surface makes the wall thicker)."""
    direction = options.get("direction", "inside")
    # An arrow for every wall the direction has, also while its value is 0 or wrong: the
    # arrow is how the wall is dragged back to a good value.
    inside = direction in ("inside", "both")
    outside = direction in ("outside", "both")
    spots = []
    try:
        solid = solid_of(shape)
    except ShellError:
        return spots
    if names:
        try:
            opening = shape.getElement(names[0])
        except Exception:
            return spots
        best = None  # (score, point, wall normal, opening normal): the rim spot facing you
        # Every face's edges listed once by hash code, so each rim edge finds the faces it
        # borders without comparing it with every edge of the part (34 s on a 486-face plate).
        # The same edge in two faces has the same hash code (isSame confirms it), and the
        # faces are taken in face order, as before.
        by_hash = {}
        for i, face in enumerate(solid.Faces, start=1):
            for e in face.Edges:
                by_hash.setdefault(e.hashCode(), []).append((i, face, e))
        for edge in opening.Edges:
            touching = {}
            for i, face, e in by_hash.get(edge.hashCode(), ()):
                if i not in touching and e.isSame(edge):
                    touching[i] = face
            for i in sorted(touching):
                face = touching[i]
                if "Face%d" % i in names:
                    continue
                # several spots along the edge: a round rim (a cup) is one edge whose middle
                # is not the side turned toward you; the middle wins a tie (a straight edge)
                for fraction in RIM_SPOTS:
                    t = edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * fraction
                    mid = edge.valueAt(t)
                    try:
                        wall = _normal_at(face, mid)
                        up = _normal_at(opening, mid)
                    except Exception:
                        continue
                    if wall.Length < 0.5 or up.Length < 0.5:
                        continue
                    score = wall.dot(toward) if toward is not None else 0.0
                    if best is None or score > best[0] + 1e-9:
                        best = (score, mid, wall, up)
        if best is not None:
            _score, mid, wall, up = best
            if inside:
                spots.append({"what": "inside", "point": mid, "direction": -wall, "lift": up})
            if outside:
                spots.append({"what": "outside", "point": mid, "direction": wall, "lift": up})
        return spots
    faces = list(solid.Faces)
    if toward is not None:
        faces.sort(key=lambda f: -_face_normal(f).dot(toward))
    else:
        faces.sort(key=lambda f: -f.Area)
    for what, used in (("inside", inside), ("outside", outside)):
        if not used or not faces:
            continue
        face = faces.pop(0)
        point, normal = _face_middle(face)
        spots.append({"what": what, "point": point, "direction": normal, "lift": normal * 0.0})
    return spots


def _face_middle(face):
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    point = face.valueAt(u, v)
    try:
        if face.Surface.__class__.__name__ == "Plane":
            point = face.CenterOfMass
            u, v = face.Surface.parameter(point)
    except Exception:
        pass
    normal = face.normalAt(u, v)
    if normal.Length > 0:
        normal.normalize()
    return point, normal


def _face_normal(face):
    return _face_middle(face)[1]


# -- the features ----------------------------------------------------------------------
def load_meta(feature):
    try:
        return json.loads(getattr(feature, META, "") or "{}")
    except Exception:
        return {}


def _save_meta(feature, meta):
    if META not in feature.PropertiesList:
        feature.addProperty("App::PropertyString", META, "Base", "", 4)  # hidden
    text = json.dumps(meta, sort_keys=True)
    if getattr(feature, META) != text:
        setattr(feature, META, text)


def _has_expression(feature, prop):
    try:
        return any(path in (prop, "." + prop) for path, _ in feature.ExpressionEngine)
    except Exception:
        return False


def _set(feature, prop, value):
    """Set a property only when it changes (an untouched feature is not recomputed) and
    never over an expression the user typed (=wall*2): that one wins."""
    if _has_expression(feature, prop):
        return
    current = getattr(feature, prop)
    current = getattr(current, "Value", current)
    if isinstance(value, float) and isinstance(current, float):
        if abs(current - value) < 1e-12:
            return
    elif current == value:
        return
    setattr(feature, prop, value)


def _set_formula(feature, prop, formula):
    """Put the dialog's formula (bare parameter names) on feature.prop, or take it away."""
    try:
        from . import preview

        preview.set_formula(feature, prop, formula or "")
    except Exception:
        if formula:
            raise


def formula_of(feature, prop):
    try:
        from . import preview

        return preview.formula_of(feature, prop)
    except Exception:
        return ""


class ShellFeature:
    """A hollow body, or a shell with walls on both sides of the surface. Saved documents
    store "fission180.shelling.ShellFeature": keep the name and the properties stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, group="Shell"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        add(
            "App::PropertyLinkSub",
            "Faces",
            "The faces taken away (none: the body becomes hollow)",
        )
        if add("App::PropertyLength", "InsideThickness", "Wall thickness inside the surface"):
            obj.InsideThickness = 1.0
        if add("App::PropertyLength", "OutsideThickness", "Wall thickness outside the surface"):
            obj.OutsideThickness = 1.0
        if add("App::PropertyEnumeration", "Direction", "Which side of the surface the wall is"):
            obj.Direction = ["Inside", "Outside", "Both"]
        if add("App::PropertyEnumeration", "ShellType", "Sharp or rounded outside corners"):
            obj.ShellType = ["Sharp", "Rounded"]
        if add("App::PropertyBool", "Refine", "Merge faces that end up in one plane, like Fusion"):
            obj.Refine = True
        # no-tr: end
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)  # hidden
            obj.Fission180Type = KIND
        ShellFeature.show_used(obj)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def onChanged(self, obj, prop):
        if prop == "Direction":
            ShellFeature.show_used(obj)

    @staticmethod
    def show_used(obj):
        """Only the thickness the direction uses is shown (property editor, Change
        Parameters), like the dialog's fields."""
        try:
            direction = str(obj.Direction)
            obj.setEditorMode("InsideThickness", 0 if direction in ("Inside", "Both") else 2)
            obj.setEditorMode("OutsideThickness", 0 if direction in ("Outside", "Both") else 2)
        except Exception:
            pass

    def execute(self, obj):
        from . import form, some_picks

        base = obj.BaseFeature
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            raise ShellError(tr("Shell needs a solid before it in the timeline."))
        link = obj.Faces
        gone = some_picks.lost_pick(obj, "Faces")
        if gone:
            raise ShellError(no_longer(gone))
        names = [s.lstrip("?") for s in (link[1] if link else []) if s]
        result = build(base.Shape, names, _fp_options(obj), tags=wall_tags(obj))
        form._note(obj, _BUILT.get("note", ""))
        if obj.Refine:
            try:
                merged = merge_faces.refined(result)
                # (on a smooth ring with a hole merging the faces broke the solid: 2026-12-23)
                result = merged if merged.isValid() or not result.isValid() else result
            except Exception:
                pass
        obj.Shape = result

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _fp_options(obj):
    return {
        "inside": obj.InsideThickness.Value,
        "outside": obj.OutsideThickness.Value,
        "direction": str(obj.Direction).lower(),
        "shell_type": str(obj.ShellType).lower(),
    }


def _attach_view_provider(obj):
    try:
        import FreeCAD as App

        if not App.GuiUp or obj.ViewObject is None:
            return
        from .shell_ui import ViewProviderShell

        ViewProviderShell(obj.ViewObject)
    except Exception:
        pass


def owner_body(obj):
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return None
    if parent is not None and parent.TypeId == "PartDesign::Body":
        return parent
    return None


def solid_base(body):
    """The step a new shell builds on: the body's current end, if it is a solid."""
    tip = body.Tip if body is not None else None
    if tip is None or not hasattr(tip, "Shape") or tip.Shape.isNull() or not tip.Shape.Solids:
        return None
    return tip


def _new(body, type_id, name, before=None):
    if before is not None:
        obj = body.Document.addObject(type_id, name)
        body.insertObject(obj, before, False)
        return obj
    return body.newObject(type_id, name)


def make(body, base, names, options, name="Shell", before=None, formulas=None):
    """A new shell at the end of `body` (or just before `before`), on `base` (normally
    body.Tip). Not recomputed. Returns the feature."""
    if base is None or base.Shape.isNull() or not base.Shape.Solids:
        raise ShellError(tr("Make a solid first (Create Sketch, then Extrude)."))
    opts = with_defaults(options)
    names = list(names or [])
    if needs_own_feature(names, opts, base.Shape):
        feature = _new(body, FP_TYPE, name, before)
        ShellFeature(feature)
        _attach_view_provider(feature)
    else:
        feature = _new(body, NATIVE, name, before)
    if before is None:
        body.Tip = feature  # newObject() does not always move the Tip (feature guide #5)
    apply(feature, base, names, opts, formulas)
    return feature


def apply(feature, base, names, options, formulas=None):
    """Write the dialog's picks and options onto the feature (native or Fission 180's).
    `formulas` {"inside": text, "outside": text} are parameter formulas typed in the
    fields ("" = a plain number)."""
    from . import some_picks

    opts = with_defaults(options)
    formulas = dict(formulas or {})
    names = list(names or [])
    direction = opts["direction"]
    if feature.TypeId == NATIVE:
        if needs_own_feature(names, opts, _shape_of(base)):
            raise ShellError("FreeCAD's shell cannot do this; use update() to switch.")  # no-tr
        old = feature.Base
        if not (old and old[0] is base and list(old[1]) == names):
            feature.Base = (base, names)
            some_picks.forget(feature)
        key = "inside" if direction == "inside" else "outside"
        _set_formula(feature, "Value", formulas.get(key, ""))
        _set(feature, "Value", float(opts[key]))
        _set(feature, "Reversed", direction == "inside")
        _set(feature, "Join", "Intersection" if opts["shell_type"] == "sharp" else "Arc")
        # Mode and Intersection keep FreeCAD's defaults (Skin, off): Fusion has no such
        # choices, and a shell made in FreeCAD with other values keeps them when edited.
    else:
        old = feature.Faces
        if not (old and old[0] is base and [s for s in old[1] if s] == names):
            feature.Faces = (base, names)
            some_picks.forget(feature)
        if feature.BaseFeature is not base:
            feature.BaseFeature = base
        _set_formula(feature, "InsideThickness", formulas.get("inside", ""))
        _set_formula(feature, "OutsideThickness", formulas.get("outside", ""))
        _set(feature, "InsideThickness", float(opts["inside"]))
        _set(feature, "OutsideThickness", float(opts["outside"]))
        _set(feature, "Direction", direction.capitalize())
        _set(feature, "ShellType", opts["shell_type"].capitalize())
    if not feature.Refine:
        feature.Refine = True  # Fusion never leaves seam faces
    _save_meta(
        feature,
        {
            "v": 1,
            "inside": float(opts["inside"]),
            "outside": float(opts["outside"]),
            "inside_formula": formulas.get("inside", ""),
            "outside_formula": formulas.get("outside", ""),
            "tangent": bool(opts.get("tangent", True)),
        },
    )


def _shape_of(base):
    try:
        shape = base.Shape
        return None if shape.isNull() else shape
    except Exception:
        return None


def read(feature):
    """(base, names, options, formulas) of an existing shell, in the form make() takes."""
    meta = load_meta(feature)
    opts = default_options()
    formulas = {
        "inside": meta.get("inside_formula", ""),
        "outside": meta.get("outside_formula", ""),
    }
    if feature.TypeId == NATIVE:
        link = feature.Base
        base = feature.BaseFeature or (link[0] if link else None)
        names = [s.lstrip("?") for s in (link[1] if link else []) if s]
        key = "inside" if feature.Reversed else "outside"
        other = "outside" if key == "inside" else "inside"
        value = feature.Value.Value
        opts.update(
            {
                "direction": key,
                key: value,
                other: float(meta.get(other, value)),
                "shell_type": "sharp" if feature.Join == "Intersection" else "rounded",
            }
        )
        formulas[key] = formula_of(feature, "Value")
    else:
        link = feature.Faces
        base = feature.BaseFeature or (link[0] if link else None)
        names = [s.lstrip("?") for s in (link[1] if link else []) if s]
        opts.update(_fp_options(feature))
        formulas["inside"] = formula_of(feature, "InsideThickness")
        formulas["outside"] = formula_of(feature, "OutsideThickness")
    opts["tangent"] = bool(meta.get("tangent", True))
    return base, names, opts, formulas


def update(feature, base, names, options, formulas=None):
    """Change a shell. Returns the feature: a new object when the change needs the other
    kind (FreeCAD's Thickness <-> Fission 180's ShellFeature); it takes the old one's place
    and label, and later steps are moved over to it."""
    opts = with_defaults(options)
    own = needs_own_feature(list(names or []), opts, _shape_of(base))
    if own == is_own(feature):
        apply(feature, base, names, opts, formulas)
        return feature
    return _replace(feature, base, names, opts, formulas)


def _replace(old, base, names, options, formulas):
    body = owner_body(old)
    if body is None:
        raise ShellError(tr("The shell is not in a body."))
    doc = old.Document
    was_tip = body.Tip is old
    label = old.Label
    new = make(body, base, names, options, before=old, formulas=formulas)
    _compute(new)  # its faces must exist to point the later steps at them
    _repoint(old, new)
    from . import modify_bodies

    modify_bodies.move_followers(old, new)  # its steps in other bodies (modify-2)
    from . import configurations

    configurations.step_replaced(old, new)  # (its columns in the configuration table)
    try:
        body.removeObject(old)
    except Exception:
        pass
    doc.removeObject(old.Name)
    try:
        new.Label = label
    except Exception:
        pass
    if was_tip:
        body.Tip = new
    show_tip(body)
    return new


def _compute(feature):
    """Compute one new feature now (quietly: the dialog already tried its values)."""
    try:
        from . import preview

        with preview.quiet():
            feature.recompute()
    except Exception:
        pass


def _is_subs(value):
    return isinstance(value, (list, tuple)) and all(isinstance(s, str) for s in value)


def _swap(value, old, new, rename=None):
    if value is old:
        return new, True
    if (
        isinstance(value, tuple)
        and len(value) == 2
        and value[0] is old
        and _is_subs(value[1])
        and rename is not None
    ):
        subs = [rename(s) for s in value[1]]
        return (new, type(value[1])(subs)), True
    if isinstance(value, tuple):
        items = [_swap(v, old, new, rename) for v in value]
        return tuple(v for v, _c in items), any(c for _v, c in items)
    if isinstance(value, list):
        items = [_swap(v, old, new, rename) for v in value]
        return [v for v, _c in items], any(c for _v, c in items)
    return value, False


def _finder(old, new):
    """Old element name -> the same face/edge/corner on the new feature, or None (the two kinds of
    feature number their faces differently). What made it tells first: the outside edge of a wall
    that grew 3 mm outwards and 1 mm inwards lies nearer to the new inside one."""
    from . import follow, refind

    def find(name):
        try:
            rec = refind.describe(refind.pool_of(old.Shape, old), name)
            again = refind.find_again(refind.pool_of(new.Shape, new), rec) if rec else None
            if again is not None and again.name and again.why in refind.SURE:
                return again.name
        except Exception:
            pass
        try:
            return follow.find(new.Shape, old.Shape.getElement(name))
        except Exception:
            return None

    return find


def _renamer(old, new):
    find = _finder(old, new)

    def rename(sub):
        name = (sub or "").split(".")[-1].lstrip("?")
        if not name.startswith(("Face", "Edge", "Vertex")):
            return sub
        return find(name) or name

    return rename


def _repoint(old, new):
    """Steps that used `old` (a sketch on one of its faces, a later fillet...) use `new`,
    and the same faces of it."""
    from . import picks, sketch_external, sketch_lies, sketch_upright, timeline_ops, warn

    sketch_lies.note(old.Document)

    rename = _renamer(old, new)
    projected = _finder(old, new)  # a sketch's projected edge on `new` (None: not there)

    for dep in list(old.InList):
        if dep is new or dep.TypeId == "PartDesign::Body":
            continue
        lay = dep.Placement.copy() if sketch_external.is_sketch(dep) and timeline_ops._on_a_face(dep) else None
        for prop in dep.PropertiesList:
            if prop == "ExternalGeometry" and sketch_external.is_sketch(dep):
                # read-only in FreeCAD 1.1: projected again from `new` (they froze)
                sketch_external.relink(dep, old, new, projected)
                continue
            try:
                kind = dep.getTypeIdOfProperty(prop)
            except Exception:
                continue
            if not kind.startswith(("App::PropertyLink", "App::PropertyXLink")):
                continue
            try:
                value, changed = _swap(getattr(dep, prop), old, new, rename)
                if changed:
                    setattr(dep, prop, value)
                    picks.went_over(dep, prop)
            except Exception:
                pass
        # (the same face of the new step may have its axes the other way round: a pocket and a hole behind a Fillet went to
        # the part's other side when its size grew and Fission 180's own step took its place: random parts, 2027-01-01)
        try:
            if lay is not None and sketch_upright.turned_in_plane(dep, lay):
                sketch_upright.lay_back(dep, lay)
        except Exception as exc:
            warn("%s lies turned on its face: %s" % (dep.Label, exc))


def show_tip(body):
    """FreeCAD draws a body through its Tip, and a new feature hides the one before it; a
    feature removed by code left the new Tip hidden (the part vanished from the view)."""
    tip = body.Tip if body is not None else None
    if tip is None:
        return
    try:
        import FreeCAD as App

        if App.GuiUp and tip.ViewObject is not None:
            tip.ViewObject.Visibility = True
        else:
            tip.Visibility = True
    except Exception:
        pass


def remove(feature):
    """Delete a shell made by the dialog (its preview), showing the step before it."""
    from . import modify_bodies

    modify_bodies.remove_all(feature)  # its steps in other bodies (modify-2)
    body = owner_body(feature)
    doc = feature.Document
    base = feature.BaseFeature
    was_tip = body is not None and body.Tip is feature
    try:
        if body is not None:
            body.removeObject(feature)
    except Exception:
        pass
    try:
        doc.removeObject(feature.Name)
    except Exception:
        pass
    if body is not None and was_tip:
        if body.Tip is None and base is not None:
            body.Tip = base
        show_tip(body)


def friendly(text):
    """FreeCAD's error text for a failed Thickness, in plain words."""
    low = (text or "").lower()
    if "thick solid" in low or "command not done" in low or "failed" in low:
        return tr("The shell cannot be made with these faces and this thickness. Try a thinner wall.")
    if "invalid face reference" in low:
        return tr("A picked face no longer exists (an earlier step changed the part). Pick it again.")
    return known_text(text)
