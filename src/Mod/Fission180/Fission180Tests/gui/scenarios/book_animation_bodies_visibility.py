# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ANIMATION workspace on a design of plain bodies, storyboard visibility, and an MP4 with
nothing installed (known issue ANIMATION of 0.1.0-beta.4.5), with real input.

1. A design of two bodies and no component: entering Animation shows a note (an animation
   moves components, as in Fusion; nothing blocks the window) with one button, Create
   Components from Bodies; the click makes them, one step of the design, and the note goes.
2. In Design the person hides the component Pin with its eye. Back in Animation the
   storyboard starts with it hidden (the design's eyes), and its eye in the scratch zone
   shows it from the start (Fusion: visibility is part of the storyboard); the design keeps
   it hidden.
3. At 1.5 s the eye of Block hides it (a Hide action), at 2 s it shows it again (a Show
   action); at 1 s it is drawn, at 1.5 s it is not.
4. Publish Video starts on MP4 (H.264) and writes it with nothing installed: 25 frames at 12
   a second, key frames at 0 and 2 s; frames 6-18 (nothing changes) cost almost nothing,
   frame 19 (Block gone) does not; where an ffmpeg program happens to be on the machine the
   file is decoded: picture 19 differs from the first where Block was, the 13th is the first.
5. Back in Design everything is drawn as the design has it: Pin hidden, Block shown."""

import os
import shutil
import subprocess

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import widget_input as w

s = {}
FPS = 12


def plain_bodies():
    from fission180 import components

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("AnimBodies")
    for label, size, at in (("Block", (40, 30, 20), (0, 0, 0)), ("Pin", (8, 8, 30), (16, 11, 20))):
        body = components.new_body_in(doc, None, label=label)
        st._box(body, "Additive", "Box", size, at)
    doc.recompute()
    h.fit()
    s["out"] = a.out_path("anim_bodies.mp4")
    if os.path.exists(s["out"]):
        os.remove(s["out"])


def enter():
    h.check("the design has no component", a.anim().movables(a.doc()) == [])
    a.enter()


enter.done = lambda: a.ui_module().components_note() is not None
enter.done_what = "the Create Components note is shown"


def offered():
    note = a.ui_module().components_note()
    text = note.findChild(QtWidgets.QLabel, "Fission180Animation_components_text").text()
    h.check(
        "it says why (components, as in Fusion) and how many bodies",
        "moves components" in text and "2 bodies" in text,
        text,
    )
    h.check("in a note: nothing blocks the window", h.popups() == [], h.popups())
    s["undo"] = a.doc().UndoCount
    w.click(note.findChild(QtWidgets.QPushButton, "Fission180Animation_make_components"))


offered.done = lambda: a.ui_module().components_note() is None and len(a.anim().movables(a.doc())) == 2
offered.done_what = "the two components are made and the note is gone"


def made():
    h.check("Block and Pin are components now", a.comp("Block") is not None and a.comp("Pin") is not None)
    h.check("one step of the design", a.doc().UndoCount == s["undo"] + 1, a.doc().UndoNames[:3])
    h.check("still in Animation", a.ui_module().in_workspace())
    a.leave()


def hide_pin_in_design():
    a.eye("Pin")


hide_pin_in_design.done = lambda: a.comp("Pin").ViewObject.Visibility is False
hide_pin_in_design.done_what = "the design hides Pin"


def back_in():
    a.enter()


back_in.done = lambda: a.ui_module().in_workspace() and a.drawn_hidden("Pin")
back_in.done_what = "Animation shows, Pin not drawn"


def start_hidden():
    h.check("the storyboard starts with Pin hidden, as the design has it", a.drawn_hidden("Pin"))
    h.check("Block is drawn", not a.drawn_hidden("Block"))
    a.click_time(0.0)
    a.eye("Pin")


def pin_drawn():
    """Pin and its body drawn (the Design eye hid the body too: showing the component alone
    drew nothing)."""
    body = a.body_of("Pin")
    return not a.drawn_hidden("Pin") and not a.view_module().drawn_hidden(a.doc(), body.Name)


start_hidden.done = pin_drawn
start_hidden.done_what = "Pin and its body are drawn"


def shown_from_start():
    h.check("in the scratch zone no action is made", a.actions("visibility") == [])
    h.check(
        "the storyboard starts with Pin shown",
        a.board()["start"]["visible"].get(a.comp("Pin").Name) is True,
        a.board()["start"],
    )
    h.check("the design still hides Pin", a.comp("Pin").ViewObject.Visibility is False)
    h.check("its body is drawn too", pin_drawn())
    a.click_time(1.5)
    a.eye("Block")


shown_from_start.done = lambda: a.drawn_hidden("Block")
shown_from_start.done_what = "Block is not drawn at 1.5 s"


def block_hidden():
    h.check(
        "a Hide action of Block at 1.5 s",
        [(x["start"], x["end"], x["show"]) for x in a.actions("visibility", "Block")]
        == [(1.5, 1.5, False)],
        a.actions("visibility"),
    )
    a.click_time(2.0)
    a.eye("Block")


block_hidden.done = lambda: not a.drawn_hidden("Block")
block_hidden.done_what = "Block is drawn again at 2 s"


def block_back():
    h.check(
        "and a Show action at 2 s",
        [(x["start"], x["show"]) for x in a.actions("visibility", "Block")]
        == [(1.5, False), (2.0, True)],
        a.actions("visibility"),
    )
    a.click_time(1.0)


block_back.done = lambda: not a.drawn_hidden("Block") and abs(a.playhead() - 1.0) < 1e-6
block_back.done_what = "the playhead at 1 s"


def publish():
    h.check("Pin is drawn at 1 s too", pin_drawn())
    s["at_1s"] = a.out_path("anim_bodies_1s.png")
    a.view_module().view_of(a.doc()).saveImage(s["at_1s"], 640, 360, "Current")
    h.ribbon("Publish Video")


publish.done = lambda: a.panel() is not None
publish.done_what = "the Publish Video dialog is open"


def settings():
    h.check(
        "it starts on MP4",
        a.field("format").currentText() == "MP4 video (H.264)",
        a.field("format").currentText(),
    )
    a.choose("size", "640 x 360")
    a.choose("fps", "12 frames a second")
    a.type_text("path", s["out"])


def go():
    a.ok()


go.done = lambda: a.published() and a.panel() is None
go.done_what = "the MP4 is written"
go.timeout_s = 300


def written():
    from fission180 import mp4_h264_core

    h.check("the MP4 is on the disk", os.path.isfile(s["out"]))
    info = mp4_h264_core.mp4_info(s["out"])
    h.check(
        "H.264, 640 x 360, 25 frames at 12 a second",
        (info["codec"], info["width"], info["height"], info["frames"]) == ("avc1", 640, 360, 25)
        and abs(info["fps"] - FPS) < 1e-6,
        info,
    )
    h.check("key frames at 0 and 2 s", info["keys"] == [1, 25], info["keys"])
    sizes = info["sizes"]
    h.check(
        "frames 6-18 (nothing changes, the first ones refined) cost almost nothing, frame 19 (Block gone) does not",
        max(sizes[5:18]) < 100 and sizes[18] > 10 * max(sizes[5:18]),
        sizes,
    )
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        h.note("mp4", "no ffmpeg on this machine: the pictures were not decoded here")
        return
    done = subprocess.run(
        [ffmpeg, "-v", "error", "-err_detect", "explode", "-i", s["out"], "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300,
    )
    size = 640 * 360 * 3
    h.check(
        "ffmpeg decodes all 25 pictures without a complaint",
        done.returncode == 0 and not done.stderr and len(done.stdout) == 25 * size,
        (done.stderr[-300:], len(done.stdout)),
    )
    pics = done.stdout
    first, middle, gone = pics[:size], pics[12 * size : 13 * size], pics[18 * size : 19 * size]
    differ = sum(
        1
        for i in range(0, size, 3 * 7)
        if abs(first[i] - gone[i]) + abs(first[i + 1] - gone[i + 1]) > 40
    )
    off = sum(1 for i in range(0, size, 3 * 7) if abs(first[i] - middle[i]) > 12)
    h.check("picture 19 lacks Block (many pixels differ)", differ > 500, differ)
    h.check("picture 13 shows what the first shows", off == 0, off)
    from PySide import QtGui

    view = QtGui.QImage(s["at_1s"]).convertToFormat(QtGui.QImage.Format_RGB888)
    diff, count = 0, 0
    for y in range(0, 360, 4):
        for x in range(0, 640, 4):
            c = QtGui.QColor(view.pixel(x, y))
            at = (y * 640 + x) * 3
            diff += abs(middle[at] - c.red()) + abs(middle[at + 1] - c.green()) + abs(
                middle[at + 2] - c.blue())
            count += 3
    h.check(
        "picture 13 (1 s) is what the 3D view showed at 1 s, Pin and all",
        diff / float(count) < 3.0,
        diff / float(count),
    )


def out():
    a.leave()


out.done = lambda: not a.ui_module().in_workspace()
out.done_what = "Design shows"


def as_designed():
    h.check("Pin is hidden again, as the design has it", a.drawn_hidden("Pin"))
    h.check(
        "and so is its body",
        a.view_module().drawn_hidden(a.doc(), a.body_of("Pin").Name)
        and a.body_of("Pin").ViewObject.Visibility is False,
    )
    h.check("its eye in the design was never changed", a.comp("Pin").ViewObject.Visibility is False)
    h.check("Block is drawn", not a.drawn_hidden("Block"))
    h.check("nothing of the workspace is left on the view", a.view_at_home())


h.run(
    "book_animation_bodies_visibility",
    [
        plain_bodies,
        enter,
        offered,
        made,
        hide_pin_in_design,
        back_in,
        start_hidden,
        shown_from_start,
        block_hidden,
        block_back,
        publish,
        settings,
        go,
        written,
        out,
        as_designed,
    ],
    paced_by="state",
)
