# SPDX-License-Identifier: LGPL-2.1-or-later
"""The box round parts as a drawing's view or a machine sees them (no Qt): where a view's middle is, how big it gets, what
stock a setup needs.

It has to be the true one (TechDraw puts a view's middle there), and OpenCASCADE's search for that takes seconds of a
big assembly, for each direction and at each look at the drawing. Here a part's own box says how far it can reach at
most; only the few parts that can stick out of the others are measured, the furthest first, and what was measured is
kept until the part has another shape or is seen from another side."""

import FreeCAD as App

from . import kept_shape


def _known(shape):
    from . import shape_box

    loose = shape_box.plain(shape)
    if not all(type(face.Surface).__name__ in shape_box.ROUND for face in shape.Faces):
        # (the box of a free-form face is found with a gap round it, and FreeCAD leaves that out)
        loose.enlarge(1e-3 * loose.DiagonalLength)
    return {"loose": loose, "shape": shape, "seen": {}}


_PARTS = kept_shape.Kept(_known)
WORK = {"measured": 0}  # tests


def matrix_of(axes):
    x, y, d = axes
    return App.Matrix(x[0], x[1], x[2], 0, y[0], y[1], y[2], 0, d[0], d[1], d[2], 0, 0, 0, 0, 1)


def _reach(box, matrix):
    """The box of a box's corners, turned."""
    out = App.BoundBox()
    for i in range(8):
        out.add(matrix.multVec(box.getPoint(i)))
    return out


def _measured(known, place):
    """The true box of a part at `place` (view coordinates): it is worked out for the way the part is turned."""
    from .ai import geometry_facts

    turn = place.Rotation
    key = tuple(round(c, 13) for c in turn.toMatrix().A[:11])
    box = known["seen"].get(key)
    if box is None:
        import Part

        turned = Part.Shape(known["shape"])
        turned.Placement = App.Placement(App.Vector(), turn)
        WORK["measured"] += 1
        box = geometry_facts._exact_box(turned)
        while len(known["seen"]) >= 12:  # (a drawing has a handful of directions)
            known["seen"].pop(next(iter(known["seen"])))
        known["seen"][key] = box
    box = App.BoundBox(box)
    box.move(place.Base)
    return box


def _out(box, whole):
    """How far `box` sticks out of `whole`."""
    return max(whole.XMin - box.XMin, whole.YMin - box.YMin, whole.ZMin - box.ZMin,
               box.XMax - whole.XMax, box.YMax - whole.YMax, box.ZMax - whole.ZMax)  # fmt: skip


def seen_along(sources, axes):
    """The true box of the sources where they stand in the design, turned into a view with these axes (x, y, towards
    the viewer); None without a shape. A box that only has to be true to 1e-9 mm is not looked for further."""
    turned = App.Placement(matrix_of(axes))
    waiting = []
    for source in sources:
        known = _PARTS.of(source)
        if known is None:
            continue
        place = turned.multiply(kept_shape.place(source))
        waiting.append((_reach(known["loose"], place.toMatrix()), known, place))
    if not waiting:
        return None
    middle = App.BoundBox()
    for reach, _known_part, _place in waiting:
        middle.add(reach.Center)
    whole = None
    waiting.sort(key=lambda part: _out(part[0], middle))
    while waiting:
        reach, known, place = waiting.pop()  # (the one that may stick out most)
        if whole is None:
            whole = _measured(known, place)
        elif _out(reach, whole) > 1e-9:
            whole.add(_measured(known, place))
        waiting = [part for part in waiting if _out(part[0], whole) > 1e-9]
        waiting.sort(key=lambda part: _out(part[0], whole))
    return whole
