# SPDX-License-Identifier: LGPL-2.1-or-later
"""The lines that a DXF file shows, as rows of lines, arcs and cubic pieces in mm. Pure logic, no FreeCAD; the file is
read by dxf_read_core.py, and nothing that it names elsewhere is opened."""

import re

from .. import dxf_read_core as core
from . import drawn
from .shapes import Line, cubics
from .text import Trouble
from ..i18n import tr

FLAT = 1e-6  # mm: a curve that leaves its height by more does not lie flat
MOST = 60000  # lines and curves in one file
TEXTS = ("TEXT", "MTEXT", "ATTRIB")
MARKS = ("DIMENSION", "LEADER", "MLEADER", "TOLERANCE")
GAPS = re.compile("DASH|HIDDEN|CENTER|DOT|PHANTOM|BORDER|DIVIDE|^ACAD_ISO")  # line types of a file that lacks their table


class Page:
    def __init__(self):
        self.rows = []  # [(layer, pieces)]
        self.layers = []  # the names of the layers that have a line, in order
        self.left = {}
        self.off = set()  # layers that are switched off
        self.unit = None  # mm, None when the file does not say what its numbers are
        self.through = 0  # splines of which only the points are known

    def leave(self, what, many=1):
        if many:
            self.left[what] = self.left.get(what, 0) + many


def read(data):
    """The Page of a DXF's bytes. Trouble says why it cannot be read, after the name of the file."""
    from .. import insert

    try:
        drawing = core.read(data)
    except (core.DxfError, ValueError, OverflowError) as exc:
        raise Trouble(tr("it cannot be read ({error})", error=str(exc)[:100]))
    page = Page()
    page.unit = insert._dxf_unit_of(drawing) or (None if data.startswith(core.BINARY) else insert.dxf_head_unit(data[:200000]))
    scale = page.unit or 1.0
    if len(drawing.curves) > MOST:
        raise Trouble(tr("it has more than {most} lines and curves", most=MOST))
    for (layer, curve), line in zip(drawing.curves, drawing.lines):
        row = drawing.layers.get(layer.upper())
        if row is not None and (row.number(62) < 0 or row.flags(70) & 1):
            page.off.add(layer)
            page.leave("hidden")
            continue
        if layer not in page.layers:
            page.layers.append(layer)
        if drawing.dashed.get(line, bool(GAPS.search(line))):
            page.leave("dashed")
        elif not _is_flat(curve, scale):
            page.leave("tilted")
        else:
            page.through += curve[0] == "through"
            made = _pieces(curve, scale)
            if made:
                page.rows.append((layer, made))
    for kind, many in list(drawing.counts.items()) + list(drawing.unsupported.items()):
        if kind not in core.CURVES:
            what = "text" if kind in TEXTS else "dimensions" if kind in MARKS else "image" if kind == "IMAGE" else kind
            page.leave(what, many)
    return page


def _is_flat(curve, scale):
    if curve[0] == "conic":
        return max(abs(curve[2][2]), abs(curve[3][2])) * scale <= FLAT
    points = curve[1:3] if curve[0] == "line" else curve[3] if curve[0] == "spline" else curve[1]
    return (max(p[2] for p in points) - min(p[2] for p in points)) * scale <= FLAT


def _pieces(curve, scale):
    def flat(p):
        return p[0] * scale, p[1] * scale

    kind = curve[0]
    if kind == "line":
        return [Line(flat(curve[1]), flat(curve[2]))]
    if kind == "conic":
        return drawn.conic(*(flat(p) for p in curve[1:4]), *curve[4:])
    if kind == "spline":
        _kind, degree, knots, poles, weights = curve
        return drawn.spline(degree, knots, [flat(p) for p in poles], weights)
    points = [flat(p) for p in curve[1]]
    points = [p for i, p in enumerate(points) if not i or drawn.math.dist(p, points[i - 1]) > 1e-7]
    if len(points) < 2:
        return []
    if len(points) > 3 and drawn.math.dist(points[0], points[-1]) <= 1e-7:
        return cubics(points[:-1], True)
    return cubics(points)
