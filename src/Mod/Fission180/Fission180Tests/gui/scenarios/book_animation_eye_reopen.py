# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Design eye's memory is saved with the design, and a component that only a storyboard
shows takes clicks (ANIMATION, ki-animation follow-up), with real input.

A component Lid holds two bodies, LidA and LidB. In Design LidB is hidden with its own eye,
then Lid with its eye (which hides LidA too and remembers that only LidA was shown). The
design is saved, closed and opened again. In Animation the storyboard starts with Lid
hidden; its eye in the scratch zone shows it: LidA is drawn, LidB is not (it was hidden by
its own eye). A click on LidA in the 3D view selects Lid, as a click on any drawn component
does. Back in Design, Lid's eye shows LidA again and leaves LidB hidden."""

import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st

s = {}


def by_label(label):
    for obj in a.doc().Objects:
        if obj.Label == label:
            return obj
    return None


def design():
    from fission180 import components

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("AnimEyes")
    a.assembly(doc, (("Base", (60, 40, 10), (0, 0, 0)),))
    lid = components.new_component(doc, "Lid")
    for label, size, at in (("LidA", (30, 40, 4), (0, 0, 10)), ("LidB", (30, 40, 4), (30, 0, 10))):
        body = components.new_body_in(doc, lid, label=label)
        st._box(body, "Additive", "Box", size, at)
    doc.recompute()
    h.fit()
    s["path"] = a.out_path("anim_eyes.FCStd")
    if os.path.exists(s["path"]):
        os.remove(s["path"])


def hide_lidb():
    a.eye("LidB")


hide_lidb.done = lambda: not by_label("LidB").ViewObject.Visibility
hide_lidb.done_what = "LidB is hidden by its own eye"


def hide_lid():
    a.eye("Lid")


hide_lid.done = lambda: not a.comp("Lid").ViewObject.Visibility
hide_lid.done_what = "Lid is hidden by its eye"


def saved_and_reopened():
    lid = a.comp("Lid")
    h.check(
        "Lid's eye hid LidA with it (and remembers that LidA was shown, not LidB)",
        not by_label("LidA").ViewObject.Visibility
        and by_label("LidA").Name in list(getattr(lid, "Fission180EyeShown", []))
        and by_label("LidB").Name not in list(getattr(lid, "Fission180EyeShown", [])),
        list(getattr(lid, "Fission180EyeShown", ["(no property)"])),
    )
    doc = a.doc()
    doc.saveAs(s["path"])
    name = doc.Name
    App.closeDocument(name)
    from fission180 import browser_ui

    browser_ui.BrowserWidget._eye_memory.clear()  # (what a new session of the program has)
    App.openDocument(s["path"])
    h.fit()


saved_and_reopened.done = lambda: a.doc() is not None and a.comp("Lid") is not None
saved_and_reopened.done_what = "the design is open again"


def enter():
    h.check("Lid is still hidden in the design", not a.comp("Lid").ViewObject.Visibility)
    a.enter()


enter.done = lambda: a.ui_module().in_workspace() and a.drawn_hidden("Lid")
enter.done_what = "Animation shows, Lid not drawn"


def show_lid():
    a.click_time(0.0)
    a.eye("Lid")


def body_drawn(label):
    return not a.view_module().drawn_hidden(a.doc(), by_label(label).Name)


show_lid.done = lambda: not a.drawn_hidden("Lid") and body_drawn("LidA")
show_lid.done_what = "Lid and LidA are drawn"


def as_before():
    h.check("LidB stays hidden: its own eye hid it before", not body_drawn("LidB"))
    h.check("the design keeps Lid hidden", not a.comp("Lid").ViewObject.Visibility)
    Gui.Selection.clearSelection()
    h.click(App.Vector(15, 20, 14))  # the top of LidA


def clicked():
    h.check(
        "a click on LidA (shown only by the storyboard) selects Lid",
        a.selected_labels() == ["Lid"],
        a.selected_labels(),
    )
    Gui.Selection.clearSelection()
    a.leave()


clicked.done = lambda: not a.ui_module().in_workspace()
clicked.done_what = "Design shows"


def design_again():
    h.check("in Design Lid is hidden again", a.drawn_hidden("Lid"))
    a.eye("Lid")


design_again.done = lambda: a.comp("Lid").ViewObject.Visibility
design_again.done_what = "Lid is shown by its eye"


def design_shows():
    h.check("its eye shows LidA again", by_label("LidA").ViewObject.Visibility)
    h.check("and leaves LidB hidden, after a reopen", not by_label("LidB").ViewObject.Visibility)
    h.check(
        "the memory is spent",
        not getattr(a.comp("Lid"), "Fission180EyeShownSet", False),
    )


h.run(
    "book_animation_eye_reopen",
    [
        design,
        hide_lidb,
        hide_lid,
        saved_and_reopened,
        enter,
        show_lid,
        as_before,
        clicked,
        design_again,
        design_shows,
    ],
    paced_by="state",
)
