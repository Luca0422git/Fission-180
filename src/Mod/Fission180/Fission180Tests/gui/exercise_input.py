# SPDX-License-Identifier: LGPL-2.1-or-later
"""Helpers of the ten exercises people learn Fusion with (scenarios/replay_solid_*): the open
dialog used by the words it shows, on top of beginner_input (the X server's own mouse and
keyboard). Not a scenario itself."""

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


def row(label):
    """The button, field, list or tick box that stands beside these words in the open dialog."""
    for form in _forms():
        for words in form.findChildren(QtWidgets.QLabel):
            if not words.isVisible() or words.text().rstrip(":") != label:
                continue
            at = words.mapTo(form, words.rect().center())
            best = None
            kinds = (QtWidgets.QAbstractButton, QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox, QtWidgets.QLineEdit)
            for w in form.findChildren(QtWidgets.QWidget):
                if not isinstance(w, kinds) or not w.isVisible():
                    continue
                if isinstance(w.parentWidget(), (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox)):
                    continue
                p = w.mapTo(form, w.rect().center())
                if p.x() > at.x() and abs(p.y() - at.y()) < 14:
                    if best is None or p.x() < best[0]:
                        best = (p.x(), w)
            if best is not None:
                return best[1]
    h.check("the dialog has a row %r" % label, False, b.said())
    return None


def pick(label):
    """Click the selection box of this row ("Axis"): the next clicks in the view are for it."""
    w = row(label)
    if w is not None:
        b.click_widget(w)
        h.settle()


def value(label, text):
    """Type over the number of this row (Tab ends it)."""
    w = row(label)
    if w is not None:
        b.field(w, text + "\t")
        h.settle()


def choose(label, text):
    w = row(label)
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
    b.ribbon("Create Sketch")
    h.settle()
    b.on_part(px, py, pz)
    h.settle()
    h.check("a sketch is open", h.in_sketch() is not None, b.said())


def circle(px, py, diameter):
    """C, the centre, the diameter typed, Enter; the tool ended."""
    b.key("c")
    h.settle()
    b.at(px, py)
    h.settle()
    b.type_text("%g\n" % diameter)
    h.settle()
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


def change_parameter(name, text):
    """MODIFY > Change Parameters, the Expression of the row with this name typed over, OK."""
    from fission180 import parameters_ui

    menu("MODIFY", "Change Parameters")
    dialog = parameters_ui.ParametersDialog.last
    h.wait_for(lambda: dialog is not None and dialog.isVisible(), "Change Parameters")
    return dialog, name, text
