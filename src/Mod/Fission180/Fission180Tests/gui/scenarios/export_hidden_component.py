# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export and 3D Print leave out the bodies of a hidden component, as Fusion does ("only
visible bodies are exported"), in every format (insert / export hunt, 2026-12-18). A
component hidden with the marking menu's Hide (the component picked in the browser) is
hidden alone: the bodies in it keep their own eyes on, and every format but STEP took them
for shown bodies, so an STL, 3MF, OBJ or IGES held a part nobody saw and 3D Print ticked it.
(The browser's eye on a component turns the eyes inside off too, so it never showed.)

The design: box1 0..40 x 0..30 x 10 (12000 mm3, drawn with real input) and a component
"Spare" holding a box 0..20 x 0..15 x 10 at x 100 (3000 mm3, made by script: the set-up).
Then only real input:

A  Click Spare's row in the browser, right-click an empty spot of the view, Hide (the
   marking menu): the component is hidden, its body's own eye stays on.
B  UTILITIES > Export, Whole design: STL (Binary), 3MF, OBJ and IGES each hold box1 only
   (12000 mm3, one solid for IGES); STEP too (it did already). Type Fission 180 Design
   (Fusion's archive, .f3d, is the whole design): the file holds both bodies and Spare.
C  UTILITIES > 3D Print: box1 ticked, Spare's body listed but not ticked. Cancel.
D  The eye of "Spare" again: shown; an STL of the whole design holds both (15000 mm3).
"""

import glob
import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import book_components_steps as bc
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import timeline_input as tl

V = App.Vector
OUT = os.path.join(i.OUT, "export_hidden_component")
state = {}


def export_dialog():
    from fission180 import export_ui

    d = export_ui.ExportDialog.last
    return d if d is not None and d.isVisible() else None


def print_dialog():
    from fission180 import export_ui

    d = export_ui.PrintDialog.last
    return d if d is not None and d.isVisible() else None


def spare():
    from fission180 import components

    found = [c for c in components.list_components(App.ActiveDocument) if c.Label == "Spare"]
    return found[0] if found else None


def setup():
    os.makedirs(OUT, exist_ok=True)
    for path in glob.glob(os.path.join(OUT, "*")):
        os.remove(path)
    comp = bc.new_component("Spare", at=(100, 0, 0))
    bc.add_box(comp, (0, 0, 20, 15), 10)
    App.ActiveDocument.recompute()
    App.ActiveDocument.saveAs(os.path.join(OUT, "hidden.FCStd"))
    state["label"] = App.ActiveDocument.Label
    i.record_exports()
    del i.opened_folders[:]
    h.check("set-up: Spare holds a 3000 mm3 body", spare() is not None and len(s.bodies()) == 2)


# -- A --------------------------------------------------------------------------------------------
def a_pick():
    h.click_empty()
    h.check("Spare's row", tl.click_row("Spare"))


a_pick.done = lambda: [x.ObjectName for x in Gui.Selection.getSelectionEx()] == [spare().Name]
a_pick.done_what = "Spare picked"


def a_menu():
    """A right click on an empty spot of the view: the marking menu (the pick stays)."""
    from PySide import QtCore

    from fission180 import marking_menu
    from Fission180Tests.gui import widget_input as w

    marking_menu._last_menu["widget"] = None
    gl = h.gl_widget()
    w.click(gl, h._empty_spot(gl), button=QtCore.Qt.RightButton)
    state["menu"] = marking_menu._last_menu["widget"]


a_menu.done = lambda: state.get("menu") is not None and state["menu"].isVisible()
a_menu.done_what = "the marking menu"


def a_hide():
    """Hide in the marking menu: in its list, or on its ring."""
    from PySide import QtWidgets

    from Fission180Tests.gui import widget_input as w

    menu = state.get("menu")
    if not h.check("A the marking menu", menu is not None):
        return
    listing = getattr(menu, "list", None)
    for n in range(listing.count() if listing is not None else 0):
        row = listing.item(n)
        if row.text().split("    ")[0] == "Hide":
            w.click(listing.viewport(), listing.visualItemRect(row).center())
            return
    for button in menu.findChildren(QtWidgets.QToolButton):
        if button.text() == "Hide":
            w.click(button)
            return
    h.check("A the marking menu has Hide", False)


a_hide.done = lambda: spare() is not None and not spare().ViewObject.Visibility
a_hide.done_what = "Spare hidden"


def a_check():
    from fission180 import bodies, components

    inside = components.bodies_in(App.ActiveDocument, spare(), recursive=True)
    h.check(
        "A Spare hidden, its body's own eye still on",
        inside and all(bodies.is_shown(b) for b in inside),
        [bodies.is_shown(b) for b in inside],
    )


# -- B --------------------------------------------------------------------------------------------
def export_steps(fmt, name):
    def open_it():
        h.fit()
        i.ribbon_tab("UTILITIES")
        h.ribbon("Export")

    def choose():
        d = export_dialog()
        if not h.check("%s: the Export dialog" % fmt, d is not None):
            return
        b.choose(d.what, "Whole design")
        b.choose(d.type, fmt)
        b.type_into(d.folder, OUT)
        b.type_into(d.name, name)

    def export():
        d = export_dialog()
        if d is not None:
            b.click_widget(d.export_button)

    open_it.done = lambda: export_dialog() is not None
    open_it.done_what = "the Export dialog"
    export.done = lambda: export_dialog() is None
    export.done_what = "the Export dialog closed"
    return [open_it, choose, export]


def mesh_holds(name, volume, what):
    def step():
        found = glob.glob(os.path.join(OUT, name + ".*"))
        if not h.check("%s: written" % what, len(found) == 1, found):
            return
        got = i.read_mesh_volume(found[0])[0]
        h.check("%s: %.0f mm3" % (what, volume), i.within(got, volume, 0.01), got)

    return step


def cad_holds(name, solids, volume, what):
    def step():
        found = glob.glob(os.path.join(OUT, name + ".*"))
        if not h.check("%s: written" % what, len(found) == 1, found):
            return
        got = i.read_step(found[0])
        h.check(
            "%s: %d solid(s), %.0f mm3" % (what, solids, volume),
            got[0] == solids and i.close(got[1], volume, 1e-4),
            got,
        )

    return step


def design_holds(name):
    def step():
        import zipfile

        found = glob.glob(os.path.join(OUT, name + ".FCStd"))
        if not h.check("B Fission 180 Design: written", len(found) == 1, os.listdir(OUT)):
            return
        with zipfile.ZipFile(found[0]) as archive:
            text = archive.read("Document.xml").decode("utf-8", "replace")
        h.check(
            "B Fission 180 Design: the whole design, the hidden component's body too",
            text.count('type="PartDesign::Body"') == 2 and 'value="Spare"' in text,
            text.count('type="PartDesign::Body"'),
        )
        doc = App.ActiveDocument
        h.check(
            "B the design itself is unchanged (its own file, its name)",
            doc.FileName.endswith("hidden.FCStd") and doc.Label == state.get("label"),
            (doc.FileName, doc.Label),
        )

    return step


# -- C --------------------------------------------------------------------------------------------
def c_open():
    h.fit()
    i.ribbon_tab("UTILITIES")
    h.ribbon("3D Print")


c_open.done = lambda: print_dialog() is not None
c_open.done_what = "the 3D Print dialog"


def c_check():
    d = print_dialog()
    if not h.check("C the 3D Print dialog", d is not None):
        return
    from fission180 import components

    listed = [d.bodies.item(n).text() for n in range(d.bodies.count())]
    chosen = d.bodies.chosen()
    h.check("C both bodies listed", len(listed) == 2, listed)
    h.check(
        "C only box1 ticked (not Spare's body)",
        len(chosen) == 1 and not components.is_inside(chosen[0], spare()),
        ([x.Label for x in chosen], listed),
    )


def c_cancel():
    d = print_dialog()
    if d is not None:
        i.dialog_button(d, "Cancel")


c_cancel.done = lambda: print_dialog() is None
c_cancel.done_what = "the 3D Print dialog closed"


# -- D --------------------------------------------------------------------------------------------
def d_show():
    h.check("the browser has Spare's eye", tl.click_eye("Spare"))


def d_check():
    comp = spare()
    h.check("D Spare shown", comp is not None and comp.ViewObject.Visibility)


h.run(
    "export_hidden_component",
    [i.new_design("ExportHidden")]
    + s.box_steps("box1", (0, 0, 40, 30), 10, i.XY_CLICK)
    + [setup, a_pick, a_menu, a_hide, a_check]
    + export_steps("STL (Binary)", "hidden_stl")
    + [mesh_holds("hidden_stl", 12000.0, "B STL")]
    + export_steps("3MF", "hidden_3mf")
    + [mesh_holds("hidden_3mf", 12000.0, "B 3MF")]
    + export_steps("OBJ", "hidden_obj")
    + [mesh_holds("hidden_obj", 12000.0, "B OBJ")]
    + export_steps("IGES", "hidden_iges")
    + [cad_holds("hidden_iges", 1, 12000.0, "B IGES")]
    + export_steps("STEP", "hidden_step")
    + [cad_holds("hidden_step", 1, 12000.0, "B STEP")]
    + export_steps("Fission 180 Design", "hidden_design")
    + [design_holds("hidden_design")]
    + [c_open, c_check, c_cancel, d_show, d_check]
    + export_steps("STL (Binary)", "shown_stl")
    + [mesh_holds("shown_stl", 15000.0, "D STL"), lambda: h.shot("end")],
    paced_by="state",
)
