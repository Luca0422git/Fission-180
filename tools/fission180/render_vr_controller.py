# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pictures of VR's drawn controllers (fission180/vr_controller.py: the Meta Quest Touch Plus
model that tools/fission180/import_vr_controller.py imports), drawn by Coin exactly as VR draws
them, for Luca to look at: docs/fission180/vr-feedback/controller-*.png.

    xvfb-run -a -s "-screen 0 1600x1000x24" .fission180-cache/freecad/squashfs-root/AppRun freecad \\
        tools/fission180/render_vr_controller.py

(FISSION180_RENDER_OUT: another folder for the pictures.) Each picture shows the pair as held
(the left one on the left), the face level as when you point straight ahead: from the front, from
above as you see them in your hands, from the outer side, and from below (the triggers and the
grip buttons); then the Light look (the real white Quest 3), Neon Lights, and the controls in use (trigger pulled, grip squeezed, stick
tilted and A / X pressed: lit in the accent colour; Y / B touched: a soft glow). The window quits
when done; the log lines start with "[Fission 180] render_vr_controller".
"""

import math
import os
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
MODULE = os.path.join(REPO, "src", "Mod", "Fission180")
OUT = os.environ.get("FISSION180_RENDER_OUT") or os.path.join(REPO, "docs", "fission180", "vr-feedback")
SIZE = (900, 760)  # each controller's half of a picture
BACKGROUND = "#1c1f24"
POINTING = math.radians(58.0)  # grip space -> room with the face level (a turn about X)
GAP = 0.085  # metres between the two controllers' grips


def log(text):
    print("[Fission 180] render_vr_controller: %s" % text, flush=True)


class _Hand:
    """A pretend vr_input.Hand for the pictures."""

    def __init__(self, trigger=0.0, squeeze=0.0, stick=(0.0, 0.0), down=(), touched=()):
        self.trigger, self.squeeze, self.stick = trigger, squeeze, stick
        self._down, self._touched = set(down), set(touched)

    def down(self, name):
        return name in self._down

    def touched(self, name):
        return name in self._touched


def _quat_x(angle):
    return (math.sin(angle / 2.0), 0.0, 0.0, math.cos(angle / 2.0))


def scene(coin, controllers):
    root = coin.SoSeparator()
    for i, c in enumerate(controllers):
        sep = coin.SoSeparator()
        at = coin.SoTransform()
        at.translation.setValue((-1 if c.side == "left" else 1) * GAP / 2.0, 0.0, 0.0)
        at.rotation.setValue(*_quat_x(POINTING))
        sep.addChild(at)
        sep.addChild(c.node)
        root.addChild(sep)
    return root


# (camera direction: from where the camera looks, room space; +Y up, -Z ahead of you)
VIEWS = {
    "front": (-0.55, 0.42, -1.0),
    "user": (0.0, 1.0, 0.62),
    "side": (1.0, 0.18, 0.05),
    "below": (-0.35, -0.75, -1.0),
}


def render(Gui, coin, view, root, direction, path, size, mirror=False):
    from PySide6 import QtGui

    graph = view.getSceneGraph()
    graph.addChild(root)
    try:
        cam = view.getCameraNode()
        d = list(direction)
        if mirror:
            d[0] = -d[0]
        n = math.sqrt(sum(c * c for c in d))
        eye = coin.SbVec3f(*(c / n for c in d))
        cam.position.setValue(eye)
        cam.pointAt(coin.SbVec3f(0, 0, 0), coin.SbVec3f(0, 1, 0))
        view.fitAll()
        handle, tmp = tempfile.mkstemp(suffix=".png")
        os.close(handle)
        view.saveImage(tmp, size[0] * 2, size[1] * 2, BACKGROUND)
        image = QtGui.QImage(tmp)
        os.remove(tmp)
        return _cropped(image, size)
    finally:
        graph.removeChild(root)


def _cropped(image, size, margin=0.08):
    """The part of the picture with the controller in it, scaled to fill `size`."""
    import numpy

    rgba = image.convertToFormat(image.Format.Format_RGBA8888)
    w, h = rgba.width(), rgba.height()
    px = numpy.frombuffer(bytes(rgba.constBits())[: w * h * 4], dtype=numpy.uint8).reshape(h, w, 4)
    back = numpy.array([int(BACKGROUND[i:i + 2], 16) for i in (1, 3, 5)])
    used = numpy.abs(px[:, :, :3].astype(int) - back).sum(axis=2) > 12
    rows, cols = numpy.nonzero(used.any(axis=1))[0], numpy.nonzero(used.any(axis=0))[0]
    if len(rows) == 0:
        return image.scaled(size[0], size[1])
    x0, x1, y0, y1 = cols[0], cols[-1], rows[0], rows[-1]
    # the box, grown to the picture's shape and a margin
    cw, ch = (x1 - x0) * (1 + 2 * margin), (y1 - y0) * (1 + 2 * margin)
    aspect = size[0] / float(size[1])
    if cw / ch < aspect:
        cw = ch * aspect
    else:
        ch = cw / aspect
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    from PySide6 import QtCore

    rect = QtCore.QRect(int(cx - cw / 2), int(cy - ch / 2), int(cw), int(ch))
    return image.copy(rect).scaled(size[0], size[1], QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)


def picture(Gui, coin, view, controllers, name, direction, label):
    """Both controllers, one picture each from mirrored directions, side by side."""
    from PySide6 import QtCore, QtGui

    halves = []
    for c in controllers:
        root = scene(coin, [c])
        halves.append(render(Gui, coin, view, root, direction, None, SIZE, mirror=c.side == "left"))
    w, h = SIZE
    sheet = QtGui.QImage(w * 2, h + 44, QtGui.QImage.Format_RGB32)
    sheet.fill(QtGui.QColor(BACKGROUND))
    painter = QtGui.QPainter(sheet)
    try:
        for i, img in enumerate(halves):
            painter.drawImage(i * w, 44, img)
        small = QtGui.QFont()
        small.setPixelSize(17)
        painter.setFont(small)
        painter.setPen(QtGui.QColor("#9aa2ad"))
        for i, c in enumerate(controllers):
            painter.drawText(QtCore.QRect(i * w, h + 10, w, 30), QtCore.Qt.AlignCenter, "%s hand" % c.side)
        painter.setPen(QtGui.QColor("#d0d4da"))
        font = QtGui.QFont()
        font.setPixelSize(20)
        painter.setFont(font)
        painter.drawText(QtCore.QRect(16, 8, w * 2 - 32, 30), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, label)
    finally:
        painter.end()
    path = os.path.join(OUT, "controller-%s.png" % name)
    sheet.save(path)
    log("wrote %s" % path)


def run():
    import FreeCAD as App
    import FreeCADGui as Gui
    from pivy import coin

    if MODULE not in sys.path:
        sys.path.insert(0, MODULE)
    from fission180 import neon_palette, vr_controller, vr_look

    os.makedirs(OUT, exist_ok=True)
    App.newDocument("Controllers")
    view = Gui.ActiveDocument.ActiveView
    view.setCameraType("Perspective")
    controllers = [vr_controller.Controller(coin, "left"), vr_controller.Controller(coin, "right")]
    counts = ", ".join("%s %d triangles" % (c.side, c.model.triangle_count) for c in controllers)
    log(counts)
    dark = vr_look.roles("dark", None)
    for c in controllers:
        c.set_look("dark", dark)
    words = {"front": "from the front", "user": "from above, as you hold them", "side": "from the outer side",
             "below": "from below: the triggers and the grip buttons"}
    for name, direction in VIEWS.items():
        picture(Gui, coin, view, controllers, name, direction,
                "Fission 180 VR controllers (Dark), %s. %s" % (words[name], counts))
    # the controls in use
    hand = _Hand(trigger=1.0, squeeze=1.0, stick=(0.7, 0.7), down=("trigger", "squeeze", "primary"),
                 touched=("secondary",))
    for c in controllers:
        c.update(hand)
    picture(Gui, coin, view, controllers, "in-use", VIEWS["front"],
            "In use: trigger pulled, grip squeezed, stick tilted, A / X pressed (accent colour), "
            "B / Y touched (soft glow)")
    picture(Gui, coin, view, controllers, "in-use-above", VIEWS["user"],
            "In use, from above: stick tilted forward right, A / X pressed, B / Y touched")
    light = vr_look.roles("light", None)
    for c in controllers:
        c.set_look("light", light)
        c.update(_Hand())
    picture(Gui, coin, view, controllers, "light", VIEWS["front"], "Light: the real white Quest 3 controllers")
    picture(Gui, coin, view, controllers, "light-user", VIEWS["user"],
            "Light, from above as you hold them: the stick outside, the buttons inside, the Fission logo")
    neon = vr_look.roles("neon", neon_palette.derive(neon_palette.roles(neon_palette.DEFAULT)))
    for c in controllers:
        c.set_look("neon", neon)
        c.update(_Hand())
    picture(Gui, coin, view, controllers, "neon", VIEWS["front"], "Neon Lights: dark body, neon edges")
    for c in controllers:
        c.update(_Hand(trigger=0.5, down=("secondary",), touched=("thumbrest", "stick")))
    picture(Gui, coin, view, controllers, "neon-above", VIEWS["user"],
            "Neon Lights from above: B / Y pressed, stick and thumb rest touched, trigger half pulled")


def start():
    from PySide6 import QtCore, QtWidgets

    def go():
        try:
            run()
        except Exception:
            log("FAILED:\n%s" % traceback.format_exc())
        QtCore.QTimer.singleShot(200, QtWidgets.QApplication.instance().quit)

    QtCore.QTimer.singleShot(2500, go)


# (FreeCAD runs a file given on its command line as a module named after the file)
if __name__ in ("__main__", "render_vr_controller") and not getattr(sys, "_fission180_render_started", False):
    sys._fission180_render_started = True
    start()
