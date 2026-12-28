# SPDX-License-Identifier: LGPL-2.1-or-later
"""In-canvas Render in the window, with real input (track F2, docs/fission180/render.md).

A bracket (an L with holes: nothing in it hides a turned picture) and a second design.

A  RENDER > In-canvas Render: the picture lies exactly over the 3D view, the bar says time and
   fineness; the body in it stands where the 3D view draws it (FreeCAD's own picture of the view).
B  The view turned: the ordinary view at once, then the new picture, in the right place again.
C  A color: the picture starts again and shows it; Undo: the old one.
D  Scene Settings: the picture follows the dialog's fields; Cancel gives the old light back.
E  Pause (clicked): nothing runs; Resume goes on. Save Picture: the file is what shows.
F  A modeling dialog, another design's tab: it waits, and is back afterwards.
G  Stop; begun again; the workspace left: nothing is left of it, no program, no widget.

Where no renderer is there: the command is greyed, the rest says "skipped"."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import render_steps as parts
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws

NAME = "CanvasBracket"
OTHER = "CanvasOther"
FOLDER = tempfile.mkdtemp(prefix="fission180-canvas-scenario-")
GREEN = [0.0, 1.0, 0.0]
keep = {}


def rc():
    from fission180 import render_canvas

    return render_canvas


def now():
    return rc().canvas()


def shows(paths=4):
    """The picture shows the view as it is, with at least so many light paths."""
    c = now()
    return c is not None and c.current and c.live.paths >= paths and c.picture.isVisible()


def bar(key):
    return now().bar.buttons[key]


def slow(step, done, what):
    step.done, step.done_what, step.timeout_s = done, what, 180
    return step


# -- A ------------------------------------------------------------------------------------------------
def prepare():
    parts.render().change_scene(
        App.ActiveDocument, {"ground": False, "background": "color", "color": GREEN, "environment": "even"}
    )
    h.view().setCameraType("Perspective")
    h.view().viewIsometric()
    h.fit(iso=False)
    h.ribbon("In-canvas Render")


def in_place(what):
    """The picture covers the view, and the body stands in it where FreeCAD draws it."""

    c = now()
    gl = c.gl
    corner = c.picture.mapToGlobal(c.picture.rect().topLeft())
    h.check("%s: over the 3D view exactly" % what,
            corner == gl.mapToGlobal(gl.rect().topLeft()) and c.picture.size() == gl.size())  # fmt: skip
    pixels = c.live.pixels
    height, width = pixels.shape[:2]
    drawn = parts.view_mask(os.path.join(FOLDER, "view.png"), (width, height)) > 0.5
    p = pixels.astype(int)
    mine = ~((p[..., 1] > 150) & (p[..., 0] < 120) & (p[..., 2] < 120))
    both, either = float((mine & drawn).sum()), float((mine | drawn).sum())
    h.note("outline", "%s: %d and %d pixels, overlap %.4f" % (what, mine.sum(), drawn.sum(), both / either))
    h.check("%s: the body stands where the 3D view has it" % what, both / max(either, 1.0) > 0.98, both / either)
    return pixels


def look_first():
    h.shot("in-canvas render")
    in_place("the first view")
    words = now().bar.words.text()
    bar_spot = now().bar.words.mapToGlobal(now().bar.words.rect().center())
    h.check("the bar lies on top of the picture", QtWidgets.QApplication.widgetAt(bar_spot) is not None
            and now().bar.isAncestorOf(QtWidgets.QApplication.widgetAt(bar_spot)))  # fmt: skip
    h.check("the bar says the time and the fineness", "light paths" in words and ":" in words, words)


# -- B ------------------------------------------------------------------------------------------------
def turn():
    keep["old"] = now().live.pixels
    h.view().viewFront()
    h.fit(iso=False)
    now().tick()
    h.check("while the view turns the ordinary view shows", not now().picture.isVisible())
    # held still in the middle of a turn, however long: the view and its pivot's dot stay
    from fission180 import orbit_ui

    orbit_ui.begin_turn(h.view())
    try:
        now()._since -= 60.0
        now().tick()
        h.check("held still with the button down, no picture is begun over the view",
                "until the view rests" in now().words() and not now().picture.isVisible(), now().words())  # fmt: skip
    finally:
        orbit_ui.end_turn()


def look_turned():
    in_place("the turned view")
    h.check("it is another picture", (now().live.pixels != keep["old"]).any())


# -- C ------------------------------------------------------------------------------------------------
def red_share():
    p = now().live.pixels.astype(int)
    return float(((p[..., 0] > 2 * p[..., 1]) & (p[..., 0] > 2 * p[..., 2]) & (p[..., 0] > 60)).mean())


def color():
    from fission180 import appearance, bodies

    doc = App.ActiveDocument
    doc.openTransaction("Appearance")
    appearance.set_body(bodies.present_bodies(doc)[0], appearance.custom((0.8, 0.05, 0.05), 0.2, 0.0))
    doc.commitTransaction()


def colored():
    h.check("the body is red now", red_share() > 0.05, red_share())
    h.shot("in-canvas render, red")
    st.undo()


# -- D ------------------------------------------------------------------------------------------------
def scene_open():
    keep["bright"] = float(now().live.pixels.mean())
    h.ribbon("Scene Settings")


def dialog_shows():
    from fission180 import render_panels as rp

    p = rp.current_panel(rp.ScenePanel)
    return p is not None and "3D view" in p.picture.text()


def scene_dark():
    from fission180 import render_panels as rp

    p = rp.current_panel(rp.ScenePanel)
    h.check("the dialog says where its picture is", "3D view" in p.picture.text(), p.picture.text())
    h.check("the picture stays while the dialog is open", now().picture.isVisible())
    bl.type_into(p.brightness, "10\t")


def scene_seen():
    c = now()
    return shows() and c.scene(App.ActiveDocument)["brightness"] == 10.0


def scene_cancel():
    dark = float(now().live.pixels[now().live.pixels[..., 0] != 0].mean())
    h.check("the picture follows the dialog", dark < 0.75 * keep["bright"] or dark < 90, (dark, keep["bright"]))
    h.shot("in-canvas render, scene settings")
    h.task_button("Cancel")


def scene_back():
    return shows() and now().scene(App.ActiveDocument)["brightness"] == 100.0


# -- E ------------------------------------------------------------------------------------------------
def pause():
    st.click_widget(bar("pause"))


def paused():
    return now().live.paused and not parts.renderers()


def look_paused():
    keep["paths"] = now().live.paths
    h.check("paused: no program runs", parts.renderers() == [], parts.renderers())
    h.check("its button says Resume", bar("pause").text() == "Resume")
    h.check("the picture stays", now().picture.isVisible())
    path = os.path.join(FOLDER, "saved.png")
    from fission180 import render_panels as rp

    rp.SAVE_PICKER[0] = lambda _start: path
    try:
        st.click_widget(bar("save"))
    finally:
        rp.SAVE_PICKER[0] = None
    from Fission180Tests.headless import render_check

    same = os.path.isfile(path) and (render_check.read(path)[..., :3] == now().live.pixels).all()
    h.check("Save Picture: the file is what shows", bool(same))
    st.click_widget(bar("pause"))


# -- F ------------------------------------------------------------------------------------------------
def modeling():
    Gui.runCommand("Fission180_Fillet")


def waits_for_dialog():
    h.check("the ordinary view for a modeling dialog", not now().picture.isVisible())
    h.check("the bar says it waits", "waits" in now().bar.words.text(), now().bar.words.text())
    h.task_button("Cancel")


def other():
    ws.tab(OTHER)


def back():
    h.check("another design: no picture, no program", not now().picture.isVisible() and not parts.renderers())
    ws.tab(NAME)


# -- G ------------------------------------------------------------------------------------------------
def nothing_left():
    names = (rc().NAME, rc().BAR_NAME)
    left = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget) if w.objectName() in names and w.isVisible()]
    return now() is None and not left and not parts.renderers()


def stop():
    st.click_widget(bar("stop"))


def again():
    h.ribbon("In-canvas Render")


def leave():
    ws.menu("design")


def end():
    import shutil

    h.check("nothing is listed", not parts.render()._LIVE, parts.render()._LIVE)
    shutil.rmtree(FOLDER, ignore_errors=True)
    h.expect_no_errors("In-canvas Render")


def skipped():
    from fission180 import render_ui

    h.check("without a renderer the command is off", not render_ui.CanvasCommand().IsActive())
    h.note("skipped", "render_canvas: skipped, there is no renderer: %s" % parts.render().problem())


def other_design():
    App.newDocument(OTHER)
    st.block(App.ActiveDocument, "Block", (30, 20, 10), (0, 0, 0))
    App.ActiveDocument.recompute()
    h.fit()


steps = [other_design, st.new_bracket(NAME)]
steps += ws.leg("menu_render", lambda: ws.menu("render"), "render")
if parts.render().problem() is None:
    steps += [
        slow(prepare, shows, "the picture in the 3D view"),
        look_first,
        slow(turn, shows, "the turned view's picture"),
        look_turned,
        slow(color, lambda: shows() and red_share() > 0.05, "a red body in the picture"),
        slow(colored, lambda: shows() and red_share() < 0.01, "Undo: the old color in the picture"),
        slow(scene_open, dialog_shows, "Scene Settings"),
        slow(scene_dark, scene_seen, "the picture with the dialog's light"),
        slow(scene_cancel, scene_back, "the old light"),
        slow(pause, paused, "paused"),
        slow(look_paused, lambda: shows(keep["paths"] + 1), "it goes on after Resume"),
        slow(modeling, lambda: bool(now().waits), "it waits for the dialog"),
        slow(waits_for_dialog, shows, "the picture is back"),
        slow(other, lambda: bool(now().waits), "it waits for its design"),
        slow(back, shows, "the picture is back"),
        slow(stop, nothing_left, "nothing left after Stop"),
        slow(again, shows, "begun again"),
        slow(leave, nothing_left, "nothing left in Design"),
    ]
else:
    steps += [skipped]
steps += [end]

h.run("render_canvas", steps, paced_by="state")
