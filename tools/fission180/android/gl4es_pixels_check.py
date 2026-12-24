#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pictures drawn the old OpenGL way, through the phone's gl4es, on Linux: the real gl4es (the Quest
spike's Linux build: NOEGL, NO_INIT_CONSTRUCTOR, f180_ names, as on the phone, with
quest_spike/patches/) on a real OpenGL ES 3 context (Mesa, EGL surfaceless), in a Qt-like framebuffer
made with the real OpenGL ES (flat_fbo_check.py's set-up).

2026-12-14, Luca's phone: FreeCAD's sketch constraint icons and Coin's text labels (Coin's SoImage and
SoText2: glRasterPos + glDrawPixels) drew as black boxes. gl4es turns a glDrawPixels picture into a
texture whose filter it only noted (never sent to the GPU: the GPU's default needs mipmaps, so the
texture was incomplete and sampled black), and drew it with blending off (transparent pixels opaque).
patches/gl4es-blit-textures.patch fixes both. Checked here:
  - an opaque picture (glDrawPixels, RGBA) shows its colour, not black;
  - a picture with transparent pixels and blending on (as Coin draws an icon) shows the background
    where it is transparent, its colour where it is not;
  - a dimension label's way (SoDatumLabel::drawText: a texture of its own, glTexImage2D with 4
    components, a textured quad) still shows its colour.
Usage: gl4es_pixels_check.py [path/to/libgl4es_f180.so]   (exit 0: every picture drawn)
"""
import ctypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import flat_fbo_check as fc  # noqa: E402

F, I, U, P = fc.F, fc.I, fc.U, fc.P
GL_TEXTURE_2D, GL_RGBA, GL_UB = 0x0DE1, 0x1908, 0x1401
GL_BLEND, GL_DEPTH_TEST, GL_FRAMEBUFFER = 0x0BE2, 0x0B71, 0x8D40
W = H = 64


def main():
    lib = sys.argv[1] if len(sys.argv) > 1 else fc.DEFAULT_LIB
    if not os.path.exists(lib):
        print("SKIP: no Linux gl4es (%s): tools/fission180/quest_spike/build_linux.sh makes it" % lib)
        return 0
    egl = fc.egl_context()
    gles = ctypes.CDLL("libGLESv2.so.2")

    def lookup(name):
        try:
            return ctypes.cast(getattr(gles, name.decode("ascii")), P).value
        except AttributeError:
            return egl.eglGetProcAddress(name)

    def main_size(width, height):
        width[0], height[0] = W, H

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
                       ("glTexCoord2f", [F] * 2), ("glRasterPos2f", [F] * 2), ("glTranslatef", [F] * 3),
                       ("glTexImage2D", [U, I, I, I, I, I, U, U, P]), ("glDrawPixels", [I, I, U, U, P])):
        getattr(g, "f180_" + name).argtypes = args

    # the "Qt framebuffer", made and bound with the real OpenGL ES (gl4es never hears of it)
    ids = (U * 1)()
    gles.glGenTextures(1, ids)
    gles.glBindTexture(GL_TEXTURE_2D, ids[0])
    gles.glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, W, H, 0, GL_RGBA, GL_UB, None)
    tex = ids[0]
    gles.glBindTexture(GL_TEXTURE_2D, 0)
    gles.glGenFramebuffers(1, ids)
    fbo = ids[0]
    gles.glBindFramebuffer(GL_FRAMEBUFFER, fbo)
    gles.glFramebufferTexture2D(GL_FRAMEBUFFER, 0x8CE0, GL_TEXTURE_2D, tex, 0)
    assert gles.glCheckFramebufferStatus(GL_FRAMEBUFFER) == 0x8CD5, "Qt-like framebuffer incomplete"

    red = (ctypes.c_ubyte * (16 * 16 * 4))(*([255, 0, 0, 255] * 256))
    icon = []  # 16x16: a transparent border 4 pixels wide, an opaque white middle (an icon)
    for y in range(16):
        for x in range(16):
            icon += [255, 255, 255, 255] if 4 <= x < 12 and 4 <= y < 12 else [0, 0, 0, 0]
    icon = (ctypes.c_ubyte * len(icon))(*icon)
    green = (ctypes.c_ubyte * (16 * 16 * 4))(*([0, 255, 0, 255] * 256))

    def draw():
        gles.glBindFramebuffer(GL_FRAMEBUFFER, fbo)
        g.f180_glViewport(0, 0, W, H)
        g.f180_glClearColor(0.0, 0.0, 1.0, 1.0)
        g.f180_glClear(0x4100)
        for mode in (0x1701, 0x1700):
            g.f180_glMatrixMode(mode)
            g.f180_glLoadIdentity()
        g.f180_glPixelStorei(0x0CF5, 1)
        g.f180_glRasterPos2f(-0.75, 0.25)  # the opaque picture: pixels 8..24 x 40..56
        g.f180_glDrawPixels(16, 16, GL_RGBA, GL_UB, red)
        g.f180_glEnable(GL_BLEND)  # the icon, blended as Coin draws it: pixels 40..56 x 40..56
        g.f180_glBlendFunc(0x0302, 0x0303)
        g.f180_glRasterPos2f(0.25, 0.25)
        g.f180_glDrawPixels(16, 16, GL_RGBA, GL_UB, icon)
        g.f180_glDisable(GL_BLEND)
        t = (U * 1)()  # the dimension label's way: pixels 16..32 x 8..24
        g.f180_glDisable(GL_DEPTH_TEST)
        g.f180_glEnable(GL_TEXTURE_2D)
        g.f180_glEnable(GL_BLEND)
        g.f180_glGenTextures(1, t)
        g.f180_glBindTexture(GL_TEXTURE_2D, t[0])
        g.f180_glTexParameteri(GL_TEXTURE_2D, 0x2800, 0x2601)
        g.f180_glTexParameteri(GL_TEXTURE_2D, 0x2801, 0x2601)
        g.f180_glTexImage2D(GL_TEXTURE_2D, 0, 4, 16, 16, 0, GL_RGBA, GL_UB, green)
        g.f180_glBlendFunc(0x0302, 0x0303)
        g.f180_glMatrixMode(0x1700)
        g.f180_glPushMatrix()
        g.f180_glTranslatef(-0.25, -0.5, 0.0)
        g.f180_glBegin(0x0007)
        g.f180_glColor3f(1.0, 1.0, 1.0)
        for tx, ty, vx, vy in ((1, 1, -0.25, 0.25), (1, 0, -0.25, -0.25), (0, 0, 0.25, -0.25), (0, 1, 0.25, 0.25)):
            g.f180_glTexCoord2f(float(tx), float(ty))
            g.f180_glVertex2f(vx, vy)
        g.f180_glEnd()
        g.f180_glPopMatrix()
        g.f180_glDeleteTextures(1, t)
        g.f180_glDisable(GL_TEXTURE_2D)
        g.f180_glDisable(GL_BLEND)
        g.gl4es_pre_swap()
        data = (ctypes.c_ubyte * (W * H * 4))()
        gles.glBindFramebuffer(0x8CA8, fbo)
        gles.glReadPixels(0, 0, W, H, GL_RGBA, GL_UB, data)

        def at(x, y):
            i = (y * W + x) * 4
            return tuple(int(v > 127) for v in data[i:i + 3])

        return {"opaque picture": at(16, 48), "icon middle": at(48, 48), "icon border": at(41, 41),
                "label": at(24, 16), "background": at(32, 32)}

    expected = {"opaque picture": (1, 0, 0), "icon middle": (1, 1, 1), "icon border": (0, 0, 1),
                "label": (0, 1, 0), "background": (0, 0, 1)}
    print("gl4es %s on: %s" % (lib, ctypes.cast(gles.glGetString(0x1F01), ctypes.c_char_p).value.decode()))
    ok = True
    for frame in (1, 2):  # (a second frame: gl4es reuses its picture texture)
        got = draw()
        bad = {k: v for k, v in got.items() if v != expected[k]}
        ok = ok and not bad
        print("frame %d: %s%s" % (frame, "every picture drawn" if not bad else "WRONG",
                                  "" if not bad else " (got %s, expected %s)" % (bad, {k: expected[k] for k in bad})))
    print("[Fission 180] gl4es_pixels_check: %s" % ("passed" if ok else "FAILED (glDrawPixels pictures: black boxes?)"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
