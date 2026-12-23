# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every greyed command of the design tabs, the Form and the Simulation tab says why, in words of its own, in
the first line of its tooltip; and a design whose only body is a lattice is not told to "make a solid
first" (2026-12-23)."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

DESIGN = ("solid", "surface", "mesh", "sheet_metal", "plastic", "utilities")


def greyed(tabs):
    """{(tab, label): the reason its tooltip gives}"""
    from fission180 import ribbon_config as cfg, ribbon_ui, tips_ui

    available, found = set(Gui.listCommands()), {}
    for tab in cfg.TABS:
        for group in tab["groups"] if tab["id"] in tabs else []:
            for entry in cfg.iter_items(group["items"]):
                resolved = ribbon_ui.resolve(entry["command"], available)
                if resolved and resolved[0] != "__menu__" and not ribbon_ui.is_active(resolved):
                    found[tab["id"], entry["label"]] = tips_ui.info_for(entry)["reason"]
    return found


def look(where, tabs, some=True):
    from fission180 import search_core

    found = greyed(tabs)
    if some:
        h.check("%s: something is greyed" % where, bool(found))
    silent = sorted(k for k, why in found.items() if not why or why == search_core.GENERIC)
    h.check("%s: each says why" % where, not silent, silent)


def empty():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("GreyWhy")
    look("an empty design", DESIGN)


def one_box():
    doc = App.ActiveDocument
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 30, 20, 10
    doc.recompute()
    look("one box", DESIGN)


def form():
    from fission180 import form_ui

    form_ui.create_form()


form.done = lambda: __import__("fission180.form_ui", fromlist=["x"]).is_open()


def in_form():
    from fission180 import form_ui

    look("a form is open", ("form", "solid"))
    form_ui.cancel_form()


def card():
    from fission180 import tips_ui

    card = tips_ui.Card() if hasattr(tips_ui, "Card") else None
    if card is None:
        return
    card.fill({"label": "Fillet", "reason": "Because.", "note": "", "summary": "Rounds."}, False)
    h.check("the reason is a line of the card", card.reason.text() == "Because." and not card.reason.isHidden())
    card.fill({"label": "Fillet", "note": "", "summary": "Rounds."}, False)
    h.check("and gone without one", card.reason.isHidden())
    card.deleteLater()


def lattice():
    from fission180 import commands, lattice as lat, mesh

    words = "Fillet needs a solid to round: make one first (Create Sketch, then Extrude)."
    h.check("a solid: the words as they are", commands.solid_words(words) == words)
    kept = mesh.mesh_bodies, mesh.is_step, mesh.kind
    try:  # (a real lattice takes long, and lattice_dialog makes them)
        mesh.mesh_bodies, mesh.is_step, mesh.kind = lambda _d: [1], lambda _o: True, lambda _o: lat.KIND
        said = commands.solid_words(words)
        h.check("a lattice: what to do", "make one first" not in said and "before the lattice" in said, said)
        said = commands.solid_words("⚠ Make a solid first: Create Sketch, then Extrude.")
        h.check("a sentence of its own", said.startswith("⚠ The body here is a lattice"), said)
        mesh.is_step = lambda _o: False
        h.check("a scan: Convert Mesh", "Convert Mesh" in commands.solid_words(words), commands.solid_words(words))
    finally:
        mesh.mesh_bodies, mesh.is_step, mesh.kind = kept


h.run("grey_says_why", [empty, one_box, form, in_form, card, lattice], paced_by="state")
