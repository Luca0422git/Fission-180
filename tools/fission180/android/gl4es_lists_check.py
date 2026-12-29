#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Display lists that call display lists, through the Quest's gl4es, on Linux: the real gl4es (the Quest
spike's Linux build: NOEGL, NO_INIT_CONSTRUCTOR, f180_ names, with quest_spike/patches/) on a real OpenGL
ES 3 context (Mesa, EGL surfaceless), in a framebuffer made with the real OpenGL ES (as
gl4es_pixels_check.py). No Coin: the GL calls are the ones Coin's render caches make.

2026-12-15, Luca's Quest 3 (APK candidate 9): VR's controllers drew as huge dark polygons at the start,
and later without their housings. Coin keeps each unchanged part of a scene in an OpenGL display list (a
render cache) and the separator above it in another list that calls the first. gl4es copied the called
list into the caller with its real vertex and index buffers, though only the called list owns them (gl4es
shares its vertex arrays with a use count, not these buffers): when Coin threw the
caller away (it does whenever something under it changes, here every few frames as the controller's
buttons move), gl4es deleted the called list's buffers too. The called list then drew from a deleted
buffer (nothing: the housing gone) or from one whose name the driver had given out again for another
shape (that shape's vertices with this one's triangles: the huge polygons); the list's mode_inits were
also freed twice. patches/gl4es-calllist-vbo.patch gives the copy buffers of its own. Checked here, as
Coin does it:
  1. a part's list A (a red shape on the left half, drawn from vertex and index buffers, in two draws
     gl4es merges) drawn once: gl4es gives it its real buffers;
  2. a cache list B that calls A, drawn: the same picture;
  3. B deleted (Coin threw the cache away), another shape's list C (green, the whole picture) drawn:
     its real buffers may get the freed names;
  4. A drawn again: still red on the left half only (not missing, not spread over the picture);
  5. A and C deleted (nothing freed twice), an empty frame;
  6. a body as FreeCAD sends it (SoBrepFaceSet, SoBrepEdgeSet, SoBrepPointSet: point by point, between
     glBegin and glEnd, the faces' colours changing in between, lit, moved by a matrix of its own), then
     kept as fission180/draw_cache.py has Coin keep it (a list in a list, called for each eye): the very
     same picture for both eyes, also when the body is drawn anew in another colour.
The steps run in a child process, so a gl4es that aborts (the double free) is reported, not just a crash.
Usage: gl4es_lists_check.py [path/to/libgl4es_f180.so]   (exit 0: every list drew its own shape)
"""
import ctypes
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import flat_fbo_check as fc  # noqa: E402

F, I, U, P = fc.F, fc.I, fc.U, fc.P
GL_TEXTURE_2D, GL_RGBA, GL_UB, GL_FRAMEBUFFER = 0x0DE1, 0x1908, 0x1401, 0x8D40
GL_ARRAY_BUFFER, GL_ELEMENT_ARRAY_BUFFER, GL_STATIC_DRAW = 0x8892, 0x8893, 0x88E4
GL_VERTEX_ARRAY, GL_FLOAT, GL_TRIANGLES, GL_UNSIGNED_SHORT = 0x8074, 0x1406, 0x0004, 0x1403
GL_COMPILE = 0x1300
GL_LIGHTING, GL_LIGHT0, GL_COLOR_MATERIAL, GL_CULL_FACE = 0x0B50, 0x4000, 0x0B57, 0x0B44
W = H = 64


def main():
    args = [a for a in sys.argv[1:] if a != "--child"]
    lib = args[0] if args else fc.DEFAULT_LIB
    if not os.path.exists(lib):
        print("SKIP: no Linux gl4es (%s): tools/fission180/quest_spike/build_linux.sh makes it" % lib)
        return 0
    if "--child" in sys.argv:
        return steps(lib)
    sys.stdout.flush()
    done = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "--child", lib])
    if done.returncode in (0, 1):
        return done.returncode
    print("[Fission 180] gl4es_lists_check: FAILED (gl4es ended the program, exit status %d: something freed "
          "twice? Rebuild the Linux gl4es if it predates patches/gl4es-calllist-vbo.patch)" % done.returncode)
    return 1


def steps(lib):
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
    for name, args in (("glClearColor", [F] * 4), ("glColor4f", [F] * 4), ("glBufferData", [U, ctypes.c_ssize_t, P, U]),
                       ("glVertexPointer", [I, U, I, P]), ("glDrawElements", [U, I, U, P])):
        getattr(g, "f180_" + name).argtypes = args

    # the eye's picture, made and bound with the real OpenGL ES (gl4es never hears of it)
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
    assert gles.glCheckFramebufferStatus(GL_FRAMEBUFFER) == 0x8CD5, "eye-like framebuffer incomplete"

    keep = []  # (the arrays live as long as gl4es may read them)

    def shape(colour, corners):
        """A display list drawing `corners` (x0, y0, x1, y1 rectangles, two triangles each) in `colour`,
        as Coin's SoIndexedFaceSet draws from buffers (SoVBO: vertex and index buffers bound, NULL
        offsets), one glDrawElements per rectangle (gl4es merges them into one list entry)."""
        name = g.f180_glGenLists(1)
        g.f180_glNewList(name, GL_COMPILE)
        g.f180_glColor4f(*colour)
        for x0, y0, x1, y1 in corners:
            verts = (F * 12)(x0, y0, 0.0, x1, y0, 0.0, x1, y1, 0.0, x0, y1, 0.0)
            index = (ctypes.c_ushort * 6)(0, 1, 2, 0, 2, 3)
            keep.extend((verts, index))
            bufs = (U * 2)()
            g.f180_glGenBuffers(2, bufs)
            g.f180_glBindBuffer(GL_ARRAY_BUFFER, bufs[0])
            g.f180_glBufferData(GL_ARRAY_BUFFER, ctypes.sizeof(verts), verts, GL_STATIC_DRAW)
            g.f180_glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, bufs[1])
            g.f180_glBufferData(GL_ELEMENT_ARRAY_BUFFER, ctypes.sizeof(index), index, GL_STATIC_DRAW)
            g.f180_glVertexPointer(3, GL_FLOAT, 0, None)
            g.f180_glEnableClientState(GL_VERTEX_ARRAY)
            g.f180_glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, None)
            g.f180_glDisableClientState(GL_VERTEX_ARRAY)
            g.f180_glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, 0)
            g.f180_glBindBuffer(GL_ARRAY_BUFFER, 0)
        g.f180_glEndList()
        return name

    def frame(*lists):
        gles.glBindFramebuffer(GL_FRAMEBUFFER, fbo)
        g.f180_glViewport(0, 0, W, H)
        g.f180_glClearColor(0.0, 0.0, 1.0, 1.0)
        g.f180_glClear(0x4100)
        for mode in (0x1701, 0x1700):
            g.f180_glMatrixMode(mode)
            g.f180_glLoadIdentity()
        for name in lists:
            g.f180_glCallList(name)
        g.gl4es_pre_swap()
        data = (ctypes.c_ubyte * (W * H * 4))()
        gles.glBindFramebuffer(0x8CA8, fbo)
        gles.glReadPixels(0, 0, W, H, GL_RGBA, GL_UB, data)

        def at(x, y):
            i = (y * W + x) * 4
            return tuple(int(v > 127) for v in data[i:i + 3])

        return {"left top": at(16, 48), "left bottom": at(16, 16), "right top": at(48, 48), "right bottom": at(48, 16)}

    red, blue, green = (1, 0, 0), (0, 0, 1), (0, 1, 0)
    part = {"left top": red, "left bottom": red, "right top": blue, "right bottom": blue}
    print("gl4es %s on: %s" % (lib, ctypes.cast(gles.glGetString(0x1F01), ctypes.c_char_p).value.decode()), flush=True)
    ok = True

    def check(step, got, expected):
        nonlocal ok
        bad = {k: v for k, v in got.items() if v != expected[k]}
        ok = ok and not bad
        detail = "" if not bad else " (got %s, expected %s)" % (bad, {k: expected[k] for k in bad})
        print("step %s: %s%s" % (step, "right" if not bad else "WRONG", detail), flush=True)

    a = shape((1.0, 0.0, 0.0, 1.0), [(-1.0, 0.0, 0.0, 1.0), (-1.0, -1.0, 0.0, 0.0)])  # the part: left half
    check("1 (the part's list A)", frame(a), part)
    b = g.f180_glGenLists(1)  # the separator's cache: a list calling A
    g.f180_glNewList(b, GL_COMPILE)
    g.f180_glCallList(a)
    g.f180_glEndList()
    check("2 (cache list B calling A)", frame(b), part)
    g.f180_glDeleteLists(b, 1)  # the cache thrown away
    c = shape((0.0, 1.0, 0.0, 1.0), [(-1.0, -1.0, 1.0, 1.0)])  # another shape: the whole picture
    check("3 (another shape's list C)", frame(c), {k: green for k in part})
    check("4 (A again, after B was deleted)", frame(a), part)
    g.f180_glDeleteLists(a, 1)
    g.f180_glDeleteLists(c, 1)
    check("5 (A and C deleted; an empty frame)", frame(), {k: blue for k in part})
    for name, args in (("glVertex3f", [F] * 3), ("glNormal3f", [F] * 3), ("glLineWidth", [F]), ("glPointSize", [F]),
                       ("glRotatef", [F] * 4), ("glScalef", [F] * 3), ("glTranslatef", [F] * 3)):
        getattr(g, "f180_" + name).argtypes = args

    def body(tint):
        """A box with a face in each of six colours, its edges and its corners."""
        g.f180_glPushMatrix()
        g.f180_glTranslatef(0.1, -0.05, 0.0)
        g.f180_glEnable(GL_LIGHTING)
        g.f180_glBegin(GL_TRIANGLES)
        for n in range(6):
            axis, side = n // 2, 1.0 if n % 2 else -1.0
            g.f180_glColor4ub(tint, 40 + 40 * n, 250 - 40 * n, 255)
            g.f180_glNormal3f(*[side if i == axis else 0.0 for i in range(3)])
            for u, v in ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)):
                spot = [0.5 * u, 0.5 * v]
                spot.insert(axis, 0.5 * side)
                g.f180_glVertex3f(*spot)
        g.f180_glEnd()
        g.f180_glDisable(GL_LIGHTING)
        g.f180_glColor4ub(255, 255, tint, 255)
        g.f180_glLineWidth(2.0)
        for z in (-0.5, 0.5):  # (an edge is a strip of its own)
            g.f180_glBegin(0x0003)
            for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5), (-0.5, -0.5)):
                g.f180_glVertex3f(x, y, z)
            g.f180_glEnd()
        g.f180_glColor4ub(tint, 0, 255, 255)
        g.f180_glPointSize(3.0)
        g.f180_glBegin(0x0000)
        for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
            g.f180_glVertex3f(x, y, 0.5)
        g.f180_glEnd()
        g.f180_glPopMatrix()

    def eyes(draw):
        """The body for the left and the right eye, all values of both pictures."""
        both = []
        for turn in (30.0, 36.0):
            gles.glBindFramebuffer(GL_FRAMEBUFFER, fbo)
            g.f180_glViewport(0, 0, W, H)
            g.f180_glClearColor(0.1, 0.1, 0.2, 1.0)
            g.f180_glClear(0x4100)
            for what in (GL_LIGHT0, GL_COLOR_MATERIAL, GL_CULL_FACE):
                g.f180_glEnable(what)
            g.f180_glMatrixMode(0x1701)
            g.f180_glLoadIdentity()
            g.f180_glMatrixMode(0x1700)
            g.f180_glLoadIdentity()
            g.f180_glRotatef(turn, 0.3, 1.0, 0.1)
            draw()
            for what in (GL_LIGHT0, GL_COLOR_MATERIAL, GL_CULL_FACE):
                g.f180_glDisable(what)
            g.gl4es_pre_swap()
            data = (ctypes.c_ubyte * (W * H * 4))()
            gles.glBindFramebuffer(0x8CA8, fbo)
            gles.glReadPixels(0, 0, W, H, GL_RGBA, GL_UB, data)
            both.append(bytes(data))
        return both

    def kept(tint):
        """Two lists: the body, and the one around it that calls it."""
        names = g.f180_glGenLists(1), g.f180_glGenLists(1)
        g.f180_glNewList(names[0], GL_COMPILE)
        body(tint)
        g.f180_glEndList()
        g.f180_glNewList(names[1], GL_COMPILE)
        g.f180_glCallList(names[0])
        g.f180_glEndList()
        return names

    for step, tint in (("6 (a body kept)", 30), ("6 (the body in another colour)", 220)):
        plain = eyes(lambda: body(tint))
        lists = kept(tint)
        for again in range(2):
            got = eyes(lambda: g.f180_glCallList(lists[1]))
            wrong = [sum(a != b for a, b in zip(one, two)) for one, two in zip(plain, got)]
            seen = len({plain[0][i:i + 3] for i in range(0, len(plain[0]), 4)})
            good = wrong == [0, 0] and seen > 4 and plain[0] != plain[1]  # (behind, two faces, edges, corners)
            ok = ok and good
            print("step %s, drawn %s: %s" % (step, "again" if again else "once", "right" if good else
                  "WRONG (values that differ: %s; colours seen: %d)" % (wrong, seen)), flush=True)
        for name in lists[::-1]:
            g.f180_glDeleteLists(name, 1)
    print("[Fission 180] gl4es_lists_check: %s" % (
        "passed" if ok else "FAILED (what is kept in display lists draws wrong: VR's controllers did, 2026-12-15)"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
