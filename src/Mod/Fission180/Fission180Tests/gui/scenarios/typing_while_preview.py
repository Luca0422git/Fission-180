# SPDX-License-Identifier: LGPL-2.1-or-later
"""Digits typed while a preview is being computed are not lost, real mouse and keyboard.

FreeCAD reads the keyboard between the steps of a recompute and throws the keys away (its progress
bar, Gui/ProgressBar.cpp). On a part that takes a moment "105" typed as a distance became 15, without
a word, and OK made it (found by the fan duct exercise, 2026-12-22). preview.keys_wait().

A sketch of 40 x 40, Extrude. A slow part makes each preview take 0.7 s; "1" is typed, and "0" and
"5" are pressed on the X server's keyboard while its preview runs. Then 25 the
same way, its Enter pressed during the preview too. B: the same for any other recompute while a sketch is open
(recompute_keys.py): the size of a circle.
"""

import FreeCAD as App

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import drag_input as d
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import x_input as x

b.beginner()
s = b.s


def pressed_now(text):
    """The keys go down and up at the X server; nothing here lets the program read them."""
    for ch in text:
        for name, down in b._strokes_of(ch):
            code = x._x11.XKeysymToKeycode(x._display, x.KEYS.get(name) or x._x11.XStringToKeysym(name.encode()))
            x._xtst.XTestFakeKeyEvent(x._display, code, 1 if down else 0, 0)
    x._x11.XSync(x._display, 0)


def typed_during_preview(first, rest):
    """`first`, and `rest` from inside the recompute of the preview it starts."""
    s["during"] = None

    def hook():
        s["during"] = d.recomputing()
        pressed_now(rest)

    d.SLOW.update(on=True, hook=hook, hook_error=None)
    b.type_text(first)
    h.wait_for(lambda: s["during"] is not None and not d.recomputing(), "the slow preview")
    h.settle()
    d.SLOW.update(on=False, hook=None)
    h.check("%r pressed while the preview was computed" % rest, s["during"] and not d.SLOW["hook_error"],
            (s["during"], d.SLOW["hook_error"]))


def a_sketch():
    b.start("typing")
    b.new_design()
    b.plane("XY")
    e.menu("CREATE", "Center Rectangle")
    b.at(0, 0)
    h.settle()
    b.type_text("40\t40\n")
    h.settle()
    b.end_tool()
    b.finish()
    d.add_slow_part()


def a_distance():
    b.key("e")
    h.settle()
    b.click_widget(e.row("Distance"))
    b.key("a", "ctrl")
    typed_during_preview("1", "05")
    h.check("the distance is 105", b.near(b.panel().distance.value(), 105), b.panel().distance.value())


def a_enter():
    b.key("a", "ctrl")
    typed_during_preview("2", "5\n")
    h.wait_for(lambda: b.panel() is None, "Enter to be taken too: %s" % b.said())


def a_right():
    h.check("the part is 25 high", b.near(b.volume(), 40 * 40 * 25, 0.01), b.solids())
    b.say_nothing_wrong("A")


def b_other():
    """Any recompute while a sketch is open (a tool's own, a formula's), not only a preview's."""
    b.plane("XY")
    b.key("c")
    h.settle()
    b.at(50, 0)
    h.settle()
    App.ActiveDocument.getObject("SlowPart").touch()

    def hook():
        s["during"] = d.recomputing()
        pressed_now("20")

    s["during"] = None
    d.SLOW.update(on=True, hook=hook, hook_error=None)
    App.ActiveDocument.recompute()
    d.SLOW.update(on=False, hook=None)
    h.settle()
    h.check("B 20 pressed during a recompute of the open sketch", s["during"], d.SLOW["hook_error"])
    b.type_text("\n")
    h.settle()
    b.end_tool()
    h.check("B the circle tool took it", [round(g.Radius, 3) for _i, g in si.circles(h.in_sketch())] == [10.0],
            si.circles(h.in_sketch()))
    b.finish()
    group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    h.check("B FreeCAD's own setting is as before", group.GetBool("CanAbortRecompute", True))


h.run("typing_while_preview", [a_sketch, a_distance, a_enter, a_right, b_other], paced_by="state")
