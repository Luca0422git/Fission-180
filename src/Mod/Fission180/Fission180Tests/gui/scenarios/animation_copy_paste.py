# SPDX-License-Identifier: LGPL-2.1-or-later
"""Actions and storyboards copied and pasted, an action's duration and distance typed, and the
storyboards of each configuration, with real input (report animation-depth).

A: the Lid's move (30 up in the first second) is copied with Ctrl+C and pasted with Ctrl+V at
   2 s (60 up at 3 s), then pasted reversed twice, at 4 s and at 5 s: home again. Undo takes one
   paste back.
B: pasted onto the Knob from the name of its row.
C: Edit Start/End: Duration 0.5 moves the end, Z Distance 10 changes the move.
   With its Trail Line on, Longer Trail Line 12 (or its blue arrow) pulls the line's end 12 on.
D: the storyboard copied from its tab; in the browser a double-click makes the other
   configuration active, whose storyboard is empty; Paste brings the copy there; back in the
   original its one storyboard shows."""

from PySide import QtCore

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

s = {}


def enter():
    from fission180 import configurations as conf

    conf.create(a.doc())
    s["second"] = conf.add_rows(a.doc(), 1)[0]
    s["names"] = ["Short", "Long"]
    for item, name in zip(conf.load(a.doc())["rows"], s["names"]):
        conf.rename_row(a.doc(), item["id"], name)
    a.enter()
    if a.ui_module().recording():
        h.ribbon("View")


def record():
    # (scripted: Transform Components has a scenario of its own)
    lid, knob = a.comp("Lid").Name, a.comp("Knob").Name

    def change(b):
        a.core().record_transform(b, lid, (0, 0, 30), (0, 0, 1), 0.0, (0, 0, 0), 1.0)
        a.core().record_transform(b, knob, (5, 0, 0), (0, 0, 1), 0.0, (0, 0, 0), 1.0)

    a.ui_module().edit("Transform Components", change)


record.done = lambda: len(a.actions()) == 2


def copy_paste():
    a.click_bar(a.actions("transform", "Lid")[0]["id"])
    w.key(a.canvas(), QtCore.Qt.Key_C, QtCore.Qt.ControlModifier)
    h.settle()
    h.check("A: the note says it", "copied" in a.note(), a.note())
    a.click_time(2.0)
    w.key(a.canvas(), QtCore.Qt.Key_V, QtCore.Qt.ControlModifier)


copy_paste.done = lambda: a.spans("transform", "Lid") == [(0.0, 1.0), (2.0, 3.0)]
copy_paste.done_what = "Ctrl+V pasted the move at 2 s"


def reversed_once():
    a.click_time(3.0)
    h.check("A: 60 up", a.shown("Lid") == (0.0, 0.0, 60.0), a.shown("Lid"))
    a.click_time(4.0)
    h.check(
        "A: Paste Reversed",
        a.right_click_bar(a.actions("transform", "Lid")[0]["id"], "Paste Reversed"),
    )


reversed_once.done = lambda: len(a.actions("transform", "Lid")) == 3


def reversed_twice():
    a.click_time(5.0)
    a.right_click_bar(a.actions("transform", "Lid")[0]["id"], "Paste Reversed")


reversed_twice.done = lambda: a.spans("transform", "Lid")[2:] == [(4.0, 5.0), (5.0, 6.0)]


def home():
    a.click_time(6.0)
    h.check("A: home again", a.shown("Lid") == (0.0, 0.0, 0.0), a.shown("Lid"))
    a.undo()


home.done = lambda: len(a.actions("transform", "Lid")) == 3
home.done_what = "Undo took one paste back"


def onto():
    a.click_time(1.0)
    c = a.canvas()
    at = QtCore.QPoint(20, int(c.row_y(a.comp("Knob").Name) + 10))
    h.check("B: on the Knob's name", w.right_click(c, at, "Paste onto Knob"))


onto.done = lambda: a.spans("transform", "Knob") == [(0.0, 1.0), (1.0, 2.0)]


def edit():
    a.click_time(2.0)
    h.check("B: 5 across and 30 up", a.shown("Knob") == (5.0, 0.0, 30.0), a.shown("Knob"))
    a.double_click_bar(a.actions("transform", "Knob")[1]["id"])


edit.done = lambda: a.panel() is not None


def typed():
    a.type_number("duration", "0.5")
    h.settle()
    h.check("C: the end follows", abs(a.field("end").value() - 1.5) < 1e-9, a.field("end").value())
    a.type_number("dz", "10")
    h.shot("C-edit")
    a.ok()


typed.done = a.panel_closed


def trail():
    act = a.actions("transform", "Knob")[1]["id"]

    def on(b):
        from fission180 import animation_core as core

        core.set_trail_line(b, act, True)

    s["act"] = act
    a.ui_module().edit("Trail Line", on)
    a.double_click_bar(act)


trail.done = lambda: a.panel() is not None


def trail_line():
    from fission180 import animation

    lines = animation.trail_lines(a.doc(), a.ui_module().board(a.doc()))
    return round((lines[0][-1] - lines[0][0]).Length, 6) if lines else None


def pull():
    p = a.panel()
    h.check("C: the line is as long as the move", trail_line() == 10.0, trail_line())
    h.check("C: a blue arrow at its end", p.arrow is not None)
    p._trail_dragged(7.0)
    h.check("C: the arrow fills in the field", abs(p.trail.value() - 7.0) < 1e-9, p.trail.value())
    a.type_number("trail", "12")
    h.settle()
    h.shot("C-trail")
    a.ok()


pull.done = a.panel_closed


def pulled():
    h.check("C: 12 longer", trail_line() == 22.0, trail_line())
    a.undo()


pulled.done = lambda: trail_line() == 10.0
pulled.done_what = "Undo: as long as the move again"


def stretch():
    c = a.canvas()
    w.key(c, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    h.settle()
    h.check("C: Ctrl+A takes all", len(c.selected) == len(a.actions()), c.selected)
    s["before"] = a.spans()
    last = a.actions("transform", "Lid")[-1]["id"]  # 4 to 5 s
    a.drag_bar(last, "end", 10.0)


stretch.done = lambda: a.spans("transform", "Lid")[-1] == (8.0, 10.0)
stretch.done_what = "all bars take twice the time"


def stretched():
    h.check("C: every one of them", a.spans() == [(2 * x, 2 * y) for x, y in s["before"]], a.spans())
    a.undo()


stretched.done = lambda: a.spans() == s["before"]
stretched.done_what = "one Undo puts all back"


def edited():
    h.check("C: 1 to 1.5 s", a.spans("transform", "Knob")[1] == (1.0, 1.5), a.spans())
    h.check("C: 10 up", a.shown("Knob") == (5.0, 0.0, 10.0), a.shown("Knob"))
    s["actions"] = len(a.actions())
    h.check("D: Copy on the tab", a.right_click_tab("Storyboard1", "Copy"))


def other():
    a.double_click_row(s["names"][1])


other.done = lambda: a.anim().owner(a.doc()) == s["second"]
other.done_what = "the other configuration is active"


def empty():
    h.check(
        "D: its storyboard is empty",
        a.actions() == [] and a.tabs() == ["Storyboard1"],
        (a.tabs(), a.actions()),
    )
    h.check(
        "D: drawn where the design has it",
        a.shown("Lid") in (None, (0.0, 0.0, 0.0)),
        a.shown("Lid"),
    )
    h.shot("D-empty")
    h.check("D: Paste on the tab", a.right_click_tab("Storyboard1", "Paste"))


empty.done = lambda: len(a.actions()) == s["actions"]
empty.done_what = "the storyboard was pasted into this configuration"


def back():
    a.double_click_row(s["names"][0])


back.done = lambda: a.anim().owner(a.doc()) == ""


def end():
    h.check("D: the original has its one storyboard", a.tabs() == ["Storyboard1"], a.tabs())
    h.check("D: with its actions", len(a.actions()) == s["actions"], len(a.actions()))
    a.leave()
    h.check("D: Design shows everything at home", a.view_at_home())


h.run(
    "animation_copy_paste",
    [
        a.new_assembly(),
        enter,
        record,
        copy_paste,
        reversed_once,
        reversed_twice,
        home,
        onto,
        edit,
        typed,
        trail,
        pull,
        pulled,
        stretch,
        stretched,
        edited,
        other,
        empty,
        back,
        end,
    ],
    paced_by="state",
)
