# SPDX-License-Identifier: LGPL-2.1-or-later
"""Save with versions, the version history, autosave with crash recovery, the Data Panel
and Insert Design: Fusion's file handling on local folders (outline 7.15).

Behaviour copied from Fusion (sources in docs/fission180/parity/versions.md):
  * Ctrl+S / the Save button: a design without a file asks for a Name and a Location
    (project folder, New Folder); a saved design asks for a Version Description (Enter
    skips it) and every save becomes the next version (v1, v2, ...).
  * Version History: the list of versions; Open shows an older version read-only (Save is
    blocked there, like Fusion's out-of-date design); Promote ("Save As Latest") makes an
    older version the newest, as a new version, the later ones stay in the list.
  * A recovery copy of every changed design every few minutes (not while a command runs;
    Ctrl+Shift+S writes one now); at the next start after a crash: "Recover unsaved work?".
  * The Data Panel (data_panel_ui.py): the project folder's folders and designs with
    thumbnails and version badges, search, sort, details (versions, Uses, Used In),
    double-click opens, New Folder, right-click for Open / Version History / Insert /
    Rename / Move / Copy / Delete; a design dragged into an open design comes in as a copy
    (insert_copy).
  * Milestones: a version marked as one (the Save dialog's Milestone box, or Version
    History > Mark as Milestone); Version History lists them (Milestones only) and opens one.
  * Closing a changed design: Automatic version on close (Fusion's default) saves the changes
    as a version; with it off (or a design never saved) Fission 180 asks Save / Don't Save /
    Cancel, also when Fission 180 is quit.
  * Out of date: an inserted design or a Derive's source saved again (or an older version
    open) shows the Out-of-Date button in the application bar: Get Latest brings them in.

The logic that needs no Qt or FreeCAD (stores, recovery files, summaries) is versions.py.
"""

import os
import shutil
import sys
import tempfile
import threading
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import (
    busy, change_log, commands, design_save, dialog_enter, log, os_files, recovery_core, theme, turns, ui_icon, unread,
    warn,
)  # fmt: skip
from . import versions as core
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items, mirror
from .number_box import WholeBox
from .i18n import tfmt, tjoin, tr, trn

# Tests put a function() -> path here instead of the Data Panel's Upload file dialog.
UPLOAD_PICKER = None

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"  # no-tr
FREECAD_DOC_PREFS = "User parameter:BaseApp/Preferences/Document"  # no-tr
BACKUP = "User parameter:BaseApp/Preferences/Mod/Fission180/FilesBackup"  # no-tr
# FreeCAD's own autosave is off while Fission 180 is on: Fission 180's recovery copies replace it
# (two autosavers would write every design twice and show two recovery dialogs after a
# crash). The user's own value comes back when Fission 180 is off (theme.keep_and_set).
# (wave 7) RecoveryEnabled too: it is what makes FreeCAD look for its own autosaves of a
# crashed session when it starts and put up its "Document Recovery" dialog, beside Fission
# 180's "Recover unsaved work?" (book parity report, Finger Surfboard). Switching
# AutoSaveEnabled off does not stop the autosave timer of the session it is switched off in
# (FreeCAD reads it at start-up only, and by then a normal quit has given the person's own value back): _NoSecondCopy does.
FREECAD_SETTINGS = [
    (FREECAD_DOC_PREFS, "Bool", "AutoSaveEnabled", False),
    (FREECAD_DOC_PREFS, "Bool", "RecoveryEnabled", False),
]
RECOVERED_DESCRIPTION = tr("Recovered after a crash")

_state = {
    "on": False,
    "watch": None,
    "recovery": None,
    "checked": False,  # the start-up check for unsaved work ran in this session
    "panel": None,
    "dock": None,
}
_pending = {}  # document name -> description of the version its running save records
_pending_milestone = {}  # document name -> True when that version is a milestone
_record_now = set()  # documents whose save records its version itself (closing, quitting)
_version_docs = {}  # document name -> (design file, version number): an older version open
_recovered = {}  # document name -> recovery key of the copy it was opened from
_damaged = {}  # document name -> what is wrong with the file it was opened from
_dialogs = {}  # open dialogs by key (one Save dialog per design, one history per file)


# -- settings ----
def prefs():
    return App.ParamGet(PREFS)


def panel_folder():
    """The folder the Data Panel shows (or showed last), while it is a folder of the project
    folder or of a connected place; else None. A new design is saved there by default
    (Fusion saves into the project and folder open in the Data Panel: book parity report)."""
    try:
        panel_ = _state.get("panel")
        folder = panel_.folder if _alive(panel_) else prefs().GetString("DataPanelFolder", "")
        from . import locations_ui

        # (never a wait on a network drive: the last Data Panel folder on an offline NAS held
        # every Save and Export, Luca 2026-11-22)
        if not folder or not locations_ui.isdir_now(folder):
            return None
        if core.inside(project_folder(), folder):
            return folder
        from . import locations_ui

        for place in locations_ui.all_places():
            if place.get("root") and core.inside(place["root"], folder):
                return folder
    except Exception as exc:
        log("the Data Panel's folder: %s" % exc)
    return None


def start_folder(doc=None):
    """Where a file dialog of Fission 180 starts (Export, Save As DXF, Capture Image...): the
    design's own folder, else the folder open in the Data Panel, else the project folder
    (it was the home folder or wherever FreeCAD was last: book parity report)."""
    try:
        doc = doc or App.ActiveDocument
        if doc is not None and doc.FileName:
            folder = os.path.dirname(doc.FileName)
            from . import locations_ui

            if locations_ui.isdir_now(folder):
                return folder
    except Exception:
        pass
    folder = panel_folder() or project_folder()
    try:
        from . import locations_ui

        if locations_ui.isdir_now(folder):
            return folder
    except Exception:
        pass
    return os.path.expanduser("~")


# QUEST HOOK (fission180/quest_android.py): on Android, the folder designs go to by default when
# Fission may use the shared Documents folder (Luca's choice); None everywhere else (the PC).
QUEST_DESIGNS_FOLDER = None


def standard_designs_folder():
    """<Documents>/Fission 180 Designs, Documents as Qt finds it (on Android: the app's own folder,
    which Android deletes with the app)."""
    try:
        documents = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.DocumentsLocation)
    except Exception:
        documents = ""
    return os.path.join(documents or os.path.expanduser("~"), "Fission 180 Designs")


def default_project_folder():
    return QUEST_DESIGNS_FOLDER or standard_designs_folder()


def project_folder():
    """The folder the Data Panel shows and git versions live in (the owner's NAS folder)."""
    try:
        value = prefs().GetString("ProjectFolder", "")
    except Exception:
        value = ""
    return value or default_project_folder()


def set_project_folder(path):
    prefs().SetString("ProjectFolder", path or "")


def autosave_minutes():
    try:
        return core.clamp_minutes(prefs().GetInt("AutosaveMinutes", core.DEFAULT_AUTOSAVE_MINUTES))
    except Exception:
        return core.DEFAULT_AUTOSAVE_MINUTES


def autosave_interval_ms():
    """Milliseconds between recovery copies. Tests set AutosaveTestSeconds for a short wait."""
    try:
        seconds = prefs().GetInt("AutosaveTestSeconds", 0)
    except Exception:
        seconds = 0
    if seconds > 0:
        return seconds * 1000
    return autosave_minutes() * 60 * 1000


def ask_description():
    """Fusion asks for a version description on every save of a saved design (and has no
    way to turn it off). Fission 180 keeps that as the default and offers the switch."""
    try:
        return prefs().GetBool("AskDescription", True)
    except Exception:
        return True


def use_git():
    try:
        return prefs().GetBool("UseGit", True)
    except Exception:
        return True


def version_on_close():
    """Fusion's Automatic version on close (Preferences > General, on by default): closing a
    saved design with changes saves them as a version without asking."""
    try:
        return prefs().GetBool("VersionOnClose", True)
    except Exception:
        return True


def user_dir():
    return App.getUserAppDataDir()


def saving_folder():
    return os.path.join(user_dir(), "Fission180", "saving")


def recovery_folder():
    return core.recovery_folder(user_dir())


def store_of(path):
    """The version store of a design file, with what was decided logged."""
    notes = []
    git = use_git()
    if git:
        from . import locations_ui

        # FISSION180 places (M2): a cloud app syncing a .git folder breaks the repository
        git = locations_ui.git_allowed(path)
        if not git:
            notes.append("%s is in a folder a cloud app syncs: versions kept as copies" % path)  # no-tr (the log)
    store = core.store_for(
        path, project_folder(), git, os.path.join(user_dir(), "Fission180", "versions"), notes
    )
    for note in notes:
        log("versions: %s" % note)
    return store


# -- documents ----
def _main():
    return Gui.getMainWindow()


def gui_doc(doc):
    try:
        return Gui.getDocument(doc.Name)
    except Exception:
        return None


def is_modified(doc):
    gd = gui_doc(doc)
    try:
        return bool(gd is not None and gd.Modified)
    except Exception:
        return False


def set_modified(doc, value):
    gd = gui_doc(doc)
    try:
        if gd is not None:
            gd.Modified = bool(value)
    except Exception as exc:
        warn("could not mark %s as %s: %s" % (doc.Label, "changed" if value else "saved", exc))


def version_of(doc):
    """(design file, version number) when `doc` is an older version opened read-only."""
    return _version_docs.get(doc.Name) if doc is not None else None


def doc_for_file(path):
    """The open document saved as `path` (not an older version of it), or None."""
    for name in App.listDocuments():
        doc = App.getDocument(name)
        if doc is not None and name not in _version_docs and core.same_path(doc.FileName, path):
            return doc
    return None


def _alive(widget):
    try:
        return widget is not None and widget.isVisible()
    except RuntimeError:
        return False


def _refocus_main():
    """Make the main window the active window again and give the 3D view the keyboard."""
    try:
        main = _main()
        main.activateWindow()
        gdoc = Gui.ActiveDocument
        view = gdoc.ActiveView if gdoc is not None else None
        if view is not None:
            try:
                view.setFocus()
            except Exception:
                pass
    except Exception as exc:
        warn("focus after a dialog: %s" % exc)


def _show(dialog, key):
    """Show a dialog (non-blocking: scenario timers keep running, nothing nests event
    loops) and remember it under key; an open one for the same key is raised instead."""
    old = _dialogs.get(key)
    if _alive(old):
        old.raise_()
        old.activateWindow()
        return old
    _dialogs[key] = dialog
    dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)

    def closed(_result=0, k=key):
        _dialogs.pop(k, None)
        # The keys (Ctrl+S, E, Q...) belong to the main window: without a window manager
        # (a virtual screen, some Linux set-ups) nothing makes it the active window again
        # after a dialog closes, and every key was dead until a click. Done here.
        QtCore.QTimer.singleShot(0, _refocus_main)

    dialog.finished.connect(closed)
    if dialog.isModal():
        dialog.open()
    else:
        dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog


def _enter_button(button):
    """Make `button` its dialog's Enter button (its default), whatever order the platform puts
    the dialog's buttons in: dialog_enter.enter_button (the why is there). Call it once its
    button box is in the dialog's layout. Without it Enter in the Save window closed it without
    saving on Android, macOS and GNOME (Luca on the Quest, 2026-12-15; scenario save_enter)."""
    return dialog_enter.enter_button(button)


# -- the Save dialog (Name, Location) ----
class SaveDialog(QtWidgets.QDialog):
    """Fusion's Save dialog for a design that has no file yet (and Save As): Name, Location
    (the project folder or a folder in it, New Folder), Save. The first save makes v1."""

    def __init__(self, doc, save_as=False):
        super().__init__(_main())
        self.setObjectName("Fission180SaveDialog")
        self.setWindowTitle(tr("Save As") if save_as else tr("Save"))
        self.setModal(True)
        self.setMinimumWidth(460)
        self.doc_name = doc.Name
        self.result_path = None
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.name = QtWidgets.QLineEdit()
        self.name.setObjectName("Fission180SaveName")
        self.name.setPlaceholderText(tr("Name of the design"))
        form.addRow(tr("Name"), self.name)
        # FISSION180 places (M2): This computer, the clouds and NAS connected; picking one puts
        # its folder in Location
        self.place = QtWidgets.QComboBox()
        self.place.setObjectName("Fission180SavePlace")
        form.addRow(tr("Place", about="noun: where files are kept, this computer or a cloud"), self.place)
        row = QtWidgets.QHBoxLayout()
        self.location = QtWidgets.QLineEdit()
        self.location.setObjectName("Fission180SaveLocation")
        self.location.setPlaceholderText(tr("Folder"))
        browse = QtWidgets.QToolButton()
        browse.setText("...")
        browse.setToolTip(tr("Choose another folder"))
        browse.clicked.connect(self._pick_location)
        self.new_folder = QtWidgets.QPushButton(tr("New Folder"))
        self.new_folder.setObjectName("Fission180SaveNewFolder")
        self.new_folder.setToolTip(tr("Make a new folder inside the location and save there"))
        self.new_folder.clicked.connect(self._new_folder)
        row.addWidget(self.location, 1)
        row.addWidget(browse)
        row.addWidget(self.new_folder)
        form.addRow(tr("Location"), row)
        layout_items.add_layout(layout, form)
        # (wave 7) Fusion's Save shows the projects and folders in the dialog itself: click
        # one and the design is saved there (the "..." chooser is for a folder elsewhere)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180SaveFolders")
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumHeight(170)
        self.tree.setToolTip(tr("The projects and folders of this place: click where to save"))
        self.tree.itemExpanded.connect(self._fill_children)
        self.tree.currentItemChanged.connect(self._tree_chosen)
        self.tree.itemChanged.connect(self._tree_renamed)
        layout.addWidget(self.tree, 1)
        self._tree_root = None
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #ff8a80;")
        layout.addWidget(self.message)
        buttons = QtWidgets.QDialogButtonBox()
        self.save = buttons.addButton(tr("Save"), QtWidgets.QDialogButtonBox.AcceptRole)
        self.save.setObjectName("Fission180SaveButton")
        buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        # Enter (in the name, the location, the folder list) is Save, never New Folder (it made a
        # folder: the Quest journey test found it) nor Cancel (on Android, macOS and GNOME it
        # closed the window without saving: _enter_button).
        self.new_folder.setAutoDefault(False)
        _enter_button(self.save)
        # Defaults: the design's own folder when it has one, else the project folder (This
        # computer on Home: Luca, 2026-10-19, saves went to the last folder used and Home
        # did not show them); a name that is free in that folder.
        older = version_of(doc)  # an older version opened read-only: its design's place
        design_file = older[0] if older else doc.FileName
        folder = os.path.dirname(design_file) if design_file else ""
        # (wave 7) a design without a file: the folder open in the Data Panel
        folder = folder or panel_folder() or project_folder()
        self.location.setText(folder)
        base = core.clean_name(core.design_name(design_file) if design_file else doc.Label)
        base = base or "Design"
        if save_as and doc.FileName:
            base = core.unique_name(folder, base + " copy", core.DESIGN_SUFFIX)
        else:
            base = core.unique_name(folder, base, core.DESIGN_SUFFIX)
        self.name.setText(base)
        self.name.selectAll()
        self.name.setFocus()
        self._fill_places(folder)
        self.place.activated.connect(self._place_chosen)
        self.location.textChanged.connect(self._match_place)
        self.location.textChanged.connect(self._show_in_tree)
        self._show_in_tree(folder)

    # -- the folders of the place, in the dialog
    def _place_root(self, folder):
        """The root of the place `folder` is in (the innermost), or None (a folder elsewhere:
        the tree then shows the project folder with nothing selected)."""
        best = None
        for i in range(self.place.count()):
            root = self.place.itemData(i)
            if root and core.inside(root, folder) and (best is None or len(root) > len(best)):
                best = root
        return best

    def _folder_item(self, parent, name, path, root=False):
        item = QtWidgets.QTreeWidgetItem(parent, [name])
        item.setData(0, QtCore.Qt.UserRole, path)
        project = (
            not root and self._tree_root and core.same_path(os.path.dirname(path), self._tree_root)
        )
        item.setIcon(0, ui_icon("project" if project else "folder"))
        # filled when it is opened: a NAS is not walked whole, nor looked into just to know
        # whether a folder has folders (the arrow goes once it is opened and has none)
        item.setChildIndicatorPolicy(QtWidgets.QTreeWidgetItem.ShowIndicator)
        item.setData(0, QtCore.Qt.UserRole + 1, False)
        return item

    def _fill_children(self, item):
        if item.data(0, QtCore.Qt.UserRole + 1):
            return
        self.tree.blockSignals(True)
        try:
            item.setData(0, QtCore.Qt.UserRole + 1, True)
            folders, _designs = core.list_folder(item.data(0, QtCore.Qt.UserRole))
            for folder in folders:
                self._folder_item(item, folder["name"], folder["path"])
            item.setChildIndicatorPolicy(QtWidgets.QTreeWidgetItem.DontShowIndicatorWhenChildless)
        finally:
            self.tree.blockSignals(False)

    def _tree_item(self, folder):
        """The tree's row of `folder` (the rows down to it are filled and opened), or None."""
        item = self.tree.topLevelItem(0)
        if item is None or not core.inside(self._tree_root, folder):
            return None
        rel = os.path.relpath(os.path.abspath(folder), os.path.abspath(self._tree_root))
        for part in [p for p in rel.split(os.sep) if p not in ("", ".")]:
            self._fill_children(item)
            found = None
            for i in range(item.childCount()):
                if item.child(i).text(0).lower() == part.lower():
                    found = item.child(i)
                    break
            if found is None:
                return None
            item.setExpanded(True)
            item = found
        return item

    def _show_in_tree(self, folder):
        """The tree follows the Location (typed, chosen with "...", a place picked)."""
        try:
            folder = (folder or "").strip()
            root = self._place_root(folder) if folder else None
            root = root or project_folder()
            from . import locations_ui

            if locations_ui.is_remote(root) and not locations_ui.isdir_now(root):
                # (an offline NAS: no listing of its folders, that would hold the window)
                self.tree.clear()
                self._tree_root = None
                self.message.setText(
                    tr("{root} is not reachable now (is the NAS on, this computer on its network?).", root=root)
                )
                return
            self.tree.blockSignals(True)
            try:
                if self._tree_root is None or not core.same_path(root, self._tree_root):
                    self.tree.clear()
                    self._tree_root = root
                    top = self._folder_item(self.tree, tr("Project"), root, root=True)
                    self._fill_children(top)
                    top.setExpanded(True)
                item = self._tree_item(folder) if folder and os.path.isdir(folder) else None
                self.tree.setCurrentItem(item)
                if item is not None:
                    self.tree.scrollToItem(item)
            finally:
                self.tree.blockSignals(False)
        except Exception as exc:
            warn("save dialog: folders: %s" % exc)

    def _tree_chosen(self, item, _previous=None):
        try:
            if item is not None:
                path = item.data(0, QtCore.Qt.UserRole)
                if path and not core.same_path(path, self.location.text().strip()):
                    self.location.setText(path)
                self.message.setText("")
        except Exception as exc:
            warn("save dialog: %s" % exc)

    def _tree_renamed(self, item, _column=0):
        """A folder's name typed in the tree (New Folder opens it at once)."""
        try:
            path = item.data(0, QtCore.Qt.UserRole)
            if not path or item.parent() is None:
                return
            old, new = os.path.basename(path), " ".join(item.text(0).split())
            if new == old:
                return
            from . import data_panel_core as dp

            refusal = dp.name_refusal(os.path.dirname(path), new, old)
            self.tree.blockSignals(True)
            try:
                if refusal:
                    item.setText(0, old)
                    self.message.setText(refusal)
                    return
                target = os.path.join(os.path.dirname(path), new)
                rename_folder(path, target)
                item.setText(0, new)
                item.setData(0, QtCore.Qt.UserRole, target)
            finally:
                self.tree.blockSignals(False)
            self.message.setText("")
            self.location.setText(target)
            panel_ = _state.get("panel")
            if _alive(panel_):
                panel_.refresh()
        except Exception as exc:
            item.setText(0, os.path.basename(item.data(0, QtCore.Qt.UserRole) or ""))
            self.message.setText(tr("The folder could not be renamed: {error}", error=str(exc)))

    def _fill_places(self, folder):
        try:
            from . import locations_core, locations_ui

            for place in locations_ui.all_places():
                status = locations_ui.status(place)
                offline = place["kind"] != "local" and status == locations_core.OFFLINE
                label = tr("{place} (offline)", place=place["name"]) if offline else place["name"]
                self.place.addItem(label, place["root"])
            self._match_place(folder)
        except Exception as exc:
            warn("save dialog: places: %s" % exc)

    def _place_chosen(self, index):
        root = self.place.itemData(index)
        if root:
            self.location.setText(root)

    def _match_place(self, folder):
        """The Place row shows the place the Location is in (the innermost)."""
        best, size = -1, -1
        for i in range(self.place.count()):
            root = self.place.itemData(i)
            if root and core.inside(root, folder) and len(root) > size:
                best, size = i, len(root)
        self.place.blockSignals(True)
        self.place.setCurrentIndex(best)
        self.place.blockSignals(False)

    def _pick_location(self):
        try:
            start = self.location.text() or project_folder()
            path = QtWidgets.QFileDialog.getExistingDirectory(self, tr("Location"), start)
            if path:
                self.location.setText(path)
        except Exception as exc:
            warn("choosing a folder: %s" % exc)

    def _new_folder(self):
        try:
            parent = self.location.text().strip() or project_folder()
            os.makedirs(parent, exist_ok=True)
            path = core.new_folder(parent)
            # the tree is read again from the new folder's parent down
            self._tree_root = None
            self.location.setText(path)
            self.message.setText("")
            log("made the folder %s" % path)
            item = self._tree_item(path)
            if item is not None:  # (wave 7) its name is typed at once, in the tree
                self.tree.blockSignals(True)
                item.setFlags(item.flags() | QtCore.Qt.ItemIsEditable)
                self.tree.blockSignals(False)
                self.tree.setCurrentItem(item)
                self.tree.editItem(item, 0)
        except Exception as exc:
            self.message.setText(tr("The folder could not be made: {error}", error=str(exc)))

    def accept(self):
        try:
            name = core.typed_name(self.name.text())
            folder = self.location.text().strip()
            if not name:
                self.message.setText(tr("Give the design a name."))
                return
            if not folder:
                self.message.setText(tr("Choose a folder to save in."))
                return
            if not core.writable_folder(folder):
                self.message.setText(
                    tr("The folder {folder} cannot be written. Choose another one.", folder=folder)
                )
                return
            long = os_files.too_long(folder, name, core.DESIGN_SUFFIX)
            if long:
                self.message.setText(long)
                return
            path = core.design_path(folder, name)
            doc = App.getDocument(self.doc_name) if self.doc_name in App.listDocuments() else None
            if os.path.exists(path) and not (
                doc is not None and core.same_path(path, doc.FileName)
            ):
                self.message.setText(
                    tr("There is already a design called {name} in this folder. Choose another name.", name=name)
                )
                return
            self.result_path = path
        except Exception as exc:
            self.message.setText(str(exc))
            return
        super().accept()


# -- the version description ----
class VersionDialog(QtWidgets.QDialog):
    """Fusion's Save dialog for a saved design: the Version Description (optional; Enter
    saves without one) and Save. With `note` it is Fusion's "Save As Latest" (Promote)."""

    def __init__(self, title, note="", default="", placeholder="", milestone=False):
        super().__init__(_main())
        self.setObjectName("Fission180VersionDialog")
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(440)
        layout = QtWidgets.QVBoxLayout(self)
        if note:
            label = QtWidgets.QLabel(note)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addWidget(QtWidgets.QLabel(tr("Version Description")))
        self.description = QtWidgets.QLineEdit(default)
        self.description.setObjectName("Fission180VersionDescription")
        self.description.setPlaceholderText(
            placeholder or tr("What changed in this version (optional). Enter saves.")
        )
        self.description.returnPressed.connect(self.accept)
        layout.addWidget(self.description)
        self.milestone = None
        if milestone:
            # Fusion's save dialog: Milestone marks an important version (a release, a print)
            self.milestone = QtWidgets.QCheckBox(tr("Milestone"))
            self.milestone.setObjectName("Fission180VersionMilestone")
            self.milestone.setToolTip(
                tr("Mark this version as a milestone: Version History can list only those")
            )
            layout.addWidget(self.milestone)
        buttons = QtWidgets.QDialogButtonBox()
        self.save = buttons.addButton(tr("Save"), QtWidgets.QDialogButtonBox.AcceptRole)
        self.save.setObjectName("Fission180VersionSave")
        buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        _enter_button(self.save)  # (Enter on Milestone too, whatever the platform's button order)
        self.description.setFocus()

    def text(self):
        return self.description.text().strip()

    def is_milestone(self):
        return bool(self.milestone is not None and self.milestone.isChecked())


class OlderVersionDialog(QtWidgets.QDialog):
    """Save pressed on an older version opened read-only. Fusion blocks Save there and
    offers Save As Latest; a copy can also be saved as a new design."""

    def __init__(self, doc, path, number):
        super().__init__(_main())
        self.setObjectName("Fission180OlderVersionDialog")
        self.setWindowTitle(tr("Save"))
        self.setModal(True)
        self.choice = None
        layout = QtWidgets.QVBoxLayout(self)
        text = QtWidgets.QLabel(
            tr("This is v{number} of {design}, opened read-only. A newer version exists.\n\n"
            "Make this version the newest (Save As Latest), or save it as a new design.", number=number,
            design=core.design_name(path))
        )
        text.setWordWrap(True)
        layout.addWidget(text)
        buttons = QtWidgets.QDialogButtonBox()
        latest = buttons.addButton(tr("Save As Latest"), QtWidgets.QDialogButtonBox.AcceptRole)
        latest.setObjectName("Fission180OlderSaveAsLatest")
        copy = buttons.addButton(tr("Save As New Design"), QtWidgets.QDialogButtonBox.ActionRole)
        copy.setObjectName("Fission180OlderSaveAs")
        buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        latest.clicked.connect(lambda: self._pick("latest"))
        copy.clicked.connect(lambda: self._pick("copy"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _pick(self, choice):
        self.choice = choice
        self.accept()


# -- damaged files ----
class DamagedDialog(QtWidgets.QDialog):
    """A design file that is damaged. FreeCAD opened it without a word, some parts empty, and the
    next save (or the automatic version on close) put that over the file."""

    def __init__(self, path, what, opened, versions):
        super().__init__(_main())
        self.setObjectName("Fission180DamagedDialog")
        self.setWindowTitle(tr("Damaged design"))
        self.setModal(True)
        self.setMinimumWidth(460)
        self.choice = None
        words = [tr("{design} is damaged: {what}.", design=core.design_name(path), what=what), ""]
        if opened:
            words.append(
                tr("What could be read is open, but parts of the design may be missing or empty. "
                "The file is left as it is: saving asks for a new name.")
            )
        else:
            words.append(tr("It could not be opened. The file is left as it is."))
        if versions:
            words += ["", trn("Version History has {n} saved version of it.", "Version History has {n} saved versions of it.", versions)]
        layout = QtWidgets.QVBoxLayout(self)
        text = QtWidgets.QLabel(tjoin("\n", words))
        text.setWordWrap(True)
        layout.addWidget(text)
        buttons = QtWidgets.QDialogButtonBox()
        ok = buttons.addButton(QtWidgets.QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        self.history = None
        if versions:
            self.history = buttons.addButton(tr("Version History"), QtWidgets.QDialogButtonBox.ActionRole)
            self.history.setObjectName("Fission180DamagedHistory")
            self.history.clicked.connect(self._history)
        layout.addWidget(buttons)
        _enter_button(self.history or ok)

    def _history(self):
        self.choice = "history"
        self.accept()


def _say_damaged(path, what, opened):
    warn("%s is damaged: %s" % (path, what))
    try:
        count = len(store_of(path).versions())
    except Exception:
        count = 0
    dialog = DamagedDialog(path, what, opened, count)
    dialog.accepted.connect(lambda: show_history(path) if dialog.choice == "history" else None)
    _show(dialog, "damaged:" + path)


_health = {}  # document name -> the check of its file: {"path", "what" once known}


def _check_health(doc):
    """(doc_opened) The file of a design just opened is looked over on a worker thread; a
    damaged one is said, and never saved over."""
    try:
        name, path = doc.Name, doc.FileName
        if not path or name in _version_docs or _health.get(name, {}).get("path") == path:
            return
        if core.inside(recovery_folder(), path):
            return
        if design_save.STATE["saving"] == name:
            return  # (its first save: it has its file's name by now, and the file is still on its way there)
        check = _health[name] = {"path": path}
        check["here"] = [obj.Name for obj in doc.Objects]
        _look_over(name, check)
    except Exception as exc:
        warn("looking over %s: %s" % (getattr(doc, "Label", "?"), exc))


def _look_over(name, check):
    import threading

    from . import locations_ui

    path = check["path"]
    full = not locations_ui.is_remote(path)  # (60 MB are not read twice over a network)
    check["saves"] = design_save.STATE["begun"]

    def look():
        check["left"] = unread.missing(unread.in_file(path), check["here"])
        check["what"] = design_save.damage(path, full)

    threading.Thread(target=look, name="Fission180Health", daemon=True).start()
    QtCore.QTimer.singleShot(50, lambda: _health_known(name, check))


def _health_known(name, check):
    try:
        doc = _document(name)
        if doc is None or _health.get(name) is not check:
            return
        if "what" not in check or (check["what"] and design_save.saving()):
            QtCore.QTimer.singleShot(200, lambda: _health_known(name, check))
            return
        if check["what"] and check["saves"] != design_save.STATE["begun"]:
            del check["what"]  # (a save wrote the file while it was looked at: half of it was seen, or none)
            _look_over(name, check)
            return
        check["taken"] = True
        if check["what"] and core.same_path(doc.FileName, check["path"]):
            _damaged[name] = check["what"]
            if _has_views(doc):
                _say_damaged(check["path"], check["what"], True)
            else:
                warn("%s is damaged: %s" % (check["path"], check["what"]))
        elif check.get("left") and core.same_path(doc.FileName, check["path"]):
            words = unread.opened(name, unread.unknown(check["left"]))
            if words and _has_views(doc):
                commands.tell(words)
    except Exception as exc:
        warn("a damaged design: %s" % exc)


def must_ask(doc):
    """Why this design's file may not be written without asking the person, or ""."""
    from . import locations_ui

    if doc.Name in _damaged:
        return tr("it was opened from a damaged file")
    if locations_ui.is_read_only(doc):
        return tr("it was opened read-only")
    if locations_ui.changed_elsewhere(doc):
        return tr("its file was saved by somebody else since it was opened")
    return ""


# -- saving ----
@busy.says(lambda doc, after=None: tr("Saving {design}", design=doc.Label))
def save_design(doc, after=None):
    """Fusion's Save for `doc`: Name + Location for a design without a file, the Version
    Description for a saved one; every save records a version. `after()` runs once the
    save is done (used by Insert Design, which needs a saved owner)."""
    if doc is None:
        commands.tell(tr("Nothing to save: no design is open."))
        return
    try:  # a component edited in place: its changes go to its own design first (Fusion)
        from . import edit_in_place_ui

        if not edit_in_place_ui.save_before(doc):
            return  # (the reason was said)
    except Exception as exc:
        warn("save: Edit In Place: %s" % exc)
    older = version_of(doc)
    if older:
        path, number = older
        dialog = OlderVersionDialog(doc, path, number)

        def chosen():
            if dialog.choice == "latest":
                promote(path, number_to_info(path, number), from_doc=doc)
            elif dialog.choice == "copy":
                save_design_as(doc)

        dialog.accepted.connect(chosen)
        _show(dialog, "save:" + doc.Name)
        return
    if doc.Name in _damaged:
        commands.tell(
            tr("{design} was opened from a damaged file: it is saved as a new design.", design=doc.Label)
        )
        save_design_as(doc, after)
        return
    from . import locations_ui

    if not locations_ui.before_save(doc, lambda: save_design(doc, after), after):
        return  # (changed on another computer: its question saves, or not)
    # The document's name is taken now: the design may be closed while the dialog is open
    # (the lambda then read `doc.Name` from a deleted object: ReferenceError), and
    # _first_save / _save_version look the document up by name and do nothing when gone.
    name = doc.Name
    if not doc.FileName:
        dialog = SaveDialog(doc)
        dialog.accepted.connect(lambda: _first_save(name, dialog.result_path, after))
        _show(dialog, "save:" + name)
    elif ask_description():
        # A recovered design: the description says so unless the user writes another.
        default = RECOVERED_DESCRIPTION if name in _recovered else ""
        dialog = VersionDialog(tr("Save"), default=default, milestone=True)
        dialog.accepted.connect(
            lambda: _save_version(name, dialog.text(), after, dialog.is_milestone())
        )
        _show(dialog, "save:" + name)
    else:
        _save_version(name, "", after)


@busy.says(lambda doc, after=None: tr("Saving {design}", design=doc.Label))
def save_design_as(doc, after=None):
    """Save As: a new design (v1) in the chosen folder; the open design becomes that file."""
    if doc is None:
        commands.tell(tr("Nothing to save: no design is open."))
        return
    name = doc.Name  # taken now: the design may be closed while the dialog is open
    dialog = SaveDialog(doc, save_as=True)
    dialog.accepted.connect(lambda: _first_save(name, dialog.result_path, after, save_as=True))
    _show(dialog, "saveas:" + name)


def _document(name):
    return App.getDocument(name) if name in App.listDocuments() else None


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


DOC_PARAMS = "User parameter:BaseApp/Preferences/Document"  # no-tr
_direct = set()  # folders where renames are refused: FreeCAD writes the design itself


def _folder_key(path):
    return os.path.normcase(os.path.dirname(os.path.abspath(path)))


_rename_checked = set()


def _renames_refused(folder):
    """Can a file be renamed in `folder`? Checked once per folder and session with a
    small file of its own (Luca's Documents: creating files worked, renaming did not, so
    every FreeCAD save there stayed "<design>.FCStd.<uuid>")."""
    key = os.path.normcase(os.path.abspath(folder))
    if key in _rename_checked:
        return key in _direct
    _rename_checked.add(key)
    first = os.path.join(folder, ".fission180-rename-check")
    second = first + "-done"
    try:
        with open(first, "w") as handle:
            handle.write("Fission 180 checks that files can be renamed here.")  # no-tr
        try:
            os.replace(first, second)
        except OSError as exc:
            _direct.add(key)
            warn(
                "renaming is refused in %s (%s): FreeCAD writes saves there directly"
                % (folder, exc)
            )
        for leftover in (first, second):
            try:
                if os.path.exists(leftover):
                    os.remove(leftover)
            except OSError:
                pass
    except OSError:
        pass  # (no file can be made there: the save itself will say so)
    return key in _direct


def _write_design(doc, path=None, note=None):
    """Save `doc` where it is or as `path`: whole or not at all (design_save), a big or slow
    one with its progress window; then Fission 180's listeners are told. The finished save
    (Saved: its local copy is for the version's record). Raises design_save.SaveError. In VR
    the headset first shows `note` ("Saving a version of Bracket…"): its picture stands still
    while FreeCAD writes (vr_feedback.busy)."""
    from . import locations_ui, save_progress, vr_feedback

    turns.finish()  # (before it is asked whether the design is as it was saved)
    target = path or doc.FileName
    folder = os.path.dirname(os.path.abspath(target))
    note = note or tr("Saving {design}…", design=core.design_name(target))
    remote = locations_ui.is_remote(folder)
    if os.path.isdir(folder):
        _renames_refused(folder)
    try:
        big = os.path.getsize(doc.FileName) > save_progress.BIG
    except OSError:
        big = False
    line = tr("Saving {design}", design=core.design_name(target))
    text = tr("Saving {design} to {folder}", design=core.design_name(target), folder=folder)
    changed = is_modified(doc)
    if os.path.isfile(target):
        _keep_what_is_there(target, remote)
    with vr_feedback.busy(note), save_progress.Window(text, big, line=line) as window:

        def runner(work):
            set_modified(doc, False)  # (what is being saved now has every change)
            return window.run(work)

        try:
            saved = design_save.save(
                doc,
                path,
                remote=remote,
                direct=_folder_key(target) in _direct,
                scratch=saving_folder(),
                runner=runner,
                base=locations_ui.base_of(doc),
            )
        except Exception:
            set_modified(doc, changed or is_modified(doc))  # (changed meanwhile, by an AI: that is not saved either)
            _save_broke_off(doc, target)
            raise
    # changed while the save was copied to a slow drive (by an AI, say: a person cannot, the
    # window is modal): that change is not in the file, so the design stays marked
    meanwhile = is_modified(doc)
    if saved.source:
        _finished[_file_key(saved.path)] = saved
    _saved_by_fission180(doc, saved.path)
    set_modified(doc, meanwhile)
    return saved


def _keep_what_is_there(target, remote):
    """The design file about to be written over becomes a version first when it is none yet: a
    save whose version a crash cut off, a design another program or computer saved, a design made
    before Fission 180. Never in the way of the save itself."""
    try:
        if _file_key(target) in _awaiting or not design_save.whole(target):
            return
        store = store_of(target)
        if store.backend == "git":
            info = None if remote else store.keep_unrecorded()
        else:
            info = store.keep_unrecorded(by_size=remote)
        if info is not None:
            log("%s as it was on the disk kept as %s" % (core.design_name(target), info.label))
    except Exception as exc:
        warn("keeping what is on the disk as a version: %s" % exc)


def _save_broke_off(doc, path):
    """FreeCAD tells its listeners when a save starts, but not when it fails: those that show
    the design another way while it is written (Neon Lights' normal look for the preview
    picture, an open flat pattern) stayed that way. (Told twice, they do nothing.)"""
    from . import flatpattern_ui, neon_scene, neon_view

    for watch in (
        neon_view._state.get("observer"),
        neon_scene._state.get("observer"),
        flatpattern_ui._WATCH.get("obj"),
    ):
        try:
            if watch is not None:
                watch.slotFinishSaveDocument(doc, path)
        except Exception as exc:
            warn("after a save that failed: %s" % exc)


# design file -> its finished save, until its version is recorded
_finished = {}
_awaiting = set()  # design files just saved whose version is recorded in a moment


def _file_key(path):
    return os.path.normcase(os.path.abspath(path))


class SaveFailedDialog(QtWidgets.QDialog):
    """The design was not saved: said in a window that stays (it was a tip beside the mouse,
    gone in seconds, while the person went on believing it was saved)."""

    def __init__(self, label, path, reason, kept=False):
        super().__init__(_main())
        self.setObjectName("Fission180SaveFailedDialog")
        self.setWindowTitle(tr("Not saved"))
        self.setModal(True)
        self.setMinimumWidth(460)
        self.choice = None
        layout = QtWidgets.QVBoxLayout(self)
        words = [
            tr("{design} was NOT saved: {reason}.", design=label, reason=str(reason).rstrip(". ")),
            "",
            tr("Place: {path}", path=path),
            "",
            tr("Nothing is lost: your work is still open here, and Fission 180 kept a recovery copy of it on this "
               "computer. What was saved there before is unchanged. Make room or check the place and try again, or "
               "save somewhere else.")
            if kept
            else tr("Nothing is lost: your work is still open here. What was saved there before is unchanged. Make "
                    "room or check the place and try again, or save somewhere else."),
        ]
        text = QtWidgets.QLabel(tjoin("\n", words))
        text.setObjectName("Fission180SaveFailedText")
        text.setWordWrap(True)
        layout.addWidget(text)
        buttons = QtWidgets.QDialogButtonBox()
        again = buttons.addButton(tr("Try Again"), QtWidgets.QDialogButtonBox.AcceptRole)
        again.setObjectName("Fission180SaveFailedAgain")
        again.clicked.connect(lambda: self._pick("again"))
        other = buttons.addButton(tr("Save Somewhere Else..."), QtWidgets.QDialogButtonBox.ActionRole)
        other.setObjectName("Fission180SaveFailedElsewhere")
        other.clicked.connect(lambda: self._pick("elsewhere"))
        buttons.addButton(QtWidgets.QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        _enter_button(again)

    def _pick(self, choice):
        self.choice = choice
        self.accept()


def _not_saved(doc, path, exc, again=None, after=None):
    """A save failed: the reason in a window, the whole copy the failed save left on this
    computer kept as the design's recovery copy. again(): the same save once more."""
    name, label = doc.Name, doc.Label
    warn("save failed: %s: %s" % (path, exc))
    kept = False
    stage = getattr(exc, "stage", None)
    try:
        recovery = _state["recovery"]
        if stage and recovery is not None:
            kept = recovery.adopt(doc, stage)
    except Exception as problem:
        warn("keeping the copy of a failed save: %s" % problem)
    design_save.drop_stage(stage)
    dialog = SaveFailedDialog(label, path, exc, kept)

    def chosen():
        target = _document(name)
        if target is None:
            return
        if dialog.choice == "again" and again is not None:
            again()
        elif dialog.choice == "elsewhere":
            save_design_as(target, after)

    dialog.accepted.connect(chosen)
    _show(dialog, "failed:" + name)


def _finish_interrupted(doc, path, started, tries=40):
    """FreeCAD wrote the save to "<design>.FCStd.<uuid>" but could not rename it to the
    design (another program held the new file: Google Drive backing the folder up, an
    antivirus). Finish the rename, trying for a few seconds while that program lets go;
    then tell Fission 180's listeners the save is done (FreeCAD did not). True when done."""
    for attempt in range(tries):
        done = core.finish_save(path, since=started)
        if done:
            if "copied instead" in core.FINISH["last_error"]:
                _direct.add(_folder_key(path))  # (the next saves there: no rename)
            log(
                "save finished by Fission 180 (FreeCAD's last rename was refused: %s): %s"
                % (core.FINISH["last_error"] or "it went through on a later try", path)
            )
            _saved_by_fission180(doc, path)
            return True
        if done is None:
            return False
        time.sleep(0.25)
    warn("save could not be finished: %s: %s" % (path, core.FINISH["last_error"]))
    return False


def _saved_by_fission180(doc, path):
    """What FreeCAD's "save finished" tells its observers, for a save Fission 180 finished."""
    from . import home_ui, locations_ui

    from . import derive_ui

    # (derive_ui: the designs that derive this one look at it again, now that it is there)
    for watch in (_Watch(), home_ui._Watch(), locations_ui._Watch(), derive_ui._Watch()):
        try:
            watch.slotFinishSaveDocument(doc, path)
        except Exception as exc:
            warn("after saving: %s" % exc)


def _first_save(doc_name, path, after=None, save_as=False):
    """Save as the design `path` (its v1, or the next version of a file it replaces). True
    when it was saved."""
    doc = _document(doc_name)
    if doc is None or not path:
        commands.tell(tr("The design was closed before it could be saved."))
        return False
    was_version = _version_docs.pop(doc_name, None)
    try:
        _pending[doc_name] = (
            tr("Saved as a new design from {design}", design=core.design_name(was_version[0]))
            if was_version
            else ""
        )
        _write_design(doc, path, tr("Saving {design}…", design=doc.Label))
        _free_now(doc_name)
        _recovered.pop(doc_name, None)
        log("%s %s" % ("saved as a copy:" if save_as else "saved:", path))
        if after is not None:
            QtCore.QTimer.singleShot(0, after)
        return True
    except Exception as exc:
        _pending.pop(doc_name, None)
        if was_version:
            _version_docs[doc_name] = was_version
        _not_saved(doc, path, exc, lambda: _first_save(doc_name, path, after, save_as), after)
        return False


def _save_version(doc_name, description, after=None, milestone=False):
    """Save a design where it is, as its next version. True when it was saved."""
    doc = _document(doc_name)
    if doc is None:
        commands.tell(tr("The design was closed before it could be saved."))
        return False
    path = doc.FileName
    try:
        _pending[doc_name] = description or ""
        _pending_milestone[doc_name] = bool(milestone)
        _write_design(doc, None, tr("Saving a version of {design}…", design=doc.Label))
        if after is not None:
            QtCore.QTimer.singleShot(0, after)
        return True
    except Exception as exc:
        _pending.pop(doc_name, None)
        _pending_milestone.pop(doc_name, None)
        again = lambda: _save_version(doc_name, description, after, milestone)  # noqa: E731
        _not_saved(doc, path, exc, again, after)
        return False


def save_version_now(doc, description=""):
    """Save a saved design as its next version at once, the version recorded before this
    returns (a design about to close, or Fission 180 quitting: a timer would come too late).
    True when it was saved."""
    name = doc.Name
    path = doc.FileName
    if not path:
        return False
    _record_now.add(name)
    _pending[name] = description or ""
    try:
        _write_design(doc, None, tr("Saving a version of {design}…", design=doc.Label))
    except Exception as exc:
        _not_saved(doc, path, exc, lambda: save_design(_document(name)))
        return False
    finally:
        _record_now.discard(name)
        _pending.pop(name, None)
        _pending_milestone.pop(name, None)
    _record(name, doc.Label, path, description or "")
    return True


def save_hidden(doc, path, description=""):
    """A design made out of sight (a component's Save Copy As) written to `path` as its version
    1, or as the next version of the design it replaces; recorded before this returns: it is
    closed next. True when it was saved; else the person was told why not."""
    name = doc.Name
    _record_now.add(name)
    _pending[name] = description
    try:
        _write_design(doc, path, tr("Saving {design}…", design=core.design_name(path)))
    except Exception as exc:
        warn("saving %s: %s" % (path, exc))
        commands.tell(tr("{design} could not be saved: {error}", design=core.design_name(path), error=str(exc)))
        return False
    finally:
        _record_now.discard(name)
        _pending.pop(name, None)
    _record(name, core.design_name(path), path, description)
    return True


def _free_now(doc_name):
    """The design is a file of its own now: no longer the older version, the read-only or the
    damaged file it was opened from."""
    from . import locations_ui

    locations_ui._read_only.discard(doc_name)
    _damaged.pop(doc_name, None)


class _Watch:
    """Every finished save of a design (Fission 180's or FreeCAD's own File > Save) records a
    version and drops the design's recovery copy; a closed design drops its copy too."""

    def slotFinishSaveDocument(self, doc, filename):
        try:
            if not core.same_path(filename, doc.FileName):
                return  # a copy (recovery, Save a Copy): not a version of the design
            if core.inside(recovery_folder(), filename):
                return
            if doc.Name in _version_docs:
                return  # FreeCAD's own Save on a read-only copy: no version of that
            if not design_save.whole(filename):
                # (FreeCAD's own Save on a full disk: a cut-off file, and no word about it)
                set_modified(doc, True)
                _not_saved(
                    doc,
                    filename,
                    design_save.SaveError(tr("the file was cut off (is the disk full?)")),
                    lambda name=doc.Name: save_design(_document(name)),
                )
                return
            recovery = _state["recovery"]
            if recovery is not None:
                recovery.clear_for(doc)
            words = unread.saved(doc.Name)
            if words:
                QtCore.QTimer.singleShot(1500, lambda: commands.tell(words))  # (after "Saved ...")
            if doc.Name in _record_now:
                return  # save_version_now records it itself
            description = _pending.pop(doc.Name, "")
            milestone = _pending_milestone.pop(doc.Name, False)
            name, label = doc.Name, doc.Label
            _awaiting.add(_file_key(filename))
            QtCore.QTimer.singleShot(
                0, lambda: _record(name, label, filename, description, milestone)
            )
        except Exception as exc:
            warn("after saving: %s" % exc)

    def slotDeletedDocument(self, doc):
        try:
            _pending.pop(doc.Name, None)
            _pending_milestone.pop(doc.Name, None)
            _version_docs.pop(doc.Name, None)
            _damaged.pop(doc.Name, None)
            _health.pop(doc.Name, None)
            unread.forget(doc.Name)
            recovery = _state["recovery"]
            if recovery is not None:
                recovery.clear_for(doc)
            _recovered.pop(doc.Name, None)
        except Exception as exc:
            warn("after closing a design: %s" % exc)

    def slotCreatedDocument(self, doc):
        try:
            name = doc.Name
            QtCore.QTimer.singleShot(900, lambda: _check_links(name))
        except Exception as exc:
            warn("after opening a design: %s" % exc)


def _record(doc_name, label, path, description, milestone=False):
    """Record the version of a design just saved to `path` (a moment after the save)."""
    saved = _finished.pop(_file_key(path), None)
    _awaiting.discard(_file_key(path))
    try:
        if description == RECOVERED_DESCRIPTION or doc_name in _recovered:
            key = _recovered.pop(doc_name, None)
            if key:
                core.discard_recovery(recovery_folder(), key)
            description = description or RECOVERED_DESCRIPTION
        store = store_of(path)
        try:
            info = _record_in(store, label, path, description, milestone, saved)
        except core.StoreError as exc:
            if store.backend != "git":
                raise
            warn("git could not record the version (%s); kept as a copy instead" % exc)
            store = core.PlainStore(path, os.path.join(user_dir(), "Fission180", "versions"))
            info = _record_in(store, label, path, description, milestone, saved)
        log(
            "saved %s as %s%s%s (%s)"
            % (
                label,
                info.label,
                " (milestone)" if milestone else "",
                (": " + description) if description else "",
                store.backend,
            )
        )
        commands.tell(
            tr("Saved {design} ({version}, milestone)", design=label, version=info.label)
            if milestone
            else tr("Saved {design} ({version})", design=label, version=info.label)
        )
        _refresh_views(path)
    except Exception as exc:
        warn("the save worked but its version could not be recorded: %s" % exc)
        commands.tell(tr("Saved, but the version could not be recorded: {error}", error=str(exc)))
    finally:
        if saved is not None:
            saved.done()


def _record_in(store, label, path, description, milestone, saved):
    """The version in its store, a slow one (a big design on a network drive) with the save's
    progress window. The bytes come from the save's copy on this computer where there is one."""
    from . import save_progress

    source = saved.source if saved is not None else None
    sha1 = saved.sha1 if saved is not None else None
    with save_progress.Window(tr("Keeping this version of {design}", design=label)) as window:
        return window.run(
            lambda report, _stopped: store.record(
                description, milestone=milestone, source=source, sha1=sha1, report=report
            )
        )


def _refresh_views(path=None):
    panel = _state.get("panel")
    if _alive(panel):
        panel.refresh()
    for key, dialog in list(_dialogs.items()):
        if key.startswith("history:") and _alive(dialog):
            try:
                dialog.refresh()
            except Exception as exc:
                warn("version history: %s" % exc)


def _check_links(doc_name):
    """Links to other designs that could not be found: say so in words (FreeCAD prints its
    own 'file does not exist' lines). Linked designs are stored by their path relative to
    the design, so a project folder moved as a whole keeps working."""
    try:
        doc = _document(doc_name)
        if doc is None:
            return
        if doc.Restoring or doc.Transacting:  # (a big design is still being read)
            QtCore.QTimer.singleShot(300, lambda: _check_links(doc_name))
            return
        from . import design_insert

        design_insert.settle(doc)  # (one that only moved to another folder is found by itself)
        broken = []
        for obj in doc.Objects:
            if obj.TypeId == "App::Link" and getattr(obj, "LinkedObject", None) is None:
                broken.append(obj.Label)
        broken += design_insert.broken(doc)  # linked components (Insert Design)
        from . import find_design_ui

        if _has_views(doc) and find_design_ui.offer(doc) is not None:
            return
        if broken:
            commands.tell(
                tr("{count} linked design(s) were not found ({names}). Right-click it in the browser > Find "
                "Design to say where it is now.", count=len(broken), names=", ".join(broken))
            )
    except Exception as exc:
        warn("checking links: %s" % exc)


# -- the version history ----
def number_to_info(path, number):
    for info in store_of(path).versions():
        if info.number == number:
            return info
    return None


MILESTONE_MARK = "\u2691 " + tr("Milestone")  # a flag: Fusion marks milestones in the version list


class HistoryDialog(QtWidgets.QDialog):
    """The versions of one design, newest first: number, date, description, size,
    milestone. Open shows one read-only, Promote makes it the newest, Compare shows what
    differs, Mark as Milestone marks one (Fusion's milestones); Milestones only lists those."""

    def __init__(self, path):
        super().__init__(_main())
        self.setObjectName("Fission180HistoryDialog")
        self.path = path
        self.setWindowTitle(tr("Version History: {design}", design=core.design_name(path)))
        self.resize(640, 360)
        layout = QtWidgets.QVBoxLayout(self)
        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setObjectName("Fission180HistoryTable")
        self.table.setHorizontalHeaderLabels(
            [tr("Version"), tr("Date"), tr("Description"), tr("Size", about="of a file, in bytes"), tr("Milestone")]
        )
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.itemDoubleClicked.connect(lambda _item: self.open_selected())
        self.table.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.table)
        self.only = QtWidgets.QCheckBox(tr("Milestones only"))
        self.only.setObjectName("Fission180HistoryMilestonesOnly")
        self.only.setToolTip(tr("List only the versions marked as milestones"))
        self.only.toggled.connect(lambda _on: self.refresh())
        layout.addWidget(self.only)
        self.note = QtWidgets.QLabel("")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QtWidgets.QDialogButtonBox()
        self.open_button = buttons.addButton(tr("Open"), QtWidgets.QDialogButtonBox.ActionRole)
        self.open_button.setObjectName("Fission180HistoryOpen")
        self.open_button.setToolTip(tr("Open this version read-only, in its own tab"))
        self.promote_button = buttons.addButton(tr("Promote"), QtWidgets.QDialogButtonBox.ActionRole)
        self.promote_button.setObjectName("Fission180HistoryPromote")
        self.promote_button.setToolTip(tr("Make this version the newest (Save As Latest)"))
        self.compare_button = buttons.addButton(tr("Compare"), QtWidgets.QDialogButtonBox.ActionRole)
        self.compare_button.setObjectName("Fission180HistoryCompare")
        self.compare_button.setToolTip(tr("What differs between this version and the newest"))
        self.milestone_button = buttons.addButton(
            tr("Mark as Milestone"), QtWidgets.QDialogButtonBox.ActionRole
        )
        self.milestone_button.setObjectName("Fission180HistoryMilestone")
        self.milestone_button.setToolTip(tr("Mark this version as a milestone, or take the mark off"))
        self.milestone_button.clicked.connect(self.toggle_milestone)
        buttons.addButton(QtWidgets.QDialogButtonBox.Close)
        self.open_button.clicked.connect(self.open_selected)
        self.promote_button.clicked.connect(self.promote_selected)
        self.compare_button.clicked.connect(self.compare_selected)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.versions = []
        self.all_versions = []
        self.refresh()

    def refresh(self):
        keep = self.selected()
        try:
            store = store_of(self.path)
            self.all_versions = list(reversed(store.versions()))
            self.versions = [
                v for v in self.all_versions if v.milestone or not self.only.isChecked()
            ]
            where = (
                tr("Versions are git commits in the project folder.")
                if store.backend == "git"
                else tr("Versions are copies in {folder}.", folder=store.folder)
            )
        except Exception as exc:
            self.versions = self.all_versions = []
            where = tr("The versions could not be read: {error}", error=str(exc))
        self.table.setRowCount(len(self.versions))
        for row, info in enumerate(self.versions):
            cells = [
                tr("{version}  (current)", version=info.label) if info.current else info.label,
                core.pretty_time(info.time),
                info.description,
                core.human_size(info.size),
                MILESTONE_MARK if info.milestone else "",
            ]
            for col, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                if info.current:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.table.setItem(row, col, item)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        marked = len([v for v in self.all_versions if v.milestone])
        if self.versions:
            if keep is None or not self.select_version(keep.number):
                self.table.selectRow(0)
            self.note.setText(
                tjoin(
                    " ",
                    [
                        tr("{count} version(s), {marked} milestone(s).", count=len(self.all_versions), marked=marked),
                        where,
                        *self._also_kept(store),
                    ],
                )
            )
        elif self.all_versions:
            self.note.setText(
                tr("No milestones yet: select a version and Mark as Milestone (or tick Milestone "
                "when saving).")
            )
        else:
            self.note.setText(tjoin(" ", [tr("No versions yet: the first save makes v1."), where]))
        self._selection_changed()

    def _also_kept(self, store):
        """[a sentence]: versions git could not take were kept as copies beside the design, and where. Or []."""
        if store.backend != "git":
            return []
        copies = core.PlainStore(self.path)
        found = copies.count() if os.path.isdir(copies.folder) else 0
        if not found:
            return []
        return [tr("{count} more, that git could not take, are copies in {folder}.", count=found, folder=copies.folder)]

    def selected(self):
        rows = {i.row() for i in self.table.selectedIndexes()}
        if len(rows) != 1:
            return None
        row = rows.pop()
        return self.versions[row] if 0 <= row < len(self.versions) else None

    def select_version(self, number):
        for row, info in enumerate(self.versions):
            if info.number == number:
                self.table.selectRow(row)
                return True
        return False

    def _selection_changed(self):
        info = self.selected()
        self.open_button.setEnabled(info is not None)
        self.promote_button.setEnabled(info is not None and not info.current)
        self.compare_button.setEnabled(info is not None and len(self.all_versions) > 1)
        self.milestone_button.setEnabled(info is not None)
        self.milestone_button.setText(
            tr("Remove Milestone") if info is not None and info.milestone else tr("Mark as Milestone")
        )

    def toggle_milestone(self):
        info = self.selected()
        if info is not None:
            set_milestone(self.path, info, not info.milestone)

    def open_selected(self):
        info = self.selected()
        if info is not None:
            open_version(self.path, info)

    def promote_selected(self):
        info = self.selected()
        if info is not None and not info.current:
            promote(self.path, info)

    def compare_selected(self):
        info = self.selected()
        if info is None:
            return
        if len(self.all_versions) < 2:
            return
        newest = self.all_versions[0]
        other = info if not info.current else self.all_versions[1]
        dialog = CompareDialog(self.path, other, newest)
        _show(dialog, "compare:%s:%d:%d" % (self.path, other.number, newest.number))


def show_history(path, milestones_only=False):
    if not path:
        commands.tell(tr("Save the design first: its version history starts with the first save."))
        return None
    dialog = _show(HistoryDialog(path), "history:" + path)
    if milestones_only and dialog is not None:
        dialog.only.setChecked(True)
    return dialog


def set_milestone(path, info, on=True):
    """Mark version `info` of the design `path` as a milestone (or take the mark off)."""
    try:
        store_of(path).set_milestone(info, on)
        info.milestone = bool(on)
        log(
            "%s of %s %s"
            % (info.label, core.design_name(path), "is a milestone" if on else "is no milestone")
        )
        commands.tell(
            tr("{version} of {design} marked as a milestone.", version=info.label, design=core.design_name(path))
            if on
            else tr("{version} of {design} is no longer a milestone.", version=info.label, design=core.design_name(path))
        )
        _refresh_views(path)
        return True
    except Exception as exc:
        warn("milestone: %s" % exc)
        commands.tell(tr("The milestone could not be set: {error}", error=str(exc)))
        return False


def free_to_open(folder, path, name):
    """Where in `folder` a read-only copy `name` of the design `path` is put to be opened: a
    folder of that design (two projects can both hold a "Bracket": the second one's version 1
    was put over the first's, and the first was shown for it), and a name no open design has."""
    folder = os.path.join(folder, core.path_key(path))
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, name)
    while doc_for_file(target) is not None:
        target = os_files.free_name(target)
    return target


def open_version(path, info):
    """Open version `info` of the design read-only, in its own tab (a copy in the user
    folder). Save is blocked for it; Promote makes it the newest (Fusion's out-of-date
    design)."""
    try:
        dest = os.path.join(user_dir(), "Fission180", core.OPEN_FOLDER)
        for name, (design, number) in list(_version_docs.items()):
            if (
                core.same_path(design, path)
                and number == info.number
                and name in App.listDocuments()
            ):
                App.setActiveDocument(name)
                commands.tell(
                    tr("{version} of {design} is already open (read-only).", version=info.label, design=core.design_name(path))
                )
                return App.getDocument(name)
        name = "%s %s%s" % (core.design_name(path), info.label, core.DESIGN_SUFFIX)
        file = free_to_open(dest, path, name)
        file = store_of(path).extract(info, os.path.dirname(file), os.path.basename(file))
        doc = App.openDocument(file)
        doc.Label = "%s %s" % (core.design_name(path), info.label)
        _version_docs[doc.Name] = (path, info.number)
        set_modified(doc, False)
        try:
            Gui.SendMsgToActiveView("ViewFit")
        except Exception:
            pass
        log("opened %s of %s read-only (%s)" % (info.label, core.design_name(path), file))
        commands.tell(
            tr("{version} opened read-only. Save is blocked here: use Promote to make it the newest "
            "version, or Save As for a new design.", version=info.label)
        )
        return doc
    except Exception as exc:
        warn("could not open %s: %s" % (info.label, exc))
        commands.tell(tr("The version could not be opened: {error}", error=str(exc)))
        return None


def promote(path, info, from_doc=None):
    """Fusion's Save As Latest: ask for a description, then make `info` the newest version
    (recorded as a new number; the later versions stay). The open design is reloaded."""
    if info is None:
        commands.tell(tr("That version was not found."))
        return
    name = core.design_name(path)
    current = doc_for_file(path)
    if current is not None and is_modified(current):
        commands.tell(
            tr("{design} has unsaved changes. Save them first (Ctrl+S, they become a version), or "
            "close it without saving, then promote.", design=name)
        )
        return
    dialog = VersionDialog(
        tr("Save As Latest"),
        note=tr("You are saving {version} of {design} as the latest version. The later versions stay in "
        "the history.", version=info.label, design=name),
        default=tr("Promoted {version}", version=info.label),
    )
    dialog.accepted.connect(lambda: _promote_now(path, info, dialog.text(), from_doc))
    _show(dialog, "promote:" + path)


def _promote_now(path, info, description, from_doc=None):
    try:
        current = doc_for_file(path)
        if current is not None:
            if is_modified(current):
                commands.tell(tr("Save or close {design} first.", design=current.Label))
                return
            App.closeDocument(current.Name)
        new = store_of(path).promote(info, description)
        # The read-only copies of this design are closed: the design itself is the newest.
        for doc_name, (design, _n) in list(_version_docs.items()):
            if core.same_path(design, path) and doc_name in App.listDocuments():
                set_modified(App.getDocument(doc_name), False)
                App.closeDocument(doc_name)
        doc = App.openDocument(path)
        set_modified(doc, False)
        try:
            Gui.SendMsgToActiveView("ViewFit")
        except Exception:
            pass
        log("promoted %s of %s: now %s" % (info.label, core.design_name(path), new.label))
        commands.tell(tr("{version} is now the newest version ({new}).", version=info.label, new=new.label))
        _refresh_views(path)
    except Exception as exc:
        warn("promote failed: %s" % exc)
        commands.tell(tr("The version could not be promoted: {error}", error=str(exc)))


# -- comparing two versions ----
def volume_of_file(path):
    """Total volume of the bodies in a saved design, by loading it hidden; None if that
    fails."""
    # A design that is open already is read as it is when nothing in it is unsaved: FreeCAD
    # hands the open document back for its path, and closing that would close the user's
    # design. With unsaved changes the window is not the file (Home's Compare of a sync
    # app's conflict copy showed the unsaved volume as the file's: files bug hunt,
    # 2026-12-18): a copy of the file is read instead.
    copy_folder = None
    for name in App.listDocuments():
        open_doc = App.getDocument(name)
        if core.same_path(open_doc.FileName, path):
            if not is_modified(open_doc):
                return _bodies_volume(open_doc)

            copy_folder = tempfile.mkdtemp(prefix="fission180-volume-")
            copy = os.path.join(copy_folder, os.path.basename(path))
            try:
                shutil.copyfile(path, copy)
            except OSError as exc:
                warn("could not read the volume of %s: %s" % (path, exc))
                shutil.rmtree(copy_folder, ignore_errors=True)
                return None
            path = copy
            break
    doc = None
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    try:
        doc = App.openDocument(path, True)
        return _bodies_volume(doc)
    except Exception as exc:
        warn("could not read the volume of %s: %s" % (path, exc))
        return None
    finally:
        try:
            if doc is not None:
                App.closeDocument(doc.Name)
        except Exception:
            pass
        _restore_active(active)
        if copy_folder is not None:

            shutil.rmtree(copy_folder, ignore_errors=True)


def _bodies_volume(doc):
    total = 0.0
    for obj in doc.Objects:
        if obj.TypeId == "PartDesign::Body" and not obj.Shape.isNull():
            total += obj.Shape.Volume
    return total


def _restore_active(name):
    """A hidden document opened for a look becomes FreeCAD's active document and leaves
    none when closed: the design that was active before is made active again."""
    try:
        if (
            name
            and name in App.listDocuments()
            and (App.ActiveDocument is None or App.ActiveDocument.Name != name)
        ):
            App.setActiveDocument(name)
    except Exception as exc:
        warn("active design: %s" % exc)


def _active_doc():
    """The design the user works on: FreeCAD's active document, or the one whose tab is in
    front when the former is unset (a hidden document was just closed)."""
    doc = App.ActiveDocument
    if doc is None:
        try:
            gdoc = Gui.ActiveDocument
            doc = gdoc.Document if gdoc is not None else None
            if doc is not None:
                App.setActiveDocument(doc.Name)
        except Exception:
            doc = None
    return doc


class CompareDialog(QtWidgets.QDialog):
    """Two versions side by side: bodies, sketches, features, total volume, size, date;
    changed rows marked. (Fusion has no version comparison; Fission 180's addition.)"""

    def __init__(self, path, a, b):
        super().__init__(_main())
        self.setObjectName("Fission180CompareDialog")
        self.setWindowTitle(tr("Compare {first} and {second}", first=a.label, second=b.label))
        self.resize(520, 300)
        layout = QtWidgets.QVBoxLayout(self)
        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.setObjectName("Fission180CompareTable")
        self.table.setHorizontalHeaderLabels(["", a.label, b.label])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table)
        self.note = QtWidgets.QLabel("")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.rows = []
        self.fill(path, a, b)

    def fill(self, path, a, b):
        self.rows = self._compute(path, a, b)
        self._show_rows()

    def _compute(self, path, a, b):
        try:
            store = store_of(path)
            folder = os.path.join(user_dir(), "Fission180", core.OPEN_FOLDER, "compare")
            os.makedirs(folder, exist_ok=True)
            files = []
            for info in (a, b):
                files.append(
                    store.extract(
                        info,
                        folder,
                        "compare-%s-%d%s" % (core.path_key(path), info.number, core.DESIGN_SUFFIX),
                    )
                )
            summaries = [core.summary(f) for f in files]
            for summary, file in zip(summaries, files):
                volume = volume_of_file(file)
                if volume is not None:
                    summary["volume"] = volume
            rows = _compared(*summaries)
            for file in files:
                try:
                    os.remove(file)
                except OSError:
                    pass
            return rows
        except Exception as exc:
            warn("compare: %s" % exc)
            return [(tr("Could not compare"), str(exc), "", False)]

    def _show_rows(self):
        self.table.setRowCount(len(self.rows))
        changed = 0
        for row, (title, va, vb, differs) in enumerate(self.rows):
            for col, text in enumerate((title, va, vb)):
                item = QtWidgets.QTableWidgetItem(text)
                if differs:
                    item.setForeground(QtGui.QBrush(QtGui.QColor("#ffb74d")))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.table.setItem(row, col, item)
            changed += 1 if differs else 0
        self.table.resizeColumnsToContents()
        self.note.setText(
            tr("{changed} of {count} rows differ.", changed=changed, count=len(self.rows))
            if self.rows
            else tr("Nothing to compare.")
        )


class _Label:
    def __init__(self, label):
        self.label = label


class CompareFilesDialog(CompareDialog):
    """Two design files side by side: a sync app's conflict copy and its original (places,
    M2)."""

    def __init__(self, path_a, path_b):
        self._files = (path_a, path_b)
        super().__init__(path_a, _Label(os.path.basename(path_a)), _Label(os.path.basename(path_b)))

    def _compute(self, _path, _a, _b):
        try:
            summaries = []
            for file in self._files:
                summary = core.summary(file)
                volume = volume_of_file(file)
                if volume is not None:
                    summary["volume"] = volume
                summaries.append(summary)
            return _compared(*summaries)
        except Exception as exc:
            warn("compare: %s" % exc)
            return [(tr("Could not compare"), str(exc), "", False)]


def _compared(first, second):
    """core.compare with the volume in the design's units."""
    from . import design_units, design_units_core

    unit = design_units.length_unit()
    return core.compare(first, second, unit, design_units_core.per_unit(unit))


# -- recovery copies ----
RETRY_MS = 10000  # a recovery copy put off because a command runs is tried again after this
PAUSE_MS = 2500  # a big design's copy that is due looks this often whether now is a good moment (recovery_core)
BIG = 500  # objects: a design whose copy is taken to be slow before one was written


PACKED_MS = 100  # how often the window asks whether a copy is packed
PACK_WAIT_S = 60.0  # who needs it at once waits this long at most (a disk that hangs)


class _Packing:
    """A recovery copy FreeCAD has written (`tmp`: whole, one moment of the design) being packed on a
    thread. The copy before it stays in its place until Recovery puts this one there."""

    def __init__(self, tmp, copy, side, name, label, epoch):
        self.tmp, self.copy, self.side = tmp, copy, side
        self.name, self.label, self.epoch = name, label, epoch
        self.problem = None
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="Fission180Recovery", daemon=True)

    def _run(self):
        try:
            design_save.finish_copy(self.tmp, stopped=self.stop.is_set)
        except BaseException as exc:  # (handed to the window's thread)
            self.problem = exc


def _typed(box=None):
    """What stands in the box that has the keys (a sketch's dimension is typed with the mouse at rest)."""
    try:
        box = box or QtWidgets.QApplication.focusWidget()
        if hasattr(box, "textCursor"):
            return box.textCursor().position()
        return box.text() if hasattr(box, "text") else None
    except Exception:
        return None


def _in_headset():
    """The design is shown in a headset: a window that stands still is a picture that no longer follows the head."""
    try:
        vr = sys.modules.get(__package__ + ".vr_view")
        return bool(vr and vr.running()) or busy._headset()
    except Exception:
        return False


def _is_away():
    """Another program has the front."""
    return QtWidgets.QApplication.applicationState() != QtCore.Qt.ApplicationActive


class Recovery:
    """Writes a recovery copy of every changed design every few minutes (Fusion: the
    recovery save interval, default 5 minutes, not while a command runs), keeps track of
    them and offers the leftovers of a crashed session at the next start."""

    def __init__(self):
        self.session = core.new_session_id()
        self.folder = recovery_folder()
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.tick)
        self.again = QtCore.QTimer()  # (a command was running: soon again, not in 5 minutes)
        self.again.setSingleShot(True)
        self.again.timeout.connect(self.tick)
        self.told = set()  # designs whose copy could not be written: said once
        self.postponed = False
        self.written = 0  # copies written this session (tests read it)
        self._copied = {}  # design name -> self._epoch() when its last copy was written
        self._own_moves = 0  # doc_epoch moves made by writing the copies themselves
        self._took = {}  # design name -> how long its last copy took
        self._waits = None  # (since when a copy is due, what _hands() was last, since when it is that)
        self._listens = False  # for the good moments (start)
        self.kept = False  # this session's copies stay for the next start (keep_copies)
        self._packing = []  # the _Packing copies on their way
        self._look = QtCore.QTimer()
        self._look.setInterval(PACKED_MS)
        self._look.timeout.connect(self._put_packed)

    def start(self):
        self.timer.setInterval(autosave_interval_ms())
        self.timer.start()
        if not self._listens:
            self._listens = True
            busy.on_long_end(self._work_ended)
            QtWidgets.QApplication.instance().applicationStateChanged.connect(self._state_changed)
        core.drop_broken_off(self.folder)
        log(
            "recovery copies every %s to %s" % (_interval_words(self.timer.interval()), self.folder)
        )

    def restart(self):
        if self.timer.isActive():
            self.timer.stop()
        self.start()

    def stop(self):
        self.timer.stop()
        self.again.stop()

    def busy(self):
        """Fusion does not write a recovery copy while a command runs (its dialog is open).
        A sketch being edited is not a command here (it can take an hour)."""
        try:
            from . import sketch_mode

            if Gui.Control.activeDialog() and not sketch_mode.sketch_edited_anywhere():
                return True
            if design_save.saving():
                return True
            from . import in_pieces  # (nor while a person's change is computed in pieces: half old, half new)
            from .ai import progress  # (wave 8, ai-speed: nor in the middle of an AI call)

            if progress.working() or in_pieces.going():
                return True
            for name in App.listDocuments():
                if App.getDocument(name).Recomputing:
                    return True
        except Exception:
            return False
        return False

    def _hands(self):
        """What moves while a person works: the pointer, the mouse buttons, the designs, what is typed."""
        from . import doc_epoch

        at = QtGui.QCursor.pos()
        return at.x(), at.y(), QtWidgets.QApplication.mouseButtons(), doc_epoch.value(), _typed()

    def _slow(self):
        slow = recovery_core.SLOW
        return any(
            self._took.get(name, slow if len(doc.Objects) > BIG else 0.0) >= slow
            for name, doc in App.listDocuments().items()
        )

    def _now(self, due, moment=False):
        """Whether the copies are written now (recovery_core.now). due: the interval is over; what is seen of the hands
        is noted then."""
        at, hands, still = time.monotonic(), self._hands(), 0.0
        if due:
            since, before, rests = self._waits or (at, None, at)
            self._waits = (since, hands, rests if hands == before else at)
            still = at - self._waits[2]
        return recovery_core.now(
            self._slow(),
            1.0 - self.timer.remainingTime() / max(1.0, self.timer.interval()),
            at - self._waits[0] if due else None,
            moment=moment,
            away=_is_away(),
            headset=_in_headset(),
            still=still,
            held=hands[2] != QtCore.Qt.NoButton,
        )

    def _work_ended(self):
        turns.soon(lambda: self.moment(True), key="recovery copy", shows=True)  # no-tr (its picture and what follows it first)

    def _state_changed(self, state):
        if state != QtCore.Qt.ApplicationActive:
            self.moment(False)

    def moment(self, worked):
        """Some work the person waited for is over (worked), or they went to another program: a slow copy that is due, or
        will be soon, is written now."""
        try:
            due = self._waits is not None or self.again.isActive()
            if self.timer.isActive() and self._now(due, moment=worked):
                self._write(due)
        except Exception as exc:
            warn("recovery copy: %s" % exc)

    def tick(self):
        try:
            if self.timer.isActive() and not self._now(True):
                self.again.start(PAUSE_MS)
                return
            self._write(True)
        except Exception as exc:
            warn("recovery copy: %s" % exc)

    def _write(self, due):
        if not due and (self._packing or self.busy()):
            return
        if self._packing:  # (the last one is still on its way: a slow disk)
            self.again.start(RETRY_MS)
            return
        count = self.save_all(forced=False, wait=False)
        if count == -1:
            if self.timer.isActive():
                self.again.start(min(RETRY_MS, self.timer.interval()))
            return
        self._waits = None
        if count and self.timer.isActive() and self._slow():
            self.again.stop()
            self.timer.start()  # (the next one is due an interval after this one)

    def save_all(self, forced=False, even_busy=False, wait=True):
        """A copy of every changed design (every design when forced: Ctrl+Shift+S). Returns
        the number of copies written; -1 when postponed because a command runs. even_busy:
        also while a command runs (Quest mode, when the Quest ends Fission: no later copy
        would come). wait: the copies are in their places when it returns; else (the timer's
        copies, while the person works) they are packed beside the window and put there then."""
        self._put_packed(wait=True)
        if not even_busy and self.busy():
            if not self.postponed:
                log("recovery copy postponed: a command is running")
            self.postponed = True
            return -1
        self.postponed = False
        count = 0
        for name in list(App.listDocuments()):
            doc = App.getDocument(name)
            if doc is None or name in _version_docs or getattr(doc, "Partial", False):
                continue
            if not forced and not is_modified(doc):
                continue
            if not forced and self._unchanged_since_copy(doc):
                continue
            if self.save_copy(doc, wait):
                count += 1
        return count

    def _unchanged_since_copy(self, doc):
        """Nothing in any open design changed since this design's last copy (doc_epoch):
        the copy on disk is still the design. Writing a big design takes seconds, during
        which the window does not answer (2 s for a design of 120 steps and 1700 faces),
        and it came back every 5 minutes while the person only looked at it."""
        try:
            from . import doc_epoch

            return doc_epoch.installed() and self._copied.get(doc.Name) == self._epoch()
        except Exception:
            return False

    def _epoch(self):
        """doc_epoch's counter without the moves made by writing recovery copies: FreeCAD
        signals the end of a save for a copy too, so writing one design's copy moved the
        counter the other designs' copies compare with, and with two changed designs open
        every tick wrote both again (review finding F2, 2026-10-22)."""
        from . import doc_epoch

        return doc_epoch.value() - self._own_moves

    def key_of(self, doc):
        return _recovered.get(doc.Name) or core.recovery_key(doc.Name, doc.FileName)

    def _own_key(self, key):
        """`key` with this session's mark: where a design's copy goes while another
        session's copy (a crash's) has its plain key."""
        return "%s-%s" % (key, core.clean_name(self.session).replace(" ", "_"))

    def copy_key(self, doc):
        """The key this session writes `doc`'s copy under: its plain key, unless another
        session's copy (a crash's, not recovered into this design) is there; then this
        session's own beside it. A copy is named after its design ("unsaved-Unnamed" for
        every new design), so the first autosave of a new design wrote over the unsaved
        work a crash had left under the same name (files bug hunt, 2026-12-18)."""
        key = core.recovery_key(doc.Name, doc.FileName)
        if key == _recovered.get(doc.Name):
            return key  # (recovered from that copy: it is this design's now)
        copy, _side = core.recovery_paths(self.folder, key)
        if not os.path.isfile(copy):
            return key
        if core.recovery_session(self.folder, key) in ("", self.session):
            return key
        return self._own_key(key)

    def save_copy(self, doc, wait=True):
        self._put_packed(wait=True)
        if self._packing:
            return False  # (the disk hangs: the last copy is still being written)
        key = self.copy_key(doc)
        copy, _side = core.recovery_paths(self.folder, key)
        tmp = copy[: -len(core.DESIGN_SUFFIX)] + ".tmp" + core.DESIGN_SUFFIX
        try:
            os.makedirs(self.folder, exist_ok=True)
            from . import doc_epoch

            turns.finish()  # (a jointed part has moved along; before the count: that change is not the copy's own)
            before, began = doc_epoch.value(), time.monotonic()
            try:
                # (whole, or it raises; FreeCAD writes it in one go: one moment of the design)
                design_save.write_copy(doc, tmp, doc.FileName, packed=wait)
                took, size = time.monotonic() - began, os.path.getsize(tmp) / 1e6
                log("recovery copy of %s: %.1f s for the window, %.0f MB" % (doc.Label, took, size))
            finally:
                # (nothing in a design changes while FreeCAD writes it: only its save signals)
                self._own_moves += doc_epoch.value() - before
                self._took[doc.Name] = time.monotonic() - began
            try:
                epoch = self._epoch()
            except Exception:
                epoch = None
            job = _Packing(tmp, copy, self._side(key, doc), doc.Name, doc.Label, epoch)
            if wait:
                return self._put(job)
            self._packing.append(job)
            job.thread.start()
            self._look.start()
            return True
        except Exception as exc:
            return self._failed(doc.Name, doc.Label, tmp, exc)

    def _put_packed(self, wait=False):
        """The copies that are packed go to their places (the window's timer; wait: all of them)."""
        for job in list(self._packing):
            if wait:
                job.thread.join(PACK_WAIT_S)
            if job.thread.is_alive():
                continue
            self._packing.remove(job)
            self._put(job)
        if not self._packing:
            self._look.stop()

    def _put(self, job):
        """The finished copy takes the place of the one before, in one move."""
        try:
            if job.problem is not None:
                raise job.problem
            os_files.replace_file(job.tmp, job.copy)
            core.write_recovery_sidecar(*job.side)
            self.written += 1
            if job.epoch is not None:
                self._copied[job.name] = job.epoch
            self.told.discard(job.name)
            log("recovery copy of %s written" % job.label)
            return True
        except Exception as exc:
            return self._failed(job.name, job.label, job.tmp, exc)

    def _failed(self, name, label, tmp, exc):
        warn("recovery copy of %s failed: %s" % (label, exc))
        if name not in self.told:
            # (the person counts on these copies: nobody reads the log)
            self.told.add(name)
            why = design_save.words(exc) if isinstance(exc, OSError) else exc
            commands.tell(
                tr("No recovery copy of {design} could be kept ({reason}): save it yourself (Ctrl+S).", design=label,
                   reason=str(why).rstrip(". "))
            )
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False

    def _drop_packing(self, unwanted=lambda job: True):
        """Copies on their way that nobody needs any more (the design was saved or closed): stopped,
        and their files gone."""
        for job in [job for job in self._packing if unwanted(job)]:
            self._packing.remove(job)
            job.stop.set()
            job.thread.join(2.0)  # (it looks after each megabyte: hundredths of a second)
            try:
                os.remove(job.tmp)
            except OSError:
                pass

    def _side(self, key, doc):
        """core.write_recovery_sidecar's arguments, as the design is now."""
        from . import locations_ui

        return (
            self.folder, key, doc.Label, doc.FileName, self.session, locations_ui.base_of(doc)
        )  # fmt: skip

    def _sidecar(self, key, doc):
        core.write_recovery_sidecar(*self._side(key, doc))

    def adopt(self, doc, stage):
        """The whole copy a failed save left on this computer (design_save.SaveError.stage)
        becomes the design's recovery copy. True when it did."""
        key = self.copy_key(doc)
        copy, _side = core.recovery_paths(self.folder, key)
        try:
            os.makedirs(self.folder, exist_ok=True)
            self._drop_packing(lambda job: job.name == doc.Name)  # (this one is newer)
            core.atomic_copy(stage, copy)
            design_save.finish_copy(copy)  # (the save may have been stopped before it was packed)
            self._sidecar(key, doc)
            return True
        except OSError as exc:
            warn("recovery copy of %s failed: %s" % (doc.Label, exc))
            return False

    def clear_for(self, doc):
        """The design was saved or closed properly: its recovery copy is not needed (the
        one keyed by its file, the one keyed by its name from before its first save, and
        the one it was recovered from). Another session's copy (a crash's) stays: a design
        opened and closed again after a crash, without being recovered, must not lose it.
        Nothing is dropped once the copies are kept (keep_copies)."""
        if self.kept:
            return
        recovered_from = _recovered.get(doc.Name)
        plain = {core.recovery_key(doc.Name, doc.FileName), core.recovery_key(doc.Name, "")}
        keys = plain | {self._own_key(key) for key in plain} | {recovered_from}
        self._drop_packing(lambda job: job.name == doc.Name)
        for key in keys:
            if not key:
                continue
            session = core.recovery_session(self.folder, key)
            if key == recovered_from or session in ("", self.session):
                core.discard_recovery(self.folder, key)

    def leftovers(self):
        """The copies other sessions left. entry["live"]: that session's program still runs (a
        second Fission 180 window): its copies are not unsaved work of a crash. The second
        window offered them for recovering, and for deleting (files bug hunt, 2026-12-21)."""
        from . import crashlog_core

        found = core.list_recovery(self.folder, other_than_session=self.session)
        for entry in found:
            pid = entry["session"].split("-")[0]
            entry["live"] = (
                pid.isdigit()
                and crashlog_core.pid_alive(pid)
                and not crashlog_core.started_after(pid, _written(entry["copy"]))
            )
            entry["newer"] = _saved_since(entry)
        return found

    def crashed(self):
        """The leftovers of sessions that are gone."""
        return [entry for entry in self.leftovers() if not entry["live"]]

    def clear_session(self):
        if self.kept:
            self._put_packed(wait=True)
            return
        self._drop_packing()
        core.discard_session_recovery(self.folder, self.session)

    def keep_copies(self):
        """This session's recovery copies stay for the next start, even when their designs
        close without being saved and Fission quits (Quest mode: the Quest ends Fission and
        nobody can answer "save changes?"; the next start offers the copies, as after a
        crash)."""
        self._put_packed(wait=True)
        if not self.kept:
            log("recovery copies kept for the next start")
        self.kept = True


def _interval_words(ms):
    seconds = int(round(ms / 1000.0))
    if seconds % 60 == 0:
        minutes = seconds // 60
        return "%d minute%s" % (minutes, "" if minutes == 1 else "s")  # no-tr
    return "%d seconds" % seconds  # no-tr


def _saved_since(entry):
    """The design of a recovery copy was saved after the work in the copy began (Fission 180
    went down right after a save, or another window or computer saved it since): the copy is
    not simply the newest any more. (A network drive that does not answer: not known, False.)"""
    from . import locations_core, locations_ui

    path = entry["file_name"]
    try:
        if not path or not locations_ui.isdir_now(os.path.dirname(path)):
            return False
        if entry.get("base"):
            return locations_core.changed_since(entry["base"], path)
        saved = time.mktime(time.strptime(entry["saved"][:19], "%Y-%m-%dT%H:%M:%S"))
        return _mtime(path) > saved + 1.0  # (a copy of a Fission 180 before this was noted)
    except Exception:
        return False


class RecoverDialog(QtWidgets.QDialog):
    """ "Recover unsaved work?": the designs a crashed session left recovery copies of.
    Recover opens the ticked ones (saving puts them back into their own file); Delete
    throws the ticked copies away; Later keeps them for File > Recover Documents."""

    def __init__(self, entries):
        super().__init__(_main())
        self.setObjectName("Fission180RecoverDialog")
        self.setWindowTitle(tr("Recover unsaved work?"))
        self.setModal(True)
        self.resize(560, 320)
        self.entries = entries
        layout = QtWidgets.QVBoxLayout(self)
        text = QtWidgets.QLabel(
            tr("Fission 180 did not close properly last time. These designs had unsaved changes; "
            "a recovery copy of each was kept. Tick the ones to open.")
        )
        text.setWordWrap(True)
        layout.addWidget(text)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180RecoverList")
        for entry in entries:
            notes = [entry["file_name"] or tr("never saved")]
            if entry.get("live"):
                notes.append(tr("open in another Fission 180 window now"))
            if not entry.get("whole", True):
                notes.append(tr("damaged, only a part can be read"))
            if entry.get("newer"):
                again = time.strftime("%Y-%m-%d %H:%M", time.localtime(_mtime(entry["file_name"])))
                notes.append(tr("the design was saved again after this copy, on {date}", date=again))
            item = QtWidgets.QListWidgetItem(
                tfmt("{design}    ({date}, {notes})", design=entry["label"], date=core.pretty_time(entry["saved"]),
                     notes=tjoin("; ", notes))
            )
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(
                QtCore.Qt.Unchecked
                if entry.get("live") or entry.get("newer")
                else QtCore.Qt.Checked
            )
            item.setData(QtCore.Qt.UserRole, entry["key"])
            item.setToolTip(entry.get("copy", ""))
            self.list.addItem(item)
        layout.addWidget(self.list)
        buttons = QtWidgets.QDialogButtonBox()
        self.recover = buttons.addButton(tr("Recover"), QtWidgets.QDialogButtonBox.AcceptRole)
        self.recover.setObjectName("Fission180RecoverOpen")
        self.delete = buttons.addButton(tr("Delete"), QtWidgets.QDialogButtonBox.DestructiveRole)
        self.delete.setObjectName("Fission180RecoverDelete")
        self.delete.setToolTip(tr("Throw the ticked recovery copies away"))
        later = buttons.addButton(tr("Later"), QtWidgets.QDialogButtonBox.RejectRole)
        later.setObjectName("Fission180RecoverLater")
        later.setToolTip(tr("Keep the copies; File menu > Recover Documents shows them again"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.delete.clicked.connect(self._delete)
        layout.addWidget(buttons)
        _enter_button(self.recover)  # (macOS and GNOME put Delete first: it was the Enter button)

    def ticked(self):
        keys = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.checkState() == QtCore.Qt.Checked:
                keys.append(item.data(QtCore.Qt.UserRole))
        return [e for e in self.entries if e["key"] in keys]

    def accept(self):
        chosen = self.ticked()
        super().accept()
        for entry in chosen:
            recover_entry(entry)

    def _delete(self):
        chosen = self.ticked()
        for entry in chosen:
            core.discard_recovery(recovery_folder(), entry["key"])
            log("recovery copy of %s deleted" % entry["label"])
        self.done(2)


def _copy_to_open(copy, original):
    """The file to open for a recovery copy of the design `original`: (copy, False), or, when it
    inserts or derives other designs, (a file of its own, True) whose links lead to them from
    where that file is: they are kept relative to the design's own folder, and FreeCAD looked
    for the others beside the recovery copies."""
    if not original:
        return copy, False
    folder = None
    try:
        xml = core.read_design_xml(copy)
        here = os.path.dirname(original)
        if not core.link_targets(xml, here):
            return copy, False
        root = os.path.join(user_dir(), "Fission180", core.OPEN_FOLDER)
        os.makedirs(root, exist_ok=True)
        folder = tempfile.mkdtemp(prefix="recovered-", dir=root)
        xml, changed = core.retarget_xml(xml, here, folder)
        if changed:
            file = os.path.join(folder, os.path.basename(original))
            shutil.copyfile(copy, file)
            core.write_design_xml(file, xml)
            return file, True
    except Exception as exc:
        warn("the links of the recovery copy of %s: %s" % (original, exc))
    if folder:
        shutil.rmtree(folder, ignore_errors=True)
    return copy, False


def _written(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def recover_entry(entry):
    """Open a recovery copy as the design it was made from: the file name points back at
    the design's own file (a never-saved design stays unsaved), it shows as changed, and
    the next Save writes it there as the newest version."""
    try:
        original = entry.get("file_name") or ""
        file, moved = _copy_to_open(entry["copy"], original)
        doc = App.openDocument(file)
        if original:
            try:
                doc.FileName = original
                if moved:
                    design_save.follow_from(doc, os.path.dirname(file))
            except Exception as exc:
                warn("could not point the recovered %s at %s: %s" % (entry["label"], original, exc))
        else:
            try:
                doc.FileName = ""
            except Exception:
                pass
        if moved:
            shutil.rmtree(os.path.dirname(file), ignore_errors=True)
        doc.Label = entry["label"] or doc.Label
        _recovered[doc.Name] = entry["key"]
        _pending[doc.Name] = RECOVERED_DESCRIPTION
        if original:
            from . import locations_ui

            if entry.get("base") or entry.get("newer"):
                locations_ui.recovered(doc, entry.get("base"))
        set_modified(doc, True)
        try:
            Gui.SendMsgToActiveView("ViewFit")
        except Exception:
            pass
        log("recovered %s from %s" % (doc.Label, entry["copy"]))
        from . import design_insert

        # (the designs linked in it are as their files say, before a first save of it, and in one message with this one)
        linked = design_insert.bring_up(doc)
        said = (
            tr("{design} recovered. Press Ctrl+S to save it back into its file.", design=doc.Label)
            if original
            else tr("{design} recovered. Press Ctrl+S to save it.", design=doc.Label)
        )
        commands.tell(tjoin(" ", [said, linked]) if linked else said)
        return doc
    except Exception as exc:
        warn("could not recover %s: %s" % (entry.get("label"), exc))
        commands.tell(tr("The recovery copy could not be opened: {error}", error=str(exc)))
        return None


def take_broken_off_saves():
    """Fission 180 went down in the middle of a save: when the design had been written whole (to
    its stage) but had not reached its place, that is the newest work there is: it becomes the
    design's recovery copy. What such saves left beside the designs goes. Returns the labels."""
    from . import crashlog_core

    taken = []
    for entry in design_save.broken_off(saving_folder(), crashlog_core.pid_alive):
        try:
            if entry["whole"] and entry["design"]:
                folder = recovery_folder()
                key = core.recovery_key("", entry["design"])
                pid = core.recovery_session(folder, key).split("-")[0]
                if os.path.exists(core.recovery_paths(folder, key)[0]) and pid != str(entry["pid"]):
                    key += "-save"  # (another session's copy stays)
                os.makedirs(folder, exist_ok=True)
                copy = core.recovery_paths(folder, key)[0]
                core.atomic_copy(entry["stage"], copy)
                design_save.finish_copy(copy)  # (it may have ended before the design was packed)
                core.write_recovery_sidecar(
                    folder,
                    key,
                    entry["label"] or core.design_name(entry["design"]),
                    entry["design"],
                    "%s-save" % entry["pid"],
                    entry["base"],
                )
                taken.append(entry["label"])
                log("a save of %s was broken off: its work is a recovery copy" % entry["label"])
            design_save.forget_broken_off(entry)
        except Exception as exc:
            warn("a save that was broken off: %s" % exc)
    return taken


def startup_check():
    """Once per session, when Fission 180 comes on: offer the recovery copies another session
    left behind (a crash; a clean save or close removes them)."""
    recovery = _state["recovery"]
    if recovery is None or os.environ.get("FISSION180_AI_RESTORE"):
        return False  # (ai/window_safe.py brings the designs back first, then asks here)
    take_broken_off_saves()
    entries = recovery.crashed()
    if not entries:
        log("no unsaved work to recover")
        return False
    log(
        "%d recovery cop%s found from an earlier session"
        % (len(entries), "y" if len(entries) == 1 else "ies")
    )
    _show(RecoverDialog(entries), "recover")
    return True


def recover_documents():
    """File > Recover Documents: the recovery copies kept (none: say so)."""
    recovery = _state["recovery"]
    entries = recovery.leftovers() if recovery is not None else []
    if not entries:
        commands.tell(tr("No unsaved work to recover: every design was saved or closed properly."))
        return None
    return _show(RecoverDialog(entries), "recover")


# -- the Data Panel (data_panel_ui.py) ----
class MoveCopyDialog(QtWidgets.QDialog):
    """Fusion's Move / Copy To: the project's folders (New Folder makes one in the folder
    picked), OK moves or copies the design there."""

    def __init__(self, path, kind, current=None):
        super().__init__(_main())
        self.kind = kind
        self.path = path
        self.is_folder = os.path.isdir(path)  # (wave 7: a folder moves or copies whole)
        self.setObjectName("Fission180MoveCopyDialog")
        name = (
            os.path.basename(os.path.normpath(path)) if self.is_folder else core.design_name(path)
        )
        self.setWindowTitle(tr("Move {name}", name=name) if kind == "move" else tr("Copy {name}", name=name))
        self.setModal(True)
        self.setMinimumWidth(420)
        layout = QtWidgets.QVBoxLayout(self)
        if self.is_folder:
            words = (
                tr("Move the folder {name} and everything in it to:", name=name)
                if kind == "move"
                else tr("Copy the folder {name} to (its designs become separate designs, v1):", name=name)
            )
        else:
            words = (
                tr("Move {name} and its versions to:", name=name)
                if kind == "move"
                else tr("Copy {name} to (the copy is a separate design, v1):", name=name)
            )
        text = QtWidgets.QLabel(words)
        text.setWordWrap(True)
        layout.addWidget(text)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180MoveCopyFolders")
        layout.addWidget(self.list)
        row = QtWidgets.QHBoxLayout()
        self.new_folder = QtWidgets.QPushButton(tr("New Folder"))
        self.new_folder.setObjectName("Fission180MoveCopyNewFolder")
        self.new_folder.clicked.connect(self._make_folder)
        row.addWidget(self.new_folder)
        row.addStretch(1)
        layout_items.add_layout(layout, row)
        buttons = QtWidgets.QDialogButtonBox()
        self.ok = buttons.addButton(tr("Move") if kind == "move" else tr("Copy"), QtWidgets.QDialogButtonBox.AcceptRole)
        self.ok.setObjectName("Fission180MoveCopyOk")
        buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        # Enter is Move / Copy, as in the Save dialog: never New Folder (Enter in the folder list
        # asked for a new folder's name) nor Cancel (Android, macOS, GNOME: _enter_button).
        self.new_folder.setAutoDefault(False)
        _enter_button(self.ok)
        self._fill(current)

    def _fill(self, select=None):
        self.list.clear()
        here = os.path.dirname(self.path)
        for label, folder in core.project_folders(project_folder()):
            if self.is_folder and core.inside(self.path, folder):
                continue  # a folder never goes into itself
            item = QtWidgets.QListWidgetItem(ui_icon("folder"), label)
            item.setData(QtCore.Qt.UserRole, folder)
            if self.kind == "move" and core.same_path(folder, here):
                item.setText(tr("{folder}  (here now)", folder=label))
            self.list.addItem(item)
            if select and core.same_path(folder, select):
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)

    def target(self):
        item = self.list.currentItem()
        return item.data(QtCore.Qt.UserRole) if item is not None else None

    def choose(self, folder):
        """Select `folder` in the list (tests and the New Folder button)."""
        for i in range(self.list.count()):
            if core.same_path(self.list.item(i).data(QtCore.Qt.UserRole), folder):
                self.list.setCurrentRow(i)
                return True
        return False

    def _make_folder(self):
        try:
            parent = self.target() or project_folder()
            made = core.new_folder(parent)
            log("made the folder %s" % made)
            self._fill(made)
            panel_ = _state.get("panel")
            if _alive(panel_):
                panel_.refresh()
        except Exception as exc:
            warn("new folder: %s" % exc)
            commands.tell(tr("The folder could not be made: {error}", error=str(exc)))


def _has_views(doc):
    """False for a design FreeCAD read only for another design's links (no tab of its own)."""
    try:
        return bool(gui_doc(doc).mdiViewsOfType("Gui::MDIView") or _electronics_tabs(doc))
    except Exception:
        return True


def _place_root(path):
    """The folder of the place a design is in (the project folder, Dropbox, the NAS)."""
    from . import locations_core, locations_ui

    place = locations_core.place_of(path, locations_ui.all_places())
    return place["root"] if place is not None else project_folder()


def users_searched(path):
    """The folders whose designs may use `path`: its own place, and every place on this computer
    (a design of a NAS or Dropbox place was moved without a word to those there that use it:
    only the project folder was searched)."""
    from . import locations_ui

    own = _place_root(path)
    found = [own]
    for root in [project_folder()] + list(locations_ui.roots()):
        if root and not any(core.same_path(root, f) for f in found):
            if not locations_ui.is_remote(root) and os.path.isdir(root):
                found.append(root)
    return found


def _git_here(path):
    from . import locations_ui

    return use_git() and locations_ui.git_allowed(path)


def _users_text(path):
    """The designs, open or not, that use the design (or a design of the folder) `path`."""
    names = _open_referrers(path)
    for other in core.referrers(path, users_searched(path)):
        name = core.design_name(other)
        if name not in names:
            names.append(name)
    first = ", ".join(names[:6])
    return names, tr("{names} and {count} more", names=first, count=len(names) - 6) if len(names) > 6 else first


def _open_referrers(path):
    """Open designs that link to or derive from the design `path`, or from one in the folder
    `path` (they must be closed before it moves: their files are pointed at its new place)."""
    found = []
    for name in App.listDocuments():
        doc = App.getDocument(name)
        if doc is None or not doc.FileName or core.inside(path, doc.FileName):
            continue
        try:
            targets = core.link_targets(
                core.read_design_xml(doc.FileName), os.path.dirname(doc.FileName)
            )
        except Exception:
            continue
        if any(core.inside(path, t) for t in targets):
            found.append(doc.Label)
    return found


def move_design(path, folder):
    """Move a design and its versions to `folder` of the project (Fusion's Move); the
    designs that insert or derive it are pointed at its new place. Returns the new path."""
    try:
        name = core.design_name(path)
        users = _open_referrers(path)
        loaded = doc_for_file(path)
        if loaded is not None and (_has_views(loaded) or is_modified(loaded) or not users):
            if not _has_views(loaded) and not is_modified(loaded):
                App.closeDocument(loaded.Name)  # read for a link that is gone: not in use
            else:
                commands.tell(tr("Close {name} before moving it.", name=name))
                return None
        if users:
            commands.tell(
                trn("Close {names} first: it uses {design}, and it is pointed at its new place.",
                    "Close {names} first: they use {design}, and they are pointed at its new place.",
                    len(users), names=", ".join(users), design=name)
            )
            return None
        new, updated = core.move_design(
            path,
            folder,
            _place_root(path),
            _git_here(path),
            os.path.join(user_dir(), "Fission180", "versions"),
            users_searched(path),
        )
        where = os.path.basename(os.path.normpath(folder)) or folder
        log(
            "moved %s to %s%s" % (path, new, ("; updated " + ", ".join(updated)) if updated else "")
        )
        commands.tell(
            trn("{design} moved to {folder} with its versions ({names} now points there).",
                "{design} moved to {folder} with its versions ({names} now point there).",
                len(updated), design=name, folder=where, names=", ".join(core.design_name(u) for u in updated))
            if updated
            else tr("{design} moved to {folder} with its versions.", design=name, folder=where)
        )
        _refresh_views(new)
        return new
    except core.StoreError as exc:  # refused with the reason (a name taken, the same folder)
        log("move refused: %s" % exc)
        commands.tell(tr("Could not move: {error}", error=str(exc)))
        return None
    except Exception as exc:
        warn("move: %s" % exc)
        commands.tell(tr("Could not move: {error}", error=str(exc)))
        return None


def rename_design(path, new_name):
    """The design under another name, its versions and the designs that use it following. The new
    path; raises StoreError with the reason."""
    loaded = doc_for_file(path)
    if loaded is not None and not _has_views(loaded) and not is_modified(loaded):
        App.closeDocument(loaded.Name)  # (read for a link that is gone: not in use)
    return core.rename_design(
        path,
        new_name,
        _place_root(path),
        _git_here(path),
        users_searched(path),
        os.path.join(user_dir(), "Fission180", "versions"),
    )


def copy_design(path, folder):
    """Copy a design to `folder` (Fusion's Copy): a separate design whose versions start at
    v1; its links and Derives still point at the same designs. Returns the new path."""
    try:
        source = doc_for_file(path)
        if source is not None and is_modified(source):
            commands.tell(
                tr("{design} has unsaved changes: only its saved file is copied.", design=core.design_name(path))
            )
        new = core.copy_design(path, folder)
        info = None
        try:
            listed = store_of(path).versions()
            number = listed[-1].number if listed else 0
            info = store_of(new).record(
                tr("Copy of {design} v{number}", design=core.design_name(path), number=number)
                if number
                else tr("Copy of {design}", design=core.design_name(path))
            )
        except Exception as exc:
            warn("the copy's first version could not be recorded: %s" % exc)
        log("copied %s to %s" % (path, new))
        name, made = core.design_name(path), core.design_name(new)
        where = os.path.basename(os.path.normpath(folder)) or folder
        commands.tell(
            tr("{design} copied to {folder} as {copy} ({version}).", design=name, folder=where, copy=made,
               version=info.label)
            if info is not None
            else tr("{design} copied to {folder} as {copy}.", design=name, folder=where, copy=made)
        )
        _refresh_views(new)
        return new
    except core.StoreError as exc:
        log("copy refused: %s" % exc)
        commands.tell(tr("Could not copy: {error}", error=str(exc)))
        return None
    except Exception as exc:
        warn("copy: %s" % exc)
        commands.tell(tr("Could not copy: {error}", error=str(exc)))
        return None


def _gone(path):
    """The words for a design whose file is no longer where it was."""
    if not path:
        return tr("The design is not there any more.")
    return tr("{file} is not there any more.", file=os.path.basename(path))


def delete_design(path, root=None, parent=None):
    """Delete a design (the Data Panel and Home, Luca 2026-10-23): after a question it moves,
    with its plain versions, to the trash folder of its place (`root`, default the project
    folder; a design outside it: a trash folder beside it). Nothing is deleted for good: it
    can be taken back from there with the file manager (Fusion keeps deleted designs to
    restore too). An open design is closed first, and the question says so (and that its
    unsaved changes are lost); open designs that insert it are named (their link breaks).
    Home's recent list forgets it. A STEP / IGES file goes the same way. Returns the path
    in the trash folder, or None."""
    try:
        if not path or not os.path.exists(path):
            commands.tell(_gone(path))
            return None
        cad = core.is_cad_file(path)
        name = os.path.basename(path) if cad else core.design_name(path)
        root = root or project_folder()
        trash_root = root if core.inside(root, path) else os.path.dirname(path)
        trash = os.path.join(trash_root, core.TRASH_FOLDER)
        doc = doc_for_file(path)
        users = [] if cad else _open_referrers(path)
        using, using_text = ([], "") if cad else _users_text(path)
        shown = doc is not None and _has_views(doc)
        lines = [
            tr("Move {name} to the trash folder?", name=name),
            "",
            tr("It goes to {trash}, where you can take it back with the file manager.", trash=trash),
        ]
        if shown:
            lines += [
                "",
                tr("It is open: its tab will be closed and its unsaved changes are lost.")
                if is_modified(doc)
                else tr("It is open: its tab will be closed."),
            ]
        if using:
            lines += [
                "",
                trn("{names} uses it: its link to it will be broken.",
                    "{names} use it: their link to it will be broken.", len(using), names=using_text),
            ]
        if not _ask_delete(parent, name, tjoin("\n", lines)):
            return None
        if doc is not None and (shown or not users):
            close_without_asking(doc)  # (a design read only for another one's link stays)
        target = core.trash_design(path, trash_root)
        log("deleted %s: moved to %s" % (path, target))
        try:
            from . import home_ui

            home_ui.forget_file(path)
        except Exception as exc:
            warn("home: %s" % exc)
        commands.tell(tr("{name} is in the trash folder ({trash}).", name=name, trash=trash))
        _refresh_views()
        return target
    except Exception as exc:
        warn("delete: %s" % exc)
        commands.tell(tr("Could not delete: {error}", error=str(exc)))
        return None


# -- whole folders (wave 7: the Data Panel's folder menu had Open and Rename only) ----
def _folder_in_use(folder, verb):
    """True (and it is said) when the folder cannot be touched now (_folder_refusal)."""
    why = _folder_refusal(folder, verb)
    if why:
        commands.tell(why)
    return bool(why)


def _folder_refusal(folder, verb):
    """Why the folder cannot be touched now, or "": a design of it is open, or an open design
    uses one of its designs."""
    name = os.path.basename(os.path.normpath(folder))
    opened, unseen = [], []
    for doc_name in App.listDocuments():
        doc = App.getDocument(doc_name)
        if doc.FileName and core.inside(folder, doc.FileName):
            (opened if _has_views(doc) or is_modified(doc) else unseen).append(doc)
    if opened:
        labels = [doc.Label for doc in opened]
        return trn("Close {names} first: it is in {folder}.", "Close {names} first: they are in {folder}.",
                   len(labels), names=", ".join(labels), folder=name)
    users = _open_referrers(folder)
    if users:
        named = {"names": ", ".join(users), "folder": name}
        if verb == "renaming":
            return trn("Close {names} first: it uses designs of {folder}, and renaming needs them where they are.",
                       "Close {names} first: they use designs of {folder}, and renaming needs them where they are.",
                       len(users), **named)
        if verb == "moving":
            return trn("Close {names} first: it uses designs of {folder}, and moving needs them where they are.",
                       "Close {names} first: they use designs of {folder}, and moving needs them where they are.",
                       len(users), **named)
        return trn("Close {names} first: it uses designs of {folder}, and deleting needs them where they are.",
                   "Close {names} first: they use designs of {folder}, and deleting needs them where they are.",
                   len(users), **named)
    for doc in unseen:  # (read for the links of a design that is closed by now: not in use)
        App.closeDocument(doc.Name)
    return ""


def rename_folder(folder, target):
    """The folder gets the name `target` (a path beside it): the designs elsewhere that use one of
    its designs find it there, and the versions follow. Raises StoreError with the reason."""
    why = _folder_refusal(folder, "renaming")
    if why:
        raise core.StoreError(why)
    _moved, updated = _move_tree(folder, target)
    log("renamed the folder %s to %s" % (folder, target))
    if updated:
        commands.tell(
            trn("{folder}: {n} other design now points to it.", "{folder}: {n} other designs now point to it.",
                len(updated), folder=os.path.basename(target))
        )


def _move_tree(folder, target):
    return core.move_tree(
        folder,
        target,
        users_searched(folder),
        _place_root(folder),
        _git_here(folder),
        os.path.join(user_dir(), "Fission180", "versions"),
    )


def move_folder(folder, target_parent):
    """Move a folder with everything in it into `target_parent` (Fusion's Move on a
    folder): each design goes with its versions, and the designs elsewhere that insert one
    of them are pointed at its new place. Returns the folder's new path, or None (said)."""
    from . import data_panel_core as dp

    try:
        name = os.path.basename(os.path.normpath(folder))
        refusal = dp.folder_refusal(folder, target_parent, "move")
        if refusal:
            commands.tell(tr("Could not move: {error}", error=refusal))
            return None
        if _folder_in_use(folder, "moving"):
            return None
        target = os.path.join(os.path.abspath(target_parent), name)
        moved, updated = _move_tree(folder, target)
        log("moved the folder %s to %s" % (folder, target))
        where = os.path.basename(os.path.normpath(target_parent)) or target_parent
        commands.tell(
            trn("{name} moved to {folder} with {n} design ({others} other designs now point there).",
                "{name} moved to {folder} with {n} designs ({others} other designs now point there).",
                len(moved), name=name, folder=where, others=len(updated))
            if updated
            else trn("{name} moved to {folder} with {n} design.", "{name} moved to {folder} with {n} designs.",
                     len(moved), name=name, folder=where)
        )
        _refresh_views()
        return target
    except core.StoreError as exc:
        log("folder move refused: %s" % exc)
        commands.tell(tr("Could not move: {error}", error=str(exc)))
        return None
    except Exception as exc:
        warn("folder move: %s" % exc)
        commands.tell(tr("Could not move: {error}", error=str(exc)))
        return None


def copy_folder(folder, target_parent):
    """Copy a folder with everything in it into `target_parent`: every design a separate
    design (v1), under the folder's name or "Name 2" when taken. Returns the new path."""
    from . import data_panel_core as dp

    try:
        name = os.path.basename(os.path.normpath(folder))
        refusal = dp.folder_refusal(folder, target_parent, "copy")
        if refusal:
            commands.tell(tr("Could not copy: {error}", error=refusal))
            return None
        os.makedirs(target_parent, exist_ok=True)
        new_name = core.unique_name(target_parent, name)
        plan = dp.tree_plan(folder, target_parent, new_name)
        for made in plan["folders"]:
            os.makedirs(made, exist_ok=True)

        for design, there in plan["designs"]:
            new = core.copy_design(design, there)
            try:
                store_of(new).record(tr("Copy of {design}", design=core.design_name(design)))
            except Exception as exc:
                warn("the copy's first version could not be recorded: %s" % exc)
        for source, target in plan["files"]:
            shutil.copy2(source, target)
        log("copied the folder %s to %s" % (folder, plan["root"]))
        commands.tell(
            trn("{name} copied to {folder} as {copy} ({n} design, each a separate design).",
                "{name} copied to {folder} as {copy} ({n} designs, each a separate design).",
                len(plan["designs"]), name=name, copy=new_name,
                folder=os.path.basename(os.path.normpath(target_parent)) or target_parent)
        )
        _refresh_views()
        return plan["root"]
    except Exception as exc:
        warn("folder copy: %s" % exc)
        commands.tell(tr("Could not copy: {error}", error=str(exc)))
        return None


# Tests put a function(path) -> bool here instead of the system's trash.
SYSTEM_TRASH = None


def _to_system_trash(path):
    try:
        if SYSTEM_TRASH is not None:
            return bool(SYSTEM_TRASH(path))
        return bool(QtCore.QFile.moveToTrash(path))
    except Exception as exc:
        log("the system's trash did not take %s: %s" % (path, exc))
        return False


def delete_folder(folder, root=None, parent=None):
    """Delete a folder of the Data Panel: after a question it goes, with everything in it, to
    the system's trash (the recycle bin), where it can be taken back; a place without one (a
    NAS share) keeps it in its own trash folder instead, like deleted designs. Nothing is
    deleted for good. Refused while one of its designs is open. True when it went."""
    from . import data_panel_core as dp

    try:
        if not folder or not os.path.isdir(folder):
            commands.tell(
                tr("{file} is not there any more.", file=os.path.basename(folder))
                if folder
                else tr("The folder is not there any more.")
            )
            return False
        name = os.path.basename(os.path.normpath(folder))
        if _folder_in_use(folder, "deleting"):
            return False
        designs = dp.designs_under(folder)
        count = len(designs)
        text = [tr("Move the folder {name} to the trash?", name=name)]
        if count:
            text.append(trn("{n} design in it goes with it.", "{n} designs in it go with it.", count))
        using, using_text = _users_text(folder)
        if using:
            text.append(
                trn("{names} uses designs of it: its links to them will be broken.",
                    "{names} use designs of it: their links to them will be broken.", len(using), names=using_text)
            )
        text.append(tr("You can take it back from the trash of your computer."))
        if not _ask_delete(parent, name, tjoin("\n\n", text)):
            return False
        root = root or project_folder()
        if _to_system_trash(folder):
            said = tr("{name} is in the trash of your computer.", name=name)
        else:
            trash_root = root if core.inside(root, folder) else os.path.dirname(folder)
            trash = os.path.join(trash_root, core.TRASH_FOLDER)
            os.makedirs(trash, exist_ok=True)
            os_files.move_path(folder, os.path.join(trash, core.unique_name(trash, name)))
            said = tr("{name} is in the trash folder ({trash}).", name=name, trash=trash)
        log("deleted the folder %s: %s" % (folder, said))
        try:
            from . import home_ui

            for design in designs:
                home_ui.forget_file(design)
        except Exception as exc:
            warn("home: %s" % exc)
        commands.tell(said)
        _refresh_views()
        return True
    except Exception as exc:
        warn("delete folder: %s" % exc)
        commands.tell(tr("Could not delete: {error}", error=str(exc)))
        return False


def _ask_delete(parent, name, text):
    """The Delete question: Move to Trash, or Cancel (the default: Enter keeps the design)."""
    box = QtWidgets.QMessageBox(parent or _main())
    box.setObjectName("Fission180DeleteQuestion")
    box.setIcon(QtWidgets.QMessageBox.Question)
    box.setWindowTitle(tr("Delete {name}", name=name))
    box.setText(text)
    yes = box.addButton(tr("Move to Trash"), QtWidgets.QMessageBox.AcceptRole)
    yes.setObjectName("Fission180DeleteYes")
    no = box.addButton(QtWidgets.QMessageBox.Cancel)
    no.setObjectName("Fission180DeleteCancel")
    box.setDefaultButton(no)
    box.exec()
    clicked = box.clickedButton()
    return clicked is not None and clicked.objectName() == "Fission180DeleteYes"


def keep_conflict_copy(copy, original, root=None):
    """Keep This One: a sync app's conflict copy becomes the design; the other one goes to
    the trash folder of its place (never deleted). The design's path, or None."""
    try:
        for path in (copy, original):
            if doc_for_file(path) is not None:
                raise core.StoreError(tr("Close {design} first.", design=core.design_name(path)))
        if os.path.exists(original):
            core.trash_design(original, root or project_folder())
        os_files.replace_file(copy, original)
        log("kept %s as %s (the other one is in the trash folder)" % (copy, original))
        commands.tell(
            tr("{design} is the design now; the other one is in the {folder} folder.",
               design=core.design_name(original), folder=core.TRASH_FOLDER)
        )
        return original
    except Exception as exc:
        warn("keep this one: %s" % exc)
        commands.tell(tr("Could not keep this one: {error}", error=str(exc)))
        return None


def compare_files(path_a, path_b):
    """Compare a sync app's conflict copy with its original."""
    return _show(CompareFilesDialog(path_a, path_b), "compare:" + path_a)


def _show_in_folder(path):
    try:
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(os.path.dirname(path)))
    except Exception as exc:
        warn("show in folder: %s" % exc)


def _to_front(name):
    """The open design `name` becomes the active one, its tab in front (made when it has none:
    a design opened only because another one links to it). Setting the active design alone
    was undone by the tab still in front (a linked component's Open showed nothing on CI)."""
    try:
        if name not in App.listDocuments():
            return
        doc = App.getDocument(name)
        App.setActiveDocument(name)
        from . import drawing_ui

        if drawing_ui.show_design(doc):
            return
        gd = gui_doc(doc)
        if gd is None:
            return
        Gui.setActiveDocument(name)
        if not gd.mdiViewsOfType("Gui::View3DInventor"):
            Gui.runCommand("Std_ViewCreate", 0)
        drawing_ui.show_design(doc)
    except Exception as exc:
        warn("could not bring %s to the front: %s" % (name, exc))


@busy.says(lambda path: tr("Opening {design}", design=core.design_name(path)))
def open_design(path):
    """Open a design from the Data Panel (bring it to the front if it is open already). A
    STEP / IGES file opens as a new design with its components (Fusion opens an uploaded
    file as a design)."""
    if core.is_cad_file(path):
        from . import exchange_core, exchange_ui

        try:
            return exchange_ui.open_file(path)
        except exchange_core.ExchangeError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("could not open %s: %s" % (path, exc))
            commands.tell(tr("The file could not be opened: {error}", error=str(exc)))
        return None
    try:
        existing = doc_for_file(path)
        # (one read only in part for a design that has it inserted is read whole below)
        if existing is not None and not getattr(existing, "Partial", False):
            _to_front(existing.Name)  # (its view gets the keyboard: drawing_ui.show_design)
            return existing
        if not os.path.isfile(path):
            commands.tell(_gone(path))
            return None
        from . import save_progress, vr_feedback

        try:
            big = os.path.getsize(path) > save_progress.BIG
        except OSError:
            big = False
        # (FreeCAD reads it on the window's own thread: a big design on a network drive took
        # minutes in which nothing was seen to happen)
        words = tr("Opening {design}", design=core.design_name(path))
        with vr_feedback.busy(words + "\u2026"), save_progress.Window(words, big, stop=False):
            doc = App.openDocument(path)
        try:
            Gui.SendMsgToActiveView("ViewFit")
        except Exception:
            pass
        log("opened %s" % path)
        return doc
    except Exception as exc:
        what = design_save.damage(path)
        if what:
            _say_damaged(path, what, False)
        else:
            warn("could not open %s: %s" % (path, exc))
            commands.tell(tr("The design could not be opened: {error}", error=str(exc)))
        return None


def _insert_cad(path):
    try:
        from . import exchange_core, exchange_ui

        exchange_ui.insert_cad_file(path)
    except exchange_core.ExchangeError as exc:
        commands.tell(str(exc))
    except Exception as exc:
        warn("insert: %s" % exc)
        commands.tell(tr("The file could not be inserted: {error}", error=str(exc)))


def _ensure_dock():
    dock = _state.get("dock")
    if dock is not None:
        try:
            dock.objectName()
            return dock
        except RuntimeError:
            pass
    main = _main()
    dock = QtWidgets.QDockWidget(tr("DATA PANEL"), main)
    dock.setObjectName("Fission180DataPanelDock")
    dock.toggleViewAction().setVisible(False)
    from . import data_panel_ui

    panel = data_panel_ui.DataPanel()
    dock.setWidget(panel)
    dock.setTitleBarWidget(_panel_title(dock))
    main.addDockWidget(mirror.side(QtCore.Qt.LeftDockWidgetArea), dock)
    _state["dock"], _state["panel"] = dock, panel
    _state["beside"] = _panel_beside_browser(main, dock)
    return dock


PANEL_WIDTH = 320  # px, the Data Panel when it opens


def _panel_title(dock):
    """The panel's own title bar: its name and a close button a person can see (the dock's
    own was a faint 8-pixel square: book parity report)."""
    bar = QtWidgets.QWidget(dock)
    bar.setObjectName("Fission180DataPanelTitle")
    row = QtWidgets.QHBoxLayout(bar)
    row.setContentsMargins(8, 4, 4, 2)
    label = QtWidgets.QLabel(tr("DATA PANEL"))
    row.addWidget(label, 1)
    close = QtWidgets.QToolButton()
    close.setObjectName("Fission180DataPanelClose")
    close.setText("\u2715")
    close.setAutoRaise(True)
    close.setToolTip(tr("Close the Data Panel  (Ctrl+Alt+P)"))
    font = close.font()
    font.setPointSizeF(font.pointSizeF() * 1.25)
    close.setFont(font)
    close.setMinimumSize(26, 24)
    close.clicked.connect(lambda *_: hide_panel())
    row.addWidget(close)
    return bar


def _panel_beside_browser(main, dock):
    """Fusion's Data Panel comes in on the left over the whole height, the browser beside
    it. FreeCAD put a new dock under the browser, where it was a small square (book parity
    report). Only where the browser is docked on the left; a floating or moved browser is
    left alone. True when the two stand side by side afterwards."""
    try:
        from . import browser_ui

        browser = browser_ui._state.get("dock")
        if browser is None or browser.isFloating() or not browser.isVisible():
            return False  # (Home is in front: tried again the next time the panel shows)
        if dock.isFloating() or main.dockWidgetArea(dock) != mirror.side(QtCore.Qt.LeftDockWidgetArea):
            return True  # the person moved the panel: theirs
        if main.dockWidgetArea(browser) != mirror.side(QtCore.Qt.LeftDockWidgetArea):
            return True
        if browser_ui._in_overlay(browser):
            return False
        wide = max(browser.width(), 200)  # the browser keeps the width it had
        main.splitDockWidget(*mirror.in_order(dock, browser), QtCore.Qt.Horizontal)
        # Qt shares the browser's old width between the two unless each has a least width
        # (the browser came out 64 pixels wide): the 3D view gives the room
        if not _state.get("browser_min"):
            _state["browser_min"] = (browser, browser.minimumWidth())
        browser.setMinimumWidth(wide)
        dock.setMinimumWidth(PANEL_WIDTH - 30)
        main.resizeDocks([dock, browser], [PANEL_WIDTH, wide], QtCore.Qt.Horizontal)
        return True
    except Exception as exc:
        warn("data panel: beside the browser: %s" % exc)
        return True


def panel():
    return _state.get("panel")


def show_panel():
    dock = _ensure_dock()
    if not _state.get("beside"):  # (it was made while Home hid the browser)
        _state["beside"] = _panel_beside_browser(_main(), dock)
    wide = None if dock.isVisible() else _browser_before_panel()
    dock.show()
    dock.raise_()
    if wide is not None:
        _browser_beside_panel(dock, wide)
    _state["panel"].refresh()


def hide_panel():
    dock = _state.get("dock")
    # the browser's width beside the panel (a person may have widened it there)
    wide = _browser_width() if dock is not None and _alive(dock) else None
    if dock is not None:
        try:
            dock.hide()
        except RuntimeError:
            pass
    _browser_back(wide)


def _browser_beside():
    """The browser, when the panel stands beside it (the panel's own place), else None."""
    kept = _state.get("browser_min")
    if not kept or not _state.get("beside"):
        return None
    try:
        if kept[0].isFloating() or not kept[0].isVisible():
            return None
    except RuntimeError:
        _state["browser_min"] = None
        return None
    return kept[0]


def _browser_width():
    browser = _browser_beside()
    try:
        return browser.width() if browser is not None else None
    except RuntimeError:
        return None


def _browser_before_panel():
    """The panel is about to come back beside the browser: the browser's width now (None
    when the panel is not beside it), kept as its least width while the panel shows."""
    browser = _browser_beside()
    if browser is None:
        return None
    try:
        wide = max(browser.width(), 200)
        browser.setMinimumWidth(wide)
        return wide
    except Exception as exc:
        warn("data panel: the browser's width: %s" % exc)
        return None


def _browser_beside_panel(dock, wide):
    """The panel is back: the browser keeps the width it had, the 3D view gives the room (Qt
    shares the browser's room between the two otherwise: the browser came out 200 px wide the
    second time the panel showed), as when the panel first came (_panel_beside_browser)."""
    browser = _browser_beside()
    if browser is None:
        return
    try:
        _main().resizeDocks([dock, browser], [PANEL_WIDTH, wide], QtCore.Qt.Horizontal)
    except Exception as exc:
        warn("data panel: the browser's width: %s" % exc)


def _browser_back(wide):
    """The panel went: the browser gets back the width it had beside it, the 3D view the
    panel's room. Qt gave the panel's room to the browser: it stayed about twice as wide
    (256 -> 498 px), the 3D view that much narrower, also for the next design (phone pass,
    2026-12-14; on the PC too). `wide` None: only the browser's own least width back."""
    kept = _state.get("browser_min")
    if not kept:
        return
    browser, least = kept
    try:
        browser.setMinimumWidth(least)
        if wide is not None:
            _main().resizeDocks([browser], [wide], QtCore.Qt.Horizontal)
    except RuntimeError:
        _state["browser_min"] = None
    except Exception as exc:
        warn("data panel: the browser's width: %s" % exc)


def toggle_panel():
    dock = _state.get("dock")
    if dock is not None and _alive(dock):
        hide_panel()
    else:
        show_panel()


def panel_visible():
    dock = _state.get("dock")
    return bool(dock is not None and _alive(dock))


# -- Insert Design (a link to another design, by relative path) ----
def insert_design(path=None, configuration=None):
    """Insert another design into the active one as a component linked to its file (Fusion's
    Insert into Current Design; FreeCAD stores the link by its path relative to this design,
    so a project folder moved as a whole keeps working), then place it (Fusion's Initial
    Position: the Move dialog). The design must be saved first. design_insert does it.
    A configured design asks which configuration first (Select Configuration), unless
    `configuration` (the id of its table's row) says it."""
    doc = _active_doc()
    if doc is None:
        doc = App.newDocument("Design")
    if version_of(doc):
        commands.tell(tr("This is an older version opened read-only: nothing can be inserted here."))
        return
    if not doc.FileName:
        commands.tell(tr("Save the design first: a linked design is stored relative to this file."))
        save_design(doc, after=lambda: insert_design(path, configuration))
        return
    if path is None:
        try:
            path, _filter = QtWidgets.QFileDialog.getOpenFileName(
                _main(), tr("Insert Design"), project_folder(), tr("Designs (*.FCStd)")
            )
        except Exception as exc:
            warn("insert design: %s" % exc)
            return
        if not path:
            return
    if core.same_path(path, doc.FileName):
        commands.tell(tr("A design cannot be inserted into itself."))
        return
    if not os.path.isfile(path):
        commands.tell(tr("The design {path} was not found.", path=path))
        return
    opened = ""
    try:
        other = None
        for name in App.listDocuments():
            if core.same_path(App.getDocument(name).FileName, path):
                other = App.getDocument(name)
                break
        if other is None or getattr(other, "Partial", False):
            # hidden: no tab of its own (one FreeCAD read in part, only the objects another
            # design links, is read whole)
            other = App.openDocument(path, True)
            _restore_active(doc.Name)
            opened = other.Name
        from . import configurations

        table = configurations.load(other)
        if table is not None and configuration is None:
            from . import configurations_ui

            configurations_ui.select_configuration(
                other,
                lambda row_id: insert_design(path, row_id),
                cancelled=lambda: _close_hidden(opened, doc.Name) if opened else None,
            )
            return None
        # Fusion inserts the design as one linked component (help "Insert designs"), then
        # its Initial Position dialog places it.
        from . import components, design_insert, exchange_ui

        doc.openTransaction(tr("Insert Design"))
        try:
            made = [
                design_insert.insert_linked(
                    doc, other, components.active_component(doc), configuration=configuration
                )
            ]
        except ValueError as exc:
            from . import transactions

            transactions.close(doc, abort=True)
            commands.tell(str(exc))
            return None
        from . import transactions

        transactions.close(doc)
        doc.recompute()
        rel = core.relative_path(doc.FileName, path)
        log("inserted %s, linked by the relative path %s" % (core.design_name(path), rel))
        commands.tell(
            tr("Inserted {design} as a component linked to its file: place it, then OK.", design=core.design_name(path))
        )
        exchange_ui.place_after(doc.Name, made[0].Name)
        return made
    except Exception as exc:
        try:
            from . import transactions

            transactions.close(doc, abort=True)
        except Exception:
            pass
        warn("insert design failed: %s" % exc)
        commands.tell(tr("The design could not be inserted: {error}", error=str(exc)))
        return None


def insert_designs(paths):
    """Insert into Current Design with several cards selected: each design comes in as a component
    linked to its file, side by side, in one undo step; then the Move dialog places them all (as
    exchange_ui.insert_cad_files does with STEP files). A configured design shows its active
    configuration. One design: insert_design. Returns the components."""
    paths = [p for k, p in enumerate(paths) if p and p not in paths[:k]]
    if len(paths) < 2:
        return insert_design(*paths) if paths else None
    doc = _active_doc() or App.newDocument("Design")
    if version_of(doc):
        commands.tell(tr("This is an older version opened read-only: nothing can be inserted here."))
        return None
    if not doc.FileName:
        commands.tell(tr("Save the design first: a linked design is stored relative to this file."))
        save_design(doc, after=lambda: insert_designs(paths))
        return None
    if not commands.finish_open_dialog():
        return None
    from . import components, design_insert, exchange_ui, transactions

    others, refused = [], []
    for path in paths:  # (all read before the undo step: opening a design would cut it short)
        name = core.design_name(path)
        try:
            if core.same_path(path, doc.FileName):
                raise ValueError(tr("a design cannot be inserted into itself"))
            if not os.path.isfile(path):
                raise ValueError(tr("its file was not found"))
            other = next(
                (d for d in App.listDocuments().values() if core.same_path(d.FileName, path)), None
            )
            if other is None or getattr(other, "Partial", False):
                other = App.openDocument(path, True)
                _restore_active(doc.Name)
            others.append((name, other.Name))
        except Exception as exc:
            refused.append(tfmt("{design}: {error}", design=name, error=str(exc)))
    made = []
    try:
        doc.openTransaction(tr("Insert Designs"))
        parent = components.active_component(doc)
        for name, other in others:
            try:
                made.append(design_insert.insert_linked(doc, App.getDocument(other), parent))
            except ValueError as exc:
                refused.append(tfmt("{design}: {error}", design=name, error=str(exc)))
        doc.recompute()
        exchange_ui.lay_side_by_side(made)
        transactions.close(doc, abort=not made)
        doc.recompute()
    except Exception as exc:
        try:
            transactions.close(doc, abort=True)
        except Exception:
            pass
        warn("insert designs failed: %s" % exc)
        commands.tell(tr("The designs could not be inserted: {error}", error=str(exc)))
        return None
    log("inserted %d linked designs, %d refused" % (len(made), len(refused)))
    text = trn(
        "Inserted {n} design, linked to its file: place it, then OK.",
        "Inserted {n} designs, each linked to its file: place them, then OK.",
        len(made),
    )
    commands.tell(
        tjoin(" ", ([text] if made else []) + [tr("Not inserted: {reason}.", reason=r) for r in refused])
    )
    if made:
        exchange_ui.place_after(doc.Name, [c.Name for c in made])
    return made


# -- a copy of another design (a card dragged from the Data Panel) ----
ACTIVE = object()  # insert_copy's `parent`: the design's active component


def insert_copy(path, doc=None, parent=ACTIVE, place=True):
    """Copy the design `path` into `doc` (default: the active design; none open: a new one)
    as one component holding its components, bodies and every step, with no link back to
    the file (Luca's wish: a design dragged from the Data Panel comes in as a copy; Fusion's
    Insert + Break Link in one go). It goes into the component `parent` (ACTIVE: the active
    one; None: the top of the design), one undo step, then the Move dialog places it like
    Insert into Current Design does (place=False: it stays where it came in).
    An unsaved design takes a copy too: nothing is stored relative to its file."""
    if doc is None:
        doc = _active_doc()
    if doc is None:
        doc = App.newDocument("Untitled")
    if version_of(doc):
        commands.tell(tr("This is an older version opened read-only: nothing can be inserted here."))
        return None
    if not path or not os.path.isfile(path):
        commands.tell(tr("The design {path} was not found.", path=path or ""))
        return None
    if not core.is_design(path):
        commands.tell(tr("Only designs (.FCStd) can be dragged into a design."))
        return None
    if doc.FileName and core.same_path(path, doc.FileName):
        commands.tell(tr("A design cannot be inserted into itself."))
        return None
    if not commands.finish_open_dialog():
        return None
    other = doc_for_file(path)
    opened = other is None
    if other is not None and is_modified(other):
        commands.tell(
            tr("{design} is open with unsaved changes: the copy is of what is open now.", design=core.design_name(path))
        )
    try:
        if opened:
            for name in App.listDocuments():  # read already for a link of another design
                if core.same_path(App.getDocument(name).FileName, path):
                    other = App.getDocument(name)
                    opened = False
                    break
        if other is None or getattr(other, "Partial", False):
            # hidden: no tab of its own (one FreeCAD read in part, only the objects another
            # design links, is read whole)
            other = App.openDocument(path, True)
            _restore_active(doc.Name)
        from . import components, design_insert, exchange_ui

        if parent is ACTIVE:
            parent = components.active_component(doc)
        doc.openTransaction(tr("Insert Copy"))
        try:
            comp = design_insert.insert_copy(doc, other, parent)
        except ValueError as exc:
            from . import transactions

            transactions.close(doc, abort=True)
            commands.tell(str(exc))
            return None
        from . import transactions

        transactions.close(doc)
        doc.recompute()
        log("inserted a copy of %s into %s" % (core.design_name(path), doc.Label))
        if place:
            commands.tell(
                tr("Inserted a copy of {design} (not linked to its file): place it, then OK.", design=core.design_name(path))
            )
            exchange_ui.place_after(doc.Name, comp.Name)
        return comp
    except Exception as exc:
        try:
            from . import transactions

            transactions.close(doc, abort=True)
        except Exception:
            pass
        warn("insert copy failed: %s" % exc)
        commands.tell(tr("The design could not be inserted: {error}", error=str(exc)))
        return None
    finally:
        if opened and other is not None:
            _close_hidden(other.Name, doc.Name)


def _close_hidden(name, keep_active):
    """Close a design read only to copy from it (it has no tab; the copy needs nothing of
    it: every step it uses was copied)."""
    try:
        if name not in App.listDocuments():
            return
        if _has_views(App.getDocument(name)):
            return
        App.closeDocument(name)
        _restore_active(keep_active)
    except Exception as exc:
        warn("closing %s: %s" % (name, exc))


# -- closing a changed design (Fusion's Automatic version on close) ----
class CloseDialog(QtWidgets.QDialog):
    """Closing a design with changes that are not saved, when they are not saved as a
    version by themselves (Automatic version on close off, a design never saved, an older
    version opened read-only): Save (with the Version Description; Enter saves), Don't Save,
    Cancel. Non-modal like every Fission 180 dialog; `choice` says what was pressed."""

    def __init__(self, doc):
        super().__init__(_main())
        self.setObjectName("Fission180CloseDialog")
        self.setWindowTitle(tr("Close {design}", design=doc.Label))
        self.setModal(True)
        self.setMinimumWidth(460)
        self.choice = None
        self.doc_name = doc.Name
        older = version_of(doc)
        self.kind = "older" if older else ("saved" if doc.FileName else "new")
        if self.kind == "saved" and must_ask(doc):
            from . import locations_ui

            # (the automatic version on close wrote over other people's work, and over a file
            # opened read-only: files bug hunt, 2026-12-21)
            new_only = doc.Name in _damaged or locations_ui.is_read_only(doc)
            self.kind = "read_only" if new_only else "changed"
        layout = QtWidgets.QVBoxLayout(self)
        if self.kind == "older":
            words = (
                tr("This is v{number} of {design}, opened read-only, and it was changed. The changes are "
                "lost when it closes; to keep them, Cancel and press Save (Save As Latest or "
                "Save As New Design).", number=older[1], design=core.design_name(older[0]))
            )
        elif self.kind == "read_only":
            words = (
                tr("{design} was changed here, but it was opened from a damaged file. Save your changes as a new "
                   "design before it closes?", design=doc.Label)
                if doc.Name in _damaged
                else tr("{design} was changed here, but it was opened read-only. Save your changes as a new design "
                        "before it closes?", design=doc.Label)
            )
        elif self.kind == "changed":
            words = (
                tr("{design} has changes that are not saved, and its file was saved by somebody else (or "
                "another window) since you opened it. Save yours before it closes? You are asked "
                "how.", design=doc.Label)
            )
        elif self.kind == "saved":
            words = (
                tr("{design} has changes that are not saved. Save them as a new version before it "
                "closes?", design=doc.Label)
            )
        else:
            words = tr("{design} has never been saved. Save it before it closes?", design=doc.Label)
        text = QtWidgets.QLabel(words)
        text.setWordWrap(True)
        layout.addWidget(text)
        self.description = None
        if self.kind == "saved":
            layout.addWidget(QtWidgets.QLabel(tr("Version Description")))
            self.description = QtWidgets.QLineEdit("")
            self.description.setObjectName("Fission180CloseDescription")
            self.description.setPlaceholderText(
                tr("What changed in this version (optional). Enter saves.")
            )
            self.description.returnPressed.connect(lambda: self._pick("save"))
            layout.addWidget(self.description)
        buttons = QtWidgets.QDialogButtonBox()
        self.save = None
        if self.kind != "older":
            self.save = buttons.addButton(
                tr("Save") if self.kind == "saved" else tr("Save..."), QtWidgets.QDialogButtonBox.AcceptRole
            )
            self.save.setObjectName("Fission180CloseSave")
            self.save.clicked.connect(lambda: self._pick("save"))
        discard = buttons.addButton(tr("Don't Save"), QtWidgets.QDialogButtonBox.DestructiveRole)
        discard.setObjectName("Fission180CloseDiscard")
        discard.clicked.connect(lambda: self._pick("discard"))
        cancel = buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        cancel.setObjectName("Fission180CloseCancel")
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if self.save is not None:
            # (macOS and GNOME put Don't Save first: it was the Enter button; _enter_button)
            _enter_button(self.save)
        else:
            # an older version has no Save here: Enter is Cancel, never Don't Save (Qt picked
            # Don't Save, the first button, in every platform's order: Enter threw the changes
            # away; scenario dialog_enter)
            _enter_button(cancel)
        if self.description is not None:
            self.description.setFocus()

    def text(self):
        return self.description.text().strip() if self.description is not None else ""

    def _pick(self, choice):
        self.choice = choice
        self.accept()


def _doc_of_view(widget):
    """The document whose 3D view `widget` (an MDI view) is, or None (another kind of
    view: FreeCAD handles its close)."""
    if widget.property("fission180Electronics"):  # a schematic's or board's tab
        from . import electronics_tabs

        return electronics_tabs.document_of(widget)
    for name in App.listDocuments():
        try:
            # A design closed from code (App.closeDocument) has lost its Gui document by
            # the time its views close: nothing to ask then.
            gdoc = Gui.getDocument(name)
            views = gdoc.mdiViewsOfType("Gui::View3DInventor") if gdoc is not None else []
        except Exception:
            continue
        for view in views:
            try:
                inner = view.graphicsView()
                if inner is not None and (inner is widget or widget.isAncestorOf(inner)):
                    return App.getDocument(name)
            except Exception:
                continue
    return None


def _last_view(doc):
    """True when closing one view closes the design (FreeCAD asks only then)."""
    try:
        return len(gui_doc(doc).mdiViewsOfType("Gui::MDIView")) + _electronics_tabs(doc) <= 1
    except Exception:
        return True


def _electronics_tabs(doc):
    """How many schematic and board tabs of the design are open (FreeCAD's list of views by type does not have the
    views made in Python)."""
    tabs = sys.modules.get(__package__ + ".electronics_tabs")
    return tabs.count(doc) if tabs is not None else 0


def close_without_asking(doc):
    """Close a design now (its changes saved or given up): FreeCAD's own prompt is not
    shown for a design closed this way."""
    name = doc.Name
    try:
        set_modified(doc, False)
        App.closeDocument(name)
        log("closed %s" % name)
    except Exception as exc:
        warn("closing %s: %s" % (name, exc))


def closing(doc):
    """A changed design is about to close (its last view, or Fission 180 quitting). Fusion:
    with Automatic version on close the changes become a version without a question.
    Returns True when the close can go on now (nothing to ask), False when Fission 180 asks
    first (CloseDialog; the close is done by its answer)."""
    if not is_modified(doc):
        return True
    if not version_of(doc) and doc.FileName and version_on_close() and not must_ask(doc):
        if save_version_now(doc, core.AUTO_CLOSE_DESCRIPTION):
            log("automatic version on close of %s" % doc.Label)
            return True
    return False


def ask_before_close(doc, after=None):
    """Show the CloseDialog for `doc`; `after(closed)` runs once the answer is carried out
    (closed: the design is gone)."""
    name = doc.Name
    dialog = CloseDialog(doc)

    def answered(_result=0):
        target = _document(name)
        choice = dialog.choice
        if target is None:
            done(True)
            return
        if choice == "discard":
            close_without_asking(target)
            done(True)
        elif choice == "save" and dialog.kind == "saved":
            if save_version_now(target, dialog.text()):
                close_without_asking(target)
                done(True)
            else:
                done(False)
        elif choice == "save":
            save = save_design_as if dialog.kind == "read_only" else save_design
            save(target, after=lambda: (_close_saved(name), done(_document(name) is None)))
        else:
            done(False)

    def done(closed):
        if after is not None:
            QtCore.QTimer.singleShot(0, lambda: after(closed))

    dialog.finished.connect(answered)
    _show(dialog, "close:" + name)
    return dialog


def _close_saved(name):
    doc = _document(name)
    if doc is not None and not is_modified(doc):
        close_without_asking(doc)


def _finish_dialog_of(doc):
    """The command open in `doc` ends before the design closes, as it does for Close All and for
    the next command: finished when it can be, else cancelled. (A saved design with Extrude open
    counted as unchanged: its tab closed without a word, the extrusion on the screen and in no
    version; 2026-12-23.) None: whichever design's it is (Fission 180 is quitting)."""
    from . import taskui

    try:
        dialog = taskui.current()
        own = getattr(dialog, "doc", None)
        if dialog is not None and (doc is None or (own is not None and own.Name == doc.Name)):
            typing = QtWidgets.QApplication.focusWidget()
            if isinstance(typing, QtWidgets.QLineEdit):
                typing.clearFocus()  # (a tab's x takes no focus: the number being typed counts)
            commands.finish_open_dialog()
        if _in_edit(doc):  # (an open sketch is no dialog: it was saved open, what stands on it as it was before)
            commands.finish_open_dialog()
    except Exception as exc:
        warn("the open command of a closing design: %s" % exc)


def _in_edit(doc):
    """A sketch is open in `doc` (None: in any design)."""
    for one in [doc] if doc is not None else list(App.listDocuments().values()):
        try:
            if Gui.getDocument(one.Name).getInEdit() is not None:
                return True
        except Exception:
            continue  # (a design without a window)
    return False


class _CloseWatch(QtCore.QObject):
    """Event filter on the designs' views and on the main window: a close of a changed
    design goes through closing() before FreeCAD's own Save / Discard question."""

    def eventFilter(self, obj, event):
        try:
            if event.type() != QtCore.QEvent.Close or not _state["on"]:
                return False
            if design_save.saving():
                event.ignore()  # (a save is being copied to a slow drive: not under it)
                return True
            if obj is _main():
                return self._quitting(event)
            doc = _doc_of_view(obj)
            if doc is None or not _last_view(doc):
                return False
            _finish_dialog_of(doc)
            if closing(doc):
                return False
            event.ignore()  # the dialog's answer closes it (or not)
            QtCore.QTimer.singleShot(0, lambda n=doc.Name: _ask_named(n))
            return True
        except Exception as exc:
            warn("closing: %s" % exc)
            return False

    def _quitting(self, event):
        if _state.get("quit_asked"):
            return False
        _finish_dialog_of(None)
        left = []
        for name in list(App.listDocuments()):
            doc = App.getDocument(name)
            if doc is not None and not closing(doc):
                left.append(name)
        if not left:
            return False
        event.ignore()
        QtCore.QTimer.singleShot(0, lambda: _ask_in_turn(left))
        return True


def _ask_named(name):
    doc = _document(name)
    if doc is not None and is_modified(doc):
        ask_before_close(doc)


def _ask_in_turn(names, then=None):
    """Quitting: ask about each changed design in turn; when none was cancelled, quit.
    `then` (Close All) is run instead of quitting."""
    names = [n for n in names if _document(n) is not None and is_modified(_document(n))]
    if not names:
        if then is not None:
            then()
            return
        _state["quit_asked"] = True
        try:
            _main().close()
        finally:
            _state["quit_asked"] = False
        return

    def after(closed):
        if closed:
            _ask_in_turn(names[1:], then)
        else:
            what = "quit" if then is None else "closing the designs"  # no-tr
            log("%s cancelled: %s stays open" % (what, names[0]))

    ask_before_close(_document(names[0]), after)


def close_all(keep=None):
    """Close All: every open design closes the way its own tab does: changes become a version
    by themselves (Automatic version on close) or Fission 180 asks (CloseDialog), one design
    after the other; Cancel stops, and what is still open stays open. `keep`: the name of a
    design that stays (Close Others). (FreeCAD's own Close All asked its own question.)"""
    if design_save.saving() or not commands.finish_open_dialog():
        return
    names = [
        n
        for n in App.listDocuments()
        if n != keep and _document(n) is not None and _has_views(_document(n))
    ]
    if not names:
        commands.tell(tr("No other design is open.") if keep else tr("No design is open."))
        return
    ask = [n for n in names if not closing(_document(n))]

    def close():
        for name in names:
            doc = _document(name)
            if doc is not None and not is_modified(doc):
                close_without_asking(doc)
        if keep is not None:
            return
        for name in list(App.listDocuments()):  # read only for the links of those just closed
            doc = _document(name)
            if doc is None or not doc.FileName or _has_views(doc) or is_modified(doc):
                continue
            App.closeDocument(name)

    _ask_in_turn(ask, close)


def _watch_closes(*_args):
    """Put the close watch on every design view (new ones as they become active)."""
    watch = _state.get("close_watch")
    if watch is None:
        return
    try:
        area = _main().findChild(QtWidgets.QMdiArea)
        for sub in area.subWindowList() if area is not None else []:
            widget = sub.widget()
            if widget is None or widget.property("fission180CloseWatch"):
                continue
            if widget.inherits("Gui::View3DInventor") or widget.property("fission180Electronics"):
                widget.installEventFilter(watch)
                widget.setProperty("fission180CloseWatch", True)
    except Exception as exc:
        warn("close watch: %s" % exc)


def _own_close_all():
    """FreeCAD's File > Close All runs Fission 180's while Fission 180 is on: its menu entry
    is rewired (the command itself is FreeCAD's C++ and cannot be replaced)."""
    if _state.get("close_all_hooked"):
        return
    try:
        for action in Gui.Command.get("Std_CloseAllWindows").getAction():
            # (this form ends FreeCAD's own C++ connection too; action.triggered.disconnect()
            # and action.disconnect(...) do not take it)
            if not QtCore.QObject.disconnect(action, QtCore.SIGNAL("triggered(bool)"), None, None):
                continue
            action.triggered.connect(lambda _=False: _close_all_entry())
            _state["close_all_hooked"] = True
    except Exception as exc:
        warn("Close All: %s" % exc)


def _close_all_entry():
    try:
        if _state["on"]:
            close_all()
        else:
            Gui.runCommand("Std_CloseAllWindows")
    except Exception as exc:
        warn("Close All: %s" % exc)


def _install_close_watch():
    _own_close_all()
    if _state.get("close_watch") is None:
        _state["close_watch"] = _CloseWatch()
    watch = _state["close_watch"]
    try:
        _main().installEventFilter(watch)
        area = _main().findChild(QtWidgets.QMdiArea)
        if area is not None and not _state.get("close_hooked"):
            area.subWindowActivated.connect(_watch_closes)
            _state["close_hooked"] = True
        _watch_closes()
    except Exception as exc:
        warn("close watch: %s" % exc)


def _remove_close_watch():
    watch = _state.get("close_watch")
    if watch is None:
        return
    try:
        _main().removeEventFilter(watch)
        area = _main().findChild(QtWidgets.QMdiArea)
        for sub in area.subWindowList() if area is not None else []:
            widget = sub.widget()
            if widget is not None and widget.property("fission180CloseWatch"):
                widget.removeEventFilter(watch)
                widget.setProperty("fission180CloseWatch", False)
    except Exception as exc:
        warn("close watch: %s" % exc)


# -- out of date: an inserted design or a Derive's source saved again ----
_FILE_DATES = {}  # design file -> ((mtime, size), LastModifiedDate in its Document.xml)


def _saved_date(path):
    """The LastModifiedDate stored in a design file (read again only when the file changes)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    stamp = (st.st_mtime, st.st_size)
    cached = _FILE_DATES.get(path)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    date = core.summary(path).get("lastModifiedDate")
    _FILE_DATES[path] = (stamp, date)
    return date


def _linked_copies(doc):
    """The copies inside `doc`'s linked components (Insert Design since exchange-2:
    design_insert.LinkedCopy, an XLink to a body of the other design)."""
    try:
        from . import design_insert

        return [
            f
            for comp in design_insert.linked_components(doc)
            for f in design_insert.copy_features(comp)
        ]
    except Exception as exc:
        warn("linked components: %s" % exc)
        return []


_LINKED = change_log.Once(errors=False)


def linked_documents(doc):
    """The other designs `doc` inserts (Insert Design's linked components, and the plain
    links older designs hold), as open documents. (Asked every two seconds: refresh_out_of_date.)"""
    there = App.listDocuments()
    names = _LINKED.ask(doc, lambda: [other.Name for other in _linked_now(doc)], tuple(there))
    return [there[name] for name in names if name in there]


def _linked_now(doc):
    found = []
    targets = [getattr(o, "LinkedObject", None) for o in doc.Objects if o.TypeId == "App::Link"]
    targets += [getattr(f, "Source", None) for f in _linked_copies(doc)]
    for target in targets:
        other = getattr(target, "Document", None)
        if other is None or other is doc or other in found:
            continue
        found.append(other)
    return found


def out_of_date(doc):
    """What of `doc` has a newer saved version, like Fusion's Out-of-Date icon:
    [(kind, name, words)] kind "link" (an inserted design saved again: name is its
    document), "derive" (a Derive's source saved again: name is the Derive) or "version"
    (doc is an older version opened read-only)."""
    found = []
    if doc is None:
        return found
    older = version_of(doc)
    if older:
        found.append(
            (
                "version",
                doc.Name,
                tr("This is v{number} of {design}; a newer version exists", number=older[1],
                   design=core.design_name(older[0])),
            )
        )
    for other in linked_documents(doc):
        try:
            if not other.FileName or is_modified(other):
                continue
            saved = _saved_date(other.FileName)
            loaded = getattr(other, "LastModifiedDate", "")
            if saved and loaded and saved != loaded:
                found.append(
                    ("link", other.Name, tr("{design} was saved again", design=core.design_name(other.FileName)))
                )
        except Exception:
            continue
    found += _linked_changed(doc, {name for kind, name, _w in found if kind == "link"})
    try:
        from . import derive, derive_core

        for master in derive.masters(doc):
            if derive.state(master, refresh=True) == derive_core.NEWER:
                found.append(
                    (
                        "derive",
                        master.Name,
                        tr("{derive}: {design} was saved again", derive=master.Label, design=master.SourceName),
                    )
                )
    except Exception as exc:
        warn("out of date: %s" % exc)
    return found


def _taken_again(doc, other):
    """The linked components of `doc` that take `other`'s file are up to date with it now
    (the browser's out-of-date mark goes, design_insert.out_of_date)."""
    try:
        from . import design_insert

        for comp in design_insert.linked_components(doc):
            path = design_insert.source_path(comp)
            if path and core.same_path(path, other.FileName):
                design_insert.mark_up_to_date(comp)
    except Exception as exc:
        warn("Get Latest: %s" % exc)


def _linked_changed(doc, named):
    """("link", ...) of the designs whose file changed since a linked component of `doc` was
    last brought up to date with it (design_insert.out_of_date: the file's bytes, not only
    its saved date, which has whole seconds), not in `named` already."""
    found = []
    try:
        from . import design_insert

        for comp in design_insert.linked_components(doc):
            if design_insert.in_place(comp) or not design_insert.out_of_date(comp):
                continue
            sources = [f.Source for f in design_insert.copy_features(comp) if f.Source]
            other = getattr(sources[0], "Document", None) if sources else None
            if other is None or other is doc or other.Name in named or is_modified(other):
                continue
            named.add(other.Name)
            found.append(
                ("link", other.Name, tr("{design} was saved again", design=core.design_name(other.FileName)))
            )
    except Exception as exc:
        warn("out of date: %s" % exc)
    return found


def _take_linked(doc, other):
    """Bring `doc`'s linked components that take the design `other` up to date: one undo step,
    and bodies made or deleted there come and go here, as with Get Latest on the component in
    the browser (design_insert.get_latest). False when only plain links use it."""
    from . import design_insert

    for comp in design_insert.linked_components(doc):
        path = design_insert.source_path(comp)
        if path and core.same_path(path, other.FileName):
            design_insert.get_latest(comp)
            return True
    return False


def get_latest(doc, kinds=("link", "derive"), only=None):
    """Fusion's Get All Latest: every inserted design saved again is read again (its links in
    the design follow), every out-of-date Derive is updated. `only`: the (kind, name) of one
    reference (out_of_date), which alone is taken. Returns how many."""
    if doc is None:
        return 0
    count = 0
    for kind, name, _words in out_of_date(doc):
        if kind not in kinds or (only is not None and (kind, name) != tuple(only)):
            continue
        try:
            if kind == "link":
                other = _document(name)
                if other is None:
                    continue
                from . import design_insert

                if _take_linked(doc, other):
                    _taken_again(doc, other)
                    count += 1
                    log("got the latest %s" % other.FileName)
                    continue
                active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
                try:
                    design_insert._read_again(other)  # (the links follow it)
                finally:
                    design_insert.keep_active(active)  # (restore() made it the active one)
                for feature in _linked_copies(doc):
                    # a linked component's copies only rebuild when touched
                    if getattr(getattr(feature, "Source", None), "Document", None) is other:
                        feature.touch()
                _taken_again(doc, other)
                count += 1
                log("got the latest %s" % other.FileName)
            elif kind == "derive":
                from . import derive_ui

                master = doc.getObject(name)
                if master is not None and derive_ui.update_derive(master):
                    count += 1
        except Exception as exc:
            warn("Get Latest %s: %s" % (name, exc))
    if count:
        try:
            doc.recompute()
        except Exception as exc:
            warn("Get Latest: %s" % exc)
        commands.tell(trn("Got the latest of {n} design.", "Got the latest of {n} designs.", count))
    return count


def open_newest(doc):
    """The Out-of-Date entry of an older version: open the design itself (its newest)."""
    older = version_of(doc)
    if older:
        open_design(older[0])


def out_of_date_icon(size=18):
    """Fission 180's own Out-of-Date picture: an orange disc with a white turning arrow."""
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(pixmap)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QColor("#f0a030"))
        painter.drawEllipse(QtCore.QRectF(0.5, 0.5, size - 1.0, size - 1.0))
        pen = QtGui.QPen(QtGui.QColor("#ffffff"), max(1.5, size / 9.0))
        pen.setCapStyle(QtCore.Qt.RoundCap)
        painter.setPen(pen)
        r = size * 0.27
        c = size / 2.0
        painter.drawArc(QtCore.QRectF(c - r, c - r, 2 * r, 2 * r), 40 * 16, 270 * 16)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QColor("#ffffff"))
        tip = QtCore.QPointF(c + r * 0.77, c - r * 0.64)
        painter.drawPolygon(
            QtGui.QPolygonF(
                [
                    tip + QtCore.QPointF(size * 0.16, size * 0.02),
                    tip + QtCore.QPointF(-size * 0.04, -size * 0.16),
                    tip + QtCore.QPointF(-size * 0.02, size * 0.14),
                ]
            )
        )
    finally:
        painter.end()
    return QtGui.QIcon(pixmap)


def _reference_name(doc, kind, name):
    """What the menu calls one out-of-date reference (a name's & stays)."""
    if kind == "derive":
        master = doc.getObject(name)
        text = master.Label if master is not None else name
    else:
        other = _document(name)
        text = core.design_name(other.FileName) if other is not None else name
    return str(text).replace("&", "&&")


def out_of_date_menu(menu, doc):
    """Fill the application bar's Out-of-Date menu for `doc` (ribbon_ui calls this)."""
    items = out_of_date(doc)
    for _kind, _name, words in items:
        action = menu.addAction(str(words).replace("&", "&&"))  # (a name's & stays)
        action.setEnabled(False)
    menu.addSeparator()
    takeable = [(kind, name) for kind, name, _w in items if kind in ("link", "derive")]
    if len(takeable) > 1:  # each by itself, then all of them (Fusion's Get All Latest)
        for kind, name in takeable:
            one = menu.addAction(tr("Get Latest: {design}", design=_reference_name(doc, kind, name)))
            one.setObjectName("Fission180GetLatestOne")
            one.triggered.connect(
                lambda _=False, ref=(kind, name): _safe(lambda: get_latest(doc, only=ref))()
            )
    if takeable:
        latest = menu.addAction(tr("Get All Latest") if len(takeable) > 1 else tr("Get Latest"))
        latest.setObjectName("Fission180GetLatest")
        latest.triggered.connect(lambda: _safe(lambda: get_latest(doc))())
    if any(kind == "version" for kind, _n, _w in items):
        newest = menu.addAction(tr("Open the Newest Version"))
        newest.triggered.connect(lambda: _safe(lambda: open_newest(doc))())
    return items


# -- settings dialog ----
class SettingsDialog(QtWidgets.QDialog):
    """Project folder, recovery copy interval, the description prompt and git."""

    def __init__(self):
        super().__init__(_main())
        self.setObjectName("Fission180FilesSettings")
        self.setWindowTitle(tr("Project and Recovery Settings"))
        self.setModal(True)
        self.setMinimumWidth(480)
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        row = QtWidgets.QHBoxLayout()
        self.folder = QtWidgets.QLineEdit(project_folder())
        self.folder.setObjectName("Fission180SettingsFolder")
        browse = QtWidgets.QToolButton()
        browse.setText("...")
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        form.addRow(tr("Project folder"), row)
        self.minutes = WholeBox()
        self.minutes.setObjectName("Fission180SettingsMinutes")
        self.minutes.setRange(core.MIN_AUTOSAVE_MINUTES, core.MAX_AUTOSAVE_MINUTES)
        self.minutes.setValue(autosave_minutes())
        self.minutes.setSuffix(tjoin(" ", ["", tr("minutes", about="after a number: every 5 minutes")]))
        form.addRow(tr("Recovery copy every"), self.minutes)
        self.ask = QtWidgets.QCheckBox(tr("Ask for a version description on every save (Fusion)"))
        self.ask.setObjectName("Fission180SettingsAsk")
        self.ask.setChecked(ask_description())
        form.addRow("", self.ask)
        self.git = QtWidgets.QCheckBox(
            tr("Keep versions with git in the project folder (git found)")
            if core.git_available()
            else tr("Keep versions with git in the project folder (git is not installed: copies are used)")
        )
        self.git.setObjectName("Fission180SettingsGit")
        self.git.setChecked(use_git())
        self.git.setEnabled(core.git_available())
        form.addRow("", self.git)
        layout_items.add_layout(layout, form)
        note = QtWidgets.QLabel(
            tr("Outside the project folder, versions are kept as copies in a <Design>.versions "
            "folder beside the design. Recovery copies go to {folder}.", folder=recovery_folder())
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #c3cad4;")
        layout.addWidget(note)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self):
        path = QtWidgets.QFileDialog.getExistingDirectory(
            self, tr("Project folder"), self.folder.text()
        )
        if path:
            self.folder.setText(path)

    def accept(self):
        try:
            folder = self.folder.text().strip()
            if folder:
                set_project_folder(folder)
            prefs().SetInt("AutosaveMinutes", int(self.minutes.value()))
            prefs().SetBool("AskDescription", self.ask.isChecked())
            prefs().SetBool("UseGit", self.git.isChecked())
            recovery = _state["recovery"]
            if recovery is not None:
                recovery.restart()
            if _alive(_state.get("panel")):
                _state["panel"].set_folder(folder)
            log("files settings saved")
        except Exception as exc:
            warn("files settings: %s" % exc)
        super().accept()


# -- on / off ----
class _NoSecondCopy(QtCore.QObject):
    """FreeCAD's own autosave does nothing while Fission 180 is on. It is set going at every start
    (FREECAD_SETTINGS): it wrote every changed design once more each 15 minutes, and the window stood still for it."""

    kept = 0  # copies that were not written (tests)

    def eventFilter(self, _saver, event):
        try:
            if event.type() == QtCore.QEvent.Timer and _state["on"]:
                self.kept += 1
                return True
        except Exception:
            pass
        return False


def _hold_freecads_autosave():
    if _state.get("no_second") is not None:
        return
    for child in QtWidgets.QApplication.instance().children():
        if child.metaObject().className() == "Gui::AutoSaver":
            _state["no_second"] = held = _NoSecondCopy(child)
            child.installEventFilter(held)
            return


LEFT_FOLDERS_MS = 60000  # (nobody waits for it: not while the program starts)


def _clear_left_folders():
    """The temporary folders of a crashed program's designs (left_folders), beside the window."""
    from . import left_folders

    cache, program, folder = App.getUserCachePath(), App.ConfigGet("ExeName"), recovery_folder()
    own = [doc.TransientDir for doc in App.listDocuments().values()]
    # (as the clock stood at the start: set forward since, this program's own things would look old)
    now = _state["began"][0] + time.monotonic() - _state["began"][1]

    def run():
        try:
            removed, size, kept = left_folders.clear(
                cache, program, own, lambda design: core.recovery_paths(folder, core.recovery_key("", design))[0], now
            )
            if removed or kept:
                log(
                    "temporary folders of designs left by a program that crashed: %d removed (%.0f MB), %d kept: the copy "
                    "in them may be the only one" % (removed, size / 1e6, kept)
                )
        except Exception as exc:
            warn("temporary folders of crashed programs: %s" % exc)

    threading.Thread(target=run, name="Fission180LeftFolders", daemon=True).start()


def enable():
    if _state["on"]:
        return
    _state["on"] = True
    try:
        theme.keep_and_set(FREECAD_SETTINGS, BACKUP)
        _hold_freecads_autosave()
    except Exception as exc:
        warn("files: %s" % exc)
    if _state["watch"] is None:
        _state["watch"] = _Watch()
    App.addDocumentObserver(_state["watch"])
    from . import doc_opened

    doc_opened.on_opened(_check_health)  # (adds it once)
    if _state["recovery"] is None:
        _state["recovery"] = Recovery()
    _state["recovery"].start()
    if not _state["checked"]:
        _state["checked"] = True
        QtCore.QTimer.singleShot(1500, _safe(startup_check))
        _state["began"] = (time.time(), time.monotonic())
        QtCore.QTimer.singleShot(LEFT_FOLDERS_MS, _safe(_clear_left_folders))
    if not _state.get("quit_hooked"):
        try:
            QtWidgets.QApplication.instance().aboutToQuit.connect(_quit)
            _state["quit_hooked"] = True
        except Exception:
            pass
    _install_close_watch()


def disable():
    if not _state["on"]:
        return
    _state["on"] = False
    for step in (
        lambda: _state["recovery"].stop(),
        lambda: App.removeDocumentObserver(_state["watch"]),
        _remove_close_watch,
        hide_panel,
        lambda: theme.give_back(FREECAD_SETTINGS, BACKUP),
    ):
        try:
            step()
        except Exception as exc:
            warn("files off: %s" % exc)


def give_back_left_over():
    """Fission 180 is off: FreeCAD's own autosave setting back (a session that ended with
    Fission 180 on left it off)."""
    try:
        theme.give_back(FREECAD_SETTINGS, BACKUP)
    except Exception as exc:
        warn("files: %s" % exc)


def _quit():
    """A clean quit: the running session's recovery copies are not unsaved work."""
    try:
        if _state["recovery"] is not None:
            _state["recovery"].clear_session()
    except Exception:
        pass


def _safe(fn):
    def run():
        try:
            fn()
        except Exception as exc:
            warn("%s: %s" % (getattr(fn, "__name__", "files"), exc))

    return run


def recovery():
    return _state["recovery"]


# -- commands ----
class _Command:
    title = ""
    tip = ""
    icon = None

    def GetResources(self):
        res = {"MenuText": self.title, "ToolTip": self.tip}
        if self.icon:
            from . import ui_icon_path

            res["Pixmap"] = ui_icon_path(self.icon)
        return res

    def IsActive(self):
        return True

    def Activated(self):
        try:
            self.run()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            commands.tell(tr("{command} did not work: {error}", command=self.title, error=str(exc)))

    def run(self):
        raise NotImplementedError


class CloseAllCommand(_Command):
    title = tr("Close All")
    tip = tr("Close every open design; changes are kept as versions, or you are asked")
    icon = "document"

    def IsActive(self):
        return bool(App.listDocuments())

    def run(self):
        close_all()


class SaveCommand(_Command):
    title = tr("Save")
    tip = tr("Save the design as the next version (Ctrl+S)")
    icon = "qa_save"

    def run(self):
        doc = _active_doc()
        if doc is None:
            commands.tell(tr("Nothing to save: no design is open."))
            return
        back = _back_to_sketch()
        if not commands.finish_open_dialog():
            return
        save_design(doc, after=back)
        dialog = _dialogs.get("save:" + doc.Name)
        if back is not None and dialog is not None:
            dialog.rejected.connect(lambda: QtCore.QTimer.singleShot(0, back))


def _back_to_sketch():
    """What opens the sketch being edited again once the save is done or cancelled, looked at as
    before; None outside a sketch. The design is saved with its sketch closed (the file would
    keep the part hidden as it is while a sketch is open), but Ctrl+S is no Finish Sketch: the
    next line was drawn into nothing (2026-12-21)."""
    from . import sketch_mode

    sketch = sketch_mode.editing_sketch()
    if sketch is None:
        return None
    doc_name, name = sketch.Document.Name, sketch.Name
    camera = None
    try:
        camera = Gui.ActiveDocument.ActiveView.getCamera()
    except Exception:
        pass

    def back():
        try:
            doc = _document(doc_name)
            again = doc.getObject(name) if doc is not None else None
            if again is None or App.ActiveDocument is not doc or Gui.Control.activeDialog():
                return
            if sketch_mode.editing_sketch() is not None:
                return
            from . import sketch_ui

            sketch_ui.edit_sketch(again)
            if camera is not None:
                Gui.ActiveDocument.ActiveView.setCamera(camera)
        except Exception as exc:
            warn("back to the sketch after saving: %s" % exc)

    return back


class SaveAsCommand(_Command):
    title = tr("Save As")
    tip = tr("Save the design as a new design in another place (v1 there)")
    icon = "qa_save"

    def run(self):
        doc = _active_doc()
        if doc is None:
            commands.tell(tr("Nothing to save: no design is open."))
            return
        if not commands.finish_open_dialog():
            return
        save_design_as(doc)


class RecoverySaveNowCommand(_Command):
    title = tr("Write Recovery Copies Now")
    tip = tr("Write a recovery copy of every open design now (Ctrl+Shift+S); no version is made")

    def run(self):
        recovery = _state["recovery"]
        if recovery is None:
            commands.tell(tr("Recovery copies are only written while Fission 180 is on."))
            return
        count = recovery.save_all(forced=True)
        if count < 0:
            commands.tell(tr("Finish the open command first, then the recovery copies are written."))
        else:
            commands.tell(trn("Recovery copy written ({n}).", "Recovery copies written ({n}).", count))


class VersionHistoryCommand(_Command):
    title = tr("Version History")
    tip = tr("The saved versions of this design: open one read-only, promote, compare")
    icon = "tl_settings"

    def run(self):
        doc = _active_doc()
        if doc is None:
            commands.tell(tr("Open a design first."))
            return
        older = version_of(doc)
        show_history(older[0] if older else doc.FileName)


class RecoverDocumentsCommand(_Command):
    title = tr("Recover Documents")
    tip = tr("Open the recovery copies kept from a session that did not close properly")

    def run(self):
        recover_documents()


class FindDesignCommand(_Command):
    title = tr("Find Design")
    tip = tr("Designs this one uses that are not where they were: say where they are now")

    def run(self):
        from . import find_design_ui

        doc = _active_doc()
        if doc is None:
            commands.tell(tr("Open a design first."))
            return
        find_design_ui.offer(doc, always=True)


class DataPanelCommand(_Command):
    title = tr("Data Panel")
    tip = tr("Show or hide the project folder's designs (Ctrl+Alt+P)")
    icon = "folder"

    def run(self):
        toggle_panel()


class InsertDesignCommand(_Command):
    title = tr("Insert Design")
    tip = tr("Insert another design's bodies, linked to its file by a relative path")
    icon = "insert_component"

    def run(self):
        if not commands.finish_open_dialog():
            return
        insert_design()


class FilesSettingsCommand(_Command):
    title = tr("Project and Recovery Settings")
    tip = tr("The project folder, how often recovery copies are written, the description prompt")
    icon = "tl_settings"

    def run(self):
        _show(SettingsDialog(), "settings")


COMMANDS = {
    "Fission180_Save": SaveCommand,
    "Fission180_SaveAs": SaveAsCommand,
    "Fission180_CloseAll": CloseAllCommand,
    "Fission180_RecoverySaveNow": RecoverySaveNowCommand,
    "Fission180_VersionHistory": VersionHistoryCommand,
    "Fission180_RecoverDocuments": RecoverDocumentsCommand,
    "Fission180_FindDesign": FindDesignCommand,
    "Fission180_DataPanel": DataPanelCommand,
    "Fission180_InsertDesign": InsertDesignCommand,
    "Fission180_FilesSettings": FilesSettingsCommand,
}
