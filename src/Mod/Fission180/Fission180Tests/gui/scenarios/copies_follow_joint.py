# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part that a joint moves takes its copies along (2026-12-29). An arm stands on a plate, joined to its top; the arm
has a Mirror and a row of copies (Pattern Type Components). The plate's height is the user parameter Thick = 5 mm.

Change Parameters, Thick 8: the joint lifts the arm by 3 mm, and its three copies at once with it: they stayed down
until something else was computed. Nothing is left to compute. Ctrl+Z: all of them down again; Ctrl+Y: up. The design
is made by script, the parameter is changed by real input.

Then the arm is joined to the top of its own image, which can never fit: the program comes to rest all the same, no
undo step stays open, and Ctrl+Z puts the arm and its copies back on the plate."""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import params_steps as ps

V = App.Vector
state = {}


def doc():
    return App.ActiveDocument


def make():
    from fission180 import component_pattern, components, joints, parameters

    parameters.add_user(doc(), "Thick", "mm", "5")
    parts, made = [], []
    for name, size, place in (("Plate", (60, 20, 5), (0, 0, 0)), ("Arm", (4, 4, 10), (10, 5, 5))):
        parts.append(components.new_component(doc(), name))
        made.append(components.new_body_in(doc(), parts[-1], name + "Body"))
        box = made[-1].newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = size
        parts[-1].Placement.Base = V(*place)
        doc().recompute()
    plate, arm = parts
    doc().PlateBox.setExpression("Height", "Parameters.Thick")
    doc().recompute()
    joints.ground(plate)
    sides = [joints.Pick(made[1], arm, "Face5"), joints.Pick(made[0], plate, "Face6")]
    joints.create_joint(doc(), "rigid", *[x for side in sides for x in (side, joints.snap_candidates(side)[0])])
    doc().recompute()
    lines = {f.Role: f for f in plate.Origin.OriginFeatures}
    of = {"pattern_type": "components", "objects": [(arm, "")]}
    mirror = component_pattern.build("mirror", dict(of, plane=(lines["YZ_Plane"], "")))
    component_pattern.build(
        "rectangular",
        dict(of, direction=(lines["X_Axis"], ""), quantity=3, distance=30.0, distribution="extent"),
    )
    doc().recompute()
    doc().clearUndos()
    state.update(plate=made[0].Name, arm=arm.Name, body=made[1].Name, mirror=mirror.Name)


def feet():
    """How high the arm and its copies stand."""
    from fission180 import bodies

    found = [b for b in bodies.present_bodies(doc()) if b.Name != state["plate"]]
    return sorted(round(bodies.global_shape(b).BoundBox.ZMin, 4) + 0.0 for b in found)


def stand(height, when):
    from fission180 import edit_marker

    h.check("%s: the arm and its three copies stand at %g" % (when, height), feet() == [height] * 4, feet())
    waiting = [o.Name for o in edit_marker._to_compute(doc())]
    h.check("%s: nothing is left to compute" % when, not waiting, waiting)


def made():
    stand(5.0, "as made")


def lifted():
    j.no_dialog("Change Parameters")
    stand(8.0, "Thick 8")
    s.undo()


def undone():
    stand(5.0, "Ctrl+Z")
    s.redo()


def redone():
    stand(8.0, "Ctrl+Y")


def thicker():
    stand(12.0, "Thick 12")


class Recomputes:
    def __init__(self):
        self.count = 0

    def slotRecomputedDocument(self, _doc):
        self.count += 1


def onto_its_own_image():
    from fission180 import component_pattern, components, joints

    state["seen"] = Recomputes()
    App.addDocumentObserver(state["seen"])
    arm, body = doc().getObject(state["arm"]), doc().getObject(state["body"])
    image = component_pattern.copies(doc().getObject(state["mirror"]))[0]
    state["steps"] = doc().UndoCount
    doc().openTransaction("Join to its image")  # (FreeCAD opens one of its own for what is deleted outside of any)
    joints.delete_joint(joints.joints_of(arm)[0])
    sides = [joints.Pick(body, arm, "Face5"), joints.Pick(components.bodies_in(doc(), image)[0], image, "Face6")]
    joints.create_joint(doc(), "rigid", *[x for side in sides for x in (side, joints.snap_candidates(side)[0])])
    doc().recompute()
    doc().commitTransaction()


def at_rest():
    App.removeDocumentObserver(state["seen"])
    h.check("a part joined to its own image: the program rests", state["seen"].count <= 8, state["seen"].count)
    left = (doc().HasPendingTransaction, App.getActiveTransaction(), doc().UndoCount - state["steps"])
    h.check("...with one undo step, and none left open", left == (False, None, 1), left)
    s.undo()


def back_on_the_plate():
    stand(12.0, "Ctrl+Z of that")


steps = [s.new_design("CopiesFollowJoint"), make, made]
steps += ps.change("thick8", ("Thick", "8")) + [lifted, undone, redone]
steps += ps.change("thick12", ("Thick", "12")) + [thicker]
steps += [onto_its_own_image, at_rest, back_on_the_plate]

h.run("copies_follow_joint", steps, paced_by="state")
