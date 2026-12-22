# SPDX-License-Identifier: LGPL-2.1-or-later
"""The preview follows a number typed in the box beside an arrow, real mouse and keyboard (Fusion's
does; it waited for Enter, and the dialog's own field said 0 meanwhile).

A  Extrude: "2", then "25": the preview is 2, then 25 high; the box keeps what is typed and the
   keyboard; Esc drops all of it.
B  Extrude 25, then a Fillet of "3": the round shows before Enter; Enter takes it. A formula half
   typed ("3 +") changes nothing and says nothing.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h

b.beginner()


def box():
    return b.panel().typing_box()


def a_sketch():
    b.start("live")
    b.new_design()
    b.plane("XY")
    e.menu("CREATE", "Center Rectangle")
    b.at(0, 0)
    h.settle()
    b.type_text("40\t40\n")
    h.settle()
    b.end_tool()
    b.finish()
    e.from_above()


def a_live():
    b.key("e")
    h.settle()
    for text, high in (("2", 2), ("5", 25)):
        b.type_text(text)
        h.wait_for(lambda: b.near(b.volume(), 1600 * high, 0.01), "the preview of %s" % high)
        h.check("A %s high while it is typed" % high, b.near(b.volume(), 1600 * high, 0.01), b.volume())
    h.check("A the box still has it", box().text() == "25" and box().hasFocus() and box().edited, box().text())
    b.key("escape")
    h.settle()
    h.check("A Esc: nothing made", b.panel() is None and not b.solids(), b.solids())


def b_fillet():
    b.key("e")
    h.settle()
    b.finish_with("25")
    b.key("f")
    h.settle()
    b.on_part(20, -20, 12)
    h.settle()
    b.type_text("3")
    want = 40000 - (4 - math.pi) * 9 / 4 * 25
    h.wait_for(lambda: b.near(b.volume(), want, 0.01), "the round to show before Enter")
    h.check("B the round shows", b.near(b.volume(), want, 0.01), (b.volume(), want))
    b.type_text(" +")
    h.settle()
    h.check("B half a formula changes nothing", b.near(b.volume(), want, 0.01) and "⚠" not in b.said(), b.said())
    b.type_text(" 1\n")
    h.wait_for(lambda: b.panel() is None, "Enter to take it")
    want = 40000 - (4 - math.pi) * 16 / 4 * 25
    h.check("B 3 + 1", b.near(b.volume(), want, 0.01), (b.volume(), want))
    b.say_nothing_wrong("B")


h.run("value_box_live", [a_sketch, a_live, b_fillet], paced_by="state")
