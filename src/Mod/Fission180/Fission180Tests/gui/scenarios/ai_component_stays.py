# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shape the AI makes while a component is active stays in that component (step rules 4,
fission180/ai/ops/step_rules.py; CI scenario ai_plan_approach, 2026-12-18), through the real MCP
server and Fission 180's AI bridge, as an AI app calls them.

Base holds a plate x 100..140, y 0..40, z 0..5 (8000 mm3). Wheel is made and active, empty.

1. A box beside the plate (x 140..160, touching its side), operation auto: a New Body in Wheel,
   the plate as it was (a Join reaches only bodies of the active component, as the Box dialog).
2. A cylinder d 30 x 4 inside the plate, operation auto: a Cut of Base's plate by itself, as the
   Cylinder dialog and Fusion do (parity/extrude-presspull.md, row 1b); the answer names Base.
   Wheel is still the active component (rules 3 made Base the active one, so the next shape
   went into Base).
3. A box in the air: made in Wheel.
"""

import math

import FreeCAD as App
from Fission180Tests.gui import ai_design_steps as ai
from Fission180Tests.gui import harness as h

PLATE = 8000.0


def _volume(label):
    from fission180 import components

    doc = App.ActiveDocument
    found = [p for p in components.list_components(doc) if p.Label == label]
    if not found:
        return None
    total = 0.0
    for body in components.bodies_in(doc, found[0]):
        if not body.Shape.isNull():
            total += body.Shape.Volume
    return total


def _active():
    from fission180 import components

    part = components.active_component(App.ActiveDocument)
    return part.Label if part is not None else "(the design)"


def _ok(what, answer):
    h.check(what, not answer["is_error"], answer["text"][:400])
    return answer["text"]


def start():
    ai.start()


def build():
    _ok("a design", ai.call("new_design", {"name": "Stays"}))
    _ok("a component Base", ai.call("new_component", {"label": "Base"}))
    _ok(
        "... its plate",
        ai.call(
            "primitive",
            {"kind": "box", "plane": "XY", "x": 100, "length": 40, "width": 40, "height": 5},
        ),
    )
    _ok("a component Wheel", ai.call("new_component", {"label": "Wheel"}))
    h.check("Wheel is the active component", _active() == "Wheel", _active())


def beside():
    text = _ok(
        "a box beside the plate",
        ai.call(
            "primitive",
            {"kind": "box", "plane": "XY", "x": 140, "length": 20, "width": 40, "height": 5},
        ),
    )
    h.check(
        "... is a New Body in Wheel, the plate as it was",
        abs((_volume("Wheel") or 0) - 4000.0) < 1e-6 and abs((_volume("Base") or 0) - PLATE) < 1e-6,
        (_volume("Wheel"), _volume("Base"), text[-200:]),
    )
    h.check("... Wheel is still the active component", _active() == "Wheel", _active())


def inside():
    text = _ok(
        "a cylinder inside the plate",
        ai.call(
            "primitive",
            {"kind": "cylinder", "plane": "XY", "x": 120, "y": 20, "diameter": 30, "height": 4},
        ),
    )
    hole = math.pi * 225.0 * 4.0
    h.check(
        "... cuts Base's plate by itself (row 1b)",
        abs((_volume("Base") or 0) - (PLATE - hole)) < 1e-3,
        (_volume("Base"), text[-200:]),
    )
    h.check("... and the answer names Base", "of component Base" in text, text[-200:])
    h.check("... Wheel is still the active component", _active() == "Wheel", _active())


def next_shape():
    _ok(
        "a box in the air",
        ai.call(
            "primitive",
            {"kind": "box", "plane": "XY", "x": 200, "length": 5, "width": 5, "height": 5},
        ),
    )
    h.check(
        "... is made in Wheel",
        abs((_volume("Wheel") or 0) - 4125.0) < 1e-6,
        (_volume("Wheel"), _volume("Base")),
    )
    h.check("... Wheel is still the active component", _active() == "Wheel", _active())


def stop():
    ai.stop()


h.run("ai_component_stays", [start, build, beside, inside, next_shape, stop], paced_by="state")
