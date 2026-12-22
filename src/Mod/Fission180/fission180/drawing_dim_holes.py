# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a hole's size says besides its size (no Qt): "2x \u23008 THRU", "\u23005 \u21a7 10", "\u230011 \u21a7 6.5" (a
counterbore), "\u23005 THRU, M6x1 - 6H" (tapped).

An automatic drawing said "2x \u23008" and nothing on the sheet told that the holes go through
(drawings through the AI connector, 2026-12-22). The words are those of the Hole and Thread Note
(drawing_holenote.py), written as the dimension's Text after, so a person can change them in the
dimension's dialog. They follow the hole as long as nobody has: SAYS keeps what was written here.
"""

from . import drawing
from . import drawing_holenote as holenote
from . import drawing_holenote_core as hc

SAYS = "Fission180HoleSays"  # the text after that Fission 180 wrote on a hole's dimension


def words(info, radius, fmt):
    """The text after the size of the circle of `radius` of a hole (`info`:
    drawing_holenote_core), "" for a shaft."""
    if not info:
        return ""

    def is_of(key):
        return abs((info.get(key) or 0.0) / 2.0 - radius) <= holenote.TOL

    thread = info.get("thread")
    if thread and not thread.get("internal", True):
        return ""
    if is_of("diameter"):
        text = _extent(info.get("through"), info.get("depth"), fmt)
        if thread:
            text += ", " + hc._thread_text(thread)
            if thread.get("depth") is not None:
                text += _extent(False, thread["depth"], fmt)
        return text
    if info.get("hole_type") == "counterbore" and is_of("cbore_diameter"):
        return _extent(False, info.get("cbore_depth"), fmt)
    if info.get("hole_type") == "countersink" and is_of("csink_diameter"):
        return " X %g\u00b0" % round(info.get("csink_angle") or 90.0, 2)
    return ""


def _extent(through, depth, fmt):
    if through:
        return " THRU"
    return " %s %s" % (hc.DEPTH, fmt(depth)) if depth else ""


def says(view, centre, radius, known=None):
    """`words` for a circle of a view (its own unscaled coordinates). known: a dict to keep for
    the other circles of the same view."""
    known = {} if known is None else known
    if "middle" not in known:
        known["middle"] = drawing.centre_of(view)
    info = holenote.find(view, centre, radius, known["middle"], known)[0]
    if info and not info.get("through"):
        # (a Hole step 20 deep in a plate of 12 goes through it)
        if _shape_through(view, centre, info, known):
            info = dict(info, through=True)
    return words(info, radius, holenote._fmt_for(view)[0])


def _shape_through(view, centre, info, known):
    point, direction = holenote._sight(view, centre, known["middle"])
    for body in holenote._bodies(view):
        found = holenote._round_hole(body, None, point, direction, info["diameter"] / 2.0, known)
        if found is not None:
            return bool(found[0].get("through"))
    return False


def _circle(dim):
    """(view, centre, radius) of the hole's circle a diameter is on, or None."""
    if dim.Type != "Diameter" or not dim.References2D:
        return None
    view, subs = dim.References2D[0]
    info = drawing.edge_info(view, subs if isinstance(subs, str) else list(subs)[0])
    if info is None or info["kind"] != "circle":
        return None
    return view, info["center"], info["radius"]


def put(dim):
    """Let a new diameter say how deep its hole goes. True when it says something."""
    from . import drawing_annot

    found = _circle(dim)
    text = says(*found) if found else ""
    if not text:
        return False
    data = drawing_annot.dimension_settings(dim)
    if data["suffix"]:
        return False
    drawing._add(dim, "App::PropertyString", SAYS, text)
    drawing_annot.set_dimension_settings(dim, dict(data, suffix=text))
    return True


def follow(dim):
    """The words of a diameter `put` was used on, after the hole changed; not once a person has
    written something else there. True when they changed."""
    from . import drawing_annot

    was = drawing._get(dim, SAYS, "")
    if not was:
        return False
    data = drawing_annot.dimension_settings(dim)
    found = _circle(dim) if data["suffix"] == was else None
    text = says(*found) if found else ""
    if not text or text == was:
        return False
    drawing._add(dim, "App::PropertyString", SAYS, text)
    drawing_annot.set_dimension_settings(dim, dict(data, suffix=text))
    return True


def depths_in(text):
    """The numbers of a dimension's text after that are depths ("THRU, M6x1 - 6H" has none)."""
    import re

    said = str(text).replace(",", ".")
    return [float(n) for n in re.findall(hc.DEPTH + r"\s*(\d+(?:\.\d+)?)", said)]
