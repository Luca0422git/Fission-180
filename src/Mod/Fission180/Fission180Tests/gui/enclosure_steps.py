# SPDX-License-Identifier: LGPL-2.1-or-later
"""A small sheet metal electronics enclosure by a person who opens SHEET METAL for the first
time (hunt of 2026-12-22): first_hours_enclosure.py in millimetres, first_hours_enclosure_inch.py
in inches. Real mouse and keyboard, a new install's settings.

A  Flange with nothing drawn says what comes first. A rectangle, Flange: a plate, and the dialog
   says how thick it is.
B  Flange on its four edges: the dialog says which way the walls go; mitred by themselves.
C  Lips turned in on the two long walls, a screw hole in each, a round cut-out in a short wall.
D  Create Flat Pattern: its size as worked out by hand, no warning (a hole beside a lip's bend was
   taken for a flange running into another one). Export DXF: read back, as big, in the design's
   units.
E  New Drawing while the flat pattern is open: the view starts with it, the Base View dialog lies
   inside the window (three boxes in one row pushed it out). Bend Table: the radius in the
   drawing's units (it said 1.52 on a drawing in inches).
F  Saved.
"""

import math
import os

from PySide import QtCore, QtWidgets

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import flatpattern_steps as fs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p
from Fission180Tests.gui import timeline_input as ti

K = 0.44


def tab(tab_id):
    from fission180 import shell

    b.click_widget(shell.ribbon().tab_buttons[tab_id])
    h.settle()


def dxf_size(path):
    """(width, height, the note on its units) of the points of a DXF's entities."""
    with open(path, encoding="utf-8") as handle:
        lines = [line.strip() for line in handle]
    pairs = list(zip(lines[::2], lines[1::2]))
    unit = next(value for code, value in pairs if code == "999")
    pairs = pairs[pairs.index(("2", "ENTITIES")) :]
    xs = [float(value) for code, value in pairs if code in ("10", "11")]
    ys = [float(value) for code, value in pairs if code in ("20", "21")]
    return max(xs) - min(xs), max(ys) - min(ys), unit


class Walk:
    """size, height, lip, hole: as typed; numbers: the same as numbers; thickness: the rule's
    (its bend radius too), in the design's unit."""

    def __init__(self, name, unit, typed, numbers, thickness, texts):
        self.name, self.unit = name, unit
        self.size, self.height, self.lip, self.hole = typed
        self.mm = 25.4 if unit == "Inch" else 1.0
        self.w, self.l, self.high, self.lip_mm, self.hole_mm = [n * self.mm for n in numbers]
        self.t = thickness * self.mm
        self.texts = texts  # (the plate's thickness, the bend table's radius)

    def body(self):
        import FreeCAD as App

        return next(o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body")

    def click(self, *point):
        h.settle()
        b.bring_out(b.V(*point))
        b.on_part(*point)
        h.settle()

    def ok(self, what, volume=None):
        b.button("OK")
        h.settle()
        b.say_nothing_wrong(what)
        if volume is not None:
            got = b.volume()
            h.check("%s: %.3f mm3" % (what, volume), abs(got - volume) < 1e-6 * volume, got)

    # -- A
    def a_new(self):
        b.start(self.name)
        b.new_design()
        if self.unit == "Inch":
            from fission180 import browser_ui

            ti.click_row("Units: mm")
            h.settle()
            form = browser_ui.UnitsPanel.last.form
            di.choose(form.findChild(QtWidgets.QComboBox, "Fission180UnitType"), self.unit)
            h.task_button("OK")
            h.settle()
        tab("sheet_metal")
        b.ribbon("Flange")
        h.settle()
        h.check("A Flange says what comes first", "draw it with Create Sketch first" in b.said(),
                b.said())
        b.close_tool()

    def a_plate(self):
        b.plane("XY")
        b.key("r")
        b.at(0, 0)
        p.typed("%s\t%s\n" % self.size)
        b.end_tool()
        b.finish()
        b.ribbon("Flange")
        h.settle()
        if not b.panel().refs:
            self.click(self.w / 2, self.l / 2, 0)
        said = b.said()
        h.check("A it says how thick the plate is", self.texts[0] + " thick" in said, said)
        self.ok("A a plate", self.w * self.l * self.t)

    # -- B
    def b_walls(self):
        h.fit()
        b.ribbon("Flange")
        w, l, t = self.w, self.l, self.t
        for point in ((w / 2, 0, t), (w, l / 2, t), (w / 2, l, t), (0, l / 2, t)):
            self.click(*point)
        said = b.said()
        h.check("B it says which way the walls go", "side of the sheet you picked" in said, said)
        p.typed(self.height)
        self.ok("B four walls")
        box = self.body().Shape.BoundBox
        size = (box.XLength, box.YLength, box.ZLength)
        want = (w, l, self.high + t)
        h.check("B outside %s" % (want,), all(b.near(*pair) for pair in zip(size, want)), size)

    # -- C
    def c_lips(self):
        h.fit()
        b.ribbon("Flange")
        top = self.high + self.t
        # (the walls' inner edges, so the lips go inward; a hair beside them: the outer edge lies
        # four pixels away, and of two within reach the one nearer to the viewer lights up)
        self.click(self.w / 2, 1.5 * self.t, top)
        self.click(self.w / 2, self.l - 1.5 * self.t, top)
        h.check("C two edges picked", len(b.panel().refs) == 2, b.said())
        p.typed(self.lip)
        self.ok("C lips")
        box = self.body().Shape.BoundBox
        size = (box.XLength, box.YLength, box.ZLength)
        want = (self.w, self.l, top)
        h.check("C the lips lie inside", all(b.near(*pair) for pair in zip(size, want)), size)

    def c_holes(self):
        top = self.high + self.t
        for y in (self.lip_mm / 2, self.l - self.lip_mm / 2):
            before = b.volume()
            h.fit()
            b.key("h")
            self.click(self.w / 2, y, top)
            self.ok("C a hole in a lip")
            h.check("C ...it is there", b.volume() < before - 1.0, (before, b.volume()))

    def c_cut_out(self):
        before = b.volume()
        h.fit()
        b.ribbon("Create Sketch")
        middle = b.V(self.w, self.l / 2, self.high / 2)
        self.click(*middle)
        sketch = h.in_sketch()
        if not h.check("C a sketch on the short wall", sketch is not None, b.said()):
            return
        at = sketch.getGlobalPlacement().inverse().multVec(middle)
        b.key("c")
        b.at(at.x, at.y)
        p.typed(self.hole + "\n")
        b.end_tool()
        b.finish()
        b.key("e")
        p.typed("-" + self.lip)
        self.ok("C a round cut-out", before - math.pi * self.hole_mm**2 / 4 * self.t)

    # -- D
    def d_flat(self):
        from fission180 import flatpattern, flatpattern_core, flatpattern_ui

        tab("sheet_metal")
        h.fit()
        b.ribbon("Create Flat Pattern")
        self.click(self.w * 0.35, self.l * 0.8, self.t)  # (the floor, over the near lip)
        self.ok("D the flat pattern")
        h.wait_for(lambda: flatpattern_ui.active() is not None, "the flat pattern opens")
        self.flat = flatpattern_ui.active()
        # by hand: a bend from the wall's outside in 2 T, its allowance pi/2 (R + K T), R = T
        t = self.t
        bend = math.pi / 2 * t * (1 + K)
        wall = self.high + t - 2 * t
        long = self.w - 4 * t + 2 * (bend + wall)
        wide = self.l - 4 * t + 2 * (2 * bend + wall - 2 * t + self.lip_mm + t - 2 * t)
        self.flat_size = (long, wide)
        got = (self.flat.FlatLength.Value, self.flat.FlatWidth.Value)
        good = all(abs(x - y) < 1e-3 for x, y in zip(got, self.flat_size))
        h.check("D laid flat: %.3f x %.3f mm" % self.flat_size, good, got)
        bends = flatpattern.bends(self.flat)  # (in inches a lip's hole cuts its bend in two)
        folds = max(flatpattern_core.fold_lines(bends))
        up = {bend["up"] for bend in bends}
        h.check("D six folds, all up (the inside was picked)", folds == 6 and up == {True},
                (folds, up, self.flat.Face))
        trouble = flatpattern.trouble(self.flat)
        h.check("D nothing in the way of bending it up", trouble == "", trouble)

    def d_dxf(self):
        from fission180 import flatpattern_ui

        path = os.path.join(fs.out_dir(), self.name + ".dxf")
        if os.path.exists(path):
            os.remove(path)
        b.ribbon("Export DXF")
        h.settle()
        d.type_into(b.panel().path, path)
        b.button("OK")
        h.settle()
        if not h.check("D the DXF is written", os.path.exists(path), b.said()):
            return
        long, wide, unit = dxf_size(path)
        want = [n / self.mm for n in self.flat_size]
        good = abs(long - want[0]) < 1e-3 and abs(wide - want[1]) < 1e-3
        h.check("D as big, in the design's units: %.3f x %.3f" % tuple(want), good, (long, wide))
        h.check("D ...and it says so", ("units inches" in unit) == (self.unit == "Inch"), unit)
        h.check("D the flat pattern is still open", flatpattern_ui.active() is self.flat)

    # -- E
    def e_drawing(self):
        d.file_menu("New Drawing")
        h.settle()
        b.button("OK")
        h.wait_for(lambda: type(d.panel()).__name__ == "BaseViewPanel", "the Base View dialog")
        h.settle()

    def e_view(self):
        from fission180 import flatpattern_drawing

        panel = d.panel()
        view = panel.view
        shown = panel.representation.currentText()
        h.check("E the view starts with the flat pattern that was open",
                flatpattern_drawing.flat_of(view) is self.flat and shown == self.flat.Label, shown)
        form = panel.form[0] if isinstance(panel.form, (list, tuple)) else panel.form
        right = form.mapToGlobal(QtCore.QPoint(form.width(), 0)).x()
        window = d.main_window()
        edge = window.mapToGlobal(QtCore.QPoint(window.width(), 0)).x()
        h.check("E the dialog lies inside the window", right <= edge, (right, edge))
        d.click_at(200, 150)
        h.settle()
        b.button("OK")
        h.settle()

    def e_table(self):
        import json

        from fission180 import flatpattern_drawing as fpd

        d.group_menu("TABLES", "Bend Table")
        h.settle()
        table = fpd.bend_table_of(d.page())
        if not h.check("E the bend table is placed", table is not None, b.said()):
            return
        rows = json.loads(table.Fission180Rows)
        found = {row["Radius"] for row in rows}
        h.check("E every bend with radius %s" % self.texts[1],
                len(rows) == self.flat.BendCount and found == {self.texts[1]}, rows)
        h.shot(self.name + "-bend-table")

    def f_save(self):
        b.save_as_new("box")
        b.say_nothing_wrong("F saved")


def scenario(name, walk):
    steps = [walk.a_new, walk.a_plate, walk.b_walls, walk.c_lips, walk.c_holes, walk.c_cut_out,
             walk.d_flat, walk.d_dxf, walk.e_drawing, walk.e_view, walk.e_table, walk.f_save]
    h.run(name, steps, paced_by="state")
