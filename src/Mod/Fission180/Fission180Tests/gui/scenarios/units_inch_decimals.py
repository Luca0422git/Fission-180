# SPDX-License-Identifier: LGPL-2.1-or-later
"""Values with more decimals than the box shows, in a design in inches (units hunt).

An Extrude's Distance typed as a fraction ("3/8", "1/16", "3/8 in"), a mixed number
("1 3/8") or as a decimal ("0.375", "0.0625"), finished with OK, Enter or Tab then OK, and the dialog opened again for each:
the step is exactly as long as typed. A fraction came out rounded to what the box shows:
"3/8 in" was 0.37 in (9.398 mm, not 9.525), "1 3/8" 1.37 in: the box was given the value, showed it rounded
("0.37 in", 9.525 / 25.4 being 0.37499...) and FreeCAD read that text back when the focus
left it. Now the box gets the exact value as text, as if it had been typed."""
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import timeline_input as ti

V = App.Vector
s = {}
CASES = [
    ("3/8", "ok"),
    ("0.375", "ok"),
    ("3/8", "enter"),
    ("0.375", "tab_ok"),
    ("1/16", "ok"),
    ("0.0625", "enter"),
    ("3/8 in", "ok"),
    ("1 3/8", "enter"),
    ("1 3/8", "tab_ok"),
]


def a_new():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("InchDecimals")
    s["d"] = App.ActiveDocument.Name
    h.fit()
    ti.click_row("Units: mm")


def a_inch():
    from fission180 import browser_ui
    p = browser_ui.UnitsPanel.last
    di.choose(p.form.findChild(QtWidgets.QComboBox, "Fission180UnitType"), "Inch")
    h.task_button("OK")


a_inch.done = lambda: App.getDocument(s["d"]).UnitSystem.startswith("Imperial decimal")
a_inch.done_what = "the design is in inches"


def a_sketch():
    h.ribbon("Create Sketch")


def a_plane():
    pl.click_on_plane(V(12, -8, 0))


def a_draw():
    h.draw_rectangle(h.in_sketch(), 0, 0, 40, 30)


def a_finish():
    h.ribbon("Finish Sketch")


steps = [a_new, a_inch, a_sketch, a_plane, a_draw, a_finish]


def case(i, text, how):
    def open_():
        h.fit()
        if i == 0:
            h.press("e")
        else:
            ti.double_click([t for t in ti.titles() if t.startswith("Extrude")][0])

    open_.done = lambda: b.active_panel() is not None
    open_.done_what = "the Extrude dialog"

    def type_():
        f = b.active_panel().distance.widget
        b.type_into(f, text)
        if how == "enter":
            b.press_enter(f)
        elif how == "tab_ok":
            QtTest.QTest.keyClick(f, QtCore.Qt.Key_Tab)
            QtWidgets.QApplication.processEvents()

    def ok():
        p = b.active_panel()
        if p is not None:
            s["box"] = p.distance.value()
            h.task_button("OK")

    ok.done = lambda: b.active_panel() is None
    ok.done_what = "the Extrude dialog closed"

    def check():
        pad = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Pad"][0]
        whole, _, part = text.replace(" in", "").rpartition(" ")
        top, _, bottom = part.partition("/")
        want = (float(whole or 0) + float(top) / float(bottom or 1)) * 25.4
        h.check(
            "'%s' by %s is exactly %.4f mm" % (text, how, want),
            abs(pad.Length.Value - want) < 1e-6,
            (pad.Length.Value, s.get("box")),
        )

    for f, n in ((open_, "open"), (type_, "type"), (ok, "ok"), (check, "check")):
        f.__name__ = "c%d_%s" % (i, n)
    return [open_, type_, ok, check]


for i, (t, how) in enumerate(CASES):
    steps += case(i, t, how)
h.run("units_inch_decimals", steps, paced_by="state")
