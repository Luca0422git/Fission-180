# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown designs in Fission 180's window: File > Open, Insert STEP, a card of the Data Panel and a file or folder
dropped on the window all come here through exchange_ui.

What cannot be converted, and what else there is to say, is shown before anything is built (OK / Cancel). The build then
is one undo step with a small window that says how far it is; Cancel, Esc or an error leaves the design as it was.

Update from Partdown... (right-click the design, or a component that came from Partdown): the changed files are chosen,
a window shows what they would change, with a choice for each thing that the person changed as well, and OK does it."""

import contextlib
import os
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, components, doc_epoch, exchange_core, export_report_ui, layout_items, log, progress_window, warn
from .compat import QtCore, QtWidgets
from .partdown import design, files, intake, telling
from .i18n import tfmt, tjoin, tr

mine = intake.mine
UPDATE = tr("Update from Partdown")
FILE_PICKER = None  # tests: a function returning the file that File... picks
FOLDER_PICKER = None  # tests: a function returning the folder that Folder... picks
BUSY = tr("Fission 180 is still working on something else: open the Partdown design after that.")


class Findings(QtWidgets.QDialog):
    """What is worth knowing about a design before it is built. OK builds it, Cancel leaves everything as it is."""

    def __init__(self, title, words, sections):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180PartdownFindings")
        self.setWindowTitle(title)
        self.setModal(True)
        self.resize(640, 380)
        layout = QtWidgets.QVBoxLayout(self)
        self.words = QtWidgets.QLabel(words)
        self.words.setObjectName("Fission180PartdownSummary")
        self.words.setTextFormat(QtCore.Qt.PlainText)
        self.words.setWordWrap(True)
        layout.addWidget(self.words)
        self.text = QtWidgets.QPlainTextEdit()  # (plain: a file's own line is never read as HTML)
        self.text.setObjectName("Fission180PartdownFindingsText")
        self.text.setReadOnly(True)
        self.text.setPlainText(_as_text(sections))
        layout.addWidget(self.text, 1)
        buttons = QtWidgets.QDialogButtonBox()
        buttons.addButton(QtWidgets.QDialogButtonBox.Ok)
        buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


def _as_text(sections):
    return tjoin(
        "\n\n", [tfmt("{head}:\n\n{lines}", head=head, lines=tjoin("\n", lines)) for head, lines in sections]
    )


def _agreed(title, source, result):
    """The findings shown, when there are any: False when the person says Cancel."""
    sections = telling.before(result, [row for row in source.get("steps", ()) if not intake.is_part_of(source, row["name"])])
    if not sections:
        return True
    dialog = Findings(title, telling.sentence(result), sections)
    try:
        return bool(dialog.exec())
    finally:
        dialog.deleteLater()


def _look(path):
    try:
        return intake.look(path)
    except intake.Refused as exc:
        raise exchange_core.ExchangeError(str(exc))


def _free():
    """Nothing else is open that a new design or component could get into the way of."""
    if progress_window.working():
        commands.tell(BUSY)
        return False
    return commands.finish_open_dialog()  # (it says what has to be finished first)


def _build(doc, name, undo, source, result, **options):
    """intake.build() as one undo step, with the window that says how far it is."""
    from . import transactions

    with _progress(tr("Building {name}", name=name)) as tell, transactions.undo_step(doc, undo):
        return intake.build(doc, source, result, tell=tell, **options)


@contextlib.contextmanager
def _progress(what):
    """The window that says how far it is: tell(text, done, of) answers False once Cancel is pressed.

    The design is drawn when all of it is there: a look at this window drew the 3D view again each time, which was half
    of the time that a large design took (2026-12-24)."""
    views = Gui.getMainWindow().centralWidget()
    drawn = views is not None and views.updatesEnabled()
    window = progress_window.ProgressWindow(what, name="Fission180PartdownProgress", after_ms=300, width=420)
    look_at = [0.0]

    def tell(text, done, of):
        start = time.monotonic()
        if start >= look_at[0]:
            window.tell(tjoin("\n", [what, text]))
            window.set(done / max(of, 1))
            window.pump()
            now = time.monotonic()  # (a look takes at most a tenth of the time, and Cancel waits at most a second)
            look_at[0] = now + min(1.0, max(0.1, 9 * (now - start)))
        return not window.cancelled()

    try:
        if drawn:
            views.setUpdatesEnabled(False)
        with doc_epoch.hold():  # (the panels too look at the design once it is done)
            yield tell
    finally:
        if drawn:
            views.setUpdatesEnabled(True)
        window.close()


def _shown(result, report, inserted=False, new=None):
    """The design on the screen, and what is missing in it said (the log has all of it). new: the document made for it,
    which starts in its Home view, as New Design does."""
    from . import exchange_ui, view_fit

    try:
        Gui.Selection.clearSelection()
        if new is not None:
            view_fit.show_new_design(new)
        else:
            Gui.SendMsgToActiveView("ViewFit")
    except Exception as exc:
        warn("partdown: the view: %s" % exc)
    exchange_ui._refresh_browser()
    said, title = telling.done(report), report["title"]
    commands.tell(tr("Inserted {design}", design=said) if inserted else tr("Opened {design}", design=said))
    _card(
        tr("Inserted {design}", design=title) if inserted else tr("Opened {design}", design=title),
        telling.after(result, report),
    )


def _card(title, sections):
    """What is still to be looked at, in the log and on a card."""
    if not sections:
        return
    for head, lines in sections:
        for line in lines:
            log("Partdown: %s: %s" % (head, line))
    lines = [tfmt("{head}: {line}", head=head, line=line) for head, lines in sections for line in lines]
    if len(lines) > 6:
        lines = lines[:5] + [tr("... and {count} more (Report view)", count=len(lines) - 5)]
    export_report_ui.show(title, tr("Look at these:"), lines, "import")


def _close(doc_name):
    try:
        Gui.getDocument(doc_name).Modified = False
        App.closeDocument(doc_name)
    except Exception as exc:
        warn("partdown: %s could not be closed: %s" % (doc_name, exc))


def open_design(path):
    """The Partdown design at `path` as a new, unsaved design. Returns the document, None when the person cancelled;
    ExchangeError when nothing of it can come in."""
    from . import exchange_ui

    if not _free():
        return None
    source, result = _look(path)
    name = result["title"] or intake.name_of(path)
    if not _agreed(tr("Open Partdown design"), source, result):
        return None
    before = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    doc = App.newDocument(exchange_ui._doc_name(name))
    doc.Label = name
    key = doc.Name
    try:
        report, _made = _build(doc, name, tr("Open Partdown design"), source, result)
    except BaseException as exc:
        _close(key)
        if before in App.listDocuments():
            App.setActiveDocument(before)
        if isinstance(exc, design.Cancelled):
            commands.tell(tr("Cancelled: {name} was not opened.", name=name))
            return None
        raise
    _shown(result, report, new=doc)
    return doc


def insert(path, parent=None):
    """The Partdown design at `path` into the active design, as one component. Returns the names of the components that
    hold it, [] when the person cancelled; ExchangeError when nothing of it can come in."""
    if not _free():
        return []
    source, result = _look(path)
    name = result["title"] or intake.name_of(path)
    if not _agreed(tr("Insert Partdown design"), source, result):
        return []
    doc = App.ActiveDocument
    fresh = doc is None
    if fresh:
        doc = App.newDocument("Design")
    key = doc.Name
    if parent is None:
        parent = components.active_component(doc)
    try:
        report, made = _build(doc, name, tr("Insert Partdown design"), source, result, insert=True, parent=parent)
    except BaseException as exc:
        if fresh:
            _close(key)
        else:
            doc.recompute()
        if isinstance(exc, design.Cancelled):
            commands.tell(tr("Cancelled: {name} was not inserted.", name=name))
            return []
        raise
    _shown(result, report, inserted=True, new=doc if fresh else None)
    return made


# -- Update from Partdown... --------------------------------------------------------------------


class Source(QtWidgets.QDialog):
    """Which files: a file or .zip, or a folder. `path` is what was chosen, "" when nothing."""

    def __init__(self, title):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180PartdownSource")
        self.setWindowTitle(UPDATE)
        self.setModal(True)
        self.path = ""
        layout = QtWidgets.QVBoxLayout(self)
        words = QtWidgets.QLabel(
            tr("Choose the changed Partdown files of {design}: the design's folder, its .zip, or one of its files. Before "
            "anything changes you see what they do to this design.", design=title)
            if title
            else tr("Choose the changed Partdown files of this design: the design's folder, its .zip, or one of its files. "
            "Before anything changes you see what they do to this design.")
        )
        words.setTextFormat(QtCore.Qt.PlainText)
        words.setWordWrap(True)
        words.setMinimumWidth(420)
        layout.addWidget(words)
        row = QtWidgets.QHBoxLayout()
        for text, name, pick in ((tr("File or .zip..."), "File", self._file), (tr("Folder..."), "Folder", self._folder)):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("Fission180PartdownPick" + name)
            button.setAutoDefault(name == "File")
            button.clicked.connect(lambda _checked=False, p=pick: self._chosen(p))
            row.addWidget(button)
        row.addStretch(1)
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180PartdownPickCancel")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        layout_items.add_layout(layout, row)

    def _chosen(self, pick):
        try:
            self.path = pick() or ""
        except Exception as exc:
            warn("partdown: the file window: %s" % exc)
        if self.path:
            self.accept()

    def _start(self):
        from . import exchange_ui

        start = App.ParamGet(exchange_ui.PREFS).GetString("LastOpenFolder", "")
        return start if os.path.isdir(start) else os.path.expanduser("~")

    def _file(self):
        if FILE_PICKER is not None:
            return FILE_PICKER()
        kinds = tr("Partdown (*.part *.asm *.part.txt *.asm.txt *.zip);;All files (*)")
        path, _kind = QtWidgets.QFileDialog.getOpenFileName(self, UPDATE, self._start(), kinds)
        return self._kept(path, os.path.dirname(path))

    def _folder(self):
        if FOLDER_PICKER is not None:
            return FOLDER_PICKER()
        path = QtWidgets.QFileDialog.getExistingDirectory(self, UPDATE, self._start())
        return self._kept(path, path)

    @staticmethod
    def _kept(path, folder):
        from . import exchange_ui

        if path:
            App.ParamGet(exchange_ui.PREFS).SetString("LastOpenFolder", folder)
        return path


class Changes(QtWidgets.QDialog):
    """What an update would do, before it does anything. OK does it, Cancel leaves everything as it is. What the person
    changed as well has a choice of its own, which starts at theirs: choices()."""

    def __init__(self, found):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180PartdownChanges")
        self.setWindowTitle(UPDATE)
        self.setModal(True)
        self.resize(720, 520)
        layout = QtWidgets.QVBoxLayout(self)
        self.words = _words(telling.nothing(found) or telling.update_sentence(found), "Fission180PartdownSummary")
        layout.addWidget(self.words)
        self.boxes = {}
        kinds = {kind: (head, rows) for kind, head, rows in telling.changes(found)}
        asked = kinds.get("conflict", ("", []))[1]
        kept = [c for c in kinds.get("keep", ("", []))[1] if c["says"] is not None]
        if asked:
            layout.addWidget(_words(kinds["conflict"][0] + ":", "Fission180PartdownAsked"))
            layout.addWidget(self._table(asked, "Fission180PartdownAskedTable"), 2)
        if kept:
            layout.addWidget(_words(tr("Changed by you alone. It stays, unless you choose the file's:"), "Fission180PartdownKept"))
            layout.addWidget(self._table(kept, "Fission180PartdownKeptTable"), 1)
        chosen = {id(c) for c in asked + kept}
        sections = [(head, [c["say"] for c in rows if id(c) not in chosen]) for _kind, (head, rows) in kinds.items()]
        sections += [(tr("Good to know"), found["notes"])] + telling.before(found["result"])
        sections = [(head, lines) for head, lines in sections if lines]
        if sections:
            self.text = QtWidgets.QPlainTextEdit()  # (plain: a file's own line is never read as HTML)
            self.text.setObjectName("Fission180PartdownChangesText")
            self.text.setReadOnly(True)
            self.text.setPlainText(_as_text(sections))
            layout.addWidget(self.text, 3)
        buttons = QtWidgets.QDialogButtonBox()
        buttons.addButton(QtWidgets.QDialogButtonBox.Ok)
        buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _table(self, changes, name):
        """A row for each: what it is of, and whose is to be in the design."""
        table = QtWidgets.QTableWidget(len(changes), 2)
        table.setObjectName(name)
        table.setHorizontalHeaderLabels([tr("What"), tr("In the design")])
        table.verticalHeader().hide()
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        table.setMinimumHeight(min(len(changes), 4) * 34 + 34)
        for row, change in enumerate(changes):
            cell = QtWidgets.QTableWidgetItem(change["called"])
            cell.setToolTip(change["say"])
            table.setItem(row, 0, cell)
            box = QtWidgets.QComboBox()
            box.setObjectName("Fission180PartdownChoice")
            box.addItem(tr("Mine: {change}", change=change["held"]), "mine")
            box.addItem(tr("The file's: {change}", change=change["says"]), "file")
            box.setToolTip(change["say"])
            table.setCellWidget(row, 1, box)
            self.boxes[telling.ident(change)] = box
        table.resizeRowsToContents()
        head = table.horizontalHeader()
        head.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        head.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        return table

    def choices(self):
        """{the id of a change: "mine" or "file"}. (Pressing OK decides: it is not asked again until one side changes.)"""
        return {ident: box.currentData() for ident, box in self.boxes.items()}


def _words(text, name):
    label = QtWidgets.QLabel(text)
    label.setObjectName(name)
    label.setTextFormat(QtCore.Qt.PlainText)
    label.setWordWrap(True)
    return label


def _ran(dialog):
    """(OK pressed, the dialog): it goes with its last use."""
    try:
        return bool(dialog.exec())
    finally:
        dialog.deleteLater()


def can_update(doc, component=None):
    """Did this design (or this component of it) come from Partdown files? For the Browser's menu; never raises."""
    try:
        found = intake.imports(doc) if doc is not None else []
        return bool(found) and (component is None or intake.at_component(doc, component, found) is not None)
    except Exception as exc:
        warn("partdown: %s" % exc)
        return False


def update_design(component=None, path=None):
    """Update from Partdown...: changed files into the design they were imported to. component: the one it is about,
    when there are several. Returns what update.apply() says, None when nothing was changed."""
    doc = component.Document if component is not None else App.ActiveDocument
    if doc is None or not can_update(doc, component):
        commands.tell(tr("Nothing here came from Partdown files. File > Open and INSERT > Insert STEP bring them in."))
        return None
    if not _free():
        return None
    if path is None:
        known = intake.imports(doc)
        one = intake.at_component(doc, component, known) if component is not None else known[0] if len(known) == 1 else None
        source = Source(one["title"] if one else "")
        if not _ran(source):
            return None
        path = source.path
    try:
        with _progress(tr("Comparing {path}", path=intake.name_of(path))) as tell:

            def looks(text):
                if tell(text, 0, 1) is False:
                    raise design.Cancelled()

            found = intake.compare(doc, files.read(path), component, looks)
    except design.Cancelled:
        commands.tell(tr("Cancelled: nothing was changed."))
        return None
    except (intake.Refused, files.Refused) as exc:
        commands.tell(tr("Not updated: {error}", error=str(getattr(exc, "reason", exc))))
        return None
    if not found["changes"]:
        commands.tell(telling.nothing(found))
        return None
    dialog = Changes(found)
    agreed, choices = _ran(dialog), dialog.choices()
    if not agreed or (telling.nothing(found) and "file" not in choices.values()):
        return None
    return _updated(doc, found, choices)


def _updated(doc, found, choices):
    from . import exchange_ui, transactions

    title = found["result"]["title"] or found["result"]["main"]
    try:
        Gui.Selection.clearSelection()
        with _progress(tr("Updating {title}", title=title)) as tell, transactions.undo_step(doc, UPDATE):
            report = intake.bring_up(doc, found, choices, tell)
    except BaseException as exc:
        doc.recompute()
        exchange_ui._refresh_browser()
        if isinstance(exc, design.Cancelled):
            commands.tell(tr("Cancelled: {title} was not changed.", title=title))
            return None
        raise
    exchange_ui._refresh_browser()
    commands.tell(tr("Updated {design}", design=telling.updated(report)))
    _card(tr("Updated {design}", design=title), telling.after_update(report, found["result"]["findings"]))
    return report


class UpdateCommand:
    def GetResources(self):
        from . import ui_icon_path

        return {
            "MenuText": UPDATE + "...",
            "ToolTip": tr("Bring changed Partdown files into the design they were imported to: what you changed stays"),
            "Pixmap": ui_icon_path("update_available"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        update_now(_selected_component())


def _selected_component():
    try:
        for picked in Gui.Selection.getSelectionEx("", 0):
            component = components.component_of(picked.Object)
            if component is not None and can_update(component.Document, component):
                return component
    except Exception as exc:
        warn("partdown: the selection: %s" % exc)
    return None


def update_now(component=None):
    """update_design() for a menu or a command: whatever happens is said, and nothing is raised."""
    try:
        update_design(component)
    except Exception as exc:
        import traceback

        log("partdown update: %s" % traceback.format_exc())
        commands.tell(tr("Not updated, the design is as it was: {error}", error=str(exc)))


COMMANDS = {"Fission180_UpdatePartdown": UpdateCommand}
