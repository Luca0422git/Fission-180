# SPDX-License-Identifier: LGPL-2.1-or-later
"""Component colours of copies, real input (bug hunt 2026-12-18). In Fusion a pasted copy is
the same component as its original: Display Component Colors draws it in the original's
colour and Cycle Component Color changes them together (Autodesk forum, "Component color
cycling": a pasted component takes the original's colour). Fission 180 gave every copy a
colour of its own, and cycling the original left its copies as they were.

The design (by script, the subject is the colours): components Arm and Base with a box
each, and a copy of Arm (as Paste and Create Copy make it).

  A  INSPECT > Display Component Colors: the copy's body is drawn in Arm's colour; Base has
     another.
  B  Right-click the copy's row > Cycle Component Color: Arm and its copy take the same new
     colour, one Base does not have; Undo: both back; Redo.
  C  Right-click Arm > Cycle Component Color: the copy follows again.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as ti

S = {}
ENTRY = "Cycle Component Color"


def cc():
    from fission180 import component_colors_ui

    return component_colors_ui


def doc():
    return App.ActiveDocument


def drawn(component):
    """The colour ("#rrggbb") the bodies of `component` are drawn in."""
    from fission180 import components

    body = components.bodies_in(doc(), component, recursive=True)[0]
    return cc().hex_of(cc().color_of(doc(), body))


def box_in(label, name, at):
    from fission180 import components

    d = doc()
    body = d.addObject("PartDesign::Body", name)
    box = d.addObject("PartDesign::AdditiveBox", name + "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = 20, 20, 10
    box.Placement.Base = App.Vector(*at)
    d.recompute()
    return components.from_bodies(d, [body], label=label)[0]


def setup():
    from fission180 import instances

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ColorCopies")
    S["arm"] = box_in("Arm", "ArmBody", (0, 0, 0))
    S["base"] = box_in("Base", "BaseBody", (40, 0, 0))
    d = doc()
    d.openTransaction("Paste")
    S["copy"] = instances.make_instance(
        S["arm"], placement=App.Placement(App.Vector(0, 40, 0), App.Rotation())
    )
    d.commitTransaction()
    d.recompute()
    h.check("a copy of Arm", instances.source_of(S["copy"]) is S["arm"], S["copy"].Label)
    h.fit()


# -- A --------------------------------------------------------------------------------------------
def a_colors():
    h.click_empty()
    s.menu("INSPECT", "Display Component Colors")


a_colors.done = lambda: cc().is_on()
a_colors.done_what = "component colours are drawn"


def a_check():
    h.check(
        "A the copy is drawn in Arm's colour",
        drawn(S["copy"]) == drawn(S["arm"]),
        (drawn(S["copy"]), drawn(S["arm"])),
    )
    h.check("A Base has another", drawn(S["base"]) != drawn(S["arm"]))
    S["first"] = drawn(S["arm"])
    h.shot("A-colours")


# -- B --------------------------------------------------------------------------------------------
def b_cycle():
    entries = [text for text, _on in ti.row_menu_entries(S["copy"].Label)]
    h.check("B the copy's menu offers Cycle Component Color", ENTRY in entries, entries)
    ti.row_menu(S["copy"].Label, ENTRY)


b_cycle.done = lambda: drawn(S["copy"]) != S["first"]
b_cycle.done_what = "the copy has another colour"


def b_cycled():
    h.check(
        "B Arm and its copy take the same new colour",
        drawn(S["arm"]) == drawn(S["copy"]) != S["first"],
        (drawn(S["arm"]), drawn(S["copy"])),
    )
    h.check("B one Base does not have", drawn(S["base"]) != drawn(S["arm"]))
    S["second"] = drawn(S["arm"])
    s.undo()


b_cycled.done = lambda: drawn(S["arm"]) == S["first"]
b_cycled.done_what = "Undo gave Arm its first colour back"


def b_undone():
    h.check("B Undo: the copy back too", drawn(S["copy"]) == S["first"], drawn(S["copy"]))
    s.redo()


b_undone.done = lambda: drawn(S["arm"]) == S["second"]
b_undone.done_what = "Redo cycled the colour again"


def b_redone():
    h.check("B Redo: the copy too", drawn(S["copy"]) == S["second"], drawn(S["copy"]))


# -- C --------------------------------------------------------------------------------------------
def c_cycle():
    ti.row_menu(S["arm"].Label, ENTRY)


c_cycle.done = lambda: drawn(S["arm"]) != S["second"]
c_cycle.done_what = "Arm has another colour"


def c_cycled():
    h.check(
        "C the copy follows Arm",
        drawn(S["copy"]) == drawn(S["arm"]) != S["second"],
        (drawn(S["arm"]), drawn(S["copy"])),
    )


# -- the colours are drawn on what the body is drawn from: no triangle is read (5 s in a big design) ------
def _width_drawn(component):
    """From where to where (x) the faces in the colour of `component` go."""
    from pivy import coin

    node, colour = cc().node_of(doc()), drawn(component)
    for i in range(node.getNumChildren()):
        body = node.getChild(i)
        if not body.isOfType(coin.SoSeparator.getClassTypeId()):
            continue
        if cc().hex_of(body.getChild(0).diffuseColor[0].getValue()) == colour:
            look = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(400, 400))
            look.apply(body)
            box = look.getBoundingBox()  # (held: what getMin gives is a part of it)
            return round(box.getMin().getValue()[0], 3), round(box.getMax().getValue()[0], 3)
    return None


def c_change():
    from fission180 import surface_analysis as sa

    S["made"], S["mesh"] = [], sa.mesh

    def counted(owner, *args, **kwargs):
        S["made"].append(owner.Name)
        return S["mesh"](owner, *args, **kwargs)

    sa.mesh = counted
    doc().openTransaction("Wider")
    doc().BaseBodyBox.Length = 30
    doc().commitTransaction()
    doc().recompute()


c_change.done = lambda: _width_drawn(S["base"]) == (40.0, 70.0)
c_change.done_what = "Base is drawn as wide as it is now"


def c_changed():
    doc().openTransaction("Along")
    S["base"].Placement.Base = App.Vector(5, 0, 0)
    doc().commitTransaction()
    doc().recompute()


c_changed.done = lambda: _width_drawn(S["base"]) == (45.0, 75.0)
c_changed.done_what = "Base is drawn where it was moved to"


def c_moved():
    from fission180 import surface_analysis as sa

    sa.mesh = S["mesh"]
    h.check("C no body's triangles were read for it", not S["made"], S["made"])
    S["made"] = None


# -- D --------------------------------------------------------------------------------------------
def d_delete():
    """Another component goes: the ones made after it keep their colours (they moved on)."""
    S["pin"] = box_in("Pin", "PinBody", (80, 0, 0))
    S["pin_colour"] = drawn(S["pin"])
    d = doc()
    base = S.pop("base")
    names = [o.Name for o in base.OutListRecursive if o.InListRecursive.count(base)] + [base.Name]
    d.openTransaction("Delete")
    for name in names:
        if d.getObject(name) is not None:
            d.removeObject(name)
    d.commitTransaction()
    d.recompute()
    h.check("D Pin keeps its colour", drawn(S["pin"]) == S["pin_colour"], drawn(S["pin"]))
    h.check("no pop-ups", not h.popups(), h.popups())


h.run(
    "component_color_copies",
    [
        setup,
        a_colors,
        a_check,
        b_cycle,
        b_cycled,
        b_undone,
        b_redone,
        c_cycle,
        c_cycled,
        c_change,
        c_changed,
        c_moved,
    ]
    + [d_delete],
    paced_by="state",
)
