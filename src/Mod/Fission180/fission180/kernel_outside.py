# SPDX-License-Identifier: LGPL-2.1-or-later
"""One long OpenCASCADE call of an AI call run outside the window's process, so the window
keeps answering (known-issues: "during one single geometry calculation Windows may briefly
call the window 'Not responding'").

An AI call runs on the window's thread and lets the window live at its safe points
(ai/progress.step); one OpenCASCADE call cannot be split, and neither FreeCAD's Part nor
pythonocc lets Python's other threads run while the kernel works, so a worker thread does not
help. The check of a 1,700-face part (isValid, 5 s on Luca's computer) and the split of a
rebuild by its original (general fuse, 15 s for a Relic) are therefore run by a command-line
FreeCAD (kernel_worker.py), as pattern builds already are (pattern_progress.py), while this
process keeps calling the safe point: the window repaints, Stop works (the other program is
ended at once), clicks elsewhere are refused as during any AI call.

Only inside an AI call in the window and for big shapes (BIG_FACES); everywhere else (the
command line, the MCP server's headless mode, the tests, small shapes) the call runs here as
before. When the other program cannot be started or fails, the call runs here too.
"""

import json
import os
import shutil
import subprocess
import tempfile
import time

from . import log, os_files

BIG_FACES = 1000  # faces from which a call goes outside (isValid of 1,700 faces: 5 s)
TIMEOUT_S = 3600.0
STATE = {"runs": 0, "here": 0, "last_s": 0.0, "stopped": 0}  # what the tests look at
# (tests: True runs every call outside when a command-line FreeCAD is found, window or not)
FORCE = [False]


def _faces(*shapes):
    total = 0
    for shape in shapes:
        try:
            total += int(shape.countSubElements("Face"))
        except Exception:
            try:
                total += len(shape.Faces)
            except Exception:
                pass
    return total


def _outside_wanted(*shapes):
    if FORCE[0]:
        return True
    try:
        from .ai import progress

        if not progress.can_pump():
            return False
    except Exception:
        return False
    return _faces(*shapes) >= BIG_FACES


def _command():
    try:
        from .pattern_progress import _freecad_cmd

        return _freecad_cmd()
    except Exception:
        return None


def _worker_file():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "kernel_worker.py")


def _safe_point(what):
    """The AI call's safe point (repaint, Stop). Raises progress.Stopped when stopped."""
    try:
        from .ai import progress
    except Exception:
        return
    progress.step(what)


def _outside(op, shapes, what, fuzzy=0.0):
    """Run `op` in a command-line FreeCAD: (answer dict, folder) or None when it could not
    be done there. The caller removes the folder of an answer. Raises progress.Stopped."""
    command = _command()
    if command is None:
        return None
    folder = tempfile.mkdtemp(prefix="fission180_kernel_")
    process = None
    out = None
    started = time.time()
    answered = False
    try:
        for name, shape in zip(("a.brep", "b.brep"), shapes):
            shape.exportBrep(os.path.join(folder, name))
        with open(os.path.join(folder, "job.json"), "w", encoding="utf-8") as handle:
            json.dump({"op": op, "fuzzy": float(fuzzy or 0.0)}, handle)
        env = dict(os.environ)
        env["FISSION180_KERNEL_JOB"] = folder
        out = open(os.path.join(folder, "worker.log"), "w")
        process = subprocess.Popen(
            [command, _worker_file()],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            cwd=folder,
            **os_files.no_window(),
        )
        STATE["runs"] += 1
        done = os.path.join(folder, "done.json")
        while not os.path.isfile(done):
            if process.poll() is not None and not os.path.isfile(done):
                log("kernel: the command-line program ended without an answer (%s)" % op)
                return None
            if time.time() - started > TIMEOUT_S:
                return None
            _safe_point(what)
            time.sleep(0.02)  # on purpose: the pace of looking whether the other program is done
        with open(done, "r", encoding="utf-8") as handle:
            if not json.load(handle).get("ok"):
                return None
        with open(os.path.join(folder, "answer.json"), "r", encoding="utf-8") as handle:
            answer = json.load(handle)
        STATE["last_s"] = time.time() - started
        answered = True
        return answer, folder
    except BaseException as exc:
        from .ai import progress

        if isinstance(exc, progress.Stopped):
            STATE["stopped"] += 1
            raise
        if not isinstance(exc, Exception):
            raise
        log("kernel: could not run %s outside (%s)" % (op, exc))
        return None
    finally:
        if process is not None and process.poll() is None:
            try:
                process.kill()
                process.wait(5)
            except Exception:
                pass
        if out is not None:
            try:
                out.close()
            except Exception:
                pass
        if not answered:  # (nobody else knows of it, and it holds the parts)
            shutil.rmtree(folder, ignore_errors=True)


def is_valid(shape, what="checking that the solid is valid (OpenCASCADE)"):
    """shape.isValid(), outside for a big shape during an AI call in the window."""
    if _outside_wanted(shape):
        found = _outside("is_valid", [shape], what)
        if found is not None:
            answer, folder = found
            shutil.rmtree(folder, ignore_errors=True)
            return bool(answer.get("value"))
    STATE["here"] += 1
    return bool(shape.isValid())


def general_fuse(a, b, fuzzy=0.0, what="splitting both solids by each other (OpenCASCADE)"):
    """The pieces of a.generalFuse([b], fuzzy) (the first of the two answers), outside for
    big shapes during an AI call in the window."""
    if _outside_wanted(a, b):
        found = _outside("general_fuse", [a, b], what, fuzzy)
        if found is not None:
            _answer, folder = found
            try:
                import Part

                result = Part.Shape()
                result.importBrep(os.path.join(folder, "result.brep"))
                return result
            except Exception as exc:
                log("kernel: the split could not be read back (%s)" % exc)
            finally:
                shutil.rmtree(folder, ignore_errors=True)
    STATE["here"] += 1
    result, _map = a.generalFuse([b], fuzzy) if fuzzy else a.generalFuse([b])
    return result
