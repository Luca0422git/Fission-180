# SPDX-License-Identifier: LGPL-2.1-or-later
"""OpenCASCADE's fillet and chamfer, without the harm they do to the shape they are given.

They work on the very edges and corners of the part, and so on the step before in the design. A size that does not fit
can leave marks there, seen by trying some 7,800 sizes on made-up parts and comparing the part before and after:

- An edge where a face closes on itself (a seam: the line up the side of a rod) has two curves in the numbers of that
  face, one for each side. One of them went missing: 2 mm on the rim of an extruded closed spline, and the part itself was
  no longer valid, its volume 1680 instead of 2622 mm3, and every later size on it came out wrong too. OpenCASCADE's own
  repair puts it back (ShapeFix_Edge), from the face and the edge as they are.
- Corners become loose, by up to a millimeter (kernel_offset tells what that does to every mesh made afterwards). They
  are set back when the blend is refused; one that is used has the same corners and needs them so.
- FreeCAD's own Fillet and Chamfer step forces every tolerance of a result that is not valid down to 1e-7 mm, those of the
  corners and edges it shares with the step before too. Where that one needs more (7e-6 mm along a bevel on an ellipse, far
  more in an imported part) it is no longer valid itself. Each gets its own again.

- A result that is drawn leaves the corners of its triangles on every edge it shares with the step before. When it is not
  valid those lie off the edge, and OpenCASCADE's check of the step before (BRepCheck_Edge) reads them for as long as the
  edge lives: it called a part not valid that had nothing wrong but the picture of a preview long gone.

`whole` goes around a call, `put_back` after a result nobody uses; `step_begins` and `step_ended` go around the computing
of FreeCAD's own step. No GUI code."""

import contextlib

from . import kernel_offset, shape_read, warn

_KEPT = []  # the parts blends were tried on, the newest first
_MOST = 6


class _Part:
    """A part before the first blend was tried on it."""

    def __init__(self, shape):
        self.shape = shape
        self.seams = _seams(shape)
        self.each = None  # its tolerances one by one (kernel_offset.tolerances), asked for only before FreeCAD's step
        self.tolerance = shape.getTolerance(1)
        self.limit = max(kernel_offset.GROWN, 10.0 * self.tolerance)  # looser than this is harm
        self.in_use = False  # a blend that is used stands on the loose corners


def _seams(shape):
    """The edges at which a face of `shape` closes on itself, each with that face."""
    surface, edges = shape_read.of("Surface", "Face"), shape_read.of("Edges")
    seam = shape_read.of("isSeam", "Edge")
    found = []
    for face in shape.Faces:
        try:
            if type(surface(face)).__name__ != "Plane":
                found += [(edge, face) for edge in edges(face) if seam(edge, face)]
        except Exception:
            continue
    return found


def _known(shape):
    return next((part for part in _KEPT if part.shape.isSame(shape)), None)


def remember(shape, own_step=False):
    """What `shape` is like before the first blend is tried on it. `own_step`: FreeCAD's own step is about to be."""
    part = _known(shape)
    if part is None:
        part = _Part(shape)
    else:
        _KEPT.remove(part)
    if own_step and part.each is None:
        part.each = kernel_offset.tolerances(shape)
    _KEPT.insert(0, part)
    del _KEPT[_MOST:]
    return part


def own_tolerance(shape):
    """The largest tolerance of `shape` before the first blend was tried on it (as it is now, when none was)."""
    part = _known(shape)
    return part.tolerance if part is not None else shape.getTolerance(1)


def used(shape):
    """A blend of `shape` is good and may be kept: the corners it has in common with the part stay as loose as they are
    now, or it would no longer be valid."""
    part = _known(shape)
    if part is not None and not part.in_use:
        part.in_use = shape.getTolerance(1) > part.limit


def put_back(shape, refused=True):
    """Undo what blends tried on `shape` did to it; its loose corners only when the last one is `refused`."""
    part = _known(shape)
    if part is None:
        return
    import Part

    seam = shape_read.of("isSeam", "Edge")
    for edge, face in part.seams:
        if seam(edge, face):
            continue
        Part.ShapeFix.Edge().fixAddPCurve(edge, face, True)
        if not seam(edge, face):
            warn("a blend that did not fit damaged the part, and it could not be put right")
    for one, was, kind in part.each or ():
        if one.Tolerance < was * (1 - 1e-9):
            kernel_offset.set_tolerance(one, was, kind)
    if refused and not part.in_use and shape.getTolerance(1) > part.limit:
        for one, now, kind in kernel_offset.tolerances(shape):
            if now > part.limit:
                kernel_offset.set_tolerance(one, part.tolerance, kind)


def _before(step):
    """The shape FreeCAD's own Fillet or Chamfer `step` works on, or None (another step)."""
    if (
        step is None
        or step.TypeId not in ("PartDesign::Fillet", "PartDesign::Chamfer")
        or not step.Base
    ):
        return None
    return step.Base[0].Shape


def step_begins(step):
    """FreeCAD's own Fillet or Chamfer `step` is about to be computed (any other step: nothing)."""
    try:
        shape = _before(step)
        if shape is not None and not shape.isNull():
            remember(shape, own_step=True)
    except Exception as exc:
        warn("the part could not be looked at before a blend: %s" % exc)


def step_ended(step, good=None):
    """FreeCAD's own `step` was computed: what it did to the step before it is undone. Returns whether its result can be
    used (`good`: the caller has looked already); FreeCAD keeps one that is not valid and calls it up to date.
    """
    try:
        shape = _before(step)
        if shape is None or shape.isNull():
            return good is not False
        asked = good is None
        if "Invalid" in step.State:
            asked, good = False, False  # (nothing new was made)
        elif not good:
            result = step.Shape
            new = _new_faces(shape, result)
            if asked:
                good = _sound(new, result)
            if not good:
                for face in new:  # (True: its old triangles go, those on the shared edges too)
                    face.tessellate(_COARSE, True)
        put_back(shape, refused=not good)
        if good:
            used(shape)
        elif asked and not shape.isValid():
            return True  # (a part that was not valid before either, an imported one: nothing to blame the blend for)
    except Exception as exc:
        warn("the part could not be looked at after a blend: %s" % exc)
    return good is not False


_COARSE = 1000.0  # mm: a triangulation this coarse is a handful of triangles, right for any edge


def _new_faces(shape, result):
    """The faces of `result` that `shape` does not have."""
    if result.isNull():
        return []
    had = {}
    for face in shape.Faces:
        had.setdefault(face.hashCode(), []).append(face)
    return [
        face
        for face in result.Faces
        if not any(face.isPartner(one) for one in had.get(face.hashCode(), ()))
    ]


def _sound(new, result):
    """`result` is valid, told from its `new` faces: the others are those of the step before. (The whole check takes
    seconds on a part of 1,700 faces.)"""
    return (
        bool(result.Solids)
        and all(face.isValid() for face in new)
        and all(s.isClosed() for s in result.Shells)
    )


@contextlib.contextmanager
def whole(shape):
    """Around one call of OpenCASCADE's fillet or chamfer on `shape`."""
    remember(shape)
    refused = True
    try:
        yield
        refused = False
    finally:
        try:
            put_back(shape, refused)
        except Exception as exc:
            warn("the part could not be looked at after a blend: %s" % exc)
