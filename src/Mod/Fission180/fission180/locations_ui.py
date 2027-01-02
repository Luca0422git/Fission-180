# SPDX-License-Identifier: LGPL-2.1-or-later
"""Places in Fission 180's windows (brief home-cloud-ai.md section 3, milestone M2; parity:
docs/fission180/parity/cloud.md). The rules are locations_core.py.

  * Connect a cloud or NAS (Home's "+ Connect a cloud or NAS", File > Connect a Cloud or
    NAS): Dropbox, OneDrive, Google Drive, a NAS / network folder or any folder. Fission 180
    shows the folder it found (or Browse...), a Fission 180 folder inside it, a name.
  * Before a save: was the file changed on another computer since it was opened here?
    Then Keep both (mine saved beside theirs, the default) / Replace theirs / Open theirs.
  * While a design in a place is open, a note in <place>/.fission180/locks/ says so; opening
    it on another computer within 12 hours asks Open anyway / Open read-only.
  * Designs inside a folder a cloud app syncs keep their versions as copies, never git.
  * A folder on a network drive (a NAS) is never looked at on the window's thread: an
    unreachable one held the window for minutes at every start, save and close (Luca's
    laptop offline, 2026-11-22). folder_status() answers from a look made on a worker thread.
"""

import getpass
import os
import shutil
import socket
import threading
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, dialog_enter, locations_core as core, log, versions, warn
from .compat import QtCore, QtWidgets
from . import layout_items
from .i18n import tjoin, tr

BROWSE_PICKER = None  # tests: a function returning the folder Browse... picks
DETECT = None  # tests: a function returning the wizard's offers (locations_core.detect)
COMPUTER = None  # tests: this computer's name
REMOTE = None  # tests: a function path -> True when it is on a network drive
REACH_FRESH = 30.0  # s an answer about a network folder is used before it is asked again

_state = {"watch": None, "on": False, "timer": None, "sync": (0.0, [])}
_fingerprints = {}  # document name -> the file as it was opened or last saved here
_read_only = set()  # documents opened read-only (open on another computer)
_notes = {}  # document name -> the note file this computer wrote


# -- the list ------------------------------------------------------------------------------
def places_file():
    return os.path.join(App.getUserAppDataDir(), "Fission180", "locations.json")


def kept():
    """The places connected (not This computer)."""
    try:
        with open(places_file(), "r", encoding="utf-8") as handle:
            return core.load(handle.read())
    except OSError:
        return []


def save(places):
    os.makedirs(os.path.dirname(places_file()), exist_ok=True)
    versions.atomic_write_text(places_file(), core.dump(places))


def project_folder():
    from . import versions_ui

    return versions_ui.project_folder()


def all_places():
    return core.all_places(project_folder(), kept())


def roots():
    return core.roots(project_folder(), kept())


def names():
    return {p["id"]: p["name"] for p in all_places()}


def computer():
    if COMPUTER:
        return COMPUTER
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "this computer"  # no-tr (compared, written to files)


def user():
    try:
        return getpass.getuser()
    except Exception:
        return ""


# -- network folders: never looked at on the window's thread ----------------------------------
_reach = {
    "lock": threading.Lock(),
    "answers": {},  # path -> (True/False, when)
    "busy": set(),  # paths a worker is looking at now (one look at a time per folder)
    "changed": False,  # an answer the windows have not shown yet
    "timer": None,
    "mounts": (0.0, []),
}


def _mounts():
    """The mounts of this computer (Linux), read again at most every 10 s. Reading
    /proc/self/mountinfo never touches a network drive."""
    when, found = _reach["mounts"]
    if time.time() - when > 10:
        found = []
        try:
            with open("/proc/self/mountinfo", "r", encoding="utf-8", errors="replace") as handle:
                found = core.parse_mountinfo(handle.read())
        except OSError:
            pass
        _reach["mounts"] = (time.time(), found)
    return found


def _windows_remote(path):
    try:
        import ctypes

        drive = os.path.splitdrive(os.path.abspath(path))[0]
        if not drive:
            return False
        return ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") == 4  # DRIVE_REMOTE
    except Exception:
        return False


def is_remote(path, kind=None):
    """`path` is on a network drive (a NAS place, a mounted share, \\\\server\\share), decided
    without looking at the folder itself."""
    if not path:
        return False
    if REMOTE is not None:
        return bool(REMOTE(path))
    if kind == "nas" or core.unc_path(path):
        return True
    if os.name == "nt":
        return _windows_remote(path)
    return core.remote_mount(os.path.abspath(path), _mounts()) is not None


def _look(path):
    try:
        ok = os.path.isdir(path)
    except Exception:
        ok = False
    with _reach["lock"]:
        old = _reach["answers"].get(path)
        _reach["answers"][path] = (ok, time.time())
        _reach["busy"].discard(path)
        if old is None or old[0] != ok:
            _reach["changed"] = True


def _look_later(path):
    """A worker thread looks at the folder (unless one is already looking: a hung look
    must not pile up threads); the windows show its answer once it is in."""
    with _reach["lock"]:
        if path in _reach["busy"]:
            return
        _reach["busy"].add(path)
    try:
        threading.Thread(target=_look, args=(path,), name="Fission180Reach", daemon=True).start()
    except Exception as exc:
        with _reach["lock"]:
            _reach["busy"].discard(path)
        warn("places: cannot look at %s: %s" % (path, exc))
        return
    _watch_answers()


def _watch_answers():
    try:
        if _reach["timer"] is None:
            timer = QtCore.QTimer()
            timer.setInterval(250)
            timer.timeout.connect(_answers_in)
            _reach["timer"] = timer
        if not _reach["timer"].isActive():
            _reach["timer"].start()
    except Exception as exc:
        warn("places: %s" % exc)


def _answers_in():
    """(the window's thread) a changed answer lists the places again."""
    try:
        with _reach["lock"]:
            changed, _reach["changed"] = _reach["changed"], False
            idle = not _reach["busy"]
        if idle and _reach["timer"] is not None:
            _reach["timer"].stop()
        if changed:
            _refresh_views()
            from . import versions_ui

            panel_ = versions_ui._state.get("panel")
            if versions_ui._alive(panel_):
                panel_.refresh()
    except Exception as exc:
        warn("places: %s" % exc)


def folder_status(path, kind=None):
    """OK, OFFLINE or CHECKING for a folder, never waiting on a network drive: a folder on
    this computer's own disks is looked at now; one on a network drive gets the answer of the
    last look a worker thread made (CHECKING before the first one), and a new look when that
    answer is older than REACH_FRESH."""
    if not path:
        return core.OFFLINE
    try:
        if not is_remote(path, kind):
            return core.OK if os.path.isdir(path) else core.OFFLINE
    except Exception:
        return core.OFFLINE
    with _reach["lock"]:
        answer = _reach["answers"].get(path)
    if answer is None or time.time() - answer[1] > REACH_FRESH:
        _look_later(path)
    if answer is None:
        return core.CHECKING
    return core.OK if answer[0] else core.OFFLINE


def isdir_now(path, kind=None):
    """os.path.isdir that never waits on a network drive (False while it is not known)."""
    return folder_status(path, kind) == core.OK


def status(place):
    """A place's OK / OFFLINE / CHECKING (locations_core.status without the wait)."""
    return folder_status(place.get("root"), place.get("kind"))


# -- what this computer has -------------------------------------------------------------------
def _registry(root, path, name):
    try:
        import winreg

        with winreg.OpenKey(root, path) as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except Exception:
        return ""


def _registry_onedrive():
    """OneDrive's own list of accounts (HKCU\\Software\\Microsoft\\OneDrive\\Accounts)."""
    found = []
    try:
        import winreg

        path = r"Software\Microsoft\OneDrive\Accounts"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            i = 0
            while True:
                try:
                    account = winreg.EnumKey(key, i)
                except OSError:
                    break
                i += 1
                folder = _registry(winreg.HKEY_CURRENT_USER, path + "\\" + account, "UserFolder")
                label = "OneDrive" if account == "Personal" else tr("OneDrive (work)")
                if folder:
                    found.append((label, folder))
    except Exception:
        pass
    return found


def _drive_roots():
    if os.name != "nt":
        return []
    return [
        "%s:\\" % letter for letter in "DEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir(letter + ":\\")
    ]


def detect_offers(scan_drives=True):
    """The cloud folders this computer has (the wizard's offers). scan_drives=False: no
    look at every drive letter (a disconnected network drive can hold Windows for seconds),
    for the check at every save."""
    if DETECT is not None:
        return DETECT()
    windows = os.name == "nt"
    home = os.path.expanduser("~")
    texts = []
    for path in core.dropbox_info_files(os.environ, home, windows):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                texts.append(handle.read())
        except OSError:
            pass
    gdrive_roots = []
    if windows:
        import winreg

        gdrive_roots += core.gdrive_mount_points(
            _registry(
                winreg.HKEY_CURRENT_USER, r"Software\Google\DriveFS", "PerAccountPreferences"
            ),
            _registry(winreg.HKEY_LOCAL_MACHINE, r"Software\Google\DriveFS", "DefaultMountPoint")
            or _registry(winreg.HKEY_CURRENT_USER, r"Software\Google\DriveFS", "DefaultMountPoint"),
        )
        if scan_drives:
            gdrive_roots += _drive_roots()
    gdrive_roots.append(home)  # (a mirrored My Drive in the home folder)
    return core.detect(
        dropbox=core.dropbox_folders(texts),
        onedrive=core.onedrive_folders(
            os.environ, _registry_onedrive() if windows else (), home, windows=windows
        ),
        gdrive=core.gdrive_folders(gdrive_roots),
    )


def _offers():
    """detect_offers without the drive scan, kept a minute (asked at every save and every
    Data Panel listing)."""
    when, found = _state["sync"]
    if time.time() - when > 60:
        try:
            found = detect_offers(scan_drives=False)
        except Exception as exc:
            warn("places: finding the cloud folders: %s" % exc)
            found = []
        _state["sync"] = (time.time(), found)
    return found


def sync_roots():
    """The folders cloud apps keep in sync here: found ones and connected cloud places."""
    found = [offer["path"] for offer in _offers()]
    return found + [p["root"] for p in kept() if p["kind"] in core.CLOUD_KINDS]


def git_allowed(path):
    """versions_ui asks before choosing git for a design's versions."""
    try:
        return core.git_allowed(path, all_places(), sync_roots())
    except Exception as exc:
        warn("places: %s" % exc)
        return True


def kind_of_folder(folder):
    """The kind of cloud whose copies may sit in `folder` (for the conflict badge)."""
    place = core.place_of(os.path.join(folder, "x"), all_places())
    if place is not None and place["kind"] in core.CLOUD_KINDS:
        return place["kind"]
    for offer in _offers():
        if versions.inside(offer["path"], folder):
            return offer["kind"]
    return place["kind"] if place is not None else ""


def conflicts(folder, file_names):
    """{copy name: original name} of the sync apps' conflict copies among `file_names`."""
    try:
        return core.conflicts_in(file_names, kind_of_folder(folder), computer())
    except Exception as exc:
        warn("places: %s" % exc)
        return {}


# -- the wizard --------------------------------------------------------------------------------
WIZARD_KINDS = [
    ("dropbox", "Dropbox"),
    ("onedrive", "OneDrive"),
    ("gdrive", "Google Drive"),  # no-tr
    ("nas", tr("NAS or network folder")),
    ("folder", tr("Another folder")),
]


class ConnectDialog(QtWidgets.QDialog):
    """Connect a cloud or NAS: the kind, the folder (found or chosen), a name."""

    def __init__(self, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        self.setObjectName("Fission180ConnectDialog")
        self.setWindowTitle(tr("Connect a cloud or NAS"))
        self.place = None
        self.offers = []
        try:
            self.offers = detect_offers()
        except Exception as exc:
            warn("places: %s" % exc)
        form = QtWidgets.QFormLayout(self)
        self.kind = QtWidgets.QComboBox()
        self.kind.setObjectName("Fission180ConnectKind")
        for kind, label in WIZARD_KINDS:
            self.kind.addItem(label, kind)
        form.addRow(tr("Where"), self.kind)
        self.note = QtWidgets.QLabel("")
        self.note.setObjectName("Fission180ConnectNote")
        self.note.setWordWrap(True)
        form.addRow(self.note)
        row = QtWidgets.QHBoxLayout()
        self.folder = QtWidgets.QLineEdit()
        self.folder.setObjectName("Fission180ConnectFolder")
        row.addWidget(self.folder, 1)
        browse = QtWidgets.QPushButton(tr("Browse..."))
        browse.setObjectName("Fission180ConnectBrowse")
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        form.addRow(tr("Folder"), row)
        self.name = QtWidgets.QLineEdit()
        self.name.setObjectName("Fission180ConnectName")
        form.addRow(tr("Name"), self.name)
        self.git = QtWidgets.QCheckBox(tr("Keep versions with git (only if no cloud app syncs it)"))
        self.git.setObjectName("Fission180ConnectGit")
        form.addRow(self.git)
        self.error = QtWidgets.QLabel("")
        self.error.setObjectName("Fission180ConnectError")
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #ef6f6c;")
        form.addRow(self.error)
        buttons = QtWidgets.QDialogButtonBox()
        self.connect_button = buttons.addButton(tr("Connect", about="to a server"), QtWidgets.QDialogButtonBox.AcceptRole)
        self.connect_button.setObjectName("Fission180ConnectOK")
        buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        # Enter is Connect, now that it is in the dialog (dialog_enter): made the default
        # before, Qt never recorded it and Enter pressed Browse... on every platform
        dialog_enter.enter_button(self.connect_button)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        first = self.offers[0]["kind"] if self.offers else "nas"
        self.kind.setCurrentIndex(max(0, self.kind.findData(first)))
        self._kind_changed()
        self.resize(560, self.sizeHint().height())

    def _offer(self, kind):
        for offer in self.offers:
            if offer["kind"] == kind:
                return offer
        return None

    def _kind_changed(self, *_args):
        try:
            kind = self.kind.currentData()
            label = dict(WIZARD_KINDS)[kind]
            cloud = kind in core.CLOUD_KINDS
            offer = self._offer(kind) if cloud else None
            self.error.setText("")
            if offer is not None:
                self.folder.setText(os.path.join(offer["path"], core.SUBFOLDER))
                self.note.setText(
                    tr("Found {cloud} at {folder}. Fission 180 keeps your designs in a {subfolder} folder there; the "
                       "{cloud} app keeps them in sync with your other computers.", cloud=label, folder=offer["path"],
                       subfolder=core.SUBFOLDER)
                )
            elif cloud:
                self.folder.setText("")
                self.note.setText(
                    tr("{cloud} was not found on this computer. Is its app installed and signed in? "
                    "You can also choose its folder with Browse...", cloud=label)
                )
            else:
                self.folder.setText("")
                self.note.setText(
                    tr("Choose the folder: a mapped drive or a network path such as "
                    "\\\\nas\\share\\Fission180. An offline NAS shows greyed, never an error.")
                    if kind == "nas"
                    else tr("Choose any folder for your designs.")
                )
            self.git.setVisible(not cloud)
            self.git.setChecked(False)
            self.name.setText(core.KINDS[kind][0])
        except Exception as exc:
            warn("places: %s" % exc)

    def _browse(self):
        try:
            path = BROWSE_PICKER() if BROWSE_PICKER is not None else None
            if path is None:
                path = QtWidgets.QFileDialog.getExistingDirectory(
                    self, tr("Folder"), self.folder.text() or os.path.expanduser("~")
                )
            if path:
                self.folder.setText(path)
        except Exception as exc:
            warn("places: %s" % exc)

    def accept(self):
        try:
            folder = self.folder.text().strip()
            kind = self.kind.currentData()
            if not folder:
                self.error.setText(tr("Choose a folder first."))
                return
            places = kept()
            try:
                os.makedirs(folder, exist_ok=True)
            except OSError as exc:
                self.error.setText(tr("The folder {folder} cannot be made: {error}", folder=folder, error=str(exc)))
                return
            try:
                place = core.add(
                    places, kind, folder, self.name.text(), project_folder(), self.git.isChecked()
                )
            except core.PlaceError as exc:
                self.error.setText(str(exc))
                return
            save(places)
            _state["sync"] = (0.0, [])
            self.place = place
            log("places: connected %s (%s) at %s" % (place["name"], kind, place["root"]))
            _refresh_views()
            super().accept()
        except Exception as exc:
            warn("places: connect: %s" % exc)
            self.error.setText(tr("The place could not be connected: {error}", error=str(exc)))


def connect_place():
    """Show the wizard (Home's + Connect a cloud or NAS)."""
    from . import versions_ui

    return versions_ui._show(ConnectDialog(), "connect")


def disconnect(place_id):
    """Fission 180 forgets the place; the folder and its designs stay where they are."""
    places = kept()
    place = core.find(places, place_id)
    if place is None:
        return
    core.remove(places, place_id)
    save(places)
    _state["sync"] = (0.0, [])
    log("places: disconnected %s (the folder %s stays)" % (place["name"], place["root"]))
    _refresh_views()


def _refresh_views():
    try:
        from . import home_ui

        home_ui.places_changed()
    except Exception as exc:
        warn("places: %s" % exc)


# -- changed on another computer ---------------------------------------------------------------
class ChangedDialog(QtWidgets.QDialog):
    """The file was changed on another computer since it was opened here."""

    def __init__(self, path, when):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180ChangedDialog")
        self.setWindowTitle(tr("Changed since you opened it"))
        self.choice = None
        column = QtWidgets.QVBoxLayout(self)
        # (another computer, another Fission 180 window, a sync program or another program:
        # the file says only that it changed)
        text = QtWidgets.QLabel(
            tr("{design} was changed at {time}, after you opened it here (on another computer, in another "
            "Fission 180 window or by another program). Saving now would overwrite that work.\n\nKeep both: your design is saved beside it as a "
            "copy. Replace theirs: your design overwrites it. Open theirs: their design "
            "opens read-only next to yours.", design=versions.design_name(path), time=time.strftime("%H:%M", time.localtime(when)))
        )
        text.setWordWrap(True)
        column.addWidget(text)
        row = QtWidgets.QHBoxLayout()
        for choice, label in (
            (core.KEEP_BOTH, tr("Keep both")),
            (core.REPLACE, tr("Replace theirs")),
            (core.OPEN_THEIRS, tr("Open theirs")),
        ):
            button = QtWidgets.QPushButton(label)
            button.setObjectName("Fission180Changed_" + choice)
            button.clicked.connect(lambda _=False, c=choice: self._choose(c))
            if choice == core.KEEP_BOTH:
                button.setDefault(True)
            row.addWidget(button)
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        layout_items.add_layout(column, row)

    def _choose(self, choice):
        self.choice = choice
        self.accept()


_bases = {}  # design name -> the file its recovered work began from


def recovered(doc, base):
    """`doc` was just opened from a recovery copy whose work began from the file `base` (a
    fingerprint; None: not known, and the file was saved since). Saving it asks when the file on
    the disk is another by now: an older recovery copy went over the newer design in silence."""
    _bases[doc.Name] = base or {"mtime": 0.0, "size": -1, "sha1": ""}


def base_of(doc):
    """The file the work in `doc` began from (for its recovery copy), or None."""
    return _bases.get(doc.Name) or _fingerprints.get(doc.Name)


def remember(doc):
    """The file as it is now is the one this design was opened from / saved to. On a network
    drive its date and size are enough: reading 60 MB again after every opening and save held
    the window for as long as the drive needed."""
    try:
        if doc.FileName:
            sha1 = _no_reading if is_remote(doc.FileName) else versions.file_sha1
            _fingerprints[doc.Name] = core.fingerprint(doc.FileName, sha1=sha1)
    except Exception as exc:
        warn("places: %s" % exc)


def _no_reading(_path):
    return ""


def is_read_only(doc):
    return doc.Name in _read_only


def changed_elsewhere(doc):
    """The design's file is no longer the one that was opened or saved here."""
    return bool(doc.FileName) and core.changed_since(_fingerprints.get(doc.Name), doc.FileName)


def before_save(doc, proceed, after=None):
    """versions_ui.save_design asks first: True to save as usual; False when a question
    was shown instead (its answer saves, or not; after() once it is saved as a copy)."""
    try:
        name = doc.Name
        if name in _read_only:
            commands.tell(
                tr("{design} was opened read-only: it is open on another computer. Use Save As to keep "
                "your changes as a new design.", design=doc.Label)
            )
            return False
        path = doc.FileName
        if not path or not core.changed_since(_fingerprints.get(name), path):
            return True
        log("places: %s was changed on another computer" % path)
        dialog = ChangedDialog(path, os.path.getmtime(path))

        def chosen():
            _resolve(name, path, dialog.choice, proceed, after)

        dialog.accepted.connect(chosen)
        from . import versions_ui

        versions_ui._show(dialog, "changed:" + name)
        return False
    except Exception as exc:
        warn("places: before save: %s" % exc)
        return True


def _resolve(name, path, choice, proceed, after=None):
    try:
        from . import versions_ui

        doc = App.listDocuments().get(name)
        if doc is None:
            return
        if choice == core.KEEP_BOTH:
            target = core.copy_name(path, computer())
            if versions_ui._first_save(name, target, after, save_as=True):
                commands.tell(
                    tr("Saved yours as {file}. Theirs stays as {other}.", file=os.path.basename(target),
                       other=os.path.basename(path))
                )
        elif choice == core.REPLACE:
            _fingerprints[name] = core.fingerprint(path)  # theirs seen: overwrite it
            proceed()
        elif choice == core.OPEN_THEIRS:
            open_read_only(path, "theirs")
    except Exception as exc:
        warn("places: %s" % exc)
        commands.tell(tr("That did not work: {error}", error=str(exc)))


def open_read_only(path, why):
    """A copy of the file opened read-only in its own tab (the original is not touched)."""
    from . import versions_ui

    folder = os.path.join(App.getUserAppDataDir(), "Fission180", "open")
    copy = versions_ui.free_to_open(
        folder, path, "%s (%s)%s" % (versions.design_name(path), why, versions.DESIGN_SUFFIX)
    )
    shutil.copy2(path, copy)
    doc = App.openDocument(copy)
    doc.Label = "%s (%s, read-only)" % (versions.design_name(path), why)
    _read_only.add(doc.Name)
    versions_ui.set_modified(doc, False)
    log("places: opened %s read-only (%s)" % (path, why))
    return doc


# -- open on another computer ------------------------------------------------------------------
class OpenElsewhereDialog(QtWidgets.QDialog):
    def __init__(self, path, note):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180OpenElsewhereDialog")
        here = str(note.get("computer", "")).lower() == computer().lower()
        self.setWindowTitle(
            tr("Open in another Fission 180 window", about="the design is open there")
            if here
            else tr("Open on another computer", about="the design is open there")
        )
        self.choice = None
        column = QtWidgets.QVBoxLayout(self)
        name, since = versions.design_name(path), time.strftime("%H:%M", time.localtime(note["since"]))
        if here:
            where = tr("{design} is open in another Fission 180 window on this computer since {time}.", design=name,
                       time=since)
        elif note.get("user"):
            where = tr("{design} is open on {computer} ({user}) since {time}.", design=name, time=since,
                       computer=note["computer"], user=note["user"])
        else:
            where = tr("{design} is open on {computer} since {time}.", design=name, time=since,
                       computer=note["computer"])
        text = QtWidgets.QLabel(
            tjoin(" ", [
                where,
                tr("If you change it here too, one of the two windows' work is overwritten (Fission 180 asks before "
                   "saving).\n\nOpen read-only to look at it, or Open anyway to work on it here."),
            ])
        )
        text.setWordWrap(True)
        column.addWidget(text)
        row = QtWidgets.QHBoxLayout()
        anyway = QtWidgets.QPushButton(tr("Open anyway"))
        anyway.setObjectName("Fission180OpenAnyway")
        anyway.clicked.connect(lambda: self._choose("anyway"))
        row.addWidget(anyway)
        read_only = QtWidgets.QPushButton(tr("Open read-only"))
        read_only.setObjectName("Fission180OpenReadOnly")
        read_only.setDefault(True)
        read_only.clicked.connect(lambda: self._choose("read_only"))
        row.addWidget(read_only)
        layout_items.add_layout(column, row)

    def _choose(self, choice):
        self.choice = choice
        self.accept()


def _alive(pid):
    from . import crashlog_core

    return crashlog_core.pid_alive(pid)


def _note_for(path):
    place = core.place_of(path, all_places())
    return core.note_file(place["root"], path) if place is not None else None


def write_note(name, path):
    note = _note_for(path)
    if note is None:
        return
    try:
        with open(note, "r", encoding="utf-8") as handle:
            there = core.read_note(handle.read())
    except OSError:
        there = None
    if (
        there is not None
        and str(there.get("computer", "")).lower() == computer().lower()
        and core.same_computer_window(there, os.getpid(), _alive)
    ):
        return  # another Fission 180 window here has it open (Open anyway): its note stays
    try:
        os.makedirs(os.path.dirname(note), exist_ok=True)
        import json

        versions.atomic_write_text(
            note, json.dumps(core.make_note(computer(), user(), pid=os.getpid()))
        )
        _notes[name] = note
    except OSError as exc:
        warn("places: could not write %s: %s" % (note, exc))


def drop_note(name):
    note = _notes.pop(name, None)
    if note is None:
        return
    try:
        with open(note, "r", encoding="utf-8") as handle:
            mine = core.read_note(handle.read())
        if mine is None:
            os.remove(note)
        elif mine.get("computer", "").lower() == computer().lower():
            # (another window of this computer that opened it since keeps its note)
            if not core.same_computer_window(mine, os.getpid(), _alive):
                os.remove(note)
    except OSError:
        pass


def _opened(name):
    """A design was opened: remember its file; a note of another computer asks first."""
    try:
        doc = App.listDocuments().get(name)
        if doc is None or not doc.FileName or name in _read_only:
            return
        path = doc.FileName
        remember(doc)
        if name in _bases:
            _fingerprints[name] = _bases.pop(name)
        note_path = _note_for(path)
        if note_path is None:
            return
        try:
            with open(note_path, "r", encoding="utf-8") as handle:
                note = core.read_note(handle.read())
        except OSError:
            note = None
        if not core.note_blocks(note, computer(), my_pid=os.getpid(), alive=_alive):
            write_note(name, path)
            return
        dialog = OpenElsewhereDialog(path, note)

        def chosen():
            if dialog.choice == "anyway":
                write_note(name, path)
                log("places: %s opened although it is open on %s" % (path, note["computer"]))
            else:
                _read_only.add(name)
                log("places: %s opened read-only (open on %s)" % (path, note["computer"]))

        dialog.accepted.connect(chosen)
        dialog.rejected.connect(lambda: _read_only.add(name))  # (Esc: the safe choice)
        from . import versions_ui

        versions_ui._show(dialog, "elsewhere:" + name)
    except Exception as exc:
        warn("places: %s" % exc)


def _refresh_notes():
    """A session longer than the notes' 12 hours keeps them fresh (every hour)."""
    for name, note in list(_notes.items()):
        doc = App.listDocuments().get(name)
        if doc is not None and doc.FileName:
            write_note(name, doc.FileName)


class _Watch:
    def slotCreatedDocument(self, doc):
        try:
            name = doc.Name
            QtCore.QTimer.singleShot(0, lambda: _opened(name))
        except Exception as exc:
            warn("places: %s" % exc)

    def slotFinishSaveDocument(self, doc, filename):
        try:
            if not versions.same_path(filename, doc.FileName):
                return  # a recovery copy or a stage: it says nothing about the design's file
            name = doc.Name
            QtCore.QTimer.singleShot(0, lambda: _saved(name))
        except Exception as exc:
            warn("places: %s" % exc)

    def slotDeletedDocument(self, doc):
        try:
            name = doc.Name
            _fingerprints.pop(name, None)
            _bases.pop(name, None)
            _read_only.discard(name)
            drop_note(name)
        except Exception as exc:
            warn("places: %s" % exc)


def _saved(name):
    try:
        doc = App.listDocuments().get(name)
        if doc is None or not doc.FileName:
            return
        remember(doc)
        old = _notes.get(name)
        new = _note_for(doc.FileName)
        if old != new:
            drop_note(name)  # (saved somewhere else: Save As, Keep both)
        if new is not None:
            write_note(name, doc.FileName)
    except Exception as exc:
        warn("places: %s" % exc)


def enable():
    if _state["on"]:
        return
    _state["on"] = True
    if _state["watch"] is None:
        _state["watch"] = _Watch()
    App.addDocumentObserver(_state["watch"])
    if _state["timer"] is None:
        _state["timer"] = QtCore.QTimer()
        _state["timer"].setInterval(3600 * 1000)
        _state["timer"].timeout.connect(_refresh_notes)
    _state["timer"].start()


def disable():
    if not _state["on"]:
        return
    _state["on"] = False
    for step in (
        lambda: App.removeDocumentObserver(_state["watch"]),
        lambda: _state["timer"].stop(),
        lambda: [drop_note(n) for n in list(_notes)],
    ):
        try:
            step()
        except Exception as exc:
            warn("places off: %s" % exc)


# -- commands ---------------------------------------------------------------------------------
class ConnectCommand:
    def GetResources(self):
        from . import ui_icon_path

        return {
            "MenuText": tr("Connect a Cloud or NAS"),
            "ToolTip": tr("Keep designs in your Dropbox, OneDrive, Google Drive or NAS folder"),
            "Pixmap": ui_icon_path("folder"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            connect_place()
        except Exception as exc:
            warn("Connect a Cloud or NAS: %s" % exc)


COMMANDS = {"Fission180_ConnectPlace": ConnectCommand}
