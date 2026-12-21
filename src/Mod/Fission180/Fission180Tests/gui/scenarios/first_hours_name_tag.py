# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's first hour: a name tag, from an empty design to a saved file and an STL, with
real mouse and keyboard and a new install's settings (hunt of 2026-12-21, first-hours).

A  New design on Home; Create Sketch, but on the XZ plane (upright: the wrong one); a rectangle
   60 x 20, Finish Sketch, E, 3, Enter. Ctrl+Z three times takes all of it back, Ctrl+Y three
   times brings it back, Ctrl+Z three times again.
B  On XY: the rectangle, E, 3 typed at once goes into Extrude's box; the view never turns (FreeCAD's keys 0-6).
C  With no tool open, 0 to 6 typed: the view stays. Create Sketch waiting for a plane: too.
D  The text on top: typed before its frame is drawn, OK pressed too early, then the frame,
   12 mm high, extruded 2.
E  The first sketch edited at the end: 60 becomes 80, everything follows, the letters stay.
   Ctrl+Z: 60 again, and the tag is still in view (it vanished with its eye closed); Ctrl+Y.
F  The plate's Extrude deleted (the text's sketch stands on it): the text is still there and
   nothing is in error; Ctrl+Z.
G  The tab's x with nothing saved: a question; Cancel; Ctrl+S, "name tag", Enter; more work
   (80 becomes 90) and the x without saving: Fission keeps it as a version by itself, nothing
   is asked and nothing is lost; opened again from Home: 90; export STL.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

b.beginner()
s = b.s


def camera():
    return tuple(round(q, 4) for q in Gui.ActiveDocument.ActiveView.getCameraOrientation().Q)


def plate():
    b.key("r")
    h.settle()
    b.at(-30, -10)
    h.settle()
    b.type_text("60\t20\n")
    h.settle()
    b.button("Finish Sketch")


def a_wrong_plane():
    b.start("name-tag")
    b.new_design()
    b.plane("XZ")
    plate()
    b.key("e")
    h.settle()
    b.type_text("3\n")


def a_upright():
    box = b.solids()[0][2]
    h.check("A the plate stands upright (the wrong plane)", b.near(box.ZLength, 20) and b.near(b.volume(), 3600),
            (box, b.volume()))
    b.undo(3)
    h.check("A Ctrl+Z three times: nothing left", b.titles() == [], b.titles())
    b.redo(3)
    h.check("A Ctrl+Y three times: all back", b.near(b.volume(), 3600), (b.titles(), b.volume()))
    b.undo(3)
    h.check("A and away again", b.titles() == [] and not b.broken(), (b.titles(), b.broken()))


def b_right_plane():
    b.plane("XY")
    plate()
    s["camera"] = camera()
    b.key("e")
    h.settle()
    b.type_text("3")


def b_typed():
    h.check("B the 3 is in Extrude's box", b.panel() is not None and b.panel().value_boxes.current().text() == "3")
    h.check("B the view did not turn", camera() == s["camera"], (camera(), s["camera"]))
    b.key("enter")
    h.settle()
    h.check("B the plate lies flat", b.near(b.volume(), 3600) and b.near(b.solids()[0][2].ZLength, 3), b.solids())


def c_digits():
    for d in "0123456":
        b.key(d)
        h.settle()
        h.check("C %s typed with no tool open: the view stays" % d, camera() == s["camera"], camera())
    b.ribbon("Create Sketch")
    h.settle()
    b.key("3")
    h.settle()
    h.check("C 3 typed while Create Sketch waits: the view stays", camera() == s["camera"], camera())


def d_text():
    b.on_part(0, 0, 3)
    h.settle()
    h.check("D a sketch on the plate", h.in_sketch() is not None)
    si.menu_item("CREATE", "Text")
    h.settle()
    b.type_text("Luca")
    b.button("OK")  # (too early: no frame yet)
    h.settle()
    b.draw((-25, -7), (25, 7))
    height = [e for e in Gui.getMainWindow().findChildren(QtWidgets.QLineEdit) if e.isVisible() and e.text() == "5"]
    b.field(height[0], "12")
    b.key("enter")
    h.settle()
    b.button("Finish Sketch")
    b.key("e")
    h.settle()
    b.type_text("2\n")


def d_letters():
    s["letters"] = b.volume() - 3600
    h.check("D letters stand on the plate", 50 < s["letters"] < 500 and not b.broken(), (s["letters"], b.broken()))
    h.check("D the letters are 2 high", b.near(b.solids()[0][2].ZMax, 5), b.solids())


def e_edit_first():
    b.step("Sketch 1", twice=True)
    h.check("E the first sketch opens", h.in_sketch() is not None)
    b.change_size(60, 80)
    b.button("Finish Sketch")


def e_longer():
    h.check("E the plate is 80 long, the letters are kept", b.near(b.volume(), 4800 + s["letters"], 0.1), b.volume())
    h.check("E nothing in error", not b.broken(), b.broken())
    b.undo()
    h.check("E Ctrl+Z after Finish Sketch: 60 again, and the tag is still in view",
            b.near(b.volume(), 3600 + s["letters"], 0.1) and b.in_view() == {"Body1"}, (b.volume(), b.in_view()))
    b.redo()
    s["volume"] = b.volume()


def f_delete():
    b.step("Extrude 1")
    b.key("delete")


def f_gone():
    h.check("F only the letters are left, nothing in error", b.near(b.volume(), s["letters"], 0.1) and not b.broken(),
            (b.volume(), b.broken()))
    b.undo()
    h.check("F Ctrl+Z: the plate is back", b.near(b.volume(), s["volume"]) and not b.broken(), (b.volume(), b.broken()))


def g_close_unsaved():
    b.close_front()
    h.wait_for(lambda: b.dialog() is not None, "the question before closing")
    h.check("G it asks before it closes", {"Save...", "Don't Save", "Cancel"} <= set(b.buttons()), sorted(b.buttons()))
    b.button("Cancel")
    h.check("G Cancel: still open", b.near(b.volume(), s["volume"]))
    b.save_as_new("name tag")


def g_more_then_close():
    b.step("Sketch 1", twice=True)
    b.change_size(80, 90)
    b.button("Finish Sketch")
    s["volume"] = b.volume()
    b.close_front()


g_more_then_close.done = lambda: "name_tag" not in App.listDocuments()
g_more_then_close.done_what = "the design closed"


def g_open_again():
    b.open_from_home("name tag")


def g_as_saved():
    h.check("G opened again with the work done after the last save", b.near(b.volume(), s["volume"]) and not b.broken(),
            (b.volume(), s["volume"], b.broken()))
    b.export_stl("name tag")
    h.shot("end")


h.run(
    "first_hours_name_tag",
    [a_wrong_plane, a_upright, b_right_plane, b_typed, c_digits, d_text, d_letters, e_edit_first, e_longer,
     f_delete, f_gone, g_close_unsaved, g_more_then_close, g_open_again, g_as_saved],
    paced_by="state",
)
