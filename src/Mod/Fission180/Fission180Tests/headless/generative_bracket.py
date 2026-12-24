# SPDX-License-Identifier: LGPL-2.1-or-later
"""The jet engine bracket of the 2013 GE / GrabCAD challenge, worked out by GENERATIVE DESIGN (real FreeCAD, no window,
some ten minutes; run by hand, the numbers are in docs/fission180/dev/tracks/next-generative.md):

    freecadcmd -c "from Fission180Tests.headless import generative_bracket as b; b.main()"

What is published and taken over: Ti-6Al-4V (E 113.8 GPa, 0.342, yield 903 MPa); four 3/8 in bolts that hold it rigidly and a
3/4 in pin; four loads at the pin that come one at a time: 8000 lbf up, 8500 lbf out, 9500 lbf at 42 degrees between the two, 5000
lbf in of twist; the bracket to beat weighs 2033 g, the winner weighed 327 g (Whalen, Beyene, Mueller: SimJEB, 2021, for the
model of the bolts and the pin; the challenge's own page for the rest). The outer size is that of the original (about 178 x 108 x 63
mm); where exactly the holes sit was read off pictures, so the mass can be compared roughly, not to the gram.

Judged by the ordinary Static Stress study of the finished solid: no load case above yield."""

import math
import os
import time

import FreeCAD as App
import Part

from fission180 import bodies, generative as gen, generative_core as core
from fission180 import simulation as sim
from Fission180Tests.headless import generative_check as gc

os.environ["FISSION180_GENERATIVE"] = "1"  # (what is still kept back is open here)

LBF, INCH = 4.4482216, 25.4
V = App.Vector
ORIGINAL, WINNER = 2.033, 0.327  # kg
LENGTH, WIDTH, HEIGHT = 178.0, 108.0, 63.0
BOLT, PIN = 0.375 * INCH + 0.8, 0.75 * INCH
PIN_AT = (89.0, 20.0, 47.0)  # along X between two lugs


def design(name="Bracket"):
    """(document, [bolt rings], [lugs], [what stays free])."""
    doc = App.newDocument(name)
    doc.UndoMode = 1
    rings = []
    for n, (x, y) in enumerate(((16, 16), (LENGTH - 16, 16), (28, WIDTH - 16), (LENGTH - 28, WIDTH - 16)), 1):
        shape = Part.makeCylinder(12, 9, V(x, y, 0)).cut(Part.makeCylinder(BOLT / 2, 9, V(x, y, 0)))
        rings.append(gc.body(doc, "Bolt %d" % n, shape))
    lugs, way = [], V(1, 0, 0)
    for n, x in enumerate((PIN_AT[0] - 26, PIN_AT[0] + 14), 1):
        at = V(x, PIN_AT[1], PIN_AT[2])
        shape = Part.makeCylinder(PIN / 2 + 6, 12, at, way).cut(Part.makeCylinder(PIN / 2, 12, at, way))
        lugs.append(gc.body(doc, "Lug %d" % n, shape))
    fork = Part.makeBox(28, 45, 40, V(PIN_AT[0] - 14, PIN_AT[1] - 22, PIN_AT[2] - 20))
    heads = [Part.makeCylinder(12, HEIGHT, V(b.Shape.BoundBox.Center.x, b.Shape.BoundBox.Center.y, 9)) for b in rings]
    away = [gc.body(doc, "Rod end", fork)] + [gc.body(doc, "Wrench %d" % (n + 1), s) for n, s in enumerate(heads)]
    room = gc.body(doc, "Package", Part.makeBox(LENGTH, WIDTH, HEIGHT))
    return doc, rings, lugs, away, room


def right_faces(rings, lugs):
    """The bracket is held and pushed inside its holes, and these are as published: looked at before anything is worked out."""
    import Part

    def inside(body_):
        return bodies.global_shape(body_).getElement(gc.hole(body_)[1])

    bolts, pins = [inside(b) for b in rings], [inside(b) for b in lugs]
    gc.check(all(isinstance(f.Surface, Part.Cylinder) for f in bolts + pins), "bracket: round faces")
    for f in bolts:
        gc.near(f.Surface.Radius, BOLT / 2, "bracket: a bolt hole's radius", 1e-6)
        gc.near(f.Area, math.pi * BOLT * 9, "bracket: its area", 1e-5)
    for f in pins:
        gc.near(f.Surface.Radius, 9.525, "bracket: the pin hole's radius", 1e-6)
        gc.near(f.Area, math.pi * PIN * 12, "bracket: its area", 1e-5)
    centre = [f.CenterOfMass for f in bolts]
    gc.near((centre[1] - centre[0]).Length, LENGTH - 32, "bracket: between the two bolts in front", 1e-6)
    gc.near((centre[3] - centre[2]).Length, LENGTH - 56, "bracket: between the two behind", 1e-6)
    gc.near((pins[1].CenterOfMass - pins[0].CenterOfMass).Length, 40.0, "bracket: between the lugs' middles", 1e-6)


def loads(study, rings, lugs):
    """The four published loads, half on each lug; the twist (about the vertical through the pin's middle) as two opposite
    pushes at the lugs."""
    holes = [gc.hole(b) for b in lugs]
    turn = math.radians(42.0)
    arm = (bodies.global_shape(lugs[1]).BoundBox.Center - bodies.global_shape(lugs[0]).BoundBox.Center).Length
    twist = 5000.0 * LBF * INCH / arm
    cases = [
        ("Up", [(holes, 8000 * LBF, [0, 0, 1])]),
        ("Out", [(holes, 8500 * LBF, [0, -1, 0])]),
        ("Slanted", [(holes, 9500 * LBF, [0, -math.sin(turn), math.cos(turn)])]),
        ("Twist", [([holes[0]], twist, [0, 1, 0]), ([holes[1]], twist, [0, -1, 0])]),
    ]
    first = sim.load_cases(study)[0]["id"]
    for label, pushes in cases:
        case = first if label == "Up" else sim.add_load_case(study, label)
        sim.add_item(study, "constraint", "fixed", [gc.hole(b) for b in rings], None, None, case)
        for on, force, way in pushes:
            sim.add_item(study, "load", "force", on, {"magnitude": force, "direction": "vector", "vector": way}, None, case)
    sim.rename_load_case(study, first, "Up") if hasattr(sim, "rename_load_case") else None


def main(detail="standard", ways=None, safety=1.1, keep=None, tries=core.TRIES):
    """tries: weights the real study may judge for each outcome."""
    core.TRIES = tries
    doc, rings, lugs, away, room = design()
    study = gen.create_study(doc, keep=rings + lugs, avoid=away, start=room)
    right_faces(rings, lugs)
    loads(study, rings, lugs)
    gen.change_settings(study, {
        "detail": detail, "materials": ["titanium"], "light": {"on": True, "safety": safety},
        "ways": ways or {"free": {"on": True}, "print": {"on": True, "up": ["+z"]}},
    })  # fmt: skip
    print("bracket materials", gen.materials(study), flush=True)
    print("bracket precheck", gen.precheck(study), flush=True)
    start, said = time.time(), [""]
    run = gen.generate(study)

    def tell():
        now = "%s: %s" % (run.now.title, run.now.words) if run.now is not None else ""
        if now != said[0]:
            said[0] = now
            print("  %6.0f s  %s" % (time.time() - start, now), flush=True)

    run.wait(7200, tell)
    for task in run.tasks:
        print("bracket task", core.way_text(task.wish["making"]), task.state, task.words, flush=True)
    for row in gen.rows(study):
        print("bracket outcome", {k: row.get(k) for k in ("title", "mass", "safety", "movement", "stress", "state", "why", "cases", "make")}, flush=True)
        print("bracket %s %s: %.0f g, %.0f %% less than the original, safety factor %.2f against yield"
              % ("ok" if row["state"] == core.MEETS and row["mass"] < 0.5 * ORIGINAL else "BAD", row["title"], 1e3 * row["mass"],
                 100 * (1 - row["mass"] / ORIGINAL), row["safety"] or 0), flush=True)  # fmt: skip
    if keep:
        doc.saveAs(keep)
    print("bracket done %.0f s" % (time.time() - start), flush=True)
    return doc, study
