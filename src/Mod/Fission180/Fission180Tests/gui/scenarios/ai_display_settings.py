# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI's display_settings, and render's look, through the bridge as an AI app calls them.

The parts are display_effects': a grey plate with a block on it. Under Object Shadow the plate is
drawn at 0.55 of its colour beside the block (worked out there), so a picture has that colour
only when the shadow is in it."""

import base64
import json

import FreeCAD as App
from PySide import QtGui

from Fission180Tests.gui import analysis_steps as a
from Fission180Tests.gui import harness as h

V = App.Vector
DARK, LIT = V(33, 30, 6), V(62, 30, 6)
st = {}


def ui():
    from fission180 import display_ui

    return display_ui


def call(tool, args):
    from fission180.ai import bridge

    return bridge.call(tool, args, from_chat=True)


def parts():
    doc = App.newDocument("AiDisplay")
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length, plate.Width, plate.Height = 80, 60, 6
    block = doc.addObject("Part::Box", "Block")
    block.Length, block.Width, block.Height = 10, 30, 30
    block.Placement.Base = V(40, 15, 6)
    doc.recompute()
    h.view().viewTop()
    h.fit(iso=False)
    h.view_drawn()
    st["lit"] = a.color_at(LIT)


def shaded_part(look=None):
    """How much of a picture from the top has the shadow's colour, and its answer."""
    args = {"view": "top", "width": 400, "height": 300}
    if look is not None:
        args["look"] = look
    answer = call("render", args)
    h.check("render %s answered" % (look,), not answer["is_error"], answer["text"])
    image = QtGui.QImage.fromData(base64.b64decode(answer["image_png_base64"] or ""))
    counts = {}
    for y in range(0, image.height(), 3):
        for x in range(0, image.width(), 3):
            c = image.pixelColor(x, y)
            key = (c.red(), c.green(), c.blue())
            counts[key] = counts.get(key, 0) + 1
    want = [0.55 * c for c in st["lit"]]
    near = sum(n for k, n in counts.items() if max(abs(p - q) for p, q in zip(k, want)) <= 6)
    return near / float(sum(counts.values()))


def pictures():
    h.check("a plain picture has no shadow", shaded_part() < 0.002)
    share = shaded_part({"effects": ["object_shadow"]})
    # the shadow is 13.5 x 30 and a corner strip of a picture about 80 x 60: some hundredths
    h.check("with look the shadow is in the picture", share > 0.02, share)
    h.check("nothing was stored", not ui().get("ObjectShadow") and not ui()._NOW)
    h.view_drawn()
    h.check("the person's view is as it was", a.color_at(DARK) == st["lit"] == a.color_at(LIT))
    answer = call("render", {"look": {"environment": "Moonlight"}})
    h.check("a wrong name lists the right ones", answer["is_error"] and "Photo Booth" in answer["text"], answer["text"])
    answer = call("render", {"renderer": "software", "look": {"environment": "Warm Light"}})
    h.check("the software renderer says it has no looks", answer["is_error"] and "look" in answer["text"], answer["text"])


def asked():
    before = json.loads(call("display_settings", {})["text"])
    h.check(
        "{} answers what is set",
        before
        == {"visual_style": "Shaded with Visible Edges Only", "environment": "Theme", "effects": []},
        before,
    )
    now = json.loads(call("display_settings", {"effects": ["object_shadow"], "environment": "Warm Light"})["text"])
    h.check("both are on", now["effects"] == ["object_shadow"] and now["environment"] == "Warm Light", now)
    h.check("the style was left alone", now["visual_style"] == before["visual_style"], now)


asked.done = lambda: a.color_at(DARK)[0] < 0.65 * a.color_at(LIT)[0]
asked.done_what = "the person's view to show the shadow"


def back():
    now = json.loads(call("display_settings", {"effects": ["ground_reflection"]})["text"])
    h.check("a reflection brings its ground plane", now["effects"] == ["ground_plane", "ground_reflection"], now)
    now = json.loads(call("display_settings", {"effects": [], "environment": "Theme"})["text"])
    h.check("[] switches all off", now["effects"] == [], now)


back.done = lambda: a.color_at(DARK) == st["lit"]
back.done_what = "the plain view again"


def cannot():
    """An effect this card cannot draw is said, not claimed."""
    from fission180 import view_effects_gl as gl

    real = gl.SHADE
    gl.SHADE = "void main() { no shader }"
    st["mend"] = lambda: setattr(gl, "SHADE", real)
    call("display_settings", {"effects": ["object_shadow"]})


cannot.done = lambda: not ui().effect_on("shadow")
cannot.done_what = "the effect to be given up"


def told():
    now = json.loads(call("display_settings", {})["text"])
    h.check("the AI is told", "object_shadow" in now.get("not_drawn_here", {}) and now["effects"] == [], now)
    st["mend"]()
    ui().reset()


h.run("ai_display_settings", [parts, pictures, asked, back, cannot, told], paced_by="state")
