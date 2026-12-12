# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR menus on the left controller (fission180/vr_menus.py, the VR port's Task 5; Luca's
sketches 2 and 3 in docs/fission180/vr-ui-drafts/), without a headset: a pretend VR frame (a
Coin room, the controllers driven through vr_input's frame_dict / hand_dict), stand-in panels
(Fission180Tests/gui/fake_panels.py: the test is the laser) and the real desktop behind them.

A  Y opens the palette on the left controller: the SOLID tab's pinned tools on the inner arc
   in the ribbon's order, the ring of its groups (CREATE ... SELECT); it is painted.
B  The left stick as a selection wheel: tilted towards Fillet it highlights Fillet; back in
   the middle the highlight stays.
C  Tilted all the way on MODIFY: MODIFY fans out with all its tools (its separators as gaps). The
   left trigger first folds MODIFY back (the palette stays open); with nothing fanned out it
   closes the palette (E).
D  The laser + trigger on Extrude: the same command the ribbon's Extrude button runs (through
   the ribbon's own run, resolved as the ribbon resolves it): Extrude's dialog opens and the
   palette closes. The dialog is cancelled. Again with the stick: tilted to Extrude, back to
   the middle, pressed in.
E  A greyed tool (SELECT > Components: not in Fission 180 yet) does nothing: nothing runs, the
   palette stays open.
F  ≡ opens the menu: SURFACE in its toolbar tabs makes SURFACE the desktop ribbon's tab, and the
   palette then shows SURFACE's tools (and follows the desktop to MESH while open); SOLID again.
G  New makes a new design; the VrMenus document's tab brings it back to the front; the new
   design's x closes it.
H  Undo takes back the last change.
I  Wireframe draws the box as wires (FreeCAD's draw style); As is puts it back. Hologram (View's
   switch) goes on and off again.
I2 Quick access has File (Home, File, New, Open, Save, Undo, Redo): it opens the File page, every
   entry of the desktop's File menu in its order, greyed as there; Back and the left trigger go
   back to the ≡ menu; New Design runs what the desktop's File > New Design runs.
J  Background colour green asks VR for (0, 1, 0); Reset to true size resets the world; Close VR
   closes VR.
K  The layer closed: its panels are gone; no error anywhere.
"""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
from PySide import QtWidgets

from Fission180Tests.gui import fake_panels
from Fission180Tests.gui import harness as h

DOC = "VrMenus"
HEAD = (0.0, 1.6, 0.0, 0.0, 0.0, 0.0, 1.0)
LEFT_GRIP = (-0.15, 1.15, -0.35, 0.0, 0.0, 0.0, 1.0)
RIGHT_AIM = (0.15, 1.15, -0.35, 0.0, 0.0, 0.0, 1.0)

s = {"runs": [], "t": 0.0, "prev": None}


# -- the pretend VR app ------------------------------------------------------------------------------


class OpenPanel:
    """ctx.open_panel (contract C4): which left-hand panel is open; open(name) / close(); the
    owner of a panel steps back in it first when the left trigger is pulled (on_back / back)."""

    def __init__(self):
        self.name = None
        self.closes = 0
        self.backs = {}

    def open(self, name):
        self.name = name

    def close(self):
        self.name = None
        self.closes += 1

    def on_back(self, name, fn):
        self.backs[name] = fn

    def back(self, name):
        fn = self.backs.get(name)
        return bool(fn()) if fn is not None else False

    def __eq__(self, other):
        return self.name == (other.name if isinstance(other, OpenPanel) else other)

    def __ne__(self, other):
        return not self.__eq__(other)

    __hash__ = object.__hash__


class Room:
    def __init__(self):
        self.root = coin.SoSeparator()
        self.overlay = coin.SoSeparator()
        self.left = coin.SoSeparator()
        self.right = coin.SoSeparator()
        for node in (self.overlay, self.left, self.right):
            self.root.addChild(node)


class Ctx:
    def __init__(self):
        self.frame = None
        self.room = Room()
        self.open_panel = OpenPanel()
        self.settings = None
        self.calls = []

    def reset_world(self):
        self.calls.append(("reset_world",))

    def close_vr(self):
        self.calls.append(("close_vr",))

    def set_background(self, rgb):
        self.calls.append(("set_background", tuple(rgb)))

    def haptic(self, hand, seconds, amplitude):
        self.calls.append(("haptic", hand))


def vm():
    from fission180 import vr_menus

    return vr_menus


def vi():
    from fission180 import vr_input

    return vr_input


def ribbon():
    from fission180 import shell

    return shell.ribbon()


def ctx():
    return s["ctx"]


def layer():
    return s["layer"]


def state():
    return layer().state()


def tick(stick=(0.0, 0.0), click=False, trigger=0.0):
    """One VR frame: the controllers as given, the left hand's panel buttons as vr_view reads
    them (vr_app_core.next_panel: the left trigger backs out), then the menus layer's update."""
    from fission180 import vr_app_core

    s["t"] += 0.6  # (more than the menus' refresh interval: each frame re-reads the desktop)
    left = vi().hand_dict(grip=LEFT_GRIP, aim=LEFT_GRIP, stick=stick, stick_click=click, trigger=trigger)
    right = vi().hand_dict(grip=RIGHT_AIM, aim=RIGHT_AIM)
    frame = vi().read(vi().frame_dict(s["t"], head=HEAD, left=left, right=right), s["prev"])
    s["prev"] = frame
    ctx().frame = frame
    op = ctx().open_panel
    op.name = vr_app_core.next_panel(op.name, frame.hands[0], back=op.back)
    layer().menu.read_at = 0.0  # (what the menus show: read again this frame)
    layer().palette.checked_at = 0.0
    layer().update(ctx())


def stick_at(angle, magnitude):
    return (magnitude * math.cos(angle), magnitude * math.sin(angle))


def palette():
    return layer().palette


def tool_index(label):
    return state()["tools"].index(label)


def group_index(title):
    return state()["groups"].index(title)


def picture(name, label):
    """The panel's latest picture next to the screenshots (what the headset would show)."""
    panel = fake_panels.find(name)
    if panel is not None and panel.image is not None:
        panel.image.save(os.path.join(h.OUT_DIR, "vr_menus-panel-%s.png" % label))


def laser_click(spot):
    panel, x, y = spot
    if h.check("the laser has a panel to point at", panel is not None and panel.visible, spot):
        panel.click(x, y)


def solid_groups():
    from fission180 import ribbon_config as cfg

    return [t for t in cfg.TABS if t["id"] == "solid"][0]["groups"]


def tab_bigs(tab_id):
    from fission180 import ribbon_config as cfg

    tab = [t for t in cfg.TABS if t["id"] == tab_id][0]
    return [label for g in tab["groups"] for label in g["big"]]


# -- the steps -------------------------------------------------------------------------------------


def a_start():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 20
    doc.recompute()
    doc.clearUndos()
    Gui.ActiveDocument.ActiveView.viewIsometric()
    Gui.SendMsgToActiveView("ViewFit")
    QtWidgets.QApplication.processEvents()
    ribbon().select_tab("solid", user=True)
    # every command the VR menus run goes through the ribbon's own run: recorded on the way
    from fission180 import ribbon_ui

    original = ribbon_ui.run

    def recording(resolved, label):
        s["runs"].append((resolved, label))
        return original(resolved, label)

    ribbon_ui.run = recording
    s["original_run"] = original
    fake_panels.reset()
    vm().PANELS = fake_panels
    s["ctx"] = Ctx()
    s["layer"] = vm().layer(s["ctx"])
    tick()


a_start.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.Name == DOC
a_start.done_what = "the VrMenus design in front"


def a_open_palette():
    ctx().open_panel.open("y")
    tick()
    st = state()
    h.check("A the layer is called menus", layer().name == "menus")
    h.check("A the palette is shown", st.get("palette_shown") is True, st)
    h.check("A it shows the SOLID tab", st.get("tab") == "solid", st.get("tab"))
    expected = tab_bigs("solid")
    h.check("A the inner arc: SOLID's pinned tools in the ribbon's order", st.get("tools") == expected,
            (st.get("tools"), expected))
    titles = [g["title"] for g in solid_groups()]
    h.check("A the ring: SOLID's groups", st.get("groups") == titles, (st.get("groups"), titles))
    panel = fake_panels.find(vm().PALETTE)
    h.check("A a palette panel on the left controller", panel is not None and panel.parent is ctx().room.left)
    if panel is not None:
        h.check("A it is visible, placed and painted", panel.visible and panel.pose is not None and panel.paints > 0,
                (panel.visible, panel.pose, panel.paints))
        h.check("A painted without errors", not panel.paint_errors, panel.paint_errors)
        h.check("A its picture is not empty", panel.image is not None and not panel.image.isNull())
    fan = fake_panels.find(vm().PALETTE_FAN)
    h.check("A the fanned-out panel waits hidden", fan is not None and not fan.visible)
    h.check("A the ≡ menu is not shown", fake_panels.find(vm().MENU) is None or not fake_panels.find(vm().MENU).visible)
    h.check("A every SOLID tool with a command is offered (not greyed)", st["enabled"].get("Extrude") is True,
            st.get("enabled"))
    h.shot("a-palette")
    picture(vm().PALETTE, "a-palette")


def b_wheel():
    i = tool_index("Fillet")
    angle = palette().palette.layout.tools.slots[i].centre
    tick(stick=stick_at(angle, 0.6))
    h.check("B the stick towards Fillet highlights Fillet", state().get("highlight") == "Fillet",
            state().get("highlight"))
    tick(stick=(0.05, 0.1))
    h.check("B back in the middle: Fillet stays highlighted", state().get("highlight") == "Fillet",
            state().get("highlight"))
    tick(stick=stick_at(palette().palette.layout.tools.slots[0].centre, 0.6))
    h.check("B towards the top: Create Sketch", state().get("highlight") == "Create Sketch",
            state().get("highlight"))
    h.check("B a buzz in the left hand when the highlight moves", ("haptic", 0) in ctx().calls)


def c_full_tilt():
    g = group_index("MODIFY")
    angle = palette().palette.layout.groups.slots[g].centre
    tick(stick=stick_at(angle, 1.0))
    st = state()
    h.check("C all the way on MODIFY fans it out", st.get("fanned") == "MODIFY", st.get("fanned"))
    from fission180 import ribbon_config as cfg

    modify = [grp for grp in solid_groups() if grp["title"] == "MODIFY"][0]
    expected = [e["label"] for e in cfg.iter_items(modify["items"])]
    h.check("C all MODIFY's tools, in order", st.get("fan") == expected, (st.get("fan"), expected))
    seps = sum(1 for e in modify["items"][1:-1] if e is cfg.SEP)
    h.check("C its separators are gaps", st.get("fan_gaps") == seps, (st.get("fan_gaps"), seps))
    base, fan = fake_panels.find(vm().PALETTE), fake_panels.find(vm().PALETTE_FAN)
    h.check("C the fanned-out panel shows instead", fan.visible and not base.visible and fan.paints > 0)
    h.check("C painted without errors", not fan.paint_errors, fan.paint_errors)
    h.check("C the stick now walks MODIFY's tools", (st.get("highlight") or "") in expected, st.get("highlight"))
    h.shot("c-fanned")
    picture(vm().PALETTE_FAN, "c-fanned")
    tick()
    tick(trigger=1.0)  # the left trigger backs out (Luca's drafts): one step at a time
    st = state()
    h.check("C the left trigger first folds MODIFY back", st.get("fanned") is None, st.get("fanned"))
    h.check("C ...and the palette stays open", ctx().open_panel.name == "y" and st.get("palette_shown"),
            (ctx().open_panel.name, st.get("palette_shown")))
    h.check("C ...without its fanned-out tools", base.visible and not fan.visible, (base.visible, fan.visible))
    tick()
    tick(stick=stick_at(angle, 1.0))
    h.check("C fanned out again", state().get("fanned") == "MODIFY", state().get("fanned"))
    tick()
    ctx().open_panel.close()
    tick()
    h.check("C closed: nothing of the palette shows", not base.visible and not fan.visible)
    h.check("C closed: folded back", state().get("fanned") is None)


def d_extrude():
    s["runs_before"] = len(s["runs"])
    ctx().open_panel.open("y")
    tick()
    h.check("D opened again: folded", state().get("fanned") is None)
    laser_click(palette().spot(("tool", tool_index("Extrude"))))


def _extrude_open():
    from fission180 import taskui

    panel = taskui.current()
    return panel is not None and type(panel).__name__ == "ExtrudePanel"


d_extrude.done = _extrude_open
d_extrude.done_what = "Extrude's dialog open"


def d_extrude_check():
    from fission180 import registry, ribbon_config as cfg, ribbon_ui

    runs = s["runs"][s["runs_before"]:]
    create = [grp for grp in solid_groups() if grp["title"] == "CREATE"][0]
    entry = cfg.find(create, "Extrude")
    desktop = ribbon_ui.resolve(entry["command"], registry.available_commands())
    h.check("D the ribbon's own run, with what the ribbon's button resolves", runs == [(desktop, "Extrude")],
            (runs, desktop))
    h.check("D the palette asked VR to close it", ctx().open_panel.name is None and ctx().open_panel.closes >= 1)
    tick()
    h.check("D the palette is hidden", not fake_panels.find(vm().PALETTE).visible)
    h.shot("d-extrude")
    from fission180 import taskui

    taskui.current().reject()


d_extrude_check.done = lambda: not Gui.Control.activeDialog()
d_extrude_check.done_what = "Extrude's dialog closed"


def d_stick_click():
    s["runs_before"] = len(s["runs"])
    ctx().open_panel.open("y")
    tick()
    angle = palette().palette.layout.tools.slots[tool_index("Extrude")].centre
    tick(stick=stick_at(angle, 0.7))
    h.check("D2 the stick highlights Extrude", state().get("highlight") == "Extrude", state().get("highlight"))
    tick(stick=(0.0, 0.0))
    tick(stick=(0.0, 0.0), click=True)  # (let go to the middle, then pressed in)


d_stick_click.done = _extrude_open
d_stick_click.done_what = "Extrude's dialog open (from the stick)"


def d_stick_click_check():
    runs = s["runs"][s["runs_before"]:]
    h.check("D2 the stick pressed in ran Extrude", [label for _r, label in runs] == ["Extrude"], runs)
    h.check("D2 and closed the palette", ctx().open_panel.name is None)
    tick()
    from fission180 import taskui

    taskui.current().reject()


d_stick_click_check.done = lambda: not Gui.Control.activeDialog()
d_stick_click_check.done_what = "Extrude's dialog closed"


def e_greyed():
    s["runs_before"] = len(s["runs"])
    ctx().open_panel.open("y")
    tick()
    laser_click(palette().spot(("group", group_index("SELECT"))))
    tick()
    st = state()
    h.check("E SELECT fanned out by the laser", st.get("fanned") == "SELECT", st.get("fanned"))
    h.check("E Components is greyed", st.get("fan_enabled", {}).get("Components") is False, st.get("fan_enabled"))
    i = st["fan"].index("Components")
    laser_click(palette().spot(("item", group_index("SELECT"), i)))
    tick()


def e_nothing():
    h.check("E nothing ran", len(s["runs"]) == s["runs_before"], s["runs"][s["runs_before"]:])
    h.check("E no dialog", not Gui.Control.activeDialog())
    h.check("E the palette stays open", ctx().open_panel.name == "y" and state().get("palette_shown"))
    laser_click(palette().spot(("group", group_index("SELECT"))))
    tick()
    h.check("E SELECT picked again folds back", state().get("fanned") is None, state().get("fanned"))
    tick(trigger=1.0)
    h.check("E nothing fanned out: the left trigger closes the palette", ctx().open_panel.name is None,
            ctx().open_panel.name)
    tick()


def f_menu():
    ctx().open_panel.open("menu")
    tick()
    panel = fake_panels.find(vm().MENU)
    h.check("F the ≡ menu on the left controller", panel is not None and panel.parent is ctx().room.left)
    if panel is None:
        return
    h.check("F visible, placed, painted", panel.visible and panel.pose is not None and panel.paints > 0)
    h.check("F painted without errors", not panel.paint_errors, panel.paint_errors)
    h.check("F the palette is hidden", not fake_panels.find(vm().PALETTE).visible)
    actions = [a for a, _label, _checked in state().get("menu", [])]
    for tid in ("solid", "surface", "mesh", "sheet_metal", "plastic", "utilities"):
        h.check("F the toolbar tab %s" % tid, ("tab", tid) in actions)
    ticked = [a for a, _label, checked in state()["menu"] if checked]
    h.check("F SOLID and Design are the current ones", ("tab", "solid") in ticked and ("workspace", "design") in ticked,
            ticked)
    docs = [label for a, label, _c in state()["menu"] if a[0] == "doc"]
    h.check("F the VrMenus document's tab", any(d.startswith(DOC) for d in docs), docs)
    h.shot("f-menu")
    picture(vm().MENU, "f-menu")
    laser_click(layer().menu.spot(("tab", "surface")))


f_menu.done = lambda: ribbon().current_tab() == "surface"
f_menu.done_what = "the desktop ribbon on SURFACE"


def f_palette_follows():
    tick()
    ticked = [a for a, _label, checked in state()["menu"] if checked]
    h.check("F the menu ticks SURFACE", ("tab", "surface") in ticked, ticked)
    ctx().open_panel.open("y")  # (Y replaces ≡)
    tick()
    st = state()
    h.check("F the menu is hidden", not fake_panels.find(vm().MENU).visible)
    h.check("F the palette shows SURFACE", st.get("tab") == "surface", st.get("tab"))
    h.check("F with SURFACE's tools", st.get("tools") == tab_bigs("surface"), (st.get("tools"), tab_bigs("surface")))
    h.check("F painted without errors", not fake_panels.find(vm().PALETTE).paint_errors)
    ribbon().select_tab("mesh", user=True)  # (the desktop's tab changed while the palette shows)
    tick()
    h.check("F the open palette follows the desktop to MESH", state().get("tools") == tab_bigs("mesh"),
            state().get("tools"))
    ctx().open_panel.open("menu")
    tick()
    laser_click(layer().menu.spot(("tab", "solid")))


f_palette_follows.done = lambda: ribbon().current_tab() == "solid"
f_palette_follows.done_what = "the desktop ribbon back on SOLID"


def g_new():
    s["docs_before"] = set(App.listDocuments())
    tick()
    laser_click(layer().menu.spot(("quick", "New")))


g_new.done = lambda: len(set(App.listDocuments()) - s["docs_before"]) == 1 and App.ActiveDocument.Name != DOC
g_new.done_what = "a new design in front"


def g_switch():
    s["new_doc"] = App.ActiveDocument.Name
    tick()
    docs = [(a, label) for a, label, _c in state()["menu"] if a[0] == "doc"]
    h.check("G a tab for the new design", any(label.startswith(App.ActiveDocument.Label) for _a, label in docs), docs)
    mine = [a for a, label in docs if label.startswith(DOC)]
    if h.check("G the VrMenus tab", mine, docs):
        laser_click(layer().menu.spot(mine[0]))


g_switch.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.Name == DOC
g_switch.done_what = "VrMenus in front again"


def g_close_new():
    tick()
    label = App.getDocument(s["new_doc"]).Label
    docs = [(a, text) for a, text, _c in state()["menu"] if a[0] == "doc"]
    theirs = [a for a, text in docs if text.startswith(label)]
    if h.check("G the new design's tab", theirs, docs):
        laser_click(layer().menu.spot(("doc_close", theirs[0][1])))


g_close_new.done = lambda: s["new_doc"] not in App.listDocuments()
g_close_new.done_what = "the new design closed"


def h_undo():
    doc = App.getDocument(DOC)
    App.setActiveDocument(DOC)
    doc.openTransaction("VR undo test")
    doc.addObject("Part::Box", "UndoBox")
    doc.commitTransaction()
    doc.recompute()
    h.check("H a change to undo", doc.getObject("UndoBox") is not None)
    tick()
    laser_click(layer().menu.spot(("quick", "Undo")))


h_undo.done = lambda: App.getDocument(DOC).getObject("UndoBox") is None
h_undo.done_what = "the change undone"


def _switch_child():
    """Which of the box's display modes is drawn (FreeCAD's draw style switches it)."""
    return Gui.getDocument(DOC).getObject("Box").SwitchNode.whichChild.getValue()


def i_wireframe():
    s["child"] = _switch_child()
    tick()
    laser_click(layer().menu.spot(("style", "wireframe")))


i_wireframe.done = lambda: _switch_child() != s["child"]
i_wireframe.done_what = "the box drawn as wires (its display switched)"


def i_as_is():
    tick()
    ticked = [a for a, _label, checked in state()["menu"] if checked]
    h.check("I Wireframe ticked", ("style", "wireframe") in ticked, ticked)
    h.shot("i-wireframe")
    laser_click(layer().menu.spot(("style", "as_is")))


i_as_is.done = lambda: _switch_child() == s["child"]
i_as_is.done_what = "the box drawn as before"


def i_hologram():
    from fission180 import neon_view

    s["holo"] = neon_view.hologram()
    tick()
    laser_click(layer().menu.spot(("hologram",)))


def _hologram():
    from fission180 import neon_view

    return neon_view.hologram()


i_hologram.done = lambda: _hologram() != s["holo"]
i_hologram.done_what = "Hologram switched"


def i_hologram_back():
    tick()
    ticked = [a for a, _label, checked in state()["menu"] if checked]
    h.check("I the menu shows Hologram as it is", (("hologram",) in ticked) == _hologram(), ticked)
    laser_click(layer().menu.spot(("hologram",)))


i_hologram_back.done = lambda: _hologram() == s["holo"]
i_hologram_back.done_what = "Hologram back as it was"


def _file_labels():
    return [label for a, label, _c in state()["menu"] if a[0] == "file"]


def i_file():
    """Luca's sketch 3: quick access has File, the desktop's File menu (ribbon_config.FILE_MENU,
    what the quick-access Menu button's File holds)."""
    from fission180 import registry, ribbon_config as cfg, ribbon_ui

    tick()
    quick = [label for a, label, _c in state()["menu"] if a[0] in ("quick", "file_menu")]
    h.check("I2 quick access: Home, File, New, Open, Save, Undo, Redo",
            quick == ["Home", "File", "New", "Open", "Save", "Undo", "Redo"], quick)
    menu = layer().menu
    bare = [b.label for b in menu.model.buttons if b.kind == "quick"
            and (menu._icon_for(b) is None or menu._icon_for(b).isNull())]
    h.check("I2 each with its icon (File: the desktop's File menu's)", not bare, bare)
    laser_click(layer().menu.spot(("file_menu",)))
    tick()
    st = state()
    h.check("I2 File opens the File page of the ≡ menu", st.get("menu_page") == "file", st.get("menu_page"))
    want = [e for e in cfg.FILE_MENU if e is not cfg.SEP]
    h.check("I2 every entry of the desktop's File menu, in its order", _file_labels() == [e["label"] for e in want],
            _file_labels())
    available = registry.available_commands()
    desktop = {}
    for e in want:
        resolved = ribbon_ui.resolve(e["command"], available)
        desktop[e["label"]] = bool(resolved) and bool(ribbon_ui.is_active(resolved))
    h.check("I2 greyed as the desktop's File menu greys them", st.get("file_enabled") == desktop,
            (st.get("file_enabled"), desktop))
    panel = fake_panels.find(vm().MENU)
    h.check("I2 shown and painted without errors", panel is not None and panel.visible and not panel.paint_errors,
            panel and panel.paint_errors)
    h.shot("i2-file")
    picture(vm().MENU, "i2-file")
    laser_click(layer().menu.spot(("back",)))
    tick()
    h.check("I2 Back: the ≡ menu again", state().get("menu_page") == "main", state().get("menu_page"))
    laser_click(layer().menu.spot(("file_menu",)))
    tick()
    tick(trigger=1.0)
    h.check("I2 the left trigger backs out of File to the ≡ menu, which stays open",
            state().get("menu_page") == "main" and ctx().open_panel.name == "menu",
            (state().get("menu_page"), ctx().open_panel.name))
    tick()
    laser_click(layer().menu.spot(("file_menu",)))
    tick()
    s["runs_before"] = len(s["runs"])
    s["docs_before"] = set(App.listDocuments())
    laser_click(layer().menu.spot(("file", _file_labels().index("New Design"))))


i_file.done = lambda: len(set(App.listDocuments()) - s["docs_before"]) == 1
i_file.done_what = "a new design from File > New Design"


def i_file_check():
    from fission180 import registry, ribbon_config as cfg, ribbon_ui

    entry = [e for e in cfg.FILE_MENU if e is not cfg.SEP and e["label"] == "New Design"][0]
    desktop = ribbon_ui.resolve(entry["command"], registry.available_commands())
    runs = s["runs"][s["runs_before"]:]
    h.check("I2 New Design ran what the desktop's File > New Design runs", runs == [(desktop, "New Design")],
            (runs, desktop))
    tick()
    h.check("I2 after choosing, the ≡ menu again", state().get("menu_page") == "main", state().get("menu_page"))
    for name in set(App.listDocuments()) - s["docs_before"]:
        App.closeDocument(name)
    App.setActiveDocument(DOC)


i_file_check.done = lambda: set(App.listDocuments()) == s["docs_before"]
i_file_check.done_what = "the new design closed"


def j_vr_section():
    tick()
    laser_click(layer().menu.spot(("background", "green")))
    h.check("J green: VR asked for (0, 1, 0)", ("set_background", (0.0, 1.0, 0.0)) in ctx().calls, ctx().calls[-3:])
    tick()
    ticked = [a for a, _label, checked in state()["menu"] if checked]
    h.check("J green ticked", ("background", "green") in ticked, ticked)
    laser_click(layer().menu.spot(("reset",)))
    h.check("J Reset to true size resets the world", ("reset_world",) in ctx().calls, ctx().calls[-3:])
    tick()
    laser_click(layer().menu.spot(("close_vr",)))


j_vr_section.done = lambda: ("close_vr",) in ctx().calls
j_vr_section.done_what = "VR asked to close"


def k_close():
    ctx().open_panel.close()
    tick()
    layer().close()
    h.check("K every panel of the menus is gone", not fake_panels.alive(), [p.name for p in fake_panels.alive()])
    h.check("K no painting failed", not any(p.paint_errors for p in fake_panels.PANELS))
    from fission180 import ribbon_ui

    ribbon_ui.run = s["original_run"]
    vm().PANELS = None


h.run(
    "vr_menus",
    [
        a_start,
        a_open_palette,
        b_wheel,
        c_full_tilt,
        d_extrude,
        d_extrude_check,
        d_stick_click,
        d_stick_click_check,
        e_greyed,
        e_nothing,
        f_menu,
        f_palette_follows,
        g_new,
        g_switch,
        g_close_new,
        h_undo,
        i_wireframe,
        i_as_is,
        i_hologram,
        i_hologram_back,
        i_file,
        i_file_check,
        j_vr_section,
        k_close,
    ],
    paced_by="state",
)
