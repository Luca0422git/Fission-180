# SPDX-License-Identifier: LGPL-2.1-or-later
"""A slip in a script or by an AI app (a wrong value given to a function of FreeCAD) is an error message
and never ends the program (docs/fission180/core-patches.md #72 and on). Each of these calls ended the
released program, or never came back. In real FreeCAD without a window; Fission180Tests/unit/
test_core_patches_freecad.py runs it in a program of its own.

Prints "wrong arguments start <what>" before each call, "wrong arguments OK|BAD <what>" after it,
"wrong arguments done <n>" at the end. FISSION180_ONLY=<number> runs that call alone, on any program."""

import os
import sys

import FreeCAD as App
import Part

V = App.Vector
ONLY = os.environ.get("FISSION180_ONLY", "")
_state = {"n": 0}


def _try(what, call, wanted="refused"):
    """`call` is refused with a Python error, or gives what `wanted` (a function) says yes to."""
    _state["n"] += 1
    if ONLY and ONLY != str(_state["n"]):
        return
    print("wrong arguments start %d %s" % (_state["n"], what), flush=True)
    try:
        gave = call()
    except Exception as exc:
        said = "%s: %s" % (type(exc).__name__, exc)
        ok = wanted == "refused" and "exception set" not in said
    else:
        said = "gave %r" % (gave,)
        ok = wanted != "refused" and bool(wanted(gave))
    print("wrong arguments %s %s (%s)" % ("OK" if ok else "BAD", what, ascii(said)[:200]), flush=True)


def _document():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    return App.newDocument("Wrong")


def constructors():
    """#72: what a constructor threw went through Python to the end of the program."""
    import Import
    import Points
    import Surface

    _try("Part.BSplineCurve(None)", lambda: Part.BSplineCurve(None))
    _try("Part.Face of two texts", lambda: Part.Face("x", "x"))
    _try("Part.Solid of a shape without anything", lambda: Part.Solid(Part.Shape()))
    _try("Surface.BlendPoint(None)", lambda: Surface.BlendPoint(None))
    _try("Import.StepShape of a file that is not there", lambda: Import.StepShape("/no/such/file.step"))
    _try("Points.Points of a file that is not there", lambda: Points.Points("/no/such/file.asc"))
    square = Part.makeBox(1, 1, 1).Face1
    _try("Part.Face of a face", lambda: Part.Face(square).Area, lambda area: abs(area - 1) < 1e-9)


PARTS = (constructors,)


def patched():
    """True when the running program has these patches (they came in the same full build). Asked without any
    danger: before #72 a number that is too large was "a result with an exception set", a SystemError."""
    thing = _document().addObject("App::FeaturePython", "Thing")
    thing.addProperty("App::PropertyInteger", "Number")
    try:
        setattr(thing, "Number", 2**70)
    except OverflowError:
        return True
    except SystemError:
        return False
    return False


def _still_works():
    doc = _document()
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    return abs(box.Shape.Volume - 1000) < 1e-6


def main():
    if ONLY or patched():
        for part in PARTS:
            part()
        if not ONLY:
            _try("and the program still computes", _still_works, bool)
    else:
        print("wrong arguments SKIP: this program is from before core patch 72", flush=True)
    print("wrong arguments done %d" % _state["n"], flush=True)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
