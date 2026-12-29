# SPDX-License-Identifier: LGPL-2.1-or-later
"""The design changes under the RENDER workspace's pictures, with real input (track F2).

S  Scene Settings open, a body hidden: the small picture says it is out of date, the next loses it; shown: it is back.
C  A Section Analysis that shows cuts the picture in the 3D view; hidden again, the bodies are whole.
Z  Ctrl+Z while Render makes a picture: the dialog goes, the picture is finished and shown, the design's
   last step is still there.

Where no renderer is there: "skipped"."""

import os
import tempfile

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import render_steps as parts
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws

NAME = "Changing"
FOLDER = tempfile.mkdtemp(prefix="fission180-changes-scenario-")
keep = {}


def rp():
    from fission180 import render_panels

    return render_panels


def panel():
    return rp().current_panel()


def waits(step, done, what):
    step.done, step.done_what, step.timeout_s = done, what, 180
    return step


def rests():
    p = panel()
    return p is not None and p.job is None and p.shown == p._key(parts.render().camera_of_view(h.view()))


def red(pixels=None):
    """The share of red pixels in the small picture (or in these pixels)."""
    import numpy as np
    from PySide import QtGui

    if pixels is None:
        image = panel().picture.pixmap().toImage().convertToFormat(QtGui.QImage.Format_RGBA8888)
        data = np.frombuffer(image.constBits(), dtype=np.uint8)
        pixels = data.reshape(image.height(), image.bytesPerLine())[:, : 4 * image.width()].reshape(image.height(), -1, 4)
    p = pixels.astype(int)
    return float(((p[..., 0] > 2 * p[..., 1]) & (p[..., 0] > 60)).mean())


def make():
    from fission180 import appearance

    doc = App.newDocument(NAME)
    st.block(doc, "Plate", (60, 40, 8), (0, 0, 0))
    st.block(doc, "Post", (20, 20, 30), (20, 10, 8))
    doc.recompute()
    keep["post"] = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]
    appearance.set_body(keep["post"], appearance.custom((0.8, 0.05, 0.05), 0.2, 0.0))
    parts.render().change_scene(doc, {"ground": False})
    h.view().viewIsometric()
    h.fit(iso=False)


def scene_open():
    h.ribbon("Scene Settings")


def shown(on):
    from fission180 import bodies

    bodies.set_shown(keep["post"], on)


def hide():
    keep["red"] = red()
    h.check("the red post is in the small picture", keep["red"] > 0.02, keep["red"])
    shown(False)


def gone():
    return rests() and red() < 0.001


def show():
    shown(True)


def back():
    return rests() and abs(red() - keep["red"]) < 0.01


def cancel():
    h.task_button("Cancel")


# -- C ----------------------------------------------------------------------------------------------
def canvas():
    from fission180 import render_canvas

    return render_canvas.canvas()


def ready():
    c = canvas()
    return c is not None and c.current and c.live.paths >= 4


def canvas_on():
    h.ribbon("In-canvas Render")


def section():
    from fission180 import section as sections

    keep["whole"] = red(canvas().live.pixels)
    plane = [o for o in App.ActiveDocument.Objects if o.TypeId == "App::Plane" and "YZ" in o.Name][0]
    keep["section"] = sections.make(App.ActiveDocument, (plane, ""), {"distance": 30.0})
    App.ActiveDocument.recompute()


def is_cut():
    return ready() and parts.render().shown_cuts(App.ActiveDocument) and red(canvas().live.pixels) < 0.9 * keep["whole"]


def section_gone():
    h.shot("in-canvas render, cut")
    keep["section"].Visibility = False


def whole():
    return ready() and abs(red(canvas().live.pixels) - keep["whole"]) < 0.005


def canvas_off():
    h.ribbon("In-canvas Render")


# -- Z ----------------------------------------------------------------------------------------------
def render_open():
    keep["steps"] = App.ActiveDocument.UndoCount
    h.ribbon("Render")


def field(name):
    from PySide import QtWidgets

    return panel().form.findChild(QtWidgets.QWidget, rp().PREFIX + name)


def start():
    keep["path"] = os.path.join(FOLDER, "kept.jpg")
    bl.choose(field("size"), "Custom")
    if field("lock").isChecked():
        field("lock").click()
    bl.type_into(field("width"), "900\t")
    bl.type_into(field("height"), "700\t")
    bl.choose(field("quality"), "Standard")
    bl.type_into(field("path"), keep["path"])
    h.task_button("OK")


def runs():
    return panel() is not None and panel().job is not None and len(parts.renderers()) == 1


def ctrl_z():
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def picture():
    for widget in h.top_widgets():
        if widget.objectName() == "Fission180RenderPicture" and widget.isVisible():
            return widget
    return None


def finished():
    h.check("the dialog went", panel() is None)
    h.check("the picture is there, whole", os.path.isfile(keep["path"]) and picture().path == keep["path"])
    h.check("nothing of the design was undone", App.ActiveDocument.UndoCount == keep["steps"], (App.ActiveDocument.UndoCount, keep["steps"]))
    picture().close()


def end():
    import shutil

    h.check("no program, no job", not parts.renderers() and not parts.render()._LIVE)
    shutil.rmtree(FOLDER, ignore_errors=True)
    h.expect_no_errors("changes under a picture")


def skipped():
    h.note("skipped", "render_changes: skipped, there is no renderer: %s" % parts.render().problem())


steps = [make] + ws.leg("menu_render", lambda: ws.menu("render"), "render")
if parts.render().problem() is None:
    steps += [
        waits(scene_open, parts.no_picture, "Scene Settings, no picture made by itself"),
        waits(parts.generate(), rests, "Scene Settings with its small picture"),
        waits(hide, parts.out_of_date, "a body hidden: out of date"),
        waits(parts.generate(), gone, "a small picture without the hidden body"),
        waits(show, parts.out_of_date, "the body back: out of date"),
        waits(parts.generate(), back, "the body in it again"),
        waits(cancel, lambda: panel() is None, "Scene Settings closed"),
        waits(canvas_on, ready, "the picture in the 3D view"),
        waits(section, is_cut, "the cut picture"),
        waits(section_gone, whole, "the whole bodies again"),
        waits(canvas_off, lambda: canvas() is None, "the ordinary view"),
        waits(render_open, lambda: panel() is not None, "the Render dialog"),
        waits(start, runs, "the renderer runs"),
        waits(ctrl_z, lambda: picture() is not None, "the finished picture"),
        waits(finished, lambda: picture() is None, "its window closed"),
        end,
    ]
else:
    steps += [skipped]

h.run("render_changes", steps, paced_by="state")
