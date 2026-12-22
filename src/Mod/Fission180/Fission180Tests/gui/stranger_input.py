# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger who draws quickly (the stranger_* scenarios): real mouse and keyboard through
beginner_input, but every click lands a few pixels beside what was meant (the same few in every
run), and the clicks, keys and seconds of each sketch are counted and written to
stranger-<name>.md next to the other output. Not a scenario itself."""

import os
import random
import time

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import x_input as x

V = App.Vector
CARELESS = 4  # pixels beside
PALETTE = 390  # pixels at the right of the view, under the Sketch Palette
rng = random.Random(180)
count = {"clicks": 0, "keys": 0, "start": 0.0, "name": ""}
notes = []


def begin(name):
    count.update(clicks=0, keys=0, start=time.monotonic(), name=name)


def end():
    """The line of the report for the sketch begun."""
    seconds = time.monotonic() - count["start"]
    text = "%s: %d clicks, %d keys, %.0f s" % (
        count["name"],
        count["clicks"],
        count["keys"],
        seconds,
    )
    note(text)
    path = os.path.join(os.environ.get("FISSION180_SMOKE_OUT") or os.getcwd(), "stranger-notes.md")
    with open(path, "a", encoding="utf-8") as out:
        out.write("- " + text + "\n")


def note(text):
    notes.append(text)
    print("[Fission 180] stranger: %s" % text, flush=True)


def beside(point, careless=CARELESS):
    return QtCore.QPoint(
        point.x() + rng.randint(-careless, careless),
        point.y() + rng.randint(-careless, careless),
    )


def at(px, py, held=(), careless=CARELESS):
    """Click about there in the open sketch (millimetres); returns where the click really was
    (millimetres)."""
    count["clicks"] += 1
    meant = b.pixel(px, py)
    spot = beside(meant, careless)
    size = one_pixel()
    x.click(spot, held=held)
    h.settle()
    return px + (spot.x() - meant.x()) * size, py - (spot.y() - meant.y()) * size


def one_pixel():
    """Millimetres per pixel of the view (Qt's pixels)."""
    a, c = b.pixel(0, 0), b.pixel(10, 0)
    return 10.0 / max(1.0, abs(c.x() - a.x()))


def exact(px, py, held=()):
    at(px, py, held, 0)


def drag(a, c, careless=CARELESS):
    count["clicks"] += 1
    x.press_drag_release(beside(b.pixel(*a), careless), beside(b.pixel(*c), careless))
    h.settle()


def on_part(px, py, pz, held=()):
    count["clicks"] += 1
    b.on_part(px, py, pz, held)
    h.settle()


def typed(text):
    count["keys"] += len(text)
    b.type_text(text)
    h.settle()


def key(name, *held):
    count["keys"] += 1
    b.key(name, *held)
    h.settle()


def menu(group, label):
    count["clicks"] += 2
    si.menu_item(group, label)
    h.settle()


def button(words):
    count["clicks"] += 1
    b.button(words)
    h.settle()


def plane(role):
    count["clicks"] += 2
    b.plane(role)


def operation(name):
    """The Extrude dialog's Operation chosen (it proposes Cut where the profile lies in a body)."""
    from Fission180Tests.gui import dialog_input as di

    count["clicks"] += 2
    di.choose(b.panel().operation, name)
    h.settle()


def finish():
    count["clicks"] += 1
    b.finish()


def frame(x0, y0, x1, y1):
    """Zoom and pan until this part of the sketch fills the view, as a person does with the
    wheel (set at once here)."""
    import FreeCADGui as Gui

    sk = h.in_sketch()
    view = Gui.ActiveDocument.ActiveView
    wide, high = view.getSize()
    free = wide - PALETTE  # (the Sketch Palette lies over the right of the view)
    scale = max((x1 - x0) / (0.85 * free), (y1 - y0) / (0.8 * high))  # mm per pixel
    middle = V((x0 + x1) / 2.0 + scale * PALETTE / 2.0, (y0 + y1) / 2.0, 0)
    centre = sk.getGlobalPlacement().multVec(middle)
    camera = view.getCameraNode()
    away = view.getViewDirection() * -max(200.0, 3 * (x1 - x0))
    camera.position.setValue(*(centre + away))
    camera.height.setValue(scale * high)
    h.view_still()


def state(where=""):
    """What the open (or given) sketch holds, in words, noted."""
    sk = h.in_sketch()
    if sk is None:
        note("%s: no sketch is open" % where)
        return None
    kinds = {}
    for g in sk.Geometry:
        name = g.TypeId.replace("Part::Geom", "")
        kinds[name] = kinds.get(name, 0) + 1
    cons = {}
    for c in sk.Constraints:
        cons[c.Type] = cons.get(c.Type, 0) + 1
    code = sk.solve()
    note(
        "%s: curves %s; constraints %s; free %d; solve %d, conflicts %s, redundant %s"
        % (
            where,
            kinds,
            cons,
            sk.DoF,
            code,
            list(sk.ConflictingConstraints),
            list(sk.RedundantConstraints),
        )
    )
    return sk


def listed(where=""):
    """Every curve of the open sketch, noted (to see what a click really gave)."""
    for i, g in enumerate(h.in_sketch().Geometry):
        t = g.TypeId.replace("Part::Geom", "")
        if hasattr(g, "Radius"):
            text = "centre (%.2f, %.2f) r %.3f" % (g.Center.x, g.Center.y, g.Radius)
        elif hasattr(g, "StartPoint"):
            text = "(%.2f, %.2f) - (%.2f, %.2f)" % (
                g.StartPoint.x,
                g.StartPoint.y,
                g.EndPoint.x,
                g.EndPoint.y,
            )
        else:
            text = ""
        note(
            "  %s %d %s %s%s"
            % (
                where,
                i,
                t,
                text,
                " construction" if h.in_sketch().getConstruction(i) else "",
            )
        )


def tell(where):
    """The last words the pointer said."""
    from fission180 import commands

    note("%s: said %r" % (where, commands._TOLD["msg"]))
