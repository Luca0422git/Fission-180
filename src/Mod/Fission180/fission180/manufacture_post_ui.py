# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Post Process and Setup Sheet (MANUFACTURE > ACTIONS).

Post Process: the post (FreeCAD's post processors under the names of their machine
dialects: Grbl, LinuxCNC, Mach3 / Mach4, Fanuc, Marlin...), the output folder, the program's
name or number and comment, the units (millimeters or inches) and "Open NC file in editor".
Post writes the G-code file, after generating the toolpaths that are missing or out of date,
and reads it back with Fission 180's own checker (units stated, spindle on before cutting,
no sideways rapid below the top of the stock, nothing below the lowest height, inside the
toolpaths' box): what it finds is shown in the dialog, in red when something is wrong. The
safety note is always there: a program must be checked before it runs on a machine.

Setup Sheet: an HTML page with the tools, the operations, their times and the stock, written
into the output folder and opened.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui

from . import busy, commands, log, os_files, warn
from . import manufacture_core as core
from . import manufacture_post
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items, transactions
from .simulation_dialogs import FocusBack
from .i18n import tfmt, tjoin, tr, trn

OPEN = {"dialog": None}
LAST = {"posted": None, "sheet": None, "opened": []}  # what was written last (tests read it)
OPEN_FILES = True  # False: "open after" only records the file (tests)
# QUEST HOOK, PHONE HOOK (fission180/quest_shell.py sets it False there; True on a PC): Android has no editor to open
# the written file in; the box for it is unticked and hidden, the dialog says where the file is.
EDITOR = True
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Manufacture"  # no-tr


def _cam():
    from . import manufacture

    return manufacture


def _ui():
    from . import manufacture_ui

    return manufacture_ui


def _alive(widget):
    try:
        widget.objectName()
        return True
    except Exception:
        return False


def _open_file(path):
    LAST["opened"].append(path)
    if not OPEN_FILES or os.environ.get("FISSION180_NO_INTERNET"):
        return
    try:
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
    except Exception as exc:
        warn("could not open %s: %s" % (path, exc))


class Checked:
    """Post Process and NC Program compare the toolpaths with the part before they write (the
    AI's answers and Simulate did, the window's program was written without a word). What is
    wrong is shown and nothing is written; the button then reads Post Anyway, for the one
    who means it. The same toolpaths are asked about once."""

    warned = None  # the sentences Post Anyway was offered for
    told = ()  # what is only worth knowing

    def _safe(self, groups):
        from . import manufacture_check

        wrong, self.told = manufacture_check.before_posting(groups)
        if not wrong:
            self.warned = None
            self.go.setText(tr("Post", about="write the program for the machine"))
            return True
        if self.warned == wrong:
            return True  # (Post Anyway)
        self.warned = wrong
        self.go.setText(tr("Post Anyway"))
        self._say(
            tjoin(
                " ",
                list(wrong)
                + [
                    tr(
                        "Nothing was written. Change the operation, or press Post Anyway if this "
                        "is what you want."
                    )
                ],
            ),
            error=True,
        )
        return False

    def _found(self, check):
        """What is said of the written program: (text, is it wrong)."""
        problems = (self.warned or []) + list(check["problems"])
        if self.warned:
            self.warned = None
            self.go.setText(tr("Post", about="write the program for the machine"))
        if problems:
            return tr("Checked: {problems}", problems=tjoin(" ", problems)), True
        notes = list(check["notes"]) + list(self.told)
        return tjoin("\n", [tr("Checked: nothing found.")] + notes), False


STEP = "NC Program"  # the NC Program dialog's undo step


def _tell(dialog, label, text, error):
    """The result under the fields, the dialog as much higher as it needs (Qt kept its height
    and squeezed the fields to half of theirs)."""
    label.setStyleSheet("color: #ff8a80;" if error else "color: #7bd88f;")
    label.setText(text)
    label.setMinimumHeight(label.heightForWidth(label.width()) if text else 0)
    dialog.layout().activate()
    need = max(dialog.minimumSizeHint().height(), dialog.heightForWidth(dialog.width()))
    if need > dialog.height():
        dialog.resize(dialog.width(), need)


def _choice(name, choices, value, tip):
    box = QtWidgets.QComboBox()
    box.setObjectName(name)
    for key, title in choices:
        box.addItem(title, key)
    box.setCurrentIndex(max(0, box.findData(value)))
    box.setToolTip(tip)
    return box


def _split_box(name, value):
    return _choice(
        name,
        manufacture_post.SPLITS,
        value,
        tr(
            "One file for each tool: put the tool in, set Z zero, run its file, then the next one.\n"
            "For machines that cannot measure a tool's length (most hobby routers)."
        ),
    )


def _retract_box(name, value):
    return _choice(
        name,
        manufacture_post.SAFE_RETRACTS,
        value,
        tr(
            "How far the tool goes up at the start, before a tool change and at the end.\n"
            "G28 and G53 need a machine that has been homed."
        ),
    )


def _fit_retract(box, post):
    """Safe Retracts for a post that cannot use G28 or G53: the Clearance Height, greyed."""
    able = manufacture_post.retract_refusal(post, "G53") is None
    if not able:
        box.setCurrentIndex(0)
    box.setEnabled(able)


def _wrote(posted):
    """What was written, in a sentence."""
    check = posted["check"]
    post = core.post_title(posted["post"])
    files = posted.get("files") or [posted["file"]]
    if len(files) == 1:
        return trn(
            "Wrote {file} ({n} line, {post}).",
            "Wrote {file} ({n} lines, {post}).",
            check["lines"],
            file=files[0],
            post=post,
        )
    names = ", ".join(os.path.basename(f) for f in files)
    return trn(
        "Wrote {n} file to {folder}: {names} ({lines} lines, {post}).",
        "Wrote {n} files to {folder}: {names} ({lines} lines, {post}).",
        len(files), folder=os.path.dirname(files[0]), names=names, lines=check["lines"], post=post,
    )


class PostDialog(Checked, FocusBack, QtWidgets.QDialog):
    def __init__(self, doc, setup, ops=None, sheet=False):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180CamPost")
        self.setWindowTitle(tr("Setup Sheet") if sheet else tr("Post Process"))
        self.setWindowModality(QtCore.Qt.ApplicationModal)
        self.doc = doc
        self.setup = setup
        self.ops = ops
        self.sheet = sheet
        cam = _cam()
        prefs = App.ParamGet(PREFS)
        opts = cam.setup_options(setup)["post"]
        layout = QtWidgets.QVBoxLayout(self)
        chosen = cam.postable(setup, ops)
        what = QtWidgets.QLabel(
            tfmt(
                "{setup}: {operations}",
                setup=setup.Label,
                operations=", ".join(o.Label for o in chosen) or tr("no operations"),
            )
        )
        what.setObjectName("Fission180CamPost_what")
        what.setWordWrap(True)
        layout.addWidget(what)
        form = QtWidgets.QFormLayout()
        layout_items.add_layout(layout, form)
        self.post = QtWidgets.QComboBox()
        self.post.setObjectName("Fission180CamPost_post")
        for key, (title, _ext, text) in core.POSTS.items():
            self.post.addItem(title, key)
            self.post.setItemData(self.post.count() - 1, text, QtCore.Qt.ToolTipRole)
        index = self.post.findData(prefs.GetString("Post", core.DEFAULT_POST))
        self.post.setCurrentIndex(index if index >= 0 else 0)
        self.post.currentIndexChanged.connect(self._name_shown)
        self.folder = QtWidgets.QLineEdit(
            prefs.GetString("Folder", "") or _ui().default_folder(doc)
        )
        self.folder.setObjectName("Fission180CamPost_folder")
        browse = QtWidgets.QPushButton("...")
        browse.setObjectName("Fission180CamPost_browse")
        browse.setToolTip(tr("Choose the folder"))
        browse.setFixedWidth(46)  # (the theme's room beside the text left one of the dots)
        browse.clicked.connect(self._browse)
        line = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(line)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        self.program = QtWidgets.QLineEdit(opts["program"])
        self.program.setObjectName("Fission180CamPost_program")
        self.program.textChanged.connect(self._name_shown)
        self.comment = QtWidgets.QLineEdit(opts["comment"])
        self.comment.setObjectName("Fission180CamPost_comment")
        self.units = QtWidgets.QComboBox()
        self.units.setObjectName("Fission180CamPost_units")
        for key, title in core.POST_UNITS:
            self.units.addItem(title, key)
        index = self.units.findData(prefs.GetString("Units", "mm"))
        self.units.setCurrentIndex(index if index >= 0 else 0)
        self.split = _split_box("Fission180CamPost_split", prefs.GetString("Split", "none"))
        self.retract = _retract_box(
            "Fission180CamPost_retract", prefs.GetString("Retract", "clearance")
        )
        self.open_after = QtWidgets.QCheckBox(
            tr("Open the file when done") if sheet else tr("Open NC file in editor")
        )
        self.open_after.setObjectName("Fission180CamPost_open")
        self.open_after.setChecked(EDITOR and prefs.GetBool("OpenAfter", True))
        if not sheet:
            form.addRow(tr("Post"), self.post)
        form.addRow(tr("Output Folder"), line)
        if not sheet:
            form.addRow(tr("Program Name/Number"), self.program)
            form.addRow(tr("Program Comment"), self.comment)
            form.addRow(tr("Unit"), self.units)
            form.addRow(tr("Split File"), self.split)
            form.addRow(tr("Safe Retracts"), self.retract)
        self.file_label = QtWidgets.QLabel("")
        self.file_label.setObjectName("Fission180CamPost_file")
        form.addRow(tr("File"), self.file_label)
        form.addRow(self.open_after)
        form.setRowVisible(self.open_after, EDITOR)
        self.result = QtWidgets.QLabel("")
        self.result.setObjectName("Fission180CamPost_result")
        self.result.setWordWrap(True)
        self.result.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        layout.addWidget(self.result)
        note = QtWidgets.QLabel(core.SAFETY_NOTE)
        note.setObjectName("Fission180CamPost_safety")
        note.setWordWrap(True)
        note.setStyleSheet("color: #f2c440;")
        layout.addWidget(note)
        buttons = QtWidgets.QHBoxLayout()
        layout_items.add_layout(layout, buttons)
        buttons.addStretch(1)
        self.go = QtWidgets.QPushButton(
            tr("Create") if sheet else tr("Post", about="write the program for the machine")
        )
        self.go.setObjectName("Fission180CamPost_go")
        self.go.setDefault(True)
        self.go.clicked.connect(self.run)
        buttons.addWidget(self.go)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180CamPost_close")
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        self.setMinimumWidth(520)
        self._name_shown()

    def _browse(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(
            self, tr("Output Folder"), self.folder.text()
        )
        if folder:
            self.folder.setText(folder)

    def file_name(self):
        if self.sheet:
            safe = "".join(
                c if c.isalnum() or c in " _-." else "_" for c in self.setup.Label
            ).strip()
            return "%s setup sheet.html" % (safe or "Setup")  # no-tr (a file name)
        return core.post_file_name(self.program.text(), self.post.currentData())

    def _name_shown(self, *_a):
        self.file_label.setText(self.file_name())
        _fit_retract(self.retract, self.post.currentData())

    def _say(self, text, error=False):
        _tell(self, self.result, text, error)

    @busy.says(tr("Writing the machine's program"))
    def run(self):
        """Post (or make the sheet); the dialog stays open and says what happened."""
        cam = _cam()
        folder = self.folder.text().strip()
        if not folder or not os.path.isdir(folder):
            self._say(
                tr("The output folder does not exist: choose one with the ... button."), error=True
            )
            return None
        path = os.path.join(folder, self.file_name())
        prefs = App.ParamGet(PREFS)
        prefs.SetString("Folder", folder)
        if EDITOR:
            prefs.SetBool("OpenAfter", self.open_after.isChecked())
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            ui = _ui()
            todo = [
                o for o in cam.postable(self.setup, self.ops) if cam.state(o, self.setup) != "valid"
            ]
            if todo:
                self._say(
                    trn(
                        "Generating {n} toolpath first...",
                        "Generating {n} toolpaths first...",
                        len(todo),
                    )
                )
                ui.generate(todo)
                if not ui.wait_generated():
                    self._say(
                        tr("The toolpaths are still being generated: try again in a moment."),
                        error=True,
                    )
                    return None
            if self.sheet:
                cam.setup_sheet(self.setup, path)
                LAST["sheet"] = path
                self._say(tr("Wrote {file}.", file=path))
                if self.open_after.isChecked():
                    _open_file(path)
                return path
            prefs.SetString("Post", self.post.currentData())
            prefs.SetString("Units", self.units.currentData())
            prefs.SetString("Split", self.split.currentData())
            prefs.SetString("Retract", self.retract.currentData())
            self._keep_program()
            if not self._safe([(self.setup, cam.postable(self.setup, self.ops))]):
                return None
            posted = cam.post_process(
                self.setup,
                self.post.currentData(),
                self.units.currentData(),
                ops=self.ops,
                program=self.program.text().strip() or None,
                comment=self.comment.text(),
                path=path,
                background=True,
                retract=self.retract.currentData(),
                split=self.split.currentData(),
            )
        except core.CamError as exc:
            self._say(str(exc), error=True)
            return None
        except Exception as exc:
            warn("post process: %s" % exc)
            self._say(
                tr("It could not be written: {error}", error=os_files.problem(exc)), error=True
            )
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        LAST["posted"] = posted
        check = posted["check"]
        found, bad = self._found(check)
        self._say(tjoin(" ", [_wrote(posted), found]), error=bad)
        if self.open_after.isChecked():
            _open_file(posted["file"])
        return posted

    def _keep_program(self):
        """The program's name and comment typed here are the setup's from now on."""
        cam = _cam()
        opts = cam.setup_options(self.setup)["post"]
        new = dict(
            opts,
            program=self.program.text().strip() or opts["program"],
            comment=self.comment.text(),
        )
        if new == opts:
            return
        name = tr("Program {name}", name=new["program"])
        transactions.step(self.doc, name, cam.update_setup, self.setup, {"post": new})


def open_post(doc, setup=None, ops=None, sheet=False):
    if not commands.finish_open_dialog():
        return None
    cam = _cam()
    setup = setup or _ui().active_setup(doc)
    if setup is None:
        commands.tell(tr("There is no setup yet: SETUP > New Setup, then add operations."))
        return None
    if not cam.postable(setup, ops):
        commands.tell(
            (
                tr(
                    "{setup} has no operation to list: add one from 2D, 3D or DRILLING first (or "
                    "unsuppress them).",
                    setup=setup.Label,
                )
                if sheet
                else tr(
                    "{setup} has no operation to post: add one from 2D, 3D or DRILLING first (or "
                    "unsuppress them).",
                    setup=setup.Label,
                )
            )
        )
        return None
    close()
    dialog = PostDialog(doc, setup, ops, sheet)
    OPEN["dialog"] = dialog
    dialog.show()
    log("%s: %s" % ("setup sheet" if sheet else "post process", setup.Label))
    return dialog


def setup_sheet(doc, setup=None):
    cam = _cam()
    if setup is not None and cam.is_op(setup):
        setup = cam.setup_of(setup)
    return open_post(doc, setup, None, sheet=True)


class NCProgramDialog(Checked, FocusBack, QtWidgets.QDialog):
    """Fusion's NC Program: Settings (name / number, comment, post, unit, output folder, file
    name) and Operations (the operations of one or more setups, ticked). OK keeps it (a new
    one is made then), Post keeps it and writes its file; the dialog says what was found."""

    def __init__(self, doc, obj=None):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180CamNCProgram")
        self.setWindowTitle(tr("NC Program"))
        self.setWindowModality(QtCore.Qt.ApplicationModal)
        self.doc = doc
        self.obj = obj
        cam = _cam()
        prefs = App.ParamGet(PREFS)
        if obj is not None:
            opts = cam.nc_options(obj)
            chosen = {o.Name for o in cam.nc_operations(obj)}
        else:
            first = cam.setups(doc)
            post_opts = cam.setup_options(first[0])["post"] if first else {}
            post, retract = prefs.GetString("Post", core.DEFAULT_POST), "clearance"
            if manufacture_post.retract_refusal(post, prefs.GetString("Retract", retract)) is None:
                retract = prefs.GetString("Retract", retract)
            opts = core.nc_options(
                {
                    "name": post_opts.get("program") or "1001",
                    "comment": post_opts.get("comment") or "",
                    "post": prefs.GetString("Post", core.DEFAULT_POST),
                    "units": prefs.GetString("Units", "mm"),
                    "folder": prefs.GetString("Folder", "") or _ui().default_folder(doc),
                    "split": prefs.GetString("Split", "none"),
                    "retract": retract,
                }
            )
            chosen = {o.Name for st in cam.setups(doc) for o in cam.postable(st)}
        layout = QtWidgets.QVBoxLayout(self)
        tabs = QtWidgets.QTabWidget()
        tabs.setObjectName("Fission180CamNCProgram_tabs")
        layout.addWidget(tabs, 1)
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        tabs.addTab(page, tr("Settings"))
        self.name = QtWidgets.QLineEdit(opts["name"])
        self.name.setObjectName("Fission180CamNCProgram_name")
        self.name.textChanged.connect(self._name_shown)
        self.comment = QtWidgets.QLineEdit(opts["comment"])
        self.comment.setObjectName("Fission180CamNCProgram_comment")
        self.post = QtWidgets.QComboBox()
        self.post.setObjectName("Fission180CamNCProgram_post")
        for key, (title, _ext, text) in core.POSTS.items():
            self.post.addItem(title, key)
            self.post.setItemData(self.post.count() - 1, text, QtCore.Qt.ToolTipRole)
        self.post.setCurrentIndex(max(0, self.post.findData(opts["post"])))
        self.post.currentIndexChanged.connect(self._name_shown)
        self.units = QtWidgets.QComboBox()
        self.units.setObjectName("Fission180CamNCProgram_units")
        for key, title in core.POST_UNITS:
            self.units.addItem(title, key)
        self.units.setCurrentIndex(max(0, self.units.findData(opts["units"])))
        self.folder = QtWidgets.QLineEdit(opts["folder"])
        self.folder.setObjectName("Fission180CamNCProgram_folder")
        browse = QtWidgets.QPushButton("...")
        browse.setObjectName("Fission180CamNCProgram_browse")
        browse.setToolTip(tr("Choose the folder"))
        browse.setFixedWidth(46)
        browse.clicked.connect(self._browse)
        line = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(line)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        self.file = QtWidgets.QLineEdit(opts["file"])
        self.file.setObjectName("Fission180CamNCProgram_file")
        self.file.textChanged.connect(self._name_shown)
        form.addRow(tr("Name/Number"), self.name)
        form.addRow(tr("Comment"), self.comment)
        form.addRow(tr("Post"), self.post)
        form.addRow(tr("Unit"), self.units)
        self.split = _split_box("Fission180CamNCProgram_split", opts["split"])
        self.retract = _retract_box("Fission180CamNCProgram_retract", opts["retract"])
        form.addRow(tr("Split File"), self.split)
        form.addRow(tr("Safe Retracts"), self.retract)
        form.addRow(tr("Output Folder"), line)
        form.addRow(tr("File Name"), self.file)
        page = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(page)
        tabs.addTab(page, tr("Operations"))
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180CamNCProgram_operations")
        self.tree.setHeaderHidden(True)
        self.items = {}
        for st in cam.setups(doc):
            parent = QtWidgets.QTreeWidgetItem([st.Label])
            parent.setFlags(parent.flags() | QtCore.Qt.ItemIsUserCheckable)
            self.tree.addTopLevelItem(parent)
            for op in cam.operations(st):
                item = QtWidgets.QTreeWidgetItem([op.Label])
                item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
                item.setCheckState(
                    0, QtCore.Qt.Checked if op.Name in chosen else QtCore.Qt.Unchecked
                )
                parent.addChild(item)
                self.items[op.Name] = item
            parent.setFlags(parent.flags() | QtCore.Qt.ItemIsAutoTristate)
            parent.setExpanded(True)
        box.addWidget(self.tree, 1)
        hint = QtWidgets.QLabel(
            tr(
                "Each setup's operations run in its own work offset (WCS Offset). Where two setups "
                "share one, the program stops (M0) between them so the part can be turned."
            )
        )
        hint.setWordWrap(True)
        box.addWidget(hint)
        self.result = QtWidgets.QLabel("")
        self.result.setObjectName("Fission180CamNCProgram_result")
        self.result.setWordWrap(True)
        self.result.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        layout.addWidget(self.result)
        note = QtWidgets.QLabel(core.SAFETY_NOTE)
        note.setWordWrap(True)
        note.setStyleSheet("color: #f2c440;")
        layout.addWidget(note)
        buttons = QtWidgets.QHBoxLayout()
        layout_items.add_layout(layout, buttons)
        self.file_label = QtWidgets.QLabel("")
        self.file_label.setObjectName("Fission180CamNCProgram_file_shown")
        buttons.addWidget(self.file_label)
        buttons.addStretch(1)
        self.go = QtWidgets.QPushButton(tr("Post", about="write the program for the machine"))
        self.go.setObjectName("Fission180CamNCProgram_post_now")
        self.go.clicked.connect(self.post_now)
        buttons.addWidget(self.go)
        ok = QtWidgets.QPushButton(tr("OK"))
        ok.setObjectName("Fission180CamNCProgram_ok")
        ok.setDefault(True)
        ok.clicked.connect(self.ok)
        buttons.addWidget(ok)
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180CamNCProgram_cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.setMinimumWidth(560)
        self._name_shown()

    def options(self):
        return {
            "name": self.name.text().strip(),
            "comment": self.comment.text(),
            "post": self.post.currentData(),
            "units": self.units.currentData(),
            "folder": self.folder.text().strip(),
            "file": self.file.text().strip(),
            "split": self.split.currentData(),
            "retract": self.retract.currentData(),
        }

    def ticked(self):
        """The operations ticked, as objects (browser order)."""
        cam = _cam()
        names = {n for n, item in self.items.items() if item.checkState(0) == QtCore.Qt.Checked}
        return [o for st in cam.setups(self.doc) for o in cam.operations(st) if o.Name in names]

    def tick(self, labels):
        """Tick exactly the operations labelled `labels` (tests; clicks do the same)."""
        cam = _cam()
        for st in cam.setups(self.doc):
            for op in cam.operations(st):
                item = self.items.get(op.Name)
                if item is not None:
                    item.setCheckState(
                        0, QtCore.Qt.Checked if op.Label in labels else QtCore.Qt.Unchecked
                    )

    def _browse(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(
            self, tr("Output Folder"), self.folder.text()
        )
        if folder:
            self.folder.setText(folder)

    def _name_shown(self, *_a):
        _fit_retract(self.retract, self.post.currentData())
        try:
            name = core.nc_file_name(core.nc_options(self.options()))
        except core.CamError:
            name = ""
        self.file_label.setText(name)
        self.file.setPlaceholderText(name)

    def _say(self, text, error=False):
        _tell(self, self.result, text, error)

    def keep(self):
        """Keep the settings (a new NC Program is made now). Returns it, or None (said why)."""
        cam = _cam()
        try:
            opts = core.nc_options(self.options())
            ops = self.ticked()
            if not ops:
                raise core.CamError(tr("Tick at least one operation (Operations tab)."))
            if self.obj is None or not cam.is_nc_program(self.obj):
                self.obj = transactions.step(
                    self.doc, STEP, cam.create_nc_program, self.doc, opts, ops
                )
            else:
                transactions.step(self.doc, STEP, cam.update_nc_program, self.obj, opts, ops)
            prefs = App.ParamGet(PREFS)
            prefs.SetString("Post", opts["post"])
            prefs.SetString("Units", opts["units"])
            prefs.SetString("Split", opts["split"])
            prefs.SetString("Retract", opts["retract"])
            if opts["folder"]:
                prefs.SetString("Folder", opts["folder"])
            _ui().refresh()
            return self.obj
        except core.CamError as exc:
            self._say(str(exc), error=True)
        except Exception as exc:
            warn("NC program: %s" % exc)
            self._say(tr("It could not be kept: {error}", error=exc), error=True)
        return None

    def ok(self):
        if self.keep() is not None:
            self.accept()

    def reject(self):
        """Cancel / Esc / the window's X: nothing more is kept, and an "NC Program" undo step
        still open is taken back (keep() closes its own; this is the safety net)."""
        try:
            active = App.getActiveTransaction()
            if active and active[0] == STEP:
                transactions.close(self.doc, abort=True)
        except Exception as exc:
            warn("NC program: cancelling its undo step: %s" % exc)
        super().reject()

    @busy.says(tr("Writing the machine's program"))
    def post_now(self):
        """Keep it, then post it; the dialog stays open and says what happened."""
        obj = self.keep()
        if obj is None:
            return None
        cam = _cam()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            ui = _ui()
            todo = [o for st, ops in cam.nc_groups(obj) for o in ops if cam.state(o, st) != "valid"]
            if todo:
                self._say(tr("Generating {count} toolpath(s) first...", count=len(todo)))
                ui.generate(todo)
                if not ui.wait_generated():
                    self._say(
                        tr("The toolpaths are still being generated: try again in a moment."),
                        error=True,
                    )
                    return None
            if not self._safe(cam.nc_groups(obj)):
                return None
            posted = cam.post_nc_program(obj, background=True)
        except core.CamError as exc:
            self._say(str(exc), error=True)
            return None
        except Exception as exc:
            warn("NC program: %s" % exc)
            self._say(
                tr("It could not be written: {error}", error=os_files.problem(exc)), error=True
            )
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        LAST["posted"] = posted
        check = posted["check"]
        found, bad = self._found(check)
        self._say(tjoin(" ", [_wrote(posted), found]), error=bad)
        return posted


def new_nc_program(doc=None):
    """ACTIONS > NC Program: a new one (made when OK or Post is pressed)."""
    return open_nc_program(doc or App.ActiveDocument, None)


def open_nc_program(doc, obj=None, post_now=False):
    if not commands.finish_open_dialog():
        return None
    cam = _cam()
    if doc is None:
        return None
    if not any(cam.postable(st) for st in cam.setups(doc)):
        commands.tell(
            tr("There is no operation to post yet: SETUP > New Setup, then add operations.")
        )
        return None
    close()
    found = NCProgramDialog(doc, obj)
    OPEN["dialog"] = found
    found.show()
    log("NC program: %s" % (obj.Label if obj is not None else "new"))
    if post_now:
        found.post_now()
    return found


def dialog():
    found = OPEN["dialog"]
    return found if found is not None and _alive(found) and found.isVisible() else None


def close():
    found = OPEN["dialog"]
    OPEN["dialog"] = None
    if found is not None and _alive(found) and found.isVisible():
        try:
            found.reject()
        except Exception:
            pass


COMMANDS = {}
