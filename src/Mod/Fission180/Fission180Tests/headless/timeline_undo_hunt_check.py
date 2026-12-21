# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timeline and Undo hunt of 2026-12-21 (docs/fission180/dev/hunt-reports/timeline-undo.md),
in real FreeCAD without a window; run by Fission180Tests/unit/test_timeline_undo_hunt_freecad.py.
Prints "tl-undo check BAD <what>" for every failed check and "tl-undo check done <n>" at the end.

    freecadcmd -c "from Fission180Tests.headless import timeline_undo_hunt_check as c; c.main()"
"""

import FreeCAD as App

_count = [0]
_HOST = []


def _print(ok, what):
    _count[0] += 1
    print("tl-undo check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def call(tool, args=None):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    answer = headless.call(tool, args or {}, _HOST[0])
    return answer["text"], bool(answer["is_error"])


def _open_step():
    """The name of the undo step left open in the application ("" = none)."""
    active = App.getActiveTransaction()
    return active[0] if active else ""


def main():
    import os

    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    cases = [case_refused_edit_closes_its_tries, case_after_a_broken_step]
    for case in cases:
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("tl-undo check done %d" % _count[0], flush=True)


def _plate_with_boss():
    call("new_design", {"name": "Plate"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 80, 50]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    call("create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"circle": [20, 25, 6]}]})
    call("extrude", {"profile": "Sketch2", "distance": 15})
    return App.ActiveDocument


def case_refused_edit_closes_its_tries():
    """edit_step of a chamfer too big: refused with the largest size that fits, found by
    trying sizes in steps taken back. The last try left its step ("AI: trying a value") open,
    so the next change (a person's click) was filed under it."""
    doc = _plate_with_boss()
    text, error = call(
        "chamfer", {"edges": {"type": "circle", "radius": 6, "count": 2}, "distance": 1}
    )
    _print(not error, "a chamfer on the boss's two rims: %s" % text[:120])
    undo = list(doc.UndoNames)
    volume = doc.getObject("Body").Shape.Volume
    text, error = call("edit_step", {"step": "Chamfer1", "set": {"distance": 7}})
    _print(error, "a 7 mm chamfer there is refused: %s" % text[:160])
    _print(_open_step() == "", "... no undo step is left open (was %r)" % _open_step())
    _print(not doc.HasPendingTransaction, "... the design has none pending")
    _print(list(doc.UndoNames) == undo, "... the Undo list is as before: %s" % doc.UndoNames[:3])
    _print(
        abs(doc.getObject("Body").Shape.Volume - volume) < 1e-6
        and abs(doc.getObject("Chamfer1").Size.Value - 1) < 1e-9,
        "... the part is as before",
    )
    text, error = call("rename", {"target": "Extrude1", "name": "Base"})
    _print(
        doc.UndoNames[:1] == ["AI: Rename Extrude1"] and not error,
        "the next change is its own undo step: %s" % doc.UndoNames[:2],
    )
    call("undo")
    _print(
        doc.getObject("Extrude1").Label != "Base" and doc.UndoNames[:1] == ["AI: Chamfer 1 mm"],
        "... and one Undo takes back only that change: %s" % doc.UndoNames[:2],
    )


def _volume(doc, body="Body"):
    shape = doc.getObject(body).Shape
    return None if shape.isNull() else round(shape.Volume, 2)


def _rebuilt_volume(doc):
    """The body's volume after a full settled rebuild (what reopening the design shows)."""
    from fission180 import timeline_ops

    for obj in doc.Objects:
        obj.touch()
    timeline_ops.recompute(doc)
    return _volume(doc)


def case_after_a_broken_step():
    """The first extrude's sketch deleted (Extrude1 red, Fusion: it adds nothing, the steps
    after it still build). Editing the boss (Extrude2) to 30 mm answered "Done" but the
    body kept the 15 mm boss (FreeCAD's recompute stops at the red step): the answer's
    volume, the 3D view and get_design were stale until something rebuilt everything (an
    Undo of a later rename changed the part). The same for a new step after it."""
    import math

    doc = _plate_with_boss()
    text, error = call("delete_step", {"steps": ["Sketch1"]})
    _print(not error and "now fail" in text, "Sketch1 deleted, Extrude1 fails: %s" % text[:160])
    boss = math.pi * 36 * 15
    _print(_volume(doc) is not None and abs(_volume(doc) - boss) < 1, "the boss alone is left")
    text, error = call("edit_step", {"step": "Extrude2", "set": {"distance": 30}})
    shown = _volume(doc)
    _print(not error, "the boss edited to 30 mm: %s" % text[:120])
    _print(
        shown is not None and abs(shown - 2 * boss) < 1,
        "... the body is the 30 mm boss right away (%s, expected %.2f)" % (shown, 2 * boss),
    )
    _print("%.1f" % (2 * boss) in text or "%.0f" % (2 * boss) in text, "... and the answer says so")
    _print(_rebuilt_volume(doc) == shown, "... as a full rebuild gives")
    text, error = call(
        "create_sketch", {"plane": "XY", "offset": 40, "geometry": [{"circle": [20, 25, 3]}]}
    )
    import re

    found = re.search(r"id is '([^']+)'", text)
    text, error = call("extrude", {"profile": found.group(1) if found else "?", "distance": 5})
    shown = _volume(doc)
    pin = math.pi * 9 * 5
    _print(not error, "a pin on top of it: %s" % text[:120])
    _print(
        shown is not None and abs(shown - (2 * boss + pin)) < 1,
        "... is in the body right away (%s, expected %.2f)" % (shown, 2 * boss + pin),
    )
    _print(_rebuilt_volume(doc) == shown, "... as a full rebuild gives")
