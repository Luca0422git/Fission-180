# SPDX-License-Identifier: LGPL-2.1-or-later
"""A small sheet metal electronics enclosure, made the first time a person opens SHEET METAL
(first_hours_enclosure.py in millimetres, first_hours_enclosure_inch.py in inches). Real mouse
and keyboard, a new install's settings; the file is written, the drawing is made.
Not a scenario itself."""

import os

from PySide import QtCore, QtWidgets

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import stranger_input as p
from Fission180Tests.gui import timeline_input as ti

s = b.s


def look(where):
    h.settle()
    print("[Fission 180] WALK %s: %s || broken %s warn %s" % (where, b.said(), b.broken(), b.warnings()), flush=True)
    h.shot(where)


def tab(tab_id):
    from fission180 import shell

    b.click_widget(shell.ribbon().tab_buttons[tab_id])
    h.settle()


class Walk:
    def __init__(self, name, unit, size, height, lip, hole):
        self.name, self.unit = name, unit
        self.size, self.height, self.lip, self.hole = size, height, lip, hole
        self.mm = 25.4 if unit == "Inch" else 1.0

    def t(self):
        from fission180 import sheetmetal

        return sheetmetal.rule_for_body(self.body())["thickness"]

    def body(self):
        return next(o for o in __import__("FreeCAD").ActiveDocument.Objects if o.TypeId == "PartDesign::Body")

    def x(self, f):
        return self.nums[0] * f * self.mm

    def a_new(self):
        b.start(self.name)
        b.new_design()
        if self.unit == "Inch":
            from fission180 import browser_ui

            ti.click_row("Units: mm")
            h.settle()
            di.choose(browser_ui.UnitsPanel.last.form.findChild(QtWidgets.QComboBox, "Fission180UnitType"), "Inch")
            h.task_button("OK")
            h.settle()
        self.nums = [eval(v) for v in self.size]
        tab("sheet_metal")
        look("01-tab")
        b.ribbon("Flange")
        look("02-flange-nothing")
        b.close_tool()

    def b_base(self):
        b.plane("XY")
        b.key("r")
        b.at(0, 0)
        p.typed("%s\t%s\n" % tuple(self.size))
        b.end_tool()
        look("03-rect")
        b.finish()
        look("04-finished")
        b.ribbon("Flange")
        look("05-flange")
        w, l = [n * self.mm for n in self.nums]
        if not b.panel() or not getattr(b.panel(), "refs", None):
            b.on_part(w / 2, l / 2, 0)
        look("06-base")
        b.button("OK")
        look("07-base-ok")

    def click(self, *q):
        h.settle()
        b.bring_out(b.V(*q))
        b.on_part(*q)
        h.settle()

    def c_walls(self):
        w, l = [n * self.mm for n in self.nums]
        t = self.t()
        h.fit()
        b.ribbon("Flange")
        h.settle()
        for q in ((w / 2, 0, t), (w, l / 2, t), (w / 2, l, t), (0, l / 2, t)):
            self.click(*q)
        look("08-edges")
        p.typed(self.height)
        look("09-height")
        b.button("OK")
        look("10-walls")

    def d_lips(self):
        """Lips turned in on the two long walls, for the lid's screws."""
        w, l = [n * self.mm for n in self.nums]
        top = self.body().Shape.BoundBox.ZMax
        t = self.t()
        h.fit()
        b.ribbon("Flange")
        self.click(w / 2, t, top)
        self.click(w / 2, l - t, top)
        look("11-lip-edges")
        p.typed(self.lip)
        look("12-lip")
        b.button("OK")
        look("13-lips")

    def e_holes(self):
        w, l = [n * self.mm for n in self.nums]
        bb = self.body().Shape.BoundBox
        lip = eval(self.lip) * self.mm
        for y in (lip / 2, l - lip / 2):
            h.fit()
            b.key("h")
            self.click(w / 2, y, bb.ZMax)
            p.typed(self.hole)
            look("15-hole-placed")
            b.button("OK")
            look("15-hole-ok")

    def f_cutout(self):
        w, l = [n * self.mm for n in self.nums]
        bb = self.body().Shape.BoundBox
        h.fit()
        b.ribbon("Create Sketch")
        self.click(bb.XMax, l / 2, bb.ZMax / 2)
        look("16-side-sketch")
        sk = h.in_sketch()
        if sk is None:
            return
        c = sk.getGlobalPlacement().inverse().multVec(b.V(bb.XMax, l / 2, bb.ZMax / 2))
        b.key("c")
        b.at(c.x, c.y)
        p.typed(self.hole + "\n")
        b.end_tool()
        look("17-circle")
        b.finish()
        b.key("e")
        look("18-extrude")
        p.typed("-" + self.lip)
        look("19-cut")
        b.button("OK")
        look("20-cut-ok")

    def g_flat(self):
        w, l = [n * self.mm for n in self.nums]
        tab("sheet_metal")
        h.fit()
        b.ribbon("Create Flat Pattern")
        look("21-flat")
        self.click(w * 0.35, l * 0.6, self.t())
        look("22-flat-face")
        b.button("OK")
        look("23-flat-open")
        b.ribbon("Export DXF")
        look("24-dxf")
        b.button("OK")
        look("25-dxf-ok")

    def h_drawing(self):
        d.file_menu("New Drawing")
        look("27-drawing")
        b.button("OK")
        look("28-drawing-ok")
        QtWidgets.QApplication.processEvents()
        h.wait_for(lambda: True, "nothing")
        look("28b")
        print("[Fission 180] WALK repr", [d.panel().representation.itemText(i) for i in range(d.panel().representation.count())] if hasattr(d.panel(), "representation") else vars(d.panel()).keys())
        try:
            b.choice("Flat Pattern")
        except Exception as exc:
            print("[Fission 180] WALK choice", exc)
        look("29-flat-view")
        d.click_at(200, 150)
        look("30-placed")
        b.button("OK")
        look("31-view-ok")

    def i_table(self):
        d.group_menu("TABLES", "Bend Table")
        look("32-table")

    def j_save(self):
        b.save_as_new("box")
        look("33-saved")


def safe(fn):
    def run():
        try:
            fn()
        except Exception:
            import traceback

            print("[Fission 180] WALK BROKE %s\n%s" % (fn.__name__, traceback.format_exc()[-900:]), flush=True)
            h.shot("broke-" + fn.__name__)
            b.close_tool()

    run.__name__ = fn.__name__
    return run


def scenario(name, walk):
    steps = [walk.a_new, walk.b_base, walk.c_walls, walk.d_lips, walk.e_holes, walk.f_cutout, walk.g_flat, walk.h_drawing, walk.i_table, walk.j_save]
    h.run(name, [safe(x) for x in steps], paced_by="state")
