# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawings bug hunt, round 3 (2026-12-21), in real FreeCAD without a window; run by
Fission180Tests/unit/test_drawing_hunt3_freecad.py. Prints "drawing hunt3 check BAD <what>"
for every failed check and "drawing hunt3 check done <n>" at the end.

What is on a drawing keeps to its own edge of the part when the design changes. The plate
(drawing_fixtures.plate, 80 x 50 x 10, holes 10 mm across at (20, 15) and (60, 35), a corner of
R8) in a Top view at 1:1 has a diameter on each hole, its length and its height, a centre mark
on the hole at (60, 35) and one on the corner's arc, an ordinate and a leader on that hole.
Then the design is changed in one way per case; before the fixes:

1 boss: a 6 mm boss added gave the hole's dimension 6 (it took the boss's edge number)
2 notch: a notch in the bottom edge made the length 80 into 10 and the height 50 into 0
3 deleted: the hole deleted: its dimension stayed broken ("2d reference is a Line" at every
  update), its centre mark went onto the other hole; Undo brings all of it back
4 bigger: the hole made 14 mm and the plate 100 long: the centre mark went to the other hole
5 trimmed, moved, counterbored: still right
6 body gone: nothing left behind that reports errors
"""

import math

import FreeCAD as App

from Fission180Tests.gui import drawing_fixtures as fx
from fission180 import delete, drawing, drawing_annot, drawing_track

V = App.Vector
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    line = "drawing hunt3 check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail)
    print(line.encode("ascii", "backslashreplace").decode(), flush=True)


def round_edge(view, center=None, radius=None):
    for name, info in drawing_annot.elements(view):
        if info["kind"] not in ("circle", "arc"):
            continue
        c = info["center"]
        if center and math.hypot(c[0] - center[0], c[1] - center[1]) > 1e-3:
            continue
        if radius and abs(info["radius"] - radius) > 1e-3:
            continue
        return name
    return None


def line_edge(view, a, b):
    from fission180 import drawing_track_core as core

    names = core.find(drawing_annot.elements(view), {"kind": "line", "p1": a, "p2": b})
    return names[0] if names else None


class Plate:
    """The plate on its drawing, with everything the cases look at."""

    def __init__(self, name):
        self.doc = App.newDocument(name)
        self.body = fx.plate(self.doc)
        self.page = drawing.create_drawing(self.doc, [self.body], label=name)
        view = drawing.add_base_view(
            self.page, [self.body], 150.0, 170.0, orientation="Top", scale=1.0
        )
        self.view = view
        self.doc.recompute()
        hole = round_edge(view, (20, 10))
        self.dims = {
            "hole": drawing.add_dimension(view, [hole], "Diameter", (200, 200)),
            "other": drawing.add_dimension(view, [round_edge(view, (-20, -10))], "Diameter", (90, 150)),
            "length": drawing.add_dimension(
                view, [line_edge(view, (-40, -25), (40, -25))], "DistanceX", (150, 120)
            ),
            "height": drawing.add_dimension(
                view, [line_edge(view, (-40, -25), (-40, 25))], "DistanceY", (95, 170)
            ),
        }
        drawing.add_center_mark(view, hole)
        drawing.add_center_mark(view, round_edge(view, radius=8))
        corner = drawing_annot.vertex_at(view, (-40, -25))
        corner = corner if isinstance(corner, str) else corner[0]
        self.ordinate = drawing_annot.add_ordinate(
            view,
            drawing_annot.make_anchor(view, corner, (-40, -25)),
            drawing_annot.make_anchor(view, hole, (25, 10)),
            "x",
            (170, 215),
        )
        self.leader = drawing_annot.add_annotation(
            self.page,
            {
                "kind": "leader",
                "anchor": drawing_annot.make_anchor(view, hole, (20, 15)),
                "off": [60.0, 40.0],
                "lines": ["REAM"],
            },
            view,
        )
        self.settle()

    def settle(self):
        self.doc.recompute()
        drawing.refresh(self.page)
        self.doc.recompute()

    def add(self, kind, name, pos, **sizes):
        step = self.body.newObject(kind, name)
        for key, value in sizes.items():
            setattr(step, key, value)
        step.Placement.Base = V(*pos)
        self.body.Tip = step
        self.settle()
        return step

    def says(self):
        return {k: drawing.dimension_text(d) for k, d in self.dims.items()}

    def shown(self, key):
        return bool(self.dims[key].Visibility)

    def marks(self):
        return sorted(
            (round(m["c"][0], 3), round(m["c"][1], 3), round(m["r"], 3))
            for m in drawing.center_marks(self.view)
        )

    def arrow(self):
        return drawing_annot.annotation_data(self.leader)["anchor"]["sig"][:2]

    def healthy(self):
        """No drawing object that could not be worked out."""
        return [o.Name for o in self.page.Views if "Invalid" in o.State]

    def close(self):
        drawing.wait_for_detail_cuts()
        App.closeDocument(self.doc.Name)


HOLE, OTHER = "\u230010", "\u230010"


def _case(name):
    def wrap(fn):
        def run():
            plate = Plate("Hunt3" + name)
            try:
                fn(plate)
            finally:
                plate.close()

        run.case = name
        CASES.append(run)
        return run

    return wrap


CASES = []


@_case("Start")
def start(p):
    _print(
        p.says() == {"hole": HOLE, "other": OTHER, "length": "80", "height": "50"},
        "the dimensions before any change", p.says(),
    )
    _print(p.marks() == [(20, 10, 5), (32, 17, 8)], "a centre mark on an arc stays on it", p.marks())


@_case("Boss")
def boss(p):
    p.add("PartDesign::AdditiveCylinder", "Boss", (40, 25, 10), Radius=3, Height=6)
    _print(
        p.says() == {"hole": HOLE, "other": OTHER, "length": "80", "height": "50"},
        "a boss added changes no dimension", p.says(),
    )
    _print(p.marks() == [(20, 10, 5), (32, 17, 8)], "nor a centre mark", p.marks())
    _print(drawing_annot.ordinate_value(p.ordinate) == 60.0, "nor an ordinate",
           drawing_annot.ordinate_value(p.ordinate))


@_case("Notch")
def notch(p):
    p.add("PartDesign::SubtractiveBox", "Notch", (35, 0, 0), Length=10, Width=10, Height=10)
    _print(
        p.says() == {"hole": HOLE, "other": OTHER, "length": "80", "height": "50"},
        "a notch in the bottom edge leaves the length 80 and the height 50", p.says(),
    )
    p.doc.Box.Length = 90
    p.settle()
    _print(p.says()["length"] == "90", "and the length still follows the plate", p.says())
    delete.delete_steps(p.doc, [p.doc.Notch])
    p.settle()
    refs = [s for _v, s in p.dims["length"].References2D]
    _print(
        p.says()["length"] == "90" and len(refs) == 1,
        "the notch deleted: the length is on its edge again", (p.says(), refs),
    )


@_case("Deleted")
def deleted(p):
    p.doc.UndoMode = 1
    p.doc.openTransaction("Delete hole")
    delete.delete_steps(p.doc, [p.doc.Hole2])
    p.doc.recompute()
    p.doc.commitTransaction()
    p.settle()
    says = p.says()
    _print(not p.shown("hole") and says["hole"] == "", "the deleted hole's dimension is hidden",
           (p.shown("hole"), says))
    _print((says["other"], says["length"], says["height"]) == (OTHER, "80", "50"),
           "the others are right", says)
    _print(p.healthy() == [], "no drawing object is broken", p.healthy())
    _print(p.marks() == [(32, 17, 8)], "its centre mark went with it, onto no other hole", p.marks())
    _print(not p.ordinate.Visibility, "its ordinate is hidden", drawing_annot.ordinate_value(p.ordinate))
    _print([round(v) for v in p.arrow()] == [20, 10], "a leader stays where it was", p.arrow())
    text = _dxf(p.page)
    _print(text.count("%%c10") + text.count(HOLE) <= 1, "the DXF has one 10 mm hole", text.count(HOLE))
    p.doc.undo()
    p.settle()
    _print(p.says()["hole"] == HOLE and p.shown("hole"), "Undo brings the dimension back",
           (p.says(), p.shown("hole")))
    _print(p.marks() == [(20, 10, 5), (32, 17, 8)], "and the centre mark", p.marks())
    _print(bool(p.ordinate.Visibility) and drawing_annot.ordinate_value(p.ordinate) == 60.0,
           "and the ordinate", (p.ordinate.Visibility, drawing_annot.ordinate_value(p.ordinate)))


@_case("Bigger")
def bigger(p):
    p.doc.Hole2.Radius = 7
    p.doc.Box.Length = 100
    p.settle()
    _print(
        p.says() == {"hole": "\u230014", "other": OTHER, "length": "100", "height": "50"},
        "a bigger hole in a longer plate", p.says(),
    )
    _print((10.0, 10.0, 7.0) in p.marks() and len(p.marks()) == 2, "its centre mark is on it", p.marks())


@_case("Moved")
def moved(p):
    p.doc.Hole2.Placement.Base = V(22, 38, 0)  # (now nearer to where the other hole is)
    p.settle()
    _print((-18.0, 13.0, 5.0) in p.marks(), "a moved hole takes its centre mark along", p.marks())
    _print(drawing_annot.ordinate_value(p.ordinate) == 22.0, "and its ordinate",
           drawing_annot.ordinate_value(p.ordinate))


@_case("Counterbored")
def counterbored(p):
    p.add("PartDesign::SubtractiveCylinder", "Bore", (60, 35, 6), Radius=9, Height=4)
    _print(p.says()["hole"] == HOLE, "a counterbored hole keeps its own diameter", p.says())


@_case("Trimmed")
def trimmed(p):
    old = p.body.Tip
    step = p.body.newObject("PartDesign::Fillet", "Round")
    name = next(
        "Edge%d" % (i + 1)
        for i, e in enumerate(old.Shape.Edges)
        if all(abs(v.Point.x) < 1e-6 and abs(v.Point.y) < 1e-6 for v in e.Vertexes)
    )
    step.Base = (old, [name])
    step.Radius = 4
    p.body.Tip = step
    p.settle()
    says = p.says()
    _print((says["hole"], says["other"]) == (HOLE, OTHER), "a rounded corner: the holes stay", says)
    _print((says["length"], says["height"]) == ("76", "46"), "the edges it shortened are measured", says)


@_case("BodyGone")
def body_gone(p):
    delete.delete_bodies(p.doc, [p.body])
    p.settle()
    p.settle()
    _print(p.healthy() == [], "the part deleted: nothing on the sheet is broken", p.healthy())


def _refused(fn, *words):
    """The reason a wrong pick is refused with ("" when it was taken)."""
    try:
        fn()
    except drawing.DrawingError as exc:
        return all(w in str(exc) for w in words)
    return False


@_case("Lines")
def lines(p):
    """A centreline, a centre mark pattern and an edge extension: gone with their edges, back
    with Undo, and never on others."""
    from fission180 import drawing_tools

    v = p.view
    p.add("PartDesign::SubtractiveBox", "Notch", (35, 0, 0), Length=10, Width=10, Height=10)
    sides = [line_edge(v, (x, -25), (x, -15)) for x in (-5, 5)]
    drawing.add_centerline(v, *sides)
    drawing_tools.add_mark_pattern(v, [round_edge(v, (20, 10)), round_edge(v, (-20, -10))])
    drawing.add_edge_extension(v, line_edge(v, (-40, 25), (32, 25)), line_edge(v, (40, 17), (40, -25)))
    p.settle()

    def state():
        return (
            len(drawing.centerlines_of(v)),
            len(drawing_tools.mark_patterns(v)),
            [[round(c, 3) for c in i["point"]] for i in drawing.extensions_of(v)],
            len(v.CenterLines),
        )

    whole = (1, 1, [[40.0, 25.0]], 1)
    _print(state() == whole, "a centreline, a pattern and an extension", state())
    _print(
        _refused(lambda: drawing.add_centerline(v, sides[0], sides[0]), "two different"),
        "a centreline of one edge twice is refused",
    )
    bottom = [line_edge(v, (-40, -25), (-5, -25)), line_edge(v, (5, -25), (40, -25))]
    _print(
        _refused(lambda: drawing.add_centerline(v, *bottom), "same line"),
        "a centreline of two edges on one line is refused",
    )
    p.doc.UndoMode = 1
    p.doc.openTransaction("Delete")
    delete.delete_steps(p.doc, [p.doc.Hole2, p.doc.Notch])
    p.doc.recompute()
    p.doc.commitTransaction()
    p.settle()
    _print(state() == (0, 0, [[40.0, 25.0]], 0), "their edges deleted: gone, the extension stays", state())
    p.doc.undo()
    p.settle()
    p.settle()
    _print(state() == whole, "Undo brings them back", state())
    p.doc.Fillet.Radius = 6
    p.doc.Box.Length = 90
    p.settle()
    _print(state()[2] == [[45.0, 25.0]], "the extension's corner follows the plate", state())


@_case("Broken")
def broken(p):
    """Break View on a view that has its dimensions: they go on on the broken view (they
    vanished with the hidden original), and stay when the break is deleted or undone."""
    v = p.view
    x, y = drawing.view_position(v)
    p.dims["angle"] = drawing.add_dimension(
        v,
        [line_edge(v, (-40, -25), (40, -25)), line_edge(v, (-40, -25), (-40, 25))],
        "Angle",
        (125, 160),
    )
    p.dims["apart"] = drawing.add_dimension(
        v,
        [line_edge(v, (-40, -25), (40, -25)), line_edge(v, (-40, 25), (32, 25))],
        "DistanceY",
        (60, 170),
    )
    balloon = drawing.add_balloon_at(v, (x + 40, y - 10), (x + 60, y - 20), "7")
    p.settle()
    before = p.says()
    p.doc.UndoMode = 1
    p.doc.openTransaction("Break View")
    view = drawing.add_break(v, (-12, 0), (8, 0))
    p.doc.recompute()
    p.doc.commitTransaction()
    p.settle()
    on = {k: d.References2D[0][0].Name for k, d in p.dims.items() if d.References2D}
    _print(set(on.values()) == {view.Name} and len(on) == 6,
           "every dimension is on the broken view", on)
    _print(p.says() == before, "and says the same", (before, p.says()))
    marks = [[round(c, 3) for c in m["c"]] for m in drawing.center_marks(view)]
    _print(marks == [[15.0, 10.0], [27.0, 17.0]], "the centre marks are on it too", marks)
    arrow = drawing_annot.page_point(v, drawing_annot.annotation_data(p.leader)["anchor"])
    _print(abs(arrow[0] - (x + 15)) < 1e-3, "a leader points at the hole where it is now", arrow)
    _print(drawing_annot.ordinate_value(p.ordinate) == 60.0 and "60" in p.ordinate.Symbol,
           "an ordinate still says 60", drawing_annot.ordinate_value(p.ordinate))
    _print(balloon.SourceView.Name == view.Name and abs(balloon.OriginX.Value - 35) < 1e-3,
           "a balloon's arrow is on it", (balloon.SourceView.Name, balloon.OriginX))
    _print(_refused(lambda: drawing.add_break(v, (-5, 0), (5, 0)), "already broken"),
           "a second break of the same view is refused")
    p.doc.Box.Length = 100
    p.settle()
    _print(p.says()["length"] == "100" and p.says()["hole"] == HOLE, "they follow the design", p.says())
    p.doc.Box.Length = 80
    p.settle()
    p.doc.undo()
    p.settle()
    on = {d.References2D[0][0].Name for d in p.dims.values() if d.References2D}
    _print(on == {v.Name} and p.says() == before and balloon.SourceView.Name == v.Name,
           "Undo of the break: they are on the view again", (on, p.says()))
    view = drawing.add_break(v, (10, 0), (30, 0))
    p.settle()
    _print(_centre_lines(view) == [], "no centre line on it yet", _centre_lines(view))
    _print(not p.shown("hole") and p.says()["length"] == "80",
           "a hole in the part taken out: its dimension is hidden", (p.shown("hole"), p.says()))
    drawing.set_scale(view, 2.0)
    p.settle()
    drawing.set_scale(view, 1.0)
    p.settle()
    drawing.delete_objects(p.doc, [view])
    p.settle()
    _print(p.says() == before and p.shown("hole") and p.healthy() == [],
           "the break deleted: all of them are back", (p.says(), p.healthy()))
    drawing.add_centerline(v, line_edge(v, (-40, -25), (40, -25)), line_edge(v, (-40, 25), (32, 25)))
    drawing.set_auto_marks(v, {"holes": True})
    p.settle()
    view = drawing.add_break(v, (-12, 0), (8, 0))
    p.settle()
    _print(_centre_lines(view) == [[-33.0, 0.0, 33.0, 0.0]] or len(_centre_lines(view)) == 1,
           "a centreline runs on through the break", _centre_lines(view))
    marks = sorted([round(c, 3) for c in m["c"]] for m in drawing.center_marks(view))
    _print([-15.0, -10.0] in marks and marks.count([15.0, 10.0]) == 1,
           "the automatic centre marks are on it, once", marks)
    drawing.delete_objects(p.doc, [view])
    p.settle()
    for ends in (((-100, 0), (100, 0)), ((60, 0), (90, 0)), ((-60, 0), (0, 0))):
        _print(_refused(lambda: drawing.add_break(v, *ends), "on the part"),
               "a break from %g to %g is refused" % (ends[0][0], ends[1][0]))
    _print(drawing_tracked_places(p) == (50.0, 30.0), "where they were", drawing_tracked_places(p))


@_case("Turned")
def turned(p):
    """A view turned with Rotate: what is put on it lands on its edges, on the sheet and in the
    DXF (TechDraw gives a turned view's edges turned, and takes marks unturned)."""
    from fission180 import drawing_tools, drawing_ui

    v = p.view
    x, y = drawing.view_position(v)
    drawing_tools.rotate_to(p.doc, drawing_tools.rotations_of([v]), 90)
    p.settle()
    # hole 1, at (-20, -10) of the view, is at (10, -20) on the turned one
    spot = (x + 10.0, y - 20.0 + 5.0)
    view, name, _local = drawing_ui.pick_at(p.page, spot, 1.0, want_vertex=False, curve="circle")
    _print(bool(name) and name == p.dims["other"].References2D[0][1][0].strip("()',"),
           "a click on a hole of a turned view takes that hole",
           (name, p.dims["other"].References2D))
    name = round_edge(v, (-20, -10))
    _print(name is not None, "its edges are told in the view's own directions", name)
    if name is None:
        return
    drawing.add_center_mark(v, name)
    p.settle()
    lines = [
        tuple(round(float(c[g][0]), 2) for g in (10, 20, 11, 21))
        for k, c in _entities(p.page)
        if k == "LINE" and c[8][0] == "CENTER"
    ]
    want = {(x + 10 - 8, y - 20, x + 10 + 8, y - 20), (x + 10, y - 28, x + 10, y - 12)}
    have = {t if t[:2] <= t[2:] else t[2:] + t[:2] for t in lines}
    _print(want <= have, "a centre mark lands on it, in the DXF too", sorted(have))
    mark = [
        e.BoundBox.Center for e in v.getVisibleEdges(True)
        if abs(e.Length - 16) < 1e-3 and math.hypot(e.BoundBox.Center.x - 10, e.BoundBox.Center.y + 20) < 1e-3
    ]
    _print(len(mark) == 2, "and on the sheet", len(mark))
    p.add("PartDesign::AdditiveCylinder", "Boss", (40, 25, 10), Radius=3, Height=6)
    _print(p.says() == {"hole": HOLE, "other": OTHER, "length": "80", "height": "50"},
           "a boss changes no dimension of a turned view", p.says())
    p.doc.Hole2.Placement.Base = V(50, 35, 0)
    p.settle()
    _print(drawing_annot.ordinate_value(p.ordinate) == 50.0,
           "an ordinate follows its hole on it", drawing_annot.ordinate_value(p.ordinate))
    drawing_tools.rotate_to(p.doc, drawing_tools.rotations_of([v]), -60)  # (to 30 degrees)
    p.settle()
    _print(p.says()["length"] == "80" and p.says()["height"] == "50" and not p.ordinate.Visibility,
           "at 30 degrees the lengths are right, the ordinate is hidden",
           (p.says(), p.ordinate.Visibility))
    drawing_tools.rotate_to(p.doc, drawing_tools.rotations_of([v]), -30)
    p.settle()
    _print(p.dims["length"].Type == "DistanceX" and bool(p.ordinate.Visibility)
           and drawing_annot.ordinate_value(p.ordinate) == 50.0
           and drawing._value(p.dims["length"].Y) == -50.0,
           "turned back: all as before", (p.dims["length"].Type, p.dims["length"].Y))
    drawing_tools.rotate_to(p.doc, drawing_tools.rotations_of([v]), 90)
    p.settle()
    broken = drawing.add_break(v, (-5, 0), (5, 0))
    p.settle()
    _print(drawing._value(broken.Rotation) == 90.0 and p.says()["length"] == "80",
           "broken, it stays turned", (broken.Rotation, p.says()))


def _centre_lines(view):
    """The level cosmetic lines longer than a centre mark's (view coordinates)."""
    found = []
    for name, info in drawing_annot.elements(view):
        try:
            if view.getCosmeticEdgeBySelection(name) is None:
                continue
        except Exception:
            continue
        if info["kind"] == "line" and abs(info["p1"][0] - info["p2"][0]) > 30:
            found.append([round(c, 3) for c in (*info["p1"], *info["p2"])])
    return found


def drawing_tracked_places(p):
    dim = p.dims["hole"]
    return (round(drawing._value(dim.X), 3), round(drawing._value(dim.Y), 3))


@_case("Sheets")
def sheets(p):
    """A DXF per sheet: every sheet gets a file of its own that the disk takes, whatever the
    sheets are called."""
    import os
    import tempfile

    from fission180 import drawing_sheets

    long = "Exploded view of the whole gearbox with every screw " * 6
    names = ["Side A/B", "Side A-B", "side a:b", long + "1", long + "2", "CON", "..."]
    for name in names:
        drawing_sheets.rename_sheet(drawing_sheets.add_sheet(p.page), name)
    folder = tempfile.mkdtemp(prefix="fission180_hunt3_")
    try:
        paths = drawing_sheets.export_dxf(p.page, os.path.join(folder, "Plate.dxf"))
    except OSError as exc:
        paths = [str(exc)[:80]]
    files = os.listdir(folder)
    _print(
        len(paths) == len(names) + 1
        and len({f.lower() for f in files}) == len(names) + 1
        and max(len(f) for f in files) < 150,
        "one DXF file per sheet", (len(paths), sorted(f[:60] for f in files)),
    )


@_case("HoleNote")
def hole_note(p):
    """A hole note of a deleted hole is hidden like a dimension, and back with Undo."""
    from fission180 import drawing_holenote

    anchor = drawing_annot.make_anchor(p.view, round_edge(p.view, (20, 10)), (25, 10))
    note = drawing_holenote.add_note(p.page, p.view, anchor, (220, 220))
    p.settle()
    p.doc.UndoMode = 1
    p.doc.openTransaction("Delete")
    delete.delete_steps(p.doc, [p.doc.Hole2])
    p.doc.recompute()
    p.doc.commitTransaction()
    p.settle()
    _print(not note.Visibility, "the note of a deleted hole is hidden", drawing_annot.describe(note))
    p.doc.undo()
    p.settle()
    _print(bool(note.Visibility) and drawing_annot.describe(note) == "\u230010.00 THRU",
           "and back with Undo", (note.Visibility, drawing_annot.describe(note)))


def _entities(page):
    from fission180 import drawing_core

    return drawing_core.read_dxf_entities(_dxf(page))


@_case("Scale")
def scale(p):
    """A new scale after dimensioning: what is on the view goes with it."""
    v = p.view
    drawing.set_auto_marks(v, {"holes": True})
    p.dims["angle"] = drawing.add_dimension(
        v,
        [line_edge(v, (-40, -25), (40, -25)), line_edge(v, (-40, -25), (-40, 25))],
        "Angle",
        (125, 160),
    )
    p.settle()
    drawing.set_scale(v, 2.0)
    p.settle()
    x, y = drawing.view_position(v)
    spots = {k: (drawing._value(d.X), drawing._value(d.Y)) for k, d in p.dims.items()}
    _print(spots["length"][1] == -75.0, "the length stays 25 mm under the part", spots)
    _print(spots["height"][0] == -95.0, "the height stays 15 mm beside it", spots)
    _print(p.says()["length"] == "80", "and says the same", p.says())
    off = drawing_annot.annotation_data(p.leader)["off"]
    _print(off == [100.0, 65.0], "a leader's text stays as far away too", off)
    marks = [
        [round(float(c[g][0]), 3) for g in (10, 20, 11, 21)]
        for k, c in _entities(p.page)
        if k == "LINE" and c[8][0] == "CENTER"
    ]
    across = sorted(set(tuple(m) for m in marks if m[1] == m[3] == y + 20))
    _print(across == [(x + 27, y + 20, x + 53, y + 20)],
           "a centre mark reaches 3 mm past its circle, once", across)
    arcs = [c for k, c in _entities(p.page) if k == "ARC" and c[8][0] == "DIMENSIONS"]
    _print(len(arcs) == 1 and (float(arcs[0][50][0]), float(arcs[0][51][0])) == (0.0, 90.0),
           "the DXF has the angle's arc, not only its number", arcs)


@_case("Refused")
def refused(p):
    """What the dialogs prevent, asked for directly (the AI, a macro): a reason, no broken
    object on the sheet."""
    before = len(p.page.Views)
    v = p.view
    edge = line_edge(v, (-40, -25), (40, -25))
    for what, fn, words in (
        ("an edge that is not there",
         lambda: drawing.add_dimension(v, ["Edge999"], "DistanceX", (0, 0)), ["not on the view"]),
        ("the same edge twice",
         lambda: drawing.add_dimension(v, [edge, edge], "Distance", (0, 0)), ["two different"]),
        ("the diameter of a line",
         lambda: drawing.add_dimension(v, [edge], "Diameter", (0, 0)), ["circle"]),
        ("a note of size 0", lambda: drawing.add_text(p.page, ["A"], (50, 50), size=0.0), ["size"]),
        ("a note of size -3", lambda: drawing.add_text(p.page, ["A"], (50, 50), size=-3.0), ["size"]),
        ("a view at scale 0", lambda: drawing.set_scale(v, 0.0), ["scale"]),
        ("a view at scale -1", lambda: drawing.set_scale(v, -1.0), ["scale"]),
        ("a detail of radius 0",
         lambda: drawing.add_detail(v, (0, 0), 0.0, (300, 100)), ["circle"]),
        ("a section line of no length",
         lambda: drawing.add_section(v, (0, 0), (0, 0), 1, (300, 100)), ["line"]),
    ):
        _print(_refused(fn, *words), "%s is refused with the reason" % what)
        extra = len(p.page.Views) - before
        _print(extra == 0, "%s leaves nothing on the sheet" % what, extra)
        before = len(p.page.Views)
    _print(p.healthy() == [], "nothing is broken", p.healthy())


def assembly_case():
    """Two parts, a parts list and balloons; one part renamed, deleted, back with Undo."""
    doc = App.newDocument("Hunt3Parts")
    (plate, plate_body), (_post, post_body) = fx.assembly(doc)
    page = drawing.create_drawing(doc, [plate_body, post_body], label="Parts", contents="Full Assembly")
    view = drawing.add_base_view(
        page, [plate_body, post_body], 150, 150, orientation="Front", scale=1.0
    )
    doc.recompute()
    table, balloons = drawing.add_parts_list(page, view, (200, 250))
    doc.recompute()

    def settle():
        doc.recompute()
        drawing.refresh(page)
        doc.recompute()

    def rows():
        return [(r["Item"], r["PartNumber"]) for r in drawing.table_rows(table)]

    def shown():
        return sorted(b.Text for b in balloons if b.Visibility)

    settle()
    plate.Label = "Base plate"
    settle()
    _print(rows() == [(1, "Base plate"), (2, "Post")], "a renamed part in the parts list", rows())
    doc.UndoMode = 1
    doc.openTransaction("Delete")
    delete.delete_bodies(doc, [post_body])
    doc.recompute()
    doc.commitTransaction()
    settle()
    _print(rows() == [(1, "Base plate")], "a deleted part leaves the parts list", rows())
    _print(shown() == ["1"], "and its balloon goes too", shown())
    _print(_balloon_count(page) == 1, "in the DXF as well", _balloon_count(page))
    doc.undo()
    settle()
    _print(rows() == [(1, "Base plate"), (2, "Post")] and shown() == ["1", "2"],
           "Undo brings both back", (rows(), shown()))
    drawing.wait_for_detail_cuts()
    App.closeDocument(doc.Name)


def moved_without_window():
    """A design opened without a window, a component moved: the export shows it where it is."""
    doc = App.newDocument("Hunt3Moved")
    (_plate, plate_body), (post, post_body) = fx.assembly(doc)
    page = drawing.create_drawing(doc, [plate_body, post_body], label="Moved")
    view = drawing.add_base_view(
        page, [plate_body, post_body], 150, 150, orientation="Top", scale=1.0
    )
    doc.recompute()
    edge = {"kind": "line", "p1": (10.0, -10.0), "p2": (10.0, 10.0)}
    from fission180 import drawing_track_core

    side = drawing_track_core.find(drawing_annot.elements(view), edge)
    corner = drawing_annot.vertex_at(view, (-40, -25))
    end = drawing_annot.vertex_at(view, (10, -10))
    dim = drawing.add_dimension(view, [corner, end], "DistanceX", (150, 100))
    drawing.refresh(page)
    doc.recompute()
    drawing._PLACED.clear()  # (as after opening the file: nothing was looked at yet)

    _print(bool(side) and drawing.dimension_text(dim) == "50", "the post at 30..50",
           drawing.dimension_text(dim))
    post.Placement.Base = V(20, 0, 0)
    doc.recompute()
    drawing.refresh(page)
    edge = {"kind": "line", "p1": (30.0, -10.0), "p2": (30.0, 10.0)}
    _print(bool(drawing_track_core.find(drawing_annot.elements(view), edge)),
           "moved by 20: the view shows it at 50..70",
           [i for _n, i in drawing_annot.elements(view) if i["kind"] == "line"][:8])
    _print(drawing.dimension_text(dim) == "70", "and the dimension to it says 70",
           drawing.dimension_text(dim))
    App.closeDocument(doc.Name)


moved_without_window.case = "MovedPart"
CASES.append(moved_without_window)
assembly_case.case = "Parts"
CASES.append(assembly_case)


def _balloon_count(page):
    from fission180 import drawing_core

    return len([k for k, c in drawing_core.read_dxf_entities(_dxf(page))
                if k == "CIRCLE" and c[8][0] == "DIMENSIONS"])


@_case("Ai")
def ai(p):
    """Without a window nothing looks at a drawing after the design changed but the AI's own
    tools: what they read and export is the design as it is now, a detail view too."""
    import json
    import os
    import tempfile

    from fission180 import drawing_core
    from fission180.ai import headless

    detail = drawing.add_detail(p.view, (20, 10), 10, (300, 60))
    p.settle()
    p.doc.Hole2.Radius = 6
    p.doc.recompute()
    p.body.newObject("PartDesign::AdditiveCylinder", "Boss")
    p.doc.Boss.Radius, p.doc.Boss.Height, p.doc.Boss.Placement.Base = 3, 6, V(65, 42, 10)
    p.body.Tip = p.doc.Boss
    p.doc.recompute()
    App.setActiveDocument(p.doc.Name)
    host = headless.HeadlessHost()
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_hunt3_"), "ai.dxf")
    answer = headless.call("export_drawing", {"path": path, "format": "dxf"}, host)
    with open(path, encoding="utf-8") as handle:
        entities = drawing_core.read_dxf_entities(handle.read())
    texts = [c[1][0] for k, c in entities if k == "TEXT"]
    said = sorted(t for t in texts if t in ("%%c12", "\u230012", "%%c6", "\u23006"))
    _print(not answer["is_error"] and len(said) == 1 and "12" in said[0],
           "the AI's DXF has the hole's 12 mm (never the boss's 6)", (answer["text"][:200], said))
    kinds = sorted((i["kind"], i["radius"]) for _n, i in drawing_annot.elements(detail)
                   if "radius" in i)
    _print(("circle", 6.0) in kinds and ("arc", 3.0) in kinds,
           "the detail view shows the hole's new size and the boss", kinds)
    delete.delete_steps(p.doc, [p.doc.Hole2])
    p.doc.recompute()
    answer = headless.call("get_drawing", {}, host)
    row = json.loads(answer["text"])["drawings"][0]
    text = json.dumps(row)
    _print(len([m for v in row.get("views", []) for m in v.get("center_marks", [])]) == 1,
           "get_drawing: the deleted hole's centre mark is gone", text[:1500])


@_case("Emptied")
def emptied(p):
    """The part a drawing shows is deleted: its views do not go on showing it (TechDraw keeps
    the lines it had), in the DXF neither; Undo brings them back. A section whose cut line is
    off the part now says so under it."""
    v = p.view
    right = drawing.add_projected(v, "Right", 260, 170)
    section = drawing.add_section(v, (-50, 10), (50, 10), (0, -30), (150, 80))
    p.settle()

    def shown():
        return [bool(x.Visibility) for x in (v, right, section)]

    def lines():
        return len([1 for k, c in _entities(p.page) if c[8][0] in ("VISIBLE", "HATCH")])

    before = lines()
    _print(shown() == [True] * 3 and before > 20, "three views", (shown(), before))
    p.doc.UndoMode = 1
    p.doc.openTransaction("Delete")
    delete.delete_bodies(p.doc, [p.body])
    p.doc.recompute()
    p.doc.commitTransaction()
    p.settle()
    _print(shown() == [False] * 3 and lines() == 0, "the part deleted: nothing of it is drawn",
           (shown(), lines()))
    p.doc.undo()
    p.settle()
    p.settle()
    _print(shown() == [True] * 3 and lines() == before, "Undo: the views are back", (shown(), lines()))
    p.doc.Hole2.Placement.Base = V(60, 20, 0)
    p.doc.Box.Width = 30
    p.settle()
    _print("off the part" in section.Caption, "a cut line off the part is said under the section",
           section.Caption)
    p.doc.Box.Width = 50
    p.settle()
    _print(section.Caption == "SECTION A-A", "and no more once it cuts again", section.Caption)


def _dxf(page):
    import os
    import tempfile

    path = os.path.join(tempfile.mkdtemp(prefix="fission180_hunt3_"), "hunt3.dxf")
    drawing.export_dxf(page, path)
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def main(only=None):
    drawing_track.enable()
    for run in CASES:
        if only and run.case not in only:
            continue
        try:
            run()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s ran through" % run.case, exc)
    print("drawing hunt3 check done %d" % _count[0], flush=True)
