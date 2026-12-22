# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Shell wall exactly as thick as the part's rounds: refused at once, never a frozen window.
Run in ONE FreeCAD without a window by Fission180Tests/unit/test_shell_freeze_freecad.py,
under a time limit: on the old code the first case never returned (the test then fails when
the time is up, instead of hanging), and the cases a millionth of a mm off crashed FreeCAD.

Found 2026-12-16: a block with 3 mm rounds on its top edges, the AI's shell with the flat top
taken away, 3 mm inside: OpenCASCADE's MakeThickSolid did not return in 10 minutes (gdb: a loop
in IntWalk_PWalking). Each round's offset by its own radius is a line, not a surface, and two
such lines meet where two rounds meet at the corner; 2.999999 mm crashed FreeCAD (segfault in
BRepOffset_Tool::Inter3D), 2.99998 mm and 3.00002 mm were answered at once. shelling.collapse
now refuses that size before OpenCASCADE is asked (the Shell dialog's preview and OK, its limit
search, the AI's shell / sf_shell / edit / limit search, a shell step's recompute: all build
through shelling.build).

Since the 2026-12-17 bug hunt such a wall is built, never asking OpenCASCADE to offset those
rounds: the shell of the part without them (shelling._without_rounds; Fusion gives the inside
sharp corners there). collapse() still refuses what that cannot build (concave rounds outside).

Checks (each "shell freeze OK|BAD <what>", a "shell freeze start <what>" before each build,
then "shell freeze done <n> checks"):
  * shelling.build on parts made with Part: a box with 3 mm rounds on its top edges, 3 mm
    inside with the top taken away, hollow, and a millionth of a mm off (the crash), rounds on
    the bottom edges, two rounds that meet, 2.5 mm rounds: answered at once, built;
    a pocket's 3 mm floor rounds with a 3 mm outside wall: refused with "exactly as thick";
  * the sizes beside it (2.99, 3.01, 3 +- 0.0002 mm) are answered (walls thinner than the
    rounds are built since 2026-12-17: shelling._rim);
  * rounds that meet smoothly (a box rounded all round, hollow 3 mm: a sharp box inside) are
    built; an outside wall on convex rounds is not refused for that reason;
  * the AI: shell (faces) and shell body (hollow) with 3 mm on a block whose top edges were
    rounded 3 mm with the fillet tool: built; 2.99 mm built;
  * a hollow shell step (Fission 180's own feature) whose rounds become 3 mm: the recompute
    returns at once with the shell built (its volume by hand), and again after saving and
    reopening the design.
"""

import math
import os
import tempfile
import time

import FreeCAD as App

from Fission180Tests.headless import work_clock

_checks = {"n": 0, "bad": 0}
WORDS = "exactly as thick"
QUICK = 20.0  # seconds a refusal may take here (it takes milliseconds; the kernel never ended)
TOP = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
TOP4 = {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}


def _print(ok, what):
    _checks["n"] += 1
    if not ok:
        _checks["bad"] += 1
    print("shell freeze %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _start(what):
    print("shell freeze start %s" % what, flush=True)  # (where a hang stopped, when one does)


def _parts():
    import Part

    V = App.Vector
    box = Part.makeBox(60, 40, 10)

    def flat(b, z):
        return abs(b.ZMin - z) < 1e-9 and abs(b.ZMax - z) < 1e-9

    top = [e for e in box.Edges if flat(e.BoundBox, 10)]
    bottom = [e for e in box.Edges if flat(e.BoundBox, 0)]
    front = [e for e in top if abs(e.BoundBox.YMax) < 1e-9]
    left = [e for e in top if abs(e.BoundBox.XMax) < 1e-9]
    upright = [e for e in box.Edges if e.BoundBox.ZLength > 9.9]
    big = Part.makeBox(60, 40, 20)
    pocket = big.cut(Part.makeBox(30, 20, 10, V(15, 10, 10)))
    floor = [
        e
        for e in pocket.Edges
        if flat(e.BoundBox, 10)
        and 14 < e.BoundBox.XMin
        and e.BoundBox.XMax < 46
        and 9 < e.BoundBox.YMin
        and e.BoundBox.YMax < 31
    ]
    return {
        "top rounds 3": box.makeFillet(3, top).Solids[0],
        "top rounds 2.5": box.makeFillet(2.5, top).Solids[0],
        "bottom rounds 3": box.makeFillet(3, bottom).Solids[0],
        "two rounds 3 that meet": box.makeFillet(3, front + left).Solids[0],
        "upright rounds 3": box.makeFillet(3, upright).Solids[0],
        "rounded all round 3": box.makeFillet(3, box.Edges).Solids[0],
        "pocket with floor rounds 3": pocket.makeFillet(3, floor).Solids[0],
    }


def _top(shape, z):
    """The name of the flat face at height z looking up."""
    for i, face in enumerate(shape.Faces, start=1):
        b = face.BoundBox
        if (
            face.Surface.__class__.__name__ == "Plane"
            and abs(b.ZMin - z) < 1e-9
            and b.ZLength < 1e-9
        ):
            return ["Face%d" % i]
    return []


# (part, top taken away?, direction, wall, refused for this reason?)
KERNEL_CASES = [
    # Since the 2026-12-17 bug hunt a wall at least as thick as outside rounds is built as the
    # shell of the part without them (shelling._without_rounds: OpenCASCADE is never asked to
    # offset such a round), so these are answered, built, at once.
    ("top rounds 3", True, "inside", 3.0, False),  # the report (AI shell, dialog)
    ("top rounds 3", True, "inside", 2.999999, False),  # crashed FreeCAD
    ("top rounds 3", True, "inside", 3.000001, False),  # crashed FreeCAD
    ("top rounds 3", False, "inside", 3.0, False),  # hollow: MakeOffsetShape, the same loop
    ("top rounds 3", True, "both", 3.0, False),  # (the outside wall: Sharp refused, say Rounded)
    ("top rounds 2.5", True, "inside", 2.5, False),
    ("bottom rounds 3", True, "inside", 3.0, False),
    ("two rounds 3 that meet", True, "inside", 3.0, False),
    ("pocket with floor rounds 3", False, "outside", 3.0, True),  # concave rounds, outside
    # beside it: the kernel answers (refused for another reason or built)
    ("top rounds 3", True, "inside", 2.99, False),
    ("top rounds 3", True, "inside", 3.01, False),
    ("top rounds 3", True, "inside", 2.9998, False),
    ("top rounds 3", True, "inside", 3.0002, False),
    ("top rounds 3", False, "inside", 2.99, False),
    ("top rounds 3", True, "outside", 3.0, False),  # convex rounds grow outward
    ("upright rounds 3", True, "inside", 3.0, False),  # rounds that meet only flat faces
    ("rounded all round 3", False, "inside", 3.0, False),  # meet smoothly: a sharp box inside
]


def check_kernel():
    from fission180 import shelling

    parts = _parts()
    for name, opened, direction, wall, refused in KERNEL_CASES:
        shape = parts[name]
        names = _top(shape, 20 if "pocket" in name else 10) if opened else []
        what = "%s%s %s %r mm" % (name, " open" if opened else " hollow", direction, wall)
        options = {"direction": direction, "inside": wall, "outside": wall, "shell_type": "sharp"}
        _start(what)
        t0 = work_clock.start()
        answer = "built"
        try:
            made = shelling.build(shape, names, options)
            answer = "built (%.3f mm3)" % made.Volume
        except shelling.ShellError as exc:
            answer = str(exc)
        seconds = work_clock.since(t0)
        said = WORDS in answer
        _print(
            said == refused and seconds < QUICK,
            "%s: %s in %.2f s (%s)"
            % (what, "refused" if said else "answered", seconds, answer[:200]),
        )
    # a box rounded all round, hollow by its rounds' radius: the inside is a sharp box
    shape = parts["rounded all round 3"]
    try:
        made = shelling.build(shape, [], {"direction": "inside", "inside": 3.0})
        inner = shape.Volume - made.Volume
        _print(
            abs(inner - 54 * 34 * 4) < 1e-6,
            "rounded all round, hollow 3 mm: inside %.4f mm3" % inner,
        )
    except shelling.ShellError as exc:
        _print(False, "rounded all round, hollow 3 mm refused: %s" % exc)


def _state():
    doc = App.ActiveDocument
    volumes = tuple(
        round(o.Shape.Volume, 6)
        for o in doc.Objects
        if o.TypeId == "PartDesign::Body" and not o.Shape.isNull()
    )
    return volumes, len([o for o in doc.Objects if "Thickness" in o.TypeId or "Shell" in o.Name])


def check_ai():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import headless

    for label, args, refused in (  # (built since 2026-12-17: shelling._without_rounds)
        ("shell faces 3", {"faces": TOP, "thickness": 3}, False),
        ("shell body 3", {"body": True, "thickness": 3}, False),
        ("shell faces inside 3", {"faces": TOP, "inside": 3, "direction": "inside"}, False),
        ("shell faces 2.99", {"faces": TOP, "thickness": 2.99}, False),
    ):
        # each on a block of its own (a shell that is built changes the design)
        host = headless.HeadlessHost(allow_overwrite=True)
        for tool, setup in (
            ("new_design", {"name": "ShellFreeze"}),
            ("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]}),
            ("extrude", {"profile": "Sketch1", "distance": 10}),
            ("fillet", {"edges": TOP4, "radius": 3}),
        ):
            answer = headless.call(tool, setup, host)
            if answer["is_error"]:
                _print(False, "setup %s: %s" % (tool, answer["text"][:300]))
                return
        before = _state()
        _start("AI " + label)
        t0 = work_clock.start()
        answer = headless.call("shell", args, host)
        seconds = work_clock.since(t0)
        text = answer["text"]
        _print(
            answer["is_error"] == refused and (WORDS in text) == refused and seconds < 120,
            "AI %s: %s in %.1f s (%s)"
            % (label, "error" if answer["is_error"] else "done", seconds, text[:240]),
        )
        if refused:
            _print(_state() == before, "AI %s: the design is as it was" % label)
        try:
            App.closeDocument(App.ActiveDocument.Name)
        except Exception:
            pass


def check_recompute():
    """A hollow shell step whose rounds become as thick as its wall: recomputed, and recomputed
    again after saving and reopening, it ends in error, never in a frozen FreeCAD."""
    from fission180 import shelling

    doc = App.newDocument("ShellFreezeRecompute")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 60, 40, 10
    doc.recompute()
    top = [
        "Edge%d" % i
        for i, e in enumerate(box.Shape.Edges, start=1)
        if abs(e.BoundBox.ZMin - 10) < 1e-9 and abs(e.BoundBox.ZMax - 10) < 1e-9
    ]
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, top)
    fillet.Radius = 2
    doc.recompute()
    shell = shelling.make(body, fillet, [], {"direction": "inside", "inside": 3.0})
    doc.recompute()
    fillet.Radius = 3
    _start("recompute: the hollow shell's rounds now 3 mm")
    t0 = time.perf_counter()
    doc.recompute()
    state = list(shell.State)
    want = 24000 - 9 * (1 - math.pi / 4) * 200 + 4 * 27 * (5 / 3.0 - math.pi / 2) - 54 * 34 * 4
    _print(
        not ("Invalid" in state or "Error" in state) and abs(shell.Shape.Volume - want) < 1e-5,
        "recompute with 3 mm rounds under a 3 mm wall: in %.2f s, the step %s, %.4f (want %.4f)"
        % (time.perf_counter() - t0, state, shell.Shape.Volume, want),
    )
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_shell_freeze_"), "freeze.FCStd")
    name = shell.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    shell = doc.getObject(name)
    for obj in doc.Objects:
        obj.touch()
    _start("recompute after reopening")
    t0 = time.perf_counter()
    doc.recompute()
    state = list(shell.State)
    _print(
        not ("Invalid" in state or "Error" in state) and abs(shell.Shape.Volume - want) < 1e-5,
        "reopened and recomputed: in %.2f s, the step %s" % (time.perf_counter() - t0, state),
    )
    App.closeDocument(doc.Name)


def main():
    for part in (check_kernel, check_ai, check_recompute):
        try:
            part()
        except Exception as exc:
            import traceback

            _print(False, "%s raised %s\n%s" % (part.__name__, exc, traceback.format_exc()))
    print("shell freeze done %d checks, %d bad" % (_checks["n"], _checks["bad"]), flush=True)
