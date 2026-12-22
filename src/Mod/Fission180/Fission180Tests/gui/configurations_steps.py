# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the configurations scenarios share: a configured design and its table's cells."""

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w


def bracket(name="Bracket", more=()):
    """A 40 x 20 x 10 block, user parameter width; configurations Short (width 40, 8000 mm3,
    active) and Long (width 60, 12000 mm3). `more`: kinds of body columns ("material"...).
    Returns (document, {"short", "long", "width", kind...: ids})."""
    import Sketcher

    from fission180 import configurations as conf
    from fission180 import parameters

    d = App.newDocument(name)
    body = d.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
    sk.MapMode = "FlatFace"
    h.draw_rectangle(sk, 0, 0, 40, 20)
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
    across = sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40))
    parameters.add_user(d, "width", "mm", "40")
    parameters.set_expression(sk, ".Constraints[%d]" % across, "Parameters.width")
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sk, 10
    sk.Visibility = False
    d.recompute()
    conf.create(d)
    ids = {"width": conf.add_columns(d, [conf.aspect_for(d, "parameter", name="width")])[0]}
    for kind in more:
        ids[kind] = conf.add_columns(d, [conf.aspect_for(d, kind, body)])[0]
    (ids["long"],) = conf.add_rows(d)
    ids["short"] = conf.load(d)["active"]
    conf.rename_row(d, ids["short"], "Short")
    conf.rename_row(d, ids["long"], "Long")
    conf.set_cell(d, ids["long"], ids["width"], "60 mm")
    d.clearUndos()
    return d, ids


def table():
    from fission180 import configurations_ui

    return configurations_ui.current()


def select():
    """The open Select / Export Configurations dialog, or None."""
    from fission180 import configurations_ui

    d = configurations_ui._open["select"]
    return d if d is not None and d.isVisible() else None


def front(window):
    window.activateWindow()
    window.raise_()
    QtWidgets.QApplication.processEvents()


def center(grid, row_id, column_id=""):
    item = grid.cell_of(row_id, column_id)
    grid.scrollToItem(item)
    return grid.visualItemRect(item).center()


def text(grid, row_id, column_id=""):
    return grid.cell_of(row_id, column_id).text()


def pick(grid, row_id, column_id, label):
    """Double-click a cell with a list and take the entry `label` with the keyboard."""
    front(grid.window())
    w.double_click(grid.viewport(), center(grid, row_id, column_id))
    combos = [c for c in grid.findChildren(QtWidgets.QComboBox) if c.isVisible()]
    if not h.check("a list opened in the cell", bool(combos)):
        return
    combo = combos[0]
    at = combo.findText(label)
    if not h.check("%s is in the list" % label, at >= 0, combo.count()):
        return
    combo.setCurrentIndex(at)
    combo.activated.emit(at)  # (what a click on the entry sends)
    QtWidgets.QApplication.processEvents()


def ok(dialog):
    w.click(dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok))


def point(widget):
    return QtCore.QPoint(widget.width() // 2, widget.height() // 2)
