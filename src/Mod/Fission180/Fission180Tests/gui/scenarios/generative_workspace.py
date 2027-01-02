# SPDX-License-Identifier: LGPL-2.1-or-later
"""The GENERATIVE DESIGN workspace in the window (docs/fission180/generative-design.md), with real input. The optimizer, the
mesher and the Static Stress check are the quick stand-ins of generative_check.py: this is about the window.

W  The workspace menu's Generative Design: its tab alone, no timeline, no design keys; Undo works; Design and back.
S  New Study; Keep: two bodies clicked in the 3D view; Avoid: one; Preview Space; Objective, Ways of Making and Study
   Materials changed in their dialogs; Undo takes each back, Redo gives it back.
G  Generate: the outcomes to come are listed; each one's bar moves; they are in the browser at the end.
E  Explore: the pictures, the table and the chart; two outcomes chosen show side by side in the 3D view; Close: the design.
M  Make a Body of It: one solid in the design, the kept bodies hidden and unchanged; one Undo; then as a form;
   Design shows it.
L  A design saved with outcomes whose study is gone (Undo of New Study leaves them) is opened: those are taken out and nothing
   else (an outcome that does not name its study stays), there is nothing to undo and nothing to save. One whose outcomes have their study is opened as it was."""

import os
import shutil
import tempfile

os.environ["FISSION180_GENERATIVE"] = "1"

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import widget_input as w
from Fission180Tests.gui import workspaces_steps as ws

keep = {}


def gen():
    from fission180 import generative

    return generative


def ui():
    from fission180 import generative_ui

    return generative_ui


def explore():
    from fission180 import generative_explore

    return generative_explore


def view():
    from fission180 import generative_view

    return generative_view


def stand_ins():
    from Fission180Tests.headless import generative_check

    return generative_check


def study():
    return ui().active_study()


def field(name, kind=QtWidgets.QWidget):
    return st.panel_field("Fission180Gen" + name, kind)


def names(found):
    return [b.Label for b in found]


def top(body):
    return stand_ins().top(body)[1]


# -- the design ------------------------------------------------------------------------------------
def design():
    gc = stand_ins()
    keep["doc"], keep["left"], keep["right"], keep["away"] = gc.design("Bosses")
    gc.stand_in()
    h.fit()


# -- S: the study ----------------------------------------------------------------------------------
def new_study():
    h.ribbon("New Study")


new_study.done = lambda: st.task_panel() is not None and field("Pick_keep") is not None
new_study.done_what = "the Design Space dialog"


def picked(name):
    box = field("Pick_" + name)
    return box.text() if box is not None else None


def keep_left():
    st.click_face(keep["left"], top(keep["left"]))


keep_left.done = lambda: picked("keep") == "Left"
keep_left.done_what = "Left in the Keep box"


def keep_right():
    st.click_face(keep["right"], top(keep["right"]))


keep_right.done = lambda: picked("keep") == "Left, Right"
keep_right.done_what = "both in the Keep box"


def avoid_one():
    st.click_widget(field("Pick_avoid"))
    st.click_face(keep["away"], top(keep["away"]))


avoid_one.done = lambda: picked("avoid") == "Tool"
avoid_one.done_what = "the tool's room in the Avoid box"


def space_set():
    h.shot("design space")
    st.ok()
    h.check("the study has them", names(gen().kept(study())) == ["Left", "Right"] and names(gen().avoided(study())) == ["Tool"])


def tick(name):
    """A click on the box itself (its row is as wide as the dialog, and only the box and its words take it)."""
    box = field(name, QtWidgets.QCheckBox)
    w.click(box, QtCore.QPoint(9, box.height() // 2))


def loads():
    """(The constraint and load dialogs are the Simulation's own, with their own scenarios.)"""
    gc = stand_ins()
    keep["doc"].openTransaction("Loads")
    gc.loaded(study(), keep["left"], keep["right"])
    keep["doc"].commitTransaction()
    ui().refresh()
    labels = st.browser_labels()
    h.check("the browser has the constraint and the load", "Fixed 1" in labels and "Force 1" in labels, labels)


def dialog(label, group=None):
    def step():
        if group:
            st.menu_item(group, label)
        else:
            h.ribbon(label)

    step.__name__ = "open_" + label.replace(" ", "_")
    step.done = lambda: st.task_panel() is not None
    step.done_what = "the %s dialog" % label
    return step


def objective():
    h.shot("objective")
    box = field("Safety", QtWidgets.QLineEdit) or field("Safety", QtWidgets.QAbstractSpinBox)
    bl.type_into(box, "3\t")
    st.ok()
    h.check("the safety factor is 3", gen().settings(study())["light"]["safety"] == 3.0, gen().settings(study())["light"])


def ways():
    tick("Print")
    tick("Mill")
    angle = field("Angle", QtWidgets.QAbstractSpinBox)
    h.check("no overhang angle that no print has", (angle.minimum(), angle.maximum()) == (20.0, 70.0), (angle.minimum(), angle.maximum()))
    h.shot("ways")
    st.ok()
    on = [k for k, v in gen().settings(study())["ways"].items() if v["on"]]
    h.check("three ways of making", sorted(on) == ["free", "mill", "print"], on)


def undone():
    h.shot("undo")
    st.undo()
    on = [k for k, v in gen().settings(study())["ways"].items() if v["on"]]
    h.check("Undo: one way again", on == ["free"], on)
    st.redo()
    on = [k for k, v in gen().settings(study())["ways"].items() if v["on"]]
    h.check("Redo: three", len(on) == 3, on)


def materials():
    table = field("MaterialsTable", QtWidgets.QTableWidget)
    for row in range(table.rowCount()):
        if table.item(row, 0).text() in ("Aluminium 6061", "Titanium"):
            table.item(row, 0).setCheckState(QtCore.Qt.Checked)
    h.shot("materials")
    st.ok()
    h.check("two materials", len(gen().materials(study())) == 2, gen().materials(study()))


def look(name):
    def step():
        h.shot(name)
        st.ok()

    step.__name__ = "look_" + name
    return step


def space():
    st.menu_item("DESIGN SPACE", "Preview Space")
    h.check("the space shows", view().space_on() and view().STATE["space_key"] is not None, view().STATE["space_key"])


def space_seen():
    h.shot("space")
    st.menu_item("DESIGN SPACE", "Preview Space")
    h.check("and goes", not view().space_on())


# -- G: Generate -----------------------------------------------------------------------------------
def generate():
    h.ribbon("Generate")


generate.done = lambda: explore().window("generate") is not None
generate.done_what = "the Generate window"


def go():
    window = explore().window("generate")
    h.check("six outcomes to come", window.table.rowCount() == 6, window.table.rowCount())
    h.shot("generate")
    st.click_widget(window.go)


go.done = lambda: gen().busy() is None and len(gen().outcomes(study())) == 6
go.done_what = "the outcomes"
go.timeout_s = 120  # (six of them, some twenty stand-in checks: 30 s is just enough on a busy machine)


def while_forms():
    """What the window says while only the editable forms are missing (the stand-ins make them too fast to see it)."""
    window = explore().window("generate")
    run, words = window.run, [t.words for t in window.run.tasks]
    try:
        run.state = gen().WORKING
        for i, task in enumerate(run.tasks):
            task.later, task.share = {"seconds": 1.0}, 0.9
            task.words = "Making the editable form" if not i else "Meets the limits. The editable form comes later"
        window.show_progress()
        head = window.head.text()
        h.check("only the forms are missing: the window says so", head.startswith("6 of 6 outcomes are there and can be used") and "Cancel All ends only the forms" in head, head)
        h.check("Cancel All and Explore can be clicked", window.stop.isVisible() and window.stop.isEnabled() and window.explore.isEnabled())
        h.check("the cross leaves out one form", window.bars[1][1].isEnabled() and "form only" in window.bars[1][1].toolTip(), window.bars[1][1].toolTip())
        window.grab().save(os.path.join(h.OUT_DIR, "generative_workspace-forms.png"))
    finally:
        run.state = gen().DONE
        for task, said in zip(run.tasks, words):
            task.later, task.share, task.words = None, 1.0, said
        window.show_progress()


def generated():
    h.shot("generated")
    while_forms()
    labels = st.browser_labels()
    h.check("they are in the browser", sum(1 for x in labels if x.startswith("Outcome ")) == 6, labels)
    st.click_widget(explore().window("generate").explore)


generated.done = lambda: explore().window("explore") is not None and explore().window("generate") is None
generated.done_what = "Explore"


# -- E: Explore ------------------------------------------------------------------------------------
def bodies_to_take(window):
    """(the buttons of Explore that stand out, the browser menu's words for the outcome's two bodies from the top)."""
    from Fission180Tests.gui import timeline_input as t
    from fission180 import generative_browser

    name = window.chosen[0]
    menu = generative_browser.build_menu(t.tree(), None, {"kind": generative_browser.OUTCOME, "object": name, "study": study().Name, "key": name})
    words = [a.text() for a in menu.actions() if a.text().startswith("Make ")]
    menu.deleteLater()
    marked = [kind for kind, b in (("solid", window.make_body), ("form", window.make_form)) if "border" in b.styleSheet()]
    return marked, words


def score_core():
    from fission180 import shape_study_core

    return shape_study_core


def filled(window):
    """The lists once more, for the rows as they are now; what was chosen stays."""
    window.busy = True
    try:
        window._fill_pictures()
        window._fill_table()
    finally:
        window.busy = False


def which_first():
    """The body to take stands out and comes first in the menu: the solid when both hold, the form beside a solid nobody can judge."""
    window, real = explore().window("explore"), gen().row_of
    solid, form = "Make a Body of It", "Make an Editable Form of It"
    found = bodies_to_take(window)
    h.check("both hold: the solid stands out and is first in the menu", found == (["solid"], [solid, form]), found)
    row = next(r for r in window.rows if r["name"] == window.chosen[0])
    before = dict(row)
    gen().row_of = lambda obj: row if obj.Name == row["name"] else real(obj)
    try:
        # (the stand-in's form is weaker than the 3 asked for: here it gets the numbers of the solid that holds)
        row.update(state="unchecked", why=score_core().fill(score_core().DOUBT, safety="1.95", surely="2.34", wanted="2", reason="the faces are wide there"), form=dict(row["form"], **{k: row[k] for k in ("safety", "movement", "answers", "broke", "coarse")}))
        window._show_chosen()
        found = bodies_to_take(window)
        h.check("nobody can judge the solid, its form holds: the form stands out and is first", found == (["form"], [form, solid]), found)
        filled(window)
        words = " | ".join([window.pictures.item(i).text() for i in range(window.pictures.count())] + [window.table.item(i, 7).text() for i in range(window.table.rowCount())])
        h.check("a check that is not settled is called so, with its numbers", words.lower().count("close to the limit: between 1.95 and 2.34") == 2, words)
        for tab, name in enumerate(("pictures", "table", "chart")):
            window.tabs.setCurrentIndex(tab)
            window.tabs.grab().save(os.path.join(h.OUT_DIR, "generative_workspace-close-%s.png" % name))
        window.tabs.setCurrentIndex(0)
        row.update(form=None)
        window._show_chosen()
        found = bodies_to_take(window)
        h.check("neither holds: no button stands out", found == ([], [solid, form]), found)
    finally:
        gen().row_of = real
        row.clear()
        row.update(before)
        filled(window)
        window._show_chosen()


def explored():
    window = explore().window("explore")
    which_first()
    h.shot("explore pictures")
    h.check("the best one shows", view().shown() == [window.best], view().shown())
    window.tabs.setCurrentIndex(1)
    window.choose([r["name"] for r in window.rows[1:4]])


def table():
    h.check("three beside each other", len(view().shown()) == 3 and len(view().STATE["places"]) == 3)
    h.shot("explore table")
    explore().window("explore").tabs.setCurrentIndex(2)


def chart():
    window = explore().window("explore")
    h.shot("explore chart")
    bl.choose(window.findChild(QtWidgets.QComboBox, "Fission180GenFilterMaterial"), "Titanium")
    h.check("the filter leaves three", len(window.rows) == 3, window.rows)


def close():
    h.shot("explore filtered")
    st.click_widget(explore().window("explore").findChild(QtWidgets.QPushButton, "Fission180Gen_Close"))
    h.check("Close: the design again", explore().window("explore") is None and view().shown() == [])
    h.check("and its bodies show", keep["left"].ViewObject.SwitchNode.whichChild.getValue() != -1)


def make():
    explore().open_explore(study())
    st.click_widget(explore().window("explore").make_body)


make.done = lambda: any(b.Label.startswith("Design from") for b in keep["doc"].findObjects("PartDesign::Body"))
make.done_what = "the outcome as a body"


def made():
    body = next(b for b in keep["doc"].findObjects("PartDesign::Body") if b.Label.startswith("Design from"))
    h.check("one solid", len(body.Shape.Solids) == 1 and body.Shape.isValid())
    h.check("the kept bodies are hidden, not changed", not keep["left"].ViewObject.Visibility and keep["left"].Shape.isValid())


def made_bodies():
    return [b for b in keep["doc"].findObjects("PartDesign::Body") if b.Label.startswith("Design from")]


def make_form():
    h.shot("made")
    keep["doc"].undo()
    h.check("one Undo takes it away", made_bodies() == [])
    explore().open_explore(study())
    button = explore().window("explore").make_form
    h.check("a form can be made of it", button.isEnabled(), button.toolTip())
    st.click_widget(button)


make_form.done = lambda: made_bodies() != []
make_form.done_what = "the outcome as a form"


def form_made():
    body = made_bodies()[0]
    h.check("the form is one solid", len(body.Shape.Solids) == 1 and body.Shape.isValid())


def in_design():
    h.shot("form")
    from fission180 import timeline_ui

    high = timeline_ui.widget().height()
    h.check("the timeline is as low as before Explore", high < 120, high)


def raise_limits():
    """Its limits were raised since: Explore says so at once, and so does the body somebody still makes of it."""
    keep["doc"].undo()
    gen().change_settings(study(), {"light": {"safety": 9.0}})
    explore().open_explore(study())
    window = explore().window("explore")
    h.check("today's limits judge them", window.rows and all(r["state"] == "below" for r in window.rows), [r["state"] for r in window.rows])
    h.check("none is recommended", window.best is None, window.best)
    keep["count"] = len(window.rows)


raise_limits.done = lambda: explore().window("explore") is not None and explore().window("explore").meets.isVisible()
raise_limits.done_what = "Explore is shown again"


def hide_them():
    h.shot("explore weak")
    explore().window("explore").meets.setChecked(True)


hide_them.done = lambda: not explore().window("explore").rows
hide_them.done_what = "nothing is left in Explore"


def too_weak():
    window, count = explore().window("explore"), keep["count"]
    h.check("and none in the 3D view", view().shown() == [], view().shown())
    h.check("only what meets the limits: none is left, and the line says why", not window.rows and "None of these %d outcomes" % count in window.advice.text(), window.advice.text())
    h.shot("explore none left")
    window.meets.setChecked(False)
    h.check("all of them again", len(window.rows) == count, len(window.rows))
    st.click_widget(window.make_body)


too_weak.done = lambda: made_bodies() != []
too_weak.done_what = "the weak outcome as a body"


def weak_made():
    from fission180 import commands

    h.check("the body's name says it", made_bodies()[0].Label.endswith("(below its limits)"), made_bodies()[0].Label)
    h.check("and the message at the mouse", "does not meet what was asked" in (commands._TOLD["msg"] or ""), commands._TOLD["msg"])
    h.shot("weak made")
    keep["doc"].undo()
    gen().change_settings(study(), {"light": {"safety": 2.0}})
    h.check("changed back: they hold again", any(r["state"] == "meets" for r in gen().rows(study())))


# -- L: what is left of a study that is gone --------------------------------------------------------
def contents(doc):
    """Everything in the design but outcomes: {name: (type, volume of its shape)}; and the outcomes' names."""
    from fission180 import bodies

    others, outcomes = {}, []
    for obj in doc.Objects:
        if bodies.kind(obj) == gen().OUTCOME:
            outcomes.append(obj.Name)
        else:
            shape = getattr(obj, "Shape", None)
            others[obj.Name] = (obj.TypeId, round(shape.Volume, 6) if shape is not None and not shape.isNull() else None)
    return others, sorted(outcomes)


def note_opened(doc):
    keep["opened"].append(doc.FileName)  # (called after the program's own work on an opened design, which was asked for earlier)


def saved(name):
    path = os.path.join(keep["folder"], name)
    keep["doc"].saveAs(path)
    keep[name] = contents(keep["doc"])
    return path


def close_and_open(path):
    App.closeDocument(keep["doc"].Name)
    keep["doc"] = App.openDocument(path)


def worked_on(name):
    """The work on the opened design is done, a moment after its file was read (once or twice, by whether another design
    was open)."""

    def done():
        from fission180 import doc_opened

        return os.path.join(keep["folder"], name) in keep["opened"] and not doc_opened.at_work(keep["doc"])

    return done


def open_whole():
    from fission180 import doc_opened

    keep.update(folder=tempfile.mkdtemp(prefix="Fission180-"), opened=[])
    doc_opened.on_opened(note_opened)
    path = saved("whole.FCStd")
    h.check("its six outcomes are in the file", len(keep["whole.FCStd"][1]) == 6, keep["whole.FCStd"][1])
    close_and_open(path)


open_whole.done = worked_on("whole.FCStd")
open_whole.done_what = "the design with its study is open again"


def clean(what):
    import FreeCADGui as Gui

    doc = keep["doc"]
    h.check("%s: nothing to undo" % what, (doc.UndoCount, doc.RedoCount) == (0, 0), (doc.UndoNames, doc.RedoNames))
    h.check("%s: not marked as changed" % what, not Gui.getDocument(doc.Name).Modified)


def open_leftover():
    now = contents(keep["doc"])
    h.check("outcomes with their study: the design is as it was saved", now == keep["whole.FCStd"], now)
    clean("with its study")
    (one,) = gen().studies(keep["doc"])
    unsaid = gen().outcomes(one)[2]  # (as another version might write it)
    keep["unsaid"] = unsaid.Name
    unsaid.removeProperty(gen().STUDY_LINK)
    keep["doc"].removeObject(one.Name)
    path = saved("leftover.FCStd")
    h.check("six are in the file without a study, and one of them does not say which it was of", len(keep["leftover.FCStd"][1]) == 6 and len(gen().orphans(keep["doc"])) == 5,
            (keep["leftover.FCStd"][1], names(gen().orphans(keep["doc"]))))
    close_and_open(path)


open_leftover.done = worked_on("leftover.FCStd")
open_leftover.done_what = "the design with leftover outcomes is open again"
open_leftover.timeout_s = 90


def leftover_gone():
    others, outcomes = contents(keep["doc"])
    before = keep["leftover.FCStd"][0]
    h.check("the five leftover outcomes are taken out, the one that does not name its study stays", outcomes == [keep["unsaid"]], (outcomes, keep["unsaid"]))
    h.check("and nothing else is", others == before, sorted(set(before.items()) ^ set(others.items())))
    clean("leftovers taken out")
    shutil.rmtree(keep["folder"], ignore_errors=True)


steps = [design] + ws.leg("menu", lambda: ws.menu("generative"), "generative") + [new_study, keep_left, keep_right, avoid_one, space_set, loads]
steps += [dialog("Objective"), objective, dialog("Ways of Making"), ways, undone, dialog("Study Materials"), materials]
steps += [dialog("Symmetry", "DESIGN SPACE"), look("symmetry"), dialog("Study Settings", "STUDY"), look("settings")]
steps += [space, space_seen, generate, go, generated, explored, table, chart, close, make, made, make_form, form_made, raise_limits, hide_them, too_weak, weak_made]
steps += ws.leg("menu_design", lambda: ws.menu("design"), "design") + [in_design, open_whole, open_leftover, leftover_gone]
h.run("generative_workspace", steps, paced_by="state")
