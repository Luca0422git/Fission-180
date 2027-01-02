# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compares the bodies of an imported Partdown design with what the design's own export says they are (no Qt).

`expected`: {"use or use.inner": {"volume_mm3": 12.5, "bbox_mm": [x, y, z, x, y, z], "faces": 6, "title", "file"}}
as a design export's expected.json has it. `solids`: the bodies of its STEP file, matched by their boxes and volumes."""

import json
from ..i18n import tr

BOX = 0.01  # mm
VOLUME = 0.05  # percent
SHAPE = 0.01  # mm: how far a face of one solid may lie from the other's
PLACES = 300  # faces looked at, at most, of each of two solids


class CheckError(ValueError):
    """The file to compare with cannot be used; the message says why."""


def read_expected(text):
    """The rows of an expected.json, checked."""
    try:
        told = json.loads(text) if isinstance(text, str) else text
    except ValueError as exc:
        raise CheckError(tr("The expected values are not valid JSON: {error}", error=str(exc)))
    if not isinstance(told, dict):
        raise CheckError(tr("The expected values must be a list of parts by name."))
    out = {}
    for name, row in told.items():
        try:
            box = [float(v) for v in row["bbox_mm"]]
            out[str(name)] = {"volume_mm3": float(row["volume_mm3"]), "bbox_mm": box, "faces": row.get("faces")}
            if len(box) != 6:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise CheckError(tr("The expected values of {name} need volume_mm3 and six numbers in bbox_mm.", name=name))
    return out


def box_of(shape):
    b = shape.optimalBoundingBox(False, False)
    return [b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax]


def body_of(component):
    return next((o for o in component.Group if o.TypeId == "PartDesign::Body"), None)


def measured(component):
    """(solid in the design, its volume, its box) of a component."""
    from .. import bodies, mass_exact

    body = body_of(component)
    if body is None or body.Shape.isNull() or not body.Shape.Solids:
        return None, 0.0, None
    shape = bodies.global_shape(body)
    return shape, mass_exact.volume(body.Shape), box_of(shape)


def compare(used, expected=None, solids=None, tell=None):
    """[{"use", "ok", "volume", "volume_off" (percent), "box_off" (mm), "shape_off" (mm or None), "say"}] for every use
    of an import (Design.used) that the export knows; a use it names and the design lacks is a row with ok False. tell(name): before each one."""
    rows, boxes = [], {}
    for name, want in (expected or {}).items():
        if tell is not None:
            tell(name)
        part = used.get(name)
        row = {"use": name, "ok": False, "volume": 0.0, "volume_off": None, "box_off": None, "shape_off": None}
        rows.append(row)
        if part is None:
            row["say"] = tr("{name} is not in the design.", name=name)
            continue
        shape, volume, box = measured(part)
        if shape is None:
            row["say"] = tr("{part} has no solid.", part=part.Label)
            continue
        row["volume"] = volume
        row["volume_off"] = 100.0 * (volume / want["volume_mm3"] - 1.0) if want["volume_mm3"] else 0.0
        row["box_off"] = max(abs(a - b) for a, b in zip(box, want["bbox_mm"]))
        row["ok"] = abs(row["volume_off"]) <= VOLUME and row["box_off"] <= BOX
        if solids:
            other = nearest(solids, want, boxes)
            row["shape_off"] = apart(shape, other) if other is not None else None
            if row["shape_off"] is not None and row["shape_off"] > SHAPE:
                row["ok"] = False
        said = {"part": part.Label, "volume": "%+.4f" % row["volume_off"], "size": "%.4f" % row["box_off"]}
        if row["shape_off"] is None:
            row["say"] = tr("{part}: volume {volume} %, size within {size} mm", **said)
        else:
            row["say"] = tr(
                "{part}: volume {volume} %, size within {size} mm, faces within {faces} mm", faces="%.4f" % row["shape_off"], **said
            )
    return rows


def nearest(solids, want, boxes=None):
    """The solid of a STEP file that has this box and volume, or None. boxes: {place in the list: box}, kept from
    one call to the next (a box takes seconds where a solid has hundreds of faces)."""
    boxes = {} if boxes is None else boxes
    box, volume = want["bbox_mm"], want["volume_mm3"]
    found = []
    for i, solid in enumerate(solids):
        b = solid.BoundBox  # (quick, and never smaller than the solid, but far too large around some curved faces)
        rough = [b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax]
        if any(x > y + 0.5 for x, y in zip(rough[:3], box)) or any(x < y - 0.5 for x, y in zip(rough[3:], box[3:])):
            continue
        # (FreeCAD's own volume is up to some percent off on a solid of many free faces)
        off = abs(abs(solid.Volume) / volume - 1.0) if volume else 0.0
        if off < 0.2:
            found.append((round(off, 3), max(abs(x - y) for x, y in zip(rough, box)), i, solid))
    for _off, _rough, i, solid in sorted(found, key=lambda one: one[:3]):
        if i not in boxes:
            boxes[i] = box_of(solid)
        if max(abs(x - y) for x, y in zip(boxes[i], box)) < 0.5:
            return solid
    return None


def apart(a, b):
    """How far, in mm, a face of one of two solids lies from the other at most, looked at in a place inside each
    face (of PLACES of them). What only one of them has would say more, but OpenCASCADE needs many minutes for a
    boolean of two solids of hundreds of faces that are nearly the same."""
    return max(_farthest(a, b), _farthest(b, a))


def _farthest(solid, other):
    import Part

    from . import faces

    theirs = [(f, f.BoundBox) for f in other.Faces]
    whole, worst = Part.makeCompound([f for f, _box in theirs]), 0.0
    mine = solid.Faces
    for face in mine[:: max(1, -(-len(mine) // PLACES))]:
        point = faces.inside_point(face)[0]
        spot, best = Part.Vertex(point), None
        for one, box in theirs:
            if (box.XMin - SHAPE <= point.x <= box.XMax + SHAPE and box.YMin - SHAPE <= point.y <= box.YMax + SHAPE
                    and box.ZMin - SHAPE <= point.z <= box.ZMax + SHAPE):  # fmt: skip
                gap = one.distToShape(spot)[0]
                best = gap if best is None or gap < best else best
                if best < 1e-6:
                    break
        if best is None or best > SHAPE:
            best = whole.distToShape(spot)[0]
        worst = max(worst, best)
    return worst
