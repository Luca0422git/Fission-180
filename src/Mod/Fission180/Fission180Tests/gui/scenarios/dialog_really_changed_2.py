# SPDX-License-Identifier: LGPL-2.1-or-later
"""As dialog_really_changed: a design that is not what its file holds keeps its star after a cancelled dialog. Here with
what lies beside the one design: a second one, a design inserted into another, a configuration's row, a safety copy, and
Compute All with something still to be computed. Each is judged by the design's file: it differs, then there is a star.

A  Two designs, the second inserted into the first: one with something unsaved keeps its star when a dialog of the
   other is cancelled; one that is changed meanwhile gets a star, and keeps it; when the second is saved meanwhile, the
   file of the first holds another time for its link.
B  The inserted design is changed, changed and saved, and taken by the other one (Get Latest), with a dialog of the
   other one open and right after its Cancel.
C  Another row of the configuration table with the dialog open, right after Cancel, and there and back.
D  A design from its safety copy keeps its star through two dialogs, though nothing was changed since it was opened.
E  A design saved with a step still to be computed; Compute All right after Cancel, with it and without."""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import saved_steps as k
from fission180 import behind

s = {}


def doc(name="Main"):
    return App.getDocument(s[name])


def new_design(name):
    """A box, and an edge rounded, then another: the dialog of the first moves the marker."""
    from fission180 import parameters

    d = App.newDocument(name)
    s[name] = d.Name
    parameters.add_user(d, "Thick", "mm", "5")
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width = 40, 20
    box.setExpression("Height", "Parameters.Thick")
    d.recompute()
    for name_, edge in (("Round", App.Vector(0, 0, 2.5)), ("RoundToo", App.Vector(40, 20, 2.5))):
        base = body.Tip
        step = body.newObject("PartDesign::Fillet", name_)
        found = [i for i, e in enumerate(base.Shape.Edges, 1) if e.CenterOfMass.isEqual(edge, 1e-6)]
        step.Base = (base, ["Edge%d" % found[0]])
        step.Radius = 2
        d.recompute()
    d.clearUndos()
    s[name + " file"] = os.path.join(s["folder"], name + ".FCStd")
    d.saveAs(s[name + " file"])
    return d


def make():
    from fission180 import configurations, design_insert

    s["folder"] = tempfile.mkdtemp(prefix="fission180-really-")
    other = new_design("Other")
    d = new_design("Main")
    design_insert.insert_linked(d, other)
    configurations.create(d)
    (column,) = configurations.add_columns(d, [configurations.aspect_for(d, "parameter", name="Thick")])
    (s["row"],) = configurations.add_rows(d)
    s["first row"] = configurations.load(d)["active"]
    configurations.set_cell(d, s["row"], column, "8 mm")
    d.recompute()
    d.clearUndos()
    d.save()
    for name in ("Main", "Other"):
        s[name + " kept"] = shutil.copy2(s[name + " file"], os.path.join(s["folder"], name + " as it was"))
    h.fit()


make.done, make.done_what = k.quiet, "two designs, the one in the other"


def saved(*names):
    def note():
        both = names or ("Main", "Other")
        for name in both:
            s[name + " held"] = k.held(doc(name))
        for name in both:  # (a copy of the inserted design marks the other one: FreeCAD)
            Gui.getDocument(s[name]).Modified = False  # (as the Save command leaves it)
        for name in both:
            h.check("%s saved: no star" % name, not k.marked(doc(name)) and not k.starred(doc(name)))

    return note


def again():
    """Both designs from their files as they were first, for the next one."""
    for name in ("Main", "Other"):
        if s[name] in App.listDocuments():
            App.closeDocument(s[name])
        shutil.copy2(s[name + " kept"], s[name + " file"])
    for name in ("Other", "Main"):
        s[name] = App.openDocument(s[name + " file"]).Name
    App.setActiveDocument(s["Main"])


again.done, again.done_what = k.quiet, "both designs opened again"


def opens(name="Main"):
    def open_it():
        from fission180 import taskui

        App.setActiveDocument(s[name])
        s["dialog"] = s[name]
        taskui.edit_object(doc(name).Round)

    def there():
        from fission180 import taskui

        return taskui.current() is not None

    open_it.done, open_it.done_what = there, "the dialog of the fillet in %s" % name
    return open_it


def cancel():
    if App.ActiveDocument.Name != s["Main"] and s.get("dialog") == s["Main"]:
        App.setActiveDocument(s["Main"])  # (the panel waits in its design)
        behind.follow()
    h.task_button("Cancel")


cancel.done, cancel.done_what = k.quiet, "the dialog cancelled"


def cancel_and(change):
    def both():
        h.task_button("Cancel")
        change()

    both.done, both.done_what = k.quiet, "the dialog cancelled, and something right after it"
    return both


def judge(what, name="Main", star=None):
    """`star`: that there is one, or none, for sure."""

    def look():
        d = doc(name)
        marks = (k.marked(d), k.starred(d))  # (before the copy)
        differs = k.differs(s[name + " held"], k.held(d))
        h.note("judged", "%s, %s: %s, %s" % (what, name, marks, differs[:300] or "the same file"))
        h.check("%s: %s keeps its star when its file is another one" % (what, name), all(marks) or not differs, differs)
        if star is not None:
            h.check("%s: %s has %s star" % (what, name, "a" if star else "no"), marks == (star, star), (marks, differs))

    return look


# -- A: two designs --------------------------------------------------------------------------------
def other_changed():
    doc("Other").Box.Label = "Renamed"


def other_active():
    App.setActiveDocument(s["Other"])
    other_changed()


def other_saved():
    App.setActiveDocument(s["Other"])
    doc("Other").save()


# -- B: one inserted into the other -----------------------------------------------------------------
def source_changed():
    doc("Other").Box.Length = 50
    doc("Other").recompute()


def source_saved():
    source_changed()
    doc("Other").save()
    Gui.getDocument(s["Other"]).Modified = False


def latest():
    from fission180 import design_insert

    source_saved()
    component = design_insert.linked_components(doc())[0]
    design_insert.get_latest(component)


# -- C: a row of the table ------------------------------------------------------------------------
def row(which):
    def activate():
        from fission180 import configurations

        configurations.activate(doc(), s[which])

    return activate


def there_and_back():
    row("row")()
    row("first row")()


# -- D: a safety copy -----------------------------------------------------------------------------
def crash():
    """The design with something unsaved goes without a word, and its safety copy is opened."""
    from fission180 import versions_ui

    doc().Box.Label = "Not saved"
    recovery = versions_ui.recovery()
    h.check("a safety copy is written", recovery.save_all() == 1)
    copy, _side = versions_ui.core.recovery_paths(recovery.folder, recovery.copy_key(doc()))
    kept = shutil.copy2(copy, os.path.join(s["folder"], "kept.FCStd"))  # (it goes with the design)
    entry = {"copy": kept, "file_name": s["Main file"], "label": "Main", "key": "kept"}
    App.closeDocument(s["Main"])
    s["Main"] = versions_ui.recover_entry(entry).Name
    h.check("it is what was not saved", doc().Box.Label == "Not saved")
    h.check("and has a star", k.marked(doc()) and k.starred(doc()))


crash.done, crash.done_what = k.quiet, "the safety copy opened"


# -- E: still to be computed ----------------------------------------------------------------------
def left_to_compute():
    doc().Box.Length = 45
    doc().save()
    h.check("a step waits to be computed", "Touched" in doc().Box.State)


def compute_all():
    from fission180 import compute_ui

    compute_ui.compute_all(doc())


def end():
    for name in ("Main", "Other"):
        App.closeDocument(s[name])
    shutil.rmtree(s["folder"], ignore_errors=True)
    h.expect_no_errors("the dialogs")


steps = [make, saved()]
steps += [other_changed, opens(), cancel, judge("the other one is unsaved", star=False)]
steps += [judge("the other one is unsaved", "Other", star=True), again, saved()]
steps += [opens(), other_changed, cancel, judge("the other one changed meanwhile")]
steps += [judge("the other one changed meanwhile", "Other", star=True), again, saved()]
steps += [opens(), other_active, cancel, judge("the other one in front, and changed")]
steps += [judge("the other one in front, and changed", "Other", star=True), again, saved()]
steps += [other_changed, opens(), other_saved, cancel, judge("the other one saved meanwhile", star=True)]
steps += [again, saved(), opens(), cancel_and(other_saved), judge("the other one saved after Cancel", star=True)]
steps += [again, saved()]
steps += [opens("Other"), cancel, judge("a look into the inserted one")]
steps += [judge("a look into the inserted one", "Other", star=False), again, saved()]
for what, change in (("changed, not saved", source_changed), ("changed and saved", source_saved), ("taken", latest)):
    steps += [opens(), change, cancel, judge("the inserted one %s" % what), again, saved()]
    steps += [opens(), cancel_and(change), judge("the inserted one %s after Cancel" % what), again, saved()]
steps += [opens(), row("row"), cancel, judge("another row"), again, saved()]
steps += [opens(), cancel_and(row("row")), judge("another row after Cancel", star=True), again, saved()]
steps += [opens(), cancel_and(there_and_back), judge("another row and back after Cancel"), again, saved()]
steps += [crash, opens(), cancel, judge("a safety copy", star=True), opens(), cancel, judge("again", star=True)]
steps += [again, saved(), left_to_compute, saved(), opens(), cancel, judge("saved with a step to compute")]
steps += [opens(), cancel_and(compute_all), judge("and computed after Cancel"), again, saved()]
steps += [opens(), cancel_and(compute_all), judge("Compute All after Cancel"), again, saved()]
steps += [end]

h.run("dialog_really_changed_2", steps, paced_by="state")
