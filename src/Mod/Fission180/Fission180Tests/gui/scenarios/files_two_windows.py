# SPDX-License-Identifier: LGPL-2.1-or-later
"""One design open in two Fission 180 windows on one computer (files bug hunt, 2026-12-18).

A design in a place (here the project folder) gets a note "open on <computer>" while it is
open, so another computer opening it is asked first. On the same computer the note counted as
this computer's own: a second Fission 180 window opened the design without a word, and the
two windows' saves overwrote each other's work. The note now names its window (the process);
the second window is asked, and saving in the first after the second saved says the file
changed (worded for any cause: another computer, another window, another program).

  1. Here: a design "Shared" (a 40 x 10 x 5 box) saved in the project folder and opened: the
     note names this window.
  2. A second Fission 180 (Fission180Tests/gui/files_two_windows_child.py, a copy of this
     profile) opens it: asked ("Open in another Fission 180 window"); Open anyway, made 50
     long, saved; this window's note stays. Its checks are this scenario's.
  3. Here: made 60 long, Ctrl+S: "Changed since you opened it" (Keep both / Replace theirs /
     Open theirs); Cancel: the file keeps the other window's 50.
"""

import json
import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi
from Fission180Tests.gui import widget_input as wi

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
s = {}


def _freecad():
    names = ("Fission180", "fission180", "FreeCAD", "freecad")
    folders = []
    if os.environ.get("PREFIX"):
        folders.append(os.path.join(os.environ["PREFIX"], "bin"))
    folders.append(os.path.join(App.getHomePath(), "bin"))
    for folder in folders:
        for name in names:
            path = os.path.join(folder, name)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def note():
    from fission180 import locations_ui

    path = locations_ui._note_for(s["path"])
    if path is None or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    s["program"] = _freecad()
    h.check("the FreeCAD program is found", s["program"] is not None, App.getHomePath())
    s["project"] = tempfile.mkdtemp(prefix="fission180-two-windows-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("AskDescription", False)
    App.saveParameter()
    d = App.newDocument("Shared")
    body = d.addObject("PartDesign::Body", "Body")
    box = d.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = 40, 10, 5
    d.recompute()
    s["path"] = os.path.join(s["project"], "Shared.FCStd")
    d.saveAs(s["path"])
    App.closeDocument(d.Name)
    App.openDocument(s["path"])
    h.fit()


def noted():
    n = note()
    h.check("1 the note names this window", n is not None and n.get("pid") == os.getpid(), n)


def second_window():
    out = os.environ.get("FISSION180_SMOKE_OUT") or tempfile.gettempdir()
    s["result"] = os.path.join(out, "files_two_windows_child-result.json")
    if os.path.exists(s["result"]):
        os.remove(s["result"])
    own = os.environ.get("FREECAD_USER_HOME") or os.path.dirname(App.getUserAppDataDir().rstrip("/"))
    s["profile"] = tempfile.mkdtemp(prefix="fission180-second-window-")
    shutil.copytree(own, s["profile"], dirs_exist_ok=True)
    from fission180 import crashlog_core, versions_ui

    for folder in (versions_ui.recovery().folder, crashlog_core.folder_in(App.getUserAppDataDir())):
        shutil.rmtree(os.path.join(s["profile"], os.path.relpath(folder, own)), ignore_errors=True)
    env = QtCore.QProcessEnvironment.systemEnvironment()
    env.insert("FREECAD_USER_HOME", s["profile"])
    env.insert("FISSION180_SCENARIO", "files_two_windows_child")
    env.insert("FISSION180_SCENARIO_FILE", os.path.join(HERE, "files_two_windows_child.py"))
    env.insert("FISSION180_SMOKE_OUT", out)
    env.insert("FISSION180_TWO_WINDOWS_FILE", s["path"])
    env.insert("FISSION180_TWO_WINDOWS_PID", str(os.getpid()))
    process = QtCore.QProcess()
    process.setProcessEnvironment(env)
    process.setProcessChannelMode(QtCore.QProcess.MergedChannels)
    process.setStandardOutputFile(os.path.join(out, "scenario-files_two_windows_child.log"))
    process.start(s["program"], [os.path.join(HERE, "scenario_launcher.py")])
    s["process"] = process


second_window.done = lambda: s["process"].state() == QtCore.QProcess.NotRunning
second_window.done_what = "the second Fission 180 window to open, save and close the design"
second_window.timeout_s = 600


def second_report():
    try:
        with open(s["result"], encoding="utf-8") as handle:
            result = json.load(handle)
    except (OSError, ValueError) as exc:
        h.check("2 the second window's result", False, str(exc))
        return
    h.check("2 the second window finished", bool(result.get("finished")))
    for item in result.get("checks", []):
        h.check("2 [second window] %s" % item.get("name"), item.get("ok"), item.get("detail", ""))
    shutil.rmtree(s["profile"], ignore_errors=True)


def back_here():
    """This window is the active one again (the second window had the screen: without a
    window manager nothing gives it back, and Ctrl+S, a window shortcut, did nothing)."""
    from PySide import QtWidgets

    window = Gui.getMainWindow()
    window.raise_()
    window.activateWindow()
    try:
        QtWidgets.QApplication.setActiveWindow(window)
    except Exception:
        pass


def _active():
    from PySide import QtWidgets

    return QtWidgets.QApplication.activeWindow() is Gui.getMainWindow()


back_here.done = _active
back_here.done_what = "this Fission 180 window to be the active one again"


def change_here():
    doc = App.ActiveDocument
    doc.getObject("Box").Length = 60
    doc.recompute()
    h.press(QtCore.Qt.Key_S, QtCore.Qt.ControlModifier)


def asked_here():
    d = vi.dialog("Fission180ChangedDialog")
    h.check("3 saving asks first", d is not None, h.popups())
    if d is None:
        return
    h.check("3 'Changed since you opened it'", d.windowTitle() == "Changed since you opened it", d.windowTitle())
    h.shot("changed")
    from PySide import QtWidgets

    cancel = [b for b in d.findChildren(QtWidgets.QPushButton) if b.text() == "Cancel"]
    if h.check("3 Cancel", bool(cancel)):
        wi.click(cancel[0])


def kept():
    h.check("3 the file keeps the other window's save", _file_box_length(s["path"]) == 50.0)
    Gui.ActiveDocument.Modified = False
    App.closeDocument(App.ActiveDocument.Name)
    h.check("3 closed here: the note goes", note() is None, note())


def _file_box_length(path):
    import re
    import zipfile

    with zipfile.ZipFile(path) as archive:
        text = archive.read("Document.xml").decode("utf-8")
    part = text.split('<Object name="Box"')[-1]
    match = re.search(r'<Property name="Length"[^>]*>\s*<Float value="([^"]+)"', part)
    return float(match.group(1)) if match else None


h.run(
    "files_two_windows",
    [setup, noted, second_window, second_report, back_here, change_here, asked_here, kept],
    paced_by="state",
)
