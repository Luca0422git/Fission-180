# SPDX-License-Identifier: LGPL-2.1-or-later
"""The right-click marking menu while a sketch is open.

Outside sketches the marking menu (marking_menu.py) offers part commands (Press Pull,
Hole, Create Sketch, part Move/Copy). In a sketch Fusion's menu is about the sketch:
drawing tools, Sketch Dimension, Trim, the sketch's own Move/Copy and Finish Sketch.
The ring and the list underneath are the same widget as the part menu, filled with
these entries (data below, like ribbon_config.MARKING_MENU).

While a tool runs (a line being drawn, a rectangle half placed) or a dialog is open, the
ring offers OK at 3 o'clock and Cancel at 9 o'clock, as Fusion's does (Luca, 2026-10-13:
"there's no way to end a line"; Autodesk's marking menu help puts OK on the drag-right
gesture, a forum answer Cancel at 9 o'clock). OK ends the tool and keeps what was drawn
(Fusion's green check); Cancel is Esc. For a dialog they press its OK / Cancel.
"""

import math

import FreeCADGui as Gui

from . import mirror, registry, ribbon_config as cfg, warn
from .compat import QtCore, QtWidgets
from .i18n import tr

item = cfg.item

# Eight slots, clockwise from the top (as the part menu).
RING = [
    item(tr("Repeat"), "__repeat__", "compute"),
    item(tr("Delete"), "Std_Delete", "delete", "Del"),  # no-tr
    item(tr("Line"), "Fission180_SketchLine", "sk_line", "L"),
    item(tr("Undo"), "Std_Undo", "qa_undo", "Ctrl+Z"),  # no-tr
    item(tr("Finish Sketch"), "Fission180_FinishSketch", "finish_sketch"),
    item(tr("Center Diameter Circle"), "Sketcher_CreateCircle", "sk_circle_center", "C"),
    item(
        tr("Sketch Dimension"),
        ("Fission180_SketchDimension", "Sketcher_Dimension"),
        "sk_dimension",
        "D",
    ),
    item(tr("2-Point Rectangle"), "Sketcher_CreateRectangle", "sk_rect_2pt", "R"),
]

# QUEST HOOK (fission180/quest_shell.py sets it; None on a PC): what the list leaves out (what only moves
# the 3D view's camera: nobody in the headset sees it)
LEAVE_OUT = None
LIST = [
    item(tr("Redo"), "Std_Redo", "qa_redo", "Ctrl+Y"),  # no-tr
    item(tr("Trim"), ("Fission180_SketchTrim", "Sketcher_Trimming"), "sk_trim", "T"),
    item(tr("Offset"), "Fission180_SketchOffset", "sk_offset", "O"),
    item(tr("Project", about="sketch: project geometry"), "Fission180_SketchProject", "sk_project", "P"),
    item(tr("Move/Copy"), "Fission180_SketchMove", "sk_move", "M"),
    item(tr("Normal/Construction"), "Sketcher_ToggleConstruction", "sk_line", "X"),
    item(tr("Fix/Unfix"), "Fission180_SketchFix", "c_fix"),
    cfg.SEP,
    item(tr("Fit"), ("Fission180_Fit", "Std_ViewFitAll"), "nav_fit", "F6"),
    item(tr("Look At"), "Sketcher_ViewSketch", "nav_lookat"),
]


OK = item(tr("OK"), "__ok__", "finish_sketch")
CANCEL = item(tr("Cancel"), "__cancel__", "cancel", "Esc")  # no-tr


def _session():
    try:
        from . import sketch_mode

        return sketch_mode.current()
    except Exception:
        return None


def _text_entries():
    """Edit Text / Explode Text while a text is picked (text_ui)."""
    try:
        from . import text_ui

        return text_ui.marking_entries()
    except Exception:
        return []


def _dimension_entries():
    """Toggle Driven while a dimension is selected or under the pointer (Fusion's right-click
    menu on a dimension)."""
    try:
        session = _session()
        if session is None:
            return []
        from . import sketch3d_ui, sketch_dimension_tool

        layer = sketch3d_ui.layer(session, create=False)
        if layer is not None and layer.dimension_at_hand(remember=True) is not None:
            return [item(tr("Toggle Driven"), "Fission180_SketchToggleDriven", "sk_dimension")]
        if sketch_dimension_tool.remember_at_hand(session.sketch):
            return [item(tr("Toggle Driven"), "Fission180_SketchToggleDriven", "sk_dimension")]
    except Exception as exc:
        warn("sketch marking menu: %s" % exc)
    return []


def _link_entries():
    """Break Link while included or projected curves of the open sketch are selected
    (Fusion's right-click menu on them; a right-click on an included one selects it:
    sketch_curve_picks)."""
    try:
        session = _session()
        if session is None:
            return []
        from . import sketch_curve_picks

        if sketch_curve_picks.can_break(session.sketch):
            return [item(tr("Break Link"), "Fission180_SketchBreakLink", "sk_project")]
    except Exception as exc:
        warn("sketch marking menu: %s" % exc)
    return []


def _pattern_entries(center=None):
    """Edit Pattern while a copy made by a sketch pattern is selected or under the pointer
    (Fusion's right-click menu on a pattern)."""
    try:
        session = _session()
        if session is None or _tool_running():
            return []
        from . import sketch_pattern_tool

        if sketch_pattern_tool.remember_at_hand(session, center) is not None:
            return [item(tr("Edit Pattern"), "Fission180_SketchEditPattern", "sk_pattern_rect")]
    except Exception as exc:
        warn("sketch marking menu: %s" % exc)
    return []


def _handle_entries(center=None):
    """Tangent Handle while a fit point of a spline is selected or under the pointer."""
    try:
        from . import sketch_spline_handle_ui

        return sketch_spline_handle_ui.marking_entries(center)
    except Exception as exc:
        warn("sketch marking menu: %s" % exc)
    return []


def _curvature_entries(center=None):
    """Toggle Curvature Display while a spline is selected or under the pointer."""
    try:
        from . import sketch_curvature_ui

        return sketch_curvature_ui.marking_entries(center)
    except Exception as exc:
        warn("sketch marking menu: %s" % exc)
    return []


def _placing_entries():
    """Aligned / Horizontal / Vertical while Sketch Dimension has a length following the
    pointer (Fusion's right-click menu while a dimension is being placed)."""
    try:
        session = _session()
        tool = getattr(session, "tool", None) if session is not None else None
        if tool is None or not getattr(tool, "active", False):
            return []
        can = getattr(tool, "can_force", None)
        if can is None or not can():
            return []
        from . import sketch3d_tools

        if isinstance(tool, sketch3d_tools.Dimension3D):
            return [item(tr("Aligned"), "Fission180_SketchDimensionAligned", "sk_dimension")] + [
                item(tr("Along {axis}", axis=k), "Fission180_Sketch3DDimension%s" % k, "sk_dimension")
                for k in "XYZ"
            ]
        return [
            item(tr("Aligned"), "Fission180_SketchDimensionAligned", "sk_dimension"),
            item(tr("Horizontal"), "Fission180_SketchDimensionHorizontal", "sk_dimension"),
            item(tr("Vertical"), "Fission180_SketchDimensionVertical", "sk_dimension"),
        ]
    except Exception as exc:
        warn("sketch marking menu: %s" % exc)
    return []


def _tool_running():
    session = _session()
    try:
        return session is not None and session.tool_running()
    except Exception:
        return False


def _menu_class():
    from .marking_menu import MarkingMenu

    class SketchMarkingMenu(MarkingMenu):
        """MarkingMenu with the sketch entries (same look, same keys and clicks)."""

        def __init__(self, center, parent=None):
            # Build like MarkingMenu.__init__, from the sketch lists.
            from . import marking_menu

            QtWidgets.QWidget.__init__(self, parent, marking_menu.window_flags())
            from .marking_menu import CANCEL_SLOT, OK_SLOT, RADIUS, STYLE, _last_menu
            from .ribbon_ui import build_menu

            self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
            self.setObjectName("Fission180MarkingMenu")
            self.setProperty("sketch", True)
            from . import neon_qss_panels

            neon_qss_panels.style(self, STYLE, "marking")
            self.ensurePolished()
            self.remember_spot(center)
            available = registry.available_commands()
            size = 2 * RADIUS + 200
            self.resize(size, size + 220)
            marking_menu.place(self, center, size)
            mid = QtCore.QPoint(size // 2, size // 2)
            self.slots = []
            ring = list(RING)
            if self.in_command():
                ring[OK_SLOT] = OK
                ring[CANCEL_SLOT] = CANCEL
            for i, entry in enumerate(ring):
                angle = math.radians(90 - 45 * i)
                pos = mid + QtCore.QPoint(
                    mirror.across(0, int(RADIUS * math.cos(angle))), int(-RADIUS * math.sin(angle))
                )
                self.slots.append(self._slot(entry, pos, available))
            entries = (
                _placing_entries()
                + _dimension_entries()
                + _pattern_entries(center)
                + _handle_entries(center)
                + _curvature_entries(center)
                + _text_entries()
                + _link_entries()
                + LIST
            )
            if LEAVE_OUT is not None:
                entries = LEAVE_OUT.keep_items(entries, cfg.SEP)
            listing = build_menu(self, entries, available)
            self.list = QtWidgets.QListWidget(self)
            self.list.setObjectName("Fission180MarkingList")
            self.list.setFixedWidth(200)
            for action in listing.actions():
                if action.isSeparator():
                    continue
                row = QtWidgets.QListWidgetItem(action.icon(), action.text().replace("\t", "    "))
                row.setData(QtCore.Qt.UserRole, action)
                if not action.isEnabled():
                    row.setFlags(QtCore.Qt.NoItemFlags)
                self.list.addItem(row)
            marking_menu.fit_list(self, mid)
            self.list.itemClicked.connect(self._list_clicked)
            self._listing = listing
            self._shape(mid)
            _last_menu["widget"] = self

        def in_command(self):
            """A dialog is open or a drawing tool runs: OK and Cancel on the ring."""
            return MarkingMenu.in_command(self) or _tool_running()

        def can_press(self, role):
            return MarkingMenu.can_press(self, role) or _tool_running()

        def _press(self, role):
            """OK / Cancel: the dialog's button when a dialog is open; else the tool ends
            (OK keeps what was drawn, Cancel is Esc)."""
            self.close()

            def go():
                try:
                    from . import taskui

                    # Only one of Fission 180's own dialogs (never the Sketcher's task panel,
                    # whose Close button would leave the sketch).
                    if taskui.current() is not None and taskui.dialog_button(role) is not None:
                        taskui.press_dialog_button(role)
                        return
                    session = _session()
                    if session is None:
                        return
                    if role == "accept":
                        session.finish_tool()
                    else:
                        session.escape()
                except Exception as exc:
                    warn("sketch marking menu: %s" % exc)

            QtCore.QTimer.singleShot(0, go)

    return SketchMarkingMenu


def open_at(global_pos):
    """Show the sketch marking menu around global_pos; returns it (or None)."""
    try:
        main = Gui.getMainWindow()
        from . import marking_menu

        marking_menu.close_open()  # (one menu at a time)
        menu = _menu_class()(global_pos, main)
        marking_menu.keep_inside(menu, main)
        menu.show()
        menu.raise_()
        marking_menu.started(menu)
        return menu
    except Exception as exc:
        warn("sketch marking menu: %s" % exc)
    try:  # the part menu rather than nothing
        from . import marking_menu

        return marking_menu.open_at(global_pos)
    except Exception:
        return None
