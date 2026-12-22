# SPDX-License-Identifier: LGPL-2.1-or-later
"""Helpers of the ten exercises people learn Fusion with (scenarios/replay_solid_*): the open
dialog used by the words it shows, on top of beginner_input (the X server's own mouse and
keyboard). Not a scenario itself."""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import x_input as x


def _forms():
    form = getattr(b.panel(), "form", None)
    return [f for f in (form if isinstance(form, (list, tuple)) else [form]) if f is not None]


def row(label, number=1):
    """The button, field, list or tick box that stands beside these words in the open dialog
    (`number` 2: the second row with these words, from the top)."""
    rows = []
    for form in _forms():
        for words in form.findChildren(QtWidgets.QLabel):
            if words.isVisible() and words.text().rstrip(":") == label:
                rows.append((words.mapTo(form, words.rect().center()), form))
    rows.sort(key=lambda r: r[0].y())
    if len(rows) >= number:
        at, form = rows[number - 1]
        best = None
        kinds = (QtWidgets.QAbstractButton, QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox, QtWidgets.QLineEdit)
        for w in form.findChildren(QtWidgets.QWidget):
            if not isinstance(w, kinds) or not w.isVisible():
                continue
            if isinstance(w.parentWidget(), (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox)):
                continue
            p = w.mapTo(form, w.rect().center())
            if p.x() > at.x() and abs(p.y() - at.y()) < 14 and (best is None or p.x() < best[0]):
                best = (p.x(), w)
        if best is not None:
            return best[1]
    h.check("the dialog has a row %r" % label, False, b.said())
    return None


def pick(label, number=1):
    """Click the selection box of this row ("Axis"): the next clicks in the view are for it."""
    w = row(label, number)
    if w is not None:
        b.click_widget(w)
        h.settle()


def value(label, text, number=1):
    """Type over the number of this row (Tab ends it)."""
    w = row(label, number)
    if w is not None:
        b.field(w, text + "\t")
        h.settle()


def choose(label, text, number=1):
    w = row(label, number)
    if w is not None:
        if w.findText(text) < 0:
            h.check("%s offers %r" % (label, text), False, [w.itemText(i) for i in range(w.count())])
            return
        di.choose(w, text)
        h.settle()


def tick(words, on=True):
    """The tick box with these words (or beside them)."""
    for form in _forms():
        for box in form.findChildren(QtWidgets.QCheckBox):
            if box.isVisible() and box.text().replace("&", "") == words:
                if box.isChecked() != on:
                    b.click_widget(box, QtCore.QPoint(8, box.height() // 2))
                    h.settle()
                return
    box = row(words)
    if box is not None and box.isChecked() != on:
        b.click_widget(box, QtCore.QPoint(8, box.height() // 2))
        h.settle()


def ok():
    """The dialog's OK, and wait until it has gone."""
    b.button("OK")
    h.wait_for(lambda: b.panel() is None, "the dialog to close after OK: %s" % b.said())
    h.settle()


def menu(group, label):
    si.menu_item(group, label)
    h.settle()


def sketch_on(px, py, pz):
    """Create Sketch and a click on this spot of the part."""
    h.view_still()
    b.ribbon("Create Sketch")
    h.settle()
    b.on_part(px, py, pz)
    h.settle()
    h.check("a sketch is open", h.in_sketch() is not None, b.said())
    h.view_still()


def circle(px, py, diameter):
    """C, the centre, the diameter typed, Enter; the tool ended."""
    b.key("c")
    h.settle()
    b.at(px, py)
    h.settle()
    b.type_text("%g\n" % diameter)
    h.settle()
    made = [g for _i, g in si.circles(h.in_sketch()) if b.near(g.Radius, diameter / 2.0, 1e-3)]
    h.check("a circle of %g is drawn" % diameter, made, (b.said(), si.circles(h.in_sketch())))
    b.end_tool()


def dimension(first, second, text_at, size):
    """D, one or two clicks on the sketch, where the text goes, the size typed."""
    b.key("d")
    h.settle()
    b.at(*first)
    h.settle()
    if second is not None:
        b.at(*second)
        h.settle()
    b.at(*text_at)
    h.settle()
    b.type_text("%s\n" % size)
    h.settle()
    b.end_tool()


def zoom_out(*spots):
    """The wheel until these spots of the open sketch (mm) are free in the view."""
    sk = h.in_sketch()
    for px, py in spots:
        b.bring_out(sk.getGlobalPlacement().multVec(b.V(px, py, 0)))


def box():
    """The exact box round every body together."""
    whole = App.BoundBox()
    for _label, _volume, one in b.solids():
        whole.add(one)
    return whole


def type_over(text):
    """Typed with the mouse over the 3D view, as a person does right after a pick."""
    b.type_text(text)
    h.settle()


def section(role):
    """INSPECT > Section Analysis, a click on this origin plane's square, OK."""
    from Fission180Tests.gui import plane_input as pl

    b.ribbon("Section Analysis")
    h.settle()
    point = pl.square_point(role + "_Plane")
    if h.check("the %s square shows" % role, point is not None):
        x.click(h.screen_point(point))
        h.settle()


def kept_by_section():
    """The volume that stays in view with the open or first Section Analysis."""
    from fission180 import section as cut

    found = cut.sections(App.ActiveDocument)
    if not found:
        return None
    return sum(cut.kept_volume(o.Shape, found[0].CutPlacement) for o in _bodies())


def _bodies():
    return [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body" and not o.Shape.isNull()]


def save_close_open(name):
    """Ctrl+S, the name, the tab closed; the next step opens it from Home."""
    b.save_as_new(name)
    b.close_front()
    b.open_from_home(name)


def back_and_on(times):
    """Ctrl+Z and Ctrl+Y as often: the same part, nothing in error on the way."""
    before, shown = b.volume(), b.in_view()
    b.undo(times)
    h.check("%d steps back: nothing in error" % times, not b.broken(), b.broken())
    b.redo(times)
    h.check("%d steps on: the same part" % times, b.near(b.volume(), before, 0.01) and b.in_view() == shown,
            (b.volume(), before, b.in_view(), shown))


def round_edge(radius, z, cx=0.0, cy=0.0, angle=-0.8, up=1):
    """Click a level round edge on the side that faces the viewer. (`up`: pixels. The circle is
    drawn in short straight pieces, a little inside itself.)"""
    spot = h.screen_point(b.V(cx + radius * math.cos(angle), cy + radius * math.sin(angle), z))
    spot.setY(spot.y() - up)
    x.click(spot)
    h.settle()


def edit(title):
    """Double-click a step in the timeline, and wait until its dialog or sketch is there."""
    b.step(title, twice=True)
    h.settle()
    h.view_still()


def fit():
    """F6, once the view has come to rest (Finish Sketch turns it back a moment later), and until
    it rests again: a spot of the part is then where the click goes."""
    h.view_still()
    b.key("f6")
    h.settle()
    h.view_still()


def from_below():
    """The part seen from below, at the front right corner (the ViewCube's lower corner)."""
    h.view_still()
    look = b.V(-1, 1, 1).normalize()
    right = look.cross(b.V(0, 0, 1)).normalize()
    h.view().setCameraOrientation(App.Rotation(right, right.cross(look), look * -1, "ZXY"))
    fit()


def from_above():
    """The home view, everything in it."""
    h.view_still()
    h.view().viewIsometric()
    fit()


def eye(label):
    """A click on the eye of this row of the browser."""
    from Fission180Tests.gui import timeline_input as ti

    h.check("the browser has %s" % label, ti.click_eye(label))
    h.settle()


def smaller(clear):
    """The wheel, over the middle of the view, until this spot of the part (global mm) lies left
    of where a dialog opens."""
    gl = h.gl_widget()
    middle = QtCore.QPoint(gl.width() // 3, gl.height() // 2)
    for _i in range(12):
        if h.screen_point(b.V(*clear)).x() < gl.width() * 0.7:
            return
        x.wheel(-1, middle)
        h.settle()
    h.check("the wheel makes the part smaller", False, h.screen_point(b.V(*clear)))


def from_behind():
    """The part seen from above, at the back left corner (the ViewCube's corner there)."""
    h.view_still()
    look = b.V(1, -1, -1).normalize()
    right = look.cross(b.V(0, 0, 1)).normalize()
    h.view().setCameraOrientation(App.Rotation(right, right.cross(look), look * -1, "ZXY"))
    fit()


def parameter(name, text):
    """In Change Parameters: the Expression cell of this parameter double-clicked, typed over,
    Enter."""
    from fission180 import parameters_ui
    from Fission180Tests.gui import widget_input as w

    table = parameters_ui.ParametersDialog.last.user
    rows = [r for r in range(table.rowCount()) if table.item(r, 0).data(QtCore.Qt.UserRole) == name]
    if not h.check("%s is in the table" % name, rows):
        return
    w.double_click(table.viewport(), table.visualItemRect(table.item(rows[0], 2)).center())
    h.settle()
    b.key("a", "ctrl")
    b.type_text("%s\n" % text)
    h.settle()


def on_edge(px, py, pz, right=0, down=0):
    """Click an edge at this spot of the part (`right`, `down`: pixels beside it)."""
    spot = h.screen_point(b.V(px, py, pz))
    x.click(QtCore.QPoint(spot.x() + right, spot.y() + down))
    h.settle()
