# SPDX-License-Identifier: LGPL-2.1-or-later
"""Steps FreeCAD calls fine that are not, shown yellow in the timeline.

- A hole or a cut that no longer cuts anything. The part was made smaller in an earlier step
  and the holes are beside it now: the screw holes were simply gone from the part, without a
  word (2026-12-21).
- A sweep or a pipe that runs through itself. Its path was made tighter than it is wide by a
  later change of the sketch: FreeCAD builds it inside out (sweep.folded, pipe.folded).

problem(obj) is asked for every step at every refresh of the timeline, so the answer is kept
while the step's shape is the same, and volumes are only compared when the step left the part
with as many faces, edges and corners as it had.
"""

from . import shape_id

SUBTRACTIVE = ("PartDesign::Hole", "PartDesign::Pocket", "PartDesign::Groove", "PartDesign::Subtractive")
PIPES = ("PartDesign::AdditivePipe", "PartDesign::SubtractivePipe", "PartDesign::FeaturePython")
_KNOWN = {}  # (design, step) -> (its shape and its base's (shape_id), the reason)


def problem(obj):
    """Why this step does nothing, or what is wrong with what it made; or ""."""
    try:
        cuts = obj.TypeId.startswith(SUBTRACTIVE) or _code_cuts(obj)
        swept = obj.TypeId in PIPES and _swept(obj)
        if not (cuts or swept) or obj.Shape.isNull():
            return ""
        base = getattr(obj, "BaseFeature", None)
        if base is not None and base.Shape.isNull():
            base = None
        key = (obj.Document.Name, obj.Name)
        stamp = (shape_id.of(obj.Shape), shape_id.of(base.Shape if base is not None else None))
        known = _KNOWN.get(key)
        if known is None or known[0] != stamp:
            if known is None:
                _forget_closed()
            said = swept.folded(obj) if swept else ""
            if not said and cuts and base is not None:
                said = _reason(obj, base)
            known = _KNOWN[key] = (stamp, said)
        return known[1]
    except Exception:
        return ""


def _code_cuts(obj):
    """True for a Code step that cuts (code_step.py)."""
    return getattr(obj, "Fission180Type", "") == "Code" and obj.Operation == "cut"


def _swept(obj):
    """The module that made this sweep or pipe, or None."""
    from . import pipe, sweep

    if pipe.is_pipe(obj):
        return pipe
    return sweep if sweep.is_sweep(obj) else None


def _forget_closed():
    """The kept shapes of designs that are closed go."""
    import FreeCAD as App

    still = App.listDocuments()
    for key in [k for k in _KNOWN if k[0] not in still]:
        del _KNOWN[key]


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
