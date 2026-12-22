# SPDX-License-Identifier: LGPL-2.1-or-later
"""Get Latest for one reference, a folder dragged onto a folder, Close All (gap G-38).

A project with Parts/Wheel (a 10 mm cube) and Parts/Axle (a 10 x 10 x 20 box), the folder
Archive, and Cart, which inserts both.

  1. Both are saved again elsewhere (Wheel: 20 mm cube 8000 and a second body of 1000; Axle:
     10 x 10 x 30, 3000). The Out-of-Date menu lists each by itself and Get All Latest.
     "Get Latest: Wheel": Cart has Wheel's 9000 and still the old Axle (2000). Undo is one step.
  2. Get All Latest... only Axle is left, so the menu says Get Latest: 12000 in all.
  3. The Parts folder's card dragged onto Archive: it moves there with its designs; Cart's
     links follow. Archive onto itself is refused by the card.
  4. Close All (the tab's right-click menu) with a saved design changed, a design never saved
     and changed, and Cart: Fission 180's own dialog asks about the new one only; Cancel keeps
     all three open. FreeCAD's own question never shows.
  5. FreeCAD's own menu entry Close All: the same dialog; Don't Save: nothing is open any
     more, not even the hidden designs read for Cart, and the changed one has a new version.
  6. Close Others keeps the tab clicked; on Home's tab every design closes.
"""

import os
import shutil
import tempfile
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import widget_input as wi

s = {}


def ui():
    from fission180 import versions_ui

    return versions_ui


def button():
    return p2.child(Gui.getMainWindow(), "Fission180OutOfDate")


def near(a, b):
    return p2.near(a, b)


def design(path, boxes):
    doc = App.newDocument("Made")
    for i, (name, size) in enumerate(boxes):
        p2.make_box(doc, name, *size, at=App.Vector(50 * i, 0, 0))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    return path


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    s["project"] = tempfile.mkdtemp(prefix="fission180-refs-")
    p2.set_project(s["project"])
    App.ParamGet(p2.PREFS).SetBool("UseGit", False)
    App.ParamGet(p2.PREFS).SetBool("AskDescription", False)
    os.makedirs(os.path.join(s["project"], "Archive"))
    parts = os.path.join(s["project"], "Parts")
    s["wheel"] = design(os.path.join(parts, "Wheel.FCStd"), [("Body", (10, 10, 10))])
    s["axle"] = design(os.path.join(parts, "Axle.FCStd"), [("Body", (10, 10, 20))])
    time.sleep(1.1)  # on purpose: another saved date (FreeCAD keeps whole seconds)
    # (the newer Wheel is Wheel itself, changed and with one body more, kept aside)
    other = tempfile.mkdtemp(prefix="fission180-other-")
    for name in ("wheel", "axle"):
        shutil.copyfile(s[name], os.path.join(other, name + ".FCStd"))
        doc = App.openDocument(os.path.join(other, name + ".FCStd"))
        box = [o for o in doc.Objects if o.TypeId == "PartDesign::AdditiveBox"][0]
        if name == "wheel":
            box.Length = box.Width = box.Height = 20
            p2.make_box(doc, "Hub", 10, 10, 10, at=App.Vector(50, 0, 0))
        else:
            box.Height = 30
        doc.recompute()
        doc.save()
        App.closeDocument(doc.Name)
        s["new_" + name] = os.path.join(other, name + ".FCStd")
    cart = App.newDocument("Cart")
    p2.make_box(cart, "Frame", 40, 20, 2)
    s["cart"] = os.path.join(s["project"], "Cart.FCStd")
    p2.save_new(cart, s["cart"])
    for name in ("wheel", "axle"):
        ui().insert_design(s[name])
        if Gui.Control.activeDialog():
            h.task_button("OK")
    cart.save()
    p2.process()


def ready():
    cart = p2.doc_named("Cart")
    h.check("0 Cart holds both (3000)", near(p2.link_volume(cart), 3000), p2.link_volume(cart))
    shutil.copyfile(s["new_wheel"], s["wheel"])
    shutil.copyfile(s["new_axle"], s["axle"])


ready.done = lambda: button().isVisible() and p2.out_of_date_shown()
ready.done_what = p2.OUT_OF_DATE_READ


def one_reference():
    result = p2.click_menu_entry(button(), "Get Latest: Wheel")
    texts = result.get("texts") or []
    h.check("1 the menu has Get Latest: Wheel", result["ok"], texts)
    h.check("1 ... Get Latest: Axle", "Get Latest: Axle" in texts, texts)
    h.check("1 ... and Get All Latest", "Get All Latest" in texts, texts)


def one_taken():
    cart = p2.doc_named("Cart")
    volume = p2.link_volume(cart)
    h.check("1 Wheel's 9000 (its new body too), the old Axle's 2000", near(volume, 11000), volume)
    left = [(k, w) for k, _n, w in ui().out_of_date(cart)]
    h.check("1 only Axle is out of date", len(left) == 1 and "Axle" in left[0][1], left)
    names = list(cart.UndoNames)
    h.check("1 one undo step", names and names[0] == "Get Latest", names)


one_taken.done = p2.out_of_date_shown
one_taken.done_what = p2.OUT_OF_DATE_READ


def the_rest():
    result = p2.click_menu_entry(button(), "Get Latest")
    h.check("2 one left: the menu says Get Latest", result["ok"], result.get("texts"))
    volume = p2.link_volume(p2.doc_named("Cart"))
    h.check("2 Axle's 3000 too: 12000", near(volume, 12000), volume)
    p2.doc_named("Cart").save()


def closed_for_the_move():
    for name in list(App.listDocuments()):
        ui().close_without_asking(App.getDocument(name))
    Gui.runCommand("Fission180_DataPanel")


closed_for_the_move.done = lambda: p2.panel_item("Parts")[1] is not None
closed_for_the_move.done_what = "the Data Panel shows Parts"


def drag_folder():
    from fission180 import data_panel_core, data_panel_ui

    lst, parts = p2.panel_item("Parts")
    _l, archive = p2.panel_item("Archive")
    at = lst.visualItemRect(archive).center()
    dragged = []
    data_panel_ui.DRAG_HOOK = dragged.extend
    try:
        start = lst.visualItemRect(parts).center()
        wi.drag(lst.viewport(), start, lst.viewport().mapToGlobal(at))
    finally:
        data_panel_ui.DRAG_HOOK = None
    folder = os.path.join(s["project"], "Parts")
    h.check("3 a folder card can be dragged", dragged == [folder], dragged)
    h.check(
        "3 not onto itself",
        data_panel_core.move_target([folder], folder) == [],
        data_panel_core.move_target([folder], folder),
    )
    from PySide import QtGui

    mime = data_panel_ui.make_mime([folder])
    event = QtGui.QDropEvent(
        QtCore.QPointF(at), QtCore.Qt.CopyAction, mime, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier
    )
    lst.dropEvent(event)
    h.check("3 the Archive card takes it", event.isAccepted())


drag_folder.done = lambda: not os.path.exists(os.path.join(s["project"], "Parts"))
drag_folder.done_what = "the folder to move"


def folder_moved():
    from fission180 import versions

    moved = os.path.join(s["project"], "Archive", "Parts")
    h.check("3 its designs came along", sorted(
        f for f in os.listdir(moved) if f.endswith(".FCStd")
    ) == ["Axle.FCStd", "Wheel.FCStd"], os.listdir(moved))
    xml = versions.read_design_xml(s["cart"])
    h.check(
        "3 Cart's links follow",
        'file="Archive/Parts/Wheel.FCStd"' in xml and 'file="Archive/Parts/Axle.FCStd"' in xml,
    )
    ui().hide_panel()


# -- Close All ----
def three_open():
    ui().open_design(s["cart"])
    s["plate"] = os.path.join(s["project"], "Plate.FCStd")
    plate = App.newDocument("Plate")
    p2.make_box(plate, "Body", 5, 5, 5)
    p2.save_new(plate, s["plate"])
    p2.make_box(plate, "More", 6, 6, 6)
    fresh = App.newDocument("Fresh")
    p2.make_box(fresh, "Body", 7, 7, 7)
    h.fit()


three_open.done = lambda: tabs() is not None and len(designs_shown()) == 3
three_open.done_what = "three tabs"


def designs_shown():
    """The tabs that show a design (not Home's)."""
    bar = tabs()
    return [bar.tabText(i) for i in range(bar.count()) if bar.tabText(i) != "Home"]


def tabs():
    return h.document_tabs()


def on_tab(text, entry):
    bar = tabs()
    index = [i for i in range(bar.count()) if bar.tabText(i).startswith(text)][0]
    return wi.right_click(bar, bar.tabRect(index).center(), entry)


def ask():
    return p2.dialog("Fission180CloseDialog")


def close_all_from_a_tab():
    h.check("4 a tab's menu has Close All", on_tab("Cart", "Close All"))


close_all_from_a_tab.done = lambda: ask() is not None
close_all_from_a_tab.done_what = "Fission 180's Close dialog"


def cancel_it():
    h.check("4 it asks about Fresh", "Fresh" in ask().windowTitle(), ask().windowTitle())
    h.check("4 FreeCAD asks nothing", not h.native_dialogs(), h.native_dialogs())
    h.shot("close-all-asks")
    wi.click(p2.child(ask(), "Fission180CloseCancel"))


cancel_it.done = lambda: ask() is None
cancel_it.done_what = "the dialog to close"


def all_still_open():
    h.check("4 Cancel: all three are open", len(designs_shown()) == 3, designs_shown())
    action = Gui.Command.get("Std_CloseAllWindows").getAction()[0]
    action.trigger()  # (FreeCAD's File > Close All)


all_still_open.done = lambda: ask() is not None
all_still_open.done_what = "FreeCAD's Close All asks with Fission 180's dialog"


def give_up_fresh():
    wi.click(p2.child(ask(), "Fission180CloseDiscard"))


give_up_fresh.done = lambda: not App.listDocuments()
give_up_fresh.done_what = "every design to close"


def all_closed():
    h.check("5 nothing is open any more", not App.listDocuments(), list(App.listDocuments()))
    listed = ui().store_of(s["plate"]).versions()
    words = [v.description for v in listed]
    h.check(
        "5 the changed design is kept as a new version",
        words[-1:] == ["Automatic version on close"] and words.count(words[-1]) == 1,
        words,
    )
    for name in ("One", "Two"):
        doc = App.newDocument(name)
        Gui.getDocument(doc.Name).Modified = False


all_closed.done = lambda: len(designs_shown()) == 2
all_closed.done_what = "two tabs"


def close_others():
    h.check("6 a tab's menu has Close Others", on_tab("One", "Close Others"))


close_others.done = lambda: len(App.listDocuments()) == 1
close_others.done_what = "the other design to close"


def one_left():
    left = [App.getDocument(n).Label for n in App.listDocuments()]
    h.check("6 One stays", left == ["One"], left)
    if "Home" in [tabs().tabText(i) for i in range(tabs().count())]:
        h.check("6 Home's menu has Close Others", on_tab("Home", "Close Others"))
    else:
        h.check("6 the Home tab is there", False, [tabs().tabText(i) for i in range(tabs().count())])


one_left.done = lambda: not App.listDocuments()
one_left.done_what = "Close Others on Home's tab closes every design"


h.run(
    "files_references_close",
    [
        setup,
        ready,
        one_reference,
        one_taken,
        the_rest,
        closed_for_the_move,
        drag_folder,
        folder_moved,
        three_open,
        close_all_from_a_tab,
        cancel_it,
        all_still_open,
        give_up_fresh,
        all_closed,
        close_others,
        one_left,
    ],
    paced_by="state",
)
