# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR view (experimental-vr branch): the design in a VR headset, at true size.

Luca (2026-12-10): "a button in the view workspace that launches Fission in openxr and allows
me to view the bodies ive created in VR. i should be able to grab them and move them around and
scale them with my hands and controllers" ... "id want to see the model as it is in size. so
like that i can judge how big it is." He uses a Meta Quest 3 through Virtual Desktop (its
OpenXR runtime VDXR passes hand tracking to PC apps).

How it works: the VIEW workspace's VR button calls toggle(). The compiled module Fission180XR
(src/Mod/Fission180XR, C++, OpenXR) draws the 3D view's own scene graph, the same one the 3D
view draws (in View: the bodies only), once per eye into the headset, in an OpenGL context of
its own that shares with the 3D views (_Context). A Qt timer calls Fission180XR.frame() as often as the headset wants pictures
(each call waits for the headset's next frame). Because it draws the 3D view's own scene,
anything that changes the design shows in the headset at once.

In the headset: the design starts at true size about an arm's length in front of you, over a
floor grid of 10 cm squares. Hold it with a pinch (hand tracking) or the grip / trigger
(controllers) to move and turn it; hold with both hands and pull apart / together to scale it
(near true size it snaps back to exactly 1:1). A or X on the controllers: back to true size in
front of you. Display only: nothing in the design changes, no undo step.

Ends with the VR button again, Esc / leaving the View workspace, or the headset leaving the
app. Never lets an exception out of a command, timer or event handler.
"""

import FreeCADGui as Gui

from . import log, warn
from .compat import QtCore, QtWidgets

STATE = {
    "timer": None,
    "view": None,  # the 3D view shown in the headset
    "gl": None,  # VR's own OpenGL context (_Context), made current around every call
    "status": "",
    "last_status": 0,
    "on_change": None,  # a function() View's button calls to follow (ticked / not)
}

STATUS_EVERY_MS = 3000  # how often a changed status line goes to the report view


def _module():
    try:
        import Fission180XR  # noqa: F401  (src/Mod/Fission180XR, compiled)

        return Fission180XR
    except Exception as exc:
        warn("VR view: the VR module is not in this build (%s)" % exc)
        return None


def available():
    """True when this build has the VR module (a headset is not needed to say so)."""
    try:
        import importlib.util

        return importlib.util.find_spec("Fission180XR") is not None
    except Exception:
        return False


def running():
    return STATE["timer"] is not None


class _Context:
    """VR's own OpenGL context, in the 3D views' share group (FreeCAD shares its GL contexts:
    Qt::AA_ShareOpenGLContexts), on an offscreen surface. Not the 3D view's own context: VR
    never disturbs how the 3D view draws, needs nothing of its widget (PySide may hold that one
    as a plain QWidget), and could later run on its own thread. OpenXR takes this context
    (Windows: its HDC / HGLRC; Linux: GLX)."""

    def __init__(self):
        from PySide6 import QtGui

        share = QtGui.QOpenGLContext.globalShareContext()
        self.context = QtGui.QOpenGLContext()
        fmt = share.format() if share is not None else QtGui.QSurfaceFormat.defaultFormat()
        self.context.setFormat(fmt)
        if share is not None:
            self.context.setShareContext(share)
        if not self.context.create():
            raise RuntimeError("could not make an OpenGL context")
        self.surface = QtGui.QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        self.shared = share is not None and self.context.shareContext() is not None

    def makeCurrent(self):
        if not self.context.makeCurrent(self.surface):
            raise RuntimeError("could not make VR's OpenGL context current")

    def doneCurrent(self):
        self.context.doneCurrent()

    def destroy(self):
        try:
            self.surface.destroy()
        except Exception:
            pass
        self.context = None
        self.surface = None


def _cache_context():
    """A Coin cache context of VR's own: Coin keeps its own display lists for VR's context
    (FreeCAD's 3D views each have their own too)."""
    try:
        from pivy import coin

        return int(coin.SoGLCacheContextElement.getUniqueCacheContext())
    except Exception as exc:
        warn("VR view: a Coin cache context: %s" % exc)
        return 0


def _changed():
    callback = STATE.get("on_change")
    if callback is not None:
        try:
            callback()
        except Exception as exc:
            warn("VR view: %s" % exc)


def _tell(text):
    """A message the user should see: the report view, and a small box when it is a problem."""
    warn("VR view: %s" % text)
    try:
        box = QtWidgets.QMessageBox(Gui.getMainWindow())
        box.setWindowTitle("VR view")
        box.setIcon(QtWidgets.QMessageBox.Information)
        box.setText(text)
        box.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        box.open()  # (not exec: never blocks the 3D view or a running timer)
    except Exception:
        pass


def start(view):
    """Shows view (a FreeCAD 3D view) in the headset. True when VR started."""
    try:
        if running():
            return True
        xr = _module()
        if xr is None:
            _tell("This build of Fission 180 has no VR support.")
            return False
        try:
            gl = _Context()
        except Exception as exc:
            _tell("VR could not get OpenGL: %s" % exc)
            return False
        scene = view.getSceneGraph()
        address = int(scene.this)
        cache = _cache_context()
        gl.makeCurrent()
        try:
            ok, message = xr.start(address, cache)
        finally:
            gl.doneCurrent()
        if not ok:
            gl.destroy()
            _tell("VR did not start: %s" % message)
            return False
        log("VR view: %s" % message)
        STATE["view"] = view
        STATE["gl"] = gl
        STATE["scene"] = scene  # (keeps pivy's wrapper alive; C++ holds its own ref too)
        timer = QtCore.QTimer()
        timer.setInterval(0)  # every frame waits in xrWaitFrame for the headset's timing
        timer.timeout.connect(_tick)
        STATE["timer"] = timer
        timer.start()
        _changed()
        return True
    except Exception as exc:
        warn("VR view: start: %s" % exc)
        stop()
        return False


def _tick():
    try:
        xr = _module()
        gl = STATE.get("gl")
        if xr is None or gl is None:
            stop()
            return
        gl.makeCurrent()
        try:
            alive, message = xr.frame()
        finally:
            gl.doneCurrent()
        if not alive:
            log("VR view ended: %s" % message)
            stop()
            return
        now = QtCore.QDateTime.currentMSecsSinceEpoch()
        if now - STATE["last_status"] > STATUS_EVERY_MS:
            STATE["last_status"] = now
            status = xr.status()
            if status != STATE["status"]:
                STATE["status"] = status
                log("VR view: %s" % status)
    except Exception as exc:
        warn("VR view: frame: %s" % exc)
        stop()


def stop():
    """Ends VR (nothing happens when it is not running)."""
    timer, STATE["timer"] = STATE.get("timer"), None
    if timer is not None:
        try:
            timer.stop()
            timer.deleteLater()
        except Exception:
            pass
    gl, STATE["gl"] = STATE.get("gl"), None
    STATE["view"] = None
    STATE["scene"] = None
    STATE["status"] = ""
    xr = None
    try:
        import sys

        xr = sys.modules.get("Fission180XR")
    except Exception:
        pass
    if xr is not None and timer is not None:
        try:
            if gl is not None:
                gl.makeCurrent()  # (the eye textures belong to this context)
            try:
                xr.stop()
            finally:
                if gl is not None:
                    gl.doneCurrent()
            log("VR view stopped")
        except Exception as exc:
            warn("VR view: stop: %s" % exc)
    if gl is not None:
        gl.destroy()
    if timer is not None:
        _changed()


def toggle(view):
    """The VR button: on when off, off when on. Returns True when VR runs afterwards."""
    if running():
        stop()
        return False
    return start(view)


def snapshot(path):
    """Tests: the left eye's latest picture as a PPM file. (ok, message)."""
    try:
        xr = _module()
        if xr is None:
            return False, "no VR module"
        return xr.snapshot(path)
    except Exception as exc:
        return False, str(exc)
