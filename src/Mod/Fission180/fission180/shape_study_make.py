# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shape found on the cubes made into one closed solid (voxel_solid.solid), in a FreeCAD of its own: cutting two solids
holds up everything else in the program that asks for it, so it is done beside it, where Cancel can stop it at once. Shape
Optimization and Generative Design use it.

`made(folder, grid, density, shape, ...)` runs in a background thread and gives {"solid": path of the BREP, "points",
"triangles", "facts"}; `read_solid(path)` on the caller's thread."""

import json
import os
import pickle
import subprocess
import time

from . import log, own_process
from .simulation_core import SimulationError
from .i18n import tr
from .saved_words import known_words

SCRIPT = """# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, {package!r})
import threading
from fission180 import own_process, shape_study_make
threading.Thread(target=own_process._with_the_parent, args=({folder!r}, {parent}), daemon=True).start()
shape_study_make.work({folder!r})
"""


def _command():
    from . import simulation

    return simulation._freecad_cmd()


def made(folder, grid, density, shape, keep=(), volume=None, known=None, tell=None, command=None, rule=None, **more):
    """See above. shape, keep: Part shapes in the grid's axes, or the text of their BREP (a thread must not touch the
    design's own). tell(share, words) gives back False to stop."""
    import numpy as np

    tell = tell or (lambda share=None, words=None: True)
    text = shape if isinstance(shape, str) else shape.exportBrepToString()
    np.savez(os.path.join(folder, "in.npz"), origin=grid.origin, step=grid.step, density=np.asarray(density, np.float32),
             known=np.zeros(0, bool) if known is None else known)
    _write(folder, "shape.brep", text)
    for i, one in enumerate(keep):
        _write(folder, "keep%d.brep" % i, one if isinstance(one, str) else one.exportBrepToString())
    if rule is not None:  # (voxel_body_core.body's: a way of making that holds for the final surface)
        with open(os.path.join(folder, "rule.pkl"), "wb") as handle:
            pickle.dump(rule, handle)
    _write(folder, "in.json", json.dumps({"keep": len(keep), "volume": volume, "more": more}))
    command = command or _command()
    if command is None:  # (no command-line FreeCAD beside this one: here, the window waits)
        work(folder, tell)
    else:
        _run(folder, command, tell)
    if os.path.exists(os.path.join(folder, "failed.txt")):
        raise SimulationError(known_words(_read(folder, "failed.txt").strip()) or tr("The body could not be made."))
    if not os.path.exists(os.path.join(folder, "out.json")):
        raise SimulationError(tr("The body could not be made: the program that makes it stopped."))
    with np.load(os.path.join(folder, "out.npz")) as data:
        points, triangles = data["points"], data["triangles"]
        free = (data["free_points"], data["free_triangles"])
    return {"solid": os.path.join(folder, "solid.brep"), "points": points, "triangles": triangles, "free": free,
            "facts": json.loads(_read(folder, "out.json"))}


def read_solid(path):
    import Part

    shape = Part.Shape()
    shape.importBrep(path)
    return shape


def _write(folder, name, text):
    with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
        handle.write(text)


def _read(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _run(folder, command, tell, code=SCRIPT):
    package = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = os.path.join(folder, "make_body.py")
    _write(folder, "make_body.py", code.format(package=package, folder=folder, parent=os.getpid()))
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with open(os.path.join(folder, "make.log"), "wb") as out:
        process = subprocess.Popen([command, script], stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                   creationflags=flags, env=own_process.environment())
        try:
            while process.poll() is None:
                share, words = _progress(folder)
                if not tell(share, words):
                    return
                time.sleep(0.1)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    if not os.path.exists(os.path.join(folder, "out.json")):
        log("making the body: exit %s: %s" % (process.returncode, _read(folder, "make.log")[-600:]))


def _progress(folder):
    try:
        share, words = _read(folder, "progress.txt").split("\t", 1)
        return float(share), known_words(words)
    except (OSError, ValueError):
        return None, None


def work(folder, tell=None):
    """In the FreeCAD of its own: in.* to out.*."""
    import numpy as np
    import Part

    def progress(share, words=None, *_more):
        if tell is not None:
            return tell(share, words)
        part = os.path.join(folder, "progress.part")
        with open(part, "w", encoding="utf-8") as handle:
            handle.write("%.4f\t%s" % (float(share or 0.0), words or tr("Making the body")))  # stays-english (_progress reads it)
        try:
            os.replace(part, os.path.join(folder, "progress.txt"))
        except OSError:
            pass  # (Windows: just being read)
        return True

    try:
        from . import voxel_core, voxel_solid

        asked = json.loads(_read(folder, "in.json"))
        with np.load(os.path.join(folder, "in.npz")) as data:
            density, known = data["density"], data["known"]
            grid = voxel_core.Grid(data["origin"], float(data["step"]), density.shape)
        shape = Part.Shape()
        shape.importBrep(os.path.join(folder, "shape.brep"))
        keep = [read_solid(os.path.join(folder, "keep%d.brep" % i)) for i in range(asked["keep"])]
        rule = None
        if os.path.exists(os.path.join(folder, "rule.pkl")):
            with open(os.path.join(folder, "rule.pkl"), "rb") as handle:
                rule = pickle.load(handle)
        found = voxel_solid.solid(grid, density, shape, keep=keep, volume=asked["volume"],
                                  known=known if known.size else None, progress=progress, rule=rule, **asked["more"])
        better = rule.exact(found) if hasattr(rule, "exact") else None  # (a cut part: one line all through)
        if better is not None:
            found.shape = better
            found.facts["notes"] = [n for n in found.facts["notes"] if n != voxel_solid.NARROW_PLACE]
            found.facts.update(needles="", faces=len(better.Faces), solid_volume=better.Volume, solid_pieces=len(better.Solids))
        found.shape.exportBrep(os.path.join(folder, "solid.brep"))
        np.savez(os.path.join(folder, "out.npz"), points=np.asarray(found.points, float),
                 triangles=np.asarray(found.triangles, np.int64),
                 free_points=found.work.in_mm(found.work.free[0]), free_triangles=found.work.free[1])  # (a form is laid on these)
        _write(folder, "out.json", json.dumps(found.facts, default=lambda v: v.item() if hasattr(v, "item") else str(v)))
    except Exception as exc:
        import traceback

        print(traceback.format_exc(), flush=True)
        _write(folder, "failed.txt", str(exc) if isinstance(exc, ValueError) else tr("The body could not be made ({error}).", error=exc))
