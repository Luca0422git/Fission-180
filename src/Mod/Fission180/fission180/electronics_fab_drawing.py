# SPDX-License-Identifier: LGPL-2.1-or-later
"""The board's two sides in real size on paper (a PDF), from its fabrication files: to print and lay the parts on before the
board is ordered. Works without a window; the words are in the program's own letters, so no font is needed.

    drawing_pdf(fab_view.read(made), "Lamp")      the PDF's bytes; b"" when the board's outline is not closed"""

# Only the AI's tools make this PDF, and the board's own letters are Latin ones: its words stay English.
# no-tr: begin

from . import electronics_draw as draw
from .compat import QtCore, QtGui
from .ecad import fab_view

MM = 1_000_000
DOTS = 1200  # for an inch
PAPER = ((QtGui.QPageSize.A4, 210.0, 297.0), (QtGui.QPageSize.A3, 297.0, 420.0))  # mm
SMALLER = (1.0, 0.5, 0.25, 0.1)
EDGE, HEAD, FOOT = 10.0, 16.0, 16.0  # mm of the paper kept free; for the title, for the measuring line


def paper_for(wide, high):
    """(page size, page's width, height, lying down, scale) for a board of so many mm: real size wherever A4 or A3 has room."""
    lying = wide > high
    for size, w, h in PAPER:
        page = (h, w) if lying else (w, h)
        room = min((page[0] - 2 * EDGE) / wide, (page[1] - HEAD - FOOT) / high)
        if room >= 1:
            return size, page[0], page[1], lying, 1.0
    return size, page[0], page[1], lying, next((one for one in SMALLER if one <= room), room)


def _side(sheets, side):
    """[Item]: the pads in grey, the silkscreen and the outline, the holes as rings."""
    made = []
    for kind, colour in (("mask", "#c4c8ce"), ("silk", "#000000"), ("edge", "#000000"), ("drill", "#ffffff")):
        for sheet in sheets:
            if sheet.kind != kind or (kind in ("mask", "silk") and sheet.side != side):
                continue
            made.append((colour, [draw.Item(None, kind, sheet.prims())]))
            if kind == "drill":
                rings = [("line", list(ring) + [ring[0]], MM // 10, None) for prim in sheet.prims() if prim[0] == "area" for ring in prim[1]]
                made.append(("#000000", [draw.Item(None, kind, rings)]))
    return made


def drawing_pdf(sheets, title):
    board = fab_view.outline(sheets)
    if not board:
        return b""
    x1, y1, x2, y2 = fab_view.poly.bounds(board)
    size, wide, high, lying, scale = paper_for((x2 - x1) / MM, (y2 - y1) / MM)
    data = QtCore.QByteArray()
    buffer = QtCore.QBuffer(data)
    buffer.open(QtCore.QIODevice.WriteOnly)
    pdf = QtGui.QPdfWriter(buffer)
    pdf.setTitle(title)
    pdf.setCreator("Fission 180")
    pdf.setResolution(DOTS)
    way = QtGui.QPageLayout.Landscape if lying else QtGui.QPageLayout.Portrait
    pdf.setPageLayout(QtGui.QPageLayout(QtGui.QPageSize(size), way, QtCore.QMarginsF(0, 0, 0, 0)))
    k = DOTS / 25.4 / MM  # dots for a nanometre of the paper
    palette = draw.Palette("light")
    painter = QtGui.QPainter(pdf)
    try:
        for side in ("top", "bottom"):
            if side == "bottom":
                pdf.newPage()
            words = "%s, seen from %s, " % (title, "above" if side == "top" else "below")
            words += "real size (1:1)" if scale == 1.0 else "at %g %% of its size: too big for A3" % round(100 * scale, 1)
            low = high - 9
            text = lambda x, y, what, tall: ("text", x * MM, y * MM, what, tall * MM, None, 0, "left", "middle")  # noqa: E731
            line = lambda *points: ("line", [(x * MM, y * MM) for x, y in points], MM // 5, None)  # noqa: E731
            notes = [
                text(EDGE, 10, words, 3.5),
                line((EDGE, low), (EDGE + 50, low)),
                line((EDGE, low - 1.5), (EDGE, low + 1.5)),
                line((EDGE + 50, low - 1.5), (EDGE + 50, low + 1.5)),
                text(EDGE + 53, low, "This line is 50 mm long. If it is not on your paper, print again without fitting to the page.", 2.4),
            ]
            painter.save()
            painter.scale(k, k)
            draw.paint_items(painter, [draw.Item(None, "words", notes)], palette, k, own="#000000")
            painter.restore()
            painter.save()
            painter.translate(wide / 2 * MM * k, (HEAD + high - FOOT) / 2 * MM * k)
            painter.scale((-1 if side == "bottom" else 1) * scale * k, scale * k)
            painter.translate(-(x1 + x2) / 2, -(y1 + y2) / 2)
            for colour, items in _side(sheets, side):
                draw.paint_items(painter, items, palette, scale * k, own=colour)
            painter.restore()
    finally:
        painter.end()
        buffer.close()
    return bytes(data)
# no-tr: end
