# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RENDER workspace in the window, with real input (track F, docs/fission180/render.md).

A bracket (an L with holes: no symmetry that would hide a mirrored or turned picture) and a second
design.

W  The workspace menu's Render: its tab alone, no timeline, no design keys; Design and back.
S  Scene Settings: the small picture appears; Environment, Brightness and Background changed with
   the mouse and the keys, a new small picture; OK; Undo gives the old light back, Redo the new.
   Cancel after a change leaves the design as it was.
P  Render: 480 x 360, Draft, transparent, a file: the bar moves, OK is greyed, the picture's window
   opens, the file is there. The outline of the body in it is the outline the 3D view draws
   (FreeCAD's own picture of the view, same size), in perspective and in orthographic.
R  The same file again: the dialog says there is one, a second OK replaces it.
X  Stop in the middle of a big picture: no file, no program left, the dialog stays; then Esc in the
   middle of one: the dialog is gone, no file, no program.
T  Another design's tab while a picture is made: the dialog goes, the picture is finished.
O  The same, and Render is opened for the other design meanwhile: that dialog is about its own
   design, and its Esc leaves the first picture alone. Then a picture of the other design, which is
   closed while it is made: the picture is finished and shown, no program and no folder is left.
N  Without a renderer (its places are empty): Render and Scene Settings are greyed, and say why.

Where no renderer is there, W and N run and the rest says "skipped"."""

import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import render_steps as parts
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws

NAME = "RenderBracket"
OTHER = "RenderOther"
SIZE = (480, 360)
FOLDER = tempfile.mkdtemp(prefix="fission180-render-scenario-")
keep = {}


def rp():
    from fission180 import render_panels

    return render_panels


def rm():
    from fission180 import render

    return render


def panel(kind=None):
    return rp().current_panel(kind)


def field(name):
    return panel().form.findChild(QtWidgets.QWidget, rp().PREFIX + name)


def live():
    """Pictures being made, and renderer programs of this Fission 180 that run."""
    render = rm()
    jobs = [j for j in render._LIVE if not j.preview]
    return jobs, renderers()


def renderers():
    """The renderers this program started and that still run (Linux's list of processes)."""
    found = []
    mine = str(os.getpid())
    for pid in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if not pid.isdigit():
            continue
        try:
            with open("/proc/%s/stat" % pid) as handle:
                stat = handle.read()
            name, rest = stat[stat.index("(") + 1 : stat.rindex(")")], stat[stat.rindex(")") + 2 :]
            if name == "cycles" and rest.split()[1] == mine and rest.split()[0] != "Z":
                found.append(int(pid))
        except (OSError, ValueError):
            pass
    return found


def window():
    """The finished picture's window, when it shows."""
    for widget in h.top_widgets():
        if widget.objectName() == "Fission180RenderPicture" and widget.isVisible():
            return widget
    return None


# -- the designs ----------------------------------------------------------------------------------
def other_design():
    doc = App.newDocument(OTHER)
    st.block(doc, "Block", (30, 20, 10), (0, 0, 0))
    doc.recompute()
    h.fit()


# -- S: Scene Settings ----------------------------------------------------------------------------
def scene_open():
    h.ribbon("Scene Settings")


scene_open.done = parts.no_picture
scene_open.done_what = "Scene Settings, no picture made by itself"
scene_first = parts.generate()


def first_there():
    """The first small picture is there. Until then: what the "Fission 180 is working" line would say."""
    from fission180 import busy

    p = panel()
    if p is not None and p.job is not None:
        keep.setdefault("said", []).append((p.preview_words.text(), busy.jobs(), len(busy._asides)))
    return p is not None and p.shown is not None


scene_first.done = first_there
scene_first.done_what = "Scene Settings with its small picture"


def scene_change():
    p = panel()
    said_while = keep.get("said", [])
    h.check("while it was made the dialog alone said so, not the working line too",
            said_while and all(words and not jobs and not beside for words, jobs, beside in said_while),
            said_while[:3])  # fmt: skip
    keep["first"] = p.picture.pixmap().toImage()
    h.check("the small picture has a size", keep["first"].width() > 100, keep["first"].width())
    h.shot("scene settings")
    bl.choose(field("environment"), "Evening Sun")
    bl.type_into(field("brightness"), "150\t")
    bl.choose(field("background"), "Environment")
    h.check("a background from the environment greys Color", not field("color").isEnabled())
    h.check("Focal Length is for a perspective camera", not field("focal_length").isEnabled())


def scene_changed():
    p = panel()
    return p is not None and p.job is None and p.shown is not None and '"evening"' in p.shown


scene_change.done = parts.out_of_date
scene_change.done_what = "the small picture is out of date"


def scene_given_up():
    """Generate Preview, then Stop: nothing goes on, the dialog did not wait."""
    parts.generate()()
    job = panel().job
    QtTest.QTest.mouseClick(panel().generate, QtCore.Qt.LeftButton)
    h.check("Stop: it is given up at once", job.finished and panel().job is None and panel().generate.text() == "Generate Preview")


scene_given_up.done = lambda: parts.out_of_date() and not parts.render()._LIVE
scene_given_up.done_what = "given up, nothing left of it"
scene_new = parts.generate()
scene_new.done = scene_changed
scene_new.done_what = "a small picture with the new light"


def scene_ok():
    now = panel().picture.pixmap().toImage()
    h.check("the small picture changed", now != keep["first"])
    h.shot("scene settings, evening")
    h.task_button("OK")


scene_ok.done = lambda: panel() is None
scene_ok.done_what = "Scene Settings closed"


def said(key):
    return rm().scene_settings(App.ActiveDocument)[key]


def scene_kept():
    h.check("the design has the new light", (said("environment"), said("brightness")) == ("evening", 150.0),
            (said("environment"), said("brightness")))  # fmt: skip
    st.undo()


scene_kept.done = lambda: said("environment") != "evening"
scene_kept.done_what = "Undo gives the old light back"


def scene_undone():
    h.check("one Undo took back all of it", said("brightness") == 100.0, said("brightness"))
    st.redo()


scene_undone.done = lambda: said("environment") == "evening"
scene_undone.done_what = "Redo gives the new light"


def scene_cancel():
    bl.choose(field("environment"), "Dark Studio")
    h.task_button("Cancel")


scene_cancel.done = lambda: panel() is None
scene_cancel.done_what = "Scene Settings closed by Cancel"


def scene_as_it_was():
    h.check("Cancel changed nothing", said("environment") == "evening", said("environment"))
    h.expect_no_errors("Scene Settings")
    rm().change_scene(App.ActiveDocument, {"environment": "studio", "brightness": 100.0, "ground": False})


# -- P: a picture ---------------------------------------------------------------------------------
def camera(kind, view):
    def set_camera():
        h.view().setCameraType(kind)
        getattr(h.view(), view)()
        h.fit(iso=False)

    set_camera.__name__ = "camera_%s" % kind.lower()
    return set_camera


def render_open():
    h.ribbon("Render")


render_open.done = lambda: panel() is not None and type(panel()).__name__ == "RenderPanel"
render_open.done_what = "the Render dialog"


def fill(path, size=SIZE, quality="Draft", clear=True):
    """The dialog's fields, typed."""
    bl.choose(field("size"), "Custom")
    if field("lock").isChecked():
        field("lock").click()
    bl.type_into(field("width"), "%d\t" % size[0])
    bl.type_into(field("height"), "%d\t" % size[1])
    bl.choose(field("quality"), quality)
    if field("transparent").isChecked() != clear:
        field("transparent").click()
    bl.type_into(field("path"), path)
    p = panel()
    h.check("the size typed", (p.width.value(), p.height.value()) == tuple(size),
            (p.width.value(), p.height.value()))  # fmt: skip


def ok_button():
    from fission180 import taskui

    return taskui.dialog_button("accept", enabled_only=False)


def picture_steps(kind, view, name):
    """Render the view as it is; compare the outline with the 3D view's own picture."""
    path = os.path.join(FOLDER, name + ".png")

    def go():
        fill(path)
        h.shot("render dialog")
        h.task_button("OK")
        p = panel()
        h.check("a picture is being made", p is not None and p.job is not None)
        if p is not None and p.job is not None:
            h.check("its bar and Stop show", p.working.isVisible() and p.stop_button.isEnabled())
            h.check("OK is greyed meanwhile", not ok_button().isEnabled())
            h.check("the fields too", not p.width.isEnabled())

    go.__name__ = "render_%s" % name
    go.done = lambda: window() is not None and panel() is None
    go.done_what = "the picture's window, the dialog closed"
    go.timeout_s = 300

    def look():
        shown = window()
        h.check("the window shows the picture", shown is not None and shown.path == path)
        h.shot("picture %s" % name)
        h.check("the file is there", os.path.isfile(path))
        h.check("no half file", not os.path.exists(path + ".part"))
        h.check("no program left", live() == ([], []), live())
        compare(path, kind)
        for button in shown.findChildren(QtWidgets.QPushButton):
            if button.text() == "Close":
                button.click()

    look.__name__ = "look_%s" % name
    look.done = lambda: window() is None
    look.done_what = "the picture's window closed"
    return [camera(kind, view), render_open, go, look]


def mask(path):
    """The body's pixels of a picture with an open background (alpha), as a numpy array."""
    import numpy as np
    from PySide import QtGui

    image = QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGBA8888)
    data = np.frombuffer(image.constBits(), dtype=np.uint8)
    data = data.reshape(image.height(), image.bytesPerLine())[:, : 4 * image.width()]
    return data.reshape(image.height(), image.width(), 4)[..., 3].astype(float) / 255.0


def compare(path, kind):
    """The outline: the body in the picture against the body in FreeCAD's picture of the view."""
    drawn = os.path.join(FOLDER, "view.png")
    modes = {}
    for obj in App.ActiveDocument.Objects:  # (no edge lines: they are drawn a pixel outside)
        view = getattr(obj, "ViewObject", None)
        if view is not None and "Shaded" in getattr(view, "listDisplayModes", list)():
            modes[obj.Name] = view.DisplayMode
            view.DisplayMode = "Shaded"
    try:
        h.view().saveImage(drawn, SIZE[0], SIZE[1], "Transparent")
    finally:
        for name, mode in modes.items():
            App.ActiveDocument.getObject(name).ViewObject.DisplayMode = mode
    mine, theirs = mask(path) > 0.5, mask(drawn) > 0.5
    both, either = float((mine & theirs).sum()), float((mine | theirs).sum())
    h.note("outline", "%s: %d and %d pixels, overlap %.4f"
           % (kind, mine.sum(), theirs.sum(), both / max(1.0, either)))  # fmt: skip
    h.check("the body stands where the 3D view shows it (%s)" % kind,
            theirs.sum() > 10000 and both / max(1.0, either) > 0.985, both / max(1.0, either))  # fmt: skip


# -- R: a file that is there -----------------------------------------------------------------------
def again():
    keep["path"] = os.path.join(FOLDER, "Orthographic.png")
    keep["stamp"] = os.stat(keep["path"]).st_mtime_ns
    fill(keep["path"])
    h.task_button("OK")
    p = panel()
    h.check("nothing is made yet", p is not None and p.job is None)
    h.check("the dialog says so", "already" in p.message.text(), p.message.text())
    h.task_button("OK")


again.done = lambda: window() is not None and panel() is None
again.done_what = "the second OK made the picture"


def replaced():
    h.check("the file is a new one", os.stat(keep["path"]).st_mtime_ns != keep["stamp"])
    window().close()


replaced.done = lambda: window() is None
replaced.done_what = "the picture's window closed"


# -- X: Stop, Esc -----------------------------------------------------------------------------------
def big():
    keep["path"] = os.path.join(FOLDER, "big.png")
    fill(keep["path"], (3000, 2250), "Final")
    h.task_button("OK")


big.done = lambda: panel() is not None and panel().job is not None and len(live()[1]) == 1
big.done_what = "the renderer runs"


def stop():
    st.click_widget(field("stop"))
    p = panel()
    h.check("Stop: no picture, the dialog stays", p is not None and p.job is None)
    h.check("... it says so", "Stopped" in p.message.text(), p.message.text())
    h.check("... no file", not os.path.exists(keep["path"]) and not os.path.exists(keep["path"] + ".part"))
    h.check("... OK again", ok_button().isEnabled())
    h.check("... the fields again", field("quality").isEnabled())
    h.task_button("OK")  # (at once, the same name: the stopped one is no picture being made)
    h.check("... OK makes it again", panel().job is not None, panel().message.text())


stop.done = lambda: big.done() and len(live()[0]) == 1
stop.done_what = "one renderer runs again, the stopped one is gone"


def escape():
    h.press(QtCore.Qt.Key_Escape)


escape.done = lambda: panel() is None and live() == ([], [])
escape.done_what = "Esc closed the dialog, no program is left"


def escaped():
    h.check("Esc: no file", not os.path.exists(keep["path"]))
    h.check("... no program", live() == ([], []), live())
    h.expect_no_errors("Stop and Esc")


# -- T: another design ----------------------------------------------------------------------------
def leave_running():
    keep["path"] = os.path.join(FOLDER, "left.png")
    fill(keep["path"], (600, 460), "Standard")
    h.task_button("OK")


leave_running.done = big.done
leave_running.done_what = big.done_what


def other_tab():
    ws.tab(OTHER)


other_tab.done = lambda: window() is not None
other_tab.done_what = "the picture is finished, whatever design shows"


def finished_behind():
    h.check("the other design shows Design", ws.where() == "design", ws.where())
    h.check("no dialog", panel() is None)
    h.check("the picture was finished", os.path.isfile(keep["path"]) and window().path == keep["path"])
    window().close()
    ws.tab(NAME)


finished_behind.done = lambda: ws.where() == "render"
finished_behind.done_what = "the design is in Render again"


# -- O: a second design's dialog, a design closed ----------------------------------------------------
def long_one():
    keep["path"] = os.path.join(FOLDER, "long %s.png" % App.ActiveDocument.Name)
    # (not bigger: the renderer gives way to every other program, and on a busy computer 900 x 700 took over 300 s)
    fill(keep["path"], (600, 460), "Standard")
    h.task_button("OK")


def dialog_of_its_own():
    p = panel()
    h.check("the other design's dialog is its own", p.job is None and OTHER in field("path").text(),
            (p.job is None, field("path").text()))  # fmt: skip
    h.check("... and can be used", ok_button().isEnabled() and field("quality").isEnabled())
    h.press(QtCore.Qt.Key_Escape)


dialog_of_its_own.done = lambda: window() is not None and panel() is None
dialog_of_its_own.done_what = "the first design's picture is finished all the same"


def first_is_whole():
    h.check("it is the first design's", window().path == keep["path"] and os.path.isfile(keep["path"]))
    window().close()


first_is_whole.done = lambda: window() is None
first_is_whole.done_what = "the picture's window closed"


def close_it():
    keep["folder"] = live()[0][0].folder
    App.closeDocument(OTHER)


close_it.done = lambda: window() is not None
close_it.done_what = "the closed design's picture is shown"


def closed_whole():
    h.check("the closed design's picture is there", os.path.isfile(keep["path"]) and window().path == keep["path"], window().path)  # fmt: skip
    h.check("... no program, no folder", live() == ([], []) and not os.path.exists(keep["folder"]), live())
    window().close()
    ws.tab(NAME)


closed_whole.done = lambda: window() is None and ws.where() == "render"
closed_whole.done_what = "the first design is in Render again"


# -- N: no renderer --------------------------------------------------------------------------------
def big_buttons():
    found = {}
    for button in h.ribbon_buttons():
        name = button.objectName().replace("Fission180Big_", "")
        if name in ("Render", "Scene_Settings", "Appearance") and button.isVisible():
            found[name] = button.isEnabled()
    return found


def no_renderer():
    keep["places"] = rm().places
    rm().places = lambda: []


no_renderer.done = lambda: big_buttons() == {"Render": False, "Scene_Settings": False, "Appearance": True}
no_renderer.done_what = "Render and Scene Settings greyed"


def says_why():
    from fission180 import render_ui, search_core

    reason = search_core.why_never("Fission180_RenderPicture")
    h.check("it says why", "no renderer" in reason and os.path.dirname(rm().user_folder()) in reason, reason)
    h.check("the commands are off", not render_ui.RenderCommand().IsActive())
    h.shot("no renderer")
    rm().places = keep["places"]


if rm().program() is None:
    says_why.done = lambda: True
else:
    says_why.done = lambda: big_buttons() == {"Render": True, "Scene_Settings": True, "Appearance": True}
    says_why.done_what = "a renderer that is there again is taken"


def end():
    import shutil

    shutil.rmtree(FOLDER, ignore_errors=True)
    h.expect_no_errors("the RENDER workspace")


def skipped():
    h.note("skipped", "render_workspace: the pictures are skipped, there is no renderer: %s"
           % rm().problem())  # fmt: skip


def other_front():
    ws.tab(OTHER)


other_front.done = lambda: panel() is None and App.ActiveDocument.Name == OTHER
other_front.done_what = "the other design in front, no dialog"
long_one.done = leave_running.done
long_one.done_what = leave_running.done_what


for slow in (scene_open, scene_first, scene_change, scene_given_up, scene_new, again, big, stop, leave_running, other_tab, long_one,
             dialog_of_its_own, close_it):  # fmt: skip
    slow.timeout_s = 300  # (a picture: a busy machine without a graphics card)

steps = [other_design, st.new_bracket(NAME)]
steps += ws.leg("menu_render", lambda: ws.menu("render"), "render")
steps += ws.leg("menu_design", lambda: ws.menu("design"), "design")
steps += ws.leg("menu_render_again", lambda: ws.menu("render"), "render")
if rm().problem() is None:
    steps += [scene_open, scene_first, scene_change, scene_given_up, scene_new, scene_ok, scene_kept, scene_undone]
    steps += [scene_open, scene_cancel, scene_as_it_was]
    steps += picture_steps("Perspective", "viewIsometric", "Perspective")
    steps += picture_steps("Orthographic", "viewIsometric", "Orthographic")
    steps += [render_open, again, replaced, render_open, big, stop, escape, escaped]
    steps += [render_open, leave_running, other_tab, finished_behind]
    steps += [render_open, long_one, other_front]
    steps += ws.leg("menu_render_other", lambda: ws.menu("render"), "render")
    steps += [render_open, dialog_of_its_own, first_is_whole]
    steps += [render_open, long_one, close_it, closed_whole]
else:
    steps += [skipped]
steps += [no_renderer, says_why]
steps += ws.leg("menu_design_last", lambda: ws.menu("design"), "design")
steps += [end]

h.run("render_workspace", steps, paced_by="state")
