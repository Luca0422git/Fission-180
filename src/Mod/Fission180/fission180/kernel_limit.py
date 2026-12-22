# SPDX-License-Identifier: LGPL-2.1-or-later
"""Geometry that OpenCASCADE may not come back from, with a time limit (jar lid, 2026-12-22:
the faces of an M64x4 thread moved 0.2 mm kept a boolean busy for more than 15 minutes, and
the whole program with it).

One OpenCASCADE call cannot be stopped from this process. So the few jobs that can run away are
done by a command-line FreeCAD (kernel_worker.py): in the window a small progress window with
Cancel is up meanwhile and the program stays alive; after LIMIT_S the other program is ended
and the job is refused (TooLong), which its step says in plain words. Cancel raises Cancelled.

What can run away: faces that wind round (winds(): a thread's helicoids, a coil), whose moved
copy nearly coincides with the face itself for many turns, and freeform faces with very many
control points (POLES). Everything else is quick and is done here, as before: starting the other
program costs a second or two.

No Qt when there is no window (the command line, the AI connector without one, the tests): the
limit holds there too.
"""

import json
import math
import os
import subprocess
import tempfile
import time

import FreeCAD as App

from . import log, os_files

LIMIT_S = [60.0]  # (a list: the tests set it)
POLES = 900  # control points of the moved faces from which the job goes outside
SAMPLES = 240  # along a face's middle line: 24 turns in one face at most (thread.py)
STATE = {"runs": 0, "too_long": 0, "cancelled": 0, "last_s": 0.0, "open": None}  # for the tests


class TooLong(Exception):
    """The kernel did not come back within the limit."""


class Cancelled(Exception):
    """The person pressed Cancel."""


class Refused(Exception):
    """The job itself said no; the text is meant for the person."""


def _line_winds(points):
    """Does this line go round (a turn or more) without closing, as a helix or a spiral?"""
    turned, before, length = 0.0, None, 0.0
    for a, b in zip(points, points[1:]):
        chord = b - a
        if chord.Length < 1e-9:
            continue
        length += chord.Length
        if before is not None:
            turned += before.getAngle(chord)
        before = chord
    if turned < 0.9 * 2.0 * math.pi:
        return False
    return (points[-1] - points[0]).Length > 1e-4 * length


def winds(face):
    """True for a face that winds round at least once and does not close: a thread's flank, a
    coil. (A vase's wall goes round too, and closes: OpenCASCADE manages those.)"""
    try:
        surface = face.Surface
        if surface.TypeId in (
            "Part::GeomPlane",
            "Part::GeomCylinder",
            "Part::GeomCone",
            "Part::GeomSphere",
            "Part::GeomToroid",
        ):
            return False
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        steps = [k / float(SAMPLES) for k in range(SAMPLES + 1)]
        return _line_winds([face.valueAt(u0 + (u1 - u0) * k, v) for k in steps]) or _line_winds(
            [face.valueAt(u, v0 + (v1 - v0) * k) for k in steps]
        )
    except Exception:
        return False


def poles(face):
    try:
        surface = face.Surface
        return int(surface.NbUPoles) * int(surface.NbVPoles)
    except Exception:
        return 0


def heavy(faces):
    """Can the kernel run away moving these faces?"""
    return sum(poles(face) for face in faces) >= POLES or any(winds(face) for face in faces)


def winding_neighbours(shape, faces):
    """The faces of `shape` that wind round and share an edge with one of `faces` (faces of
    it), themselves not among them."""
    out = []
    try:
        edges = [edge for face in faces for edge in face.Edges]
        for face in shape.Faces:
            if any(face.isSame(f) for f in faces):
                continue
            if face.Surface.TypeId != "Part::GeomBSplineSurface":
                continue
            if any(e.isSame(edge) for e in face.Edges for edge in edges) and winds(face):
                out.append(face)
    except Exception:
        pass
    return out


def _window(words):
    if not App.GuiUp:
        return None
    try:
        from .compat import QtWidgets
        from .progress_window import ProgressWindow

        if QtWidgets.QApplication.instance() is None:
            return None
        return ProgressWindow(words, name="Fission180KernelProgress", after_ms=700)
    except Exception as exc:
        log("kernel limit: no progress window (%s)" % exc)
        return None


def run(op, shapes, params, words, limit=None):
    """The job `op` of kernel_worker.py on `shapes` (one compound: faces of a solid stay its
    faces) with a time limit: (answer dict, [result shapes]). None when no command-line FreeCAD
    could be started (the caller does the job here). Raises TooLong, Cancelled or Refused.
    `words`: what the progress window says."""
    import Part

    from . import kernel_outside

    limit = LIMIT_S[0] if limit is None else limit
    command = kernel_outside._command()
    if command is None:
        log("kernel limit: no command-line program found; %s runs here" % op)
        return None
    folder = tempfile.mkdtemp(prefix="fission180_kernel_")
    process = window = out = None
    started = time.time()
    try:
        Part.makeCompound(list(shapes)).exportBinary(os.path.join(folder, "a.bin"))
        with open(os.path.join(folder, "job.json"), "w", encoding="utf-8") as handle:
            json.dump(dict(params, op=op), handle)
        env = dict(os.environ)
        env["FISSION180_KERNEL_JOB"] = folder
        out = open(os.path.join(folder, "worker.log"), "w")
        process = subprocess.Popen(
            [command, kernel_outside._worker_file()],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            cwd=folder,
            **os_files.no_window(),
        )
        STATE["runs"] += 1
        window = STATE["open"] = _window(words)
        done = os.path.join(folder, "done.json")
        while not os.path.isfile(done):
            if process.poll() is not None and not os.path.isfile(done):
                log("kernel limit: the other program ended without an answer (%s)" % op)
                raise Refused("")  # (the kernel crashed there: it would have crashed here)
            if time.time() - started > limit:
                STATE["too_long"] += 1
                raise TooLong()
            if window is not None:
                seconds = int(time.time() - started)
                window.tell("%s\n%d s (it stops by itself after %d s)" % (words, seconds, limit))
                window.pump()
                if window.cancelled():
                    STATE["cancelled"] += 1
                    raise Cancelled()
            time.sleep(0.02)  # on purpose: the pace of looking whether the other program is done
        with open(done, "r", encoding="utf-8") as handle:
            said = json.load(handle)
        if not said.get("ok"):
            raise Refused(said.get("error") if said.get("plain") else "")
        with open(os.path.join(folder, "answer.json"), "r", encoding="utf-8") as handle:
            answer = json.load(handle)
        result = Part.Shape()
        result.importBinary(os.path.join(folder, "result.bin"))
        STATE["last_s"] = time.time() - started
        return answer, result.SubShapes
    except (TooLong, Cancelled, Refused):
        raise
    except Exception as exc:
        log("kernel limit: could not run %s outside (%s)" % (op, exc))
        return None
    finally:
        if process is not None and process.poll() is None:
            try:
                process.kill()
                process.wait(5)
            except Exception:
                pass
        if window is not None:
            window.close()
        STATE["open"] = None
        if out is not None:
            try:
                out.close()
            except Exception:
                pass
        os_files.drop_folder(folder)
