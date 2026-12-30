# SPDX-License-Identifier: LGPL-2.1-or-later
"""A crash inside OpenCASCADE is a failed step, not the end of the program (core patch #61), in real
FreeCAD without a window (Fission180Tests/unit/test_core_patches_freecad.py runs it).

The crash: a fillet exactly as big as the round end it lies on. Without the patch the program is gone
at the first one, so this has a process of its own. The last thing it does is a crash that is not
OpenCASCADE's: that one has to end the program as ever, and to be in the crash log (the file named in
FISSION180_CRASH_FILE).

Prints "kernel crash OK|BAD|SKIP <what>" per check and "kernel crash done <n>" at the end.
"""

import faulthandler
import math
import os
import sys

import FreeCAD as App
import Part

from Fission180Tests.headless.core_patches_check import built, near, patched
from Fission180Tests.headless.kernel_crash_calls import CALLS

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("kernel crash %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _block():
    """A block with a round end, and the round edge at its foot."""
    end = Part.makeCylinder(3, 10, V(20, 5, 0))
    block = Part.makeBox(20, 10, 10).fuse(end).removeSplitter().Solids[0]
    for i, edge in enumerate(block.Edges):
        if hasattr(edge.Curve, "Radius") and abs(edge.CenterOfMass.z) < 1e-6:
            return block, edge, "Edge%d" % (i + 1)
    raise RuntimeError("no round edge")


def _refused(call):
    """How a call failed, or "" when it did not."""
    try:
        call()
    except Exception as exc:
        return "%s: %s" % (type(exc).__name__, exc)
    return ""


def _others(block, edge):
    """What the kernel answers to other questions: it has to go on right."""
    ball = Part.makeSphere(2, V(10, 5, 10))
    cut = block.cut(ball)
    top = [face for face in block.Faces if near(face.CenterOfMass.z, 10)]
    return (
        cut.Volume,
        cut.isValid(),
        block.common(ball).Volume,
        block.fuse(ball).Volume,
        block.makeThickness(top, -1, 1e-3).Volume,
        block.makeFillet(2.9, [edge]).Volume,
        len(cut.tessellate(0.1)[1]),
        block.distToShape(Part.makeSphere(1, V(40, 5, 5)))[0],
    )


def calls():
    block, edge, _name = _block()
    before = _others(block, edge)
    half_ball = 2.0 / 3 * math.pi * 2**3
    _print(
        before[1] and near(before[2], half_ball), "the other questions are answered: %s" % (before,)
    )
    for what in ("makeFillet", "makeChamfer"):
        said = _refused(lambda what=what: getattr(block, what)(3, [edge]))
        _print("OCCError" in said, "%s refuses, the program goes on: %s" % (what, said))
        _print(_others(block, edge) == before, "after it the kernel answers as before")
    refused = right = 0
    for _again in range(40):
        refused += bool(_refused(lambda: block.makeFillet(3, [edge])))
        right += _others(block, edge) == before
    _print(
        (refused, right) == (40, 40), "40 in a row: %d refused, %d right after" % (refused, right)
    )


def steps():
    block, edge, name = _block()
    doc = App.newDocument("KernelCrash")
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("PartDesign::Feature", "Base")
    base.Shape = block
    for kind, size in (("Fillet", "Radius"), ("Chamfer", "Size")):
        body.Tip = base
        step = body.newObject("PartDesign::" + kind, kind)
        step.Base = (base, [name])
        setattr(step, size, 3)
        doc.recompute()
        _print("Invalid" in step.State, "%s of 3 mm fails: %s" % (kind, step.getStatusString()))
        setattr(step, size, 2.9)
        doc.recompute()
        good = step.State == ["Up-to-date"] and step.Shape.isValid()
        _print(good and step.Shape.Volume < block.Volume, "%s of 2.9 mm is computed" % kind)
        body.removeObject(step)
        doc.removeObject(step.Name)
    App.closeDocument(doc.Name)


def many_parts():
    """Each of CALLS is refused, and an everyday fillet right after it gives its exact size. The unit
    test looks for the line that says the kernel crashed after each "kernel crash start": some of
    OpenCASCADE's own code would answer "not done" to a crash, so a refusal alone shows nothing."""
    heard = App.Console.GetStatus("Console", "Log")
    App.Console.SetStatus("Console", "Log", True)
    box = Part.makeBox(10, 10, 10)
    want = 1000 - (1 - math.pi / 4) * 10
    for what, call in CALLS:
        print("kernel crash start %s" % what, flush=True)
        said = _refused(call)
        right = near(box.makeFillet(1, box.Edges[:1]).Volume, want)
        _print(said and right, "%s: %s" % (what, said or "not refused"))
    App.Console.SetStatus("Console", "Log", bool(heard))


def main():
    import traceback

    if not sys.platform.startswith("linux") or not patched() or not built("2026/12/29 20:45"):
        print("kernel crash SKIP: a program without #61", flush=True)
        print("kernel crash done 0", flush=True)
        return
    for case in (calls, steps, many_parts):
        try:
            case()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
    print("kernel crash done %d" % _checks["n"], flush=True)
    with open(os.environ["FISSION180_CRASH_FILE"], "w") as crash_file:
        faulthandler.enable(file=crash_file, all_threads=True)
        faulthandler._sigsegv()
