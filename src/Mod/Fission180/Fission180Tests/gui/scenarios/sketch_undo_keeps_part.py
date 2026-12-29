# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ctrl+Z after Finish Sketch leaves the part in view (hunt of 2026-12-21, first-hours). Real
mouse and keyboard.

A plate (60 x 20 x 5). Its sketch opened from the timeline, 60 becomes 80, Finish Sketch.
A  Ctrl+Z: 60 again and the plate in view (FreeCAD kept "show the part again" inside the undo
   step it makes as a sketch closes: the plate vanished, its eye closed in the browser).
B  Ctrl+Y, Ctrl+Z, Ctrl+Y, Ctrl+Z: in view every time.
F  A rectangle drawn in that sketch with FreeCAD's own tool, Finish Sketch, Ctrl+Z, Ctrl+Y, Ctrl+Z: the
   sketch follows, and nothing is computed for it (the tool solves the sketch after its undo step is
   closed: everything on the sketch was built again, 2026-12-29).
C  A second body made after it, the first sketch edited again: both bodies in view after Ctrl+Z.
D  The plate hidden with its eye first: the edit and its Ctrl+Z leave it hidden.
E  A sketch nothing uses yet: Ctrl+Z after Finish Sketch takes the shape back, the sketch stays
   in the design and its eye open; Ctrl+Y brings the shape back in view.
"""

import FreeCAD as App

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h

b.beginner()


def plate():
    b.start("undo-keeps-part")
    b.new_design()
    b.plane("XY")
    b.key("r")
    h.settle()
    b.at(-30, -10)
    h.settle()
    b.type_text("60\t20\n")
    h.settle()
    b.button("Finish Sketch")
    b.key("e")
    h.settle()
    b.finish_with("5")


def edit(old, new):
    b.step("Sketch 1", twice=True)
    b.change_size(old, new)
    b.button("Finish Sketch")
    h.settle()


def a_edit():
    edit(60, 80)


def a_undo():
    h.check("A 80 long", b.near(b.volume(), 8000) and b.in_view() == {"Body1"}, (b.volume(), b.in_view()))
    b.undo()
    h.check("A Ctrl+Z: 60 long and in view", b.near(b.volume(), 6000) and b.in_view() == {"Body1"},
            (b.volume(), b.in_view()))


def b_again():
    for i in range(2):
        b.redo()
        h.check("B Ctrl+Y %d" % (i + 1), b.near(b.volume(), 8000) and b.in_view() == {"Body1"},
                (b.volume(), b.in_view()))
        b.undo()
        h.check("B Ctrl+Z %d" % (i + 1), b.near(b.volume(), 6000) and b.in_view() == {"Body1"},
                (b.volume(), b.in_view()))


class Computed:
    names = []

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def f_draw():
    b.step("Sketch 1", twice=True)
    h.settle()
    b.key("r")
    h.settle()
    b.at(-10, -5)
    h.settle()
    b.at(5, 4)
    h.settle()
    b.button("Finish Sketch")
    h.settle()


def _lines():
    return App.ActiveDocument.getObject("Sketch").GeometryCount


def _made():
    """The size of every shape in the design."""
    out = {}
    for obj in App.ActiveDocument.Objects:
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull():
            out[obj.Name] = (round(shape.Volume, 6), round(shape.Length, 6), len(shape.Faces))
    return out


def f_undo():
    drawn = _lines()  # (how many lines depends on what the clicks snapped to)
    h.check("F the rectangle is drawn", drawn > 4, drawn)
    watch, made = Computed(), {drawn: _made()}
    App.addDocumentObserver(watch)
    try:
        for what, act, lines in (("Ctrl+Z", b.undo, 4), ("Ctrl+Y", b.redo, drawn), ("Ctrl+Z again", b.undo, 4)):
            del Computed.names[:]
            act()
            h.check("F %s: the sketch follows" % what, _lines() == lines, _lines())
            h.check("F %s: nothing is computed" % what, not Computed.names, Computed.names)
            h.check("F %s: as it was" % what, _made() == made.setdefault(lines, _made()), (_made(), made[lines]))
    finally:
        App.removeDocumentObserver(watch)
    for obj in App.ActiveDocument.Objects:
        obj.touch()
    App.ActiveDocument.recompute()
    h.check("F computed again, everything is the same", _made() == made[4], (_made(), made[4]))


def c_second_body():
    b.plane("XY")
    b.key("c")
    h.settle()
    b.at(60, 0)
    h.settle()
    b.type_text("20\n")
    h.settle()
    b.button("Finish Sketch")
    b.key("e")
    h.settle()
    b.choice("New Body")
    b.finish_with("7")


def c_edit():
    h.check("C two bodies", b.in_view() == {"Body1", "Body2"}, b.in_view())
    edit(60, 70)
    b.undo()
    h.check("C Ctrl+Z: both in view", b.in_view() == {"Body1", "Body2"}, b.in_view())


def d_hidden():
    from fission180 import body_visibility

    body_visibility.show_body(App.ActiveDocument.getObject("Body"), False)  # (as its eye does)
    h.settle()
    edit(60, 70)
    b.undo()
    h.check("D the plate hidden before stays hidden", b.in_view() == {"Body2"}, b.in_view())


def e_fresh():
    b.new_design()
    b.plane("XY")
    b.key("c")
    h.settle()
    b.at(0, 0)
    h.settle()
    b.type_text("20\n")
    h.settle()
    b.button("Finish Sketch")


def e_undo():
    sketch = App.ActiveDocument.getObject("Sketch")
    b.undo()
    h.check("E the shape is gone, the sketch is still there and shown",
            sketch.GeometryCount == 0 and sketch.ViewObject.Visibility, (sketch.GeometryCount, b.titles()))
    b.redo()
    h.check("E Ctrl+Y: the shape is back in view", sketch.GeometryCount == 1 and sketch.ViewObject.Visibility,
            (sketch.GeometryCount, sketch.ViewObject.Visibility))


h.run(
    "sketch_undo_keeps_part",
    [plate, a_edit, a_undo, b_again, f_draw, f_undo, c_second_body, c_edit, d_hidden, e_fresh, e_undo],
    paced_by="state",
)
