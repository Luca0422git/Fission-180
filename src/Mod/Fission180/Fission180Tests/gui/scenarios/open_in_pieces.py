# SPDX-License-Identifier: LGPL-2.1-or-later
"""What follows the first picture of a design that is opened comes in pieces, so that the window goes on between them.

On a big design each of these held the window a third of a second to a second: all the buttons of the timeline made
and styled, the seam lines of the parts with many edges looked for, and, on a computer that has not got them, the
materials of one's own made again. Counted here, not timed: how much of each comes in one turn of the event loop,
with no time given to a turn but for the one piece it always does. And that all of it is there in the end, the
timeline's row as one made in one go, the design as it was saved.

Twice, as Home, which has no timeline, goes from the front in the next turn: on a slow computer that comes while the
file is read still, on a quick one after it (the timeline then made its whole row in one go, of the buttons of the design
closed before it; the first build of 0.1.0-beta.7.2, 2026-12-31)."""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

STEPS = 60
ROUND = 3
OWN = ("Pieces stock one", "Pieces stock two")
S = {"turn": 0, "buttons": [], "seams": [], "materials": [], "real": []}


def _put(module, name, value):
    S["real"].append((module, name, getattr(module, name)))
    setattr(module, name, value)


def _not_known(body):
    """As FreeCAD reads a body made of a material that this computer has not got."""
    from fission180 import material

    other = material.material_of(material.entry(next(r["key"] for r in material.entries() if r.get("freecad"))))
    for obj in [body] + body.Group:
        obj.ShapeMaterial = other


def saved():
    from fission180 import material

    Gui.activateWorkbench("Fission180Workbench")
    import Part

    doc = App.newDocument("Pieces")
    for n in range(STEPS):
        circle = Part.Circle(App.Vector(n, 0), App.Vector(0, 0, 1), 1)
        doc.addObject("Sketcher::SketchObject", "Sketch").addGeometry(circle)
    bodies = []
    for n in range(ROUND):
        body = doc.addObject("PartDesign::Body", "Round")
        step = body.newObject("PartDesign::AdditiveCylinder", "Cylinder")
        step.Radius, step.Height = 5 + n, 10
        bodies.append(body.Name)
    doc.recompute()
    base = next(row["key"] for row in material.entries() if row.get("freecad"))
    keys = [material.create_user_material(name, base, 3.0 + n) for n, name in enumerate(OWN)]
    for n, name in enumerate(bodies):
        material.assign(doc.getObject(name), keys[n % 2])
    for key in keys:
        material.delete_user_material(key)
    for name in bodies:
        _not_known(doc.getObject(name))
    doc.recompute()
    S["bodies"], S["folder"] = bodies, tempfile.mkdtemp(prefix="open-in-pieces-")
    S["path"] = os.path.join(S["folder"], "a.FCStd")
    doc.saveAs(S["path"])
    App.closeDocument(doc.Name)


def opened():
    from fission180 import material, materials_ui, seam_view, timeline_ui, turns

    run, made = turns._line._run, timeline_ui._ItemButton.__init__
    cut, again = seam_view.apply, material.restore_user_materials

    def in_a_turn(there):
        S["turn"] += 1
        run(there)

    def a_button(button, *args):
        S["buttons"].append((S["turn"], args[1].name))
        made(button, *args)

    def seams(obj, node=None, now=False):
        if now:
            S["seams"].append((S["turn"], obj.Name))
        return cut(obj, node, now)

    def materials(doc, among=None):
        fixed = again(doc, among)
        S["materials"] += [(S["turn"], body.Name) for body in fixed]
        return fixed

    _put(turns._line, "_run", in_a_turn)
    _put(timeline_ui._ItemButton, "__init__", a_button)
    _put(seam_view, "apply", seams)
    _put(material, "restore_user_materials", materials)
    _put(seam_view, "BIG", 1)  # (a cylinder is a part with many edges)
    _put(timeline_ui, "READ_S", 0.0)
    _put(materials_ui, "PIECE_S", 0.0)
    App.openDocument(S["path"])


def closed():
    """Home comes to the front, and the row of the design stays as it was behind it (no look at it in between)."""
    from fission180 import timeline_ui

    polled = timeline_ui.TimelineWidget._poll

    def not_without(widget):
        if App.ActiveDocument is not None:
            polled(widget)

    _put(timeline_ui.TimelineWidget, "_poll", not_without)
    Gui.ActiveDocument.Modified = False
    App.closeDocument(App.ActiveDocument.Name)


def _home_in_front():
    from fission180 import timeline_ui

    return "home" in timeline_ui.held()


closed.done = _home_in_front


def read_quickly():
    """The same design under another name, and Home goes from the front only once it is read."""
    from fission180 import doc_epoch, home_ui, timeline_ui

    follow = home_ui._follow_active
    h.check("the row of the closed design is there still", len(timeline_ui.widget()._buttons) >= STEPS)

    def once_read(*args):
        if doc_epoch.opening():
            QtCore.QTimer.singleShot(0, once_read)
            return
        S["after"] = True
        follow(*args)

    _put(home_ui, "_follow_active", once_read)
    S["buttons"].clear()
    other = os.path.join(S["folder"], "b.FCStd")
    shutil.copy(S["path"], other)
    App.openDocument(other)


read_quickly.done = lambda: S.get("after") and not _home_in_front()


def looked_again():
    from fission180 import timeline_ui

    widget = t.tl()
    count = len(S["buttons"]), len(widget._buttons)
    h.check("read quickly: each step has a button of its own", len(set(count)) == 1 and count[0] >= STEPS, count)
    h.check("a few of them in a turn", _most(S["buttons"]) < timeline_ui.MANY, _most(S["buttons"]))
    steps = [b.item.name for b in widget._buttons]
    h.check("in the steps' order", steps == [item.name for item in widget.items()], steps)
    h.check("and seen", widget.isVisible() and not [b.item.name for b in widget._buttons if b.isHidden()])


def _most(told):
    turns = [turn for turn, _name in told]
    return max((turns.count(turn) for turn in turns), default=0)


def looked():
    from fission180 import bodies, seam_view, timeline_ui

    doc, widget = App.ActiveDocument, t.tl()
    made = [name for _turn, name in S["buttons"]]
    count = len(made), len(set(made)), len(widget._buttons)
    h.check("each step has its button, made once", len(set(count)) == 1 and count[0] >= STEPS, count)
    h.check("the buttons are made a few in a turn", _most(S["buttons"]) < timeline_ui.MANY, _most(S["buttons"]))
    h.check("none is left beside the row", not widget._aside, list(widget._aside))
    steps, names = [b.item.name for b in widget._buttons], [b.objectName() for b in widget._buttons]
    h.check("each is known by its step", names == ["Fission180Step_" + name for name in steps], names)
    h.check("all of them are seen", not [b.item.name for b in widget._buttons if b.isHidden()])
    h.check("they stand in the steps' order", steps == [item.name for item in widget.items()], steps)
    parts = {name for _turn, name in S["seams"]}
    h.check("one part in a turn has its seams looked for", _most(S["seams"]) == 1 and len(parts) >= ROUND, S["seams"])
    for name in S["bodies"]:
        h.check("%s shows no seam" % name, len(seam_view.hidden_lines(doc.getObject(name))) == 1)
    h.check("one body in a turn gets its material", _most(S["materials"]) == 1, S["materials"])
    got = [bodies.material_name(doc.getObject(name)) for name in S["bodies"]]
    h.check("each has its own again", got == [OWN[n % 2] for n in range(ROUND)], got)
    h.check("the design is as it was saved", not Gui.ActiveDocument.Modified)
    h.check("there is nothing to undo", not doc.UndoNames, doc.UndoNames)
    h.check("nothing waits to be computed", not [o.Name for o in doc.Objects if "Touched" in o.State])


def _material():
    from fission180 import bodies

    return bodies.material_name(App.ActiveDocument.getObject(S["bodies"][0]))


def in_a_dialog():
    """A step to undo is open: what is given now would go with its Cancel."""
    from fission180 import materials_ui

    doc, name = App.ActiveDocument, S["bodies"][0]
    _not_known(doc.getObject(name))
    doc.openTransaction("Something")
    doc.getObject("Sketch").Label = "Changed"
    materials_ui._restore_some(doc.Name, [name])
    h.check("not while a step to undo is open", _material() != OWN[0], _material())
    doc.abortTransaction()


in_a_dialog.done = lambda: _material() == OWN[0]


def after_it():
    h.check("once it is closed", _material() == OWN[0], _material())


def cleanup():
    from fission180 import material

    for module, name, real in reversed(S["real"]):
        setattr(module, name, real)
    for row in material.user_entries():
        if row["label"] in OWN:
            material.delete_user_material(row["key"])
    Gui.ActiveDocument.Modified = False
    App.closeDocument(App.ActiveDocument.Name)
    shutil.rmtree(S["folder"], ignore_errors=True)


h.run("open_in_pieces", [saved, opened, looked, in_a_dialog, after_it, closed, read_quickly, looked_again, cleanup], paced_by="state")
