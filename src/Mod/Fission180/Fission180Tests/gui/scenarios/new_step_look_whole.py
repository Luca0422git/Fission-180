# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a dialog makes in a design with nothing unsaved is as good as in any other. While such a dialog is open it is
kept what it writes (still_saved). FreeCAD builds the Python side of a view object to tell a watcher of the window of a
property: told while the view object was being made, it stayed a plain one of the base type for the whole session (no
makeTemporaryVisible for the fillet's preview, and reading its Object could crash).

A  Every kind of object FreeCAD can make, beside a dialog that is open and without: the same type, the same methods.
B  The dialogs themselves, each in a design without a star: what they made, and no star after Cancel.
C  A joint, a drawing's view and a sketch made beside a dialog.
D  What is written in another look after a step was made still counts: the star stays. Also after an object that has no
   look at all: nothing says when the next one is complete."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import saved_steps as k
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}
KINDS = ("App", "Assembly", "Image", "Mesh", "Part", "PartDesign", "Sketcher", "Spreadsheet", "Surface", "TechDraw")
# (a view these name does not exist in FreeCAD; and what is there for FreeCAD's own tests: some report an error)
NOT_MADE = ("Part::FeatureGeometrySet", "TechDraw::DrawTemplatePython", "TechDraw::DrawViewCollection")
TESTS = "App::FeatureTest"
# menu, entry, what is picked before it opens, the kind of the step it makes
DIALOGS = (
    ("MODIFY", "Fillet", ["edge"], "PartDesign::Fillet"),
    ("MODIFY", "Chamfer", ["edge"], "PartDesign::Chamfer"),
    ("MODIFY", "Shell", ["face"], "PartDesign::Thickness"),
    ("MODIFY", "Combine", ["body", "other"], "PartDesign::FeaturePython"),
    ("CREATE", "Extrude", ["sketch"], "PartDesign::Pad"),
    ("CREATE", "Hole", ["face"], "PartDesign::Hole"),
    ("CREATE", "Rectangular Pattern", ["box"], "PartDesign::LinearPattern"),
)


def panel():
    from fission180 import taskui

    return taskui.current()


def look(obj):
    """(the type, the methods) of an object's look."""
    view = obj.ViewObject
    return type(view).__name__, tuple(dir(view))


def design(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    for n in ("", "Other"):
        body = doc.addObject("PartDesign::Body", n + "Body")
        box = body.newObject("PartDesign::AdditiveBox", n + "Box")
        box.Length, box.Width, box.Height = 40, 30, 10
        box.Placement.Base.x = 30 if n else 0
        s["other" if n else "body"], s["other box" if n else "box"] = (body, ""), (box, "")
    sketch = doc.Body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = App.Placement(V(0, 0, 10), App.Rotation())
    sketch.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 5))
    doc.recompute()
    s.update(sketch=(sketch, "Edge1"), face=(doc.Box, "Face6"), edge=(doc.Box, "Edge1"))
    doc.saveAs(os.path.join(tempfile.mkdtemp(prefix="fission180-look-"), name + ".FCStd"))
    saved(doc)
    return doc


def saved(doc):
    Gui.getDocument(doc.Name).Modified = False  # (as after a save)
    h.new_errors()


def looks(views):
    """All that is in the looks, as the file would hold it."""
    from fission180 import still_saved

    found = {}
    for view, owner in views:
        for prop in view.PropertiesList:
            try:
                found[owner, prop] = still_saved.content(view, prop)
            except Exception as exc:
                found[owner, prop] = type(exc).__name__
    return found


def meanwhile():
    """While an object is made nothing is told of the looks: from then on, what is written in the others until then."""
    from fission180 import still_saved

    turned, s["meanwhile"], s["compared"] = still_saved.Watch.look, [], 0

    def look_(watch, on):
        if on and watch in s["held"]:
            was, now = s["held"].pop(watch), looks(watch.looks.values())
            s["compared"] += 1
            s["meanwhile"] += [key for key in now if now[key] != was.get(key)]
        turned(watch, on)
        if not on:  # (all of the program's own watchers come before or after this one: both are in it)
            s["held"][watch] = looks(watch.looks.values())

    s["held"] = {}
    still_saved.Watch.look = look_


def nothing_meanwhile():
    h.check("no other look is written while an object is made", s["compared"] > 200 and not s["meanwhile"],
            (s["compared"], s["meanwhile"][:9]))  # fmt: skip


# -- A: every kind of object ------------------------------------------------------------------------
def every_kind(watched):
    """{kind: its look} of one object of each kind, in a design of its own."""
    from fission180 import still_saved

    doc, found = design("Kinds"), {}
    if watched:
        still_saved.opens(doc)  # (as each dialog does)
        h.check("a dialog that opens on a saved design is watched", still_saved.watching())
    for kind in sorted(doc.supportedTypes()):
        if kind.split("::")[0] in KINDS and kind not in NOT_MADE and not kind.startswith(TESTS):
            try:
                found[kind] = look(doc.addObject(kind, "One"))
            except Exception as exc:  # (some are made by others only)
                found[kind] = (type(exc).__name__, ())
    still_saved.stop(doc.Name)
    App.closeDocument(doc.Name)
    return found


def kinds():
    every_kind(False)  # (FreeCAD fills a type's methods in as the first one is asked)
    plain, watched = every_kind(False), every_kind(True)
    other = {kind: (plain[kind][0], watched[kind][0]) for kind in plain if plain[kind] != watched[kind]}
    h.check("every kind of object is made as without a dialog", len(plain) > 200 and not other, (len(plain), other))
    lost = [kind for kind in ("PartDesign::Fillet", "PartDesign::Pad", "PartDesign::FeaturePython")
            if "makeTemporaryVisible" not in watched[kind][1]]  # fmt: skip
    h.check("a step's look has what only a step has", not lost, lost)
    s["kinds"] = plain


# -- B: the dialogs -----------------------------------------------------------------------------------
class Made:
    """The objects made since."""

    def __init__(self):
        self.names = []

    def slotCreatedObject(self, obj):
        self.names.append(obj.Name)


def make():
    s["doc"] = design("Looks")
    h.fit()


make.done, make.done_what = k.quiet, "the design is there"


def opens(menu, entry, picks, _kind):
    def start():
        doc = s["doc"]
        h.check("%s: saved as its dialog opens" % entry, not k.marked(doc))
        Gui.Selection.clearSelection()
        for pick in picks:
            obj, sub = s[pick]
            Gui.Selection.addSelection(obj, sub)
        s["made"] = Made()
        App.addDocumentObserver(s["made"])
        si.menu_item(menu, entry)

    start.done, start.done_what = k.dialog_shown, "the dialog of %s" % entry
    return start


def filled(entry, kind):
    """What the dialog still needs before it makes its step."""

    def fill():
        if entry == "Extrude":
            panel().distance.widget.setFocus()
            QtTest.QTest.keyClicks(panel().distance.widget, "5")
        elif entry == "Rectangular Pattern":
            panel().activate("direction")
            Gui.Selection.addSelection(s["doc"].Name, "Box", "Edge4", 20, 0, 0)

    fill.done, fill.done_what = lambda: any(o.TypeId == kind for o in made()), "%s has made its step" % entry
    return fill


def made():
    return [o for o in map(s["doc"].getObject, s["made"].names) if o is not None]


def whole(entry, kind):
    def judge():
        App.removeDocumentObserver(s["made"])
        steps = [o for o in made() if o.ViewObject is not None]
        h.check("%s made its step" % entry, any(o.TypeId == kind for o in steps), [o.TypeId for o in steps])
        wrong = {o.TypeId: look(o)[0] for o in steps if look(o) != s["kinds"][o.TypeId]}
        h.check("%s: what it made has a whole look" % entry, not wrong, wrong)

    return judge


def cancel():
    h.task_button("Cancel")


cancel.done, cancel.done_what = k.quiet, "the dialog cancelled"


def star(what, wanted):
    def judge():
        doc = s["doc"]
        h.check("%s: %s star" % (what, "a" if wanted else "no"), k.marked(doc) == k.starred(doc) == wanted)
        said = [e for e in h.new_errors() if "attribute" in str(e)]
        h.check("%s: no error" % what, not said, said)
        saved(doc)

    return judge


# -- C: made beside a dialog ---------------------------------------------------------------------------
def beside():
    """A joint, a drawing's view and a sketch, made as their commands make them, while a dialog is watched."""
    from fission180 import drawing, joints, still_saved

    s["doc"] = doc = k.assembly()
    saved(doc)
    s["made"] = Made()
    App.addDocumentObserver(s["made"])
    still_saved.opens(doc)
    h.check("a joint, a view, a sketch: watched", still_saved.watching())
    first, third, body = (doc.getObjectsByLabel(name)[0] for name in ("Plate1", "Plate3", "PlateBody0"))
    joints.create_as_built_joint(doc, "rigid", third, first)
    drawing.add_base_view(drawing.create_drawing(doc, [body]), [body], 100, 100)
    body.newObject("Sketcher::SketchObject", "Sketch")
    kinds_ = {o.TypeId for o in made()}
    h.check("they are there", {"TechDraw::DrawViewPart", "Sketcher::SketchObject"} < kinds_ and len(kinds_) > 3, kinds_)
    still_saved.stop(doc.Name)


beside.done, beside.done_what = k.quiet, "all is made"


# -- D: other looks still count ----------------------------------------------------------------------
def cancel_and(change):
    """`change` right after Cancel, which would take it back: the dialog is watched a moment longer."""

    def both():
        from fission180 import still_saved

        h.task_button("Cancel")
        h.check("still watched", still_saved.watching())
        change(s["doc"])

    both.done, both.done_what = k.quiet, "the dialog cancelled, and something right after it"
    return both


def look_written(doc):
    doc.OtherBody.ViewObject.Transparency = 35


def without_look(doc):
    doc.addObject("App::FeatureTestRow", "NoLook")
    h.check("an object without a look", doc.NoLook.ViewObject is None)
    doc.OtherBody.ViewObject.Transparency = 0
    doc.removeObject("NoLook")


steps = [meanwhile, kinds, make]
for row in DIALOGS:
    steps += [opens(*row), filled(row[1], row[3]), whole(row[1], row[3]), cancel, star(row[1], False)]
fillet, step = opens(*DIALOGS[0]), filled(*DIALOGS[0][1::2])
steps += [fillet, step, cancel_and(look_written), star("another look was written after the step was made", True)]
steps += [fillet, step, cancel_and(without_look), star("one was written after an object without a look", True)]
steps += [beside, whole("What is made beside a dialog", "TechDraw::DrawViewPart"), nothing_meanwhile]
h.run("new_step_look_whole", steps, paced_by="state")
