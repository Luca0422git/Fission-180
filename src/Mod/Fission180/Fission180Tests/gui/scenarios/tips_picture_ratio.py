# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltip pictures in the screen's own pixels (known issue: they looked a little soft above
100 % display scaling, drawn at 320 x 200 and enlarged by Qt as it painted).

The real pointer is kept on a ribbon button (SOLID > MODIFY > Fillet) until its expanded
tooltip shows; its picture must be in the pixels of the screen it shows on, marked with the
screen's device pixel ratio, and still 320 x 200 in size:

1. Here (the tests' screen, 100 %): 320 x 200 pixels, ratio 1.
2. FreeCAD started again with QT_SCALE_FACTOR=2 (as Windows' 200 % display scaling) and a copy
   of this profile (FreeCAD takes a scale only when it starts): 640 x 400 pixels, ratio 2, the
   picture file's own pixels (the files are made at 640 x 400: sharp, not enlarged), the
   picture's label still 320 x 200. That FreeCAD runs this file too (FISSION180_TIPS_RATIO=2);
   its checks come back here.

Both times the card is as tall as its contents: its words below the picture, all inside it
(at 200 % on this 1920 x 1200 screen, 960 x 600 points, Qt's adjustSize() kept the card to
2/3 of the screen's height and its words were drawn over the picture).
"""

import json
import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from Fission180Tests.gui import harness as h

TOOLTIPS = "User parameter:BaseApp/Preferences/Mod/Fission180/Tooltips"
CHILD = os.environ.get("FISSION180_TIPS_RATIO", "")  # "2" in the FreeCAD started again
RATIO = float(CHILD or 1)
NAME = "tips_picture_ratio_child" if CHILD else "tips_picture_ratio"
HERE = os.path.dirname(os.path.abspath(__file__))
s = {}


def tips_ui():
    from fission180 import tips_ui as module

    return module


def target():
    """The Fillet button, else (a narrow window) the first ribbon button whose tooltip has a
    picture."""
    from fission180 import tips

    found = None
    for button in h.ribbon_buttons():
        entry = getattr(button, "_sf_tip_entry", None)
        tip = tips.for_entry(entry) if entry else None
        if not (tip and tip.get("picture_path")):
            continue
        if button.objectName() == "Fission180Big_Fillet":
            return button
        found = found or button
    return found


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    App.ParamGet(TOOLTIPS).SetBool("Expanded", True)
    App.ParamGet(TOOLTIPS).SetInt("DelayMs", 200)
    App.newDocument("TipsRatio")
    from fission180 import commands

    commands.ensure_body()
    h.fit()
    from Fission180Tests.gui import insert_steps as i

    i.ribbon_tab("SOLID")


def hover():
    button = target()
    s["button"] = button
    h.check("[%g] a ribbon button with a tooltip picture" % RATIO, button is not None)
    if button is not None:
        h.pointer_to(button, button.rect().center(), fresh=True)


hover.done = lambda: tips_ui().state()["mode"] == "expanded"
hover.done_what = "the expanded tooltip"


def picture():
    from fission180 import tips

    card = tips_ui().card()
    label = card.picture
    pixmap = label.pixmap()
    want = (int(round(tips.PICTURE_SIZE[0] * RATIO)), int(round(tips.PICTURE_SIZE[1] * RATIO)))
    got = (pixmap.width(), pixmap.height())
    centre = s["button"].mapToGlobal(s["button"].rect().center())
    screen = QtGui.QGuiApplication.screenAt(centre) or QtGui.QGuiApplication.primaryScreen()
    h.check("[%g] the screen's device pixel ratio is %g" % (RATIO, RATIO),
            abs(screen.devicePixelRatio() - RATIO) < 0.01, screen.devicePixelRatio())
    h.check("[%g] the picture is %d x %d pixels" % ((RATIO,) + want), got == want, got)
    h.check("[%g] ... marked with ratio %g" % (RATIO, RATIO),
            abs(pixmap.devicePixelRatio() - RATIO) < 0.01, pixmap.devicePixelRatio())
    if RATIO == 2:
        # sharp: the file's own pixels (made at 640 x 400), not a smaller picture enlarged
        path = ((card.info or {}).get("tip") or {}).get("picture_path", "")
        image = QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGB32)
        shown = pixmap.toImage().convertToFormat(QtGui.QImage.Format_RGB32)
        same = image.size() == shown.size() and all(
            image.pixel(x, y) == shown.pixel(x, y)
            for x in range(3, image.width(), 37)
            for y in range(3, image.height(), 29)
        )
        h.check("[2] ... the picture file's own pixels (made at 640 x 400, not enlarged)", same,
                (os.path.basename(path), image.width(), image.height()))
    h.check("[%g] ... and shows 320 x 200 in size" % RATIO,
            (label.width(), label.height()) == tuple(tips.PICTURE_SIZE), (label.width(), label.height()))
    # the card as tall as its contents (at 200 % on this 1200-pixel screen Qt's adjustSize()
    # kept it to 400 of its 500 points: its words were drawn over the picture)
    words = [w for w in (card.summary, card.what, card.steps_title, card.steps, card.hints, card.note)
             if w.isVisible()]
    h.check("[%g] the card shows its words" % RATIO, bool(words))
    if words:
        first = min(words, key=lambda w: w.geometry().top())
        last = max(words, key=lambda w: w.geometry().bottom())
        h.check("[%g] ... below the picture, not over it" % RATIO,
                first.geometry().top() > label.geometry().bottom(),
                (first.objectName(), first.geometry().top(), label.geometry().bottom()))
        h.check("[%g] ... all of them inside the card" % RATIO,
                last.geometry().bottom() < card.height(), (last.objectName(), last.geometry().bottom(), card.height()))
    h.shot("expanded-%g" % RATIO)


def leave():
    h.pointer_to(Gui.getMainWindow(), QtCore.QPoint(5, Gui.getMainWindow().height() - 5), fresh=True)


leave.done = lambda: tips_ui().state()["mode"] == ""
leave.done_what = "the tooltip to close"


# -- the FreeCAD started again at 200 % ---------------------------------------------------------
def _freecad():
    """The FreeCAD (or Fission 180) program this one is."""
    names = ("Fission180", "fission180", "FreeCAD", "freecad")
    folders = []
    if os.environ.get("PREFIX"):
        folders.append(os.path.join(os.environ["PREFIX"], "bin"))  # the AppImage's own
    folders.append(os.path.join(App.getHomePath(), "bin"))
    for folder in folders:
        for name in names:
            path = os.path.join(folder, name)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def start_200():
    program = _freecad()
    h.check("the FreeCAD program is found", program is not None, App.getHomePath())
    if program is None:
        return
    App.saveParameter()
    profile = os.environ.get("FREECAD_USER_HOME") or os.path.dirname(App.getUserAppDataDir().rstrip("/"))
    copy = tempfile.mkdtemp(prefix="tips-ratio-")
    shutil.copytree(profile, copy, dirs_exist_ok=True)
    out = os.environ.get("FISSION180_SMOKE_OUT") or tempfile.gettempdir()
    result = os.path.join(out, "tips_picture_ratio_child-result.json")
    if os.path.exists(result):
        os.remove(result)
    env = QtCore.QProcessEnvironment.systemEnvironment()
    env.remove("FISSION180_SET_QT_SCALE")
    env.insert("QT_SCALE_FACTOR", "2")
    env.insert("FISSION180_TIPS_RATIO", "2")
    env.insert("FREECAD_USER_HOME", copy)
    env.insert("FISSION180_SCENARIO", "tips_picture_ratio_child")
    env.insert("FISSION180_SCENARIO_FILE", os.path.abspath(__file__))
    env.insert("FISSION180_SMOKE_OUT", out)
    process = QtCore.QProcess()
    process.setProcessEnvironment(env)
    process.setProcessChannelMode(QtCore.QProcess.MergedChannels)
    process.setStandardOutputFile(os.path.join(out, "scenario-tips_picture_ratio_child.log"))
    process.start(program, [os.path.join(os.path.dirname(HERE), "scenario_launcher.py")])
    s["child"] = {"process": process, "result": result, "profile": copy}


start_200.done = lambda: "child" not in s or s["child"]["process"].state() == QtCore.QProcess.NotRunning
start_200.done_what = "FreeCAD at 200 % to finish its checks"
start_200.timeout_s = 600


def report_200():
    job = s.get("child")
    if job is None:
        return
    try:
        with open(job["result"], "r", encoding="utf-8") as handle:
            result = json.load(handle)
    except (OSError, ValueError) as exc:
        h.check("FreeCAD at 200 % started and gave its result", False,
                "%s (log: scenario-tips_picture_ratio_child.log)" % exc)
        result = None
    if result is not None:
        h.check("FreeCAD at 200 % finished", bool(result.get("finished")))
        for item in result.get("checks", []):
            h.check(item.get("name"), item.get("ok"), item.get("detail", ""))
    shutil.rmtree(job["profile"], ignore_errors=True)


steps = [setup, hover, picture, leave]
if not CHILD:
    steps += [start_200, report_200]
h.run(NAME, steps, paced_by="state")
