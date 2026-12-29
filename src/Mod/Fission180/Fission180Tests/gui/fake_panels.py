# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stand-in for fission180/vr_panels.py (the VR port's contract C5) for tests that need no
headset: Panel keeps what it is told (its pose, whether it shows, the pictures it is asked to
paint) and lets the test be the laser by calling its callbacks itself.

    from Fission180Tests.gui import fake_panels
    vr_menus.PANELS = fake_panels      # vr_menus makes its panels with fake_panels.Panel
    panel = fake_panels.find("vr palette")
    panel.on_hover(x_px, y_px); panel.on_press("left", x_px, y_px); ...

paint(fn) really paints, into a QImage of the panel's size, so a painting that raises shows
up in the test (the error is kept in `paint_errors` and raised again).
"""

from pivy import coin
from PySide import QtGui

PANELS = []  # every panel made (destroyed ones too: destroyed is True)


class Panel:
    def __init__(self, name, width_m, height_m, parent, px_per_m=1600, tile_px=None):
        self.name = name
        self.width_m = float(width_m)
        self.height_m = float(height_m)
        self.parent = parent
        self.px_per_m = px_per_m
        self.node = coin.SoSeparator()
        if parent is not None:
            parent.addChild(self.node)
        self.visible = False
        self.poses = []
        self.paints = 0
        self.image = None
        self.painted_area = None
        self.paint_errors = []
        self.destroyed = False
        self.on_hover = None
        self.on_press = None
        self.on_release = None
        self.on_leave = None
        self.on_wheel = None
        PANELS.append(self)

    @property
    def size_px(self):
        return int(round(self.width_m * self.px_per_m)), int(round(self.height_m * self.px_per_m))

    @property
    def pose(self):
        return self.poses[-1] if self.poses else None

    def set_pose(self, pose):
        self.poses.append(pose)

    def paint(self, fn, only=None):
        """As vr_panels.Panel.paint: with `only` into the last picture, emptied in these places and clipped to them."""
        from fission180 import vr_paint

        w, h = self.size_px
        self.painted_area = None  # (how many pixels were painted again, None: all)
        if only is not None and self.image is not None:
            image = self.image.copy()
        else:
            image, only = QtGui.QImage(max(w, 1), max(h, 1), QtGui.QImage.Format_ARGB32_Premultiplied), None
            image.fill(0)
        painter = QtGui.QPainter(image)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
        try:
            if only is not None:
                region = vr_paint.region_of(only, w, h)
                self.painted_area = sum(r.width() * r.height() for r in region)
                painter.setClipRegion(region)
                vr_paint.clear(painter, w, h)
            fn(painter, w, h)
        except Exception as exc:
            self.paint_errors.append(exc)
            raise
        finally:
            painter.end()
        self.image = image
        self.paints += 1

    def set_image(self, qimage):
        self.image = qimage
        self.paints += 1

    def destroy(self):
        self.destroyed = True
        self.visible = False
        try:
            if self.parent is not None:
                self.parent.removeChild(self.node)
        except Exception:
            pass

    # -- the test as the laser --
    def hover(self, x, y):
        if self.on_hover:
            self.on_hover(x, y)

    def click(self, x, y, button="left"):
        """The laser on (x, y) px, trigger pressed and let go there."""
        self.hover(x, y)
        if self.on_press:
            self.on_press(button, x, y)
        if self.on_release:
            self.on_release(button, x, y)

    def leave(self):
        if self.on_leave:
            self.on_leave()


def alive():
    return [p for p in PANELS if not p.destroyed]


def find(name):
    """The live panel with this name, or None."""
    for panel in reversed(PANELS):
        if panel.name == name and not panel.destroyed:
            return panel
    return None


def reset():
    del PANELS[:]
