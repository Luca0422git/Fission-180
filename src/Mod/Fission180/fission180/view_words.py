# SPDX-License-Identifier: LGPL-2.1-or-later
"""Words in the 3D view. Coin's own text has one font and puts letter after letter: Chinese, Japanese and Korean came out as
other signs, Arabic backwards and unjoined, Hindi with its vowels apart. Such words are drawn by Qt and shown as a picture."""

COIN_KNOWS = 0x0530  # Latin, Greek and Cyrillic letters end here


def plain(text):
    """Coin's own text can show `text`."""
    return all(ord(c) < COIN_KNOWS or 0x2000 <= ord(c) < 0x2200 for c in text)


def picture(lines, size, color):
    """A QImage of these lines, one under the other, in pixels of the screen."""
    from .compat import QtCore, QtGui

    font = QtGui.QFont()
    font.setPixelSize(int(size))
    font.setBold(True)
    metrics = QtGui.QFontMetrics(font)
    wide = max(metrics.horizontalAdvance(line) for line in lines) + 4
    image = QtGui.QImage(wide, metrics.height() * len(lines), QtGui.QImage.Format_RGBA8888)
    image.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing)
        painter.setFont(font)
        painter.setPen(QtGui.QColor.fromRgbF(*color))
        for i, line in enumerate(lines):
            box = QtCore.QRect(0, i * metrics.height(), wide, metrics.height())
            painter.drawText(box, QtCore.Qt.AlignCenter, line)
    finally:
        painter.end()
    return image


def node(coin, lines, size, color):
    """A node that shows the lines above its place, for words Coin cannot write."""
    image = picture(lines, size, color).mirrored(False, True)  # (Coin's pictures begin below)
    found = coin.SoImage()
    found.horAlignment = coin.SoImage.CENTER
    found.vertAlignment = coin.SoImage.BOTTOM
    found.image.setValue(coin.SbVec2s(image.width(), image.height()), 4, bytes(image.constBits()))
    return found
