# SPDX-License-Identifier: LGPL-2.1-or-later
"""A hole or a cut that no longer cuts anything, shown yellow in the timeline.

The part was made smaller in an earlier step and the holes are beside it now: FreeCAD calls
them fine and the screw holes were simply gone from the part, without a word (2026-12-21).
problem(obj) is asked for every step at every refresh of the timeline, so the answer is kept
while the step's shape is the same, and volumes are only compared when the step left the part
with as many faces, edges and corners as it had.
"""

SUBTRACTIVE = ("PartDesign::Hole", "PartDesign::Pocket", "PartDesign::Groove", "PartDesign::Subtractive")
_KNOWN = {}  # (design, step) -> (its shape's and its base's hash, the reason)


def problem(obj):
    """Why this step does nothing, or ""."""
    try:
        if not obj.TypeId.startswith(SUBTRACTIVE):
            return ""
        base = getattr(obj, "BaseFeature", None)
        if base is None or base.Shape.isNull() or obj.Shape.isNull():
            return ""
        key = (obj.Document.Name, obj.Name)
        stamp = (obj.Shape.hashCode(), base.Shape.hashCode())
        known = _KNOWN.get(key)
        if known is None or known[0] != stamp:
            known = _KNOWN[key] = (stamp, _reason(obj, base))
        return known[1]
    except Exception:
        return ""


def _reason(obj, base):
    a, b = obj.Shape, base.Shape
    if any(a.countElement(kind) != b.countElement(kind) for kind in ("Face", "Edge", "Vertex")):
        return ""
    size = b.Volume
    if abs(size - a.Volume) > 1e-9 * abs(size):
        return ""
    from . import extrude_bodies

    if extrude_bodies.followers_of(obj):
        return ""  # (one step over several bodies: it may cut another one)
    if obj.TypeId == "PartDesign::Hole":
        return "This hole is beside the part now and cuts nothing. Edit it and click its new place."
    return "This cut does not reach the part now and cuts nothing. Edit it, or delete it."
