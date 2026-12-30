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


def refused_numbers():
    """#76: a whole number that is too large was refused, but the property had become -1."""
    doc = _document()
    thing = doc.addObject("App::FeaturePython", "Thing")
    huge = 2**70

    def set_to(kind, good, wrong):
        name = "%s%d" % (kind, _state["n"])
        thing.addProperty("App::Property" + kind, name)
        if kind == "Enumeration":
            setattr(thing, name, ["a", "b", "c"])
        setattr(thing, name, good)
        before = repr(getattr(thing, name))
        try:
            setattr(thing, name, wrong)
        except Exception as exc:
            refused = "exception set" not in str(exc)
            return refused, repr(getattr(thing, name)) == before, "%s: %s" % (type(exc).__name__, exc)
        return "taken", getattr(thing, name)

    for kind, good, wrong in (
        ("Integer", 7, huge), ("IntegerConstraint", 7, huge), ("Percent", 7, huge), ("IntegerList", [7, 8], [1, huge]),
        ("IntegerSet", [7, 8], [1, huge]), ("Enumeration", "b", huge), ("BoolList", [True, False], [True, huge]),
        ("Color", (0.5, 0.25, 0.75, 0.0), -1), ("Float", 7.5, 10**400), ("Length", 7.5, 10**400),
        ("FloatConstraint", 7.5, 10**400), ("Vector", V(1, 2, 3), (1, 10**400, 3)),
        ("Color", (0.5, 0.25, 0.75, 0.0), (1, 10**400, 3)), ("IntegerList", [7, 8], {huge: 5}),
    ):
        _try(
            "a%s property refuses a number and keeps its value" % ("n " + kind if kind[0] in "IE" else " " + kind),
            lambda: set_to(kind, good, wrong), lambda gave: gave[:2] == (True, True),
        )
    def material_keeps(wrong):
        material = App.Material(DiffuseColor=(0.5, 0.25, 0.75, 0.0))
        before = material.DiffuseColor
        try:
            material.DiffuseColor = wrong
        except Exception as exc:
            return "exception set" not in str(exc) and material.DiffuseColor == before
        return False

    for wrong in (-1, (1, 10**400, 3)):
        _try(
            "a material refuses a colour and keeps its own (%s)" % ("-1" if wrong == -1 else "a list"),
            lambda: material_keeps(wrong), bool,
        )
    for kind, wanted in (("Float", 2.0**70), ("Length", 2.0**70), ("FloatList", [2.0**70])):
        _try(
            "a %s property takes a large whole number as it takes the decimal one" % kind,
            lambda: set_to(kind, [1.5] if kind == "FloatList" else 1.5, [huge] if kind == "FloatList" else huge),
            lambda gave: gave[0] == "taken" and getattr(gave[1], "Value", gave[1]) == wanted,
        )
    for kind, value in (
        ("Integer", -1), ("Integer", 2**31 - 1), ("IntegerConstraint", -1), ("Float", -1), ("Distance", -1),
        ("IntegerList", [-1]),
    ):
        _try(
            "a property (%s) takes %s as before" % (kind, value),
            lambda: set_to(kind, [5] if kind == "IntegerList" else 5, value),
            lambda gave: gave[0] == "taken" and getattr(gave[1], "Value", gave[1]) == value,
        )


PARTS = (constructors, refused_numbers)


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
