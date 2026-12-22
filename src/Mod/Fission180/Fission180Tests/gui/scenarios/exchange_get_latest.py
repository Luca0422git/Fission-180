# SPDX-License-Identifier: LGPL-2.1-or-later
"""An external component (Fusion: a design inserted into the current design keeps a link to
its own file; the browser shows the link; when that design changes the component is out of
date until Get Latest; it is not edited in place: open the design or Break Link). Real
input: the Data Panel's right-click menu, Esc, clicks and right-clicks on browser rows, a
click on a face, Q (Press Pull), the Out-of-Date button.

A project folder with Wheel.FCStd (a 10 mm box) and Cart.FCStd (a plate), Cart open.
L1  Data Panel: right-click Wheel > Insert into Current Design, Esc: a component Wheel,
    linked; its row says "Linked to Wheel.FCStd"; its menu has Get Latest and Break Link
    (the plate's has neither).
L2  Not edited in place: double-click the Wheel row (activate): refused, with the reason
    (open Wheel, or Break Link), Wheel is not active; right-click its body > Activate Body:
    refused too; Q (Press Pull), click Wheel's top face: refused with the reason (Press Pull
    takes nothing), Esc: nothing added.
L3  Another program saves Wheel.FCStd with a 30 mm long box: the Out-of-Date button shows and
    the Wheel row says out of date; the solid is still the old one (1000).
L4  Right-click Wheel > Get Latest: 3000; the row is up to date again, the button goes.
L5  Cart saved and closed; Wheel saved again elsewhere (40 mm); Cart opened: Wheel is brought
    up to date at once (4000) and Fission 180 says so, by name.
L6  Right-click Wheel > Open: Wheel's own design opens in its own tab; its box made 50 long
    and saved there; back in Cart: out of date; Get Latest: 5000.
L7  Right-click Wheel > Break Link; double-click the Wheel row: it is the active component.
"""

import os
import shutil
import tempfile
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import exchange_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import versions_input as vi
from Fission180Tests.gui import widget_input as w

V = App.Vector
s = {}
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"


def cart():
    return App.getDocument("Cart") if "Cart" in App.listDocuments() else None


def wheel_comp():
    return x.comp("Wheel", cart())


def wheel_body():
    comp = wheel_comp()
    found = x.bodies_in(comp, cart()) if comp is not None else []
    return found[0] if found else None


def volume():
    body = wheel_body()
    return round(body.Shape.Volume, 3) if body is not None else None


def linked():
    from fission180 import design_insert

    comp = wheel_comp()
    return comp is not None and design_insert.is_linked(comp)


def tip(label="Wheel"):
    row = t.tree().row(label)
    return row.toolTip(1) if row is not None else ""


def button():
    return p2.child(Gui.getMainWindow(), "Fission180OutOfDate")


def _wheel(path, length):
    d = App.newDocument("WheelMaker")
    body = d.addObject("PartDesign::Body", "Body")
    box = d.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, 10, 10
    d.recompute()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    d.saveAs(path)
    Gui.getDocument(d.Name).Modified = False
    App.closeDocument(d.Name)


def setup():
    from fission180 import components

    Gui.activateWorkbench("Fission180Workbench")
    s["project"] = tempfile.mkdtemp(prefix="fission180-external-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("AskDescription", True)
    s["wheel"] = os.path.join(s["project"], "Wheel.FCStd")
    s["elsewhere"] = tempfile.mkdtemp(prefix="fission180-external-other-")
    _wheel(s["wheel"], 10)
    _wheel(os.path.join(s["elsewhere"], "30", "Wheel.FCStd"), 30)
    _wheel(os.path.join(s["elsewhere"], "40", "Wheel.FCStd"), 40)
    doc = App.newDocument("Cart")
    import Part

    plate = components.new_body_in(doc, None, "Plate")
    base = doc.addObject("Part::Feature", "PlateShape")
    base.Shape = Part.makeBox(60, 40, 2, App.Vector(-70, 0, 0))
    plate.BaseFeature = base
    doc.recompute()
    s["cart"] = os.path.join(s["project"], "Cart.FCStd")
    doc.saveAs(s["cart"])
    Gui.getDocument("Cart").Modified = False
    h.fit()
    from fission180 import versions_ui

    versions_ui.show_panel()


def menu_on_card(text_start, entry):
    lst = vi.panel_list()
    if not h.check("the Data Panel", lst is not None):
        return False
    for k in range(lst.count()):
        item = lst.item(k)
        if item.text().startswith(text_start):
            rect = lst.visualItemRect(item)
            ok = w.right_click(lst.viewport(), rect.center(), entry)
            h.check("Data Panel menu %s > %s" % (text_start, entry), ok)
            return ok
    h.check("a card %s" % text_start, False, [lst.item(k).text() for k in range(lst.count())])
    return False


def move_panel():
    from fission180 import component_move_ui, taskui

    p = taskui.current()
    return p if isinstance(p, component_move_ui.ComponentMovePanel) else None


# -- L1 ----------------------------------------------------------------------------------------
def l1_insert():
    menu_on_card("Wheel", "Insert into Current Design")


def l1_escape():
    h.check("L1 the Move dialog", move_panel() is not None)
    h.press(QtCore.Qt.Key_Escape)


def l1_check():
    h.check("L1 a linked component Wheel", linked(), x.labels(cart()))
    h.check("L1 its copy of Wheel's box (1000)", volume() == 1000, volume())
    h.check("L1 its row says where it is linked", "Linked to Wheel.FCStd" in tip(), tip())
    h.check("L1 not out of date", "out of date" not in tip(), tip())
    entries = [e for e, _on in t.row_menu_entries("Wheel")]
    h.check("L1 its menu has Get Latest", "Get Latest" in entries, entries)
    h.check("L1 and Break Link", "Break Link" in entries, entries)
    plate = [e for e, _on in t.row_menu_entries("Plate")]
    h.check("L1 the plate's menu has neither", "Get Latest" not in plate, plate)
    h.shot("1-linked")


# -- L2 ----------------------------------------------------------------------------------------
def l2_activate():
    from fission180 import commands

    commands._TOLD["msg"] = None
    t.double_click_row("Wheel")


def l2_refused():
    from fission180 import components

    said = x.told()
    h.check("L2 activating Wheel is refused with the reason", "Break Link" in said, said)
    h.check("L2 it names the design", "Wheel.FCStd" in said, said)
    active = components.active_component(cart())
    h.check("L2 Wheel is not active", active is not wheel_comp(), active and active.Label)
    from fission180 import commands

    commands._TOLD["msg"] = None
    body = wheel_body()
    t.row_menu(body.Label if body else "Body", "Activate Body")


def l2_body_refused():
    from fission180 import components

    said = x.told()
    h.check("L2 Activate Body is refused too", "Break Link" in said, said)
    h.check("L2 the Wheel body is not active", components.active_body(cart()) is not wheel_body())
    s["steps"] = len(wheel_body().Group)
    from fission180 import commands

    commands._TOLD["msg"] = None
    h.click_empty()
    h.press("q")


def l2_press_pull():
    from fission180 import presspull_ui

    h.check("L2 Q: Press Pull waits for a face", presspull_ui.PressPullPanel.last is not None)
    h.click(V(5, 5, 10))


def l2_press_pull_refused():
    from fission180 import presspull_ui

    said = x.told()
    h.check("L2 Wheel's face is refused with the reason", "Break Link" in said, said)
    p = presspull_ui.PressPullPanel.last
    h.check("L2 the dialog says it too", p is not None and "Break Link" in p.message.text())
    h.check("L2 it took nothing", p is not None and p.mode is None, p and p.mode)
    h.press(QtCore.Qt.Key_Escape)


def l2_press_pull_closed():
    h.check("L2 Esc closed Press Pull", not Gui.Control.activeDialog())
    h.check("L2 nothing added", len(wheel_body().Group) == s["steps"], wheel_body().Group)
    h.check("L2 still 1000", volume() == 1000, volume())


# -- L3 ----------------------------------------------------------------------------------------
def l3_changed_elsewhere():
    h.check("L3 no Out-of-Date button yet", not button().isVisible())
    shutil.copyfile(os.path.join(s["elsewhere"], "30", "Wheel.FCStd"), s["wheel"])


def l3_seen():
    return p2.out_of_date_shown() and button().isVisible()


l3_changed_elsewhere.done = l3_seen
l3_changed_elsewhere.done_what = p2.OUT_OF_DATE_READ


def l3_check():
    from fission180 import design_insert, versions_ui

    h.check(
        "L3 the Out-of-Date button shows",
        button().isVisible(),
        (versions_ui.out_of_date(cart()), design_insert.out_of_date(wheel_comp())),
    )
    h.check("L3 the Wheel row says out of date", "out of date" in tip(), tip())
    h.check("L3 still the old solid until Get Latest", volume() == 1000, volume())
    h.shot("2-out-of-date")
    t.row_menu("Wheel", "Get Latest")


# -- L4 ----------------------------------------------------------------------------------------
def active_name():
    return App.ActiveDocument.Name if App.ActiveDocument is not None else None


def l4_latest():
    h.check("L4 Get Latest: 3000", volume() == 3000, volume())
    h.check("L4 Cart is still the active design", active_name() == "Cart", active_name())
    h.check("L4 the row is up to date again", "out of date" not in tip(), tip())
    h.check("L4 it says so", "up to date" in x.told(), x.told())


l4_latest.done = p2.out_of_date_shown
l4_latest.done_what = p2.OUT_OF_DATE_READ


def l4_button_gone():
    h.check("L4 the Out-of-Date button went", not button().isVisible())


# -- L5 ----------------------------------------------------------------------------------------
def l5_reopen():
    from fission180 import commands

    doc = cart()
    doc.save()
    Gui.getDocument("Cart").Modified = False
    for name in list(App.listDocuments()):
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)
    shutil.copyfile(os.path.join(s["elsewhere"], "40", "Wheel.FCStd"), s["wheel"])
    commands._TOLD["msg"] = None
    App.openDocument(s["cart"])


def l5_told():
    return "Brought up to date" in (x.told() or "")


l5_reopen.done = l5_told
l5_reopen.done_what = "the notice that Wheel was brought up to date (just after the opening)"


def l5_check():
    h.check("L5 opened: Wheel brought up to date (4000)", volume() == 4000, volume())
    h.check("L5 Cart is the active design", active_name() == "Cart", active_name())
    h.check("L5 the browser shows Cart", t.tree().row("Cart") is not None, t.labels()[:3])
    said = x.told()
    h.check("L5 it says so, by name", "Wheel" in said and "saved design" in said, said)
    h.check("L5 the row is up to date", "out of date" not in tip(), tip())
    h.check("L5 still linked", linked())


# -- L6 ----------------------------------------------------------------------------------------
class _Fronts:
    """Who brought which design to the front while L6 ran, for the message when it fails: on
    GitHub Cart was in front again after Wheel's Open (twice in run 50862937172), which never
    happened in the sandbox (docs/fission180/dev/hunt-reports/flaky.md)."""

    def __init__(self):
        self.seen = []
        self.start = time.monotonic()
        self.area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
        App.addDocumentObserver(self)
        self.area.subWindowActivated.connect(self.tab)
        app = QtWidgets.QApplication.instance()
        app.focusChanged.connect(self.focus)
        app.focusWindowChanged.connect(self.window)

    def focus(self, old, now):
        self.note("keyboard %s -> %s" % (self.name(old), self.name(now)))

    def window(self, now):
        self.note("window %s" % (now.objectName() if now is not None else None))

    @staticmethod
    def name(widget):
        """A widget, and the tab it is in."""
        if widget is None:
            return "none"
        parent = widget
        while parent is not None and not isinstance(parent, QtWidgets.QMdiSubWindow):
            parent = parent.parentWidget()
        tab = " in %s" % parent.windowTitle() if parent is not None else ""
        return type(widget).__name__ + tab

    def note(self, what):
        frames = traceback.extract_stack()[:-2][-4:]
        self.seen.append(
            "%d ms %s (%s)"
            % (
                (time.monotonic() - self.start) * 1000,
                what,
                " > ".join("%s:%d" % (os.path.basename(f.filename), f.lineno) for f in frames),
            )
        )

    def slotActivateDocument(self, doc):
        self.note("design %s" % doc.Name)

    def tab(self, sub):
        self.note("tab %s" % (sub.windowTitle() if sub is not None else None))

    def stop(self):
        App.removeDocumentObserver(self)
        self.area.subWindowActivated.disconnect(self.tab)
        app = QtWidgets.QApplication.instance()
        app.focusChanged.disconnect(self.focus)
        app.focusWindowChanged.disconnect(self.window)
        if os.environ.get("FISSION180_TRACE_FRONTS"):
            print("\n".join(["[Fission 180] fronts:"] + self.seen))


def l6_open():
    s["fronts"] = _Fronts()
    entries = [e for e, _on in t.row_menu_entries("Wheel")]
    h.check("L6 the menu offers Open", "Open" in entries, entries)
    t.row_menu("Wheel", "Open")


def l6_opened():
    s["fronts"].stop()
    d = App.ActiveDocument
    open_now = {}
    for name, doc in App.listDocuments().items():
        gdoc = Gui.getDocument(name)
        views = gdoc.mdiViewsOfType("Gui::View3DInventor") if gdoc is not None else None
        open_now[name] = (doc.Label, None if views is None else len(views))
    h.check(
        "L6 Wheel's own design is open and active",
        d is not None and os.path.normcase(d.FileName) == os.path.normcase(s["wheel"]),
        # (which designs are open, and their 3D views; who came in front, and from where)
        (d and d.FileName, open_now, s["fronts"].seen),
    )
    gd = Gui.getDocument(d.Name) if d is not None else None
    h.check("L6 in a view of its own", gd is not None and gd.ActiveView is not None)
    box = d.getObject("Box") if d is not None else None
    h.check("L6 its Box can be changed there", box is not None)
    if box is not None:
        box.Length = 50  # (changed in Wheel's design: what a person does there)
        d.recompute()
        d.save()
        Gui.getDocument(d.Name).Modified = False
    App.setActiveDocument("Cart")
    Gui.setActiveDocument("Cart")


def l6_back_in_cart():
    h.check("L6 back in Cart: Wheel out of date", "out of date" in tip(), tip())
    t.row_menu("Wheel", "Get Latest")


l6_back_in_cart.done = p2.out_of_date_shown
l6_back_in_cart.done_what = p2.OUT_OF_DATE_READ


def l6_latest():
    h.check("L6 Get Latest takes the change made in Wheel (5000)", volume() == 5000, volume())
    h.check("L6 Cart is still the active design", active_name() == "Cart", active_name())


# -- L7 ----------------------------------------------------------------------------------------
def l7_break():
    entries = [e for e, _on in t.row_menu_entries("Wheel")]
    h.check("L7 the menu offers Break Link", "Break Link" in entries, entries)
    t.row_menu("Wheel", "Break Link")


def l7_activate():
    h.check("L7 no longer linked", not linked())
    h.check("L7 its row no longer says linked", "Linked to" not in tip(), tip())
    t.double_click_row("Wheel")


def l7_check():
    from fission180 import components

    active = components.active_component(cart())
    h.check("L7 Wheel is the active component", active is wheel_comp(), active and active.Label)


def cleanup():
    from fission180 import versions_ui

    try:
        versions_ui.hide_panel()
    except Exception:
        pass
    for name in list(App.listDocuments()):
        try:
            Gui.getDocument(name).Modified = False
        except Exception:
            pass
        App.closeDocument(name)
    App.ParamGet(PREFS).RemString("ProjectFolder")
    shutil.rmtree(s["project"], ignore_errors=True)
    shutil.rmtree(s["elsewhere"], ignore_errors=True)
    h.new_errors()


h.run(
    "exchange_get_latest",
    [
        setup,
        l1_insert,
        l1_escape,
        l1_check,
        l2_activate,
        l2_refused,
        l2_body_refused,
        l2_press_pull,
        l2_press_pull_refused,
        l2_press_pull_closed,
        l3_changed_elsewhere,
        l3_check,
        l4_latest,
        l4_button_gone,
        l5_reopen,
        l5_check,
        l6_open,
        l6_opened,
        l6_back_in_cart,
        l6_latest,
        l7_break,
        l7_activate,
        l7_check,
        cleanup,
    ],
    paced_by="state",
)
