# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window's side of calls that hang (journal.py says why a program must be ended for it).

The person works in this program, so it is ended only when nothing of theirs can be lost: before
an AI's call, whatever changed since the last one is saved as copies in the journal's folder (the
AI's own steps are written down and done again instead). When that would take too long, the call
runs all the same, and it is said that it cannot be stopped inside a geometry calculation.
A helper program (nurse.py) watches from outside: this one cannot, while OpenCASCADE calculates.

In the folder, besides the journal: window.json (how to start this program again), running.json
(the call that runs), alive (touched while the window lives), stop.json (somebody wants the call
stopped), again.json (the nurse started a new window, and why)."""

import json
import os
import subprocess
import sys
import tempfile
import time

import FreeCAD as App

from .. import log, os_files, shape_id, warn
from ..compat import QtCore
from . import catalog, journal, progress, recorder
from ..i18n import language, tjoin, tr, trn

RESTORE = "FISSION180_AI_RESTORE"  # the folder a window started by the nurse takes over
COPY_LIMIT = 3.0  # seconds copies may take before a call
SLOW_REST = 20.0  # after slower ones: none for so many times what they took (5 % of the time)
BIG_FILE = 40e6  # bytes: a changed design from a file this big is not copied
TOUCH_MS = 1000
_state = {"mark": None, "covered": False, "nurse": None, "timer": None, "slow": 0.0}  # (until when)
_state["was_nursed"] = 0  # the pid of the nurse that started this window


def write_json(path, data):
    part = "%s.%d.part" % (path, os.getpid())
    with open(part, "w", encoding="utf-8") as handle:
        json.dump(data, handle, default=str)
    os_files.replace_file(part, path)


def _file(name):
    return os.path.join(recorder.folder(), name)


def _looks():
    """What tells the designs from what they were after the AI's last call. (Not doc_epoch: the
    window itself moves it a moment after every step, with colours and the browser.)"""
    found = [App.ActiveDocument.Name if App.ActiveDocument is not None else ""]
    for doc in App.listDocuments().values():
        shapes = [
            shape_id.of(o.Shape)
            for o in doc.Objects
            if o.TypeId == "PartDesign::Body"
        ]
        names = doc.UndoNames
        found.append(
            (doc.Name, doc.Label, doc.FileName, len(doc.Objects), len(names), names[:2], shapes)
        )
    return found


# -- around every call ----------------------------------------------------------------------------
def before(tool, call_id, consent):
    """The call may be stopped or break from here on. Never raises."""
    try:
        if recorder.folder() is None:
            recorder.begin(journal.new_folder(), kind="window")
            _state.update(mark=None, covered=False)
        changed = _state["mark"] != _looks()
        if changed or not _state["covered"]:
            _state["covered"] = _copies()
            if changed and not _state["covered"]:
                recorder.gap()
        elif recorder.copy_wanted() and time.monotonic() >= _state["slow"]:
            recorder.save_copies(write=_write)
        write_json(_file("window.json"), _window(consent))
        design = App.ActiveDocument.Label if App.ActiveDocument is not None else ""
        write_json(
            _file("running.json"),
            {"tool": tool, "id": call_id, "at": time.time(), "design": design,
             "covered": _state["covered"], "pid": os.getpid(), "reads": not catalog.changes_design(tool)},
        )  # fmt: skip
        _touch()
        _nurse()
    except Exception as exc:
        warn("AI: this call cannot be stopped from outside: %s" % exc)


def after():
    try:
        if recorder.folder() is None:
            return
        for name in ("running.json", "stop.json"):
            os_files.remove_file(_file(name))
        _state["mark"] = _looks()
    except Exception as exc:
        warn("AI: after a call: %s" % exc)


def end():
    """The window closes, or AI control is off: nothing is brought back."""
    if _state["timer"] is not None:
        _state["timer"].stop()
    if recorder.folder() is not None:
        recorder.stop()  # (the nurse goes when the folder does)


def _copies():
    """Everything open saved as copies in the journal's folder, when that is quick."""
    from .. import versions_ui

    for doc in App.listDocuments().values():
        try:
            big = os.path.getsize(doc.FileName) if doc.FileName else 0
        except OSError:
            big = 0
        if big > BIG_FILE and versions_ui.is_modified(doc):
            return False
    if time.monotonic() < _state["slow"]:
        return False  # (for a while: one slow moment made no step stoppable for the whole session)
    progress.step(tr("saving copies of the open designs"))
    began = time.monotonic()
    done = recorder.save_copies(must=True, write=_write)
    took = time.monotonic() - began
    _state["slow"] = time.monotonic() + SLOW_REST * took if took > COPY_LIMIT else 0.0
    return done


def _write(doc, target):
    """A design's copy, its row for the journal: the file itself when nothing changed in it."""
    from .. import design_save, versions_ui

    changed = versions_ui.is_modified(doc)
    if doc.FileName and not changed and os.path.isfile(doc.FileName):
        import shutil

        shutil.copyfile(doc.FileName, target)
    else:
        # (not packed: it is read once, if ever, and packing a big design took longer than the call)
        design_save.write_copy(doc, target, doc.FileName, packed=False)
    return {"modified": bool(changed)}


def _window(consent):
    from .. import crashlog, versions_ui

    kept = versions_ui._state.get("recovery")
    session = crashlog._state.get("session") or {}
    return {
        "pid": os.getpid(),
        "program": _program(),
        "consent": bool(consent),
        "recovery": kept.session if kept is not None else "",
        "recovery_folder": kept.folder if kept is not None else "",
        "marker": session.get("marker", ""),
        "temp": App.getTempPath(),
    }


def _program():
    """This program's own file (not sys.executable, which is Python's in some builds)."""
    image = os.environ.get("APPIMAGE", "")  # (what an AppImage unpacks is gone with its program)
    if image and os.path.isfile(image):
        return image
    if sys.platform.startswith("linux"):
        try:
            return os.readlink("/proc/self/exe")
        except OSError:
            pass
    from ..compat import QtWidgets

    return QtWidgets.QApplication.instance().applicationFilePath()


def _touch():
    if _state["timer"] is None:
        _state["timer"] = QtCore.QTimer()
        _state["timer"].setInterval(TOUCH_MS)
        _state["timer"].timeout.connect(_touch)
        QtCore.QCoreApplication.instance().aboutToQuit.connect(end)
    if not _state["timer"].isActive():
        _state["timer"].start()
    if recorder.folder() is not None:
        with open(_file("alive"), "w", encoding="utf-8") as handle:
            handle.write("%f" % time.time())


def _python():
    """A Python for the nurse: this program's own, which has Qt for its small window."""
    from .. import ai_ui

    name = "python.exe" if os_files.WINDOWS else "python"
    own = os.path.join(App.getHomePath(), "bin", name)
    return own if os.path.isfile(own) else ai_ui.python_exe()


def _nurse():
    if _state["nurse"] is not None and _state["nurse"].poll() is None:
        return
    if _state["was_nursed"] and journal.running(_state["was_nursed"]):
        return  # (the one that started this window stays)
    here = os.path.dirname(os.path.abspath(__file__))
    _state["nurse"] = subprocess.Popen(
        [_python(), os.path.join(here, "nurse.py"), recorder.folder(), language()],
        env=os_files.program_environment(os.environ),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=not os_files.WINDOWS,
        cwd=tempfile.gettempdir(),
        **os_files.no_window(),
    )


# -- a window that takes over ----------------------------------------------------------------------
def come_back():
    """This window was started by the nurse: the designs as before the call that was ended."""
    folder = os.environ.get(RESTORE, "")
    if not folder:
        return
    from .. import commands, versions, versions_ui
    from . import bridge

    was = {}
    try:
        was = os_files.read_json(os.path.join(folder, "window.json"))
        why = os_files.read_json(os.path.join(folder, "again.json")) or {}
        bridge._load()
        back = recorder.restore(folder, bridge.host(), opened=_opened)
        recorder.begin(folder, kind="window")
        _state["covered"] = not back["stopped_at"]
        _state["was_nursed"] = why.get("nurse") or 0
        bridge.took_over(was.get("consent"))
        if not back["stopped_at"] and was.get("recovery"):
            versions.discard_session_recovery(was["recovery_folder"], was["recovery"])
        words = _back_words(why, back["designs"])
        if back["stopped_at"]:
            words = journal.not_back_text(back["stopped_at"])
        elif not back["all"]:
            only = tr("Undo goes back only to the AI's steps since your last change.")
            words = tjoin(" ", [words, only])
        commands.tell(words)
        log("AI: %s" % words)
        _ready(folder, was, back)
    except Exception as exc:
        warn("AI: the designs of the ended window could not be brought back: %s" % exc)
        _not_back(folder, was or {}, exc)
    finally:
        os.environ.pop(RESTORE, None)
        if not versions_ui._state.get("checked_after_ai"):
            versions_ui._state["checked_after_ai"] = True
            versions_ui.startup_check()
    after()


def _back_words(why, designs):
    """Why there is a new window (again.json, by the nurse) and what is open in it."""
    tool, count, designs = why.get("tool"), len(designs), ", ".join(designs) or tr("the design")
    if tool and why.get("stopped"):
        return trn(
            "{tool} was stopped inside a long geometry calculation: {designs} is back as before it.",
            "{tool} was stopped inside a long geometry calculation: {designs} are back as before it.",
            count or 1,
            tool=tool,
            designs=designs,
        )
    if tool:
        return trn(
            "Fission 180 ended by itself while an AI did {tool}: {designs} is back as before it.",
            "Fission 180 ended by itself while an AI did {tool}: {designs} are back as before it.",
            count or 1,
            tool=tool,
            designs=designs,
        )
    return trn("Fission 180 was started again: {designs} is back as before it.",
               "Fission 180 was started again: {designs} are back as before it.", count or 1, designs=designs)


def _ready(folder, was, back):
    """Said to the nurse and the MCP server. window.json first, by this window itself: the nurse
    changed only the pid in the ended window's, and could write that over what this one had just
    written for its first call (the ended one's recovery copies, its crash marker)."""
    write_json(os.path.join(folder, "window.json"), _window(was.get("consent")))
    write_json(os.path.join(folder, "ready.json"), dict(back, pid=os.getpid()))


def _not_back(folder, was, exc):
    """It went wrong: the AI is told now (it waited 90 s for a window that was there), and this
    window goes on from what is open in it."""
    from . import bridge

    try:
        if recorder.folder() is None:
            recorder.begin(folder, kind="window")
        recorder.gap()
        bridge.took_over(was.get("consent"))
        designs = [d.Label for d in App.listDocuments().values()]
        back = {"designs": designs, "calls": 0, "all": False}
        _ready(folder, was, dict(back, stopped_at="opening the designs again (%s)" % exc))  # no-tr
    except Exception as more:
        warn("AI: the AI app could not be told of it: %s" % more)


def _opened(doc, row):
    from .. import versions_ui

    versions_ui.set_modified(doc, bool(row.get("modified", True)))
