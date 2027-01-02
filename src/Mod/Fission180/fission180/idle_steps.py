# SPDX-License-Identifier: LGPL-2.1-or-later
"""Steps FreeCAD calls fine that are not, shown yellow in the timeline.

- A hole or a cut that no longer cuts anything. The part was made smaller in an earlier step
  and the holes are beside it now: the screw holes were simply gone from the part, without a
  word (2026-12-21).
- A step that uses another part and came out other than it was saved (other_than_saved.py).
- A sweep or a pipe that runs through itself. Its path was made tighter than it is wide by a
  later change of the sketch: FreeCAD builds it inside out (sweep.folded, pipe.folded).

problem(obj) is asked for every step at every refresh of the timeline, so the answer is kept
while the step's shape is the same, and volumes are only compared when the step left the part
with as many faces, edges and corners as it had.
"""

from . import other_than_saved, shape_id
from .i18n import tr

SUBTRACTIVE = ("PartDesign::Hole", "PartDesign::Pocket", "PartDesign::Groove", "PartDesign::Subtractive")
PIPES = ("PartDesign::AdditivePipe", "PartDesign::SubtractivePipe", "PartDesign::FeaturePython")
_KNOWN = {}  # design -> {step: (its shape and its base's (shape_id), the reason)}


def problem(obj):
    """Why this step does nothing, or what is wrong with what it made; or ""."""
    try:
        other = other_than_saved.words(obj)
        if other:
            return other
        cuts = obj.TypeId.startswith(SUBTRACTIVE) or _code_cuts(obj)
        swept = obj.TypeId in PIPES and _swept(obj)
        base = getattr(obj, "BaseFeature", None)
        if cuts and _all_gone(obj, base):
            return (tr("This cut takes the whole body away: nothing is left of it. Edit it: make the profile or the "
                    "distance smaller."))
        shell = obj.TypeId == "PartDesign::Thickness"
        thread = getattr(getattr(obj, "Proxy", None), "__module__", "").endswith(".thread")
        if not (cuts or swept or shell or thread) or obj.Shape.isNull():
            return ""
        if base is not None and base.Shape.isNull():
            base = None
        stamp = (shape_id.of(obj.Shape), shape_id.of(base.Shape if base is not None else None))
        of_design = _KNOWN.get(obj.Document.Name)
        if of_design is None:
            _forget_closed()
            of_design = _KNOWN[obj.Document.Name] = {}
        known = of_design.get(obj.Name)
        if known is None or known[0] != stamp:
            said = swept.folded(obj) if swept else ""
            if not said and cuts and base is not None:
                said = _reason(obj, base)
            elif not said and shell and base is not None and _same(obj.Shape, base.Shape):
                said = tr("The wall is too thick for this body, so nothing was hollowed out. Edit it: type a thinner wall.")
            elif not said and thread and base is not None:
                said = _misfit(obj)
            known = of_design[obj.Name] = (stamp, said)
        return known[1]
    except Exception:
        return ""


def _misfit(obj):
    """A modeled thread that no longer fits what it is on: a rod or a hole made another size in an earlier step. (A
    thread put on a plain hole of its own size makes the hole narrower, as in Fusion: that is no misfit.)"""
    from . import thread

    for one, lay in zip(thread.computed(obj).get("threads", []), thread.layouts(obj)):
        radii = [corner[0] for corner in lay.corners]
        root = max(radii) if lay.internal else min(radii)
        half = abs(root - lay.crest) / 2.0
        if lay.internal and one["radius"] > root + half:
            return (tr("This thread is smaller than the hole it is in now, and makes the hole narrower. Edit it: pick the "
                    "size that fits, or make the hole smaller again."))
        if not lay.internal and one["radius"] < lay.crest - half:
            return (tr("This thread is thicker than the rod it is on now, and makes the rod thicker. Edit it: pick the "
                    "size that fits, or make the rod thicker again."))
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
    for name in [name for name in _KNOWN if name not in still]:
        del _KNOWN[name]


def _all_gone(obj, base):
    """A cut that left no solid of a body that had one: the body was simply not there any more."""
    return base is not None and bool(base.Shape.Solids) and obj.isValid() and not obj.Shape.Solids


def _same(a, b):
    """Two solids with the same number of faces, edges and corners, and the same volume."""
    if any(a.countElement(kind) != b.countElement(kind) for kind in ("Face", "Edge", "Vertex")):
        return False
    return abs(b.Volume - a.Volume) <= 1e-9 * abs(b.Volume)


def _reason(obj, base):
    if not _same(obj.Shape, base.Shape):
        return ""
    from . import extrude_bodies

    if extrude_bodies.followers_of(obj):
        return ""  # (one step over several bodies: it may cut another one)
    if obj.TypeId == "PartDesign::Hole":
        return tr("This hole is beside the part now and cuts nothing. Edit it and click its new place.")
    return tr("This cut does not reach the part now and cuts nothing. Edit it, or delete it.")
