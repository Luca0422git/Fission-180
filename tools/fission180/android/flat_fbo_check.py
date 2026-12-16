#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat mode's two ways of drawing on Android, checked on Linux with the real gl4es (the Quest
spike's Linux build: NOEGL, NO_INIT_CONSTRUCTOR, f180_ names, as on the phone) on a real OpenGL ES
3 context (Mesa, EGL surfaceless). No Qt and no Coin: the "Qt framebuffer" is made and bound with
the REAL OpenGL ES behind gl4es' back, as Qt does before paintGL, and the drawing is Coin-like GL
through gl4es (clear, glBegin/glEnd batches, a glBitmap, and in the "save-restore" scenes a
framebuffer saved as gl4es reports it, 0, and bound again, as Coin's own framebuffer users do).

  direct: today's path (flat_mode._paint without the fallback)
  fbo:    flat_mode._FboPath, the code the phone runs with flat-render.txt = fbo

Usage: flat_fbo_check.py [path/to/libgl4es_f180.so]   (exit 0: the fallback drew every scene)
"""
import ctypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src", "Mod", "Fission180"))

from fission180 import flat_mode  # noqa: E402

DEFAULT_LIB = os.path.join(ROOT, ".fission180-cache", "quest-spike", "build", "linux", "gl4es", "src", "lib",
                           "libgl4es_f180.so")

GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
GL_TEXTURE_2D, GL_RGBA, GL_UNSIGNED_BYTE = 0x0DE1, 0x1908, 0x1401
GL_PROJECTION, GL_MODELVIEW, GL_QUADS = 0x1701, 0x1700, 0x0007
GL_COLOR, GL_UNPACK_ALIGNMENT, GL_SCISSOR_TEST = 0x1800, 0x0CF5, 0x0C11
F, I, U, P = ctypes.c_float, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p


def egl_context():
    egl = ctypes.CDLL("libEGL.so.1")
    egl.eglGetProcAddress.restype = P
    egl.eglGetProcAddress.argtypes = [ctypes.c_char_p]
    platform = ctypes.CFUNCTYPE(P, U, P, P)(egl.eglGetProcAddress(b"eglGetPlatformDisplayEXT"))
    dpy = platform(0x31DD, None, None)  # EGL_PLATFORM_SURFACELESS_MESA
    egl.eglInitialize.argtypes = [P, P, P]
    if not dpy or not egl.eglInitialize(dpy, None, None):
        raise RuntimeError("no EGL display")
    egl.eglBindAPI(0x30A0)  # OpenGL ES
    attribs = (I * 5)(0x3033, 0x0001, 0x3040, 0x0040, 0x3038)  # pbuffer, OpenGL ES 3
    config, found = P(), I()
    egl.eglChooseConfig.argtypes = [P, P, P, I, P]
    if not egl.eglChooseConfig(dpy, attribs, ctypes.byref(config), 1, ctypes.byref(found)) or not found.value:
        raise RuntimeError("no EGL config")
    egl.eglCreateContext.restype = P
    egl.eglCreateContext.argtypes = [P, P, P, P]
    ctx = egl.eglCreateContext(dpy, config, None, (I * 3)(0x3098, 3, 0x3038))
    egl.eglMakeCurrent.argtypes = [P, P, P, P]
    if not ctx or not egl.eglMakeCurrent(dpy, None, None, ctx):
        raise RuntimeError("no current OpenGL ES 3 context")
    return egl


def main():
    lib = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_LIB
    if not os.path.exists(lib):
        print("SKIP: no Linux gl4es (%s): tools/fission180/quest_spike/build_linux.sh makes it" % lib)
        return 0
    egl = egl_context()
    gles = ctypes.CDLL("libGLESv2.so.2")

    def lookup(name):  # (flat_mode._start_gl4es' lookup: the GLES library, then eglGetProcAddress)
        try:
            return ctypes.cast(getattr(gles, name.decode("ascii")), P).value
        except AttributeError:
            return egl.eglGetProcAddress(name)

    size = [64, 64]

    def main_size(width, height):
        width[0], height[0] = size

    g = ctypes.CDLL(lib)
    callbacks = (ctypes.CFUNCTYPE(P, ctypes.c_char_p)(lookup),
                 ctypes.CFUNCTYPE(None, ctypes.POINTER(I), ctypes.POINTER(I))(main_size))
    g.set_getprocaddress(callbacks[0])
    g.set_getmainfbsize(callbacks[1])
    g.initialize_gl4es()
    for _ in range(16):
        if g.f180_glGetError() == 0:
            break
    for name, args in (("glClearColor", [F] * 4), ("glColor3f", [F] * 3), ("glVertex2f", [F] * 2),
                       ("glRasterPos2f", [F] * 2), ("glBitmap", [I, I, F, F, F, F, P])):
        getattr(g, "f180_" + name).argtypes = args
    print("gl4es on: %s / %s" % (ctypes.cast(gles.glGetString(0x1F01), ctypes.c_char_p).value.decode(),
                                 ctypes.cast(gles.glGetString(0x1F02), ctypes.c_char_p).value.decode()))

    # the "Qt framebuffer": made and bound with the REAL OpenGL ES (gl4es never hears of it)
    qt = {}

    def make_qt(width, height):
        ids = (U * 1)()
        gles.glGenTextures(1, ids)
        tex = ids[0]
        gles.glBindTexture(GL_TEXTURE_2D, tex)
        gles.glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, width, height, 0, GL_RGBA, GL_UNSIGNED_BYTE, None)
        gles.glBindTexture(GL_TEXTURE_2D, 0)
        gles.glGenRenderbuffers(1, ids)
        rb = ids[0]
        gles.glBindRenderbuffer(0x8D41, rb)
        gles.glRenderbufferStorage(0x8D41, 0x88F0, width, height)
        gles.glBindRenderbuffer(0x8D41, 0)
        gles.glGenFramebuffers(1, ids)
        qt.update(fbo=ids[0], w=width, h=height)
        gles.glBindFramebuffer(0x8D40, qt["fbo"])
        gles.glFramebufferTexture2D(0x8D40, 0x8CE0, GL_TEXTURE_2D, tex, 0)
        gles.glFramebufferRenderbuffer(0x8D40, 0x821A, 0x8D41, rb)
        assert gles.glCheckFramebufferStatus(0x8D40) == 0x8CD5, "Qt-like framebuffer incomplete"

    def qt_paint_starts():
        """What Qt does before paintGL: its framebuffer bound, cleared black here, the viewport set
        (all with the real OpenGL ES; glClearBufferfv: no clear colour gl4es would not know)."""
        gles.glBindFramebuffer(0x8D40, qt["fbo"])
        gles.glClearBufferfv.argtypes = [U, I, P]
        gles.glClearBufferfv(GL_COLOR, 0, (F * 4)(0, 0, 0, 1))
        gles.glViewport(0, 0, qt["w"], qt["h"])

    def coin_like(save_restore, scissor=False):
        w, h = qt["w"], qt["h"]
        g.f180_glViewport(0, 0, w, h)
        g.f180_glClearColor(0.0, 0.0, 1.0, 1.0)
        g.f180_glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        for mode in (GL_PROJECTION, GL_MODELVIEW):
            g.f180_glMatrixMode(mode)
            g.f180_glLoadIdentity()
        g.f180_glColor3f(1.0, 0.0, 0.0)
        g.f180_glBegin(GL_QUADS)
        for x, y in ((-0.9, -0.9), (-0.2, -0.9), (-0.2, 0.9), (-0.9, 0.9)):
            g.f180_glVertex2f(x, y)
        g.f180_glEnd()
        if save_restore:  # (Coin: a framebuffer of its own, then "the one that was bound" again)
            saved = (I * 1)()
            g.f180_glGetIntegerv(0x8CA6, saved)
            ids = (U * 1)()
            g.f180_glGenFramebuffers(1, ids)
            g.f180_glBindFramebuffer(0x8D40, ids[0])
            g.f180_glBindFramebuffer(0x8D40, saved[0])
            g.f180_glDeleteFramebuffers(1, ids)
        g.f180_glColor3f(0.0, 1.0, 0.0)
        g.f180_glBegin(GL_QUADS)
        for x, y in ((0.2, -0.9), (0.9, -0.9), (0.9, 0.9), (0.2, 0.9)):
            g.f180_glVertex2f(x, y)
        g.f180_glEnd()
        g.f180_glColor3f(1.0, 1.0, 1.0)  # (a glBitmap marker: gl4es holds it until gl4es_pre_swap)
        g.f180_glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        g.f180_glRasterPos2f(-0.1, -0.5)
        g.f180_glBitmap(8, 8, 0.0, 0.0, 0.0, 0.0, (ctypes.c_ubyte * 8)(*([0xFF] * 8)))
        if scissor:  # (Coin left the scissor test on: the copy must still take the whole picture)
            g.f180_glScissor(0, 0, 1, 1)
            g.f180_glEnable(GL_SCISSOR_TEST)

    def pixels():
        """Qt's framebuffer read with the real OpenGL ES (bindings put back)."""
        w, h = qt["w"], qt["h"]
        gles.glBindFramebuffer(0x8CA8, qt["fbo"])
        data = (ctypes.c_ubyte * (w * h * 4))()
        gles.glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, data)

        def at(fx, fy):
            x, y = int(fx * w), int(fy * h)
            i = (y * w + x) * 4
            return tuple(int(v > 127) for v in data[i:i + 3])

        return {"red": at(0.25, 0.5), "green": at(0.78, 0.5), "gap": at(0.5, 0.8), "bitmap": at(0.47, 0.27)}

    expected = {"red": (1, 0, 0), "green": (0, 1, 0), "gap": (0, 0, 1), "bitmap": (1, 1, 1)}
    path = flat_mode._FboPath(g, lookup)
    results = []

    def scene(how, save_restore, width=64, scissor=False):
        if qt.get("w") != width:
            make_qt(width, width)
        qt_paint_starts()
        if how == "fbo":
            path.begin()
        coin_like(save_restore, scissor)
        g.gl4es_pre_swap()
        if how == "fbo":
            path.end()
        got = pixels()
        real_fb, gl4es_fb = (I * 1)(), (I * 1)()
        gles.glGetIntegerv(0x8CA6, real_fb)
        g.f180_glGetIntegerv(0x8CA6, gl4es_fb)
        if scissor:
            on = gles.glIsEnabled(GL_SCISSOR_TEST)
            g.f180_glDisable(GL_SCISSOR_TEST)
            got["scissor kept"] = on
        ok = all(got[k] == v for k, v in expected.items())
        name = "%-6s %-12s %dpx%s" % (how, "save-restore" if save_restore else "plain", width,
                                      " scissor" if scissor else "")
        state = "real fb=%s gl4es fb=%s" % ("Qt's" if real_fb[0] == qt["fbo"] else real_fb[0], gl4es_fb[0])
        print("%-34s %s  %s  %s" % (name, "DRAWN" if ok else "LOST ", got, state))
        results.append((how, save_restore, ok, real_fb[0] == qt["fbo"], gl4es_fb[0]))

    scene("direct", False)
    scene("direct", True)
    scene("fbo", False)
    scene("fbo", True)
    scene("fbo", True, width=96)  # (Qt's framebuffer grew: the fallback's is made again)
    scene("fbo", False, width=96, scissor=True)
    scene("fbo", False, width=96)
    fallback_ok = all(ok and qt_bound and gl4es_fb == 0 for how, _s, ok, qt_bound, gl4es_fb in results if how == "fbo")
    print("fallback frames copied: %d" % path.frames)
    print("RESULT: the fbo fallback %s; the direct path %s" % (
        "drew every scene" if fallback_ok else "FAILED",
        "drew every scene" if all(ok for how, _s, ok, _q, _g in results if how == "direct")
        else "lost the save-restore scene"))
    return 0 if fallback_ok else 1


if __name__ == "__main__":
    sys.exit(main())
