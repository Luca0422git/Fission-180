# SPDX-License-Identifier: LGPL-2.1-or-later
"""Publish Video while things change under it (bug hunt, 2026-12-18): another design opened
(a tab switch), Cancel over an older video of the same name, a disk that fills up, and the
design closed while it writes (also what quitting Fission 180 does: FreeCAD closes every
design first). Real input for the dialog; the faults are made by the test (the full disk by
the writer failing as a full disk does).

The tool assembly of book_animation_publish, exploded at 2 s; AVI, 640 x 360, 12 frames a
second.

  T  Publish starts; a new design is opened while it writes (its tab in front): the video is
     still written whole, every frame from the animated design (the first and last differ).
  C  An older "keep.avi" is there; Publish to that name, Cancel after a few frames: the old
     video is still there, unchanged, and no half-written file is left beside it (before, the
     old file was deleted).
  D  The disk fills up after a few frames: the dialog says so in plain words and stays open
     to try again; nothing under the final name, no part file left.
  X  The design is closed while it writes: no crash, the writing stops, nothing under the
     final name, no part file left, no progress window left.
"""

import errno
import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import harness as h

s = {}


def video():
    from fission180 import animation_video

    return animation_video


def job():
    return video()._JOB[0]


def leftovers(path):
    """Files beside `path` that a run left (a part file of it)."""
    folder, name = os.path.split(path)
    stem = os.path.splitext(name)[0]
    return [n for n in os.listdir(folder) if stem in n and n != name]


def settings(path):
    a.choose("size", "640 x 360")
    a.choose("fps", "12 frames a second")
    a.choose("format", "AVI video (Motion JPEG)")
    a.type_text("path", path)


def fresh(name):
    path = a.out_path(name)
    folder = os.path.dirname(path)
    stem = os.path.splitext(name)[0]
    for n in os.listdir(folder):
        if stem in n:
            try:
                os.remove(os.path.join(folder, n))
            except OSError:
                pass
    return path


def open_publish(tag):
    def step():
        h.ribbon("Publish Video")

    step.__name__ = "%s_open" % tag
    step.done = lambda: a.panel() is not None
    step.done_what = "the Publish Video dialog is open"
    return step


# -- setup ---------------------------------------------------------------------------------------
def enter():
    s["doc"] = App.ActiveDocument.Name
    a.enter()


def to_two():
    a.click_time(2.0)


def explode():
    h.ribbon("Auto Explode: One Level")


explode.done = lambda: a.panel() is not None
explode.done_what = "the Auto Explode dialog is open"


def explode_ok():
    a.ok()


explode_ok.done = a.panel_closed
explode_ok.done_what = "the dialog closed"


# -- T a tab switch ----------------------------------------------------------------------------------
def t_settings():
    s["t"] = fresh("video_close_tab.avi")
    settings(s["t"])


def t_start():
    a.ok()


t_start.done = lambda: job() is not None and job().done >= 3
t_start.done_what = "a few frames were rendered"
t_start.while_busy = True
t_start.timeout_s = 300


def t_switch():
    s["frames"] = len(job().frames)
    App.newDocument("OtherDesign")
    h.check("the other design is in front", App.ActiveDocument.Name == "OtherDesign")


t_switch.while_busy = True
t_switch.done = lambda: a.published()
t_switch.done_what = "the video was written"
t_switch.timeout_s = 600


def t_written():
    path = s["t"]
    h.check("the video is on the disk", os.path.isfile(path), path)
    frames = video_core().avi_frames(path) if os.path.isfile(path) else []
    h.check("every frame was written", len(frames) == s["frames"], (len(frames), s["frames"]))
    h.check("the frames show the animated design (first and last differ)",
            len(frames) > 1 and frames[0] != frames[-1])
    h.check("no part file left", not leftovers(path), leftovers(path))
    h.check("its dialog went with the tab switch (the video went on)", a.panel() is None)
    App.closeDocument("OtherDesign")
    App.setActiveDocument(s["doc"])
    Gui.getDocument(s["doc"]).ActiveView  # (its tab in front again)


def video_core():
    from fission180 import animation_video_core

    return animation_video_core


# -- C Cancel over an older video ----------------------------------------------------------------------
def c_settings():
    s["keep"] = fresh("video_close_keep.avi")
    with open(s["keep"], "wb") as handle:
        handle.write(b"an older video")
    settings(s["keep"])


def c_start():
    a.ok()


c_start.done = lambda: job() is not None and job().done >= 3
c_start.done_what = "a few frames were rendered"
c_start.while_busy = True
c_start.timeout_s = 300


def c_cancel():
    a.cancel()


c_cancel.while_busy = True
c_cancel.done = lambda: a.published() and a.panel() is None
c_cancel.done_what = "Cancel stopped the rendering"


def c_kept():
    path = s["keep"]
    ok = os.path.isfile(path)
    h.check("the older video is still there", ok, path)
    if ok:
        with open(path, "rb") as handle:
            h.check("unchanged", handle.read() == b"an older video")
    h.check("no part file left", not leftovers(path), leftovers(path))


# -- D the disk fills up ---------------------------------------------------------------------------
def d_settings():
    s["full"] = fresh("video_close_full.avi")
    settings(s["full"])


def d_start():
    a.ok()


d_start.done = lambda: job() is not None and job().done >= 3
d_start.done_what = "a few frames were rendered"
d_start.while_busy = True
d_start.timeout_s = 300


def d_fill():
    running = job()
    if not h.check("the video is being written", running is not None and running.writer is not None):
        return

    def full(*_args, **_kwargs):
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    running.writer.add = full  # the disk is full from now on


d_fill.while_busy = True
d_fill.done = lambda: a.published()
d_fill.done_what = "the writing stopped"


def d_said():
    p = a.panel()
    h.check("the dialog stays open", p is not None)
    text = p.message.text() if p is not None else ""
    h.check("it says the disk is full, in plain words", "disk" in text.lower() and "full" in text.lower(),
            text)
    h.check("nothing under the final name", not os.path.exists(s["full"]))
    h.check("no part file left", not leftovers(s["full"]), leftovers(s["full"]))
    h.check("OK can be pressed again", p is not None and a.field("path").isEnabled())
    a.cancel()


d_said.done = lambda: a.panel() is None
d_said.done_what = "the dialog closed"


# -- X the design closed while it writes -------------------------------------------------------------
def x_settings():
    s["closed"] = fresh("video_close_closed.avi")
    settings(s["closed"])


def x_start():
    a.ok()


x_start.done = lambda: job() is not None and job().done >= 3
x_start.done_what = "a few frames were rendered"
x_start.while_busy = True
x_start.timeout_s = 300


def x_close():
    App.closeDocument(s["doc"])


x_close.while_busy = True
x_close.done = lambda: a.published()
x_close.done_what = "the writing stopped"


def x_after():
    h.check("the design is closed", s["doc"] not in App.listDocuments())
    h.check("no video under the final name", not os.path.exists(s["closed"]))
    h.check("no part file left", not leftovers(s["closed"]), leftovers(s["closed"]))
    h.check("no dialog left", not Gui.Control.activeDialog())
    h.check("nothing is being written", not video().running())


h.run(
    "video_close_hunt",
    [
        a.new_assembly("VideoClose"),
        enter,
        to_two,
        explode,
        explode_ok,
        open_publish("t"),
        t_settings,
        t_start,
        t_switch,
        t_written,
        open_publish("c"),
        c_settings,
        c_start,
        c_cancel,
        c_kept,
        open_publish("d"),
        d_settings,
        d_start,
        d_fill,
        d_said,
        open_publish("x"),
        x_settings,
        x_start,
        x_close,
        x_after,
    ],
    paced_by="state",
)
