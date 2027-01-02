# SPDX-License-Identifier: LGPL-2.1-or-later
"""CONFIGURE > Configuration Table of a design whose table is damaged: what can be kept and what is lost,
and Repair (configurations_repair.py does the work; track D2)."""

import FreeCADGui as Gui

from . import commands, configurations_repair as cr
from . import ui_icon, warn
from .compat import QtCore, QtWidgets
from .parameters_ui import ERROR_STYLE
from .i18n import tr

_open = {"dialog": None}


class RepairDialog(QtWidgets.QDialog):
    def __init__(self, doc, found):
        super().__init__(Gui.getMainWindow())
        self.doc = doc
        self.setObjectName("Fission180RepairConfigurations")
        self.setWindowTitle(tr("Repair Configuration Table"))
        self.setWindowIcon(ui_icon("configuration_table"))
        self.setModal(True)
        self.resize(560, 380)
        layout = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QLabel(
            tr(
                "The configuration table of this design is damaged. Repair keeps what can still be read; the "
                "part you see now is not touched. An older saved version of the design may have the table whole."
            )
        )
        head.setWordWrap(True)
        layout.addWidget(head)
        kept = QtWidgets.QLabel(tr("Can be kept: {what}", what=found.kept))
        kept.setObjectName("Fission180RepairConfigurationsKept")
        kept.setTextFormat(QtCore.Qt.PlainText)
        kept.setWordWrap(True)
        layout.addWidget(kept)
        layout.addWidget(QtWidgets.QLabel(tr("Lost:")))
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180RepairConfigurationsLost")
        self.list.setWordWrap(True)
        self.list.addItems(found.lost or [tr("Nothing")])
        layout.addWidget(self.list, 1)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(ERROR_STYLE)
        layout.addWidget(self.message)
        self.buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        self.buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(tr("Repair"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def accept(self):
        try:
            cr.repair(self.doc)
        except Exception as exc:
            warn("configurations: Repair: %s" % exc)
            self.message.setText("⚠ " + str(exc))
            return
        super().accept()
        from . import configurations_ui

        QtCore.QTimer.singleShot(0, lambda: configurations_ui.show_table(self.doc))


def open_repair(doc):
    """The dialog, or in words why there is nothing to repair."""
    from .configurations_ui import _finish_open_command

    if not _finish_open_command():
        return None
    found = cr.look(doc)
    if found is None:
        return None
    if found.newer:
        commands.tell(
            tr(
                "The configuration table of this design cannot be read here: {reason}. Update Fission 180 to use "
                "it; it is left as it is.",
                reason=found.newer,
            )
        )
        return None
    _open["dialog"] = RepairDialog(doc, found)
    _open["dialog"].open()
    return _open["dialog"]


def current():
    """The open dialog, or None (for the tests)."""
    dialog = _open["dialog"]
    try:
        return dialog if dialog is not None and dialog.isVisible() else None
    except RuntimeError:
        return None
