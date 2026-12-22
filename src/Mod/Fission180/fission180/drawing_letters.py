# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the letter of a detail's circle stands on its parent view (no Qt).

TechDraw writes it at the circle's right, wherever that is: on the lid's section it lay on the hatched
wall. Its parent view's HighlightAdjust turns it round the circle, one angle for all the circles of
a view. Here the first of eight places is taken where no letter lies on a line of the part or on
another text. ANGLE on the parent view keeps it (the window's HighlightAdjust follows it, the DXF
and the PDF without the window read it); a view without it, from before, stays as it was.
"""

import math

from . import drawing

ANGLE = "Fission180LetterAngle"
ANGLES = (0.0, 45.0, 315.0, 90.0, 270.0, 135.0, 225.0, 180.0)
# (measured on the window's sheet, 2026-12-22, for letters 5 mm high: from the circle's edge to the
# letter's left end and foot; TechDraw hangs the box of its text there)
IN, UP, DOWN = 0.126, 0.6, 1.2


def details_of(view):
    return [
        v
        for v in drawing.all_views(drawing.page_of(view))
        if v.TypeId == drawing.DETAIL
        and drawing.same(drawing._get(v, "BaseView", None), view)
        and drawing._get(v, "Visibility", True)
    ]


def angle_of(view):
    if ANGLE in view.PropertiesList:
        return float(drawing._value(getattr(view, ANGLE)))
    try:
        return float(drawing._value(view.ViewObject.HighlightAdjust))
    except Exception:
        return 0.0


def spot(detail, high, angle=None):
    """(x, y) on the sheet: the left end of the foot of a detail's letter."""
    parent = detail.BaseView
    angle = (angle_of(parent) if angle is None else angle) % 360.0
    x, y = drawing.local_to_page(parent, (detail.AnchorPoint.x, detail.AnchorPoint.y))
    r = drawing._value(detail.Radius) * drawing.scale_of(parent)
    a = math.radians(angle)
    x, y = x + r * math.cos(a) + IN * high, y + r * math.sin(a)
    if 90.0 < angle < 270.0:
        x -= drawing.text_width(detail.Reference, high) + 2.0 * IN * high
    return x, y + (UP if angle <= 180.0 else -DOWN) * high


def choose(view, high):
    """The angle at which the fewest letters of a view's details lie on something; the one it has
    when nothing is wrong there."""
    from . import drawing_check

    details = details_of(view)
    names = {d.Name for d in details}
    edges = drawing_check._edges(view)
    texts = [
        box
        for one in drawing_check.things(drawing.page_of(view))
        if one["name"] not in names
        for _text, box in one["ink"].texts
    ]
    best = None
    for angle in (angle_of(view) % 360.0,) + ANGLES:
        bad = 0
        for detail in details:
            x, y = spot(detail, high, angle)
            box = drawing_check.text_box(x, y, high, detail.Reference)
            bad += any(drawing_check.depth([p, q], box) > 0.05 * high for p, q in edges)
            bad += any(drawing_check.depth(other, box) > drawing_check.TOUCH for other in texts)
        if best is None or bad < best[0]:
            best = (bad, angle)
        if not bad:
            break
    return best[1]


def settle(view):
    """Turn the letters of a view's details to where they lie on nothing. True when they moved."""
    if not details_of(view) or not drawing.has_geometry(view):
        return False
    now, angle = angle_of(view), choose(view, drawing._label_size())
    if ANGLE in view.PropertiesList and abs(now - angle) < 1e-9:
        return False
    drawing._add(view, "App::PropertyFloat", ANGLE, angle)
    return True


def refresh(page):
    """The letters of the views `settle` was used on, after the design or the sheet changed."""
    changed = False
    for view in drawing.all_views(page):
        if ANGLE in view.PropertiesList:
            changed |= settle(view)
    return changed


def apply_look(view):
    """The window's side: the parent view's HighlightAdjust."""
    if ANGLE not in view.PropertiesList:
        return
    vo = getattr(view, "ViewObject", None)
    if vo is None or "HighlightAdjust" not in vo.PropertiesList:
        return
    if abs(float(drawing._value(vo.HighlightAdjust)) - angle_of(view)) > 1e-6:
        vo.HighlightAdjust = angle_of(view)
