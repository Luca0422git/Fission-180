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
    cases = [
        case_refused_edit_closes_its_tries,
        case_after_a_broken_step,
        case_shell_keeps_its_face_when_a_move_is_undone,
        case_delete_body_pattern_is_one_undo,
        case_new_steps_go_in_at_the_marker,
        case_an_early_step_added_and_taken_away_again,
        case_a_taper_under_later_steps,
        case_undo_of_an_edit_that_moved_later_picks,
        case_undo_of_an_edit_that_settled_after_its_undo_step,
        case_a_thicker_plate_keeps_the_bevel_at_the_holes_mouth,
        case_steps_switched_off_and_on_under_a_bevel,
        case_a_hole_before_a_shell_deleted,
        case_a_keyway_moved_before_the_hub,
    ]
    only = os.environ.get("FISSION180_CASES")  # (names, with commas)
    cases = [case for case in cases if not only or case.__name__ in only.split(",")]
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


TOP = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}


def _open_face(shell):
    """Where the face the Shell takes away lies on its base: (z, normal z)."""
    base, subs = shell.Base
    face = base.Shape.getElement(subs[0].lstrip("?"))
    return round(face.CenterOfMass.z, 3), round(face.normalAt(0, 0).z, 3)


def case_shell_keeps_its_face_when_a_move_is_undone():
    """A plate shelled open at the top; a pin joined to it before the Shell, then dragged
    further up the timeline, and that undone. While a step moves, FreeCAD builds the Shell
    once on a wrong face (its old name on its new base): that face was remembered as the
    picked one, and the Undo's "same face as before" opened the box at the bottom."""
    from fission180 import timeline_core as core, timeline_ops as ops

    call("new_design", {"name": "Box"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    call(
        "primitive",
        {"kind": "box", "plane": "XY", "x": 40, "y": 10, "length": 40, "width": 20, "height": 20}
        | {"operation": "cut"},
    )
    call("create_sketch", {"plane": "XY", "geometry": [{"circle": [30, 20, 5]}]})
    call("extrude", {"profile": "Sketch2", "distance": 30, "operation": "cut"})
    text, error = call("shell", {"faces": TOP, "thickness": 2})
    doc = App.ActiveDocument
    shell = doc.getObject("Shell1")
    _print(not error and _open_face(shell) == (10, 1), "a box open at the top: %s" % text[:120])
    tl = ops.timeline(doc)
    tips, before = core.marker_for_slot(tl, tl.find("Extrude2").index + 1)
    ops.roll(doc, tips, before=before)
    pin = {"kind": "cylinder", "plane": "XY", "x": 11, "y": 6, "diameter": 6, "height": 30}
    text, error = call("primitive", pin | {"operation": "join"})
    _print(not error, "a pin joined before the Shell: %s" % text[:120])
    _print(
        _open_face(shell) == (10, 1), "... the Shell is on the top face: %s" % (_open_face(shell),)
    )
    name = [i.name for i in ops.timeline(doc).items if i.name.startswith("Primitive")][-1]
    was = (shell.Base[0].Name, list(shell.Base[1]), round(shell.Shape.Volume, 3))
    ops.move(doc, name, 2)
    _print(
        _open_face(shell)[1] == 1, "the pin moved up: still the top face: %s" % (_open_face(shell),)
    )
    call("undo")
    now = (shell.Base[0].Name, list(shell.Base[1]), round(shell.Shape.Volume, 3))
    _print(now == was, "... and back with Undo, exactly as it was: %s, was %s" % (now, was))


def case_delete_body_pattern_is_one_undo():
    """Delete on a Mirror (or pattern) of a body takes its copy along, as one undo step. (In
    the window the copy went a moment later, as an undo step of its own; without a window it
    stayed behind, a body nothing updates.)"""
    from fission180 import timeline_ops as ops

    call("new_design", {"name": "Twins"})
    call(
        "primitive",
        {"kind": "box", "plane": "XY", "x": 20, "y": 0}
        | dict.fromkeys(("length", "width", "height"), 10),
    )
    text, error = call("mirror", {"bodies": ["Primitive1"], "plane": "YZ"})
    doc = App.ActiveDocument
    count = len(ops.bodies(doc))
    _print(not error and count == 2, "a box and its mirror image: %s" % text[:120])
    undo = len(doc.UndoNames)
    ops.delete(doc, ["Mirror1"])
    _print(len(ops.bodies(doc)) == 1, "Mirror deleted: its copy went too")
    _print(len(doc.UndoNames) == undo + 1, "... as one undo step: %s" % doc.UndoNames[:2])
    doc.undo()
    _print(len(ops.bodies(doc)) == 2, "... one Undo brings both back")


def _states(doc):
    from fission180 import timeline_ops as ops

    return [(i.name, i.state) for i in ops.timeline(doc).items]


def _roll_after(doc, name):
    from fission180 import timeline_core as core, timeline_ops as ops

    tl = ops.timeline(doc)
    tips, before = core.marker_for_slot(tl, tl.find(name).index + 1)
    ops.roll(doc, tips, before=before)


def case_new_steps_go_in_at_the_marker():
    """Two bodies; the marker dragged back to right after the first one's extrude, then a new
    sketch and its extrude: both go in at the marker (Fusion). The new sketch went after
    the second body's steps instead (it was made later), among the rolled-back ones: hidden
    by the marker, and the extrude showed after steps that were not there yet."""
    call("new_design", {"name": "Marker"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    box = {"kind": "box", "plane": "XY", "x": 100, "y": 0, "length": 10, "width": 10, "height": 10}
    call("primitive", box | {"operation": "new_body"})
    call("create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"circle": [10, 10, 3]}]})
    doc = App.ActiveDocument
    text, error = call("activate", {"target": "Body"})
    _print(not error, "the first body is the active one: %s" % text[:100])
    call("create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"circle": [40, 10, 3]}]})
    call("extrude", {"profile": "Sketch3", "distance": 5, "operation": "join"})
    old = [n for n, _s in _states(doc)]
    _print(len(old) == 6, "six steps in two bodies: %s" % old)
    _roll_after(doc, "Extrude1")
    _print([n for n, s in _states(doc) if s == "done"] == old[:2], "rolled back to Extrude1")
    text, error = call(
        "create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"circle": [30, 20, 4]}]}
    )
    _print(not error, "a new sketch there: %s" % text[:100])
    now = _states(doc)
    new = [n for n, _s in now if n not in old]
    _print(
        [n for n, _s in now] == old[:2] + new + old[2:]
        and [s for _n, s in now] == ["done"] * 3 + ["rolled_back"] * 4,
        "... goes in right after Extrude1 and is not rolled back: %s" % now,
    )
    text, error = call("extrude", {"profile": new[0], "distance": 7, "operation": "join"})
    _print(not error, "... and extruded: %s" % text[:100])
    now = _states(doc)
    new = [n for n, _s in now if n not in old]
    _print(
        [n for n, _s in now] == old[:2] + new + old[2:]
        and [s for _n, s in now] == ["done"] * 4 + ["rolled_back"] * 4,
        "... goes in after its sketch: %s" % now,
    )
    call("roll_timeline", {"to": "end"})
    _print([s for _n, s in _states(doc)] == ["done"] * 8, "rolled forward: all of them count")
    shape = doc.getObject("Body").Shape
    import math

    wanted = 24000 + math.pi * (16 * 7 + 9 * 5)
    _print(abs(shape.Volume - wanted) < 0.01, "... %.2f mm3, by hand %.2f" % (shape.Volume, wanted))


def _summary(doc):
    """{step: (its status, its solid's volume)} of the timeline."""
    from fission180 import timeline_ops as ops

    found = {}
    for item in ops.timeline(doc).items:
        shape = doc.getObject(item.name).Shape
        found[item.name] = (item.status, item.suppressed, round(shape.Volume, 3))
    return found


def case_an_early_step_added_and_taken_away_again():
    """A plate with bevels, a sketch on its side face and a pin extruded from it. A hole cut in
    early (the marker rolled back), then deleted, suppressed or moved: the side face is as it
    was, so the sketch stays on it. Deleting the hole left the sketch red for good ("subshape
    not found"), its pin no longer following the plate; suppressing the hole switched the
    sketch and the pin off with it."""
    from fission180 import timeline_ops as ops

    call("new_design", {"name": "Side"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 80, 50], "name": "base"}]})
    call("extrude", {"profile": "Sketch1", "distance": 12})
    bottom = {"type": "line", "at": {"axis": "z", "value": "min"}, "count": 4}
    call("chamfer", {"edges": bottom, "distance": 1})
    side = {"normal": [1, 0, 0], "at": {"axis": "x", "value": "max"}, "count": 1}
    call("create_sketch", {"face": side, "geometry": [{"circle": [25, 6, 2]}]})
    text, error = call("extrude", {"profile": "Sketch2", "distance": 5, "operation": "join"})
    doc = App.ActiveDocument
    plain = _summary(doc)
    _print(not error and {s[0] for s in plain.values()} == {"ok"}, "a plate with a pin on its side")
    _roll_after(doc, "Extrude1")
    hole = {"kind": "cylinder", "plane": "XY", "x": 40, "y": 40, "diameter": 6, "height": 60}
    call("primitive", hole | {"operation": "cut"})
    call("roll_timeline", {"to": "end"})
    holed = _summary(doc)
    _print({s[0] for s in holed.values()} == {"ok"}, "a hole cut in early: %s" % holed)
    ops.suppress(doc, ["Primitive1"])
    now = _summary(doc)
    off = [n for n, s in now.items() if s[1]]
    _print(off == ["Primitive1"], "suppressed: only the hole goes off (off: %s)" % off)
    _print(now["Extrude2"][2] == plain["Extrude2"][2], "... the part as before the hole: %s" % now)
    ops.unsuppress(doc, ["Primitive1"])
    _print(_summary(doc) == holed, "back on: as it was: %s" % _summary(doc))
    ops.delete(doc, ["Primitive1"])
    _print(_summary(doc) == plain, "deleted: as before it: %s" % _summary(doc))
    text, error = call(
        "set_sketch_dimension", {"sketch": "Sketch1", "constraint": "base.width", "value": 100}
    )
    now = _summary(doc)
    box = doc.getObject("Body").Shape.BoundBox
    _print(
        {s[0] for s in now.values()} == {"ok"} and abs(box.XMax - 105) < 1e-6,
        "the plate made wider: the pin follows (to x %.3f, by hand 105): %s" % (box.XMax, now),
    )


def case_a_taper_under_later_steps():
    """A plate, its four upright corners rounded, a boss on its top face, a pin on its side
    face. The plate's extrude tapered 5 degrees and back: the rounds stay on the corners
    (the kernel makes a tapered corner a straight B-spline, not a line: "some edges no longer
    exist"), the sketches on their faces. Undo of the taper gives back exactly what was there
    (the sketches were put on other faces after the undo step was closed: they stayed red)."""
    call("new_design", {"name": "Taper"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 80, 50]}]})
    call("extrude", {"profile": "Sketch1", "distance": 12})
    call("fillet", {"edges": {"type": "line", "parallel": [0, 0, 1], "count": 4}, "radius": 4})
    call("create_sketch", {"face": TOP, "geometry": [{"circle": [20, 25, 6]}]})
    call("extrude", {"profile": "Sketch2", "distance": 15, "operation": "join"})
    side = {"normal": [1, 0, 0], "at": {"axis": "x", "value": "max"}, "count": 1}
    call("create_sketch", {"face": side, "geometry": [{"circle": [25, 6, 2]}]})
    text, error = call("extrude", {"profile": "Sketch3", "distance": 5, "operation": "join"})
    doc = App.ActiveDocument
    plain = _summary(doc)
    _print(not error and {s[0] for s in plain.values()} == {"ok"}, "a rounded plate, boss, pin")
    text, error = call("edit_step", {"step": "Extrude1", "set": {"taper": 5}})
    tapered = _summary(doc)
    _print(
        not error and {s[0] for s in tapered.values()} == {"ok"},
        "the plate tapered 5 degrees: nothing red: %s" % {n: s[0] for n, s in tapered.items()},
    )
    call("undo")
    _print(_summary(doc) == plain, "Undo: as it was: %s" % _summary(doc))
    call("redo")
    _print(_summary(doc) == tapered, "Redo: tapered again: %s" % _summary(doc))
    call("edit_step", {"step": "Extrude1", "set": {"taper": 0}})
    _print(_summary(doc) == plain, "the taper taken away: as before it: %s" % _summary(doc))


def case_undo_of_an_edit_that_moved_later_picks():
    """An edit after which a later step cannot be built: what was changed to keep the steps after
    it going is part of the edit's undo step (executor.change, preview.end_transaction)."""
    call("new_design", {"name": "Moved"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 80, 50]}]})
    call("extrude", {"profile": "Sketch1", "distance": 12})
    call("fillet", {"edges": {"type": "line", "parallel": [0, 0, 1], "count": 4}, "radius": 4})
    call("create_sketch", {"face": TOP, "geometry": [{"circle": [40, 25, 3]}]})
    call("extrude", {"profile": "Sketch2", "distance": 15, "operation": "join"})
    doc = App.ActiveDocument
    plain = _summary(doc)
    # the outline becomes a circle: the four corners, and the rounds on them, are gone
    gone = {"sketch": "Sketch1", "curves": list(range(len(doc.Sketch1.Geometry)))}
    count = len(doc.UndoNames)
    call("sketch_delete", gone)
    call("add_to_sketch", {"sketch": "Sketch1", "geometry": [{"circle": [40, 25, 30]}]})
    states = {n: s[0] for n, s in _summary(doc).items()}
    _print(
        states.get("Fillet1") == "error",
        "the plate made round: its corner rounds fail: %s" % states,
    )
    while len(doc.UndoNames) > count:
        call("undo")
    _print(_summary(doc) == plain, "Undo: as it was: %s" % _summary(doc))


def _ties(sketch):
    ties = [(c.Type, c.First, c.Second, round(c.Value, 6)) for c in sketch.Constraints]
    return ties, sorted(sketch.ExpressionEngine)


def case_undo_of_an_edit_that_settled_after_its_undo_step():
    """What the window does: the edit's undo step is closed, and then everything after it is computed
    and settles. A rounded plate; on its top a boss with a size from the plate's left edge, a hole with a
    bevel at its mouth, a pocket pulled deeper. The plate drawn round, Undo, Redo, Undo: every time what
    it was, without a warning (the sketch looked for the top of the round plate, and stayed off)."""
    import Part
    import Sketcher

    from fission180 import timeline_ops

    call("new_design", {"name": "Settled"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 80, 50]}]})
    call("extrude", {"profile": "Sketch1", "distance": 12})
    call("fillet", {"edges": {"type": "line", "parallel": [0, 0, 1], "count": 4}, "radius": 4})
    call("create_sketch", {"face": TOP, "geometry": [{"circle": [40, 25, 3]}]})
    doc = App.ActiveDocument
    boss = doc.Sketch2
    top, name = boss.AttachmentSupport[0][0], boss.AttachmentSupport[0][1][0]
    boss.addExternal(top.Name, name, False, False)  # (the face's edges, not part of the profile)
    left = [
        -i - 1
        for i, g in enumerate(boss.ExternalGeo)
        if i > 1
        and g.TypeId.endswith("LineSegment")
        and abs(g.StartPoint.x) + abs(g.EndPoint.x) < 1e-6
    ]
    for i in reversed(range(len(boss.Constraints))):
        if boss.Constraints[i].Type in ("Distance", "DistanceX"):
            boss.delConstraint(i)
    size = boss.addConstraint(Sketcher.Constraint("Distance", 0, 3, left[0], 40.0))
    boss.setExpression("Constraints[%d]" % size, "Extrude1.Length + 28 mm")
    up = [i for i, c in enumerate(boss.Constraints) if c.Type == "DistanceY"]
    for i in reversed(up):  # (another one after it: its number changes when the size goes)
        boss.delConstraint(i)
    up = boss.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, 0, 3, 25.0))
    boss.setExpression("Constraints[%d]" % up, "2 * Extrude1.Length + 1 mm")
    doc.recompute()
    call("extrude", {"profile": "Sketch2", "distance": 15, "operation": "join"})
    face = {"normal": [0, 0, 1], "at": {"axis": "z", "value": 12}, "count": 1}
    call("hole", {"face": face, "at": [60, 25, 12], "diameter": 7, "depth": 6})
    mouth = {"type": "circle", "radius": 3.5, "at": {"axis": "z", "value": 12}, "count": 1}
    call("chamfer", {"edges": mouth, "distance": 0.5})
    call("create_sketch", {"face": face, "geometry": [{"circle": [25, 25, 4]}]})
    call("extrude", {"profile": "Sketch3", "distance": -3, "operation": "cut"})
    floor = {"normal": [0, 0, 1], "at": {"axis": "z", "value": 9}, "count": 1}
    text, error = call("press_pull", {"face": floor, "distance": -2})
    _print(not error, "a pocket pulled deeper: %s" % text[:100])

    def state():
        doc.recompute()
        timeline_ops.settle(doc)
        said = {o.Name: timeline_ops.problem(o) for o in doc.Objects}
        said = {n: s for n, s in said.items() if s[0]}
        return _summary(doc), _ties(boss), _ties(doc.Sketch3), said

    plain = state()
    _print(not plain[3] and len(left) == 1, "nothing to say about it: %s" % (plain[3],))
    drawn = doc.Sketch1

    def draw_round():
        drawn.delGeometries(list(range(len(drawn.Geometry))))
        drawn.addGeometry(Part.Circle(App.Vector(40, 25, 0), App.Vector(0, 0, 1), 30))

    doc.openTransaction("Circle")
    draw_round()
    doc.commitTransaction()
    round_one = state()
    _print("Fillet1" in round_one[3], "drawn round, its corner rounds fail: %s" % (round_one[3],))
    for what, turn, was in (
        ("Undo", doc.undo, plain),
        ("Redo", doc.redo, round_one),
        ("Undo again", doc.undo, plain),
    ):
        turn()
        now = state()
        off = [(a, b) for a, b in zip(now, was) if a != b]
        _print(not off, "%s after it settled: as it was: %s" % (what, off))
    draw_round()
    state()
    drawn.delGeometries([0])
    at = [App.Vector(*p) for p in ((0, 0), (80, 0), (80, 50), (0, 50))]
    for a, b in zip(at, at[1:] + at[:1]):
        drawn.addGeometry(Part.LineSegment(a, b))
    now = state()
    off = [(a, b) for a, b in zip(now, plain) if a != b]
    _print(not off, "The rectangle drawn again by hand, no Undo: as it was: %s" % off)


def case_a_thicker_plate_keeps_the_bevel_at_the_holes_mouth():
    """A plate with rounded corners and a boss, a blind hole in its top with a bevel at its
    mouth. The plate made 30 mm thick instead of 12, and 12 again: the bevel stays at the
    mouth (it went to the bottom of the hole, the same circle 6 mm lower, without a word)."""
    call("new_design", {"name": "Mouth"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 80, 50]}]})
    call("extrude", {"profile": "Sketch1", "distance": 12})
    call("fillet", {"edges": {"type": "line", "parallel": [0, 0, 1], "count": 4}, "radius": 4})
    call("create_sketch", {"face": TOP, "geometry": [{"circle": [20, 25, 6]}]})
    call("extrude", {"profile": "Sketch2", "distance": 15, "operation": "join"})
    face = {"normal": [0, 0, 1], "at": {"axis": "z", "value": 12}, "count": 1}
    call("hole", {"face": face, "at": [60, 25, 12], "diameter": 7, "depth": 6})
    mouth = {"type": "circle", "radius": 3.5, "at": {"axis": "z", "value": 12}, "count": 1}
    text, error = call("chamfer", {"edges": mouth, "distance": 0.5})
    doc = App.ActiveDocument
    plain = _summary(doc)
    _print(not error, "a bevel at the mouth of a hole: %s" % text[:100])

    def height():
        base, subs = doc.getObject("Chamfer1").Base
        return round(base.Shape.getElement(subs[0]).Curve.Center.z, 6)

    for z in (30, 7, 12):
        call("edit_step", {"step": "Extrude1", "set": {"distance": z}})
        _print(height() == z, "the plate %d mm thick: the bevel at z = %s" % (z, height()))
    _print(_summary(doc) == plain, "... and the part as at first: %s" % _summary(doc))


def case_steps_switched_off_and_on_under_a_bevel():
    """A tray (a drafted box, shelled) with three holes through its floor, its bottom face pulled
    1 mm, the holes bevelled at the bottom. Press Pull, then Shell, off and on again: the bevels
    stay on the rims of the holes at the bottom. FreeCAD kept the names Edge25 to Edge27, by
    then other edges (a rim inside, two straight edges), and the bevel stayed on those."""
    from fission180 import timeline_ops as ops

    call("new_design", {"name": "Tray"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 80, 50]}]})
    call("extrude", {"profile": "Sketch1", "distance": 20})
    walls = {"along": [0, 0, 1], "type": "plane", "count": 4}
    call("draft", {"plane": "XY", "faces": walls, "angle": 2})
    call("shell", {"faces": TOP, "thickness": 2})
    call("create_sketch", {"plane": "XY", "geometry": [{"circle": [15, 15, 2]}]})
    call("extrude", {"profile": "Sketch2", "distance": 2, "operation": "cut"})
    row = {"direction": "X", "quantity": 3, "distance": 20, "distribution": "spacing"}
    call("rectangular_pattern", row | {"features": ["Extrude2"]})
    low = {"axis": "z", "value": "min"}
    call("press_pull", {"faces": {"normal": [0, 0, -1], "at": low, "count": 1}, "distance": 1})
    rims = {"type": "circle", "radius": 2, "at": low, "count": 3}
    text, error = call("chamfer", {"edges": rims, "distance": 0.3})
    doc = App.ActiveDocument
    plain = _summary(doc)
    _print(not error, "a tray with three bevelled holes: %s" % text[:100])

    def bevelled():
        base, subs = doc.getObject("Chamfer1").Base
        out = []
        for sub in subs:
            edge = base.Shape.getElement(sub.lstrip("?"))
            centre = getattr(edge.Curve, "Center", None)
            out.append(tuple(round(v, 6) for v in centre) if centre else "a straight edge")
        return sorted(out, key=str)

    for name, z in (("PressPull1", 0), ("Shell1", -1)):
        ops.suppress(doc, [name])
        off = [n for n, s in _summary(doc).items() if s[1]]
        want = [(15, 15, z), (35, 15, z), (55, 15, z)]
        _print(
            off == [name] and bevelled() == want,
            "%s off: the bevels at the bottom rims: %s (off: %s)" % (name, bevelled(), off),
        )
        ops.unsuppress(doc, [name])
        _print(_summary(doc) == plain, "%s on: the tray as before: %s" % (name, bevelled()))


def case_a_keyway_moved_before_the_hub():
    """A gear with a hub and a coil on it, two pins on its side, a keyway through it, the pins' rims
    bevelled. The keyway dragged before the hub: the pins' sketch stood on the keyway's side for a
    moment (a coil keeps no names of faces), so the bevel did not find the rims and the move was refused.
    The part is the one that is built in that order, and one Undo puts the keyway back."""
    from Fission180Tests.golden.builder import Builder
    from Fission180Tests.headless import hard_parts as h
    from fission180.ai import ops  # noqa: F401  (every step kind registered)

    side, top = h.face(h.UP, z=8), h.face(h.UP, z=22)
    gear = {"op": "sf_gear", "id": "g1", "plane": "XY", "type": "spur", "module": 2, "teeth": 12}
    coil = {
        "op": "sf_coil",
        "id": "co",
        "plane": {"face": top},
        "diameter": 8,
        "type": "rev_height",
    }
    hub = [h.disc("hub", 0, 0, 5), h.disc("bore", 0, 0, 2.5)]
    pins = [h.disc("right", 7.5, 0, 1), h.disc("left", -7.5, 0, 1)]
    first = [gear | {"pressure_angle": 20, "fillet": 0.5, "thickness": 8, "hole": 5}]
    keyway = [
        h.sketch("s3", "XY", [h.rect("key", 2, -0.5, 3.5, 0.5)], 0, h.face(h.DOWN, z=0)),
        h.extrude("e3", "s3", 60, "cut"),
    ]
    between = [
        h.sketch("s1", "XY", hub, 8, side),
        h.extrude("e1", "s1", 14),
        h.fillet("f1", h.circle(5, z=8), 0.5),
        coil | {"revolutions": 1, "height": 3, "section_size": 1, "operation": "join"},
        h.sketch("s2", "XY", pins, 8, side),
        h.extrude("e2", "s2", 3),
    ]
    last = [h.chamfer("c1", h.circle(1, 2, z=11), 0.2)]

    def built(name, steps):
        builder = Builder(App.newDocument(name))
        for step in steps:
            builder.run(dict(step))
        builder.doc.recompute()
        return builder

    def size(builder):
        shape = builder.objects["c1"].Shape
        return round(shape.Volume, 4), round(shape.Area, 4)

    fresh = built("Fresh", first + keyway + between + last)
    moved = built("Moved", first + between + keyway + last)
    before, said = size(moved), ""
    try:
        moved.run({"op": "move", "target": "s3", "before": "s1"})
        moved.run({"op": "move", "target": "e3", "after": "s3"})
    except Exception as exc:
        said = str(exc)
    _print(
        not said and size(moved) == size(fresh),
        "a keyway moved before the hub: %s, built so %s %s" % (size(moved), size(fresh), said),
    )
    moved.doc.undo()
    moved.doc.recompute()
    _print(size(moved) == before, "...and back with one Undo: %s, was %s" % (size(moved), before))


def case_a_hole_before_a_shell_deleted():
    """A drafted box shelled open at the top; a hole cut before the Shell, deleted again. The
    watch that switches a broken shell to Fission 180's own (shell_rescue, on in the window)
    came in the middle of the delete, with the Shell on a side face for a moment: a new Shell,
    open at the side."""
    from fission180 import shell_rescue, timeline_ops as ops

    shell_rescue.install()
    call("new_design", {"name": "Open"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 80, 50]}]})
    call("extrude", {"profile": "Sketch1", "distance": 20})
    walls = {"along": [0, 0, 1], "type": "plane", "count": 4}
    call("draft", {"plane": "XY", "faces": walls, "angle": 2})
    text, error = call("shell", {"faces": TOP, "thickness": 2})
    doc = App.ActiveDocument
    plain = _summary(doc)
    _print(not error, "a drafted box, open at the top: %s" % text[:100])
    _roll_after(doc, "Draft1")
    hole = {"kind": "cylinder", "plane": "XY", "x": 40, "y": 40, "diameter": 6, "height": 60}
    call("primitive", hole | {"operation": "cut"})
    call("roll_timeline", {"to": "end"})
    ops.delete(doc, ["Primitive1"])
    _print(
        _summary(doc) == plain,
        "a hole cut before the Shell, deleted: as before it: %s" % _summary(doc),
    )
