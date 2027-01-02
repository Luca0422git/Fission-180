# SPDX-License-Identifier: LGPL-2.1-or-later
"""A command's options, like Fusion's three-dot menu next to a command in a toolbar panel's
drop-down: Pin to Toolbar / Unpin from Toolbar, Pin to Shortcuts / Unpin from Shortcuts (the
command search box, S) and Change Keyboard Shortcut (Luca, 2026-10-16: "There should be a way
to change the keybinds of each tool within Fission 180"; "there should be a way to pin tools
to the toolbar").

The rules are data in shortcuts_core, ribbon_pins and shortcut_pins (unit tested); this module
is the Qt side: the options menu, the Change Keyboard Shortcut dialog, saving and re-binding.
"""

import json
import os

import FreeCADGui as Gui

from . import config, log, registry, ribbon_pins, shortcut_pins, shortcuts
from . import shortcuts_core as core, warn
from .compat import QtCore, QtGui, QtWidgets
from . import i18n_qt, layout_items
from .i18n import tjoin, tr


# -- the keys ---------------------------------------------------------------------------------
def overrides():
    return dict(shortcuts._overrides())


def save_overrides(data):
    """Write <user data>/Fission180/shortcuts.json and bind the keys again at once."""
    import FreeCAD as App

    folder = os.path.join(App.getUserAppDataDir(), "Fission180")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "shortcuts.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    shortcuts.forget_overrides()
    rebind()


def rebind():
    """Take Fission 180's keys off and put the current map on (FreeCAD's parked keys are given
    back and parked again by shortcuts.restore / apply)."""
    try:
        shortcuts.restore()
        shortcuts.apply()
    except Exception as exc:
        warn("shortcuts: %s" % exc)
    refresh_ribbon()


def refresh_ribbon():
    try:
        from . import shell

        ribbon = shell.ribbon()
        if ribbon is not None:
            ribbon.refresh_customization()
    except Exception as exc:
        warn("ribbon refresh: %s" % exc)


def _names(entry):
    """The command names an entry may run (none for a menu button or a missing command)."""
    command = entry.get("command")
    if not command or command == "__menu__":
        return ()
    return tuple(n.partition("#")[0] for n in registry.alternatives(command) if n)


def command_of(entry):
    """The FreeCAD command an entry runs here (Fission 180's version first), or None."""
    available = set(Gui.listCommands())
    for name in _names(entry):
        if name in available:
            return name
    return None


def key_for(entry):
    """The key shown for a ribbon entry: the current map's (the user may have changed it),
    else the entry's own (keys a mode handles itself, e.g. a sketch's letters)."""
    mapping = shortcuts.current_map()
    for base in _names(entry):
        own = core.canonical(base, config.SHORTCUTS, config.PREFERRED)
        if own in mapping:
            return mapping.get(own) or ""
    return entry.get("key", "")


def label_of(name):
    """A command's menu text, for messages ("Fillet", not "PartDesign_Fillet")."""
    try:
        from . import ribbon_config as cfg

        wanted = core.canonical(name, config.SHORTCUTS, config.PREFERRED)
        for entry in cfg.all_items():
            for base in _names(entry):
                if core.canonical(base, config.SHORTCUTS, config.PREFERRED) == wanted:
                    return entry["label"]
        cmd = Gui.Command.get(name)
        if cmd is not None:
            return i18n_qt.menu_text(name, cmd.getInfo().get("menuText") or name).replace("&", "")
    except Exception:
        pass
    return name


class KeyDialog(QtWidgets.QDialog):
    """Change Keyboard Shortcut: press the new key (with Shift / Ctrl / Alt if you like).
    A key another command has is named, and OK becomes Override (that command loses it).
    Reset = the default key, Clear = no key."""

    last = None

    def __init__(self, entry_label, command, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        KeyDialog.last = self
        self.setObjectName("Fission180KeyDialog")
        self.setWindowTitle(tr("Change Keyboard Shortcut"))
        self.setMinimumWidth(460)  # the text wraps and Override fits (it was cut off)
        self.command = command
        self.entry_label = entry_label
        self.current = core.key_of(command, config.SHORTCUTS, overrides(), config.PREFERRED)
        layout = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QLabel(
            tr("Press the new key for <b>{command}</b> (with Shift, Ctrl or Alt if you like).", command=entry_label)
        )
        head.setWordWrap(True)
        layout.addWidget(head)
        self.now = QtWidgets.QLabel(
            tr("Current: {key}", key=self.current) if self.current else tr("Current: none")
        )
        layout.addWidget(self.now)
        self.edit = QtWidgets.QKeySequenceEdit()
        self.edit.setObjectName("Fission180KeyEdit")
        if hasattr(self.edit, "setMaximumSequenceLength"):
            self.edit.setMaximumSequenceLength(1)
        if hasattr(self.edit, "setClearButtonEnabled"):
            self.edit.setClearButtonEnabled(True)
        if self.current:
            self.edit.setKeySequence(QtGui.QKeySequence(self.current))
        self.edit.keySequenceChanged.connect(self._changed)
        layout.addWidget(self.edit)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180KeyMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #ffcc66;")
        layout.addWidget(self.message)
        row = QtWidgets.QHBoxLayout()
        self.reset_button = QtWidgets.QPushButton(tr("Reset"))
        self.reset_button.setToolTip(tr("Give the command its default key back"))
        self.reset_button.clicked.connect(self._reset)
        self.clear_button = QtWidgets.QPushButton(tr("Clear", about="empty a field"))
        self.clear_button.setToolTip(tr("No key for this command"))
        self.clear_button.clicked.connect(lambda: self.edit.setKeySequence(QtGui.QKeySequence()))
        self.ok_button = QtWidgets.QPushButton(tr("Override"))  # its widest text sets its width
        self.ok_button.setMinimumWidth(self.ok_button.sizeHint().width() + 12)
        self.ok_button.setText(tr("OK"))
        self.ok_button.setDefault(True)
        self.ok_button.clicked.connect(self._ok)
        self.cancel_button = QtWidgets.QPushButton(tr("Cancel"))
        self.cancel_button.clicked.connect(self.reject)
        # the keys are bound to the main window: it must be the active one again after this
        # dialog (without a window manager nothing gives it back)
        self.finished.connect(lambda _r: _activate_main())
        row.addWidget(self.reset_button)
        row.addWidget(self.clear_button)
        row.addStretch(1)
        row.addWidget(self.ok_button)
        row.addWidget(self.cancel_button)
        layout_items.add_layout(layout, row)
        self._changed()

    def key(self):
        seq = self.edit.keySequence()
        return seq.toString(QtGui.QKeySequence.PortableText) if not seq.isEmpty() else ""

    def _changed(self, *_args):
        try:
            key = self.key()
            taken = core.conflicts(
                self.command, key, config.SHORTCUTS, overrides(), config.PREFERRED
            )
            if key and not core.is_single_key(key):
                self.message.setText(tr("One key please, with Shift, Ctrl or Alt if you like."))
                self.ok_button.setText(tr("OK"))
                self.ok_button.setEnabled(False)
                return
            self.ok_button.setEnabled(True)
            if taken:
                names = tjoin(", ", [label_of(t) for t in taken])
                self.message.setText(
                    tr(
                        "{key} is the key of {others}. Override gives it to {command} and takes it away from {others}.",
                        key=key,
                        others=names,
                        command=self.entry_label,
                    )
                )
                self.ok_button.setText(tr("Override"))
            else:
                self.message.setText("" if key else tr("No key: the command runs from the menus."))
                self.ok_button.setText(tr("OK"))
        except Exception as exc:
            warn("shortcut dialog: %s" % exc)

    def _reset(self):
        try:
            data = core.reset(self.command, config.SHORTCUTS, overrides(), config.PREFERRED)
            save_overrides(data)
            log("shortcut of %s reset" % self.command)
            self.accept()
        except Exception as exc:
            warn("shortcut reset: %s" % exc)

    def _ok(self):
        try:
            key = self.key()
            data = core.assign(
                self.command,
                key,
                config.SHORTCUTS,
                overrides(),
                config.PREFERRED,
                override=True,  # the dialog already said who loses the key
            )
            save_overrides(data)
            log("shortcut of %s: %s" % (self.command, key or "none"))
            self.accept()
        except ValueError as exc:
            self.message.setText(str(exc))
        except Exception as exc:
            warn("shortcut change: %s" % exc)


def _activate_main():
    try:
        main = Gui.getMainWindow()
        main.activateWindow()
        main.raise_()
    except Exception:
        pass


def change_shortcut(entry_label, command):
    """Open the dialog (not blocking: a person can still look at the menus)."""
    try:
        dialog = KeyDialog(entry_label, command)
        dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        dialog.open()
        return dialog
    except Exception as exc:
        warn("Change Keyboard Shortcut: %s" % exc)
        return None


# -- the options menu -----------------------------------------------------------------------------
def options_menu(parent, entry, context=None):
    """Fusion's three-dot menu of a command: Pin to Toolbar or Unpin from Toolbar (when the
    command is in a ribbon group: context = (tab id, group id, labels of its own big icons)),
    Pin to Shortcuts or Unpin from Shortcuts (the command search box, S, of the tab's
    workspace: shortcut_pins), and Change Keyboard Shortcut."""
    menu = QtWidgets.QMenu(parent)
    menu.setObjectName("Fission180CommandOptions")
    label = entry.get("label", "")
    if context is not None:
        tab_id, group_id, built_in = context
        # any command can come off the toolbar, the group's own icons too (Luca, 2026-11-06);
        # the rule and the words are ribbon_pins.option's (VR's Y palette offers the same)
        text, on = ribbon_pins.option(ribbon_pins.load(), tab_id, group_id, label, built_in)
        menu.addAction(text).triggered.connect(
            lambda: set_pinned(tab_id, group_id, label, on, built_in)
        )
    command = command_of(entry)
    workspace = _workspace_of(context)
    # (names of their own: the toolbar's lambda reads `on` when clicked, so the same name here
    # turned its Unpin from Toolbar into a pin, ribbon_customize B)
    box_text, box_on = shortcut_pins.option(shortcut_pins.load(), workspace, command)
    shortcut = menu.addAction(box_text)
    if command is None:
        shortcut.setEnabled(False)
    else:
        shortcut.triggered.connect(lambda: set_shortcut_pinned(workspace, command, box_on, label))
    change = menu.addAction(tr("Change Keyboard Shortcut..."))
    if command is None:
        change.setEnabled(False)
    else:
        change.triggered.connect(lambda: change_shortcut(label, command))
    return menu


def set_pinned(tab_id, group_id, label, on, built_in=()):
    try:
        store = ribbon_pins.load()
        if on:
            store = ribbon_pins.pin(store, tab_id, group_id, label, built_in)
        else:
            store = ribbon_pins.unpin(store, tab_id, group_id, label, built_in)
        ribbon_pins.save(store)
        log("%s %s %s/%s" % ("pinned" if on else "unpinned", label, tab_id, group_id))
    except Exception as exc:
        warn("pin to toolbar: %s" % exc)
    refresh_ribbon()


def _workspace_of(context):
    """The workspace whose search box a command's Pin to Shortcuts pins it to: its ribbon
    tab's, else the one shown."""
    try:
        from . import search_core, search_ui

        if context is not None:
            workspace = search_core.tab_workspace(context[0])
            if workspace:
                return workspace
        return search_ui.current_workspace()
    except Exception:
        return "design"


def set_shortcut_pinned(workspace, command, on, label=""):
    """Pin to Shortcuts (on) / Unpin from Shortcuts: the command is listed first in the
    workspace's command search box (S), or no longer."""
    try:
        store = shortcut_pins.load()
        if on:
            store = shortcut_pins.pin(store, workspace, command)
        else:
            store = shortcut_pins.unpin(store, workspace, command)
        shortcut_pins.save(store)
        log(
            "%s %s %s shortcuts"
            % (label or command, "pinned to" if on else "unpinned from", workspace)
        )
    except Exception as exc:
        warn("pin to shortcuts: %s" % exc)


def reset_all_toolbar(parent=None):
    """Right-click on the ribbon: Reset All Toolbar Customization, after asking (Fusion does
    not ask; its users asked it to)."""
    try:
        answer = QtWidgets.QMessageBox.question(
            parent or Gui.getMainWindow(),
            tr("Reset All Toolbar Customization"),
            tr("Put the toolbar back as it came: every group's own commands, nothing pinned?"),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        if answer != QtWidgets.QMessageBox.Yes:
            return False
        ribbon_pins.save({})
        log("toolbar customization reset")
        refresh_ribbon()
        return True
    except Exception as exc:
        warn("reset toolbar: %s" % exc)
        return False


def reset_for_tests():
    """No changed keys and no pins (a CI shard shares one profile across its scenarios)."""
    import FreeCAD as App

    changed = False
    path = os.path.join(App.getUserAppDataDir(), "Fission180", "shortcuts.json")
    if os.path.isfile(path):
        os.remove(path)
        changed = True
    if ribbon_pins.load():
        ribbon_pins.save({})
        changed = True
    if shortcut_pins.load():
        shortcut_pins.save({})
    if changed:
        rebind()
