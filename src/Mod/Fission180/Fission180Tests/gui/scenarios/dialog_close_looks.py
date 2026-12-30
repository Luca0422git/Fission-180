# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dialog that closes works the look of each body out once (2026-12-29): OK and Cancel did it twice, which a large
design feels at every dialog. Two parts made by script, the plate red, the block blue; then only real input.

J, Cancel. J, a click on each part, OK: the block stands on the plate. J, a click, Ctrl+Z: the dialog closes. J, then
Edit > Undo with the dialog open: the joint is gone and the dialog closed. Each time every look is worked out once, no
more and no less, and the parts are red and blue."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j

V = App.Vector
LOOKS = {"Plate": (0.8, 0.08, 0.08), "Block": (0.1, 0.28, 0.8)}
state = {}


def doc():
    return App.ActiveDocument


def body(name):
    return doc().getObject(state[name])


def make():
    from fission180 import appearance, components

    for name, size, x in (("Plate", (40, 30, 10), 0), ("Block", (20, 10, 20), 50)):
        part = components.new_component(doc(), name)
        made = components.new_body_in(doc(), part, name + "Body")
        box = made.newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = size
        part.Placement.Base = V(x, 0, 0)
        doc().recompute()
        appearance.set_body(made, appearance.custom(LOOKS[name]))
        state[name] = made.Name
    doc().clearUndos()
    h.fit()


def shown(name):
    return tuple(round(c, 2) for c in body(name).Tip.ViewObject.ShapeAppearance[0].DiffuseColor[:3])


def count():
    """From here on: how often each look is worked out."""
    from fission180 import appearance

    if "apply" not in state:
        state["apply"] = appearance.apply

        def apply(body, *args, **kwargs):
            state["worked"][body.Name] = state["worked"].get(body.Name, 0) + 1
            return state["apply"](body, *args, **kwargs)

        appearance.apply = apply
    state["worked"] = {}


def closed(when):
    j.no_dialog(when)
    h.check("%s: each look worked out once" % when, sorted(state["worked"].values()) == [1, 1], state["worked"])
    looks = {name: shown(name) for name in LOOKS}
    h.check("%s: a red plate and a blue block" % when, looks == {n: tuple(c) for n, c in LOOKS.items()}, looks)


def nothing_picked():
    count()
    j.cancel()


def cancelled():
    closed("Cancel")


def block_top():
    h.click(j.BLOCK_TOP)


def plate_top():
    h.click(j.PLATE_TOP)


def finish():
    count()
    j.ok()


def joined():
    closed("OK")
    h.check("a joint was made", len(j.joint_list()) == 1, j.joint_list())
    state["steps"] = doc().UndoCount


def ctrl_z():
    count()
    s.undo()


def given_up():
    closed("Ctrl+Z in the dialog")
    h.check("...takes back the dialog alone", doc().UndoCount == state["steps"], doc().UndoNames)


def edit_undo():
    count()
    Gui.runCommand("Std_Undo")


def undone():
    closed("Edit > Undo with the dialog open")
    h.check("...and the joint is gone", not j.joint_list(), j.joint_list())


steps = [s.new_design("DialogCloseLooks"), make]
steps += [j.press_j, nothing_picked, cancelled]
steps += [j.press_j, block_top, plate_top, finish, joined]
steps += [j.press_j, block_top, ctrl_z, given_up]
steps += [j.press_j, edit_undo, undone]

h.run("dialog_close_looks", steps, paced_by="state")
