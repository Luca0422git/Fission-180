# SPDX-License-Identifier: LGPL-2.1-or-later
"""Create Selection Set (Fusion: select things, right-click > Create Selection Set; the set is
kept in the browser's Selection Sets folder, a click on it selects its things again, Update
puts what is selected now into it, Rename, Delete). Real input: clicks on faces in the 3D
view, the 3D view's right-click list, clicks and right-clicks on browser rows, F2, Delete,
Ctrl+Z / Ctrl+Y.

A component Block with a 20 x 10 x 5 box (top face Z 5, front face Y 0).
S1  Nothing selected: the right-click list has no Create Selection Set.
S2  Click the top face, Ctrl+click the front face, right-click an empty spot: the list has
    Create Selection Set; click it: "Selection Set1" in the Selection Sets folder, holding
    the two faces (its tip says "2 faces"), no timeline step; it says how to use it.
S3  Click an empty spot (nothing selected), click the Selection Set1 row: the two faces are
    selected again.
S4  Ctrl+Z: no set; Ctrl+Y: the set again.
S5  Click empty, click the top face only; right-click the row > Update Selection Set: the
    set holds the top face only (a click on it selects that one face); Ctrl+Z: both faces
    again; Ctrl+Y: the top face.
S6  F2 on the row, type "Top", Enter: the set is called Top.
S7  Saved, closed, opened again: the folder and Top are there; a click selects the top face.
S8  Click Top, Delete: gone (and the folder with it); Ctrl+Z: back.
S9  Right-click the Block row > Create Selection Set: a second set holding the component; a
    click on it selects Block.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import exchange_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import selection_input as si
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
s = {}
TOP = V(10, 5, 5)
FRONT = V(10, 0, 2.5)


def doc():
    return App.getDocument("SelSets") if "SelSets" in App.listDocuments() else None


def the_sets():
    from fission180 import selection_sets

    return selection_sets.selection_sets(doc()) if doc() is not None else []


def faces():
    """The faces selected now, by where they are: "top", "front" (or the element's name)."""
    found = set()
    for sel in Gui.Selection.getSelectionEx():
        for name, point in zip(sel.SubElementNames, sel.PickedPoints or [None] * 99):
            short = name.split(".")[-1]
            try:
                shape = sel.Object.getSubObject(name)
                box = shape.BoundBox
            except Exception:
                found.add(short)
                continue
            if box.ZLength < 1e-6 and abs(box.ZMin - 5) < 1e-6:
                found.add("top")
            elif box.YLength < 1e-6 and abs(box.YMin) < 1e-6:
                found.add("front")
            else:
                found.add(short)
    return found


def set_faces(obj):
    from fission180 import selection_sets

    found = set()
    for o, element in selection_sets.members(obj):
        try:
            box = o.Shape.getElement(element).BoundBox
        except Exception:
            found.add(element or o.Label)
            continue
        if box.ZLength < 1e-6 and abs(box.ZMin - 5) < 1e-6:
            found.add("top")
        elif box.YLength < 1e-6 and abs(box.YMin) < 1e-6:
            found.add("front")
        else:
            found.add(element)
    return found


def open_list():
    """Right-click an empty spot of the 3D view; returns the right-click list."""
    from fission180 import marking_menu

    marking_menu._last_menu["widget"] = None
    gl = h.gl_widget()
    w.click(gl, h._empty_spot(gl), button=QtCore.Qt.RightButton)
    menu = marking_menu._last_menu["widget"]
    h.check("a right click opens the list", menu is not None and menu.isVisible())
    return menu


def list_rows(menu):
    return [menu.list.item(k).text().split("    ")[0] for k in range(menu.list.count())]


def close_list(menu):
    if menu is not None and menu.isVisible():
        w.key(menu, QtCore.Qt.Key_Escape)


def setup():
    from fission180 import components

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("SelSets")
    comp = components.new_component(d, "Block", None)
    body = components.new_body_in(d, comp, label="Body1")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 20, 10, 5
    d.recompute()
    s["folder"] = tempfile.mkdtemp(prefix="fission180-selsets-")
    s["path"] = os.path.join(s["folder"], "SelSets.FCStd")
    Gui.Selection.clearSelection()
    h.fit()


# -- S1 ----------------------------------------------------------------------------------------
def s1_nothing_selected():
    menu = open_list()
    rows = list_rows(menu) if menu is not None else []
    h.check("S1 no Create Selection Set with nothing selected", "Create Selection Set" not in rows)
    close_list(menu)


# -- S2 ----------------------------------------------------------------------------------------
def s2_pick():
    h.click(TOP)
    h.check("S2 the top face is selected", faces() == {"top"}, h.state.get("last_click"))
    h.click(FRONT, QtCore.Qt.ControlModifier)


def s2_create():
    h.check("S2 both faces selected", faces() == {"top", "front"}, h.state.get("last_click"))
    menu = open_list()
    rows = list_rows(menu) if menu is not None else []
    h.check("S2 the list offers Create Selection Set", "Create Selection Set" in rows, rows)
    h.check("S2 the right click kept the selection", faces() == {"top", "front"}, faces())
    if menu is not None:
        for k in range(menu.list.count()):
            row = menu.list.item(k)
            if row.text().split("    ")[0] == "Create Selection Set":
                w.click(menu.list.viewport(), menu.list.visualItemRect(row).center())
                break


def s2_check():
    sets = the_sets()
    h.check("S2 one set, Selection Set1", [o.Label for o in sets] == ["Selection Set1"], sets)
    if sets:
        h.check("S2 it holds the two faces", set_faces(sets[0]) == {"top", "front"})
    h.check(
        "S2 in the browser's Selection Sets folder",
        (t.children("Selection Sets") or []) == ["Selection Set1"],
        t.labels(),
    )
    row = t.tree().row("Selection Set1")
    h.check("S2 its tip says what it holds", row is not None and "2 faces" in row.toolTip(1))
    titles = i.timeline_titles()
    h.check("S2 no timeline step", not any("Selection" in tt for tt in titles), titles)
    h.check("S2 it says how to use it", "Selection Sets" in x.told(), x.told())
    h.shot("1-created")
    h.click_empty()


# -- S3 ----------------------------------------------------------------------------------------
def s3_click_row():
    h.check("S3 nothing selected", not Gui.Selection.getSelectionEx())
    t.click_row("Selection Set1")


def s3_check():
    h.check("S3 the click selects the two faces again", faces() == {"top", "front"}, si.selected())
    h.shot("2-reselected")
    h.click_empty()
    t.ctrl("z")


# -- S4 ----------------------------------------------------------------------------------------
def s4_undone():
    h.check("S4 Ctrl+Z: no set", not the_sets(), the_sets())
    h.check("S4 and no folder", t.tree().row("Selection Sets") is None, t.labels())
    t.ctrl("y")


def s4_redone():
    sets = the_sets()
    h.check("S4 Ctrl+Y: the set again", [o.Label for o in sets] == ["Selection Set1"], sets)
    h.check("S4 its row too", t.tree().row("Selection Set1") is not None, t.labels())
    h.click_empty()


# -- S5 ----------------------------------------------------------------------------------------
def s5_pick_top():
    h.click(TOP)


def s5_update():
    h.check("S5 the top face only is selected", faces() == {"top"}, si.selected())
    t.row_menu("Selection Set1", "Update Selection Set")


def s5_check():
    sets = the_sets()
    h.check("S5 the set holds the top face only", sets and set_faces(sets[0]) == {"top"})
    row = t.tree().row("Selection Set1")
    h.check("S5 its tip says 1 face", row is not None and "1 face" in row.toolTip(1))
    h.click_empty()
    t.click_row("Selection Set1")


def s5_reselect():
    h.check("S5 a click selects that one face", faces() == {"top"}, si.selected())
    h.click_empty()
    t.ctrl("z")


def s5_undone():
    sets = the_sets()
    h.check("S5 Ctrl+Z: both faces again", sets and set_faces(sets[0]) == {"top", "front"})
    t.ctrl("y")


def s5_redone():
    sets = the_sets()
    h.check("S5 Ctrl+Y: the top face", sets and set_faces(sets[0]) == {"top"})


# -- S6 ----------------------------------------------------------------------------------------
def s6_f2():
    t.click_row("Selection Set1")
    w.key(t.tree(), QtCore.Qt.Key_F2)


def s6_type():
    field = t.browser_field()
    if h.check("S6 F2 opens the name field", field is not None and field.isVisible()):
        field.selectAll()
        w.type_text(field, "Top")
        w.key(field, QtCore.Qt.Key_Return)


def s6_check():
    sets = the_sets()
    h.check("S6 called Top", [o.Label for o in sets] == ["Top"], [o.Label for o in sets])
    h.check("S6 the row too", t.tree().row("Top") is not None, t.labels())


# -- S7 ----------------------------------------------------------------------------------------
def s7_save_and_open():
    d = doc()
    d.saveAs(s["path"])
    Gui.getDocument(d.Name).Modified = False
    App.closeDocument(d.Name)
    App.openDocument(s["path"])
    h.fit()


def s7_check():
    sets = the_sets()
    h.check("S7 opened again: Top is there", [o.Label for o in sets] == ["Top"], sets)
    if sets:
        h.check("S7 still the top face", set_faces(sets[0]) == {"top"})
    h.check("S7 in its folder", (t.children("Selection Sets") or []) == ["Top"], t.labels())
    Gui.Selection.clearSelection()
    t.click_row("Top")


def s7_reselect():
    h.check("S7 a click selects the top face", faces() == {"top"}, si.selected())


# -- S8 ----------------------------------------------------------------------------------------
def s8_delete():
    t.click_row("Top")
    w.key(t.tree(), QtCore.Qt.Key_Delete)


def s8_check():
    h.check("S8 Delete: the set is gone", not the_sets(), the_sets())
    h.check("S8 and its folder", t.tree().row("Selection Sets") is None, t.labels())
    body = [o for o in doc().Objects if o.Label == "Body1"]
    h.check("S8 the block is still there", body and abs(body[0].Shape.Volume - 1000) < 1e-6)
    t.ctrl("z")


def s8_back():
    h.check("S8 Ctrl+Z: back", [o.Label for o in the_sets()] == ["Top"], the_sets())
    h.click_empty()


# -- S9 ----------------------------------------------------------------------------------------
def s9_from_browser():
    entries = [e for e, _on in t.row_menu_entries("Block")]
    h.check("S9 the component's menu has Create Selection Set", "Create Selection Set" in entries)
    t.row_menu("Block", "Create Selection Set")


def s9_check():
    from fission180 import selection_sets

    sets = [o for o in the_sets() if o.Label != "Top"]
    h.check("S9 a second set", len(sets) == 1, [o.Label for o in the_sets()])
    if sets:
        held = selection_sets.members(sets[0])
        h.check(
            "S9 it holds the Block component whole",
            [(o.Label, e) for o, e in held] == [("Block", "")],
            [(o.Label, e) for o, e in held],
        )
        s["second"] = sets[0].Label
    h.click_empty()
    if sets:
        t.click_row(sets[0].Label)


def s9_reselect():
    block = [o for o in doc().Objects if o.Label == "Block"]
    h.check(
        "S9 a click on it selects Block",
        block and si.selected() == [(block[0].Name, ())],
        si.selected(),
    )


def cleanup():
    for name in list(App.listDocuments()):
        try:
            Gui.getDocument(name).Modified = False
        except Exception:
            pass
        App.closeDocument(name)
    shutil.rmtree(s["folder"], ignore_errors=True)
    h.new_errors()


h.run(
    "selection_sets_browser",
    [
        setup,
        s1_nothing_selected,
        s2_pick,
        s2_create,
        s2_check,
        s3_click_row,
        s3_check,
        s4_undone,
        s4_redone,
        s5_pick_top,
        s5_update,
        s5_check,
        s5_reselect,
        s5_undone,
        s5_redone,
        s6_f2,
        s6_type,
        s6_check,
        s7_save_and_open,
        s7_check,
        s7_reselect,
        s8_delete,
        s8_check,
        s8_back,
        s9_from_browser,
        s9_check,
        s9_reselect,
        cleanup,
    ],
    paced_by="state",
)
