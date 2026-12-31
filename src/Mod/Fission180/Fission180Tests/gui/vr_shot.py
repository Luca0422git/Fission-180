# SPDX-License-Identifier: LGPL-2.1-or-later
"""A picture of what a person in the headset sees, for the checks that run with the pretend headset
(fake_xr draws nothing): VR's own scene (vr_view.context().room.root: the design, the controllers, the
panels) drawn once from the head, into a PNG.

shoot(path) -> (ok, words). size: pixels; fov: degrees up and down (a Quest 3 shows about 96); at: the head
(position, rotation) or None for the one of VR's last frame; turn: degrees to the right of where it looks.
"""

import math


_KEPT = {}  # the OpenGL context the pictures are drawn in, and its off-screen surface (made once)


def _context():
    from PySide6 import QtGui, QtOpenGL

    if not _KEPT:
        wanted = QtGui.QSurfaceFormat()
        wanted.setVersion(2, 1)
        wanted.setDepthBufferSize(24)
        gl = QtGui.QOpenGLContext()
        gl.setFormat(wanted)
        gl.create()
        surface = QtGui.QOffscreenSurface()
        surface.setFormat(gl.format())
        surface.create()
        _KEPT.update(gl=gl, surface=surface, lib=QtOpenGL)
        QtGui.QGuiApplication.instance().aboutToQuit.connect(_KEPT.clear)  # (before the display is closed)
    return _KEPT["gl"], _KEPT["surface"], _KEPT["lib"]


def shoot(path, size=(1600, 1200), fov=80.0, at=None, turn=0.0, down=0.0):
    from PySide6 import QtCore, QtGui
    from pivy import coin

    from fission180 import vr_math as m
    from fission180 import vr_view

    context = vr_view.context()
    if context is None:
        return False, "VR is not on"
    head = at if at is not None else (context.frame.head if context.frame is not None else None)
    if head is None:
        return False, "no head seen yet"
    turned = m.qmul(m.axis_angle((0.0, 1.0, 0.0), -math.radians(turn)), tuple(head[1]))
    turned = m.qmul(turned, m.axis_angle((1.0, 0.0, 0.0), -math.radians(down)))
    root = coin.SoSeparator()
    camera = coin.SoPerspectiveCamera()
    camera.position.setValue(*head[0])
    camera.orientation.setValue(coin.SbRotation(*turned))
    camera.heightAngle = math.radians(fov)
    camera.nearDistance, camera.farDistance = 0.05, 100.0
    camera.aspectRatio = size[0] / float(size[1])
    camera.viewportMapping = coin.SoCamera.LEAVE_ALONE
    root.addChild(camera)
    root.addChild(context.room.root)
    root.ref()
    gl, surface, lib = _context()
    before = QtGui.QOpenGLContext.currentContext()
    before_surface = before.surface() if before is not None else None
    if not gl.makeCurrent(surface):
        root.unref()
        return False, "no OpenGL context off the screen"
    try:
        kind = lib.QOpenGLFramebufferObject
        form = lib.QOpenGLFramebufferObjectFormat()
        form.setAttachment(kind.Attachment.CombinedDepthStencil)
        form.setInternalTextureFormat(0x8051)  # (GL_RGB8: with an alpha channel Mesa's software renderer lets a bright
        # see-through face over a bright one run over: MANUFACTURE's stock turned the part's front red)
        buffer = kind(QtCore.QSize(*size), form)
        buffer.bind()
        do = gl.functions()
        do.glViewport(0, 0, *size)
        do.glClearColor(0.05, 0.05, 0.07, 1.0)
        do.glClear(0x4000 | 0x0100)
        do.glEnable(0x0B71)  # (GL_DEPTH_TEST: Coin leaves that to its caller)
        action = coin.SoGLRenderAction(coin.SbViewportRegion(*size))
        action.setCacheContext(coin.SoGLCacheContextElement.getUniqueCacheContext())
        action.setTransparencyType(coin.SoGLRenderAction.SORTED_OBJECT_BLEND)
        action.apply(root)
        do.glFinish()
        image = buffer.toImage().convertToFormat(QtGui.QImage.Format.Format_RGB888)
        buffer.release()
        return bool(image.save(path)), path
    finally:
        gl.doneCurrent()
        root.unref()
        if before is not None:
            before.makeCurrent(before_surface)
