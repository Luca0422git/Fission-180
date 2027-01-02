# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of the operation templates (manufacture_templates): Save as Template... of an
operation's right-click menu and New from Template... of a setup's."""

from . import bodies, commands, layout_items, log, warn
from . import manufacture_core as core
from .compat import QtCore, QtWidgets
from .simulation_dialogs import FocusBack
from .i18n import tjoin, tr, trn

OPEN = {}


def _lib():
    from . import manufacture_templates

    return manufacture_templates


def save_template(doc, ops, name=None, replace=None):
    """Keep operations as a template (`name`, `replace`: tests; else they are asked)."""
    import FreeCADGui as Gui

    if not ops:
        return None
    window = Gui.getMainWindow()
    if name is None:
        name, ok = QtWidgets.QInputDialog.getText(
            window,
            tr("Save as Template"),
            (
                trn(
                    "Keeps the tool and all settings of this {n} operation, not what was picked.\nName of the template:",
                    "Keeps the tool and all settings of these {n} operations, not what was picked.\nName of the template:",
                    len(ops),
                )
                if len(ops) > 1
                else tr(
                    "Keeps the tool and all settings of {operation}, not what was picked.\n"
                    "Name of the template:",
                    operation=ops[0].Label,
                )
            ),
            text=ops[0].Label if len(ops) == 1 else "",
        )
        if not ok:
            return None
    lib = _lib()
    if replace is None and name.strip().lower() in [n.lower() for n in lib.names()]:
        answer = QtWidgets.QMessageBox.question(
            window, tr("Save as Template"), tr("Replace the template {name}?", name=name.strip())
        )
        if answer != QtWidgets.QMessageBox.Yes:
            return None
        replace = True
    kept = lib.save(name, lib.of_operations(ops), replace=bool(replace))
    commands.tell(
        tr(
            "Template {name} kept. To use it: right-click a setup in the browser > New from Template...",
            name=kept,
        )
    )
    return kept


class TemplateDialog(FocusBack, QtWidgets.QDialog):
    """The templates there are: make one's operations in the setup, rename or delete it."""

    def __init__(self, parent, doc, setup):
        super().__init__(parent)
        self.doc, self.setup = doc, setup
        self.setObjectName("Fission180CamTemplates")
        self.setWindowTitle(tr("New from Template"))
        self.setMinimumSize(560, 320)
        layout = QtWidgets.QVBoxLayout(self)
        row = QtWidgets.QHBoxLayout()
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180CamTemplateList")
        self.list.currentRowChanged.connect(lambda *_a: self._show())
        self.list.itemDoubleClicked.connect(lambda *_a: self.use())
        row.addWidget(self.list, 1)
        self.text = QtWidgets.QLabel("")
        self.text.setObjectName("Fission180CamTemplateText")
        self.text.setWordWrap(True)
        self.text.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
        row.addWidget(self.text, 2)
        layout_items.add_layout(layout, row)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180CamTemplateMessage")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons = QtWidgets.QHBoxLayout()
        self.buttons = {}
        for key, title, run in (
            ("rename", tr("Rename..."), self.rename),
            ("delete", tr("Delete"), self.delete),
            (None, None, None),
            ("use", tr("Add to {setup}", setup=setup.Label), self.use),
            ("close", tr("Close"), self.reject),
        ):
            if key is None:
                buttons.addStretch(1)
                continue
            button = QtWidgets.QPushButton(title)
            button.setObjectName("Fission180CamTemplate_" + key)
            button.clicked.connect(lambda _on=False, run=run: run())
            buttons.addWidget(button)
            self.buttons[key] = button
        self.buttons["use"].setDefault(True)
        layout_items.add_layout(layout, buttons)
        self.fill()

    def fill(self, keep=None):
        found = _lib().names()
        self.list.clear()
        self.list.addItems(found)
        if found:
            self.list.setCurrentRow(found.index(keep) if keep in found else 0)
        self._show()

    def current(self):
        item = self.list.currentItem()
        return item.text() if item is not None else None

    def _show(self):
        name = self.current()
        for key in ("rename", "delete", "use"):
            self.buttons[key].setEnabled(name is not None)
        try:
            if name is None:
                self.text.setText(
                    tr(
                        "No template yet. Right-click an operation in the browser and pick Save as "
                        "Template... to keep its tool and settings for another part."
                    )
                )
                return
            lines = _lib().describe(_lib().load(name))
            self.text.setText(
                tjoin(
                    "\n\n",
                    [
                        tjoin("\n", lines),
                        tr("Then edit each operation and pick its geometry on this part."),
                    ],
                )
            )
        except core.CamError as exc:
            self.text.setText(str(exc))
            self.buttons["use"].setEnabled(False)

    def _try(self, work):
        try:
            self.message.setText("")
            return work()
        except core.CamError as exc:
            self.message.setText(str(exc))
        except Exception as exc:
            warn("templates: %s" % exc)
            self.message.setText(tr("That did not work: {error}", error=exc))
        return None

    def rename(self, new=None):
        name = self.current()
        if name is None:
            return
        if new is None:
            new, ok = QtWidgets.QInputDialog.getText(
                self, tr("Rename Template"), tr("New name"), text=name
            )
            if not ok:
                return
        self._try(lambda: self.fill(keep=_lib().rename(name, new)))

    def delete(self, sure=None):
        name = self.current()
        if name is None:
            return
        if sure is None:
            answer = QtWidgets.QMessageBox.question(
                self,
                tr("Delete Template"),
                tr("Delete the template {name}? This cannot be undone.", name=name),
            )
            sure = answer == QtWidgets.QMessageBox.Yes
        if sure:
            self._try(lambda: (_lib().delete(name), self.fill()))

    def use(self):
        """The template's operations in the setup: one undo step."""
        name = self.current()
        if name is None or not bodies.alive(self.setup):
            return None
        from . import manufacture_browser, manufacture_ui

        made = []
        done = self._try(
            lambda: manufacture_browser._transaction(
                self.doc,
                tr("New from Template {name}", name=name),
                lambda: made.extend(_lib().use(name, self.setup)),
            )
            or True
        )
        if not done:
            return None
        log("%d operations from the template %s" % (len(made), name))
        self.accept()
        manufacture_ui.refresh()
        manufacture_browser.select_row(self.doc, made[0])
        return made


def new_from_template(doc, setup):
    import FreeCADGui as Gui

    dialog = TemplateDialog(Gui.getMainWindow(), doc, setup)
    OPEN["dialog"] = dialog
    dialog.setWindowModality(QtCore.Qt.ApplicationModal)
    dialog.show()
    return dialog
