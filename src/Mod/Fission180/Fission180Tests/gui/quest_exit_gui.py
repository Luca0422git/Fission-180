# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quest mode (fission180/quest_mode.py) leaving Fission without losing work, on a PC: Fission
started as if it ran on the Quest with the pretend headset (FISSION180_TEST_QUEST_MODE=fake,
fake_xr.py), in a real FreeCAD window on a virtual screen. Run twice in one FreeCAD profile by
tools/fission180/android/quest_mode_check.sh (FISSION180_QUEST_EXIT_PHASE):

exit   (the first start)
  X1 a never-saved design with a box, shown in VR.
  X2 a pretend pause (Qt's application state Inactive, what Android's onPause gives): a recovery
     copy of the design is written at once and FreeCAD's settings (user.cfg) are saved; the
     design stays open, VR keeps running; back in front (Active) nothing more is written.
  X3 the box changed (length 123: the copy of the pause has 400).
  X4 a pretend EXITING (the Quest asks Fission to quit: Quit from Meta's menu): VR is NOT started
     again; every changed design's recovery copy is written and kept; the designs close without
     a question (none is shown); Fission quits by itself (the runner checks exit code 0 and no
     crash marker); start-progress.txt and vr-status.txt (F180_RESULTS_DIR) say what happened.
again  (the next start, same profile)
  Y1 Fission offers the recovery copy (its Recover dialog, a VR panel); the last start ended
     cleanly (no "closed unexpectedly").
  Y2 Recover (a laser click): the design opens with the box as it was at the EXITING (length
     123, not the pause's 400). The ≡ menu's Close VR reads "Quit Fission 180" (not cut short).
  Y3 ≡ > Quit Fission 180 (what its button runs): Fission's Close dialog for the changed design
     is a VR panel while VR still runs; Don't Save (a laser click): the design closes, its
     recovery copy is dropped, Fission quits (exit code 0 again).

The result: quest_exit-result.json in FISSION180_SMOKE_OUT, written from aboutToQuit (both
phases end with Fission quitting by itself: harness.write_result).
"""

import os
import time

import FreeCAD as App  # noqa: E402
import FreeCADGui as Gui  # noqa: E402
from PySide import QtCore, QtGui, QtWidgets  # noqa: E402

from Fission180Tests.gui import harness as h  # noqa: E402

PHASE = os.environ.get("FISSION180_QUEST_EXIT_PHASE", "exit")
LABEL = "QuestKeep"
S = {"xr": None}


def qm():
    from fission180 import quest_mode

    return quest_mode


def vv():
    from fission180 import vr_view

    return vr_view


def vui():
    from fission180 import versions_ui

    return versions_ui


def frames():
    return vv().STATE["frames"]


def copies(mine=True):
    """The recovery entries of our design (this session's when mine, else another one's)."""
    from fission180 import versions as core

    recovery = vui().recovery()
    entries = core.list_recovery(recovery.folder)
    return [e for e in entries if e["label"] == LABEL and (e["session"] == recovery.session) == mine]


def _mirrored(widget):
    from fission180 import vr_panels

    return any(getattr(p, "widget", None) is widget for p in vr_panels.live())


def _laser_click(widget):
    """A trigger press and release on the widget through its window's panel in VR."""
    from fission180 import vr_panels

    window = widget.window()
    panel = next(p for p in vr_panels.live() if getattr(p, "widget", None) is window)
    x, y = panel.panel_pixel(widget.mapTo(window, widget.rect().center()))
    panel._press("left", x, y)
    panel._release("left", x, y)


def _results(name):
    folder = os.environ.get("F180_RESULTS_DIR", "")
    path = os.path.join(folder, name)
    if not folder or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def start_vr():
    """(the pretend headset, as quest_mode_gui's C step)"""
    from Fission180Tests.gui import fake_xr

    S["xr"] = fake_xr.FakeXR()
    vv().XR_MODULE = S["xr"]
    qm().try_start()


start_vr.done = lambda: vv().running() and frames() >= 20
start_vr.done_what = "VR started, 20 frames shown"
start_vr.timeout_s = 120


# -- exit: the first start ------------------------------------------------------------------------
def x_design():
    h.check("X Quest mode is on (the pretend headset)", qm().active())
    doc = App.newDocument(LABEL)
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 400.0, 200.0, 100.0
    doc.recompute()
    S["doc"] = doc.Name


x_design.done = lambda: vv().STATE.get("doc") == S.get("doc") and vui().is_modified(App.getDocument(S["doc"]))
x_design.done_what = "VR shows the new (changed, never saved) design"


def _user_cfg():
    path = App.ConfigGet("UserParameter")
    return os.path.getmtime(path) if path and os.path.isfile(path) else None


def x_pause():
    S["saves"] = len(qm().status()["saves"])
    S["copies_before"] = len(copies())
    S["cfg_before"] = _user_cfg()
    S["t_pause"] = time.time()
    # (what Qt's Android plugin sends at the activity's onPause)
    QtWidgets.QApplication.instance().applicationStateChanged.emit(QtCore.Qt.ApplicationInactive)


x_pause.done = lambda: len(qm().status()["saves"]) > S["saves"]
x_pause.done_what = "Quest mode wrote the work when Fission left the front"


def x_paused():
    status = qm().status()
    h.check("X2 the pause is seen (Qt's application state inactive)", status["app_state"] == 2, status["app_state"])
    why, written, settings = status["saves"][-1]
    h.check("X2 ... a recovery copy of the changed design written at once", written == 1, status["saves"][-1])
    mine = copies()
    h.check("X2 ... it is on disk, this session's", len(mine) == 1 and S["copies_before"] == 0,
            (S["copies_before"], mine))
    h.check("X2 ... FreeCAD's settings saved (user.cfg written)", settings and _user_cfg() is not None
            and (S["cfg_before"] is None or _user_cfg() >= S["cfg_before"]), (settings, S["cfg_before"], _user_cfg()))
    h.check("X2 ... said in the report view", "Fission is inactive now" in h.report_text()
            and "1 recovery copy written" in h.report_text())
    h.check("X2 the design stays open, VR keeps running", S["doc"] in App.listDocuments() and vv().running())
    S["pause_copy"] = mine[0]["copy"] if mine else None
    S["pause_mtime"] = os.path.getmtime(S["pause_copy"]) if S["pause_copy"] else None
    S["saves"] = len(status["saves"])
    QtWidgets.QApplication.instance().applicationStateChanged.emit(QtCore.Qt.ApplicationActive)
    S["frames"] = frames()


x_paused.done = lambda: qm().status()["app_state"] == 4 and frames() >= S["frames"] + 10
x_paused.done_what = "back in front, 10 more frames"


def x_back():
    h.check("X2 back in front: nothing more written", len(qm().status()["saves"]) == S["saves"],
            qm().status()["saves"])
    box = App.getDocument(S["doc"]).getObject("Box")
    box.Length = 123.0  # (the copy of the pause has 400: the one at the EXITING must have 123)
    App.getDocument(S["doc"]).recompute()


x_back.done = lambda: abs(App.getDocument(S["doc"]).getObject("Box").Shape.BoundBox.XLength - 123.0) < 1e-6
x_back.done_what = "the box is 123 long"


def _at_exit_quit():
    """(QApplication.aboutToQuit: Fission quits by itself after the pretend EXITING)"""
    try:
        h.check("X4 Fission quit at the pretend EXITING (not before)", h.state.get("step") == "x_exiting",
                h.state.get("step"))
        status = qm().status()
        h.check("X4 the Quest's request to quit was seen (EXITING, the VR module's exit_asked)",
                status["exit_asked"] and status["leaving"], (status["exit_asked"], status["leaving"]))
        h.check("X4 VR was not started again", status["vr_starts"] == S["starts"] and not vv().running(),
                (status["vr_starts"], S["starts"]))
        h.check("X4 ... not even tried (no 'starting it again')", "starting it again" not in h.report_text())
        h.check("X4 the designs closed", not App.listDocuments(), list(App.listDocuments()))
        left = status["left"] or {}
        h.check("X4 ... every leaving step done (copies, kept, edit left, closed)", left.get("failed") == []
                and len(left.get("done", [])) == 4, left)
        h.check("X4 ... without a question (no Close dialog, no message box)", not S["asked"], S["asked"])
        why, written, _settings = status["saves"][-1]
        h.check("X4 a recovery copy written at the EXITING (the changed box)", written == 1, status["saves"][-1])
        mine = copies()
        h.check("X4 ... and kept for the next start (Fission's clean quit did not drop it)", len(mine) == 1, mine)
        h.check("X4 ... newer than the pause's", mine and S["pause_mtime"] is not None
                and os.path.getmtime(mine[0]["copy"]) > S["pause_mtime"], S["pause_mtime"])
        progress = _results("start-progress.txt")
        if os.environ.get("F180_RESULTS_DIR"):
            for line in ("Init.py: Quest mode on", "window start", "VR start tried", "VR started",
                         "leaving: the Quest asked Fission 180 to quit"):
                h.check("X4 start-progress.txt: %s" % line, progress is not None and line in progress, progress)
            status_text = _results("vr-status.txt") or ""
            h.check("X4 vr-status.txt says VR ended and Fission quits", "Fission quits" in status_text, status_text)
    except Exception as exc:
        h.check("X4 the checks at quit ran", False, repr(exc))
    h.write_result()


class _Asked(QtCore.QObject):
    """Any dialog shown after the pretend EXITING: a question nobody could answer."""

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Show and obj.isWidgetType() and obj.isWindow() \
                    and isinstance(obj, (QtWidgets.QDialog, QtWidgets.QMessageBox)):
                S["asked"].append(obj.objectName() or obj.metaObject().className())
        except Exception:
            pass
        return False


def x_exiting():
    S["starts"] = qm().status()["vr_starts"]
    S["asked"] = []
    S["asked_filter"] = _Asked()
    QtWidgets.QApplication.instance().installEventFilter(S["asked_filter"])
    QtWidgets.QApplication.instance().aboutToQuit.connect(_at_exit_quit)
    S["xr"].end = "the pretend Quest asked the app to quit (test)"
    S["xr"].end_exiting = True


x_exiting.done = lambda: False  # (Fission quits by itself: _at_exit_quit writes the result)
x_exiting.done_what = "Fission to quit by itself"
x_exiting.timeout_s = 90


# -- again: the next start ------------------------------------------------------------------------
def _recover_dialog():
    dialog = vui()._dialogs.get("recover")
    return dialog if dialog is not None and dialog.isVisible() else None


def y_offered():
    from fission180 import crashlog

    dialog = _recover_dialog()
    h.check("Y1 Fission offers the recovery copy (its Recover dialog)", dialog is not None)
    rows = [dialog.list.item(i).text() for i in range(dialog.list.count())] if dialog is not None else []
    h.check("Y1 ... of the design", any(row.startswith(LABEL) for row in rows), rows)
    h.check("Y1 ... as a VR panel", dialog is not None and _mirrored(dialog))
    h.check("Y1 the last start ended cleanly (no 'closed unexpectedly')", not crashlog._state.get("crashed"),
            crashlog._state.get("crashed"))
    if dialog is not None:
        _laser_click(dialog.recover)


y_offered.ready = lambda: _recover_dialog() is not None and _mirrored(_recover_dialog())
y_offered.ready_what = "the Recover dialog, shown in VR"


def _recovered():
    for name in App.listDocuments():
        doc = App.getDocument(name)
        if doc.Label == LABEL and doc.getObject("Box") is not None:
            return doc
    return None


y_offered.done = lambda: _recovered() is not None and vv().STATE.get("doc") == _recovered().Name
y_offered.done_what = "the recovered design open and shown in VR"


def y_recovered():
    from fission180 import vr_menus, vr_menus_core

    doc = _recovered()
    length = doc.getObject("Box").Length.Value
    h.check("Y2 the recovered design has the box as it was at the EXITING (123, not the pause's 400)",
            abs(length - 123.0) < 1e-6, length)
    h.check("Y2 ... it shows as changed (not saved yet)", vui().is_modified(doc))
    label = vr_menus_core.QUIT_LABEL
    h.check("Y2 the ≡ menu's Close VR is Quit Fission 180", label == "Quit Fission 180", label)
    menu = vr_menus_core.Menu(["Home", LABEL], 1, [("design", "Design")], "design", [("solid", "Solid")], "solid")
    button = menu.find(("close_vr",))
    metrics = QtGui.QFontMetricsF(vr_menus._font(vr_menus_core.TEXT_PX))
    room = button.rect[2] * vr_menus_core.PX_PER_M - 16  # (vr_menus paints the label 8 px in)
    h.check("Y2 ... its label fits its button (not cut short)", button.label == label
            and metrics.horizontalAdvance(label) <= room, (metrics.horizontalAdvance(label), room))
    S["doc"] = doc.Name


def _close_dialog():
    dialog = vui()._dialogs.get("close:%s" % S.get("doc"))
    return dialog if dialog is not None and dialog.isVisible() else None


def y_quit():
    S["quit_seen"] = False
    QtWidgets.QApplication.instance().aboutToQuit.connect(_at_again_quit)
    vv().context().close_vr()  # (what ≡ > Quit Fission 180 runs: vr_menus' "close_vr" action)


y_quit.done = lambda: _close_dialog() is not None and _mirrored(_close_dialog())
y_quit.done_what = "Fission's Close dialog for the changed design, shown in VR"


def y_dont_save():
    dialog = _close_dialog()
    status = qm().status()
    h.check("Y3 Quit asked from the ≡ menu (not refused)", status["quit_asked"] == 1
            and "close" not in status["refused"], (status["quit_asked"], status["refused"]))
    h.check("Y3 ... its question is a VR panel while VR still runs", _mirrored(dialog) and vv().running())
    h.check("Y3 ... nothing kept as if nobody could answer", not status["leaving"] and not status["exit_asked"])
    S["copy_key"] = vui()._recovered.get(S["doc"])
    _laser_click(dialog.findChild(QtWidgets.QPushButton, "Fission180CloseDiscard"))


y_dont_save.done = lambda: False  # (Fission quits by itself: _at_again_quit writes the result)
y_dont_save.done_what = "Fission to quit by itself"
y_dont_save.timeout_s = 90


def _at_again_quit():
    try:
        h.check("Y3 Fission quit after Don't Save (not before)", h.state.get("step") == "y_dont_save",
                h.state.get("step"))
        h.check("Y3 the design closed", not App.listDocuments(), list(App.listDocuments()))
        h.check("Y3 ... its recovery copy dropped (the person chose)", not copies(mine=False) and not copies(),
                copies(mine=False) + copies())
        h.check("Y3 ... the copies were not kept", not vui().recovery().kept)
    except Exception as exc:
        h.check("Y3 the checks at quit ran", False, repr(exc))
    h.write_result()


if PHASE == "again":
    STEPS = [start_vr, y_offered, y_recovered, y_quit, y_dont_save]
else:
    STEPS = [start_vr, x_design, x_pause, x_paused, x_back, x_exiting]
h.run("quest_exit", STEPS, paced_by="state")
