# SPDX-License-Identifier: LGPL-2.1-or-later
"""The triangles of a big design's bodies, made for a picture without the window standing still.

render.tessellated works inside OpenCASCADE and FreeCAD, which let nothing else of this program run: 84 bodies
with 2600 faces took ten seconds, in pieces of up to two (2026-12-28). A command-line FreeCAD beside this one
(own_process) makes the same triangles with the same code, to the last digit, while the window goes on.

    ahead = Ahead(things, tolerance)    the bodies and decals a picture will show
    while ahead.busy(): ...             a turn of work on the window's thread, a few hundredths of a second
    ahead.cancel() / ahead.close()      no longer wanted / the triangles were taken

What it made is handed to render.tessellated, which gives it out instead of working it out. A small design, a shape
that was read before, a program that does not start: then it is made here, as before. No FreeCAD call in the thread."""

import os
import tempfile
import threading
import time

from . import os_files, own_process, warn

MANY_FACES = [400]  # fewer faces to do than this: done here, sooner than another program starts (tests: another number)
TURN = 0.03  # seconds of writing shapes in one turn
ANGLE = 10.0  # render.tessellated's


def triangles(folder, files, tolerance, progress=None):
    """In the other program: render._tessellated of each file's shape (None: it could not be done)."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("no other program could be started")  # no-tr (own_process: "it runs here, as before")
    import Part

    from . import render

    made = []
    for number, name in enumerate(files):
        try:
            shape = Part.Shape()
            shape.importBinary(os.path.join(folder, name))
            made.append(render._tessellated(shape, tolerance, ANGLE))
        except Exception:
            made.append(None)
        if progress is not None and progress(number + 1, None) is False:
            break
    return made


class Ahead:
    def __init__(self, things, tolerance):
        self.tolerance = float(tolerance)
        self.shapes = []  # still to be written
        self.sent = []  # [(shape, its file)]
        self.made = None  # what the other program answered
        self.done = 0
        self._cancel = False
        self._thread = self._folder = None
        try:
            self._look(things)
        except Exception as exc:
            self.shapes = []
            warn("render: the bodies are read in this program (%s)" % exc)
        self.count = len(self.shapes)
        self.going = self.count > 0  # there is something to wait for

    def _look(self, things):
        from . import render

        faces, known = 0, []
        for body in things:
            shape = render.shape_to_read(body)
            if shape is None or any(shape.isEqual(s) for s in known):
                continue
            known.append(shape)
            if render.is_tessellated(shape, self.tolerance):
                continue
            self.shapes.append(shape)
            faces += shape.countSubElements("Face")
        if faces < MANY_FACES[0] or own_process._command() is None:
            self.shapes = []

    @property
    def share(self):
        """0..1: how much of it is done."""
        return min(1.0, self.done / float(self.count)) if self.count else 0.0

    @property
    def elsewhere(self):
        """Only the other program works now: busy() has nothing to do meanwhile."""
        return self.going and self._thread is not None

    def busy(self):
        """One turn; False when the triangles are there (or are to be made here)."""
        if self._cancel or not self.going:
            return False
        try:
            if self.shapes:
                self._write()
                return True
            if self._thread is None:
                self._thread = threading.Thread(target=self._ask, name="Fission 180 render, triangles", daemon=True)  # no-tr
                self._thread.start()
            if self._thread.is_alive():
                return True
            self._take()
        except Exception as exc:
            warn("render: the bodies are read in this program (%s)" % exc)
        self.shapes, self.going = [], False
        return False

    def _write(self):
        if self._folder is None:
            self._folder = tempfile.mkdtemp(prefix="fission180-render-shapes-")
        began = time.monotonic()
        while self.shapes and time.monotonic() - began < TURN:
            shape, name = self.shapes[0], "%d.bin" % len(self.sent)
            shape.exportBinary(os.path.join(self._folder, name))
            self.sent.append((self.shapes.pop(0), name))

    def _ask(self):
        """On a thread of its own: it waits for the other program."""

        def progress(number=0, _none=None, *_more):
            self.done = int(number or 0)
            return not self._cancel

        try:
            names = [name for _shape, name in self.sent]
            self.made = own_process.run(triangles, self._folder, names, self.tolerance, progress=progress)
        except own_process.Stopped:
            pass
        except Exception as exc:
            if not self._cancel:
                warn("render: the bodies are read in this program (%s)" % exc)
        finally:
            os_files.drop_folder(self._folder)

    def _take(self):
        from . import render

        rows = [
            (shape, self.tolerance, ANGLE, made)
            for (shape, _name), made in zip(self.sent, self.made or [])
            if made is not None
        ]
        self.made, self.sent = None, []
        if rows:
            render._READY[id(self)] = rows

    def cancel(self):
        """Not wanted any more: the other program is ended (its thread sees to it)."""
        self._cancel, self.going = True, False
        self.shapes, self.sent = [], []
        if self._thread is None and self._folder is not None:
            os_files.drop_folder(self._folder)
        self.close()

    def close(self):
        """The triangles were taken (what was not is let go)."""
        from . import render

        render._READY.pop(id(self), None)
