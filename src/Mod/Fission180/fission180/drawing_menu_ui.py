# SPDX-License-Identifier: LGPL-2.1-or-later
"""The right-click menu of a drawing's sheet (Fusion's marking menu in the DRAWING workspace):
a ring with the usual commands and, first in the list, what can be done with the thing under the
mouse (Edit Sketch, Edit View, Edit Dimension...). Before, a right click opened FreeCAD's own
page menu. Also: a click inside a sketch, off its lines, goes to the view under it."""

import FreeCADGui as Gui

from . import commands, drawing, drawing_annot, drawing_ui, warn
from .compat import QtCore
from .i18n import tr

STATE = {"page": None, "point": None}  # where the menu was opened


def under(page, point):
    """(object or None, the words of its Edit entry or "", its icon) under a page point: what
    a double-click there would edit."""
    from . import drawing_annot_ui

    dim = drawing_annot_ui.dimension_at(page, point)
    if dim is not None:
        return dim, tr("Edit Dimension"), "dw_dimension"
    note = drawing_annot_ui.annotation_at(page, point)
    if note is not None:
        kind = drawing_annot.annotation_kind(note)
        if kind in ("ordinate", "arc", "holetags"):
            return note, "", ""  # (they have no dialog of their own)
        icon = "sketch_create" if kind == "sketch" else "dw_symbol"
        return note, tr("Edit {kind}", kind=drawing_annot.KIND_LABELS.get(kind, tr("Annotation"))), icon
    view = drawing_ui.view_at(page, point)
    if view is not None:
        return view, tr("Edit View"), "dw_base_view"
    if drawing_ui.in_title_block(page, point):
        return None, tr("Edit Title Block"), "dw_title_block"
    return None, "", ""


def _select(page, obj):
    """The thing under the mouse is selected (Fusion), unless it already is, with others."""
    chosen = [s.Object for s in Gui.Selection.getSelectionEx("", 0)]
    if any(drawing.same(o, obj) for o in chosen):
        return
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(page.Document.Name, obj.Name)


def open_at(page, point, global_pos):
    from . import marking_menu, recent
    from . import ribbon_config as cfg

    STATE.update(page=page, point=point)
    listing = list(cfg.DRAWING_MARKING_LIST)
    if not Gui.Control.activeDialog():  # (a command runs: OK and Cancel are in the ring)
        obj, words, icon = under(page, point)
        if obj is not None:
            _select(page, obj)
        if words:
            listing = [cfg.item(words, "Fission180_DrawingEditItem", icon), cfg.SEP] + listing
    was = (cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last)
    extras = list(marking_menu.CONTEXT_ITEMS)  # (a design's: Create Selection Set...)

    def last():
        found = was[2]()
        return found if found and str(found[0]).startswith("Fission180_Drawing") else None

    cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last = cfg.DRAWING_MARKING_MENU, listing, last
    del marking_menu.CONTEXT_ITEMS[:]
    try:
        return marking_menu.open_at(global_pos)
    finally:
        cfg.MARKING_MENU, cfg.MARKING_LIST, recent.last = was
        marking_menu.CONTEXT_ITEMS[:] = extras


def let_through(gv, page, point):
    """Before a click with no command open: a sketch takes it only on (or near) its lines and
    texts; elsewhere inside its outline it goes to what lies under, the view."""
    from . import drawing_sketch_core as sketch

    items = None
    for obj in drawing_annot.annotations_of(page):
        if drawing_annot.annotation_kind(obj) != "sketch":
            continue
        if items is None:
            items = {}
            for item in gv.scene().items():
                if item.data(0) == "QGIV":
                    items.setdefault(str(item.data(1) or ""), []).append(item)
        reach = drawing_ui.PICK_PIXELS * drawing_ui.mm_per_pixel(gv, page)
        on_it = sketch.distance(drawing_annot.prims_of(obj), point) <= reach
        buttons = QtCore.Qt.LeftButton | QtCore.Qt.RightButton if on_it else QtCore.Qt.NoButton
        for item in items.get(obj.Name, []):
            _take(item, buttons)


def _take(item, buttons):
    item.setAcceptedMouseButtons(buttons)
    for child in item.childItems():
        _take(child, buttons)


class RightClick:
    """A short right click on the sheet opens the menu (as marking_menu does on a 3D view)."""

    def __init__(self):
        self.pressed_at = None

    def event(self, input_, event):
        """True when the event was the right button's."""
        kind = event.type()
        if kind == QtCore.QEvent.ContextMenu:
            return True  # (TechDraw's own page menu)
        if kind not in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease):
            return False
        if event.button() != QtCore.Qt.RightButton:
            return False
        pos = event.globalPosition().toPoint()
        if kind == QtCore.QEvent.MouseButtonPress:
            self.pressed_at = pos
            return True
        start, self.pressed_at = self.pressed_at, None
        from . import marking_menu

        if start is not None and (pos - start).manhattanLength() <= marking_menu.CLICK_SLOP:
            page, point = input_.page, input_.point(event)
            drawing_ui._later(_open, page, point, pos)
        return True


def _open(page, point, pos):
    try:
        if drawing.alive(page):
            open_at(page, point, pos)
    except Exception as exc:
        warn("drawing menu: %s" % exc)


class EditItemCommand(drawing_ui._Base):
    title = tr("Edit")
    tip = tr("Open the dialog of what was right-clicked on the sheet")
    icon = "dw_base_view"

    def run(self):
        page, point = STATE["page"], STATE["point"]
        if page is None or not drawing.alive(page) or not commands.finish_open_dialog():
            return
        drawing_ui.default_double_click(page, point)


COMMANDS = {"Fission180_DrawingEditItem": EditItemCommand}
