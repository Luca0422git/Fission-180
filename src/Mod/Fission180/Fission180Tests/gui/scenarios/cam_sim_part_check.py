# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > Simulate compares what is left with the part (the 2026-12-21 hunt).

Before, only the AI's Simulate told when a toolpath cut into the part; the window's Simulate
said "No rapid move went into the stock..." and nothing more. On the plate: a Face (cuts only
the stock) and a Slot along the pocket floor's edges (a wrong pick: the tool's middle runs on
the edges where the floor meets the walls, so half the tool is in the walls). Simulate to the
end: the player says the tool cut into the part, how deep, where. The Slot deleted, Simulate
again: no cut into the part, and the player says so.

Post Process compares too, before it writes (2026-12-22): with the Slot it writes nothing, says why
and offers Post Anyway; that writes the file and says it again, in red. Without the Slot the
program is written at the first press."""

import os

from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h

s = {}


def enter():
    h.check("Manufacture", cam.enter())


def make():
    m = cam.cam()
    from fission180 import manufacture_core as core

    body = cam.body()
    setup = m.create_setup(cam.doc(), {"stock": {"side": 2, "top": 1}})
    face = m.add_operation(setup, "face", [], {"tool": core.make_tool("flat", 10, number=1)})
    floor = [
        "Edge%d" % i
        for i, e in enumerate(body.Shape.Edges, 1)
        if abs(e.BoundBox.ZMin - 5.0) < 1e-6 and e.BoundBox.ZLength < 1e-6
    ]
    slot = m.add_operation(
        setup, "slot", [(body, n) for n in floor], {"tool": core.make_tool("flat", 6, number=2)}
    )
    errors = m.generate([face, slot])
    h.check("Face and Slot made", not errors and len(floor) == 4, (errors, floor))
    s["slot"] = slot


def simulate():
    h.ribbon("Simulate")


simulate.done = lambda: cam.player() is not None
simulate.done_what = "the Simulate player is open"


def to_end():
    cam.player_button("end")


to_end.done = lambda: cam.player() is not None and cam.player().playback.done()
to_end.done_what = "the simulation is at its end"


def gouge_said():
    text = cam.player().collisions.text()
    h.check(
        "the player says the tool cut into the part, how deep and where",
        "The tool cut into the part: up to" in text and "mm deep" in text,
        text,
    )
    h.shot("cut into the part")
    cam.player_button("close")


gouge_said.done = lambda: cam.player() is None
gouge_said.done_what = "the player is closed"


def post():
    h.ribbon("Post Process")


post.done = lambda: cam.post_dialog() is not None
post.done_what = "the Post Process dialog is open"


def _said():
    box = cam.post_widget("result")
    return box.text() if box is not None else ""


def _file():
    return os.path.join(cam.out_dir(), cam.post_widget("file").text())


def press():
    cam.post_type("folder", cam.out_dir())
    box = cam.post_widget("open")
    if box.isChecked():
        cam.post_click("open")
    s["file"] = _file()
    if os.path.isfile(s["file"]):
        os.remove(s["file"])
    s["before"] = _said()
    cam.post_click("go")


press.done = lambda: _said() not in ("", s["before"]) and "first..." not in _said()
press.done_what = "the dialog says what happened"
press.timeout_s = 120


def not_written():
    text = _said()
    h.check(
        "the program is not written: it cuts into the part, and the dialog says which operation",
        "Slot1 cuts into the part: up to" in text
        and "Nothing was written" in text
        and not os.path.isfile(s["file"]),
        text,
    )
    go = cam.post_widget("go")
    h.check("the button offers Post Anyway", go.text() == "Post Anyway", go.text())
    h.shot("post process stops")
    s["before"] = text
    cam.post_click("go")


not_written.done = press.done
not_written.done_what = press.done_what
not_written.timeout_s = 120


def written_anyway():
    text = _said()
    h.check(
        "Post Anyway writes it and says it again",
        os.path.isfile(s["file"]) and "Wrote" in text and "Slot1 cuts into the part" in text,
        text,
    )
    h.check("the button reads Post again", cam.post_widget("go").text() == "Post")
    cam.post_click("close")


written_anyway.done = lambda: cam.post_dialog() is None
written_anyway.done_what = "the dialog is closed"


def written():
    text = _said()
    h.check(
        "the Face alone is written at the first press",
        os.path.isfile(s["file"]) and "Checked: nothing found" in text and "part:" not in text,
        text,
    )
    cam.post_click("close")


written.done = lambda: cam.post_dialog() is None
written.done_what = "the dialog is closed"


def drop_slot():
    cam.cam().delete_operation(s["slot"])
    h.check("one operation left", len(cam.operations()) == 1, cam.operations())


def clean_said():
    text = cam.player().collisions.text()
    h.check(
        "the Face alone: nothing was cut into the part, and the player says so",
        "nothing was cut into the part" in text and "cut into the part: up to" not in text,
        text,
    )
    cam.player_button("close")


clean_said.done = lambda: cam.player() is None
clean_said.done_what = "the player is closed"


h.run(
    "cam_sim_part_check",
    [
        cam.new_plate("CamPartCheck"),
        enter,
        make,
        simulate,
        to_end,
        gouge_said,
        post,
        press,
        not_written,
        written_anyway,
        drop_slot,
        simulate,
        to_end,
        clean_said,
        post,
        press,
        written,
    ],
    paced_by="state",
)
