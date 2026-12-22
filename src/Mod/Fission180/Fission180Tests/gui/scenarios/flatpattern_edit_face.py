# SPDX-License-Identifier: LGPL-2.1-or-later
"""The face a flat pattern is laid from, changed in the window with real input only: an L
bracket's flat pattern lies on the inside face (its bend goes up). Edit Flat Pattern on the
FLAT PATTERN tab shows the folded part again with that face picked; a click on the outside of
the upright wall shows the part laid flat from there while nothing in the design has changed;
Cancel goes back to the flat pattern as it was; OK turns it over (its bend goes down) in one
undo step; Ctrl+Z and Ctrl+Y; right-click > Edit Flat Pattern with the part hidden shows it to
pick on and hides it again on Esc; saved, closed and opened again it still lies on that face."""

import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import flatpattern_steps as fs
from Fission180Tests.gui import harness as h

OUTSIDE = App.Vector(50, -10, 30)
s = {}


def bend_up():
    from fission180 import flatpattern

    return [b["up"] for b in flatpattern.bends(fs.flat())]


def steps_back():
    return len(App.ActiveDocument.UndoNames)


def setup():
    fs.setup_l("FlatFace")
    s["path"] = os.path.join(fs.out_dir(), "flat_face.FCStd")
    if os.path.exists(s["path"]):
        os.remove(s["path"])
    App.ActiveDocument.saveAs(s["path"])
    fs.tab("sheet_metal")


def create():
    Gui.Selection.clearSelection()
    h.ribbon("Create Flat Pattern")


def click_inside():
    h.fit()
    h.click(fs.L_TOP)


def created_picture():
    fs.settle()
    p = fs.sheet_panel()
    h.check("Create shows the part laid flat before OK", p is not None and p.overlay is not None)


def press_ok():
    fs.ok()


def made():
    fs.settle()
    h.check("the flat pattern is open", fs.current_tab() == "flat_pattern", fs.current_tab())
    h.check("laid from the inside: the bend goes up", bend_up() == [True], bend_up())
    s["undo"], s["face"] = steps_back(), fs.flat().Face


def edit():
    h.ribbon("Edit Flat Pattern")


def editing():
    fs.settle()
    p = fs.sheet_panel()
    h.check("Edit Flat Pattern open", p is not None and p.title == "Edit Flat Pattern", p)
    h.check("the folded part is shown to pick on", fs.body().ViewObject.Visibility)
    h.check("the flat piece is not", not fs.flat().ViewObject.Visibility)
    h.check("the face it lies on is picked", p and p.picks["face"] == [s["face"]], p and p.picks)
    h.check("its size is said", "98.26" in fs.message() and "1 bend up" in fs.message(), fs.message())
    h.check("the part is shown laid flat", p is not None and p.overlay is not None)
    h.shot("1-editing")


def click_outside():
    h.click(OUTSIDE)


def other_face():
    fs.settle()
    p = fs.sheet_panel()
    picked = p.picks["face"] if p else None
    h.check("the other face is picked", picked and picked != [s["face"]], picked)
    text = fs.message()
    h.check("the other side: the bend goes down", "98.26" in text and "1 bend down" in text, text)
    h.check("the flat pattern itself has not changed yet", bend_up() == [True], bend_up())
    h.shot("2-other-face")


def cancel():
    fs.cancel()


def cancelled():
    fs.settle()
    h.check("Cancel: back in the flat pattern", fs.current_tab() == "flat_pattern")
    h.check("the folded part hidden", not fs.body().ViewObject.Visibility)
    h.check("the bend goes up as before", bend_up() == [True], bend_up())
    h.check("no undo step", steps_back() == s["undo"], App.ActiveDocument.UndoNames)


def turned():
    fs.settle()
    h.check("OK: the flat pattern open", fs.current_tab() == "flat_pattern", fs.current_tab())
    h.check("laid from the outside: the bend goes down", bend_up() == [False], bend_up())
    bb = fs.flat_box()
    h.check("still 98.26195 long", bb is not None and fs.close(bb.XLength, fs.L_FLAT), bb)
    h.check("still one flat pattern", len(fs.flat_patterns()) == 1)
    h.check("one undo step", steps_back() == s["undo"] + 1, App.ActiveDocument.UndoNames)
    h.shot("3-turned")


def finish():
    h.ribbon("Finish Flat Pattern")


def undo():
    fs.undo()


def undone():
    fs.settle()
    h.check("Ctrl+Z: the bend goes up again", bend_up() == [True], bend_up())


def redo():
    fs.redo()


def redone():
    fs.settle()
    h.check("Ctrl+Y: it goes down", bend_up() == [False], bend_up())


def hide_and_edit():
    fs.body().ViewObject.Visibility = False
    fs.browser_menu("Flat Pattern", "Edit Flat Pattern")


def shown_to_pick():
    fs.settle()
    p = fs.sheet_panel()
    h.check("right-click > Edit Flat Pattern opens it", p is not None and fs.dialog_open())
    h.check("a hidden part is shown to pick on", fs.body().ViewObject.Visibility)


def esc():
    fs.esc()


def hidden_again():
    fs.settle()
    h.check("Esc closes it", not fs.dialog_open())
    h.check("the part is hidden again", not fs.body().ViewObject.Visibility)
    h.check("the flat pattern stays closed", fs.current_tab() != "flat_pattern")
    fs.body().ViewObject.Visibility = True


def reopen():
    App.ActiveDocument.save()
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(s["path"])


def reopened():
    App.ActiveDocument.recompute(None, True)
    h.check("opened again: laid from the outside", bend_up() == [False], bend_up())
    fs.no_popups("the edits")


h.run(
    "flatpattern_edit_face",
    [
        setup,
        create,
        click_inside,
        created_picture,
        press_ok,
        made,
        edit,
        editing,
        click_outside,
        other_face,
        cancel,
        cancelled,
        edit,
        click_outside,
        other_face,
        press_ok,
        turned,
        finish,
        undo,
        undone,
        redo,
        redone,
        hide_and_edit,
        shown_to_pick,
        esc,
        hidden_again,
        reopen,
        reopened,
    ],
    paced_by="state",
)
