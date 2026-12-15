# SPDX-License-Identifier: LGPL-2.1-or-later
"""Real input on the Save / version / history / recovery dialogs and the Data Panel, for
the versions_* scenarios (and the older QA scenarios that press Ctrl+S: Fusion's Save
dialog with the Version Description box now opens there; `accept_save()` presses Enter
in it, as a person who wants no description does)."""

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import widget_input as wi


def _process():
    QtWidgets.QApplication.processEvents()


# -- the platform's order of a dialog's buttons ----
# Qt lays a dialog's buttons out the platform's way (QDialogButtonBox.ButtonLayout): Windows and KDE
# put Save before Cancel; Android (the phone, the Quest), macOS and GNOME put Cancel (and Don't
# Save, Delete) first. A test plays another platform's order with the style sheet property
# button-layout (what the platform's style says otherwise).
LAYOUTS = (("Windows", 0), ("macOS", 1), ("KDE", 2), ("GNOME", 3), ("Android", 4))
ANDROID = 4
_SHEET = {}


def use_button_layout(value):
    """Dialog button boxes made from now on lay their buttons out as `value` (LAYOUTS); None: the
    platform's own order again (the application's style sheet as it was)."""
    app = QtWidgets.QApplication.instance()
    if "sheet" not in _SHEET:
        _SHEET["sheet"] = app.styleSheet()
    if value is None:
        app.setStyleSheet(_SHEET.pop("sheet"))
        return
    app.setStyleSheet(_SHEET["sheet"] + "\nQDialogButtonBox { button-layout: %d; }" % value)


def layout_values():
    """Qt's own values of the layouts in LAYOUTS (they must be LAYOUTS' numbers)."""
    enum = getattr(QtWidgets.QDialogButtonBox, "ButtonLayout", QtWidgets.QDialogButtonBox)
    return [int(getattr(enum, n + "Layout").value) for n in ("Win", "Mac", "Kde", "Gnome", "Android")]


def button_order(d):
    """The texts of the dialog's button box buttons, left to right as shown."""
    box = d.findChild(QtWidgets.QDialogButtonBox) if d is not None else None
    if box is None:
        return []
    shown = [b for b in box.buttons() if b.isVisible()]
    return [b.text() for b in sorted(shown, key=lambda b: b.mapTo(box, QtCore.QPoint(0, 0)).x())]


def enter_buttons(d):
    """The texts of the dialog's default push buttons (Enter presses the shown one)."""
    if d is None:
        return []
    return [b.text() for b in d.findChildren(QtWidgets.QPushButton) if b.isDefault() and b.isVisible()]


def enter(widget, keypad=False):
    """A real Enter key press in `widget`, which has the keyboard focus (as after a click on it):
    the main keyboard's Enter (Qt's Key_Return, also what Android's keyboard sends), or with
    keypad=True the number pad's (Key_Enter)."""
    widget.setFocus()
    if keypad:
        QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Enter, QtCore.Qt.KeypadModifier)
    else:
        QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Return)
    _process()


def dialog(object_name):
    """The visible Fission 180 dialog with this objectName, or None."""
    for widget in QtWidgets.QApplication.topLevelWidgets():
        try:
            if widget.objectName() == object_name and widget.isVisible():
                return widget
        except RuntimeError:
            continue
    return None


def child(parent, object_name):
    if parent is None:
        return None
    for widget in parent.findChildren(QtWidgets.QWidget):
        if widget.objectName() == object_name:
            return widget
    return None


def save_dialog():
    return dialog("Fission180SaveDialog")


def version_dialog():
    return dialog("Fission180VersionDialog")


def history_dialog():
    return dialog("Fission180HistoryDialog")


def recover_dialog():
    return dialog("Fission180RecoverDialog")


def older_dialog():
    return dialog("Fission180OlderVersionDialog")


def compare_dialog():
    return dialog("Fission180CompareDialog")


def type_into(line_edit, text):
    """Select what is in a text field and type `text` over it."""
    line_edit.setFocus()
    QtTest.QTest.keyClick(line_edit, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    if text:
        QtTest.QTest.keyClicks(line_edit, text)
    else:
        QtTest.QTest.keyClick(line_edit, QtCore.Qt.Key_Delete)
    _process()


def fill_save_dialog(name=None, location=None):
    """Type the name and/or location into the Save dialog. True when the dialog is there."""
    d = save_dialog()
    if d is None:
        return False
    if name is not None:
        type_into(child(d, "Fission180SaveName"), name)
    if location is not None:
        type_into(child(d, "Fission180SaveLocation"), location)
    return True


def click_save():
    """The Save button of the Save dialog (Name + Location)."""
    d = save_dialog()
    button = child(d, "Fission180SaveButton")
    if button is None:
        return False
    wi.click(button)
    return True


def describe_and_save(text):
    """Type a version description and press Enter (Fusion: Enter saves)."""
    d = version_dialog()
    field = child(d, "Fission180VersionDescription")
    if field is None:
        return False
    type_into(field, text)
    QtTest.QTest.keyClick(field, QtCore.Qt.Key_Return)
    _process()
    return True


def accept_save():
    """Enter in whichever Save dialog is open (no description); False when none is open."""
    d = version_dialog()
    if d is not None:
        field = child(d, "Fission180VersionDescription")
        field.setFocus()
        QtTest.QTest.keyClick(field, QtCore.Qt.Key_Return)
        _process()
        return True
    return click_save()


def cancel_dialog(d):
    if d is None:
        return False
    QtTest.QTest.keyClick(d, QtCore.Qt.Key_Escape)
    _process()
    return True


def history_rows():
    """[(version, date, description, size)] as the history dialog shows them."""
    d = history_dialog()
    table = child(d, "Fission180HistoryTable")
    if table is None:
        return []
    rows = []
    for r in range(table.rowCount()):
        rows.append(tuple(table.item(r, c).text() if table.item(r, c) else "" for c in range(4)))
    return rows


def history_select(version_label):
    """Click the row of "v2" in the history table (as a person does)."""
    d = history_dialog()
    table = child(d, "Fission180HistoryTable")
    if table is None:
        return False
    for r in range(table.rowCount()):
        item = table.item(r, 0)
        if item is not None and item.text().split()[0] == version_label:
            rect = table.visualItemRect(item)
            wi.click(table.viewport(), rect.center())
            return True
    return False


def history_button(name):
    """Click Open / Promote / Compare in the history dialog."""
    d = history_dialog()
    button = child(d, "Fission180History" + name)
    if button is None or not button.isEnabled():
        return False
    wi.click(button)
    return True


def recover_entries():
    d = recover_dialog()
    lst = child(d, "Fission180RecoverList")
    if lst is None:
        return []
    return [lst.item(i).text() for i in range(lst.count())]


def recover_button(name):
    d = recover_dialog()
    button = child(d, "Fission180Recover" + name)
    if button is None:
        return False
    wi.click(button)
    return True


def data_panel():
    from fission180 import versions_ui

    return versions_ui.panel()


def panel_list():
    panel = data_panel()
    return panel.list if panel is not None else None


def panel_double_click(text_start):
    """Double-click the Data Panel card whose text starts with `text_start`."""
    lst = panel_list()
    if lst is None:
        return False
    for i in range(lst.count()):
        item = lst.item(i)
        if item.text().startswith(text_start):
            rect = lst.visualItemRect(item)
            wi.double_click(lst.viewport(), rect.center())
            return True
    return False


def panel_button(name):
    panel = data_panel()
    button = child(panel, "Fission180DataPanel" + name)
    if button is None:
        return False
    wi.click(button)
    return True


def popups_except(names):
    """Visible dialogs other than Fission 180's own named ones (a stray pop-up is a failure)."""
    found = []
    for w in QtWidgets.QApplication.topLevelWidgets():
        try:
            if w.isVisible() and isinstance(w, (QtWidgets.QDialog, QtWidgets.QMessageBox)):
                if w.objectName() not in names:
                    found.append(w.windowTitle() or w.metaObject().className())
        except RuntimeError:
            continue
    return found


def main_window():
    return Gui.getMainWindow()
