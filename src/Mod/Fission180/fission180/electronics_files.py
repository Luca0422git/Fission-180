# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics files of other programs and the document: File > Open, files dropped on the window, Import into this
design, File > Export KiCad Project. What a file is and how it is read is in ecad/files.py; the commands and dialogs are in
electronics_files_ui.py.

    open_file(path)              a new design with an electronics design in it, its Schematic or 2D PCB in front
    import_into(doc, path)       the same in a design that is open: one undo step
    export_kicad(obj, folder, may_replace)   a KiCad project in a folder; what would be replaced is asked first
    library_of(path)             (ecad Library, report) of a .kicad_sym, .kicad_mod, .pretty: for the Library editor
    add_library_file(obj, path)  the same into the design's own library: Place Component offers it at once

Reading and writing is plain Python and takes seconds for a big board: it runs beside the window (beside), which
stays alive and has Cancel. The document itself is only touched afterwards, on the window's own thread.
"""

import ctypes
import gc
import os
import threading
import time

import FreeCAD as App

from . import commands, electronics, log, turns, warn
from .ecad import files, store
from .i18n import tfmt, tr, trn

FileError = files.FileError
PROGRESS = "Fission180ElectronicsProgress"
LAST = {}  # what the last work took, for the tests: {"what", "seconds", "longest" (between two looks at the window)}


# ------------------------------------------------------------------------------------------------- beside the window
class Stopped(BaseException):
    """The person pressed Cancel. (No Exception: a reader that catches its own errors must not catch this.)"""


class _Work(threading.Thread):
    def __init__(self, work):
        super().__init__(daemon=True, name="Fission180ElectronicsFile")
        self.work, self.result, self.error = work, None, None
        self.at, self.stop = (0.0, ""), False

    def tell(self, fraction, text=""):
        if self.stop:
            raise Stopped
        self.at = (fraction, text)

    def run(self):
        try:
            self.result = self.work(self.tell)
        except BaseException as exc:  # (handed over to the window's thread)
            self.error = exc

    def interrupt(self):
        """Stops it in the middle of a step too: only for work that changes nothing outside itself."""
        self.stop = True
        if self.is_alive():
            ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(self.ident), ctypes.py_object(Stopped))


def beside(text, work, anywhere=True, cancel=tr("Cancel")):
    """work(tell), plain Python, on a thread of its own while the window stays alive; its result. Raises Stopped after Cancel.
    `anywhere`: may be stopped at any point (reading); else only where it calls tell() (writing files)."""
    if not App.GuiUp:
        return work(lambda _fraction, _text="": None)
    from .progress_window import ProgressWindow

    thread = _Work(work)
    window = ProgressWindow(text, cancel=cancel, name=PROGRESS, after_ms=300, width=360)
    collects = gc.isenabled()
    gc.disable()  # (a collection on the other thread could take Qt's objects down there: Qt does not survive that)
    started = last = time.perf_counter()
    longest, shown = 0.0, None
    try:
        thread.start()
        while thread.is_alive():
            if thread.at != shown:
                shown = thread.at
                if shown[0]:
                    window.set(shown[0])
                if shown[1]:
                    window.tell(tfmt("{work}\n{step}", work=text, step=shown[1]))
            window.pump()
            now = time.perf_counter()
            longest, last = max(longest, now - last), now
            if window.cancelled() and not thread.stop:
                thread.interrupt() if anywhere else setattr(thread, "stop", True)
            thread.join(0.015)
    finally:
        if collects:
            gc.enable()
        window.close()
    LAST.update(what=text, seconds=time.perf_counter() - started, longest=longest)
    if thread.error is not None:
        raise thread.error
    return thread.result


def _read(path):
    """(Design, report, its texts for the document)"""

    def work(tell):
        design, report = files.read(path, tell)
        tell(0.95, tr("Putting it together"))
        return design, report, store.dump(design)

    return beside(tr("Opening {file}", file=os.path.basename(path)), work)


# ------------------------------------------------------------------------------------------------------- what is said
def say(title, notes, lead=tr("Good to know:")):
    """The report in plain words: the card in the corner; all of it in the Report view."""
    from . import export_report_core, export_report_ui

    log(title)
    for note in notes:
        log("  " + note)
    commands.tell(title)
    if notes:
        export_report_ui.show(title, lead, export_report_core.notice_lines([{"text": note} for note in notes], 6), "import")
    else:
        export_report_ui.hide_current()


def _seconds(started):
    return "%.1f s" % (time.perf_counter() - started)


# ------------------------------------------------------------------------------------------------------------ opening
def _put(doc, path, design, texts):
    """The electronics design in the document, under a name that is free there."""
    from . import electronics_carry

    return electronics.create(doc, electronics_carry.free_name(doc, design.name or files.Path(path).stem), design=design, texts=texts)


def _show(obj, path):
    if not App.GuiUp:
        return
    from . import electronics_ui

    wanted = "elec_pcb" if files.board_first(path, electronics.read(obj)) else "elec_schematic"
    electronics_ui.show_design(obj, wanted)


def open_file(path):
    """A KiCad or EAGLE design as a new design (the document; None after Cancel). A library goes into the electronics
    design in front. Raises FileError with a sentence."""
    if files.is_library(path):
        return _open_library(path)
    started = time.perf_counter()
    try:
        design, report, texts = _read(path)
    except Stopped:
        commands.tell(tr("Stopped: {file} was not opened.", file=os.path.basename(path)))
        return None
    from .exchange_ui import _doc_name

    doc = App.newDocument(_doc_name(design.name or "Electronics"))
    try:
        doc.Label = store.whole(design.name) or "Electronics"
        obj = _put(doc, path, design, texts)
        doc.clearUndos()  # (the design begins like this)
        _show(obj, path)
    except Exception:
        _close(doc)
        raise
    say(tr("Opened {file}: {what} ({time})", file=os.path.basename(path), what=files.summary(design), time=_seconds(started)), report.notes)
    return doc


def _close(doc):
    try:
        if App.GuiUp:
            import FreeCADGui as Gui

            Gui.getDocument(doc.Name).Modified = False
        App.closeDocument(doc.Name)
    except Exception as exc:
        warn("electronics file: %s" % exc)


def import_into(doc, path):
    """Import into this design: one more electronics design in `doc`, one undo step. The object; None after Cancel."""
    if files.is_library(path):
        found = active(doc)
        if found is None:
            raise FileError(_no_place(path))
        _library_into(found, path)
        return found
    started = time.perf_counter()
    try:
        design, report, texts = _read(path)
    except Stopped:
        commands.tell(tr("Stopped: nothing was imported."))
        return None
    obj = _put(doc, path, design, texts)
    _show(obj, path)
    said = tr("Imported {file} as {name}: {what} ({time})", file=os.path.basename(path), name=obj.Label, what=files.summary(design), time=_seconds(started))
    say(said, report.notes)
    return obj


# ---------------------------------------------------------------------------------------------------------- libraries
def _no_place(path):
    return tr("{file} is a library: open or make an electronics design first, its symbols and footprints go into that design's library.", file=os.path.basename(path))


def active(doc=None):
    if App.GuiUp:
        from . import electronics_ui

        return electronics_ui.active_design(doc)
    found = electronics.designs(doc or App.ActiveDocument)
    return found[0] if found else None


def library_of(path):
    """(ecad.model.Library, report) of a library's file, read beside the window. Raises FileError, or Stopped."""
    return beside(tr("Reading {file}", file=os.path.basename(path)), lambda _tell: files.read_library(path))


def add_library_file(obj, path):
    """A library's symbols and footprints into the design's own library: one undo step. (new, replaced)"""
    try:
        library, notes = _zip_of(path) if path.lower().endswith(".zip") else (lambda one: (one[0], one[1].notes))(library_of(path))
    except Stopped:
        commands.tell(tr("Stopped: nothing was imported."))
        return 0, 0
    from . import electronics_library

    notes = notes + electronics_library.read_chosen(library)
    with electronics.edit(obj, tr("Import Library")) as design:
        new, replaced = files.add_library(design, library)
    what = dict(file=os.path.basename(path), design=obj.Label, symbols=len(library.symbols), footprints=len(library.footprints))
    if replaced:
        said = tr("{file} is in the library of {design}: {symbols} symbols, {footprints} footprints ({count} replaced)", count=replaced, **what)
    else:
        said = tr("{file} is in the library of {design}: {symbols} symbols, {footprints} footprints", **what)
    say(said, notes)
    return new, replaced


def _zip_of(path):
    """Here, not beside the window: its STEP file is read by FreeCAD."""
    from . import electronics_library

    try:
        return electronics_library.open_files(path)
    except ValueError as exc:
        raise FileError(str(exc)) from None


def _open_library(path):
    obj = active() if App.ActiveDocument is not None else None
    if obj is None:
        raise FileError(_no_place(path))
    _library_into(obj, path)
    return obj.Document


def _library_into(obj, path):
    """With a window the Library tab asks what of it, its license and its source; without one all of it goes in."""
    if not App.GuiUp:
        add_library_file(obj, path)
        return
    from . import electronics_library_ui

    try:
        electronics_library_ui.open_editor(obj).import_library(path=path)
    except ValueError as exc:
        raise FileError(str(exc)) from None


# ------------------------------------------------------------------------------------------------------------- export
def export_folder(picked, name):
    """Where the project goes when the person picked a folder: into it when it is empty, is called like the project or
    holds it already; else into a folder of its own in it (a KiCad project is many files)."""
    try:
        inside = [one for one in os.listdir(picked) if not one.startswith(".")]
    except OSError:
        inside = []
    if not inside or os.path.basename(os.path.normpath(picked)).lower() == name.lower() or name + ".kicad_pro" in inside:
        return picked
    return os.path.join(picked, name)


def export_kicad(obj, folder, may_replace):
    """The electronics design as a KiCad project in `folder`. may_replace([file names], folder) -> bool is asked before
    files that are there are replaced. The report, or None when the person said no or stopped it."""
    from .ecad.kicad import project

    turns.finish()
    design = electronics.read(obj)
    name = project.safe_name(design.name or obj.Label)
    try:
        there = beside(tr("Looking at {folder}", folder=folder), lambda tell: project.save_project(design, folder, name, look=True, tell=tell))
        if there.files and not may_replace(there.files, folder):
            commands.tell(tr("Nothing was written."))
            return None
        report = beside(tr("Exporting {name}", name=name), lambda tell: project.save_project(design, folder, name, tell=tell), anywhere=False)
    except Stopped:
        commands.tell(tr("Stopped: nothing was written."))
        return None
    except (ValueError, OSError) as exc:
        raise FileError(tr("The KiCad project was not written: {error}", error=str(exc))) from exc
    count = len(report.files)
    if count:
        say(trn("{name}.kicad_pro is in {folder}: {n} file written", "{name}.kicad_pro is in {folder}: {n} files written", count, name=name, folder=folder), report.notes)
    else:
        say(tr("{name}.kicad_pro is in {folder}: it was up to date", name=name, folder=folder), report.notes)
    return report
