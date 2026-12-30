# SPDX-License-Identifier: LGPL-2.1-or-later
"""What has to keep a design marked as changed after a dialog was cancelled: a lost change is far worse than one
"Save changes?" too many. (That a mere look at a step leaves no star: dialog_left_saved.)

A  With the dialog of a step open in a saved design, something else changes the design: a script writes a property, a
   parameter, a body's look, an eye, how wide its lines are, a named view, a joint, an object more, an AI app; then
   Cancel. FreeCAD writes most of it into the dialog's undo step, which goes with Cancel. So each is judged by the
   design's file: it differs, then there is a star; there is none, then not one byte differs. The same again for a
   change that comes right after Cancel, before the design is looked at for the last time, and there the star has to
   stay each time.
B  A design with something unsaved keeps its star through a dialog that is cancelled, and Save, then another look
   at the step, leaves it without.
C  OK gives a star, also when nothing was changed in the dialog; Cancel after its preview was computed leaves none.
D  A step after the history marker: the marker goes there and back a moment after the dialog, and there is no star.
E  Once the star is gone, the design saved, closed and opened again holds what it held before the dialog; the view
   turned or a component's shape read while the dialog was open changes nothing in that.
   And saved in the middle, with the dialog open and its preview computed: after Cancel the file holds something
   else than the design, so there is a star.
F  The recovery copies: none while nothing is unsaved; the first change after a cancelled dialog is in the next one."""

import os
import re
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import saved_steps as k

V = App.Vector
s = {"stayed": [], "gone": []}


def doc():
    return App.getDocument(s["doc"])


def make():
    from fission180 import components, joints, parameters

    d = App.newDocument("Really")
    s["doc"] = d.Name
    parameters.add_user(d, "Thick", "mm", "5")
    parts = []
    for name, size, place in (("Plate", (60, 20, 5), (0, 0, 0)), ("Arm", (4, 4, 10), (10, 5, 5))):
        part = components.new_component(d, name)
        body = components.new_body_in(d, part, name + "Body")
        box = body.newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = size
        part.Placement.Base = V(*place)
        d.recompute()
        parts.append((part, body))
    (plate, plate_body), (arm, arm_body) = parts
    d.PlateBox.setExpression("Height", "Parameters.Thick")
    d.recompute()
    joints.ground(plate)
    sides = [joints.Pick(arm, arm_body, "Face5"), joints.Pick(plate, plate_body, "Face6")]
    picks = [x for side in sides for x in (side, joints.snap_candidates(side)[0])]
    s["body"] = arm_body.Name
    s["joint"] = joints.create_joint(d, "rigid", *picks).Name
    base = d.PlateBox
    for name, edge in (("Round", V(0, 0, 2.5)), ("RoundToo", V(60, 20, 2.5))):  # (the second one: the marker is moved)
        step = plate_body.newObject("PartDesign::Fillet", name)
        found = [i for i, e in enumerate(base.Shape.Edges, 1) if e.CenterOfMass.isEqual(edge, 1e-6)]
        step.Base = (base, ["Edge%d" % found[0]])
        step.Radius = 2
        d.recompute()
        base = step
    components.set_active(None, d)
    d.clearUndos()
    s["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180-really-"), "Really.FCStd")
    d.saveAs(s["path"])
    h.fit()


make.done, make.done_what = k.quiet, "the design is there"


def saved():
    Gui.getDocument(s["doc"]).Modified = False  # (as the Save command leaves it)
    s["held"], s["waiting"] = k.held(doc()), k.waiting(doc())
    h.check("saved: no star", not k.marked(doc()) and not k.starred(doc()))


def opens(name):
    def open_it():
        from fission180 import taskui

        taskui.edit_object(doc().getObject(name))

    def there():
        from fission180 import taskui

        return taskui.current() is not None

    open_it.done, open_it.done_what = there, "the dialog of %s" % name
    return open_it


def cancel():
    s["was"] = k.marked(doc())
    h.task_button("Cancel")


cancel.done, cancel.done_what = k.quiet, "the dialog cancelled"


# -- A: something else changes the design ----------------------------------------------------------
def script():
    doc().ArmBox.Label = "Renamed by a script"


def parameter():
    from fission180 import parameters

    parameters.set_user(doc(), "Thick", "7")
    doc().recompute()


def look():
    from fission180 import appearance

    red = {"name": "Red", "color": [1.0, 0.0, 0.0], "shininess": 0.5, "transparency": 0.0}
    appearance.set_body(doc().getObject(s["body"]), red)


def eye():
    doc().getObject(s["body"]).ViewObject.Visibility = False


def lines():
    """Only its view object is written, nothing in the body itself."""
    doc().getObject(s["body"]).ViewObject.LineWidth = 5


def named_view():
    from fission180 import browser_ui

    meta = dict(doc().Meta)
    meta[browser_ui.META_VIEW + "From the side"] = Gui.ActiveDocument.ActiveView.getCamera()
    doc().Meta = meta


def joint():
    from fission180 import joints

    joints.set_offset(doc().getObject(s["joint"]), x=3.0)
    doc().recompute()


def one_more():
    doc().addObject("App::FeaturePython", "OneMore")


def ai_app():
    from fission180.ai import bridge, executor

    answer = executor.run("set_parameter", {"name": "Thick", "value": "6 mm"}, bridge.GuiHost())
    h.note("the AI app was told", str(answer.get("text", ""))[:200])


OTHERS = [script, parameter, look, eye, lines, named_view, joint, one_more, ai_app]


def judge(what):
    def look_at_it():
        differs = k.differs(s["held"], k.held(doc()))
        (s["stayed"] if differs else s["gone"]).append(what)
        told = "%s: a star when the file would differ, none when not one byte does" % what
        marks = (k.marked(doc()), k.starred(doc()))
        h.check(told, marks == (bool(differs), bool(differs)), marks + (differs,))

    return look_at_it


def again():
    """The design from its file, for the next one."""
    App.closeDocument(s["doc"])
    s["doc"] = App.openDocument(s["path"]).Name


again.done, again.done_what = k.quiet, "the design opened again"


def right_after(change):
    def cancel_and_change():
        h.task_button("Cancel")
        change()

    cancel_and_change.done, cancel_and_change.done_what = k.quiet, "the dialog cancelled, and a change right after it"

    def star():
        differs = k.differs(s["held"], k.held(doc()))
        h.check("%s right after Cancel: a star" % change.__name__, k.marked(doc()) and k.starred(doc()), differs)
        h.check("%s right after Cancel: it is in the design" % change.__name__, bool(differs))

    return [cancel_and_change, star]


# -- B to F ----------------------------------------------------------------------------------------
def still_marked():
    h.check("a design with something unsaved keeps its star", k.marked(doc()) and k.starred(doc()))
    h.check("and what was unsaved is there", doc().ArmBox.Label == "Renamed by a script")


def really_save():
    doc().save()


def no_star(what):
    def look_at_it():
        differs = k.differs(s["held"], k.held(doc()))
        h.check("%s: no star" % what, not k.marked(doc()) and not k.starred(doc()), differs)
        h.check("%s: the file would be the same" % what, not differs, differs)
        h.check("%s: the dialog had marked it" % what, s["was"])
        more = k.waiting(doc()) - s["waiting"]
        h.check("%s: nothing more to compute" % what, not more, more)

    return look_at_it


def types(value):
    def type_it():
        from fission180 import taskui

        taskui.current().feature().Radius = value

    return type_it


def types_a_radius():
    from fission180 import taskui

    s["volume"] = doc().Round.Shape.Volume
    dialog_input.type_into(taskui.current().radius.widget, "3")


def computed():
    round_it = doc().Round
    return round_it.Radius.Value == 3 and "Touched" not in round_it.State and round_it.Shape.Volume < s["volume"]


types_a_radius.done, types_a_radius.done_what = computed, "the preview with the other radius"


def ok():
    h.task_button("OK")


ok.done, ok.done_what = k.quiet, "OK"


def saved_in_the_middle():
    doc().save()
    Gui.getDocument(s["doc"]).Modified = False


def the_file_is_another():
    differs = k.differs(k.held_by(s["path"]), k.held(doc()))
    h.check("saved with the dialog open: the file holds something else after Cancel", bool(differs))


def star(what):
    return lambda: h.check("%s: a star" % what, k.marked(doc()) and k.starred(doc()))


def marker_before_the_fillet():
    from fission180 import timeline_core, timeline_ops

    d = doc()
    line = timeline_ops.timeline(d)
    at = line.find("Round").index
    timeline_ops.set_marker_untracked(d, *timeline_core.marker_for_slot(line, at))
    d.recompute()
    h.check("the fillets are after the marker", timeline_ops.timeline(d).find("Round").state == "rolled_back")


marker_before_the_fillet.done = k.quiet


def turn_the_view():
    s["camera"] = Gui.ActiveDocument.ActiveView.getCamera()
    Gui.ActiveDocument.ActiveView.viewRight()


def reads_a_component():
    """As a hover or a measurement does: FreeCAD keeps the shape of a component beside it, and never in the file."""
    import Part

    arm = doc().getObject(s["joint"]).Reference1[0]
    h.check("nobody asked for the component's shape yet", "_Part_ShapeCache" not in arm.PropertiesList)
    h.check("a component's shape is read", Part.getShape(arm).Volume > 0)
    h.check("FreeCAD notes it at the component", "_Part_ShapeCache" in arm.PropertiesList)


def turned():
    h.check("the view is turned", Gui.ActiveDocument.ActiveView.getCamera() != s["camera"])


def saved_and_opened_again():
    before = s["held"]
    d = doc()
    d.save()
    App.closeDocument(s["doc"])
    s["doc"] = App.openDocument(s["path"]).Name
    s["reopened"] = before


saved_and_opened_again.done, saved_and_opened_again.done_what = k.quiet, "saved, closed, opened"


DATE = re.compile(rb'(name="LastModifiedDate"[^>]*>\s*<String value=")[^"]*')  # (when it was saved)


def the_same_file():
    before, now = s["reopened"], k.held_by(s["path"])
    for parts in (before, now):
        parts["Document.xml"] = DATE.sub(rb"\1", parts["Document.xml"])
    differs = k.differs(before, now)
    h.check("saved after the cancelled dialog: the file is what it was", not differs, differs)


def nothing_to_copy():
    from fission180 import versions_ui

    h.check("no recovery copy of a saved design", versions_ui.recovery().save_all() == 0)


def in_the_copy():
    from fission180 import versions_ui

    doc().ArmBox.Label = "Renamed for the copy"
    made = versions_ui.recovery()
    h.check("the first change after it is copied", made.save_all() == 1)
    copy, _side = versions_ui.core.recovery_paths(made.folder, made.copy_key(doc()))
    h.check("and is in the copy", b"Renamed for the copy" in k.held_by(copy)["Document.xml"])


def end():
    h.check("some of what others wrote stayed after Cancel", s["stayed"], (s["stayed"], s["gone"]))
    h.note("went with Cancel", ", ".join(s["gone"]))
    h.expect_no_errors("the dialogs")


steps = [make, saved]
for change in OTHERS:
    steps += [opens("Round"), change, cancel, judge(change.__name__), again, saved]
for change in OTHERS[:-1]:
    steps += [opens("Round")] + right_after(change) + [again, saved]
steps += [script, opens("Round"), cancel, still_marked]
steps += [really_save, saved, opens("Round"), cancel, no_star("saved, then a look")]
steps += [opens("Round"), types_a_radius, cancel, no_star("a preview computed, then Cancel")]
steps += [opens("Round"), types(3.0), ok, star("OK with another radius"), again, saved]
steps += [opens("Round"), ok, star("OK with nothing changed"), again, saved]
steps += [marker_before_the_fillet, saved, opens("Round"), cancel, no_star("a step after the marker"), again, saved]
steps += [opens("Round"), reads_a_component, cancel, no_star("a component's shape read"), again, saved]
steps += [opens("Round"), turn_the_view, cancel, turned, no_star("the view turned")]
steps += [saved_and_opened_again, the_same_file, saved]
steps += [opens("Round"), cancel, nothing_to_copy, in_the_copy, again, saved]
steps += [opens("Round"), types_a_radius, saved_in_the_middle, cancel, star("saved with the dialog open, then Cancel")]
steps += [the_file_is_another, end]

h.run("dialog_really_changed", steps, paced_by="state")
