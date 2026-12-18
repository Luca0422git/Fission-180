# SPDX-License-Identifier: LGPL-2.1-or-later
"""Playback speed on the ANIMATION TIMELINE, with real input and a clock the test drives.

The tool is exploded at 2 s. The speed box is picked at 2x and Play clicked: half a second of
the clock later the playhead is at 1 s. Picking 0.5x while it plays goes on from there: one
more second of the clock, 1.5 s. It stops at the end (2 s). A published video does not
depend on it (frames by the storyboard's own time: book_animation_publish)."""

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h

from PySide import QtWidgets

s = {"now": 1000.0}


def clock():
    return s["now"]


def enter():
    a.enter()


def to_two():
    if a.ui_module().recording():
        h.ribbon("View")
    a.click_time(2.0)
    h.ribbon("Auto Explode: One Level")


to_two.done = lambda: a.panel() is not None
to_two.done_what = "the Auto Explode dialog is open"


def explode_ok():
    a.ok()


explode_ok.done = lambda: a.panel_closed() and len(a.actions("transform")) == 5
explode_ok.done_what = "the explode is recorded"


def speed_box():
    return a.timeline().findChild(QtWidgets.QComboBox, "Fission180Animation_speed")


def pick_double():
    a.ui_module().STATE["clock"] = clock
    box = speed_box()
    h.check("the speed box starts at 1x", box is not None and box.currentText() == "1x")
    ui.choose(box, "2x")
    a.click_time(0.0)


pick_double.done = lambda: a.ui_module().STATE["speed"] == 2.0
pick_double.done_what = "the speed is 2x"


def play():
    a.transport("play")


play.done = lambda: a.ui_module().playing()
play.done_what = "it plays"


def half_second():
    s["now"] += 0.5


half_second.done = lambda: abs(a.playhead() - 1.0) < 1e-6
half_second.done_what = "the playhead at 1 s (2x)"


def slower():
    h.check("still playing", a.ui_module().playing())
    ui.choose(speed_box(), "0.5x")


slower.done = lambda: a.ui_module().STATE["speed"] == 0.5
slower.done_what = "the speed is 0.5x"


def one_second():
    s["now"] += 1.0


one_second.done = lambda: abs(a.playhead() - 1.5) < 1e-6
one_second.done_what = "the playhead at 1.5 s (0.5x from 1 s)"


def to_the_end():
    s["now"] += 5.0


to_the_end.done = lambda: not a.ui_module().playing()
to_the_end.done_what = "it stopped"


def ended():
    h.check("it stopped at the end", abs(a.playhead() - 2.0) < 1e-6, a.playhead())
    ui.choose(speed_box(), "1x")
    import time

    a.ui_module().STATE["clock"] = time.monotonic


h.run(
    "book_animation_speed",
    [
        a.new_assembly("AnimSpeed"),
        enter,
        to_two,
        explode_ok,
        pick_double,
        play,
        half_second,
        slower,
        one_second,
        to_the_end,
        ended,
    ],
    paced_by="state",
)
