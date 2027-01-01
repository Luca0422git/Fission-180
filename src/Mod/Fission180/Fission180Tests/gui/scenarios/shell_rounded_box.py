# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shell a box whose top edges are rounded, open at the top: the everyday enclosure (found
by the 2026-12-17 bug hunt). OpenCASCADE's thick solid gives up where the opening meets a
round smoothly, so every wall was refused ("too thick", even 0.5 mm) and OK did nothing;
Fission 180 now cuts the same walls out of the part (shelling._rim). Only real input.

Box 40 x 30 x 10 (sketch, E, 10, OK). F, click the top face (its 4 edges), 2, OK.
Shell, click the flat top face: Tangent Chain (on, as in Fusion) also takes the rounds and
the four sides beyond them. Only the floor is left then, 1 mm thick (refused until 2027-01-01),
and the dialog says why and how to take only the top. Tangent Chain off: the 1 mm preview,
then 1.5 typed; 5 typed builds with sharp inside corners (Fusion's result; it was refused
past the rounds' 2 mm); 12 stops at the largest that fits, 9.99 (the part is 10 high;
Luca's rule); 1.5 again, OK: the preview is what is made, by Fission 180's own shell
step, nothing in error. Ctrl+Z, Ctrl+Y. Edited from the timeline: Direction Outside (sharp
corners: the box grown t with rounds 2 + t, the rim standing t over the opening; refused
before 2026-12-18), then Inside 1 mm.

Volumes by hand: a box L x W x H with rounds r on its top edges is
Vf = LWH - r^2 (1 - pi/4) 2 (L + W) + 4 r^3 (5/3 - pi/2); the shell open at the top is
Vf(40, 30, 10, 2) - Vf(40 - 2t, 30 - 2t, 10 - 2t, 2 - t) - 36 x 26 x t (the part shrunk by
t, and the slab between the opening and the shrunk top)."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import fillet2_steps as f2
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import shell_draft_steps as sd
from Fission180Tests.gui import timeline_input as tl

V = App.Vector
s = {}
TOP = V(20, 15, 10)


def vf(length, width, height, r):
    return length * width * height - b.spandrel(r) * 2 * (length + width) + 4 * b.corner(r)


def open_top(t):
    return vf(40, 30, 10, 2) - vf(40 - 2 * t, 30 - 2 * t, 10 - 2 * t, 2 - t) - 36 * 26 * t


def sharp_inside(t):
    """Thicker than the 2 mm rounds: the inside is a sharp box (40 - 2t) x (30 - 2t) x (10 - t)."""
    return vf(40, 30, 10, 2) - (40 - 2 * t) * (30 - 2 * t) * (10 - t)


def msg(p):
    return p.message.text() if p is not None else ""


def note(p):
    return p.limit_label.text() if p is not None and p.limit_label.isVisible() else ""


def fillet():
    Gui.Selection.clearSelection()
    h.press("f")


def fillet_top():
    h.click(TOP)


def fillet_radius():
    p = b.blend_panel()
    if h.check("Fillet open", p is not None):
        b.type_into(p.radius.widget, "2")


def fillet_ok():
    h.task_button("OK")


def rounded():
    v = h.solid_volume()
    h.check("the top edges rounded 2 mm", b.close(v, vf(40, 30, 10, 2)), v)
    Gui.Selection.clearSelection()
    h.ribbon("Shell")


def shell_top():
    h.click(TOP)


def chained():
    p = sd.shell_panel()
    text = msg(p)
    h.check(
        "Tangent Chain on (Fusion's default) took the rounds and the sides too",
        p is not None and p.tangent.isChecked() and len(p.names()) == 9,
        p and p.names(),
    )
    v = h.solid_volume()
    h.check("what is left is the floor, 1 mm thick (refused until 2027-01-01)", b.close(v, 40 * 30 * 1.0), v)
    h.check(
        "the dialog says Tangent Chain took them and how to take only the top",
        "Tangent Chain also takes away the 8 faces" in text and "turn Tangent Chain off" in text,
        text,
    )
    if p:
        f2.click_check(p.tangent)


def one_mm():
    p = sd.shell_panel()
    h.check("Tangent Chain off: only the top face", p is not None and len(p.names()) == 1)
    h.check("1 mm: no refusal", msg(p) == "", msg(p))
    v = h.solid_volume()
    h.check("1 mm preview: the open box", b.close(v, open_top(1.0)), (v, open_top(1.0)))
    if p:
        b.type_into(p.inside.widget, "1.5")


def one_and_half():
    p = sd.shell_panel()
    h.check("1.5 mm: no refusal", msg(p) == "", msg(p))
    v = h.solid_volume()
    h.check("1.5 mm preview", b.close(v, open_top(1.5)), (v, open_top(1.5)))
    if p:
        b.type_into(p.inside.widget, "5")


def thicker():
    p = sd.shell_panel()
    h.check("5 mm (thicker than the rounds): no refusal", msg(p) == "" and note(p) == "", (msg(p), note(p)))
    v = h.solid_volume()
    h.check("5 mm: the inside has sharp corners, as in Fusion", b.close(v, sharp_inside(5)), (v, sharp_inside(5)))
    if p:
        b.type_into(p.inside.widget, "12")


def past():
    p = sd.shell_panel()
    text = note(p)
    h.check(
        "12 mm stops at the largest that fits (the part is 10 high)",
        "12 mm does not fit: limited to 9.99 mm" in text,
        (text, msg(p)),
    )
    v = h.solid_volume()
    h.check("the preview is that wall", b.close(v, sharp_inside(9.99), 1e-6), (v, sharp_inside(9.99)))
    if p:
        b.type_into(p.inside.widget, "1.5")


def back():
    p = sd.shell_panel()
    h.check("1.5 again", msg(p) == "" and b.close(h.solid_volume(), open_top(1.5)))
    h.task_button("OK")


def made():
    from fission180 import shelling

    v = h.solid_volume()
    h.check("OK made the 1.5 mm shell", b.close(v, open_top(1.5)), v)
    shells = sd.shells()
    h.check("one Shell step", len(shells) == 1, [o.Label for o in shells])
    h.check(
        "Fission 180's own shell step (FreeCAD's Thickness gives up here)",
        bool(shells) and shelling.is_own(shells[0]),
        shells and shells[0].TypeId,
    )
    bad = [o.Label for o in App.ActiveDocument.Objects if "Invalid" in o.State]
    h.check("nothing in error", not bad, bad)
    h.check("valid solid", h.body().Shape.isValid())
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone():
    h.check("Ctrl+Z: the rounded box", b.close(h.solid_volume(), vf(40, 30, 10, 2)))
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


def redone():
    h.check("Ctrl+Y: the shell", b.close(h.solid_volume(), open_top(1.5)), h.solid_volume())
    h.fit()
    tl.double_click("Shell 1")


def edit():
    p = sd.shell_panel()
    if h.check("the shell opens for editing", p is not None):
        b.choose(p.direction, "Outside")


def outside():
    p = sd.shell_panel()
    h.check("Outside, Sharp: no refusal", msg(p) == "", msg(p))
    v = h.solid_volume()
    t = p.outside.value() if p else 0.0
    want = vf(40 + 2 * t, 30 + 2 * t, 10 + 2 * t, 2 + t) - vf(40, 30, 10, 2) - 36 * 26 * t
    h.check("Outside: the box grown with sharp corners, rounds 2 + t", b.close(v, want), (v, want, t))
    if p:
        b.choose(p.direction, "Inside")


def inside_again():
    p = sd.shell_panel()
    if p:
        b.type_into(p.inside.widget, "1")


def edit_ok():
    p = sd.shell_panel()
    h.check("1 mm: no refusal", msg(p) == "", msg(p))
    h.task_button("OK")


def end():
    v = h.solid_volume()
    h.check("edited to 1 mm", b.close(v, open_top(1.0)), (v, open_top(1.0)))
    bad = [o.Label for o in App.ActiveDocument.Objects if "Invalid" in o.State]
    h.check("nothing in error", not bad, bad)
    h.check("dialog closed", not Gui.Control.activeDialog())


h.run(
    "shell_rounded_box",
    b.box_steps("ShellRoundedBox")
    + [
        fillet,
        fillet_top,
        fillet_radius,
        fillet_ok,
        rounded,
        shell_top,
        chained,
        one_mm,
        one_and_half,
        thicker,
        past,
        back,
        made,
        undone,
        redone,
        edit,
        outside,
        inside_again,
        edit_ok,
        end,
    ],
    paced_by="state",
)
