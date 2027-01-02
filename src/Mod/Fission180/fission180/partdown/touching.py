# SPDX-License-Identifier: LGPL-2.1-or-later
"""A line of a Partdown file whose solid only touches the ones before it, at a point or along a line (no Qt).

The language keeps such a part as it is: one part, whose pieces hang together by nothing. OpenCASCADE can make that body
too, but with some of them (the end of a coil and a straight leg beside it) it can join nothing more to it: the next step
of the timeline fails with "Null shape", now or when the person changes something. Such a piece is moved into its
neighbour by HAIR, far less than an import may be off (check.BOX), and the part is one solid. A piece that does no harm
stays where it is. Both are said."""

import itertools

import FreeCAD as App
import Part

from .. import log
from . import values
from ..i18n import tr

HAIR = 1e-3  # mm
TOUCHES = 1e-5  # mm: solids this near touch
SAME = 1e-4  # of the volume that may change
MOVED = ("tube", "extrude", "revolve")  # lines whose own sketch can be moved


def look(builder, step, obj, before):
    """After a line was built: True when its piece was moved into its neighbour (its faces are new ones then)."""
    after = builder.shape()
    if before is None or after is None or step["op"] == "cut" or len(after.Solids) <= len(before.Solids):
        return False
    old, new = _parted(before, after)
    if not any(_touch(a, b) for a in new for b in old):
        return False
    name = step["id"]
    if joins(after):
        builder.loose = builder.loose or step
        builder.findings.append((step, tr("{step} only touches the solid at a point or along a line: they stay two solids. Let them "
                                          "overlap in the file if they are to be one.", step=name)))  # fmt: skip
        return False
    way = _way(before, new, len(before.Solids), after)
    if way is not None and _move(builder, step, obj, way, len(before.Solids)):
        builder.findings.append((step, tr("{step} only touches the solid at a point or along a line, and FreeCAD cannot join anything "
                                          "more to such a body. It was moved by {distance} mm so that they are one solid.",
                                          step=name, distance=values.digits(HAIR))))  # fmt: skip
        return True
    builder.loose = builder.loose or step
    builder.findings.append((step, tr("{step} only touches the solid at a point or along a line: they stay two solids, and a later step "
                                      "may fail because of it. Let them overlap in the file.", step=name)))  # fmt: skip
    return False


def joins(shape):
    """Can OpenCASCADE still join something to it? (A block far from it: what fails then is the shape's own fault.)"""
    box = shape.BoundBox
    try:
        whole = shape.fuse(Part.makeBox(1, 1, 1, App.Vector(box.XMax + 10, box.YMax + 10, box.ZMax + 10)))
        return whole.isValid() and len(whole.Solids) == len(shape.Solids) + 1
    except Exception:
        return False


def _parted(before, after):
    """(the solids of `after` that were there before, the others)."""
    was = [(s.Volume, s.CenterOfMass) for s in before.Solids]
    old, new = [], []
    for solid in after.Solids:
        same = next((w for w in was if abs(w[0] - solid.Volume) < 1e-6 * w[0] and (w[1] - solid.CenterOfMass).Length < 1e-5), None)
        (new if same is None else old).append(solid)
    return old, new


def _touch(a, b):
    if not a.BoundBox.intersect(b.BoundBox):
        return False
    return a.distToShape(b)[0] < TOUCHES


def _way(before, new, count, after):
    """The way to move the new solids by a hair, so that all is `count` solids that more can be joined to; or None."""
    volume = sum(s.Volume for s in after.Solids)
    ways = [App.Vector(*w) for w in itertools.product((0, 1, -1), repeat=3) if any(w)]
    for way in sorted(ways, key=lambda w: w.Length):
        way = way / way.Length * HAIR
        try:
            whole = before
            for solid in new:
                whole = whole.fuse(solid.translated(way))
            if (len(whole.Solids) == count and whole.isValid() and joins(whole)
                    and abs(sum(s.Volume for s in whole.Solids) - volume) < SAME * volume):  # fmt: skip
                return way
        except Exception:
            continue
    return None


def _sketch(builder, step, obj):
    """The sketch that this line's solid stands on, when it is this line's alone."""
    if step["op"] not in MOVED:
        return None
    if step["op"] == "tube":
        name = step["id"] + "_path"
        return next((o for o in builder.body.Group if o.isDerivedFrom("Sketcher::SketchObject")
                     and (o.Label == name or o.Name == name) and obj in o.InListRecursive), None)  # fmt: skip
    name = step.get("sketch")
    if name is None or sum(1 for s in builder.plan["steps"] if s.get("sketch") == name) != 1:
        return None
    return builder.made.get(name)


def _move(builder, step, obj, way, count):
    """Moves the line's sketch by `way` (in the body); False, with all as it was, when that does not help."""
    from .. import parameters

    sketch = _sketch(builder, step, obj)
    if sketch is None or sketch.MapMode == "Deactivated":
        return False
    was = App.Placement(sketch.AttachmentOffset)
    seat = sketch.Placement.multiply(was.inverse())
    aside = seat.Rotation.inverted().multVec(way)
    texts = {path.lstrip("."): text for path, text in sketch.ExpressionEngine}
    bound = {}
    for axis in "xyz":
        path = "AttachmentOffset.Base." + axis
        if path in texts and abs(getattr(aside, axis)) > 1e-12:
            bound[path] = texts[path]
            parameters.set_expression(sketch, path, "%s + %.9f mm" % (texts[path], getattr(aside, axis)))
    sketch.AttachmentOffset = App.Placement(was.Base + aside, was.Rotation)
    builder.doc.recompute([builder.body])
    shape = builder.shape()
    if "Invalid" not in obj.State and shape is not None and len(shape.Solids) == count and shape.isValid() and joins(shape):
        return True
    log("partdown: %s was not moved by a hair: that did not make one solid" % step["id"])
    for path, text in bound.items():
        parameters.set_expression(sketch, path, text)
    sketch.AttachmentOffset = was
    builder.doc.recompute([builder.body])
    return False
