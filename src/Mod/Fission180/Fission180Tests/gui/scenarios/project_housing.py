# SPDX-License-Identifier: LGPL-2.1-or-later
"""A whole project in the window: a sheet metal tray with a cover made by code (project_steps, sheetmetal_steps).

A  Change Parameters: wide = 80, deep = 50. A rectangle typed as wide x deep, a Flange of 1 mm Steel, its four edges
   20 up: the tray by hand (journey_sheetmetal_tray).
B  Code: a cover of 2 mm with vents and a rim that goes into the tray, its values the formulas wide and deep: by hand;
   it lies on the walls and is in nothing.
C  Create Flat Pattern: its size by hand; the DXF.
D  STEP: two solids; 3MF; a photo.
E  Saved, closed, opened; wide 80 -> 110: tray, flat and cover, by hand; nothing red.
F  A drawing, from above.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import flatpattern_steps as fs
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import project_steps as ps
from Fission180Tests.gui import sheetmetal_steps as sm
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s
V = App.Vector
DEEP, HIGH = 50.0, 20.0
BA = math.pi / 2 * 1.44
WALL = 3 * math.pi / 4 + (HIGH - 1)
SLOTS = 6
PROGRAM = [
    'wide = param("wide", 60, "mm")',
    'deep = param("deep", 40, "mm")',
    'slots = param("slots", %d)' % SLOTS,
    "lid = box(wide, deep, 2).move(z=4)",
    "lid += box(wide - 2.4, deep - 2.4, 4) - box(wide - 5.4, deep - 5.4, 4)",
    "lid -= box(2, deep - 20, 9).move(x=-wide / 2 + 10).repeat(slots, x=(wide - 20) / (slots - 1))",
    "make(lid.move(x=wide / 2, y=deep / 2, z=17))",
]


def tray(wide):
    """The folded tray: the floor to the bends, four walls round it, less four corner reliefs."""
    x, y = wide - 4, DEEP - 4
    bare = x * y + 2 * (x + y) * WALL + 8 * (7 / 3 + 1.5 * (HIGH - 1) - math.sqrt(0.5) * WALL)
    return bare - 4 * (6.51957 + sm.CORNER_TEETH)


def cover(wide):
    rim = (wide - 2.4) * (DEEP - 2.4) - (wide - 5.4) * (DEEP - 5.4)
    return 2 * wide * DEEP + 4 * rim - SLOTS * 2 * 2 * (DEEP - 20)


def flat(wide):
    return tuple(x - 4 + 2 * BA + 2 * (HIGH - 1) for x in (wide, DEEP))


def volumes():
    from fission180 import mass_exact

    return sorted(mass_exact.volume(x) for x in shapes())


def shapes():
    from fission180 import bodies

    return [o.Shape for o in bodies.solid_bodies(App.ActiveDocument)]


def by_hand(where, wide):
    got, want = volumes(), sorted((tray(wide), cover(wide)))
    h.check("%s: tray and cover by hand" % where, len(got) == 2 and all(abs(a - c) < 2e-3 for a, c in zip(got, want)),
            (got, want))  # fmt: skip
    if len(shapes()) == 2:
        one, two = shapes()
        h.check("%s: the cover is in nothing" % where, one.common(two).Volume < 1e-6)
        h.check("%s: and lies on the walls" % where, one.distToShape(two)[0] < 1e-7)
    b.say_nothing_wrong(where)


def a_start():
    b.start("project-housing")
    b.new_design()
    b.save_as_new("Housing")


def a_sketch():
    p.begin("Tray")
    p.plane("XY")
    p.frame(-10, -10, 90, 60)
    p.key("r")
    p.exact(0, 0)
    b.x.move_to(b.pixel(40, 30))
    p.typed("wide\tdeep\n")
    p.key("escape")
    p.finish()


def a_flange():
    sm.tab()
    h.fit()
    h.ribbon("Flange")


a_flange.done = lambda: sm.panel() is not None
a_flange.done_what = "the Flange dialog"


def a_plate():
    if not getattr(sm.panel(), "refs", None):
        h.click(V(40, 25, 0))
    sm.settle()
    sm.ok()


a_plate.done = lambda: sm.panel() is None and bool(b.solids())
a_plate.done_what = "the plate"


def a_plate_made():
    h.check("A: a plate of wide x deep x 1", abs(volumes()[0] - 80 * DEEP) < 1e-6, volumes())
    h.fit()
    Gui.Selection.clearSelection()
    h.ribbon("Flange")


a_plate_made.done = lambda: sm.panel() is not None
a_plate_made.done_what = "the Flange dialog again"


def edge(x, y):
    def click():
        h.fit()
        h.check("an edge clicked", h.click_edge(V(x, y, 1)))
        sm.settle()

    return click


def a_up():
    h.check("A: four edges", len(sm.panel().refs) == 4, sm.panel().refs)
    sm.type_field("height", "20")
    sm.settle()
    h.check("A: no message", not sm.message(), sm.message())
    sm.ok()


a_up.done = lambda: sm.panel() is None
a_up.done_what = "the tray"


def a_made():
    h.check("A: the tray by hand", abs(volumes()[0] - tray(80)) < 2e-3, (volumes(), tray(80)))
    p.end()
    h.fit()
    h.shot("tray")
    b.say_nothing_wrong("A")


def code():
    from fission180 import code_ui

    found = code_ui.CodePanel.last
    return found if found is not None and not found._closed else None


def quiet():
    c = code()
    return c is not None and c.job is None and not c._typed_timer.isActive() and not c.dirty \
        and not c._timer.isActive()  # fmt: skip


def b_open():
    i.ribbon_tab("SOLID")
    Gui.Selection.clearSelection()
    p.menu("CREATE", "Code")


b_open.done = lambda: quiet() and code().target is not None
b_open.done_what = "Code with its first program"


def b_write():
    box = code().editor
    box.setFocus()
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    for number, line in enumerate(PROGRAM):
        if number:
            QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
        QtTest.QTest.keyClicks(box, line)


b_write.done = lambda: quiet() and "wide" in code().rows and code().wrong is None
b_write.done_what = "the cover is shown"


def b_value(name):
    def value():
        box = code().rows[name][1].widget
        bl.type_into(box, name)
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Tab)

    return ps.step(value, lambda: quiet() and code().formulas.get(name) == name, "%s is a formula" % name)


def b_ok():
    h.check("B: a body of its own", code().operation.currentText() == "New Body", code().operation.currentText())
    h.check("B: nothing to say", code().wrong is None and "⚠" not in code().message.text(), code().message.text())
    h.shot("code")
    h.task_button("OK")


def b_made():
    by_hand("B", 80)
    h.fit()
    h.shot("covered")


def c_open():
    sm.tab()
    Gui.Selection.clearSelection()
    h.ribbon("Create Flat Pattern")


def c_floor():
    fb.look_from("viewBottom")
    h.click(V(40, 25, 0))
    fs.settle()
    h.check("C: the flat's size is said", "%.2f x %.2f" % flat(80) in fs.message(), (fs.message(), flat(80)))
    fs.ok()


def flat_is(where, wide):
    box, want = fs.flat_box(fs.flat()), flat(wide)
    h.check("%s: the flat by hand" % where, box is not None and abs(box.XLength - want[0]) < 1e-5
            and abs(box.YLength - want[1]) < 1e-5, (box, want))  # fmt: skip


def c_made():
    fs.settle()
    flat_is("C", 80)
    h.shot("flat")
    h.ribbon("Export DXF")


def c_dxf():
    ui.type_into(fs.export_panel().path, ps.out("tray.dxf"))
    fs.ok()


def c_read():
    counts = fs.dxf_counts(ps.out("tray.dxf"))
    h.check("C: four bends in the DXF", counts.get("BEND_CENTER_LINES_UP", {}).get("LINE", 0)
            + counts.get("BEND_CENTER_LINES_DOWN", {}).get("LINE", 0) == 4, counts)  # fmt: skip
    h.ribbon("Finish Flat Pattern")


def d_files():
    from fission180 import exchange, export

    fs.settle()
    doc = App.ActiveDocument
    exchange.export_cad(doc, "step", ps.out("housing.step"))
    export.export_mesh_files(doc, export.exportable_bodies(doc), "3MF", ps.out("housing.3mf"))
    want = sorted((tray(80), cover(80)))
    for got, off in ((ps.step_volumes(ps.out("housing.step")), 1e-5), (ps.print_volumes(ps.out("housing.3mf")), 3e-3)):
        h.check("D: two parts read back", len(got) == 2 and all(abs(a / c - 1) < off for a, c in zip(got, want)),
                (got, want))  # fmt: skip


def e_followed():
    by_hand("E", 110)
    flat_is("E", 110)
    h.fit()
    h.shot("wider")


def f_sheet(view):
    wide, high = ps.extent(view)
    h.check("F: the sheet shows it from above", abs(wide - 110) < 0.05 and abs(high - 50) < 0.05, (wide, high))


h.run(
    "project_housing",
    [a_start]
    + ps.new_parameters(("wide", "mm", "80"), ("deep", "mm", "50"))
    + [a_sketch, a_flange, a_plate, a_plate_made, edge(40, 0), edge(80, 25), edge(40, 50), edge(0, 25), a_up, a_made]
    + [b_open, b_write, b_value("wide"), b_value("deep"), ps.step(b_ok, lambda: code() is None, "Code closed"), b_made]
    + [ps.step(c_open, lambda: fs.sheet_panel() is not None, "the Flat Pattern dialog"),
       ps.step(c_floor, lambda: fs.flat() is not None and fs.sheet_panel() is None, "the flat"),
       ps.step(c_made, lambda: fs.export_panel() is not None, "Export DXF"), c_dxf, c_read, d_files]  # fmt: skip
    + ps.picture("housing.png")
    + ps.reopened("Housing")
    + [lambda: by_hand("E, opened", 80)]
    + ps.change_parameter("wide", "110")
    + [e_followed]
    + ps.drawing("F", f_sheet),
    paced_by="state",
)
