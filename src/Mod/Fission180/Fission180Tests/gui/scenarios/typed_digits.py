# SPDX-License-Identifier: LGPL-2.1-or-later
"""A digit typed into a dialog is there at once, whatever stands around the shape.

Until the person picks an operation, a dialog proposes one: it asks every body in the way whether the new
solid goes into it. Revolve, Sweep, Loft, Pipe, the primitives, Coil and Gear did that inside each key
press and each move of a dragged arrow, which a big design makes felt; Extrude decides it when the
preview is rebuilt, and so do they now.

For each: the dialog opened on a cube (real clicks place nothing here: what is tested is the typing), a
value typed key by key into its first number:
  1  no body is asked, and no test solid made, while a key is pressed;
  2  they are asked once the preview is rebuilt, and the operation the dialog then shows is the one these
     values propose;
  3  the solid they are asked with is made once for each rebuild, for the operation and the bodies row;
  4  a dialog that opens with its picks asks them once, not twice.
Then all of it again with each body asked in a turn of its own, as where that takes long (operation_in_turns.py).
And an arrow dragged (Revolve): no question in a move of the mouse either.
"""

import sys

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import revolve_input as ri

V = App.Vector
s = {}


def doc():
    return App.ActiveDocument


def panel():
    from fission180 import taskui

    return taskui.current()


# -- the design ------------------------------------------------------------------------------------------
def _sketch(body, name, place, *shapes):
    sketch = body.newObject("Sketcher::SketchObject", name)
    sketch.Placement = place
    for shape in shapes:
        sketch.addGeometry(shape)
    s[name] = sketch.Name


def new_design():
    """Home, a cube of 40, and Block, a cube of 40 beside it (x 60..100); the sketches stand over Home."""
    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("TypedDigits")
    for name, x in (("Home", 0), ("Block", 60)):
        body = d.addObject("PartDesign::Body", name)
        box = body.newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length = box.Width = box.Height = 40.0
        box.Placement = App.Placement(V(x, 0, 0), App.Rotation())
        s[name] = body.Name
    home = d.getObject(s["Home"])
    up = lambda z: App.Placement(V(20, 20, z), App.Rotation())  # noqa: E731
    circle = lambda r: Part.Circle(V(0, 0, 0), V(0, 0, 1), r)  # noqa: E731
    _sketch(home, "Low", up(40), circle(4))
    _sketch(home, "High", up(60), circle(2))
    _sketch(home, "Axis", up(40), Part.LineSegment(V(-12, -5, 0), V(-12, 5, 0)))
    _sketch(home, "Path", App.Placement(V(20, 20, 40), App.Rotation(V(1, 0, 0), 90)),
            Part.LineSegment(V(0, 0, 0), V(0, 25, 0)))  # fmt: skip
    d.recompute()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", home)
    h.fit()
    watch()


def watch():
    """Notes each question and each solid made: was a key (or the mouse) held, did the dialog want it."""
    from fission180 import coil, extrude_bodies, gear, loft, pipe, primitives, revolve, sweep

    s.update(held=False, asked=[], made=[])

    def counted(module, name, into):
        work = getattr(module, name)

        def count(*args, **kwargs):
            by_dialog = sys._getframe(1).f_code.co_filename.endswith("_ui.py")  # (a step makes its own too)
            s[into].append((s["held"], by_dialog))
            return work(*args, **kwargs)

        setattr(module, name, count)

    counted(extrude_bodies, "auto_into_in_steps", "asked")
    counted(coil, "auto_into_in_steps", "asked")
    counted(gear, "_tool_shape", "made")
    for module in (loft, pipe, primitives, revolve, sweep):
        counted(module, "tool_shape", "made")


def _held(what):
    return [held for held, _by_dialog in s[what]]


# -- the dialogs -----------------------------------------------------------------------------------------
def _top():
    body = doc().getObject(s["Home"])
    for i, face in enumerate(body.Shape.Faces, 1):
        if face.BoundBox.ZMin > 39.9:
            return body.Name, "Face%d" % i


# (label, what is selected before, the number typed into, the keys)
DIALOGS = (
    ("Revolve", (("Low", ""), ("Axis", "Edge1")), "angle", "135"),
    ("Sweep", (("Low", ""), ("Path", "Edge1")), "twist", "25"),
    ("Pipe", (("Path", "Edge1"),), "size", "12"),
    ("Box", None, "height", "125"),
    ("Cylinder", None, "height", "125"),
    ("Sphere", None, "diameter", "12"),
    ("Torus", None, "torus_diameter", "3"),
    ("Coil", None, "height", "31"),
    ("Gear", None, "thickness", "12"),
)


def _field(p, key):
    """The dialog's number `key`, as a widget."""
    found = getattr(p, key, None) or (getattr(p, "fields", None) or {}).get(key)
    return getattr(found, "widget", None)


def _open(label, before):
    def step():
        Gui.Selection.clearSelection()
        if before is None:
            Gui.Selection.addSelection(doc().Name, *_top())
        else:
            for name, sub in before:
                Gui.Selection.addSelection(doc().Name, s[name], sub)
        del s["asked"][:]
        Gui.runCommand("Fission180_" + label)

    step.__name__ = "%s opens" % label
    return step


def _place(label, picked):
    def step():
        p = panel()
        h.check("%s: the dialog is open" % label, p is not None)
        if picked:  # (its preview is there when it opens)
            h.check("%s: opening asks the bodies once" % label, len(s["asked"]) == 1, s["asked"])
        if p is not None and getattr(p, "state", "") == "place":
            for point in ((0.0, 0.0), (6.0, 4.0))[: p.clicks]:
                p._clicked(point)

    step.__name__ = "%s placed" % label
    return step


def _type(label, key, keys):
    def step():
        p = panel()
        w = _field(p, key) if p is not None else None
        h.check("%s: the number %s is shown" % (label, key), w is not None and w.isVisible(), w)
        if w is None:
            return
        w.setFocus()
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        del s["asked"][:], s["made"][:]
        s["rebuilt"], work = [], p._apply

        def rebuilt():
            s["rebuilt"].append(1)
            return work()

        p._apply = rebuilt
        for one in keys:
            s["held"] = True
            try:
                QtTest.QTest.keyClick(w, one)
            finally:
                s["held"] = False

    step.__name__ = "%s typed" % label
    return step


def _solid(label, p):
    """The solid of the values in the dialog, made anew (not the one the dialog may have kept)."""
    from fission180 import pipe, revolve, sweep

    if label == "Revolve":
        return revolve.tool_shape(p.profiles, p.axis, p.options)
    if label == "Sweep":
        return sweep.tool_shape(p.profiles, p.path, p._guide(), p.options)
    if label == "Pipe":
        return pipe.tool_shape(p.path, p.options)
    return p._tool()


def _typed(label, key, keys):
    def step():
        from fission180 import coil, extrude_bodies

        p = panel()
        if p is None:
            return
        h.caught_up(p)
        shown = p.options["operation"]
        asked, made, rebuilt = _held("asked"), _held("made"), len(s["rebuilt"])
        for_dialog = sum(by_dialog for _held_down, by_dialog in s["made"])
        got = float(_field(p, key).property("rawValue"))
        h.check("%s: the keys arrived" % label, abs(got - float(keys)) < 1e-6 or p.message.text(), got)
        h.check("%s: a key press asks no body" % label, not any(asked), asked)
        h.check("%s: and makes no solid" % label, not any(made), made)
        h.check("%s: they are asked when the preview is rebuilt" % label, 0 < len(asked) <= rebuilt, (asked, rebuilt))
        h.check("%s: with one solid for each rebuild" % label, for_dialog <= rebuilt, (for_dialog, rebuilt))
        if label == "Coil":
            wanted = coil.auto_into(doc(), p.ref, p.options, p.target)[0]
        else:
            wanted = extrude_bodies.auto_into(doc(), _solid(label, p), p.target)[0]
        if label == "Gear":  # (never a Join by itself)
            wanted = "cut" if wanted == "cut" else "new_body"
        h.check("%s: the operation is the one these values propose" % label, shown == wanted, (shown, wanted))
        h.task_button("Cancel")

    step.__name__ = "%s after the keys" % label
    return step


def _closed(label):
    def step():
        h.check("%s: Cancel closes it" % label, panel() is None and not QtWidgets.QApplication.activeModalWidget())

    step.__name__ = "%s closed" % label
    return step


def drag_start():
    for name, sub in DIALOGS[0][1]:
        Gui.Selection.addSelection(doc().Name, s[name], sub)
    Gui.runCommand("Fission180_Revolve")


def drag():
    """The mouse is held from the press to the release; what the dialog rebuilds between is not in a move."""
    p = ri.panel()
    handle = p.handles.get("angle") if p is not None else None
    h.check("the angle arrow is there", handle is not None)
    if handle is None:
        return
    del s["asked"][:], s["made"][:]
    work = p._dragged

    def moved(value):
        s["held"] = True
        try:
            return work(value)
        finally:
            s["held"] = False

    p._dragged = moved
    s["moves"] = moves = []
    for value in (200.0, 190.0, 180.0, 170.0):
        moves.append(value)
        p._dragged(value)


def dragged():
    p = ri.panel()
    if p is None:
        return
    h.caught_up(p)
    h.check("the angle follows the arrow", abs(p.angle.value() - 170.0) < 1e-6, p.angle.value())
    h.check("no body is asked in a move", s["asked"] and not any(_held("asked")), s["asked"])
    h.check("no solid is made in one", s["made"] and not any(_held("made")), s["made"])
    h.task_button("Cancel")


def loft_opens():
    for name in ("Low", "High"):
        Gui.Selection.addSelection(doc().Name, s[name], "")
    Gui.runCommand("Fission180_Loft")


def loft_changes():
    """A loft has no number of its own: a change of its options, as its dialog takes it."""
    p = panel()
    h.check("Loft: both profiles are in", p is not None and len(p.profiles) == 2)
    if p is None:
        return
    del s["asked"][:], s["made"][:]
    s["held"] = True
    try:
        p._changed()
    finally:
        s["held"] = False


def loft_changed():
    p = panel()
    if p is None:
        return
    h.caught_up(p)
    h.check("Loft: a change asks no body at once", s["asked"] and not any(_held("asked")), s["asked"])
    h.check("Loft: and makes no solid", s["made"] and not any(_held("made")), s["made"])
    h.check("Loft: on its body it joins", p.options["operation"] == "join", p.options["operation"])
    h.task_button("Cancel")


def one_in_each_turn():
    from fission180 import proposed_operation

    proposed_operation.AT_ONCE = 0.0


STEPS = [new_design]
for _slow in (False, True):
    STEPS += [one_in_each_turn] if _slow else []
    for _label, _before, _key, _keys in DIALOGS:
        STEPS += [
            _open(_label, _before),
            _place(_label, _before is not None),
            _type(_label, _key, _keys),
            _typed(_label, _key, _keys),
            _closed(_label),
        ]
    STEPS += [loft_opens, loft_changes, loft_changed, drag_start, drag, dragged]

h.run("typed_digits", STEPS, paced_by="state")
