# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pictures of VR's skyboxes (fission180/vr_skybox.py) for Luca, rendered offscreen from inside
them: a camera where your head is, looking ahead and a little up, about 100 degrees wide, with
the VR module's own transparency rule. On a virtual screen (Coin's own offscreen renderer finds no
GLX context there, so a Qt OpenGL context draws into a framebuffer object):

    QT_XCB_GL_INTEGRATION=xcb_glx xvfb-run -a .fission180-cache/freecad/squashfs-root/AppRun \\
        freecadcmd tools/fission180/vr_skybox_pictures.py

FISSION180_PICTURES_OUT: where (default docs/fission180/vr-feedback). Writes skybox-<kind>.png
(the Dark look) and skybox-<kind>-<look>.png for the skyboxes that take the look's colours
(gradient and city in Light and Neon Lights). Magenta is cleared first: a hole in a skybox would
show it, and each picture's line says whether one did.
"""

import math
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "src", "Mod", "Fission180"))

W, H = 960, 540
LOOKS = (("dark", ""), ("light", "-light"), ("neon", "-neon"))
FOLLOW_LOOK = ("gradient", "city")  # the ones whose colours follow the look


def _app():
    from PySide6 import QtGui

    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication(["skybox pictures"])


def _roles(look):
    from fission180 import theme, vr_look

    if look == "neon":
        try:
            palette = theme._neon_palette()
        except Exception:
            palette = dict(theme.DARK, primary="#ff2bd6", secondary="#00f0ff")
        return vr_look.roles("neon", palette)
    return vr_look.roles(look, theme.LIGHT if look == "light" else theme.DARK)


class _GL:
    """An OpenGL context of Qt's, current on an offscreen surface, drawing into a framebuffer
    object (Coin's own offscreen glue finds no GLX context on a virtual screen)."""

    def __init__(self):
        from PySide6 import QtGui
        from PySide6.QtOpenGL import QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat

        fmt = QtGui.QSurfaceFormat()
        fmt.setDepthBufferSize(24)
        self.context = QtGui.QOpenGLContext()
        self.context.setFormat(fmt)
        if not self.context.create():
            raise RuntimeError("no OpenGL context")
        self.surface = QtGui.QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        if not self.context.makeCurrent(self.surface):
            raise RuntimeError("the OpenGL context cannot be made current")
        fbo_format = QOpenGLFramebufferObjectFormat()
        fbo_format.setAttachment(QOpenGLFramebufferObject.CombinedDepthStencil)
        self.fbo = QOpenGLFramebufferObject(W, H, fbo_format)

    def draw(self, root):
        from pivy import coin

        gl = self.context.functions()
        self.fbo.bind()
        gl.glViewport(0, 0, W, H)
        gl.glEnable(0x0B71)  # GL_DEPTH_TEST (as the VR module: on before the room is drawn)
        gl.glClearColor(1.0, 0.0, 1.0, 1.0)  # (magenta: any hole would show)
        gl.glClear(0x00004000 | 0x00000100)  # colour and depth
        action = coin.SoGLRenderAction(coin.SbViewportRegion(W, H))
        action.setCacheContext(coin.SoGLCacheContextElement.getUniqueCacheContext())
        action.setTransparencyType(coin.SoGLRenderAction.SORTED_OBJECT_BLEND)  # (the VR module's)
        action.apply(root)
        gl.glFinish()
        image = self.fbo.toImage()
        self.fbo.release()
        return image


GL = {}


def render(kind, look, path, pitch_deg=4.0, t=0.0):
    from pivy import coin

    from fission180 import vr_skybox

    sky = vr_skybox.Skybox()
    sky.show(kind, look, _roles(look))
    sky.update(((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)), t)
    root = coin.SoSeparator()
    root.ref()
    camera = coin.SoPerspectiveCamera()
    camera.position.setValue(0.0, 0.0, 0.0)
    camera.orientation.setValue(coin.SbVec3f(1.0, 0.0, 0.0), math.radians(pitch_deg))
    camera.heightAngle = math.radians(68.0)  # (about 100 degrees across at 16:9)
    camera.aspectRatio = W / float(H)
    camera.nearDistance = 0.1
    camera.farDistance = 1000.0
    camera.viewportMapping = coin.SoCamera.LEAVE_ALONE
    root.addChild(camera)
    root.addChild(sky.switch)
    if "gl" not in GL:
        GL["gl"] = _GL()
    image = GL["gl"].draw(root)
    holes = sum(1 for y in range(0, H, 6) for x in range(0, W, 6)
                if image.pixelColor(x, y).name() == "#ff00ff")
    image.save(path)
    root.unref()
    print("[Fission 180] skybox picture: %s (%s look, %d triangles, %s)" % (
        os.path.relpath(path, REPO), look, vr_skybox.core.triangles(kind),
        "no holes" if holes == 0 else "%d HOLE samples" % holes))
    return holes == 0


def main():
    out = os.environ.get("FISSION180_PICTURES_OUT") or os.path.join(REPO, "docs", "fission180", "vr-feedback")
    os.makedirs(out, exist_ok=True)
    _app()
    from fission180 import vr_skybox_core

    ok = True
    for kind in vr_skybox_core.KINDS:
        for look, suffix in LOOKS:
            if suffix and kind not in FOLLOW_LOOK:
                continue
            try:
                ok = render(kind, look, os.path.join(out, "skybox-%s%s.png" % (kind, suffix)),
                            t=7.0 if kind == "matrix" else 0.0) and ok
            except Exception as exc:
                print("[Fission 180] skybox picture %s (%s): FAILED: %s" % (kind, look, exc))
                ok = False
    print("[Fission 180] skybox pictures: %s" % ("done" if ok else "FAILED"))
    return ok


if __name__ in ("__main__", "vr_skybox_pictures"):
    result = main()
    sys.stdout.flush()
    os._exit(0 if result else 1)
