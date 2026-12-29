# SPDX-License-Identifier: LGPL-2.1-or-later
"""Depth of field and the turntable in the window, with real input (track F2, docs/fission180/render.md).

F  Scene Settings > Depth of Field: a point clicked on the design is in focus, F-Number typed; OK; Undo.
T  RENDER > Turntable: the time is said before it starts; Video changes the file's name and the rows; 4
   pictures of 160 x 120 go into a folder; the window shows the design turning; the same folder again
   is asked about; Stop leaves nothing; Esc while the time is measured leaves no program.

Where no renderer is there: "skipped"."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import render_steps as parts
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws

NAME = "TurnBracket"
FOLDER = tempfile.mkdtemp(prefix="fission180-turntable-scenario-")
keep = {}


def rp():
    from fission180 import render_panels

    return render_panels


def panel():
    return rp().current_panel()


def field(name):
    return panel().form.findChild(QtWidgets.QWidget, rp().PREFIX + name)


def scene():
    return parts.render().scene_settings(App.ActiveDocument)


def waits(step, done, what):
    step.done, step.done_what, step.timeout_s = done, what, 180
    return step


def window():
    for widget in h.top_widgets():
        if widget.objectName() == "Fission180RenderTurntable" and widget.isVisible():
            return widget
    return None


def closed():
    return panel() is None


# -- F ------------------------------------------------------------------------------------------------
def scene_open():
    parts.render().change_scene(App.ActiveDocument, {"ground": False})
    App.ActiveDocument.clearUndos()
    h.view().viewIsometric()
    h.fit(iso=False)
    h.ribbon("Scene Settings")


def pick():
    h.check("off: everything is sharp", "sharp" in field("focus").text() and not field("f_number").isEnabled())
    field("blur").click()
    h.check("on: the design's middle", "middle" in field("focus").text(), field("focus").text())
    body = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"][0]
    keep["point"] = tuple(body.Shape.Vertexes[0].Point)
    Gui.Selection.addSelection(App.ActiveDocument.Name, body.Name, "", *keep["point"])


def picked():
    p = panel()
    return p is not None and len(p.values["focus"]) == 3


def f_number():
    bl.type_into(field("f_number"), "2.8\t")
    h.shot("scene settings, depth of field")
    h.task_button("OK")


def focus_kept():
    now = scene()
    near = max(abs(a - b) for a, b in zip(now["focus"], keep["point"])) < 0.01
    h.check("the design keeps focus and f-number", now["blur"] and near and now["f_number"] == 2.8, now["focus"])
    st.undo()


# -- T ------------------------------------------------------------------------------------------------
def table_open():
    Gui.runCommand("Fission180_RenderTurntable")


def measured():
    p = panel()
    return p is not None and getattr(p, "measured", None) and "About" in p.time.text()


def small():
    h.check("the time is said before", "36 pictures" in panel().time.text(), panel().time.text())
    bl.choose(field("size"), "Custom")
    if field("lock").isChecked():
        field("lock").click()
    bl.type_into(field("width"), "160\t")
    bl.type_into(field("height"), "120\t")
    bl.choose(field("quality"), "Draft")
    bl.type_into(field("count"), "4\t")
    path = os.path.join(FOLDER, "round")
    bl.type_into(field("path"), path)
    bl.choose(field("kind"), "Video (MP4)")
    h.check("a video has a length, no number of pictures", field("seconds").isVisible() and not field("count").isVisible())
    h.check("its file ends in .mp4", field("path").text() == path + ".mp4", field("path").text())
    bl.choose(field("kind"), "Pictures (PNG)")
    h.check("pictures go into a folder", field("path").text() == path, field("path").text())


def make():
    h.shot("turntable dialog")
    h.check("the time of four pictures", "4 pictures" in panel().time.text(), panel().time.text())
    h.task_button("OK")
    p = panel()
    h.check("it is being made", p is not None and p.job is not None)


def turning():
    shown = window()
    names = sorted(os.listdir(os.path.join(FOLDER, "round")))
    h.check("four pictures", names == ["frame_%05d.png" % n for n in (1, 2, 3, 4)], names)
    h.check("the window has all four", len(shown.frames) == 4 and shown.turning.isActive())
    h.check("no program left", not parts.renderers(), parts.renderers())
    h.shot("turntable window")
    shown.close()


def again():
    h.task_button("OK") if panel() else None
    table_open()


def same_folder():
    bl.type_into(field("path"), os.path.join(FOLDER, "round"))
    bl.type_into(field("count"), "200\t")
    bl.choose(field("quality"), "Final")
    h.task_button("OK")
    h.check("the folder has a turntable already: it asks", "already" in panel().message.text(), panel().message.text())
    h.task_button("OK")


def runs():
    return panel() is not None and panel().job is not None and len(parts.renderers()) == 1


def stop():
    st.click_widget(field("stop"))
    h.check("Stop: it says so, the dialog stays", "Stopped" in panel().message.text(), panel().message.text())
    # (the dialog does not wait for the program it stops; a new measuring of the time may run by then)
    h.wait_for(lambda: not [j for j in parts.render()._LIVE if j.finished], "the stopped turntable to be gone")
    names = os.listdir(FOLDER)
    h.check("the pictures from before are there, nothing else", names == ["round"] and len(os.listdir(os.path.join(FOLDER, "round"))) == 4, names)
    bl.type_into(field("width"), "900\t")


def measuring():
    return panel() is not None and panel().timing is not None


def escape():
    h.press(QtCore.Qt.Key_Escape)


def left_nothing():
    """The dialog does not wait for the program it stops: it is gone a moment later."""
    return closed() and not parts.renderers() and not parts.render()._LIVE


def end():
    import shutil

    h.check("Esc: no program, no job", not parts.renderers() and not parts.render()._LIVE)
    shutil.rmtree(FOLDER, ignore_errors=True)
    h.expect_no_errors("the turntable")


def skipped():
    h.note("skipped", "render_turntable: skipped, there is no renderer: %s" % parts.render().problem())


steps = [st.new_bracket(NAME)] + ws.leg("menu_render", lambda: ws.menu("render"), "render")
if parts.render().problem() is None:
    steps += [
        waits(scene_open, lambda: panel() is not None, "Scene Settings"),
        waits(pick, picked, "the clicked point in focus"),
        waits(f_number, closed, "Scene Settings closed"),
        waits(focus_kept, lambda: not scene()["blur"], "undone"),
        waits(table_open, measured, "the time measured"),
        waits(small, lambda: measured() and "4 pictures" in panel().time.text(), "the time measured again"),
        waits(make, lambda: window() is not None and closed(), "the window with the design turning"),
        waits(turning, lambda: window() is None, "the window closed"),
        waits(again, lambda: panel() is not None, "the dialog again"),
        waits(same_folder, runs, "the renderer runs"),
        waits(stop, measuring, "the time is being measured"),
        waits(escape, left_nothing, "Esc closed the dialog, nothing of it runs"),
        end,
    ]
else:
    steps += [skipped]

h.run("render_turntable", steps, paced_by="state")
