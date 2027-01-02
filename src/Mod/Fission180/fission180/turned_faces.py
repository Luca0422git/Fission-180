# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch whose face turned round: the plate under it was extruded up and is extruded down now, so
its end faces down. The sketch stays on that face and turns over with it, as in a mirror: a hole 25
from one edge is 25 from the other side of the origin. That is right by the face and may be wrong by
the person, so the step says it (timeline_ops.problem) until the drawing is changed or the face turns
back. Kept with what picks.py remembers of the face ("over": the drawing of then). No GUI code."""

import json
import zlib
from .i18n import tr

SAYS = (
    tr("The face it is on faces the other way now, and the sketch turned over with it: its drawing is "
    "mirrored. Check where it lies, and move it if it should be elsewhere.")
)


def _read(sketch, memory):
    """(what is remembered, the record of the one face the sketch is on or None)"""
    try:
        data = json.loads(getattr(sketch, memory, "") or "{}")
    except ValueError:
        return {}, None
    rows = data.get("AttachmentSupport") or []
    return data, rows[0][2] if len(rows) == 1 else None


def record(sketch, memory):
    return _read(sketch, memory)[1]


def compare(sketch, was, memory):
    """`was`: the record of its face before this recompute; the one of now is in `memory`."""
    if was is None or not ("over" in was or was.get("d")):
        return
    data, now = _read(sketch, memory)
    if now is None or not _same(was, now):
        return  # (put on another face, or not known to be the same one)
    over = was.get("over")
    if _turned(was, now):
        over = None if over else _drawing(sketch)
    elif over and over != _drawing(sketch):
        still = all(was.get(k) == now.get(k) for k in ("c", "s", "d"))
        over = None if still else _drawing(sketch)  # (the person changed it: seen)
    if over:
        now["over"] = over
        setattr(sketch, memory, json.dumps(data, sort_keys=True))


def _same(was, now):
    """The very same face, however it lies now."""
    from . import refind

    made = refind.origins_of(was)
    return bool(made) and "" not in made and was.get("mc") == 1 and made == refind.origins_of(now)


def _turned(was, now):
    if (
        was.get("k") != "Face"
        or was.get("t") != now.get("t")
        or not (was.get("d") and now.get("d"))
    ):
        return False
    return sum(a * b for a, b in zip(was["d"], now["d"])) < -0.9


def _drawing(sketch):
    """The curves of the sketch as they lie in its plane, as a number."""
    said = [
        "%.4f" % (round(number, 4) + 0.0)
        for geo in sketch.Geometry
        for spot in [getattr(geo, "Location", None), getattr(geo, "StartPoint", None),
                     getattr(geo, "EndPoint", None)] if spot is not None
        for number in spot
    ]  # fmt: skip
    said += ["%.4f" % getattr(geo, "Radius", 0.0) for geo in sketch.Geometry]
    said += [str(sketch.AttachmentOffset), str(sketch.MapReversed)]
    return zlib.crc32(" ".join(said).encode()) or 1


def problem(sketch, memory):
    return SAYS if '"over": ' in getattr(sketch, memory, "") else ""
