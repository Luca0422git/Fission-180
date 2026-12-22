# SPDX-License-Identifier: LGPL-2.1-or-later
"""Designs that use other designs, when files move (never-lose-work, 2026-12-22).

Cart (project folder) inserts Parts/Wheel (20 x 10 x 5: volume 1000) and derives Parts/Axle (30 x
10 x 5: 1500); Hub (Parts) inserts Wheel beside it and Base (the project folder).

  1. The folder Parts renamed in the Data Panel: Cart and Hub find everything, versions stay.
     (Only the designs' own Move and Rename told those that use them.)
  2. The same while Cart is open: refused with the reason; nothing moved.
  3. Wheel and Axle moved and Axle renamed outside Fission 180: opening Cart, a window says so, with
     the files found (by name and by their bytes); Connect: the same shapes, one Undo step each,
     followed again after save and reopen.
  4. Two designs of that name, neither the same file: nothing is picked for the person; a design
     that is another one is refused, and Cart is as it was.
  5. Deleting a design names those that use it, also the ones that are closed.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi
from Fission180Tests.gui import widget_input as wi

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
s = {}


def new_box(name, length):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, 10, 5
    body.Label = name + " body"
    doc.recompute()
    return doc


def close_all():
    for name in list(App.listDocuments()):
        if name in App.listDocuments():
            gdoc = Gui.getDocument(name)
            if gdoc is not None:
                gdoc.Modified = False
            App.closeDocument(name)


def at(*parts):
    return os.path.join(s["project"], *parts)


def volumes(doc):
    return sorted(round(o.Shape.Volume, 3) for o in doc.Objects if o.TypeId == "PartDesign::Body")


def missing(doc):
    from fission180 import find_design

    return [(e["name"], len(e["links"]), len(e["derives"])) for e in find_design.missing(doc)]


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import derive, design_insert, versions_ui

    s["project"] = tempfile.mkdtemp(prefix="fission180-find-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("AskDescription", False)
    App.ParamGet(PREFS).SetBool("UseGit", False)
    os.makedirs(at("Parts"))
    docs = {}
    for name, folder, length in (("Wheel", "Parts", 20), ("Axle", "Parts", 30), ("Base", "", 40)):
        docs[name] = new_box(name, length)
        docs[name].saveAs(at(folder, name + ".FCStd"))
        versions_ui.store_of(docs[name].FileName).record("")
    cart = new_box("Cart", 10)
    cart.saveAs(at("Cart.FCStd"))
    design_insert.insert_linked(cart, docs["Wheel"])
    data = derive.read_source(at("Parts", "Axle.FCStd"))
    derive.derive(cart, data, [k for k in data["items"] if k.startswith("body:")])
    cart.recompute()
    cart.save()
    h.check("Cart holds the wheel and the axle", volumes(cart) == [500, 1000, 1500], volumes(cart))
    hub = new_box("Hub", 60)
    hub.saveAs(at("Parts", "Hub.FCStd"))
    design_insert.insert_linked(hub, docs["Wheel"])
    design_insert.insert_linked(hub, docs["Base"])
    hub.recompute()
    hub.save()
    close_all()


# -- 2, then 1 ----
def rename_while_open():
    from fission180 import versions_ui

    App.openDocument(at("Cart.FCStd"))
    s["panel"] = versions_ui.show_panel() or versions_ui.panel()
    s["panel"].set_folder(s["project"])


rename_while_open.done = lambda: s["panel"].item_for(at("Parts")) is not None
rename_while_open.done_what = "the folder Parts in the Data Panel"


def refused_while_open():
    from fission180 import versions_ui

    s["versions"] = len(versions_ui.store_of(at("Parts", "Wheel.FCStd")).versions())
    panel = s["panel"]
    field = panel.edit_name(at("Parts"))
    h.check("2 the rename is refused", panel.take_name(field, "Pieces") is False)
    h.check("2 ... and says which design to close", "Close Cart first" in panel.status.text(), panel.status.text())
    h.check("2 nothing moved", os.path.isdir(at("Parts")) and not os.path.exists(at("Pieces")))
    close_all()
    h.check("1 renamed", panel.take_name(field, "Pieces") is True, panel.status.text())


def renamed():
    from fission180 import versions_ui

    h.check("1 the folder has its new name", os.path.isdir(at("Pieces")) and not os.path.exists(at("Parts")))
    kept = len(versions_ui.store_of(at("Pieces", "Wheel.FCStd")).versions())
    h.check("1 the versions stay", kept == s["versions"] and kept > 0, kept)
    for path, want in ((at("Cart.FCStd"), [500, 1000, 1500]), (at("Pieces", "Hub.FCStd"), [1000, 2000, 3000])):
        doc = App.openDocument(path)
        h.check("1 %s finds everything" % doc.Label, missing(doc) == [], missing(doc))
        h.check("1 ... with the same shapes", volumes(doc) == want, volumes(doc))
        close_all()


# -- 3 ----
def moved_outside():
    os.makedirs(at("Elsewhere", "Deep"))
    shutil.move(at("Pieces", "Wheel.FCStd"), at("Elsewhere", "Deep", "Wheel.FCStd"))
    shutil.move(at("Pieces", "Axle.FCStd"), at("Elsewhere", "Rod.FCStd"))
    s["doc"] = App.openDocument(at("Cart.FCStd")).Name


moved_outside.done = lambda: vi.dialog("Fission180FindDesignDialog") is not None
moved_outside.done_what = "the window about the designs not found"


def found_again():
    doc = App.getDocument(s["doc"])
    # (the wheel kept its file name: it was found and connected by itself before the window)
    h.check("3 only the renamed axle is missing", missing(doc) == [("Axle", 0, 1)], missing(doc))
    h.check("3 the parts keep their shape", volumes(doc) == [500, 1000, 1500], volumes(doc))
    d = vi.dialog("Fission180FindDesignDialog")
    picked = [box.currentData() for box in d.boxes]
    want = [at("Elsewhere", "Rod.FCStd")]
    h.check("3 its file is found and picked", picked == want, picked)
    h.shot("find_design")
    wi.click(d.connect_button)


found_again.done = lambda: vi.dialog("Fission180FindDesignDialog") is None
found_again.done_what = "the window to close"


def connected():
    from fission180 import design_insert, versions_ui

    doc = App.getDocument(s["doc"])
    h.check("3 nothing is missing", missing(doc) == [], missing(doc))
    h.check("3 the same shapes", volumes(doc) == [500, 1000, 1500], volumes(doc))
    doc.undo()
    h.check("3 one Undo: the last one is missing again", len(missing(doc)) == 1, missing(doc))
    doc.redo()
    h.check("3 Redo", missing(doc) == [], missing(doc))
    h.check("3 the save goes", versions_ui.save_version_now(doc, ""))
    close_all()
    doc = App.openDocument(at("Cart.FCStd"))
    h.check("3 found after reopening", missing(doc) == [] and design_insert.broken(doc) == [])
    wheel = [d for d in App.listDocuments().values() if d.FileName == at("Elsewhere", "Deep", "Wheel.FCStd")]
    h.check("3 it is linked to the file", len(wheel) == 1, [d.FileName for d in App.listDocuments().values()])
    close_all()
    # the wheel is made longer: Cart follows its new place
    doc = App.openDocument(at("Elsewhere", "Deep", "Wheel.FCStd"))
    doc.getObject("Box").Length = 25
    doc.recompute()
    doc.save()
    close_all()
    doc = App.openDocument(at("Cart.FCStd"))
    s["doc"] = doc.Name


connected.done = lambda: volumes(App.getDocument(s["doc"])) == [500, 1250, 1500]
connected.done_what = "Cart to follow the wheel at its new place (25 long)"


# -- 4 ----
def two_of_the_name():
    from fission180 import versions_ui

    doc = App.getDocument(s["doc"])
    versions_ui.save_version_now(doc, "")
    close_all()
    for folder, name, length in (("One", "Rim body", 11), ("Two", "Wheel", 22)):
        os.makedirs(at(folder))
        doc = new_box(name, length)
        if folder == "One":
            doc.getObject("Body").Label = "Another thing"
        doc.saveAs(at(folder, "Wheel.FCStd"))
    close_all()
    os.remove(at("Elsewhere", "Deep", "Wheel.FCStd"))
    s["doc"] = App.openDocument(at("Cart.FCStd")).Name


two_of_the_name.done = lambda: vi.dialog("Fission180FindDesignDialog") is not None
two_of_the_name.done_what = "the window about the wheel"


def person_says():
    d = vi.dialog("Fission180FindDesignDialog")
    box = d.boxes[0]
    offered = [box.itemData(i) for i in range(box.count()) if box.itemData(i)]
    h.check("4 both are offered", offered == [at("One", "Wheel.FCStd"), at("Two", "Wheel.FCStd")], offered)
    h.check("4 none is picked", not box.currentData() and not d.connect_button.isEnabled())
    box.setCurrentIndex(0)
    d._chosen(box)
    wi.click(d.connect_button)


person_says.done = lambda: bool(vi.dialog("Fission180FindDesignDialog").message.text())
person_says.done_what = "the reason of the refusal"


def another_refused():
    d = vi.dialog("Fission180FindDesignDialog")
    doc = App.getDocument(s["doc"])
    h.check("4 another design is refused", "it is another design" in d.message.text(), d.message.text())
    h.check("4 Cart is as it was", volumes(doc) == [500, 1250, 1500], volumes(doc))
    h.check("4 ... still missing the wheel", missing(doc) == [("Wheel", 1, 0)], missing(doc))
    h.shot("refused")
    box = d.boxes[0]
    box.setCurrentIndex(1)
    d._chosen(box)
    wi.click(d.connect_button)


another_refused.done = lambda: vi.dialog("Fission180FindDesignDialog") is None
another_refused.done_what = "the window to close"


def right_one():
    doc = App.getDocument(s["doc"])
    h.check("4 the right one: 22 long now", volumes(doc) == [500, 1100, 1500], volumes(doc))
    from fission180 import versions_ui

    versions_ui.save_version_now(doc, "")
    close_all()
    # -- 5: Cart is closed, and named all the same
    asked = []
    keep = versions_ui._ask_delete
    versions_ui._ask_delete = lambda _parent, _name, text: asked.append(text) and False
    try:
        versions_ui.delete_design(at("Two", "Wheel.FCStd"))
        versions_ui.delete_folder(at("Two"))
    finally:
        versions_ui._ask_delete = keep
    h.check("5 deleting the wheel names Cart", "Cart uses it" in asked[0], asked)
    h.check("5 deleting its folder too", "Cart uses designs of it" in asked[1], asked)
    App.newDocument("Scratch")
    shutil.rmtree(s["project"], ignore_errors=True)


# (files taken away on purpose: FreeCAD says so when Cart is opened)
import re  # noqa: E402

h.IGNORED_ERRORS += (re.compile(r"fission180-find-.*(Wheel|Axle)\.FCStd"),)

h.run(
    "lose_find_design",
    [
        setup,
        rename_while_open,
        refused_while_open,
        renamed,
        moved_outside,
        found_again,
        connected,
        two_of_the_name,
        person_says,
        another_refused,
        right_one,
    ],
    paced_by="state",
)
