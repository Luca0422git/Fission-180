# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timeline parity round of 2026-12-22 (docs/fission180/dev/hunt-reports/timeline-parity.md),
in real FreeCAD without a window; run by Fission180Tests/unit/test_timeline_parity_freecad.py.
Prints "tl-parity BAD <what>" for every failed check and "tl-parity done <n>" at the end.

    freecadcmd -c "from Fission180Tests.headless import timeline_parity_check as c; c.main()"
"""

import traceback

import FreeCAD as App

_count = [0]
BLOCK = 4000.0  # 20 x 20 x 10


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\ntl-parity %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _build(steps):
    from Fission180Tests.golden.builder import Builder

    builder = Builder(App.newDocument("Parity"))
    builder.doc.UndoMode = 1
    for step in steps:
        builder.run(step)
    return builder


def _row_of_blocks(quantity=4):
    """A block and a Rectangular Pattern of its body, 30 mm apart."""
    return _build(
        [
            {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 20, 20]}]},
            {"op": "extrude", "id": "e1", "profile": "s1", "distance": 10, "operation": "new_body"},
            {"op": "rectangular_pattern", "id": "p1", "body": True, "direction": "X",
             "quantity": quantity, "distance": 30, "distribution": "spacing"},
        ]
    )  # fmt: skip


def _bodies(doc):
    return [b for b in doc.Objects if b.TypeId == "PartDesign::Body"]


def _volumes(doc):
    return sorted(round(b.Shape.Volume, 3) for b in _bodies(doc) if not b.Shape.isNull())


# -- G-27 -----------------------------------------------------------------------------------------
def case_delete_on_a_copy_takes_the_pattern():
    """Delete on the third block (Del in the view; Delete in the browser): the pattern and all
    three copies go in one undo step, the first block stays; Undo brings the row back."""
    from fission180 import delete, pattern, timeline_ops

    def by_key(doc, body):
        delete.run(doc, delete.plan([(body, "")]), "Delete")

    def in_browser(doc, body):
        timeline_ops.delete_bodies(doc, [body.Name])

    for name, act in (("Del", by_key), ("the browser's Delete", in_browser)):
        builder = _row_of_blocks()
        doc, step = builder.doc, builder.objects["p1"]
        row, step_name = _volumes(doc), step.Name
        _print(row == [BLOCK] * 4, "four blocks", row)
        undo = doc.UndoCount
        act(doc, pattern.copy_bodies(step)[1])
        _print(_volumes(doc) == [BLOCK], "%s on a copy: only the first block" % name, _volumes(doc))
        _print(doc.getObject(step_name) is None, "... the pattern step is gone")
        _print(doc.UndoCount == undo + 1, "... one undo step", (undo, doc.UndoCount))
        doc.undo()
        timeline_ops.recompute(doc)
        _print(_volumes(doc) == row, "... Undo: the row is back", _volumes(doc))
        doc.redo()
        timeline_ops.recompute(doc)
        _print(_volumes(doc) == [BLOCK], "... Redo", _volumes(doc))
        App.closeDocument(doc.Name)


def case_delete_on_the_patterned_body_keeps_the_copies():
    builder = _row_of_blocks()
    from fission180 import timeline_ops

    doc = builder.doc
    timeline_ops.delete_bodies(doc, [builder.body.Name])
    _print(_volumes(doc) == [BLOCK] * 3, "the original deleted: its copies stay", _volumes(doc))


def case_remove_takes_one_copy():
    from fission180 import pattern, remove

    builder = _row_of_blocks()
    doc = builder.doc
    remove.make([pattern.copy_bodies(builder.objects["p1"])[1]])
    doc.recompute()
    shown = [b for b in _bodies(doc) if not remove.removed(b)]
    _print(len(shown) == 3, "Remove takes one copy", len(shown))


# -- G-28 -----------------------------------------------------------------------------------------
def case_undo_of_a_marker_roll():
    """The marker dragged from the end to before a step outside the bodies (a pattern of bodies):
    Undo puts it back at the end, Redo before the pattern again."""
    from fission180 import timeline_core as core
    from fission180 import timeline_ops as ops

    doc = _row_of_blocks().doc

    def place():
        timeline = ops.timeline(doc)
        return core.active_count(timeline), timeline.at_end, timeline.before

    end = place()
    timeline = ops.timeline(doc)
    slot = timeline.names().index(doc.getObject("p1").Name)
    tips, before = core.marker_for_slot(timeline, slot)
    ops.roll(doc, tips, before=before)
    rolled = place()
    _print(rolled[1] is False and rolled[2] == "p1", "rolled before the pattern", rolled)
    doc.undo()
    ops.recompute(doc)
    _print(place() == end, "Undo: the marker is at the end again", (place(), end))
    doc.redo()
    ops.recompute(doc)
    _print(place() == rolled, "Redo: before the pattern again", (place(), rolled))


# -- G-47 -----------------------------------------------------------------------------------------
def case_a_construction_plane_has_a_point():
    """An endless plane's "middle" is 5e99 mm away: an Extrude to a tilted construction plane was
    cut by a slab that big and never came back."""
    import Part

    from fission180 import extrude_prism

    normal = App.Vector(0.17364817766693044, 0, 0.984807753012208)
    face = Part.Plane(App.Vector(0, 10, 5), normal).toShape()
    point, _normal = extrude_prism._plane_of(face)
    off = abs((point - App.Vector(0, 10, 5)).dot(normal))
    _print(point.Length < 1e6 and off < 1e-6, "a point of the plane, not far away", point)


def case_adjust_survives_edits():
    """A hole To a slope, patterned with Adjust: another quantity, Undo, saved and opened again; the
    wedge's top is z = 10 + x / 6, a hole of radius 3 at x takes 9 pi z(x) - 3 (see the golden
    model pattern_adjust_hole_to_slope)."""
    import math

    from fission180 import timeline_ops

    slope = {"face": {"type": "plane", "at": {"axis": "z", "value": "max"}, "count": 1}}
    builder = _build(
        [
            {"op": "sketch", "id": "s1", "plane": "XZ",
             "geometry": [{"polyline": [[0, 0], [60, 0], [60, 20], [0, 10]]}]},
            {"op": "extrude", "id": "e1", "profile": "s1", "distance": 20,
             "direction": "symmetric"},
            {"op": "hole_at", "id": "h1", "face": {"normal": [0, 0, -1], "count": 1},
             "at": [10, 0, 0], "diameter": 6, "drill_point": "flat", "extent": "to", "to": slope},
            {"op": "rectangular_pattern", "id": "p1", "features": ["h1"], "direction": "X",
             "quantity": 3, "distance": 40, "compute": "adjust"},
        ]
    )  # fmt: skip

    def want(*places):
        return 18000 - sum(9 * math.pi * (10 + x / 6.0) - 3 for x in places)

    def check(what, *places):
        volume = builder.body.Shape.Volume
        _print(abs(volume - want(*places)) < 1e-2, what, (volume, want(*places)))

    check("three holes, each up to the slope", 10, 30, 50)
    doc = builder.doc
    doc.openTransaction("Edit")
    builder.run({"op": "pattern_edit", "target": "p1", "set": {"quantity": 2}})
    doc.commitTransaction()
    check("two", 10, 50)
    doc.undo()
    timeline_ops.recompute(doc)
    check("Undo: three", 10, 30, 50)
    builder.run({"op": "reopen"})
    for obj in builder.doc.Objects:
        obj.touch()
    timeline_ops.recompute(builder.doc)
    check("saved, opened and built again", 10, 30, 50)


CASES = [
    case_a_construction_plane_has_a_point,
    case_adjust_survives_edits,
    case_delete_on_a_copy_takes_the_pattern,
    case_delete_on_the_patterned_body_keeps_the_copies,
    case_remove_takes_one_copy,
    case_undo_of_a_marker_roll,
]


def main():
    for case in CASES:
        try:
            case()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\ntl-parity done %d" % _count[0], flush=True)
