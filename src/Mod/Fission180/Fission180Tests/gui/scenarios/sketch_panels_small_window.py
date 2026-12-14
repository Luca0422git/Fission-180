# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch panel's OK / Cancel stay in sight on a phone-sized window (phone pass, 2026-12-14).

The panels Fission 180 opens inside a sketch sit in the Tasks panel's scroll area with their
buttons at their bottom: on the phone (1528 x 686 Qt pixels) sketch Text's OK was at y 654
with the panel area ending at 614 (the panel 793 px tall in a 311 px area), Rectangular
Pattern's at y 620. A command dialog keeps its OK / Cancel above the scroll area (FreeCAD's
TaskView), so they show however long it is; the sketch panels now do the same
(fission180/sketch_panel_buttons.py). Real input, the window at the phone's size:

1. A new design, the window 1528 x 686; Create Sketch on XY (its square); a rectangle in it
   (by script: the panels are under test).
2. For each sketch panel with buttons of its own (CREATE > Text, Rectangular Pattern,
   Circular Pattern, Mirror, Project to Surface; MODIFY > Fillet, Chamfer, Offset, Sketch
   Scale, Move/Copy; I: Measure): opened from the ribbon's menu; every one of its buttons
   (OK, Cancel, Next, Close) is in sight: on the window, not cut off, and the widget a click
   there reaches; above the Tasks panel's scroll area. The Text panel is taller than the area
   it scrolls in (the case that hid its OK). Its Cancel (Measure: Close) clicked: the panel
   and its buttons are gone.
3. The window gets its size back.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as wi

PHONE = (1528, 686)  # the phone's window in Qt pixels (Luca's Moto G, flat mode)
BUTTONS = ("OK", "Cancel", "Next", "Close")
# (ribbon group or None for a key, menu entry or key, the panel's object name)
PANELS = [
    ("CREATE", "Text", "Fission180TextPanel"),
    ("CREATE", "Rectangular Pattern", "Fission180SketchPatternPanel"),
    ("CREATE", "Circular Pattern", "Fission180SketchPatternPanel"),
    ("CREATE", "Mirror", "Fission180MirrorPanel"),
    ("CREATE", "Project to Surface", "Fission180ProjectToSurface"),
    ("MODIFY", "Fillet", "Fission180SketchFilletPanel"),
    ("MODIFY", "Chamfer", "Fission180SketchChamferPanel"),
    ("MODIFY", "Offset", "Fission180OffsetPanel"),
    ("MODIFY", "Sketch Scale", "Fission180SketchScalePanel"),
    ("MODIFY", "Move/Copy", "Fission180SketchMovePanel"),
    (None, "i", "Fission180MeasureInSketch"),
]
s = {}


def panel(name):
    for widget in Gui.getMainWindow().findChildren(QtWidgets.QFrame, name):
        if widget.isVisible():
            return widget
    return None


def buttons_of(frame):
    """The panel's own buttons (OK, Cancel...), wherever they are: in it or floated above."""
    from fission180 import sketch_panel_buttons

    row = sketch_panel_buttons.row_of(frame)
    found = frame.findChildren(QtWidgets.QPushButton)
    found += row.findChildren(QtWidgets.QPushButton) if row is not None else []
    return [b for b in found if b.text().replace("&", "").strip() in BUTTONS]


def out_of_sight(button):
    """Why a person cannot see or click `button`, or "" when they can."""
    name = button.text().replace("&", "")
    if not button.isVisible():
        return "%s not shown" % name
    main = Gui.getMainWindow()
    window = QtCore.QRect(main.mapToGlobal(QtCore.QPoint(0, 0)), main.size())
    rect = QtCore.QRect(button.mapToGlobal(QtCore.QPoint(0, 0)), button.size())
    if not window.contains(rect):
        return "%s off the window (at %d, %d; the window ends at %d)" % (
            name, rect.x(), rect.y(), window.bottom())
    if button.visibleRegion().boundingRect() != button.rect():
        return "%s cut off: %s of %s shows (at y %d)" % (
            name, button.visibleRegion().boundingRect(), button.rect(), rect.y())
    under = QtWidgets.QApplication.widgetAt(rect.center())
    if under is not button:
        return "%s covered by %s (at y %d)" % (
            name, under.metaObject().className() if under is not None else None, rect.y())
    return ""


def scroll_area(frame):
    parent = frame.parentWidget()
    while parent is not None and not isinstance(parent, QtWidgets.QScrollArea):
        parent = parent.parentWidget()
    return parent


# -- 1. the window at the phone's size, a sketch open ---------------------------------------------
def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("PanelsSmall")
    main = Gui.getMainWindow()
    s["geometry"] = main.geometry()
    s["maximized"] = main.isMaximized()
    main.showNormal()
    main.resize(*PHONE)


new_design.done = lambda: (Gui.getMainWindow().width(), Gui.getMainWindow().height()) == PHONE
new_design.done_what = "the window at the phone's size"


def create_sketch():
    h.fit()
    h.ribbon("Create Sketch")


def pick_xy():
    pl.click_square("XY_Plane")


pick_xy.done = lambda: h.in_sketch() is not None
pick_xy.done_what = "the sketch to open"


def rectangle():
    sketch = h.in_sketch()
    h.draw_rectangle(sketch, -20, -15, 20, 15)
    App.ActiveDocument.recompute()
    h.view().viewTop()
    h.view().fitAll()


# -- 2. each panel --------------------------------------------------------------------------------
def panel_steps(group, entry, name):
    tag = entry if group is not None else "Measure"

    def open_panel():
        if group is None:
            h.press(entry)
        else:
            si.menu_item(group, entry)

    open_panel.done = lambda: panel(name) is not None
    open_panel.done_what = "the %s panel" % tag

    def in_sight():
        frame = panel(name)
        found = buttons_of(frame)
        h.check("%s: its buttons are there" % tag, len(found) >= 1, [b.text() for b in found])
        bad = [why for why in (out_of_sight(b) for b in found) if why]
        h.check("%s: every button in sight on the phone-sized window" % tag, not bad, bad)
        area = scroll_area(frame)
        if area is not None:
            top = area.mapToGlobal(QtCore.QPoint(0, 0)).y()
            below = [b.text() for b in found if b.mapToGlobal(QtCore.QPoint(0, 0)).y() >= top]
            h.check("%s: ... above the Tasks panel's scroll area" % tag, not below, (below, top))
        if entry == "Text" and area is not None:
            h.check(
                "Text: the panel is taller than the area it scrolls in (the case that hid OK)",
                frame.geometry().height() > area.viewport().height(),
                (frame.geometry().height(), area.viewport().height()),
            )
        h.shot("panel-" + tag.replace(" ", "_").replace("/", "_"))

    def cancel():
        frame = panel(name)
        wanted = "Close" if group is None else "Cancel"
        found = [b for b in buttons_of(frame) if b.text().replace("&", "") == wanted]
        if h.check("%s: a %s button" % (tag, wanted), bool(found)):
            s["closing"] = found[0]
            wi.click(found[0])

    def closed():
        if panel(name) is not None:
            return False
        try:
            return not s["closing"].isVisible()
        except RuntimeError:
            return True  # (deleted with its panel)

    cancel.done = closed
    cancel.done_what = "the %s panel and its buttons to go" % tag

    steps = [open_panel, in_sight, cancel]
    for step in steps:
        step.__name__ = "%s_%s" % (step.__name__, tag.replace(" ", "_").replace("/", "_"))
    return steps


# -- 3. the window's size back --------------------------------------------------------------------
def restore():
    # (by hand: without a window manager, "maximize" alone does not give the size back)
    main = Gui.getMainWindow()
    main.setGeometry(s["geometry"])
    if s["maximized"]:
        main.showMaximized()


restore.done = lambda: Gui.getMainWindow().width() > PHONE[0]
restore.done_what = "the window at its size again"


steps = [new_design, create_sketch, pick_xy, rectangle]
for _group, _entry, _name in PANELS:
    steps += panel_steps(_group, _entry, _name)
h.run("sketch_panels_small_window", steps + [restore], paced_by="state")
