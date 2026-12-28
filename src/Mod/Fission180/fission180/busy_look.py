# SPDX-License-Identifier: LGPL-2.1-or-later
"""How the "it is working" line looks: the same in the window (busy.py), in the AI's line
(ai/alive.py) and in the small program beside the window (busy_box.py), which has no FreeCAD.
Qt's modules are handed in: each of the three has its own way to them."""

import math

LEFT = 12  # from the edge to the turning ring
RING = 14  # the ring's size
GAP = 10  # from the ring to the words
ABOVE = 9  # over and under the words
RADIUS = 6
TOP = 14  # from the 3D view's upper edge
MOST = 40  # the line leaves at least so much of the 3D view's width free
LEAST = 360  # and is no narrower than this
TURN_S = 1.1  # once round

# (what is used until the window has said its colours)
DARK = {"back": "#2b2f33", "line": "#0696d7", "text": "#e8e8e8", "family": "", "pixels": 13}


def font(QtGui, look):
    made = QtGui.QFont(look["family"]) if look.get("family") else QtGui.QFont()
    made.setPixelSize(max(8, int(look.get("pixels") or 13)))
    return made


def size(QtGui, look, words, widest):
    """(width, height) the line needs for `words`, at most `widest`."""
    metrics = QtGui.QFontMetrics(font(QtGui, look))
    wide = LEFT + RING + GAP + metrics.horizontalAdvance(words) + LEFT + 2
    return min(max(wide, LEAST), max(200, widest)), metrics.height() + 2 * ABOVE


def ring(QtCore, QtGui, painter, colour, x, y, seconds):
    """The turning ring, its box's corner at x, y."""
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    box = QtCore.QRectF(x + 1, y + 1, RING - 2, RING - 2)
    faint = QtGui.QColor(colour)
    faint.setAlpha(70)
    for shade, begin, span in ((faint, 0, 360 * 16), (QtGui.QColor(colour), None, -100 * 16)):
        pen = QtGui.QPen(shade, 2.2)
        pen.setCapStyle(QtCore.Qt.FlatCap if begin == 0 else QtCore.Qt.RoundCap)
        painter.setPen(pen)
        if begin is None:
            begin = int(-360 * 16 * math.fmod(seconds / TURN_S, 1.0)) + 90 * 16
        painter.drawArc(box, begin, span)
    painter.restore()


def paint(QtCore, QtGui, painter, look, width, height, words, seconds):
    """The whole line in a box of width x height."""
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.setPen(QtGui.QPen(QtGui.QColor(look["line"]), 1))
    painter.setBrush(QtGui.QColor(look["back"]))
    painter.drawRoundedRect(QtCore.QRectF(0.5, 0.5, width - 1, height - 1), RADIUS, RADIUS)
    ring(QtCore, QtGui, painter, look["line"], LEFT, (height - RING) / 2.0, seconds)
    painter.setFont(font(QtGui, look))
    painter.setPen(QtGui.QColor(look["text"]))
    left = LEFT + RING + GAP
    room = QtCore.QRect(left, 0, width - left - LEFT + 2, height)
    shown = painter.fontMetrics().elidedText(words, QtCore.Qt.ElideRight, room.width())
    painter.drawText(room, QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, shown)
