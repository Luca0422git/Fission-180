# SPDX-License-Identifier: LGPL-2.1-or-later
"""A circuit and its files, with its schematic and its board open as tabs: an older version opened beside it and made the newest,
Save As, the file read again (Get Latest in a design that is linked to it), the 3D board linked and copied into another design. The
tabs show what their design has, and nothing goes into another file than its own."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

LAMP = [
    {"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}},
    {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}},
]
FOLDER = tempfile.mkdtemp(prefix="fission180-elec-versions-")


def elec():
    from fission180 import electronics

    return electronics


def lamp():
    """(the document, the electronics design) with its 3D board."""
    from fission180 import electronics_board3d
    from fission180.ecad import script_board, script_sch

    doc = App.newDocument("Versions")
    obj = elec().create(doc, "Lamp")
    with elec().edit(obj, "Draw") as design:
        script_sch.run(design, LAMP)
        design.simulation = {"kind": "tran", "tran": {"stop": "100", "step": "1u"}, "supplies": {"+5V": {"kind": "dc", "v": "5"}}}
    with elec().edit(obj, "Arrange") as design:
        script_board.run(design, [{"do": "arrange"}])
    electronics_board3d.update(obj)
    return doc, obj


def schematic(obj):
    from fission180 import electronics_sch_ui

    electronics_sch_ui.open_editor(obj)
    h.settle()
    return electronics_sch_ui.current()


def board(obj):
    from fission180 import electronics_pcb_ui

    electronics_pcb_ui.open_editor(obj)
    h.settle()
    return electronics_pcb_ui.current()


def ui():
    from fission180 import versions_ui

    return versions_ui


def value(design, text=None):
    """The resistor's value; given a text, that is its new one."""
    from fission180.ecad import sch_ops

    one = next(one for one in design.schematic.top.symbols if one.symbol.endswith(":R"))
    if text is not None:
        sch_ops.set_value(design, one.uid, text)
    return next(f.value for f in one.fields if f.name == "Value")


def change(obj, text):
    with elec().edit(obj, "Value") as design:
        value(design, text)
    h.settle()


def in_file(path):
    """The resistor's value in a design file, read in a copy of its own."""
    import shutil

    copy = os.path.join(tempfile.mkdtemp(prefix="fission180-elec-read-"), "Copy.FCStd")
    shutil.copyfile(path, copy)
    front = App.ActiveDocument.Name if App.ActiveDocument else None
    doc = App.openDocument(copy, True)
    try:
        return value(elec().read(elec().designs(doc)[0]))
    finally:
        App.closeDocument(doc.Name)
        if front:
            App.setActiveDocument(front)


def saved(name):
    doc, obj = lamp()
    path = os.path.join(FOLDER, name + ".FCStd")
    ui()._first_save(doc.Name, path, None)
    h.settle()
    return doc, obj, path


def works(obj, text, what):
    """An edit in the open tab reaches the document, and one of the document reaches the tab."""
    page = schematic(obj)
    done = page.do("Value", lambda design: value(design, text))
    h.settle()
    h.check("%s: an edit in the tab is in the design" % what, value(elec().read(obj)) == text, (done, value(elec().read(obj))))
    change(obj, text + "1")
    h.check("%s: a change of the design is in the tab" % what, value(page.design) == text + "1", value(page.design))
    h.check("%s: the board's tab is alive" % what, len(board(obj).board.footprints) == 3)


# ------------------------------------------------------------------------------------------------- the version history
def older_version():
    doc, obj, path = saved("History")
    schematic(obj)
    board(obj)
    change(obj, "470")
    ui().save_version_now(doc, "")
    h.settle()
    first = ui().store_of(path).versions()[0]
    old = ui().open_version(path, first)
    h.settle()
    other = elec().designs(old)[0]
    h.check("the older version has the older value", value(elec().read(other)) == "330", value(elec().read(other)))
    h.check("the design keeps its own", value(elec().read(obj)) == "470" and value(schematic(obj).design) == "470")
    h.check("the older one's tab shows the older one", value(schematic(other).design) == "330")
    change(other, "1")
    h.check("a change in the older one is not in the design", value(elec().read(obj)) == "470" and in_file(path) == "470")
    ui()._promote_now(path, first, "back")
    h.settle()
    found = [one for one in App.listDocuments().values() if one.FileName == path]
    h.check("made the newest: the design is open once", len(found) == 1, [one.Label for one in App.listDocuments().values()])
    from fission180 import electronics_tabs

    h.check("no tab of a design that went is left", not electronics_tabs.pages() and not electronics_tabs._open, list(electronics_tabs._open))
    obj = elec().designs(found[0])[0]
    h.check("it is the older version", value(elec().read(obj)) == "330" and in_file(path) == "330")
    works(obj, "10", "made the newest")
    App.closeDocument(found[0].Name)
    h.settle()


# ------------------------------------------------------------------------------------------------- Save As
def save_as():
    from fission180 import electronics_tabs

    doc, obj, path = saved("First")
    page = schematic(obj)
    change(obj, "470")
    new = os.path.join(FOLDER, "Second.FCStd")
    ui()._first_save(doc.Name, new, None, save_as=True)
    h.settle()
    h.check("Save As: the open design is the new file", doc.FileName == new and in_file(new) == "470", doc.FileName)
    h.check("... the first file is as it was", in_file(path) == "330", in_file(path))
    h.check("... the tab is still the design's", schematic(obj) is page and electronics_tabs.count(doc) == 1)
    works(obj, "22", "after Save As")
    ui().save_version_now(doc, "")
    h.settle()
    h.check("Save goes to the new file only", (in_file(new), in_file(path)) == ("221", "330"), (in_file(new), in_file(path)))
    App.closeDocument(doc.Name)
    h.settle()


# ------------------------------------------------------------------------------------------------- linked and copied
def linked_and_copied():
    from fission180 import components, design_insert, electronics_board3d

    doc, obj, path = saved("Source")
    h.check("saved: nothing to save", not ui().is_modified(doc))
    schematic(obj)
    h.check("its schematic opened: nothing to save", not ui().is_modified(doc))
    board(obj)
    h.check("its board opened: nothing to save", not ui().is_modified(doc))
    texts = elec().texts_of(obj)
    host = App.newDocument("Host")
    host.saveAs(os.path.join(FOLDER, "Host.FCStd"))
    host.openTransaction("Insert")
    link = design_insert.insert_linked(host, doc)
    host.commitTransaction()
    h.check("inserted: nothing to save in the source", not ui().is_modified(doc))
    h.settle()
    h.check("a linked board brings no circuit to change here", not elec().designs(host) and elec().texts_of(obj) == texts)
    h.check("looking at its tabs changed nothing in the source", not ui().is_modified(doc))
    design_insert.get_latest(link)
    h.settle()
    obj = elec().designs(App.getDocument(doc.Name))[0]
    h.check("Get Latest reads the source again: the same circuit", elec().texts_of(obj) == texts)
    works(obj, "33", "after Get Latest")
    texts = elec().texts_of(obj)

    host.openTransaction("Insert")
    copy = design_insert.insert_copy(host, obj.Document)
    host.commitTransaction()
    h.settle()
    own = elec().designs(host)
    h.check("a copied board has a circuit of its own", len(own) == 1 and value(elec().read(own[0])) == "331", len(own))
    if own:
        part = electronics_board3d.component(own[0])
        h.check("whose board is the copied one", part is not None and components.is_inside(part, copy))
        change(own[0], "56")
        with elec().edit(own[0], "Move") as design:
            design.board.footprints[0].x += 5_000_000
        h.settle()
        h.check("a change of the copy is not in the first one", elec().texts_of(obj) == texts)
        works(own[0], "57", "the copy")
        host.undo(), host.undo(), host.undo(), host.undo()
        host.undo()
        h.settle()
        h.check("Undo takes the copy and its circuit back", not elec().designs(host), host.UndoNames)
    App.closeDocument(host.Name)
    App.closeDocument(obj.Document.Name)
    h.settle()


def workspace():
    Gui.activateWorkbench("Fission180Workbench")


h.run("elec_versions", [workspace, older_version, save_as, linked_and_copied], paced_by="state")
