# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step takes the place of another one that makes the same faces (FreeCAD's Fillet or Shell and Fission 180's own): the
sketches behind it lie as they did.

OpenCASCADE may give the plane of the same face other axes on the way, and the sketch on it turns by a half or a quarter
with them: a hole and a pocket behind a Fillet went to the other side of the part when its size grew from 1.5 to 2.5 mm
(random parts, 2027-01-01). So how the sketches lie is noted when a step is swapped (note), and a sketch that comes out of
the next recompute turned in its plane is turned back before what stands on it is computed (settle). picks.Keeper calls
settle and computed. In a timeline operation timeline_ops._hold_frames does the same for every sketch. No GUI code."""

import FreeCAD as App

from . import log, sketch_upright

_LAY = {}  # (design, sketch) -> (its placement, its offset, (middle, area) of its face) before the swap


def note(doc):
    """A step of the design is about to be swapped."""
    from . import timeline_ops

    for sketch in doc.findObjects("Sketcher::SketchObject"):
        key = (doc.Name, sketch.Name)
        try:
            if key not in _LAY and timeline_ops._on_a_face(sketch) and "Invalid" not in sketch.State:
                _LAY[key] = (
                    App.Placement(sketch.Placement),
                    App.Placement(sketch.AttachmentOffset),
                    timeline_ops._face_place(sketch),
                )
        except Exception:
            continue  # (its face is not there: nothing to hold it to)


def settle(sketch):
    """`sketch` was computed: turned back when it only turned in its plane. True when it was; it is computed again then."""
    key = (sketch.Document.Name, sketch.Name)
    if key not in _LAY or "Invalid" in sketch.State:
        return False
    from . import timeline_ops

    lay, offset, face = _LAY.pop(key)
    try:
        if not timeline_ops._on_a_face(sketch) or not sketch.AttachmentOffset.isSame(offset, 1e-9):
            return False  # (moved on its face by somebody, or put back already)
        if not sketch_upright.turned_in_plane(sketch, lay):
            return False
        if timeline_ops._turned_too(sketch.Placement.multiply(lay.inverse()), face, timeline_ops._face_place(sketch)):
            return False
        sketch_upright.lay_back(sketch, lay)
        sketch.recompute()
        return True
    except Exception as exc:
        log("%s: it may lie turned on its face: %s" % (sketch.Label, exc))
        return False


def computed(doc):
    """The design was computed: only the sketches that still wait are looked at later."""
    for key in [key for key in _LAY if key[0] == doc.Name]:
        sketch = doc.getObject(key[1])
        if sketch is None or not ({"Touched", "Invalid"} & set(sketch.State)):
            del _LAY[key]


def forget(doc_name):
    for key in [key for key in _LAY if key[0] == doc_name]:
        del _LAY[key]
