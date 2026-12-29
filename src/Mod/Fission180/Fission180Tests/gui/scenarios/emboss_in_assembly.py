# SPDX-License-Identifier: LGPL-2.1-or-later
"""At the top of an assembly: the body there is empty, every part is in a component. As in Fusion a
command then takes the part that is clicked. Emboss alone looked at the empty body, said "make the part
first" and did not open.

A   CREATE > Emboss opens there; the circle and a face of a component that was moved: the disc stands on
    that part, exactly its area x the depth.
B   the step goes on one part: a face of another part is refused, by name.
C   OK: the step is in that part's timeline; the other part and the empty body are as they were; one Undo
    takes it back.
D   a design without any solid: Emboss still says that it needs a part.
E   every command of CREATE, CONSTRUCT and MODIFY, with nothing and with a face selected, opens at the top of
    an assembly what it opens in a design with one part, and says the same.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import text_input as ti

V = App.Vector
DISC = (10.0, 10.0, 4.0)  # the circle: centre x, y and radius, in the part
DEPTH = 0.6
AWAY = V(80, 20, 0)  # where the second part stands
s = {}


def panel():
    from fission180 import emboss_ui

    p = emboss_ui.EmbossPanel.last
    return p if p is not None and not p._closed and Gui.Control.activeDialog() else None


def embosses():
    return [o for o in App.ActiveDocument.Objects if getattr(o, "Fission180Type", "") == "Emboss"]


def near(a, b):
    return abs(a - b) <= 1e-6 * max(1.0, abs(b))


def part_with_block(doc, label, place):
    from fission180 import commands, components

    part = components.new_component(doc, label, None)
    components.set_active(part, doc)
    body = commands.ensure_body()
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    part.Placement = App.Placement(place, App.Rotation())
    return body


def build():
    import Part

    from fission180 import commands, components

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("EmbossAssembly")
    top = commands.ensure_body()  # (stays empty, as in a design that began with New Component)
    first = part_with_block(doc, "Base", V(0, 0, 0))
    second = part_with_block(doc, "Lid", AWAY)
    sketch = second.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = App.Placement(V(0, 0, 15), App.Rotation())
    sketch.addGeometry(Part.Circle(V(DISC[0], DISC[1], 0), V(0, 0, 1), DISC[2]))
    components.set_active(None, doc)
    doc.recompute()
    doc.clearUndos()
    s.update(doc=doc, top=top, first=first, second=second, sketch=sketch, volume=second.Shape.Volume)
    h.view().viewTop()
    h.view().fitAll()
    h.settle("the assembly")
    h.check("setup: the body at the top is the active one, and empty", commands.find_body() is top and top.Tip is None)


# -- A ------------------------------------------------------------------------------------------
def a_open():
    si.menu_item("CREATE", "Emboss")


def a_circle():
    p = panel()
    h.check("A Emboss opens at the top of an assembly", p is not None, h.popups())
    h.check("A and finds nothing wrong", p is not None and not p.message.text(), p and p.message.text())
    ti.click_sketch(s["sketch"], DISC[0], DISC[1])


def a_face():
    p = panel()
    h.check("A the circle is a profile", p is not None and len(p.profiles) == 1, p and p.profiles)
    h.click(AWAY + V(30, 24, 10))


def a_depth():
    h.caught_up(panel())
    p = panel()
    h.check("A the clicked face is taken", p is not None and len(p.face_names) == 1, p and p.message.text())
    h.check("A its part is the one worked on", p is not None and p.body is s["second"], p and p.body and p.body.Label)
    if p is not None:
        ui.type_into(p.depth.widget, "%g" % DEPTH)


def a_disc():
    h.caught_up(panel())
    got, want = s["second"].Shape.Volume - s["volume"], math.pi * DISC[2] ** 2 * DEPTH
    h.check("A the disc stands on it: area x depth", near(got, want), (got, want))
    h.shot("a-disc")


# -- B ------------------------------------------------------------------------------------------
def b_other_part():
    h.click(V(20, 15, 10))


def b_refused():
    h.caught_up(panel())
    p = panel()
    h.check("B a face of another part is not taken", p is not None and p.body is s["second"] and len(p.face_names) == 1)
    said = p.message.text() if p is not None else ""
    h.check("B and the dialog says on which part it works", s["second"].Label in said, said)


# -- C ------------------------------------------------------------------------------------------
def c_ok():
    h.task_button("OK")


def c_made():
    h.caught_up(panel())
    made = embosses()
    h.check("C OK made one step", len(made) == 1 and panel() is None, made)
    h.check("C in the part that was clicked", bool(made) and made[0] in s["second"].Group and s["second"].Tip is made[0])
    h.check("C the other part is as it was", near(s["first"].Shape.Volume, 12000.0), s["first"].Shape.Volume)
    h.check("C the body at the top is still empty", not s["top"].Group and s["top"].Tip is None, s["top"].Group)
    h.check("C one undo step", s["doc"].UndoCount == 1, s["doc"].UndoCount)
    Gui.runCommand("Std_Undo")


def c_undone():
    h.settle("the undo")
    h.check("C Undo takes it back", not embosses() and near(s["second"].Shape.Volume, s["volume"]))


# -- D ------------------------------------------------------------------------------------------
def d_nothing():
    from fission180 import commands

    doc = App.newDocument("EmbossNothing")
    commands.ensure_body()
    said, tell = [], commands.tell
    commands.tell = said.append
    try:
        Gui.runCommand("Fission180_Emboss")
        h.settle("Emboss to say so")
    finally:
        commands.tell = tell
    h.check("D without a solid Emboss does not open", not Gui.Control.activeDialog())
    h.check("D and says that it needs a part", len(said) == 1 and "part" in said[0], said)
    for name in (doc.Name, s["doc"].Name):
        App.closeDocument(name)


# -- E ------------------------------------------------------------------------------------------
DESIGNS = (("one part", None), ("assembly", "empty top"))
FINDS = ("panel", "opened", "message", "told")


def _design(name, kind):
    def step():
        sweep.s["design"] = kind
        sweep.build()
        s[name] = {}

    step.__name__ = "E the design: %s" % name
    return step


def _command(name, label, resolved):
    def step():
        from fission180 import commands

        for what in ("nothing", "face"):
            said, tell = [], commands.tell

            def noted(msg, *args, **kwargs):
                said.append(str(msg))
                return tell(msg, *args, **kwargs)

            commands.tell = noted
            try:
                sweep.one("%s, solid" % name, label, resolved, what, "esc")
            finally:
                commands.tell = tell
            found = dict(sweep.report[-1], told=said)
            found["opened"] = [x.split()[0] for x in found["opened"]]  # (without the names of what is edited)
            s[name]["%s, %s selected" % (label, what)] = {k: found[k] for k in FINDS}

    step.__name__ = "E %s: %s" % (name, label)
    step.timeout_s = 120
    return step


def e_commands():
    from fission180 import ribbon_config as cfg, ribbon_ui

    sweep.no_outside()
    available, found = set(Gui.listCommands()), []
    for tab in cfg.TABS:
        for group in tab["groups"] if tab["id"] == "solid" else ():
            for entry in cfg.iter_items(group["items"]) if group["title"] in ("CREATE", "CONSTRUCT", "MODIFY") else ():
                resolved = ribbon_ui.resolve(entry["command"], available)
                if resolved and resolved[0] != "__menu__" and entry["label"] != "Compute All":  # (it counts the steps)
                    found.append((entry["label"], resolved))
    h.check("E there are commands to try", len(found) > 60, len(found))
    steps = []
    for name, kind in DESIGNS:
        steps.append(_design(name, kind))
        steps += [_command(name, label, resolved) for label, resolved in found]
    h.add_steps(steps + [e_same])


def e_same():
    alone, assembly = (s[name] for name, _kind in DESIGNS)
    h.check("E every command was tried in both", alone and sorted(alone) == sorted(assembly), (len(alone), len(assembly)))
    for case, want in alone.items():
        got = assembly.get(case)
        h.check("E the same at the top of an assembly: %s" % case, got == want, "one part: %s; assembly: %s" % (want, got))


h.run(
    "emboss_in_assembly",
    [
        build,
        a_open,
        a_circle,
        a_face,
        a_depth,
        a_disc,
        b_other_part,
        b_refused,
        c_ok,
        c_made,
        c_undone,
        d_nothing,
        e_commands,
    ],
    paced_by="state",
)
