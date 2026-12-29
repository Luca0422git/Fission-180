# SPDX-License-Identifier: LGPL-2.1-or-later
"""A person's own light in the RENDER workspace, with real input (track F2, docs/fission180/render.md).

P  Scene Settings > Environment > Own Picture: the file dialog's answer, the strip shows the picture,
   Generate Preview: the small picture has its light; the strip dragged turns Rotation; OK keeps the picture in the
   design; Undo takes it back. A choice without a file keeps the light from before.
L  Lamps: Add Soft Box, a click on the design aims it, numbers typed; its lines lie over the view; a
   second lamp, a spot with other fields; Remove; OK; one Undo. In a design in inches: inches.

Where no renderer is there: "skipped"."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import render_steps as parts
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws

NAME = "LightBracket"
FOLDER = tempfile.mkdtemp(prefix="fission180-light-scenario-")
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


def rests():
    """The small picture shows the dialog's settings."""
    p = panel()
    if p is None or p.job is not None or p.shown is None:
        return False
    return p.shown == p._key(parts.render().camera_of_view(h.view()))


# -- P --------------------------------------------------------------------------------------------------
def write_sky():
    """A grey sky, a dark ground, a red wall in the picture's left third."""
    import numpy as np

    from fission180 import render_images as images

    pixels = np.full((200, 400, 3), 190, np.uint8)
    pixels[100:] = 60
    pixels[60:120, 40:130] = (220, 20, 20)
    keep["sky"] = os.path.join(FOLDER, "workshop.png")
    with open(keep["sky"], "wb") as handle:
        handle.write(images.png_bytes(pixels))
    parts.render().change_scene(App.ActiveDocument, {"ground": False, "background": "environment"})
    App.ActiveDocument.clearUndos()
    h.view().viewIsometric()
    h.fit(iso=False)
    h.ribbon("Scene Settings")


def nothing_chosen():
    rp().OPEN_PICKER[0] = lambda: ""
    field("environment").setCurrentIndex(field("environment").findData("picture"))  # (choose() wants it to stay)
    h.check("no file chosen: the light from before", field("environment").currentData() == "studio",
            field("environment").currentData())  # fmt: skip
    keep["before"] = panel().picture.pixmap().toImage()
    rp().OPEN_PICKER[0] = lambda: keep["sky"]
    bl.choose(field("environment"), "Own Picture")
    h.check("the dialog names the picture", field("choose_picture").text() == "workshop.png", field("choose_picture").text())


def strip_color(share):
    strip = field("strip")
    image = strip.grab().toImage()
    c = image.pixelColor(int(image.width() * share), int(image.height() * 0.62))
    return c.red(), c.green(), c.blue()


def drag_strip():
    now = panel().picture.pixmap().toImage()
    h.check("the small picture has the new light", now != keep["before"])
    red = strip_color(85 / 400.0)
    h.check("the strip shows the picture", red[0] > 2 * red[1], red)
    h.shot("scene settings, own picture")
    strip = field("strip")
    middle = QtCore.QPoint(strip.width() // 2, strip.height() // 2)
    far = middle + QtCore.QPoint(strip.width() // 4, 0)
    QtTest.QTest.mousePress(strip, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, middle)
    QtTest.QTest.mouseMove(strip, far)
    QtTest.QTest.mouseRelease(strip, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, far)
    h.check("dragged a quarter to the right: Rotation -90", abs(field("rotation").value() + 90) < 2.5, field("rotation").value())
    red = strip_color(85 / 400.0 + 0.25)
    h.check("the picture went with the mouse", red[0] > 2 * red[1], red)


def picture_ok():
    h.task_button("OK")


def picture_kept():
    render = parts.render()
    h.check("the design has the picture", scene()["environment"] == "picture" and render.picture_file(App.ActiveDocument) is not None)
    h.check("and its name", scene()["picture"]["name"] == "workshop.png", scene()["picture"])
    os.remove(keep["sky"])
    st.undo()


def picture_undone():
    h.check("one Undo took all of it back", scene()["rotation"] == 0.0 and scene()["environment"] == "studio")
    h.expect_no_errors("a picture as surroundings")
    parts.render().change_scene(App.ActiveDocument, {"environment": "dark"})
    App.ActiveDocument.clearUndos()


# -- L --------------------------------------------------------------------------------------------------
def lamps_open():
    Gui.runCommand("Fission180_RenderLamps")


def lamps_empty():
    h.check("no lamps yet: it says so", "No lamps yet" in panel().hint.text(), panel().hint.text())
    h.check("Remove is grey", not field("remove").isEnabled())
    keep["dark"] = panel().picture.pixmap().toImage()
    field("add_box").click()
    h.check("a lamp is there", [m["name"] for m in panel().lamps] == ["Soft Box"], panel().lamps)
    h.check("a soft box has no beam angle", not field("angle").isVisible() and field("width").isVisible())


def aim():
    h.check("the lamp lights the small picture", panel().picture.pixmap().toImage() != keep["dark"])
    h.check("its lines are drawn", bool(panel().drawing.lines) and panel().drawing.isVisible())
    h.shot("lamps, a soft box")
    keep["at"] = list(panel().current()["at"])
    body = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"][0]
    corner = body.Shape.Vertexes[0].Point
    keep["point"] = tuple(corner)
    Gui.Selection.addSelection(App.ActiveDocument.Name, body.Name, "", *corner)


def aimed():
    p = panel()
    return p is not None and p.current() is not None and max(
        abs(a - b) for a, b in zip(p.current()["at"], keep["point"])) < 0.01  # fmt: skip


def numbers():
    bl.type_into(field("azimuth"), "60\t")
    bl.type_into(field("distance"), "%s\t" % ("10" if keep.get("inch") else "250"))
    made = panel().current()
    h.check("the numbers typed", (made["azimuth"], round(made["distance"], 3)) == (60.0, 254.0 if keep.get("inch") else 250.0),
            (made["azimuth"], made["distance"]))  # fmt: skip
    field("add_spot").click()
    h.check("a second lamp, a spot", [m["name"] for m in panel().lamps] == ["Soft Box", "Spot"])
    h.check("a spot has a beam angle, no width", field("angle").isVisible() and not field("width").isVisible())


def two():
    h.shot("lamps, two")
    field("remove").click()
    h.check("removed: the soft box shows again", field("azimuth").value() == 60.0 and len(panel().lamps) == 1)
    h.task_button("OK")


def lamps_kept():
    h.check("the design has its lamp", [m["name"] for m in scene()["lamps"]] == ["Soft Box"], scene()["lamps"])
    left = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "Fission180RenderLampDrawing") if w.isVisible()]
    h.check("its lines are gone with the dialog", not left)
    st.undo()


def inches():
    from fission180 import design_units

    h.check("one Undo: no lamps", scene()["lamps"] == [])
    design_units.set_units(App.ActiveDocument, 3)
    keep["inch"] = True
    Gui.runCommand("Fission180_RenderLamps")


def in_inches():
    field("add_box").click()
    h.check("a design in inches has its lengths in inches", field("distance").suffix().strip() == "in", field("distance").suffix())


def numbers_in_inches():
    numbers()


def cancel():
    h.check("Cancel is next: two lamps in the dialog", len(panel().lamps) == 2)
    h.task_button("Cancel")


def end():
    import shutil

    h.check("Cancel changed nothing", scene()["lamps"] == [])
    rp().OPEN_PICKER[0] = None
    shutil.rmtree(FOLDER, ignore_errors=True)
    h.expect_no_errors("Lamps")


def skipped():
    h.note("skipped", "render_light: skipped, there is no renderer: %s" % parts.render().problem())


def closed():
    return panel() is None


def generated(what):
    return waits(parts.generate(), rests, what)


steps = [st.new_bracket(NAME)] + ws.leg("menu_render", lambda: ws.menu("render"), "render")
if parts.render().problem() is None:
    steps += [
        waits(write_sky, parts.no_picture, "Scene Settings, no picture made by itself"),
        generated("Scene Settings with its small picture"),
        waits(nothing_chosen, parts.out_of_date, "the small picture is out of date"),
        generated("a small picture with the new surroundings"),
        waits(drag_strip, parts.out_of_date, "the light turned: out of date"),
        waits(picture_ok, closed, "Scene Settings closed"),
        waits(picture_kept, lambda: scene()["environment"] == "studio", "undone"),
        picture_undone,
        waits(lamps_open, parts.no_picture, "Lamps, no picture made by itself"),
        generated("Lamps with its small picture"),
        waits(lamps_empty, parts.out_of_date, "a lamp more: out of date"),
        generated("a small picture with the lamp"),
        waits(aim, aimed, "aimed at the clicked point"),
        waits(numbers, parts.out_of_date, "two lamps: out of date"),
        generated("a small picture with both lamps"),
        waits(two, closed, "Lamps closed"),
        waits(lamps_kept, lambda: not scene()["lamps"], "undone"),
        waits(inches, parts.no_picture, "Lamps in inches"),
        in_inches,
        numbers_in_inches,
        waits(cancel, closed, "Lamps closed by Cancel"),
        end,
    ]
else:
    steps += [skipped]

h.run("render_light", steps, paced_by="state")
