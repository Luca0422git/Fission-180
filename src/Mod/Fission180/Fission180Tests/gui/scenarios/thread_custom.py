# SPDX-License-Identifier: LGPL-2.1-or-later
"""A thread of no standard in the Thread dialog (real input): the boss of a box, Thread Type "Custom", a pitch of one's
own and a groove of one's own, OK; the same thread edited again shows them, and a pitch that is too fine says why.

By hand: a groove w wide at radius r takes 2 pi / pitch * integral(r w(r) dr) away from every mm of the boss."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps as hs
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import timeline_input as ti

V = App.Vector
R, HEIGHT = 5.0, 12.0
BOSS = hs.BOX + math.pi * R * R * HEIGHT
SIDE = V(20 + R * math.cos(math.radians(-50)), 15 + R * math.sin(math.radians(-50)), 19)


def removed(pitch, depth, root, half):
    slope, low = math.tan(math.radians(half)), R - depth

    def moment(r):
        return (root - 2 * slope * low) * r * r / 2 + 2 * slope * r**3 / 3

    return HEIGHT * 2 * math.pi / pitch * (moment(R) - moment(low))


def panel():
    return hs.thread_panel()


def open_thread():
    h.check("the boss is there", hs.close(h.solid_volume(), BOSS), h.solid_volume())
    Gui.Selection.clearSelection()
    si.menu_item("CREATE", "Thread")


def click():
    h.fit()
    h.click(SIDE)


def custom():
    p = panel()
    h.check("the boss is picked", p is not None and p.target is not None, hs.message(p))
    h.check("a standard thread shows no pitch box", not p.custom["pitch"].widget.isVisible() and p.size.isVisible())
    b.choose(p.standard, "Custom")


def modeled():
    p = panel()
    h.check("Custom asks for a pitch, not for a size", p.custom["pitch"].widget.isVisible() and not p.size.isVisible())
    h.check("the pitch begins as a metric one of this size", abs(p.custom["pitch"].value() - 1.5) < 1e-9, p.custom["pitch"].value())
    hs.click_checkbox(p.modeled)


def pitch():
    ui.type_into(panel().custom["pitch"].widget, "3")


def metric():
    expect = BOSS - removed(3, 5 / 8 * math.sqrt(3) / 2 * 3, 3 / 4, 30)
    h.check("a metric groove of pitch 3", hs.close(h.solid_volume(), expect, 2e-5), (h.solid_volume(), expect))
    ui.type_into(panel().custom["groove_depth"].widget, "1.2")


def angle():
    ui.type_into(panel().custom["groove_angle"].widget, "40")


def root():
    ui.type_into(panel().custom["groove_root"].widget, "0.8")


def fine():
    ui.type_into(panel().custom["pitch"].widget, "1.5")


def told():
    h.check("a pitch too fine for the groove says why", "next turn" in hs.message(panel()), hs.message(panel()))
    ui.type_into(panel().custom["pitch"].widget, "3")


def ok():
    h.shot("custom")
    h.task_button("OK")


def done():
    expect = BOSS - removed(3, 1.2, 0.8, 20)
    h.check("the groove that was typed", hs.close(h.solid_volume(), expect, 2e-5), (h.solid_volume(), expect))
    h.check("closed, one step", not Gui.Control.activeDialog() and len(hs.threads()) == 1)
    b.timeline_double_click("Thread 1", click_first=True)


def again():
    p = panel()
    h.check("it opens as Custom", p is not None and p.editing and p.standard.currentText() == "Custom")
    got = [round(f.value(), 6) for f in p.custom.values()]
    h.check("with its numbers", got == [3.0, 1.2, 40.0, 0.8], got)
    h.task_button("Cancel")


def end():
    h.check("the thread stands", not Gui.Control.activeDialog() and hs.threads()[0].Standard == "custom")
    hs.no_popups("a custom thread")


h.run(
    "thread_custom",
    ti.watched(
        b.box_steps("ThreadCustom")
        + hs.make_boss("boss", radius=R, height=HEIGHT, at=(20.0, 15.0))
        + [open_thread, click, custom, modeled, pitch, metric, angle, root, fine, told, ok, done, again, end]
    ),
    paced_by="state",
)
