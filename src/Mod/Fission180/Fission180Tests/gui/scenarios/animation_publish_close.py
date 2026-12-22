# SPDX-License-Identifier: LGPL-2.1-or-later
"""Publish Video while its design is closed (known bug: "Publish Video while the design
closes"). An AVI is being written over a file of the same name that is already there; the
design is closed half way. While it is written the file asked for still holds the earlier
video (the new one goes to its own name beside it until it is complete); closing the design
ends the video at once: nothing half-written is left (under either name), the earlier file is
untouched, nothing crashes and the program goes on (a new design, its 3D view fitted)."""

import os

import FreeCAD as App

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import harness as h

s = {}
EARLIER = b"an earlier video, not to be lost"


def video():
    from fission180 import animation_video

    return animation_video


def explode():
    a.click_time(2.0)
    h.ribbon("Auto Explode: One Level")


explode.done = lambda: a.panel() is not None
explode.done_what = "the Auto Explode dialog is open"


def explode_ok():
    a.ok()


explode_ok.done = a.panel_closed
explode_ok.done_what = "the dialog closed"


def publish_open():
    h.ribbon("Publish Video")


publish_open.done = lambda: a.panel() is not None
publish_open.done_what = "the Publish Video dialog is open"


def settings():
    a.choose("size", "640 x 360")
    a.choose("format", "AVI video (Motion JPEG)")
    s["path"] = a.out_path("animation_publish_close.avi")
    s["part"] = s["path"] + ".part"  # (animation_video.part_path)
    with open(s["path"], "wb") as handle:
        handle.write(EARLIER)
    if os.path.exists(s["part"]):
        os.remove(s["part"])
    a.type_text("path", s["path"])


def start():
    s["doc"] = App.ActiveDocument.Name
    a.ok()


start.done = lambda: a.panel() is not None and a.panel().job is not None and a.panel().job.done >= 2
start.done_what = "a few frames were rendered"
start.while_busy = True
start.timeout_s = 300


def close_design():
    with open(s["path"], "rb") as handle:
        now = handle.read()
    h.check(
        "while the video is written, the file of that name still holds the earlier one",
        now == EARLIER,
        len(now),
    )
    h.check("the new video goes to a name of its own until complete", os.path.isfile(s["part"]))
    s["job"] = a.panel().job
    App.closeDocument(s["doc"])


close_design.while_busy = True
close_design.done = lambda: a.published() and s["job"].finished
close_design.done_what = "the video ended with its design"


def closed():
    job = s["job"]
    h.check(
        "the video ended because the design was closed",
        job.error == "the design was closed",
        job.error,
    )
    h.check("nothing half-written is left", not os.path.exists(s["part"]))
    with open(s["path"], "rb") as handle:
        h.check("the earlier file of that name is untouched", handle.read() == EARLIER)
    h.check("the design is closed", s["doc"] not in App.listDocuments())
    h.check("no video is being written", not video().running())
    App.newDocument("AfterClose")
    h.fit()


def after():
    h.check("the program goes on: a new design is open", App.ActiveDocument is not None)
    os.remove(s["path"])


h.run(
    "animation_publish_close",
    [
        a.new_assembly("AnimClose"),
        a.enter,
        explode,
        explode_ok,
        publish_open,
        settings,
        start,
        close_design,
        closed,
        after,
    ],
    paced_by="state",
)
