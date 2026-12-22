# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the step a call just made is, in a few words for the answer (2026-12-22): the holes and
their sizes, the edges a fillet rounded, whether a sketch has areas to extrude. The numbers an
AI otherwise asked for in a second call (inspect_design, get_sketch). Needs FreeCAD objects,
imports none of it; never raises."""

from .. import warn


def _num(value):
    return "%.4g" % float(getattr(value, "Value", value))


def _of(obj, name, default=None):
    try:
        return getattr(obj, name)
    except Exception:
        return default


def _sketch(obj):
    from .actions import verify_actions

    areas = int(verify_actions.closed_areas(obj) or 0)
    free = _of(obj, "FullyConstrained")
    words = "%d closed area%s" % (areas, "" if areas == 1 else "s") if areas else "no closed area"
    return words + ("" if free is None or free else ", not fully constrained")


def _hole(obj):
    cut = _of(obj, "AddSubShape")
    count = len(cut.Solids) if cut is not None and not cut.isNull() else 0
    text = "%d hole%s, " % (count, "" if count == 1 else "s") if count else ""
    text += "%s mm" % _num(obj.Diameter)
    size = str(_of(obj, "ThreadSize") or "")
    if str(_of(obj, "ThreadType", "None")) != "None" and size and size != "None":
        text += " (%s %s)" % (size, "tapped" if _of(obj, "Threaded") else "clearance")
    if str(_of(obj, "DepthType")) == "Dimension":
        text += ", %s deep" % _num(obj.Depth)
    else:
        text += " through"
    kind = str(_of(obj, "HoleCutType", "None"))
    if kind != "None":
        text += ", head %s mm wide" % _num(obj.HoleCutDiameter)
        if float(_of(obj, "HoleCutDepth", 0) or 0) and "ountersink" not in kind:
            text += " and %s deep" % _num(obj.HoleCutDepth)
    return text


# the one size that says most of a step, for the timeline's rows (a new step's answer has it in
# its title): type -> (property, what it is)
_SIZE = {
    "PartDesign::Pad": ("Length", ""),
    "PartDesign::Pocket": ("Length", " deep"),
    "PartDesign::Thickness": ("Value", " wall"),
    "PartDesign::Revolution": ("Angle", ""),
}


def row(obj):
    """What a step of the timeline is, for a list of them: words(), else its main size."""
    said = words(obj)
    if said:
        return said
    try:
        prop, what = _SIZE.get(obj.TypeId, ("", ""))
        if not prop or (prop == "Length" and str(getattr(obj, "Type", "Length")) != "Length"):
            return ""
        unit = "degrees" if prop == "Angle" else "mm"
        return "%s %s%s" % (_num(getattr(obj, prop)), unit, what)
    except Exception as exc:
        warn("AI: the size of %s: %s" % (getattr(obj, "Name", "a step"), exc))
        return ""


def words(obj):
    """ "4 holes, 6.6 mm (M6 clearance) through, head 11 mm wide and 6.4 deep" or ""."""
    try:
        type_id = obj.TypeId
        if type_id == "Sketcher::SketchObject":
            return _sketch(obj)
        if type_id == "PartDesign::Hole":
            return _hole(obj)
        if type_id in ("PartDesign::Fillet", "PartDesign::Chamfer"):
            count = len([s for s in obj.Base[1] if s.startswith("Edge")])
            return "%d edge%s" % (count, "" if count == 1 else "s") if count else ""
    except Exception as exc:
        warn("AI: the words for %s: %s" % (getattr(obj, "Name", "a step"), exc))
    return ""
