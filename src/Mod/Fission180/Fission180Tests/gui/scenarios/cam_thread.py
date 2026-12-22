# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > 2D > Thread with its dialog (thread milling).

The plate of cam_steps (100 x 60 x 10, three through holes of 6 mm: the tap drill of M7 x 1).
A  Thread from the 2D panel; the 4 mm thread mill of the metric samples; a hole clicked: the
   message says M7x1. OK makes a toolpath 10 turns long; its first operation says that the hole
   must be made before.
B  M10x1.5 for a 6 mm hole is refused with the hole it needs (8.5 mm); the dialog stays.
C  Edited from the browser: Custom shows its two fields, pitch 2 and offset 1; five turns.
D  Undo brings M7x1 back, in one step; the toolpath is out of date (toolpaths are not part of
   the undo history) until Generate. Saved, closed, opened again: the same, still valid."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h

METRIC = "Fission 180 Samples (Metric)"
state = {}


def enter():
    cam.cam().create_setup(cam.doc(), {})
    h.check("Manufacture", cam.enter())
    h.check("2D > Thread", cam.menu_item("2D", "Thread"))


enter.done = lambda: cam.panel() is not None
enter.done_what = "the Thread dialog is open"


def thread():
    return cam.op("Thread1")


def turns():
    """How many times round the helix goes: its rise over the pitch, from the toolpath."""
    arcs = [ln for ln in cam.cam().toolpath(thread()).splitlines() if ln[:2] in ("G2", "G3")]
    return sum(1 for ln in arcs if "Z" in ln) / 2.0


def options():
    return cam.cam().op_data(thread())["options"]["passes"]


# -- A ------------------------------------------------------------------------------------------
def a_tool():
    h.check("the Thread dialog", cam.panel() is not None and cam.panel().title == "Thread")
    h.check("the 4 mm thread mill", cam.select_tool("4 mm thread mill", METRIC))
    cam.tab("Geometry")
    state["hole"] = cam.hole_faces()[0]
    h.check("a hole is clicked", cam.click_hole(cam.body(), state["hole"]))


def a_found():
    text = cam.message()
    h.check("says which thread it is", "M7x1" in text, text)
    h.check("and that the hole must be there first", "make the hole" in text, text)
    cam.tab("Passes")
    h.check("from the hole", cam.value("thread") == "auto", cam.value("thread"))
    pitch = cam.panel().rows["thread_pitch"][1]
    h.check("no pitch to type for a standard thread", pitch.isHidden())
    h.shot("cam_thread_dialog")
    cam.ok()


a_found.done = lambda: cam.panel() is None and cam.generated()
a_found.done_what = "the toolpath is made"


def a_made():
    result = cam.cam().result(thread())
    h.check("Thread1 has a toolpath", cam.state("Thread1") == "valid", result)
    h.check("M7 x 1, 10 mm long: ten turns", turns() == 10.0, turns())
    planned = cam.cam().plan(thread())
    h.check("M7x1 it is", "M7x1" in " ".join(planned["notes"]), planned["notes"])
    state["undos"] = cam.doc().UndoCount
    cam.double_click_row("[T%d] Thread1" % options_tool())


a_made.done = lambda: cam.panel() is not None
a_made.done_what = "the dialog is open again"


def options_tool():
    return int(cam.cam().op_data(thread())["options"]["tool"]["number"])


# -- B ------------------------------------------------------------------------------------------
def b_wrong():
    cam.tab("Passes")
    h.check("M10x1.5 is in the list", cam.choose("thread", "M10x1.5"))


def b_told():
    h.check("says which hole it needs", "8.5 mm" in cam.message(), cam.message())
    cam.ok()


def b_refused():
    h.check("OK is refused", cam.panel() is not None and "8.5 mm" in cam.message(), cam.message())
    cam.choose("thread", "Custom")


# -- C ------------------------------------------------------------------------------------------
def c_custom():
    pitch = cam.panel().rows["thread_pitch"][1]
    h.check("Custom asks for the pitch", not pitch.isHidden())
    cam.type_number("thread_pitch", "2")
    cam.type_number("pitch_diameter_offset", "1")
    cam.ok()


c_custom.done = lambda: cam.panel() is None and cam.generated()
c_custom.done_what = "the toolpath is made again"


def c_made():
    h.check("valid", cam.state("Thread1") == "valid", cam.cam().result(thread()))
    got = (options()["thread"], options()["thread_pitch"], options()["pitch_diameter_offset"])
    h.check("custom, 2 and 1", got == ("custom", 2.0, 1.0), got)
    h.check("five turns", turns() == 5.0, turns())
    App.ActiveDocument.undo()


# -- D ------------------------------------------------------------------------------------------
def d_undone():
    h.check("one Undo: the thread of the hole again", options()["thread"] == "auto", options())
    h.check("its toolpath waits for Generate", cam.state("Thread1") == "stale")
    h.ribbon("Generate")


d_undone.done = lambda: cam.state("Thread1") == "valid" and cam.generated()
d_undone.done_what = "the toolpath is made for M7x1 again"


# -- E ------------------------------------------------------------------------------------------
def e_open():
    h.check("ten turns again", turns() == 10.0, turns())
    cam.double_click_row("[T%d] Thread1" % options_tool())


e_open.done = lambda: cam.panel() is not None
e_open.done_what = "the dialog is open again"


def e_double():
    cam.tab("Passes")
    stepover = cam.panel().rows["thread_stepover"][1]
    h.check("one pass: no Stepover to type", stepover.isHidden())
    cam.type_number("thread_passes", "2")
    h.check("two passes: there it is", not stepover.isHidden())
    cam.type_number("thread_passes", "1")
    number = cam.panel().rows["thread_starts"][1]
    h.check("Number of Threads waits for its tick", not number.isEnabled() or number.isHidden())
    cam.tick("multiple_threads")
    cam.type_number("thread_starts", "2")
    h.shot("cam_thread_double")
    cam.ok()


e_double.done = lambda: cam.panel() is None and cam.generated()
e_double.done_what = "the toolpath is made again"


def e_simulate():
    h.check("two threads, five turns each", turns() == 10.0, turns())
    h.ribbon("Simulate")


e_simulate.done = lambda: cam.player() is not None
e_simulate.done_what = "the player is open"


def e_play():
    cam.player().to_end()
    view = Gui.ActiveDocument.ActiveView
    view.setCameraType("Orthographic")
    view.viewIsometric()
    camera = view.getCameraNode()
    part = cam.cam().resolve(thread(), cam.cam().frame(cam.setup()))["parts"][0]
    x, y = part["singles"][0]["center"]
    at = cam.cam().frame(cam.setup()).placement.multVec(App.Vector(x, y, part["top"]))
    from pivy import coin

    side = App.Vector(0.45, -0.45, 1.0).normalize()
    rotation = App.Rotation(App.Vector(0, 0, 1), side)
    camera.orientation.setValue(coin.SbRotation(*rotation.Q))
    camera.position.setValue(*(at + side * 60.0))
    camera.focalDistance.setValue(60.0)
    camera.height.setValue(14.0)
    cam.player().show_now()


def e_look():
    h.shot("cam_thread_simulated")
    walls = [w for w in cam.player().playback.walls if w.started()]
    h.check("Simulate shows the thread", len(walls) == 1, walls)
    from fission180 import manufacture_view

    h.check("drawn", manufacture_view.STATE["counts"].get("threads") == 1)
    root = cam.body().ViewObject.RootNode
    from pivy import coin

    style = root.getChild(0)
    h.check(
        "the part's plain hole does not cover it",
        style.isOfType(coin.SoDrawStyle.getClassTypeId())
        and style.style.getValue() == coin.SoDrawStyle.INVISIBLE,
    )
    state["children"] = root.getNumChildren()
    cam.player().close()
    h.check("closed: the part is drawn again", root.getNumChildren() == state["children"] - 1)


def d_save():
    h.check("still ten turns", turns() == 10.0, turns())
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_cam_"), "thread.FCStd")
    cam.doc().saveAs(path)
    App.closeDocument(cam.doc().Name)
    App.openDocument(path)


def d_opened():
    h.check("opened again: still there", thread() is not None)
    h.check("and up to date", cam.state("Thread1") == "valid", cam.state("Thread1"))
    h.check("ten turns", turns() == 10.0, turns())


h.run(
    "cam_thread",
    [
        cam.new_plate("CamThread"),
        enter,
        a_tool,
        a_found,
        a_made,
        b_wrong,
        b_told,
        b_refused,
        c_custom,
        c_made,
        d_undone,
        e_open,
        e_double,
        e_simulate,
        e_play,
        e_look,
        d_save,
        d_opened,
    ],
    paced_by="state",
)
