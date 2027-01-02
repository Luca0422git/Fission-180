# SPDX-License-Identifier: LGPL-2.1-or-later
"""The strip in Scene Settings that shows what is around the design, all round, and is turned by
dragging it (docs/fission180/dev/briefs/track-f2.md, 3)."""

import numpy as np

from . import render, warn
from . import render_images as images
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr

FILTER = tr("Pictures (*.hdr *.exr *.jpg *.jpeg *.png *.tif *.tiff *.webp *.bmp);;All files (*)")
WIDTH, HEIGHT = 300, 90  # pixels; from 60 degrees above the horizon to 48 below


class Strip(QtWidgets.QWidget):
    """What is around, unrolled: its middle is behind the design seen from the front."""

    def __init__(self, turned):
        super().__init__()
        self.turned = turned  # called with the degrees a drag turned it by
        self.setFixedHeight(HEIGHT)
        self.setMinimumWidth(WIDTH // 2)
        self.setCursor(QtCore.Qt.OpenHandCursor)
        self.setToolTip(tr("What is around the design. Drag it left or right to turn it"))
        self.image, self.angle = None, 0.0
        self._shown = None
        self._from = None

    def show_light(self, environment, picture, angle, show=1.0):
        """This environment, turned by `angle` degrees; show: how bright a photo is seen (render_light)."""
        key = (environment, picture if environment == "picture" else None)
        if key != self._shown:
            self._shown = key
            try:
                if environment in images.ENVIRONMENTS and environment not in render._SKIES:
                    light = images.environment(environment, 2 * WIDTH)  # (its whole size takes a second)
                else:
                    light = render.light_around({"environment": environment, "rotation": 0.0}, picture)
                self.image = self._drawn(light * np.float32(show))
            except Exception as exc:
                self.image = None
                warn("Scene Settings: %s" % exc)
        self.angle = float(angle)
        self.update()

    @staticmethod
    def _drawn(light):
        from . import render_light

        rows = light.shape[0]
        light = np.roll(light, light.shape[1] // 4, axis=1)  # (+Y, a quarter from the left, to the middle)
        part = render_light.resized(light[rows // 6 : rows * 23 // 30], HEIGHT, WIDTH)
        pixels = (images.to_screen(images.roll_off(part)) * 255.0 + 0.5).astype(np.uint8)
        return QtGui.QImage(pixels.tobytes(), WIDTH, HEIGHT, 3 * WIDTH, QtGui.QImage.Format_RGB888).copy()

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        try:
            wide = self.width()
            if self.image is None:
                painter.fillRect(self.rect(), QtGui.QColor(40, 44, 52))
                return
            # (counter-clockwise from above: what was behind the design goes to its left)
            shift = int(round(-self.angle / 360.0 * wide)) % wide
            for x in (shift - wide, shift):
                painter.drawImage(QtCore.QRect(x, 0, wide, self.height()), self.image)
            painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 190), 1, QtCore.Qt.DashLine))
            painter.drawLine(wide // 2, 0, wide // 2, self.height())
        except Exception as exc:
            warn("Scene Settings: %s" % exc)
        finally:
            painter.end()

    @staticmethod
    def _x(event):
        return event.position().x() if hasattr(event, "position") else float(event.x())

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._from = self._x(event)
            self.setCursor(QtCore.Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        try:
            if self._from is None:
                return
            x = self._x(event)
            moved, self._from = x - self._from, x
            if moved:
                self.turned(-moved / float(max(1, self.width())) * 360.0)
        except Exception as exc:
            warn("Scene Settings: %s" % exc)

    def mouseReleaseEvent(self, _event):
        self._from = None
        self.setCursor(QtCore.Qt.OpenHandCursor)
