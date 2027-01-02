# SPDX-License-Identifier: LGPL-2.1-or-later
"""outline() in a Partdown sketch: the edge of the face that the sketch lies on, with its holes (no Qt).

The curves of the face stand fixed in the sketch, on their exact places. The shape keeps them as plain numbers ("rim"),
and follow.py asks for the face again each time FreeCAD computed the sketch: when it is another one, its curves take
the place of those that were there."""

import json

from .. import warn
from . import drawings, drawn
from .text import Trouble
from ..i18n import tr, trn

NEAR = 1e-7  # mm: a face is still the same one
STILL = ("sketch", "frame", "datum", "tolerance")  # lines that change no solid


def asked(step):
    return any(shape["kind"] == "outline" for shape in step.get("shapes", ()))


def whole(sketch, step):
    """The step with the edge of the face in it: as it was when the sketch was drawn, or as it is when it is new."""
    from . import follow  # (it needs this file)

    if not asked(step) or all("rim" in shape for shape in step["shapes"] if shape["kind"] == "outline"):
        return step
    data = follow.read(sketch) if follow.DATA in sketch.PropertiesList else None
    kept = [shape["rim"] for shape in (data or {}).get("step", {}).get("shapes", ()) if "rim" in shape]
    if kept:
        return dict(_with(step, kept[0]), pieces=data["step"].get("pieces", 1))
    return dict(_with(step, _face_of(sketch)), pieces=_pieces(sketch))


def again(sketch, step):
    """The step with the edge of the face as it is now, None when it is as it was."""
    if not asked(step):
        return None
    was, found = next(shape["rim"] for shape in step["shapes"] if shape["kind"] == "outline"), _face_of(sketch)
    if _alike(json.loads(was), json.loads(found)):
        return None
    pieces, before = _pieces(sketch), step.get("pieces", 1)
    if pieces > before:
        warn("%s: the face it lies on came apart, or another one lies in its plane now; it has the edge of one of them."
             % sketch.Label)  # fmt: skip
    return dict(_with(step, found), pieces=pieces)


def one_piece(names):
    if len(names) > 1:
        raise Trouble(trn(
            "outline() is the edge of one face, and this sketch lies on {n} face in one plane.",
            "outline() is the edge of one face, and this sketch lies on {n} faces in one plane.",
            len(names),
        ))


def outlines(shape):
    """[one closed outline, [Line | Arc | Cubic, ...]], the area on the left of each."""
    if "rim" not in shape:
        raise Trouble(tr("outline() is known only when the face is there."))
    return [drawn.unpacked(row) for row in json.loads(shape["rim"])]


def chain(shape):
    return [piece for outline in outlines(shape) for piece in outline]


def _with(step, rim):
    return dict(step, shapes=[dict(s, rim=rim) if s["kind"] == "outline" else s for s in step["shapes"]])


def _alike(a, b):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_alike(p, q) for p, q in zip(a, b))
    return not isinstance(a, list) and not isinstance(b, list) and abs(a - b) <= NEAR


def _face_of(sketch):
    """The edge of the face that the sketch is attached to, in the sketch's own x and y."""
    from . import follow

    if follow.DATA not in sketch.PropertiesList:
        sketch.positionBySupport()  # (it was attached just now, and is computed later)
    obj, name = _support(sketch)
    face = obj.Shape.getElement(name).copy()
    face.Placement = sketch.Placement.inverse().multiply(face.Placement)
    high = max(abs(v) for v in (face.BoundBox.ZMin, face.BoundBox.ZMax))
    if high > 1e-5:
        raise Trouble(tr("the sketch does not lie in its face any more ({distance} mm off).", distance="%.4g" % (high),))
    lines, corners = [], drawings.Known()
    for wire in face.Wires:
        lines += [row[1:] for row in drawings.along_wire(wire, drawings.Known(), corners)]
    if sum(drawn.size(row) for _a, _b, row in lines) < 0:  # (the face looks away from the sketch)
        lines = [(b, a, [drawings.turned(piece) for piece in reversed(row)]) for a, b, row in lines]
    rows = [_from_corner(row) for row in drawn.around(lines)]
    if not rows:
        raise Trouble(tr("the edge of this face could not be read."))
    return json.dumps([drawn.packed(row) for row in rows], separators=(",", ":"))


def _support(sketch):
    found = [(obj, name) for obj, names in sketch.AttachmentSupport for name in names if name.startswith("Face")]
    if len(found) != 1:
        raise Trouble(tr("the face that the sketch lies on is not there any more."))
    return found[0]


def _pieces(sketch):
    """How many flat faces of the part lie in the sketch's plane and look the same way as its own."""
    obj, name = _support(sketch)
    own = obj.Shape.getElement(name)
    way, spot = own.normalAt(0, 0), own.CenterOfMass
    flat = [face for face in obj.Shape.Faces if type(face.Surface).__name__ == "Plane"]
    return sum(face.normalAt(0, 0).dot(way) > 1 - 1e-9 and abs((face.CenterOfMass - spot).dot(way)) < 1e-6 for face in flat)


def _from_corner(row):
    """The outline from its leftmost, lowest corner on: the same face has the same first curve each time."""
    k = min(range(len(row)), key=lambda i: (round(row[i].a[0], 6), round(row[i].a[1], 6)))
    return row[k:] + row[:k]


def moved_to_use(steps, out):
    """The face counts as it is when the sketch is used first: such a sketch goes to right before that step in `steps`."""
    for i, step in enumerate(steps):
        if step["op"] == "sketch" and asked(step) and _names(out, step["id"]):
            later = steps[i + 1 :]
            if any(s["op"] not in STILL for s in later) and not any(_names(s, step["id"]) for s in later):
                steps.append(steps.pop(i))
                return


def _names(thing, wanted):
    if isinstance(thing, dict):
        return any(_names(v, wanted) for k, v in thing.items() if k not in ("id", "key", "title", "file", "text", "note"))
    if isinstance(thing, (list, tuple)):
        return any(_names(v, wanted) for v in thing)
    return thing == wanted
