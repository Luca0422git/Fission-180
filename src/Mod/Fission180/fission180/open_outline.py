# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude and Revolve with nothing to pick: the newest sketch in view has no closed area. The
dialog asked to "click inside sketch areas (shaded blue)" while there was none, and a beginner
who had left a gap in the outline was stuck (2026-12-21). hint(doc) says what is open."""

from . import open_outline_core as core
from . import warn


def hint(doc):
    """What to tell the person when no profile can be picked, or "" (the newest sketch in
    view has an area, or there is none)."""
    try:
        sketch = _newest(doc)
        if sketch is None or not sketch.InternalShape.isNull() and sketch.InternalShape.Faces:
            return ""
        return why(sketch)
    except Exception as exc:
        warn("open outline: %s" % exc)
        return ""


def _newest(doc):
    """The sketch in view that was made last and that no step uses yet."""
    found = [
        s
        for s in doc.findObjects("Sketcher::SketchObject")
        if s.ViewObject is not None
        and s.ViewObject.Visibility
        and not any(o.TypeId.startswith("PartDesign::") and o.TypeId != "PartDesign::Body" for o in s.InList)
    ]
    return max(found, key=lambda s: s.ID, default=None)


def why(sketch):
    """Why this sketch has no closed area."""
    from . import design_units, timeline_ops

    curves = []
    construction = 0
    for i, geometry in enumerate(sketch.Geometry):
        if geometry.TypeId == "Part::GeomPoint":
            continue
        if sketch.getConstruction(i):
            construction += 1
            continue
        edge = geometry.toShape()
        points = [tuple(v.Point) for v in edge.Vertexes] or [(0.0, 0.0, 0.0)]
        curves.append((points[0], points[-1]))
    return core.words(
        timeline_ops.shown_label(sketch),
        len(curves),
        construction,
        core.open_ends(curves),
        lambda mm: design_units.length_text(mm, sketch.Document),
    )
