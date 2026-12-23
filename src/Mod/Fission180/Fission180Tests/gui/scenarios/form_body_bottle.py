# SPDX-License-Identifier: LGPL-2.1-or-later
"""A bottle with a handle made with clicks only (FORM), then used as any body.

A  Create Form; Cylinder, 60 across and 120 high on the Top plane, 8 x 6 faces; Fill Hole above and
   below, Crease round the bottom: a closed body that stands flat.
B  Edit Form with Alt: a face high up and one low down on the same side pulled out, each with four new
   faces round it.
C  Bridge from the upper arm's underside to the lower arm's top: a handle one can put a hand through.
D  Finish Form; a Shell (it comes first: the handle's roots bend tightly); the bottom's edge filleted;
   Export as STL; a hole cut out of it; 3D Print; the form opened again from the timeline, a face pulled
   out: shell, fillet and hole follow."""

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h

keep = {}


def a_open():
    h.ribbon("Create Form")


def a_top():
    keep["faces"] = len(f.cage().faces)
    h.check("48 faces", keep["faces"] == 48, keep["faces"])
    fb.clean()
    s.menu("MODIFY", "Fill Hole")


def a_top_edge():
    f.click("edges", f.nearest("edges", 11.5, -27.7, 120))


def a_ok():
    h.shot("fill")
    h.task_button("OK")


def a_bottom():
    f.session().clear()
    fb.look_from("below")
    s.menu("MODIFY", "Fill Hole")


def a_bottom_edge():
    f.click("edges", f.nearest("edges", 11.5, -27.7, 0))


def a_flat():
    f.session().clear()
    s.menu("MODIFY", "Crease")


def a_rim():
    fb.look_from("viewBottom")
    for x, y in ((11.5, 27.7), (27.7, 11.5)):
        for across, along in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            f.click("edges", f.nearest("edges", across * x, along * y, 0))
    h.shot("crease")


def b_edit():
    c = f.cage()
    count = {}
    for face in c.faces:
        for a, z in zip(face, face[1:] + face[:1]):
            count[frozenset((a, z))] = count.get(frozenset((a, z)), 0) + 1
    h.check("closed", set(count.values()) == {2} and not c.problems(), c.problems())
    h.check("8 creases below", len(c.creases) == 8, len(c.creases))
    fb.clean()
    h.ribbon("Edit Form")


def b_upper():
    f.choose("space", "Selection Space")
    keep["upper"] = f.nearest("faces", 30, -10, 90)
    f.click("faces", keep["upper"])


def b_pull():
    f.drag_arrow(2, 28, f.ALT)


def b_lower():
    keep["lower"] = f.nearest("faces", 30, -10, 30)
    f.click("faces", keep["lower"])


def b_ok():
    h.shot("arms")
    h.task_button("OK")


def middle(n):
    c = f.cage()
    return c.points[list(c.faces[n])].mean(0)


def arm_side(arm, up):
    """The face of an arm that looks up or down."""
    c = f.cage()
    beside = [n for n, face in enumerate(c.faces) if n != arm and len(set(face) & set(c.faces[arm])) == 2]
    return (max if up else min)(beside, key=lambda n: middle(n)[2])


def c_bridge():
    h.check("two arms", min(middle(keep[k])[0] for k in ("upper", "lower")) > 38,
            [middle(keep[k]) for k in ("upper", "lower")])  # fmt: skip
    f.session().clear()
    fb.look_from("below")
    s.menu("MODIFY", "Bridge")


def c_under():
    keep["under"], keep["over"] = arm_side(keep["upper"], False), arm_side(keep["lower"], True)
    f.click("faces", keep["under"])


def c_turn():
    h.check("the underside is picked", f.picked("faces") == [keep["under"]], f.picked("faces"))
    fb.look_from("viewIsometric")


def c_next():
    s.click_box("side two")
    f.click("faces", keep["over"])


def c_ok():
    f.field("faces").setValue(2)
    h.shot("bridge")
    h.task_button("OK")


def d_shape():
    c = f.cage()
    h.check("one body with a way through", len(f.session().visit.bodies) == 1 and euler(c) == 0, (len(f.session().visit.bodies), euler(c)))
    fb.clean()
    h.shot("bottle")


def euler(c):
    return len(c.points) - len(list(c.edges())) + len(c.faces)


def d_face():
    f.click("faces", f.nearest("faces", -10, -30, 70))  # (away from the handle: its roots bend tightly as it is)


def d_pull():
    f.choose("space", "Selection Space")
    f.drag_arrow(2, 8)


h.run("form_body_bottle", [
    s.new_design("FormBottle"), a_open,
    *f.make("Cylinder", {"diameter": 60.0, "height": 120.0, "diameter_faces": 8, "height_faces": 6}),
    a_top, a_top_edge, a_ok, a_bottom, a_bottom_edge, a_ok, a_flat, a_rim, a_ok,
    b_edit, b_upper, b_pull, b_lower, b_pull, b_ok,
    c_bridge, c_under, c_turn, c_next, c_ok, d_shape,
    *fb.after("bottle", (11.5, -27.7, 0), 1, (-5, -5, 5, 5), 150, [d_face, d_pull], view="below",
              shell=((-12, 0, 0), "below", 1.5), shell_first=True),
], paced_by="state")  # fmt: skip
