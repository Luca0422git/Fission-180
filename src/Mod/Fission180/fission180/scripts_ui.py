# SPDX-License-Identifier: LGPL-2.1-or-later
"""Scripts and Add-Ins (UTILITIES > ADD-INS, Shift+S in Fusion), the dialog and running them.

What a person gets (Fusion's behaviour, sources in docs/fission180/parity/misc.md):
  * one list of the scripts (FreeCAD macros in the scripts folder) and add-ins (a folder with
    a Python file of its name, defining run() and stop()), a filter box above it;
  * Run: a script runs once (one undo step on the open design); an add-in is loaded (run())
    and shows "Running" until Stop (stop()); double-click = Run;
  * Run on Startup: ticked ones run when Fission 180 starts;
  * Create (a script or an add-in from Fission 180's own template, then Edit), Edit (the editor
    named in Preferences > General > API, else FreeCAD's own), the + button (a script from
    elsewhere is copied into the scripts folder), Open File Location (right-click), and
    Get Add-Ons (FreeCAD's Add-on Manager, the nearest thing to Fusion's App Store).
A script or add-in that fails never takes Fission 180 down: the dialog says what went wrong.
"""

import importlib.util
import os
import shutil
import traceback

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, ui_icon, ui_icon_path, warn
from . import scripts_core as core
from .compat import QtCore, QtWidgets
from . import layout_items
from .i18n import tr

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Preferences"  # no-tr
STARTUP_KEY = "RunOnStartup"
# Tests replace these: a function(title, start) -> path for the + button, and the program
# starter for Edit / Open File Location ([program, args...] -> True when started).
FILE_PICKER = None
START_PROGRAM = None
_running = {}  # add-in name -> its loaded module
_state = {"startup_done": False, "dialog": None}


# -- folders and settings -----------------------------------------------------------------------
def scripts_folder():
    try:
        path = App.ParamGet("User parameter:BaseApp/Preferences/Macro").GetString("MacroPath", "")
    except Exception:
        path = ""
    return path or App.getUserMacroDir(True)


def addins_folder():
    from . import preferences_ui

    return preferences_ui.addins_folder()


def _folders():
    return scripts_folder(), addins_folder()


def editor():
    try:
        return App.ParamGet(PREFS).GetString("ScriptEditor", "")
    except Exception:
        return ""


def startup_keys():
    try:
        return core.parse_startup(App.ParamGet(PREFS).GetString(STARTUP_KEY, ""))
    except Exception:
        return set()


def set_startup(entry, on):
    keys = startup_keys()
    key = core.entry_key(entry)
    if on:
        keys.add(key)
    else:
        keys.discard(key)
    App.ParamGet(PREFS).SetString(STARTUP_KEY, core.startup_text(keys))


def entries():
    # (the scripts that come with Fission 180: "SpurGear" opens the Gear tool, the door
    # Fusion's own sample of that name is in tutorials; fission180/samples)
    samples = core.list_scripts(os.path.join(os.path.dirname(__file__), "samples"))
    return samples + core.list_scripts(scripts_folder()) + core.list_addins(addins_folder())


def is_running(entry):
    return entry["kind"] == core.ADDIN and entry["name"] in _running


# -- running ------------------------------------------------------------------------------------
def run_script(entry):
    """Run a script once. Returns (ok, message). What it changes in the open design is one
    undo step ("Script <name>")."""
    doc = App.ActiveDocument
    opened = False
    if doc is not None:
        try:
            doc.openTransaction(tr("Script {name}", name=entry["name"]))
            opened = True
        except Exception:
            opened = False
    namespace = {"__name__": "__main__", "__file__": entry["path"], "__builtins__": __builtins__}
    try:
        with core.own_files_first(os.path.dirname(entry["path"]), _folders()):
            exec(core.program_code(entry["path"]), namespace)
    except BaseException as exc:  # a script may call sys.exit(): never the program's end
        if isinstance(exc, SystemExit) and not exc.code:
            return _ran(entry, doc, opened)  # sys.exit() / exit(0): a normal end
        if opened and doc is not None and _alive_doc(doc):
            try:
                from . import transactions

                transactions.close(doc, abort=True)
            except Exception:
                pass
        text = core.short_error(traceback.format_exc())
        _note("script %s stopped" % entry["name"], text)  # no-tr
        return False, tr("{name} stopped with an error: {error}", name=entry["name"], error=text)
    return _ran(entry, doc, opened)


def _ran(entry, doc, opened):
    """The script ended normally: its changes are one undo step."""
    if opened and _alive_doc(doc):
        try:
            from . import transactions

            transactions.close(doc)
            doc.recompute()
        except Exception:
            pass
    log("script %s ran" % entry["name"])
    return True, tr("{name} ran.", name=entry["name"])


def _note(what, detail):
    """A script's own failure: said in the window; the Report view gets a plain line (its
    details go to Fission 180 > Diagnostics), never an error of Fission 180's."""
    from . import _remember

    log("%s (see Scripts and Add-Ins)" % what)
    _remember("script", "%s: %s" % (what, detail))


def _alive_doc(doc):
    try:
        return doc.Name in App.listDocuments()
    except Exception:
        return False


def start_addin(entry, at_startup=False):
    """Load an add-in and call its run(context). Returns (ok, message)."""
    name = entry["name"]
    if name in _running:
        return True, tr("{name} is running already.", name=name)
    module_name = "fission180_addin_%s" % name
    try:
        spec = importlib.util.spec_from_file_location(module_name, entry["main"])
        module = importlib.util.module_from_spec(spec)
        folder = os.path.dirname(entry["main"])
        # its own helper modules, like Fusion's add-ins
        with core.own_files_first(folder, _folders()):
            spec.loader.exec_module(module)
            run = getattr(module, "run", None)
            if run is None:
                return False, tr("{name} has no run(context) function.", name=name)
            run({"IsApplicationStartup": bool(at_startup)})
    except BaseException:
        text = core.short_error(traceback.format_exc())
        _note("add-in %s did not start" % name, text)  # no-tr
        return False, tr("{name} could not start: {error}", name=name, error=text)
    _running[name] = module
    log("add-in %s started" % name)
    return True, tr("{name} is running.", name=name)


def stop_addin(entry):
    name = entry["name"]
    module = _running.pop(name, None)
    if module is None:
        return True, tr("{name} is not running.", name=name)
    try:
        stop = getattr(module, "stop", None)
        if stop is not None:
            stop({"IsApplicationStartup": False})
    except BaseException:
        text = core.short_error(traceback.format_exc())
        _note("add-in %s stopped" % name, text)  # no-tr
        return False, tr("{name} stopped with an error: {error}", name=name, error=text)
    log("add-in %s stopped" % name)
    return True, tr("{name} stopped.", name=name)


def run_entry(entry, at_startup=False):
    if entry["kind"] == core.ADDIN:
        if is_running(entry) and not at_startup:
            return stop_addin(entry)
        return start_addin(entry, at_startup)
    return run_script(entry)


def run_startup():
    """The Run on Startup ones, once per session (Fission 180's interface turned on)."""
    if _state["startup_done"]:
        return
    _state["startup_done"] = True
    keys = startup_keys()
    if not keys:
        return
    for entry in core.startup_order(entries(), keys):
        try:
            ok, message = run_entry(entry, at_startup=True)
            if not ok:
                commands.tell(message)
        except Exception as exc:
            warn("start-up %s: %s" % (entry["name"], exc))


# -- files ---------------------------------------------------------------------------------------
def start_program(command):
    if START_PROGRAM is not None:
        return START_PROGRAM(command)
    try:
        return bool(QtCore.QProcess.startDetached(command[0], command[1:]))
    except Exception as exc:
        warn("could not start %s: %s" % (command[0], exc))
        return False


def edit_entry(entry):
    """Edit: the editor from the Preferences, else FreeCAD's own macro editor."""
    path = entry["main"] if entry["kind"] == core.ADDIN else entry["path"]
    program = editor()
    if program:
        if start_program([program, path]):
            return True, tr("Opened {file} in {program}.", file=os.path.basename(path), program=os.path.basename(program))
        return False, tr("The editor {program} could not be started (Preferences > General > API).", program=program)
    try:
        Gui.open(path)  # FreeCAD's own Python editor, in a tab of its own
        return True, tr("Opened {file} in FreeCAD's editor.", file=os.path.basename(path))
    except Exception as exc:
        return False, tr("Could not open {file}: {error}", file=os.path.basename(path), error=str(exc))


def open_location(entry):
    folder = entry["path"] if entry["kind"] == core.ADDIN else os.path.dirname(entry["path"])
    if START_PROGRAM is not None:
        return START_PROGRAM(["open-folder", folder])
    try:
        from .compat import QtGui

        return QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))
    except Exception as exc:
        warn("open folder: %s" % exc)
        return False


def create(kind, name, description=""):
    """Write a new script or add-in from the template. Returns its entry."""
    taken = [e["name"] for e in entries() if e["kind"] == kind]
    name = core.check_name(name, kind, taken)
    folder = addins_folder() if kind == core.ADDIN else scripts_folder()
    path, make = core.new_file(kind, folder, name)
    os.makedirs(make or os.path.dirname(path), exist_ok=True)
    text = (core.addin_template if kind == core.ADDIN else core.script_template)(name, description)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    log("%s %s created in %s" % (core.KIND_TITLES[kind].lower(), name, os.path.dirname(path)))
    for entry in entries():
        if entry["kind"] == kind and entry["name"] == name:
            return entry
    raise core.ScriptError(tr("{name} was written but is not listed.", name=name))


def add_existing(path):
    """The + button: a script from elsewhere copied into the scripts folder."""
    if not path or not os.path.isfile(path):
        raise core.ScriptError(tr("The file was not found."))
    if not core.is_script_file(os.path.basename(path)):
        raise core.ScriptError(tr("Pick a script (.FCMacro or .py)."))
    folder = scripts_folder()
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, os.path.basename(path))
    if os.path.abspath(target) != os.path.abspath(path):
        if os.path.exists(target):
            raise core.ScriptError(
                tr("There is already a script called {name}.", name=os.path.splitext(os.path.basename(path))[0])
            )
        shutil.copyfile(path, target)
    for entry in entries():
        if entry["kind"] == core.SCRIPT and os.path.abspath(entry["path"]) == os.path.abspath(
            target
        ):
            return entry
    raise core.ScriptError(tr("The script was copied but is not listed."))


# -- the dialogs ---------------------------------------------------------------------------------
ADDONS = "User parameter:BaseApp/Preferences/Addons"  # no-tr


def addon_manager_allowed(parent=None):
    """Before the Add-on Manager opens for the first time: what it does, and whether to go on.
    FreeCAD's own window for this said "FreeCAD" and looked like nothing else in Fission 180;
    this one asks the same and keeps the answer where FreeCAD's looks for it, so FreeCAD does
    not ask again. True to go on."""
    prefs = App.ParamGet(ADDONS)
    if prefs.GetBool("readWarning2022", False):
        return True
    box = QtWidgets.QMessageBox(parent or Gui.getMainWindow())
    box.setObjectName("Fission180AddonsQuestion")
    box.setWindowTitle(tr("Add-on Manager"))
    box.setIcon(QtWidgets.QMessageBox.Warning)
    box.setText(tr("Add-ons are made by other people, not by Fission 180."))
    box.setInformativeText(
        tr("The Add-on Manager goes online to list them, and an add-on you install runs its own "
        "code on this computer. Nobody has checked that they are safe or that they work here. "
        "Install only what you trust.")
    )
    go = box.addButton(tr("Open Add-on Manager"), QtWidgets.QMessageBox.AcceptRole)
    cancel = box.addButton(tr("Cancel"), QtWidgets.QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec_()
    if box.clickedButton() is not go:
        return False
    prefs.SetBool("readWarning2022", True)
    return True


class CreateDialog(QtWidgets.QDialog):
    """Fusion's Create New Script or Add-In: Script / Add-In, Name, Description."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("Fission180ScriptCreate")
        self.setWindowTitle(tr("Create New Script or Add-In"))
        self.setModal(True)
        form = QtWidgets.QFormLayout(self)
        self.kind = QtWidgets.QComboBox()
        self.kind.setObjectName("Fission180ScriptCreateKind")
        self.kind.addItem(tr("Script"), core.SCRIPT)
        self.kind.addItem(tr("Add-In"), core.ADDIN)
        form.addRow(tr("Type"), self.kind)
        self.name = QtWidgets.QLineEdit()
        self.name.setObjectName("Fission180ScriptCreateName")
        form.addRow(tr("Name"), self.name)
        self.description = QtWidgets.QLineEdit()
        self.description.setObjectName("Fission180ScriptCreateDescription")
        form.addRow(tr("Description"), self.description)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #ff8a80;")
        form.addRow(self.message)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(tr("Create"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.created = None

    def accept(self):
        try:
            self.created = create(
                self.kind.currentData(), self.name.text(), self.description.text()
            )
        except core.ScriptError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return
        except OSError as exc:
            self.message.setText(tr("⚠ It could not be written: {error}", error=str(exc)))
            return
        super().accept()


class ScriptsDialog(QtWidgets.QDialog):
    last = None
    COLUMNS = [tr("Name"), tr("Type"), tr("Run on Startup"), tr("Status")]

    def __init__(self, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        ScriptsDialog.last = self
        self.setObjectName("Fission180Scripts")
        self.setWindowTitle(tr("Scripts and Add-Ins"))
        self.setWindowIcon(ui_icon("parameters"))
        self.resize(620, 460)
        layout = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        self.filter = QtWidgets.QLineEdit()
        self.filter.setObjectName("Fission180ScriptsFilter")
        self.filter.setPlaceholderText(tr("Search"))
        self.filter.textChanged.connect(lambda *_: self._guarded(self.refresh))
        self.add_button = QtWidgets.QPushButton("+")
        self.add_button.setObjectName("Fission180ScriptsAdd")
        self.add_button.setFixedWidth(32)
        self.add_button.setStyleSheet("padding: 4px 0;")  # (the look's own left the + no room)
        self.add_button.setToolTip(tr("Add a script from another folder (it is copied here)"))
        self.add_button.clicked.connect(lambda _=False: self._guarded(self._add))
        top.addWidget(self.filter, 1)
        top.addWidget(self.add_button)
        layout_items.add_layout(layout, top)
        self.list = QtWidgets.QTreeWidget()
        self.list.setObjectName("Fission180ScriptsList")
        self.list.setColumnCount(len(self.COLUMNS))
        self.list.setHeaderLabels(self.COLUMNS)
        self.list.setRootIsDecorated(False)
        self.list.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(
            lambda pos: self._guarded(lambda: self._menu(pos))
        )
        self.list.itemDoubleClicked.connect(lambda *_: self._guarded(self.run_selected))
        self.list.itemChanged.connect(
            lambda item, column: self._guarded(lambda: self._item_changed(item, column))
        )
        self.list.currentItemChanged.connect(lambda *_: self._guarded(self._buttons))
        layout.addWidget(self.list, 1)
        self.where = QtWidgets.QLabel("")
        self.where.setWordWrap(True)
        self.where.setStyleSheet("color: #c3cad4;")
        layout.addWidget(self.where)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180ScriptsMessage")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        row = QtWidgets.QHBoxLayout()
        self.run_button = self._button(tr("Run"), "Fission180ScriptsRun", self.run_selected)
        self.create_button = self._button(tr("Create"), "Fission180ScriptsCreate", self.create_new)
        self.edit_button = self._button(tr("Edit"), "Fission180ScriptsEdit", self.edit_selected)
        self.get_button = self._button(tr("Get Add-Ons"), "Fission180ScriptsGet", self._addon_manager)
        self.get_button.setToolTip(tr("FreeCAD's Add-on Manager: workbenches and macros to install"))
        # (the headset's and the phone's app has no Add-on Manager)
        if "Std_AddonMgr" not in Gui.listCommands():
            self.get_button.hide()
        for button in (self.run_button, self.create_button, self.edit_button):
            row.addWidget(button)
        row.addStretch(1)
        row.addWidget(self.get_button)
        close = self._button(tr("Close"), "Fission180ScriptsClose", self.reject)
        row.addWidget(close)
        layout_items.add_layout(layout, row)
        self._loading = False
        self.refresh()

    def _button(self, text, name, slot):
        button = QtWidgets.QPushButton(text)
        button.setObjectName(name)
        button.clicked.connect(lambda _=False: self._guarded(slot))
        return button

    def _guarded(self, fn):
        try:
            fn()
        except core.ScriptError as exc:
            self.say(str(exc), False)
        except Exception as exc:
            warn("Scripts and Add-Ins: %s" % exc)
            self.say(str(exc), False)

    def say(self, text, ok=True):
        self.message.setStyleSheet("color: %s;" % ("#9fe0a0" if ok else "#ff8a80"))
        self.message.setText(text)

    # -- the list -------------------------------------------------------------------------
    def refresh(self, select=None):
        current = select or self.selected_key()
        self._loading = True
        try:
            self.list.clear()
            keys = startup_keys()
            for entry in entries():
                if not core.matches(entry, self.filter.text()):
                    continue
                item = QtWidgets.QTreeWidgetItem(
                    self.list,
                    [
                        entry["name"],
                        core.KIND_TITLES[entry["kind"]],
                        "",
                        tr("Running") if is_running(entry) else "",
                    ],
                )
                item.setData(0, QtCore.Qt.UserRole, entry)
                item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
                item.setCheckState(
                    2,
                    QtCore.Qt.Checked if core.entry_key(entry) in keys else QtCore.Qt.Unchecked,
                )
                item.setToolTip(0, entry["path"])
                if current and core.entry_key(entry) == current:
                    self.list.setCurrentItem(item)
            for c in range(len(self.COLUMNS)):
                self.list.resizeColumnToContents(c)
        finally:
            self._loading = False
        self.where.setText(tr("Scripts: {scripts}\nAdd-ins: {addins}", scripts=scripts_folder(), addins=addins_folder()))
        self._buttons()

    def selected(self):
        item = self.list.currentItem()
        return item.data(0, QtCore.Qt.UserRole) if item is not None else None

    def selected_key(self):
        entry = self.selected()
        return core.entry_key(entry) if entry else None

    def item_for(self, kind, name):
        for i in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(i)
            entry = item.data(0, QtCore.Qt.UserRole)
            if entry and entry["kind"] == kind and entry["name"] == name:
                return item
        return None

    def _buttons(self):
        entry = self.selected()
        self.run_button.setEnabled(entry is not None)
        self.edit_button.setEnabled(entry is not None)
        self.run_button.setText(tr("Stop") if entry is not None and is_running(entry) else tr("Run"))

    def _item_changed(self, item, column):
        if self._loading or column != 2:
            return
        entry = item.data(0, QtCore.Qt.UserRole)
        if entry is None:
            return
        on = item.checkState(2) == QtCore.Qt.Checked
        try:
            set_startup(entry, on)
            self.say(
                tr("{name} runs when Fission 180 starts.", name=entry["name"])
                if on
                else tr("{name} no longer runs at start-up.", name=entry["name"])
            )
        except Exception as exc:
            warn("Run on Startup: %s" % exc)

    # -- actions --------------------------------------------------------------------------
    def run_selected(self):
        entry = self.selected()
        if entry is None:
            raise core.ScriptError(tr("Pick a script or an add-in first."))
        ok, message = run_entry(entry)
        self.say(message, ok)
        self.refresh(core.entry_key(entry))
        if ok and entry.get("kind") == core.SCRIPT:
            # Fusion's window closes when a script is run (an add-in keeps running and
            # stays listed): left open, it stood over the design and took the keys (M for
            # Move went to its Create button; wave 7, replay-f)
            self.close()

    def edit_selected(self):
        entry = self.selected()
        if entry is None:
            raise core.ScriptError(tr("Pick a script or an add-in first."))
        ok, message = edit_entry(entry)
        self.say(message, ok)

    def create_new(self):
        dialog = CreateDialog(self)
        dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)
        dialog.accepted.connect(lambda: self._guarded(lambda: self._created(dialog.created)))
        dialog.open()
        return dialog

    def _created(self, entry):
        if entry is None:
            return
        self.refresh(core.entry_key(entry))
        self.say(
            tr("Add-In {name} created. Edit opens it.", name=entry["name"])
            if entry["kind"] == core.ADDIN
            else tr("Script {name} created. Edit opens it.", name=entry["name"])
        )

    def _add(self):
        def pick():
            if FILE_PICKER is not None:
                return FILE_PICKER(tr("Add Script"), scripts_folder())
            path, _f = QtWidgets.QFileDialog.getOpenFileName(
                self, tr("Add Script"), os.path.expanduser("~"), tr("Scripts (*.FCMacro *.py)")
            )
            return path

        try:
            path = pick()
            if not path:
                return
            entry = add_existing(path)
            self.refresh(core.entry_key(entry))
            self.say(tr("{name} added.", name=entry["name"]))
        except core.ScriptError as exc:
            self.say(str(exc), False)
        except OSError as exc:
            self.say(tr("It could not be copied: {error}", error=str(exc)), False)

    def _addon_manager(self):
        try:
            if not addon_manager_allowed(self):
                return
            Gui.runCommand("Std_AddonMgr")
        except Exception as exc:
            self.say(tr("The Add-on Manager could not open: {error}", error=str(exc)), False)

    def _menu(self, pos):
        item = self.list.itemAt(pos)
        if item is None:
            return
        self.list.setCurrentItem(item)
        entry = item.data(0, QtCore.Qt.UserRole)
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180ScriptsMenu")
        run = menu.addAction(tr("Stop") if is_running(entry) else tr("Run"))
        edit = menu.addAction(tr("Edit"))
        where = menu.addAction(tr("Open File Location"))
        chosen = menu.exec_(self.list.viewport().mapToGlobal(pos))
        if chosen is run:
            self._guarded(self.run_selected)
        elif chosen is edit:
            self._guarded(self.edit_selected)
        elif chosen is where:
            open_location(entry)


def show():
    dialog = _state.get("dialog")
    try:
        if dialog is not None and dialog.isVisible():
            dialog.refresh()
            dialog.raise_()
            dialog.activateWindow()
            return dialog
    except RuntimeError:
        pass
    dialog = ScriptsDialog()
    _state["dialog"] = dialog

    def closed(*_):
        from . import preferences_ui

        QtCore.QTimer.singleShot(0, preferences_ui.refocus_main)

    dialog.finished.connect(closed)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog


class ScriptsCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Scripts and Add-Ins"),
            "ToolTip": tr("Run, create and edit scripts and add-ins; choose which run at start-up"),
            "Pixmap": ui_icon_path("parameters"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            show()
        except Exception as exc:
            warn("Scripts and Add-Ins: %s" % exc)
            commands.tell(tr("Scripts and Add-Ins could not open: {error}", error=str(exc)))


COMMANDS = {"Fission180_ScriptsAddIns": ScriptsCommand}
