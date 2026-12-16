# SPDX-License-Identifier: LGPL-2.1-or-later
"""The OK / Cancel of a panel inside an open sketch stay in sight, as a command dialog's do.

A command dialog (Appearance, Physical Material, Gear, Measure...) has its OK / Cancel above
the Tasks panel's scroll area: FreeCAD's TaskView keeps a dialog's button box (its
TaskEditControl) out of the scroll area, so they show however long the dialog is. The panels
Fission 180 opens inside a sketch (Text, Rectangular / Circular Pattern, Offset, Mirror,
Move/Copy, Sketch Scale, Fillet, Chamfer, Project, Isoparametric Curve, Measure) sit at the
top of the sketch's own panel, inside that scroll area (the open dialog is the Sketcher's;
the SKETCH PALETTE hides its Close button), with their buttons at their bottom. On a
phone-sized window those were below the visible part (phone pass, 2026-12-14: the Text panel
793 px tall in a 311 px area, OK at y 654 with the area ending at 614; Rectangular Pattern's
OK at y 620).

float_buttons puts such a panel's buttons where FreeCAD puts a dialog's: above the scroll area,
in a button box like FreeCAD's (its order, centred, Neon's OK look). They follow the panel:
shown and hidden with it, deleted with it. Where there is no such place (no Tasks panel around
the panel) they stay in the panel.
"""

from . import layout_items, warn
from .compat import QtCore, QtWidgets

ROLES = {
    "OK": QtWidgets.QDialogButtonBox.AcceptRole,
    "Cancel": QtWidgets.QDialogButtonBox.RejectRole,
    "Close": QtWidgets.QDialogButtonBox.RejectRole,
}
_ROW = "_fission180_buttons"  # the panel's attribute: the row its buttons float in


def box(*buttons):
    """A button box (FreeCAD's kind) holding `buttons`: OK accepts, Cancel / Close reject,
    any other (Project's Next) is an action. The panel adds it as its last row; float_buttons
    then lifts it out of the scroll area."""
    holder = QtWidgets.QDialogButtonBox()
    holder.setCenterButtons(True)
    for button in buttons:
        role = ROLES.get(button.text().replace("&", ""), QtWidgets.QDialogButtonBox.ActionRole)
        holder.addButton(button, role)
    return holder


def task_view(widget):
    """FreeCAD's TaskView around `widget`, or None."""
    parent = widget.parentWidget() if widget is not None else None
    while parent is not None:
        if parent.metaObject().className() == "Gui::TaskView::TaskView":
            return parent
        parent = parent.parentWidget()
    return None


def _scroll_area(widget, view):
    parent = widget.parentWidget()
    while parent is not None and parent is not view:
        if isinstance(parent, QtWidgets.QScrollArea):
            return parent
        parent = parent.parentWidget()
    return None


def _holding(layout, widget):
    """(the layout inside `layout` that holds `widget`, its index there) or (None, -1).
    Through the layouts' children, never itemAt(): PySide keeps the Python object of an item
    asked for as long as the layout's, here FreeCAD's Tasks panel for the whole session, and
    the item of a dialog's button box is deleted when the dialog closes. That object then came
    back for the next widget made at its address (layout_items.py; neon_panels on CI,
    2026-12-16)."""
    return layout_items.holding(layout, widget)


class _Follow(QtCore.QObject):
    """The floated row is shown and hidden with its panel (the panels hide themselves before
    they go; a hidden sketch panel hides them)."""

    def __init__(self, row):
        super().__init__(row)
        self.row = row

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            if kind == QtCore.QEvent.Show:
                self.row.show()
            elif kind == QtCore.QEvent.Hide:
                self.row.hide()
        except Exception:
            pass  # (the row is being deleted with the panel)
        return False


def float_buttons(panel, buttons):
    """Put `buttons` (box(), a row of `panel`) above the scroll area of the Tasks panel the
    panel is in, where FreeCAD puts a dialog's OK / Cancel. The row is shown and hidden with
    the panel and deleted with it. Returns the row, or None when the buttons stay in the panel
    (no Tasks panel around it). Never raises."""
    try:
        view = task_view(panel)
        area = _scroll_area(panel, view) if view is not None else None
        layout, index = _holding(view.layout(), area) if area is not None else (None, -1)
        if layout is None:
            return None
        row = QtWidgets.QWidget(view)
        row.setObjectName(panel.objectName() + "Buttons")
        line = QtWidgets.QHBoxLayout(row)  # (the margins of FreeCAD's button row)
        line.addWidget(buttons)
        layout.insertWidget(index, row)
        follow = _Follow(row)
        panel.installEventFilter(follow)
        panel.destroyed.connect(row.deleteLater)
        row.setVisible(not panel.isHidden())
        setattr(panel, _ROW, row)
        return row
    except Exception as exc:
        warn("sketch panel buttons: %s" % exc)
        return None


def row_of(panel):
    """The row `panel`'s buttons float in, or None."""
    return getattr(panel, _ROW, None) if panel is not None else None


def find(panel, name, kind=None):
    """The widget `name` of `panel` or of its floated buttons (tests, diagnostics), or None."""
    if panel is None:
        return None
    kind = kind or QtWidgets.QWidget
    found = panel.findChild(kind, name)
    if found is None:
        row = row_of(panel)
        try:
            found = row.findChild(kind, name) if row is not None else None
        except RuntimeError:
            found = None
    return found
