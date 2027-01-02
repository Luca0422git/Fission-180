# SPDX-License-Identifier: LGPL-2.1-or-later
"""DIMENSIONS > Arrange Dimensions of the DRAWING workspace, the document side (the numbers:
drawing_arrange_core.py, the dialog: drawing_arrange_ui.py). Fusion: a base dimension stays, the
others stack away from it at one spacing (Stack), or come onto its line (Align)."""

import math

from . import drawing, drawing_annot
from . import drawing_arrange_core as core
from .i18n import tfmt, tr

SPACING = 8.0  # mm: Baseline's (drawing_annot_ui.STACK_SPACING)
TYPES = ("stack", "align")


def row(dim):
    """drawing_arrange_core's dict of a TechDraw dimension, or None when it has no line or
    arc to arrange (a radius, a diameter, a broken one)."""
    if not getattr(dim, "References2D", None):
        return None
    text = drawing_annot.dimension_line_offset(dim)
    kind = dim.Type
    try:
        if kind in ("Distance", "DistanceX", "DistanceY"):
            a, b = drawing_annot.dimension_points(dim)
            direction = {"DistanceX": (1.0, 0.0), "DistanceY": (0.0, 1.0)}.get(
                kind, (b[0] - a[0], b[1] - a[1])
            )
            return {"kind": "line", "a": a, "b": b, "direction": direction, "text": text}
        if kind in ("Angle", "Angle3Pt"):
            x, y = drawing.view_position(dim.References2D[0][0])
            a, b, corner = [(x + p.x, y - p.y) for p in dim.getAnglePoints()[:3]]
            return {"kind": "angle", "a": a, "b": b, "center": corner, "text": text}
    except Exception:
        return None
    return None


def least_spacing(dims):
    """The spacing under which the values would touch the next dimension's line."""
    size = 0.0
    for dim in dims:
        view = getattr(dim, "ViewObject", None)
        size = max(size, drawing._value(getattr(view, "Fontsize", 0.0)) if view else 0.0)
    return math.ceil((size or 3.5) * 1.2 * 10.0) / 10.0


def places(base, others, mode="stack", spacing=SPACING):
    """[(dimension, its text's new place on the page)]; ArrangeError says why not."""
    if mode not in TYPES:
        raise core.ArrangeError(tr("Choose Stack or Align."))
    if mode == "stack":
        least = least_spacing([base] + list(others))
        if spacing < least - 1e-9:
            raise core.ArrangeError(
                tr("Closer than {least} mm the values would touch the lines: type more.", least="%g" % least)
            )
    first = row(base)
    if first is None:
        raise core.ArrangeError(tr("The base must be a length or an angle (not a radius or diameter)."))
    rows = []
    for dim in others:
        found = row(dim)
        why = core.fits(first, found) if found else tr("it has no dimension line to move")
        if why:
            raise core.ArrangeError(tfmt("{dimension}: {why}.", dimension=dim.Label, why=why))
        rows.append(found)
    return list(zip(others, core.arrange(first, rows, mode, spacing)))


def arrange(base, others, mode="stack", spacing=SPACING):
    """Move the dimensions (no transaction of its own). Returns how many moved."""
    found = places(base, others, mode, spacing)
    for dim, at in found:
        drawing.place_dimension(dim, at)
    return len(found)


def dimension_at(page, point, tol=3.0):
    """The length or angle dimension whose line, arc, extension lines or value is near a page
    point, or None."""
    from . import drawing_annot_ui

    found = drawing_annot_ui.linear_dimension_at(page, point, tol)
    if found is not None:
        return found
    best = None
    for dim in drawing.annotations(page):
        if dim.TypeId != drawing.DIMENSION:
            continue
        data = row(dim)
        if data is None:
            continue
        x, y = data["text"]
        d = math.hypot(point[0] - x, point[1] - y)
        if data["kind"] == "angle":
            c = data["center"]
            start, width = core.sweep(data)
            around = math.degrees(math.atan2(point[1] - c[1], point[0] - c[0]))
            if (around - start) % 360.0 <= width:
                radius = math.hypot(x - c[0], y - c[1])
                d = min(d, abs(math.hypot(point[0] - c[0], point[1] - c[1]) - radius))
        else:
            u = core._unit(data["direction"])
            n = (-u[1], u[0])
            level = core._dot(data["text"], n)
            along = sorted((core._dot(data["a"], u), core._dot(data["b"], u)))
            if along[0] <= core._dot(point, u) <= along[1]:
                d = min(d, abs(core._dot(point, n) - level))
        if d <= tol and (best is None or d < best[0]):
            best = (d, dim)
    return best[1] if best else None
