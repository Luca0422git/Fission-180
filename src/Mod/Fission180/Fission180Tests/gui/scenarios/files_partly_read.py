# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design FreeCAD read only in part (files bug hunt, 2026-12-21). Opening a design that has
another one inserted reads of that other one only the objects that are linked. Opened then from
the Data Panel (or with the component's Open), it came to the front with the rest missing; and
FreeCAD's save of such a design writes nothing and says nothing: the work was lost.

  1. "Wheel" has two bodies, one of them linked in "Cart" ("Extra" was made afterwards). Only
     Cart is opened; Wheel, opened from there, has both.
  2. Changed and saved: the file has the change and still both bodies; Cart is still linked.
  3. Cart alone open again, Wheel inserted into a new design: both bodies come in.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
s = {}


def add_body(doc, label, length):
    body = doc.addObject("PartDesign::Body", label)
    box = doc.addObject("PartDesign::AdditiveBox", label + "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, 10, 5
    doc.recompute()
    return body


def close_all():
    for name in list(App.listDocuments()):
        if name in App.listDocuments():
            gdoc = Gui.getDocument(name)
            if gdoc is not None:
                gdoc.Modified = False
            App.closeDocument(name)


def bodies_of(doc):
    return sorted(o.Name for o in doc.Objects if o.TypeId == "PartDesign::Body" and o.Shape.Volume > 0)


def count(path):
    from fission180 import versions_ui

    return len(versions_ui.store_of(path).versions())


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import design_insert, versions_ui

    s["project"] = tempfile.mkdtemp(prefix="fission180-partly-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("AskDescription", False)
    App.ParamGet(PREFS).SetBool("UseGit", False)
    s["wheel"] = os.path.join(s["project"], "Wheel.FCStd")
    s["cart"] = os.path.join(s["project"], "Cart.FCStd")
    wheel = App.newDocument("Wheel")
    add_body(wheel, "Rim", 40)
    versions_ui._first_save(wheel.Name, s["wheel"])
    cart = App.newDocument("Cart")
    versions_ui._first_save(cart.Name, s["cart"])
    design_insert.insert_linked(cart, wheel, None)
    cart.recompute()
    versions_ui._save_version(cart.Name, "with a wheel")
    add_body(wheel, "Extra", 20)
    versions_ui._save_version(wheel.Name, "Extra")


setup.done = lambda: count(s["wheel"]) == 2 and count(s["cart"]) == 2
setup.done_what = "both designs saved"


def open_from_the_cart():
    from fission180 import versions_ui

    close_all()
    versions_ui.open_design(s["cart"])
    linked = versions_ui.doc_for_file(s["wheel"])
    h.check("1 FreeCAD read a part of Wheel for Cart", linked is not None and linked.Partial, linked)
    wheel = versions_ui.open_design(s["wheel"])
    s["doc"] = wheel.Name
    h.check("1 opened, it has both bodies", bodies_of(wheel) == ["Extra", "Rim"], bodies_of(wheel))
    h.check("1 it is whole", not wheel.Partial)
    h.check("1 it is in front", App.ActiveDocument.Name == wheel.Name, App.ActiveDocument.Name)
    wheel.getObject("RimBox").Length = 55
    wheel.recompute()
    versions_ui.set_modified(wheel, True)
    versions_ui._save_version(wheel.Name, "wider")


open_from_the_cart.done = lambda: count(s["wheel"]) == 3
open_from_the_cart.done_what = "Wheel's third version"


def saved():
    from fission180 import design_insert, versions, versions_ui

    xml = versions.read_design_xml(s["wheel"])
    h.check("2 the change is in the file", '"55.0' in xml or '"55"' in xml)
    h.check("2 both bodies are in the file", 'name="Extra"' in xml and 'name="Rim"' in xml)
    cart = versions_ui.doc_for_file(s["cart"])
    comp = design_insert.linked_components(cart)[0]
    source = design_insert.copy_features(comp)[0].Source
    h.check("2 Cart is still linked to it", source is not None and source.Document.Name == s["doc"])


def insert_copy():
    from fission180 import versions_ui

    close_all()
    versions_ui.open_design(s["cart"])
    new = App.newDocument("Truck")
    comp = versions_ui.insert_copy(s["wheel"], new, None, place=False)
    h.check("3 a copy has both bodies", comp is not None and len(bodies_of(new)) == 2, bodies_of(new))
    close_all()
    App.newDocument("Scratch")
    shutil.rmtree(s["project"], ignore_errors=True)


h.run(
    "files_partly_read",
    [setup, open_from_the_cart, saved, insert_copy],
    paced_by="state",
)
