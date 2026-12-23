# SPDX-License-Identifier: LGPL-2.1-or-later
"""A whole project in the window: a sculpted bottle with a screw thread on its neck (project_steps, form_steps).

A  Create Form: a Cylinder of 60 x 90, both ends filled and creased: its volume by hand; one side pulled in a little
   for the thumb. Finish Form.
B  A neck of 30 x 18 on its top (by hand), a Shell of 2 mm open at the neck: what it holds, by the volume of the
   outside 2 mm further in; an M30x1.5 thread cut into the neck, by its profile.
C  STEP and 3MF read back, a photo.
D  Saved, closed, opened; the form opened again and pulled: neck, wall and thread follow and nothing is red.
E  The drawing, with the thread suppressed: FreeCAD takes minutes to work out which lines of a modeled one are
   hidden, and does so again with every change.
"""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps as hs
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import project_steps as ps
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s
V = App.Vector
NECK = math.pi * 15.0**2 * 18


def exact(shape=None):
    from fission180 import volume_exact

    shape = shape or fb.solid().Shape
    return sum(volume_exact.volume(x) for x in shape.Solids)


def a_start():
    b.start("project-bottle")
    b.new_design()
    b.save_as_new("Bottle")


def a_open():
    h.ribbon("Create Form")


a_open.done = lambda: f.session() is not None
a_open.done_what = "the FORM tab"


def fill(height, view):
    def tool():
        f.session().clear()
        fb.look_from(view)
        bs.menu("MODIFY", "Fill Hole")

    def edge():
        f.click("edges", f.nearest("edges", 11.5, -27.7, height))

    def ok():
        h.task_button("OK")

    return [tool, edge, ok]


def crease(height, view):
    def tool():
        f.session().clear()
        bs.menu("MODIFY", "Crease")

    def rim():
        fb.look_from(view)
        for x, y in ((11.5, 27.7), (27.7, 11.5)):
            for across, along in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                f.click("edges", f.nearest("edges", across * x, along * y, height))
        h.task_button("OK")

    return [tool, rim]


def edit():
    fb.clean()
    h.ribbon("Edit Form")


edit.done = lambda: f.session() is not None and f.panel() is not None
edit.done_what = "the Edit Form dialog"


def thumb(mm):
    def pick():
        f.choose("space", "Selection Space")
        f.click("faces", f.nearest("faces", 12, -28, 56))

    def pull():
        f.drag_arrow(2, mm)
        h.task_button("OK")

    return [pick, pull]


def finish_form():
    h.ribbon("Finish Form")


finish_form.done = lambda: f.session() is None
finish_form.done_what = "the form is finished"
finish_form.timeout_s = 120


def a_plain():
    c = f.cage()
    h.check("A: closed", not c.problems(), c.problems())


def a_made():
    from fission180 import mesh  # noqa: F401  (a second way: triangles)

    shape = fb.solid().Shape
    s["body"] = exact()
    points, facets = shape.tessellate(0.01)
    rough = sum(points[a].dot(points[c].cross(points[e])) for a, c, e in facets) / 6.0
    h.check("A: the volume, and that of its triangles", abs(rough / s["body"] - 1) < 5e-4, (s["body"], rough))
    h.check("A: near a cylinder of 60 x 90, less the thumb's place",
            0.93 < s["body"] / (math.pi * 900 * 90) < 1.0, s["body"] / (math.pi * 900 * 90))  # fmt: skip
    size = shape.optimalBoundingBox(False, False)
    h.check("A: 90 high", abs(size.ZLength - 90) < 1e-3, size.ZLength)
    p.note("form %.1f mm3" % s["body"])
    h.fit()
    h.shot("form")


def b_sketch():
    b.ribbon("Create Sketch")
    h.settle()
    p.on_part(3, 3, 90)


b_sketch.done = lambda: h.in_sketch() is not None
b_sketch.done_what = "a sketch on the top"


def b_neck():
    p.begin("Neck")
    p.frame(-35, -35, 35, 35)
    p.key("c")
    p.exact(0, 0)
    p.typed("30\n")
    p.key("escape")
    p.finish()
    p.key("e")
    h.settle()
    if not b.panel().profiles:
        p.on_part(3, 3, 90)
    b.finish_with("18")
    p.end()
    h.check("B: the neck by hand", abs(exact() - s["body"] - NECK) < 1.0, (exact() - s["body"], NECK))
    b.say_nothing_wrong("B")


def b_shell():
    fb.look_from("viewIsometric")
    Gui.Selection.clearSelection()
    h.ribbon("Shell")


b_shell.done = lambda: bl.active_panel() is not None
b_shell.done_what = "the Shell dialog"


def b_open():
    h.click(V(4, 4, 108))


def b_wall():
    panel = bl.active_panel()
    h.check("B: the neck's top is picked", len(panel.names()) == 1, panel.names())
    bl.type_into(bl.task_spinboxes()[0], "2")
    h.caught_up(panel)
    h.shot("shell")
    h.task_button("OK")


b_wall.done = lambda: bl.active_panel() is None
b_wall.done_what = "the Shell is made"
b_wall.timeout_s = 180


def b_holds():
    now = exact()
    holds = s["body"] + NECK - now
    # (the room inside: the form 2 mm further in, as the kernel moves its faces, and the neck's bore through the top)
    inner = fb.solid().Shape
    faces = [x for x in f.steps_made()[0].Shape.Solids]
    moved = faces[0].makeOffsetShape(-2.0, 1e-4, False, False, 0, 2, False)
    want = exact(moved) + math.pi * 13.0**2 * 20
    h.check("B: it holds as much as the form 2 mm further in, and the bore", abs(holds / want - 1) < 5e-3, (holds, want))
    h.check("B: one solid", inner.isValid() and len(inner.Solids) == 1)
    p.note("holds %.1f ml" % (holds / 1000.0))
    s["shelled"] = now
    b.say_nothing_wrong("B, hollow")


def b_thread():
    Gui.Selection.clearSelection()
    si.menu_item("CREATE", "Thread")


b_thread.done = lambda: hs.thread_panel() is not None
b_thread.done_what = "the Thread dialog"


def b_side():
    h.click(V(15 * math.cos(math.radians(-45)), 15 * math.sin(math.radians(-45)), 100))


def b_modeled():
    panel = hs.thread_panel()
    if h.check("B: the neck is picked", panel is not None and panel.target is not None, hs.message(panel)):
        p.note("thread: %s" % hs.message(panel))
        if not panel.modeled.isChecked():
            panel.modeled.click()
        h.caught_up(panel)
        h.check("B: a thread nearly as deep as the wall is told of", "Choose a finer thread" in panel.message.text(),
                (panel.designation.currentText(), panel.message.text()))  # fmt: skip
        bl.choose(panel.designation, "M30x1.5")
        h.caught_up(panel)
        h.check("B: the finer one is fine", not panel.message.text(), panel.message.text())
        h.shot("thread")
        h.task_button("OK")


b_modeled.done = lambda: hs.thread_panel() is None
b_modeled.done_what = "the thread is cut"
b_modeled.timeout_s = 300


def b_cut():
    now = exact()
    gone = s["shelled"] - now
    p.note("thread takes %.1f mm3" % gone)
    # by hand: the ring that takes the neck to the class's diameter, and a trapezoid 5/8 H deep, 1/8 + 5/8 of a pitch
    # wide at half its height, wound round 18 mm of the neck
    pitch, major = 1.5, 14.925
    deep = 0.625 * pitch * math.sqrt(3) / 2
    groove = deep * (0.25 + 0.875) * pitch / 2 * 2 * math.pi * (major - deep * 0.41) * 18 / pitch
    want = math.pi * (225 - major**2) * 18 + groove
    h.check("B: the thread took what its profile takes", abs(gone / want - 1) < 0.08, (gone, want))
    s["done"] = now
    b.say_nothing_wrong("B, threaded")
    fb.look_from("viewIsometric")
    h.shot("bottle")


def c_files():
    from fission180 import exchange

    exchange.export_cad(App.ActiveDocument, "step", ps.out("bottle.step"))
    got = exact(read(ps.out("bottle.step")))
    h.check("C: the STEP holds it", abs(got / s["done"] - 1) < 1e-4, (got, s["done"]))


def read(path):
    import Part

    shape = Part.Shape()
    shape.read(path)
    return shape


def c_print_open():
    i.record_exports(save_path=ps.out("bottle.3mf"))
    i.ribbon_tab("UTILITIES")
    h.ribbon("3D Print")


def c_print():
    from fission180 import export_ui

    dialog = export_ui.PrintDialog.last
    if h.check("C: 3D Print", dialog is not None and dialog.isVisible()):
        bl.choose(dialog.send_to, "Save file only")
        i.dialog_button(dialog, "OK")


c_print.done = lambda: os.path.isfile(ps.out("bottle.3mf"))
c_print.done_what = "the file for the printer"
c_print.timeout_s = 180


def c_printed():
    got = sum(ps.print_volumes(ps.out("bottle.3mf")))
    h.check("C: the 3MF is the bottle", abs(got / s["done"] - 1) < 5e-3, (got, s["done"]))
    i.ribbon_tab("SOLID")


def c_sheet(view):
    wide, high = ps.extent(view)
    h.check("E: the sheet shows it 108 high", abs(high - 108) < 0.05, (wide, high))


def d_again():
    s["before"] = exact()
    h.check("D: opened as it was", abs(s["before"] / s["done"] - 1) < 1e-6, (s["before"], s["done"]))
    bs.timeline_double_click(f.steps_made()[0])


d_again.done = lambda: f.session() is not None
d_again.done_what = "the form is open again"


def d_followed():
    now = exact()
    shape = fb.solid().Shape
    h.check("D: the bottle followed", abs(now - s["before"]) > 5, (s["before"], now))
    h.check("D: one good solid, 108 high", shape.isValid() and len(shape.Solids) == 1
            and abs(shape.optimalBoundingBox(False, False).ZMax - 108) < 1e-2)  # fmt: skip
    b.say_nothing_wrong("D")
    h.shot("pulled")


def e_suppress():
    hs.timeline_menu("Thread 1", "Suppress Features")


e_suppress.done = lambda: abs(exact() - s["before"]) > 500
e_suppress.done_what = "the neck without its thread"


h.run(
    "project_bottle",
    [a_start, a_open]
    + f.make("Cylinder", {"diameter": 60.0, "height": 90.0, "diameter_faces": 8, "height_faces": 4})
    + fill(90, "viewIsometric") + fill(0, "below") + crease(0, "viewBottom") + crease(90, "viewTop")
    + [a_plain, edit] + thumb(-4) + [finish_form, a_made]
    + [b_sketch, b_neck, b_shell, b_open, b_wall, b_holds]
    + [b_thread, b_side, b_modeled, b_cut]
    + [c_files, c_print_open, c_print, c_printed]
    + ps.picture("bottle.png")
    + ps.reopened("Bottle")
    + [d_again, edit] + thumb(6) + [finish_form, d_followed, e_suppress]
    + ps.drawing("E", c_sheet, orientation="Front"),
    paced_by="state",
)  # fmt: skip
