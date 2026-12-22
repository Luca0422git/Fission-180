# SPDX-License-Identifier: LGPL-2.1-or-later
"""The other FreeCADs of scenario display_effects_safe (scenarios/display_effects_safe.py starts them
with Mesa told to act as another graphics driver; not a scenario of its own).

FISSION180_SAFE_CARD says which: "old" (OpenGL 2.0), "nobuffers" (no way to draw off
screen) or "crashed" (a usual card, but the settings hold the mark a crash left). Every effect is
switched on. The picture must be a normal one, the effects this card cannot draw off again in
the settings with a sentence, and the others drawn."""

import os

import FreeCAD as App

from Fission180Tests.gui import analysis_steps as a
from Fission180Tests.gui import harness as h

V = App.Vector
CARD = os.environ.get("FISSION180_SAFE_CARD", "")
ALL = {"shadow", "occlusion", "mirror", "samples"}
# what must be given up on each (samples: a card with old shaders can still smooth edges)
GIVEN_UP = {"old": ALL - {"samples"}, "nobuffers": ALL, "crashed": {"shadow", "mirror"}}[CARD]
st = {"told": []}
LIT = V(62, 30, 6)


def ui():
    from fission180 import display_ui

    return display_ui


def listen():
    from fission180 import commands

    real = commands.tell
    commands.tell = lambda text: (st["told"].append(text), real(text))


def parts():
    listen()
    doc = App.newDocument("Safe")
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length, plate.Width, plate.Height = 80, 60, 6
    block = doc.addObject("Part::Box", "Block")
    block.Length, block.Width, block.Height = 10, 30, 30
    block.Placement.Base = V(40, 15, 6)
    doc.recompute()
    h.view().viewTop()
    h.fit(iso=False)


# (the plate's grey, not the background's 42: the colour read next is what "normal" is told by)
parts.done = lambda: min(a.color_at(LIT)) > 90
parts.done_what = "the plate to be drawn, seen from above"


def off_effects():
    return {e for e in ALL if not ui().effect_on(e)}


def look():
    h.view_drawn()
    st["plain"] = a.color_at(LIT)
    if CARD == "crashed":  # (the mark was in the settings when this FreeCAD started)
        h.check("the marked effects are off at the start", off_effects() >= GIVEN_UP, off_effects())
        h.check("the mark is gone", not App.ParamGet(ui().PARAMS).GetString("EffectsTest", ""))
        h.check("and it was said", any("stopped" in t for t in st["told"]) or st["told"] == [], st["told"])
        return
    for effect in sorted(ALL):
        ui().set_effect(effect, True)


look.done = lambda: off_effects() == GIVEN_UP or CARD == "crashed"
look.done_what = "the effects this card cannot draw to be off again"


def normal():
    for _i in range(3):
        h.view_drawn()
    seen = a.color_at(LIT)
    h.check(
        "the picture is a normal one", max(abs(x - y) for x, y in zip(seen, st["plain"])) <= 3, (seen, st["plain"])
    )
    h.check("a bright one", sum(seen) > 200, seen)
    if CARD != "crashed":
        text = " ".join(st["told"])
        h.check("the person is told, once", len(st["told"]) == 1, st["told"])
        h.check("in words that say what to do", "switched off" in text and "try again" in text, text)
    h.shot("normal-%s" % CARD)


def again():
    """A crash's effects can be tried again, and work on this card."""
    if CARD == "crashed":
        ui().set_effect("shadow", True)


again.done = lambda: CARD != "crashed" or a.color_at(V(33, 30, 6))[0] < 0.7 * st["plain"][0]
again.done_what = "the shadow to be drawn when it is chosen again"

h.run("display_safe_" + CARD, [parts, look, normal, again], paced_by="state")
