# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the step a call just made is, in a few words for the answer (2026-12-22): the holes and
their sizes, the edges a fillet rounded, whether a sketch has areas to extrude. The numbers an
AI otherwise asked for in a second call (inspect_design, get_sketch). Needs FreeCAD objects,
imports none of it; never raises."""

from .. import warn
# no-tr: begin (an AI reads what follows, always in English)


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


def _hole_size(obj):
    """ "M5x0.8 clearance (normal fit), 5.5 mm across": the size a standard hole really got
    ("make the holes fit M5" once left them M6 and said Done), or "6 mm across"."""
    from .. import hole

    o, across = hole.read(obj), _num(obj.Diameter)
    thread = str(o["designation"] or o["size"])
    if o["tap_type"] == "clearance":
        return "%s clearance (%s fit), %s mm across" % (thread, o["fit"], across)
    if o["tap_type"] == "tapped":
        return "%s tapped, drilled %s mm" % (thread, across)
    return "%s mm across" % across


def _hole(obj):
    cut = _of(obj, "AddSubShape")
    count = len(cut.Solids) if cut is not None and not cut.isNull() else 0
    text = "%d hole%s, " % (count, "" if count == 1 else "s") if count else ""
    text += _hole_size(obj)
    if str(_of(obj, "DepthType")) == "Dimension":
        text += ", %s deep" % _num(obj.Depth)
    else:
        text += ", through"
    kind = str(_of(obj, "HoleCutType", "None"))
    if kind != "None":
        text += ", head %s mm wide" % _num(obj.HoleCutDiameter)
        if float(_of(obj, "HoleCutDepth", 0) or 0) and "ountersink" not in kind:
            text += " and %s deep" % _num(obj.HoleCutDepth)
    return text


def _blend_size(obj):
    """ "radius 10 mm", "1 mm", "1 x 2 mm" or "1 mm at 30 degrees"."""
    if obj.TypeId == "PartDesign::Fillet":
        return "radius %s mm" % _num(obj.Radius)
    kind = str(_of(obj, "ChamferType", ""))
    if kind == "Two distances":
        return "%s x %s mm" % (_num(obj.Size), _num(obj.Size2))
    if kind == "Distance and Angle":
        return "%s mm at %s degrees" % (_num(obj.Size), _num(obj.Angle))
    return "%s mm" % _num(obj.Size)


def _faces_rounded(obj):
    """ "every edge of 2 faces, 10 in all, also round the 2 holes in them": a fillet by faces."""
    base, names = obj.Base
    faces = [base.Shape.getElement(n) for n in names if n.startswith("Face")]
    if not faces:
        return ""
    edges = {edge.hashCode() for face in faces for edge in face.Edges}
    holes = sum(len(face.Wires) - 1 for face in faces)
    text = "every edge of %d face%s, %d in all" % (
        len(faces), "" if len(faces) == 1 else "s", len(edges))  # fmt: skip
    if holes:
        text += ", also round the %s in %s (only outside: edges with on_faces, loop outer)" % (
            "hole" if holes == 1 else "%d holes" % holes, "it" if len(faces) == 1 else "them")  # fmt: skip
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


def picked_edges(obj):
    """(the solid before, ["Edge3", ...]) of a fillet or chamfer, FreeCAD's or Fission 180's own
    (fillet_sets: two distances, chamfers of round edges); (None, []) of another step."""
    if obj.TypeId in ("PartDesign::Fillet", "PartDesign::Chamfer"):
        base, names = obj.Base
    elif _of(obj, "Fission180Blend") and _of(obj, "Picks"):
        base, names = obj.Picks
    else:
        return None, []
    return base, [n for n in names if n.startswith("Edge")]


def words(obj):
    """ "4 holes, M6x1 clearance (normal fit), 6.6 mm across, through, head 11 mm wide" or ""."""
    try:
        type_id = obj.TypeId
        if type_id == "Sketcher::SketchObject":
            return _sketch(obj)
        if type_id == "PartDesign::Hole":
            return _hole(obj)
        if type_id in ("PartDesign::Fillet", "PartDesign::Chamfer"):
            if not picked_edges(obj)[1]:
                return _faces_rounded(obj)
            count = len(picked_edges(obj)[1])
            return "%d edge%s, %s" % (count, "" if count == 1 else "s", _blend_size(obj))
        count = len(picked_edges(obj)[1])  # (Fission 180's own: two distances, round edges)
        if count:
            return "%d edge%s" % (count, "" if count == 1 else "s")
    except Exception as exc:
        warn("AI: the words for %s: %s" % (getattr(obj, "Name", "a step"), exc))
    return ""
