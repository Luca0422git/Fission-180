# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR menus on the left controller (fission180/vr_menus.py, the VR port's Task 5; Luca's
sketches 2 and 3 in docs/fission180/vr-ui-drafts/), without a headset: a pretend VR frame (a
Coin room, the controllers driven through vr_input's frame_dict / hand_dict), stand-in panels
(Fission180Tests/gui/fake_panels.py: the test is the laser) and the real desktop behind them.

A  Y opens the palette on the left controller: the SOLID tab's pinned tools on the inner arc
   in the ribbon's order, the ring of its groups (CREATE ... SELECT); it is painted. Its rings
   are the fixed ones (RING_INNER_M .. RING_OUTER_M) and it lies fixed in the controller's
   space (PALETTE_FRAME): wherever the head is, it never turns to face it. While the green
   screen keys (black, and colours the look paints the rings and the ≡ menu with), the palette's
   rings and the ≡ menu's ground are painted clear of the key colour; keying off, in the look's
   own colours exactly.
B  The left stick as a selection wheel: tilted towards Fillet it highlights Fillet and a marker
   shows where it points; back in the middle the highlight stays and the marker goes. A
   drifting stick (inside the dead zone) changes nothing; a wobble on a border keeps the tool.
C  Tilted all the way on MODIFY (held, and over every group): nothing fans out, the stick stays
   on the tools (Luca: only the laser opens a drop-down). The laser + trigger on MODIFY fans it
   out with all its tools (its separators as gaps); the stick then walks MODIFY's tools; the
   stick pressed in on the group does nothing. The left trigger first folds MODIFY back (the
   palette stays open); with nothing fanned out it closes the palette (E).
D  The laser + trigger on Extrude: the same command the ribbon's Extrude button runs (through
   the ribbon's own run, resolved as the ribbon resolves it): Extrude's dialog opens and the
   palette closes. The dialog is cancelled. Again with the stick: tilted to Extrude, back to
   the middle, pressed in. Again inside CREATE opened by the laser: the stick highlights CREATE's
   Extrude, pressed in it runs Extrude.
E  A greyed tool (SELECT > Components with its command taken away for the test: every tool of the
   SOLID tab works by now) does nothing: nothing runs, the palette stays open.
P  Pin to Toolbar (Luca, 2026-12-13: "The toolbar needs a way to unpin and pin stuff in VR. I
   propose the A button to be the right click"): CREATE fanned out by the laser, A on Sweep (no big
   icon) opens a small menu there, in front of the palette: Pin to Toolbar; the trigger on it pins
   Sweep as the desktop's own menu does (ribbon_pins), the desktop ribbon's CREATE shows it, and
   the palette at once shows it on its inner arc after CREATE's own tools (CREATE stays fanned
   out, Sweep lit there). A on it there: Unpin from Toolbar; chosen, it is gone from both. A on
   CREATE's own Extrude offers Unpin too; A again closes the menu; A on another tool opens that
   tool's; the left trigger closes it first (the palette and CREATE stay); a trigger click beside
   it (on CREATE's name) and the stick pressed in only close it; the laser pointed away from the
   palette and the menu closes it; closing the palette closes it. Nothing runs.
F  ≡ opens the menu: SURFACE in its toolbar tabs makes SURFACE the desktop ribbon's tab, and the
   palette then shows SURFACE's tools (and follows the desktop to MESH and UTILITIES while open),
   every tab's rings as big as SOLID's; SOLID again. The menu, too, is fixed to the controller.
G  New makes a new design; the VrMenus document's tab brings it back to the front; the new
   design's x closes it.
H  Undo takes back the last change.
I  Wireframe (on the page behind Display & grid) draws the box as wires (FreeCAD's draw style); As
   is puts it back. Hologram (View's switch) goes on and off again.
I2 Quick access has File (Home, File, New, Open, Save, Undo, Redo): it opens the File page, every
   entry of the desktop's File menu in its order, greyed as there; Back and the left trigger go
   back to the ≡ menu; New Design runs what the desktop's File > New Design runs.
I3 The navigation bar (the VR audit's item 8: it floats over the desktop's 3D view, so VR never
   shows it): the ≡ menu's Display & grid opens its View page, every entry of the desktop's bar
   (ribbon_config.NAV_BAR), greyed and ticked as the desktop's bar and its drop-downs show them.
   Snap to Grid there runs what the bar runs, the desktop bar's Snap to Grid changes the same
   way and the page's tick follows (then back). Set Increments opens the desktop's dialog (its
   boxes take VR's number pad). Display Settings > Visual Style > Wireframe (pages
   of their own) draws the box as wires, ticked on the page and in the desktop's bar; the left
   trigger goes one page up; the style as it was again; Back and the left trigger go back up to
   the ≡ menu, which stays open.
J  VR settings opens the VR page: R, G, B sliders dragged with the laser change the green-screen
   colour (vr_settings, then VR reads its settings again), the left stick nudges the slider the
   laser is on by 1, the presets, Keying off and on, a skybox, a smoothing; the look using a
   colour near the key shows the warning. The left trigger goes back to the ≡ menu. Passthrough
   (Luca, 2026-12-15: "there is no pass-through option"): no button while the headset cannot show
   the real room; where it can (ctx.passthrough_available), the ≡ menu has Passthrough and the VR
   page "Passthrough: see your room" above GREEN SCREEN; turning it
   on turns keying off, Keying on turns it off. Reset to true size resets the world; Close VR
   closes VR.
K  The layer closed: its panels are gone; no error anywhere.
"""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
from PySide import QtGui, QtWidgets

from Fission180Tests.gui import fake_panels
from Fission180Tests.gui import harness as h

DOC = "VrMenus"
HEAD = (0.0, 1.6, 0.0, 0.0, 0.0, 0.0, 1.0)
# the left controller held as you hold it to look at it: OpenXR's grip -z (up the handle) leaning
# forward 30 degrees from upright (a turn of 60 degrees about x)
LEFT_GRIP = (-0.15, 1.15, -0.35, math.sin(math.radians(30.0)), 0.0, 0.0, math.cos(math.radians(30.0)))
RIGHT_AIM = (0.15, 1.15, -0.35, 0.0, 0.0, 0.0, 1.0)

s = {"runs": [], "t": 0.0, "prev": None, "head": HEAD, "grip": LEFT_GRIP}


class Settings:
    """vr_settings as the round-2 plan's contracts say (W2 writes the real one): what the VR page
    sets is recorded."""

    SKYBOXES = ("off", "gradient", "vaporwave", "matrix", "city")

    def __init__(self):
        self.rgb, self.on, self.sky, self.smooth = (0, 0, 0), True, "off", "normal"
        self.calls = []

    def background_rgb(self):
        return self.rgb

    def set_background_rgb(self, rgb):
        self.rgb = tuple(rgb)
        self.calls.append(("rgb", self.rgb))

    def keying(self):
        return self.on

    def set_keying(self, on):
        self.on = bool(on)
        self.calls.append(("keying", self.on))

    def skybox(self):
        return self.sky

    def set_skybox(self, name):
        self.sky = name
        self.calls.append(("skybox", name))

    def smoothing(self):
        return self.smooth

    def set_smoothing(self, level):
        self.smooth = level
        self.calls.append(("smoothing", level))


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
    passthrough_available = False  # (vr_view.Context: the headset can show the real room)

    def __init__(self):
        self.frame = None
        self.room = Room()
        self.open_panel = OpenPanel()
        self.settings = Settings()
        self.calls = []

    def reset_world(self):
        self.calls.append(("reset_world",))

    def close_vr(self):
        self.calls.append(("close_vr",))

    def set_background(self, rgb):
        self.calls.append(("set_background", tuple(rgb)))

    def apply_settings(self):
        self.calls.append(("apply_settings", ctx().settings.rgb, ctx().settings.on))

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


def tick(stick=(0.0, 0.0), click=False, trigger=0.0, dt=0.6):
    """One VR frame: the controllers as given, the left hand's panel buttons as vr_view reads
    them (vr_app_core.next_panel: the left trigger backs out), then the menus layer's update."""
    s["hands"] = (stick, click, trigger)
    s["t"] += dt  # (0.6: more than the menus' refresh interval: each frame re-reads the desktop)
    layer().menu.read_at = 0.0  # (what the menus show: read again this frame)
    layer().palette.checked_at = 0.0
    frame(stick, click, trigger)
    settle()


def frame(stick=(0.0, 0.0), click=False, trigger=0.0):
    from fission180 import vr_app_core

    left = vi().hand_dict(grip=s["grip"], aim=s["grip"], stick=stick, stick_click=click, trigger=trigger)
    right = vi().hand_dict(grip=RIGHT_AIM, aim=RIGHT_AIM)
    frame = vi().read(vi().frame_dict(s["t"], head=s["head"], left=left, right=right), s["prev"])
    s["prev"] = frame
    ctx().frame = frame
    op = ctx().open_panel
    op.name = vr_app_core.next_panel(op.name, frame.hands[0], back=op.back)
    layer().update(ctx())


def next_frame():
    """A frame later, the hands as they are; the time between two paintings has passed."""
    s["t"] += 0.014
    layer().palette.painted_at = layer().menu.painted_at = None
    frame(*s["hands"])


def settle(each=None):
    """The next frames, until the palette's picture is complete (what changed on it is painted a few tools per
    frame) and every tool has been asked whether it is greyed; how many. each(): after every one of them."""
    frames, pal = 0, layer().palette
    while not pal.settled() and frames < 80:
        next_frame()
        frames += 1
        if each is not None:
            each()
    h.check("the palette's picture gets complete", pal.settled(), (frames, pal.dirty, len(pal.asking)))
    return frames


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


def laser_drag(panel, start, end, steps=4):
    """The laser pressed at start (px), moved to end with the trigger held, let go there."""
    panel.hover(*start)
    panel.on_press("left", *start)
    for k in range(1, steps + 1):
        t = k / float(steps)
        panel.on_hover(start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t)
    panel.on_release("left", *end)


def near(a, b, tol=1e-6):
    if isinstance(a, (tuple, list)):
        return a is not None and b is not None and len(a) == len(b) and all(near(x, y, tol) for x, y in zip(a, b))
    return abs(a - b) < tol


def core():
    from fission180 import vr_menus_core

    return vr_menus_core


def fixed_palette_pose():
    return core().palette_panel_pose(core().PALETTE_FRAME, core().RING_OUTER_M)


def check_rings(what):
    rings = state().get("rings")
    h.check("%s: the rings as big as SOLID's" % what,
            rings is not None and near(rings, (core().RING_INNER_M, core().RING_OUTER_M)), rings)
    panel = fake_panels.find(vm().PALETTE)
    size = core().panel_size(core().RING_OUTER_M)
    h.check("%s: the palette's picture the same size" % what,
            panel is not None and near((panel.width_m, panel.height_m), size), panel and (panel.width_m, panel.height_m))


def solid_groups():
    from fission180 import ribbon_config as cfg

    return [t for t in cfg.TABS if t["id"] == "solid"][0]["groups"]


def tab_bigs(tab_id):
    from fission180 import ribbon_config as cfg

    tab = [t for t in cfg.TABS if t["id"] == tab_id][0]
    return [label for g in tab["groups"] for label in on_ring(g["big"])]


def on_ring(bigs):
    """Create Form is pinned on the desktop only (vr_menus_core.NOT_PINNED: SOLID's ring is full)."""
    return [label for label in bigs if label != "Create Form"]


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
    # (CONFIGURE's tools are in ASSEMBLE's place: the ring keeps its size)
    titles = [g["title"] for g in solid_groups() if g["title"] != "CONFIGURE"]
    h.check("A CONFIGURE's tool is on the ring", "Create Configured Design" in st["tools"], st["tools"])
    kept = [palette()._context(group_index("ASSEMBLE"), label)[1]
            for label in ("New Component", "Create Configured Design", "Configuration Table")]
    h.check("A a pin there is kept under its own panel", kept == ["assemble", "configure", "configure"], kept)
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
    check_rings("A SOLID")
    h.check("A no marker before the stick moves", st.get("pointer") is None, st.get("pointer"))
    h.shot("a-palette")
    picture(vm().PALETTE, "a-palette")


def a_static():
    """Luca: "make the appearance of the toolbars and all the UI elements static to wherever the
    controller is rotated. I don't want it to follow my gaze"."""
    panel = fake_panels.find(vm().PALETTE)
    want = fixed_palette_pose()
    h.check("A2 the palette lies fixed in the controller's space", panel is not None and near(panel.pose, want),
            (panel and panel.pose, want))
    # the head moves round (and the controller turns) while it is open: it stays where it is
    for head in ((0.6, 1.7, 0.4, 0.0, 0.0, 0.0, 1.0), (-0.5, 1.2, -0.9, 0.0, 0.7071, 0.0, 0.7071)):
        s["head"] = head
        tick()
    s["grip"] = (-0.15, 1.15, -0.35, 0.0, 0.3827, 0.0, 0.9239)
    tick()
    h.check("A2 the head moving round never turns it", all(near(p, want) for p in panel.poses),
            [p for p in panel.poses if not near(p, want)])
    # opened again with the head elsewhere and the controller turned: the same place on the controller
    ctx().open_panel.close()
    tick()
    s["head"] = (0.3, 1.5, 0.2, 0.0, 0.0, 0.0, 1.0)
    ctx().open_panel.open("y")
    tick()
    h.check("A2 opened again elsewhere: the same place on the controller", near(panel.pose, want), panel.pose)
    h.check("A2 still shown", state().get("palette_shown") is True)
    s["head"], s["grip"] = HEAD, LEFT_GRIP
    tick()


def painted(name, spot):
    """(r, g, b) of the panel's latest picture at pixel `spot` (its alpha left out: the colour VR
    is told to draw there), or None."""
    panel = fake_panels.find(name)
    if panel is None or panel.image is None:
        return None
    image = panel.image.convertToFormat(QtGui.QImage.Format_ARGB32)
    c = image.pixelColor(int(spot[0]), int(spot[1]))
    return (c.red(), c.green(), c.blue())


def palette_spots():
    """A pixel of the palette's tools ring and one of its groups ring: 3 mm inside each ring's
    inner edge, in the middle of a slot (clear of the icons, the names and the stick's marker)."""
    pal = palette().palette
    height = core().panel_size(pal.layout.radius)[1]
    spots = {}
    for ring_name, ring in (("tools", pal.layout.tools), ("groups", pal.layout.groups)):
        slot = ring.slots[len(ring.slots) // 2]
        spots[ring_name] = core().to_px(*core().at(ring.r0 + 0.003, slot.centre), height)
    return spots


def _rgb(value):
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def _close(a, b, tol=2):
    return a is not None and b is not None and all(abs(x - y) <= tol for x, y in zip(a, b))


def a_key_colour():
    """The green screen (review, 2026-12-12; Luca: the palette went see-through in the headset):
    while keying is on, the palette and the ≡ menu paint the look's colours kept clear of the key
    colour (vr_look.palette_for_key), as VR's other own colours are; keying off, exactly the
    look's own. The keys: black (the default) and colours the look itself paints these with (the
    groups ring's, the menu's ground): with those the ring and the menu were keyed out."""
    from fission180 import theme, vr_look

    look = dict(theme.DARK)
    look.update(theme.palette())
    grounds = {"tools": "chrome", "groups": "header", "menu": "menu"}

    def paint_with(key):
        vr_look.set_key(key)
        ctx().open_panel.open("y")
        tick()
        out = {ring: painted(vm().PALETTE, spot) for ring, spot in palette_spots().items()}
        ctx().open_panel.open("menu")
        tick()
        panel = fake_panels.find(vm().MENU)
        out["menu"] = painted(vm().MENU, (5, panel.size_px[1] // 2)) if panel is not None else None
        return out

    try:
        plain = paint_with(None)
        for part, role in grounds.items():
            h.check("A3 keying off: the %s painted with the look's own %s" % (part, role),
                    _close(plain[part], _rgb(look[role])), (plain[part], look[role]))
        for what, key in (("black (the default key)", (0, 0, 0)), ("the groups ring's own colour", _rgb(look["header"])),
                          ("the menu's own ground", _rgb(look["menu"]))):
            keyed = paint_with(key)
            for part, role in grounds.items():
                h.check("A3 keyed on %s: the %s keeps clear of it" % (what, part),
                        keyed[part] is not None and vr_look.distance(keyed[part], key) >= vr_look.KEY_DISTANCE - 3,
                        (keyed[part], key))
            fn = getattr(vr_look, "palette_for_key", None)
            want = fn(look, key) if fn is not None else {}
            for part, role in grounds.items():
                h.check("A3 keyed on %s: the %s painted with the look's %s moved off the key" % (what, part, role),
                        role in want and _close(keyed[part], _rgb(want[role])), (keyed[part], want.get(role)))
    finally:
        vr_look.set_key(None)
        ctx().open_panel.open("y")
        tick()
    picture(vm().PALETTE, "a-keying-off")


def b_wheel():
    slots = palette().palette.layout.tools.slots
    tick(stick=(0.25, 0.3))  # a drifting stick (inside the dead zone)
    h.check("B a drifting stick changes nothing", state().get("highlight") is None and state().get("pointer") is None,
            (state().get("highlight"), state().get("pointer")))
    i = tool_index("Fillet")
    angle = slots[i].centre
    tick(stick=stick_at(angle, 0.6))
    st = state()
    h.check("B the stick towards Fillet highlights Fillet", st.get("highlight") == "Fillet", st.get("highlight"))
    h.check("B a marker shows where the stick points", st.get("pointer") is not None
            and abs(st["pointer"] - angle) <= core().POINTER_STEP, (st.get("pointer"), angle))
    panel = fake_panels.find(vm().PALETTE)
    h.check("B painted with the marker", not panel.paint_errors and panel.image is not None, panel.paint_errors)
    picture(vm().PALETTE, "b-stick")
    # a wobble just past Fillet's edge keeps Fillet
    width = slots[i].hi - slots[i].lo
    tick(stick=stick_at(slots[i].lo - 0.15 * width, 0.7))
    h.check("B a wobble on the border keeps Fillet", state().get("highlight") == "Fillet", state().get("highlight"))
    tick(stick=(0.05, 0.1))
    st = state()
    h.check("B back in the middle: Fillet stays highlighted", st.get("highlight") == "Fillet", st.get("highlight"))
    h.check("B back in the middle: the marker goes", st.get("pointer") is None, st.get("pointer"))
    tick(stick=stick_at(slots[0].centre, 0.6))
    h.check("B towards the top: Create Sketch", state().get("highlight") == "Create Sketch",
            state().get("highlight"))
    h.check("B a buzz in the left hand when the highlight moves", ("haptic", 0) in ctx().calls)
    tick()


def c_full_tilt():
    g = group_index("MODIFY")
    angle = palette().palette.layout.groups.slots[g].centre
    for _k in range(3):  # held all the way, frame after frame
        tick(stick=stick_at(angle, 1.0))
    st = state()
    h.check("C all the way on MODIFY: nothing fans out", st.get("fanned") is None, st.get("fanned"))
    h.check("C ...the stick stays on the tools", st.get("highlight") in st.get("tools", []), st.get("highlight"))
    for group in palette().palette.layout.groups.slots:
        tick(stick=stick_at(group.centre, 1.0))
    h.check("C swept all the way over every group: nothing fans out", state().get("fanned") is None,
            state().get("fanned"))
    tick()
    base, fan = fake_panels.find(vm().PALETTE), fake_panels.find(vm().PALETTE_FAN)
    h.check("C the fanned-out panel stays hidden", base.visible and not fan.visible, (base.visible, fan.visible))
    # only the laser opens a drop-down
    laser_click(palette().spot(("group", g)))
    tick()
    st = state()
    h.check("C the laser + trigger on MODIFY fans it out", st.get("fanned") == "MODIFY", st.get("fanned"))
    from fission180 import ribbon_config as cfg

    modify = [grp for grp in solid_groups() if grp["title"] == "MODIFY"][0]
    expected = [e["label"] for e in cfg.iter_items(modify["items"])]
    h.check("C all MODIFY's tools, in order", st.get("fan") == expected, (st.get("fan"), expected))
    seps = sum(1 for e in modify["items"][1:-1] if e is cfg.SEP)
    h.check("C its separators are gaps", st.get("fan_gaps") == seps, (st.get("fan_gaps"), seps))
    h.check("C the fanned-out panel shows instead", fan.visible and not base.visible and fan.paints > 0)
    h.check("C painted without errors", not fan.paint_errors, fan.paint_errors)
    h.check("C the fanned-out panel fixed in the controller's space too", all(
        near(p, core().palette_panel_pose(core().PALETTE_FRAME, palette().palette.max_radius())) for p in fan.poses))
    runs = len(s["runs"])
    tick(click=True)  # the stick pressed in with the group (not a tool) highlighted
    tick()
    h.check("C the stick pressed in on the group does nothing", state().get("fanned") == "MODIFY"
            and len(s["runs"]) == runs and ctx().open_panel.name == "y", (state().get("fanned"), s["runs"][runs:]))
    # the stick walks MODIFY's tools
    items = [sl for sl in palette().palette.fan().slots if sl.kind == "item"]
    shell = [sl for sl in items if sl.label == "Shell"][0]
    tick(stick=stick_at(shell.centre, 0.8))
    st = state()
    h.check("C the stick walks MODIFY's tools: Shell", st.get("highlight") == "Shell", st.get("highlight"))
    h.check("C the marker on the fanned-out ring", st.get("pointer") is not None
            and abs(st["pointer"] - shell.centre) <= core().POINTER_STEP, (st.get("pointer"), shell.centre))
    h.check("C still MODIFY (full tilt changes no group)", st.get("fanned") == "MODIFY", st.get("fanned"))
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
    laser_click(palette().spot(("group", g)))
    tick()
    h.check("C fanned out again (the laser)", state().get("fanned") == "MODIFY", state().get("fanned"))
    tick()
    ctx().open_panel.close()
    tick()
    h.check("C closed: nothing of the palette shows", not base.visible and not fan.visible)
    h.check("C closed: folded back", state().get("fanned") is None)


def c_bit_by_bit():
    """Luca, 2026-12-29: on the Quest "opening a set of tools that has lots of options starts to lag the app. [...]
    Everything gets choppy when those drop downs are open": the whole picture was painted again for each tool the
    laser came over, and all at once when it opened, while the headset's frame waited. Now a frame paints only
    what changed, a few tools at most, and the picture is the same as painted in one go."""
    module, pal = vm(), palette()
    drawn, asked = [], []
    sector, refresh = module._sector, module._Command.refresh

    def counted(*args, **kwargs):
        drawn[-1:] = [drawn[-1] + 1] if drawn else [1]
        return sector(*args, **kwargs)

    def one_asked(command, busy=None):
        asked[-1:] = [asked[-1] + 1] if asked else [1]
        return refresh(command, busy)

    def count():
        drawn.append(0)
        asked.append(0)

    def alike(what):
        panel = pal.fan if pal.palette.fanned is not None else pal.base
        was = panel.image.copy()
        pal.new_colours()  # (its whole picture again)
        settle()
        same = was == panel.image
        if not same:
            was.save(os.path.join(h.OUT_DIR, "vr_menus-bit-by-bit.png"))
            panel.image.save(os.path.join(h.OUT_DIR, "vr_menus-in-one-go.png"))
        h.check("C2 %s: the picture is the one painted in one go" % what, same)

    module._sector, module._Command.refresh = counted, one_asked
    try:
        ctx().open_panel.open("y")
        tick()
        alike("opened")
        every = len(pal.tools) + len(pal.titles)
        for title in ("CREATE", "MODIFY"):
            g = group_index(title)
            items = [slot for slot in pal.palette.fans[g].slots if slot.kind == "item"]
            del drawn[:]
            count()
            laser_click(pal.spot(("group", g)))
            next_frame()
            count()
            frames = 1 + settle(count)
            h.check("C2 %s opens over several frames" % title, frames >= len(items) // module.NEW_A_FRAME, frames)
            h.check("C2 ...none of which paints the half of it", max(drawn) < (every + len(items)) / 2.0, drawn)
            alike("%s open" % title)
            del drawn[:], asked[:]
            for k in range(0, 3 * len(items), 7):  # the laser over its tools
                count()
                panel, x, y = pal.spot(("item", g, items[k % len(items)].index))
                panel.on_hover(x, y)
                next_frame()
                count()
                settle(count)
            h.check("C2 the laser on another tool of %s: that one is painted, its neighbours at most" % title,
                    0 < max(drawn) <= 8, drawn)
            alike("the laser on %s" % title)
            pal.checked_at = 0.0
            del asked[:]
            count()
            next_frame()
            count()
            settle(count)
            h.check("C2 the tools are asked whether they are greyed a few per frame",
                    max(asked) <= module.ASK_A_FRAME and sum(asked) == len(pal.tools) + len(items), asked)
            tick(stick=stick_at(items[1].centre, 0.8))
            alike("the stick on %s" % title)
            command = pal.items[g][items[1].index]
            command.enabled = not command.enabled
            pal.dirty = True
            settle()
            alike("a tool of %s greyed" % title)
            command.enabled = not command.enabled
            pal.dirty = True
            tick()
        laser_click(pal.spot(("group", group_index("MODIFY"))))
        tick()
        h.check("C2 folded back", pal.palette.fanned is None and pal.base.visible)
        alike("folded back")
    finally:
        module._sector, module._Command.refresh = sector, refresh
    h.check("C2 painted without errors", not pal.base.paint_errors and not pal.fan.paint_errors,
            (pal.base.paint_errors, pal.fan.paint_errors))
    ctx().open_panel.close()
    tick()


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


def d_stick_in_group():
    """Luca: "Only with the pointer can you open the drop down, and then you can select the
    options from the drop down using the joystick"."""
    s["runs_before"] = len(s["runs"])
    ctx().open_panel.open("y")
    tick()
    laser_click(palette().spot(("group", group_index("CREATE"))))
    tick()
    h.check("D3 the laser opened CREATE", state().get("fanned") == "CREATE", state().get("fanned"))
    items = [sl for sl in palette().palette.fan().slots if sl.kind == "item"]
    extrude = [sl for sl in items if sl.label == "Extrude"][0]
    tick(stick=stick_at(extrude.centre, 0.7))
    st = state()
    h.check("D3 the stick highlights CREATE's Extrude", st.get("highlight") == "Extrude"
            and (palette().palette.highlight or ("",))[0] == "item", (st.get("highlight"), palette().palette.highlight))
    tick(stick=(0.0, 0.0))
    tick(stick=(0.0, 0.0), click=True)


d_stick_in_group.done = _extrude_open
d_stick_in_group.done_what = "Extrude's dialog open (from the stick, inside CREATE)"


def d_stick_in_group_check():
    runs = s["runs"][s["runs_before"]:]
    h.check("D3 the stick pressed in ran Extrude", [label for _r, label in runs] == ["Extrude"], runs)
    h.check("D3 and closed the palette", ctx().open_panel.name is None)
    tick()
    from fission180 import taskui

    taskui.current().reject()


d_stick_in_group_check.done = lambda: not Gui.Control.activeDialog()
d_stick_in_group_check.done_what = "Extrude's dialog closed"


def components_tool():
    return next(c for c in palette().items[group_index("SELECT")] if c.label == "Components")


def e_greyed():
    s["runs_before"] = len(s["runs"])
    ctx().open_panel.open("y")
    tick()
    laser_click(palette().spot(("group", group_index("SELECT"))))
    tick()
    st = state()
    h.check("E SELECT fanned out by the laser", st.get("fanned") == "SELECT", st.get("fanned"))
    tool = components_tool()
    s["resolved"], tool.resolved = tool.resolved, None
    tool.refresh(False)
    st = state()
    h.check("E Components is greyed", st.get("fan_enabled", {}).get("Components") is False, st.get("fan_enabled"))
    i = st["fan"].index("Components")
    from fission180 import commands

    commands.tell("before the greyed click")
    laser_click(palette().spot(("item", group_index("SELECT"), i)))
    tick()


def e_nothing():
    from fission180 import commands

    said = commands._TOLD["msg"] or ""
    h.check("E the greyed tool says why", said.startswith("Components is not part of"), said)
    h.check("E nothing ran", len(s["runs"]) == s["runs_before"], s["runs"][s["runs_before"]:])
    h.check("E no dialog", not Gui.Control.activeDialog())
    h.check("E the palette stays open", ctx().open_panel.name == "y" and state().get("palette_shown"))
    components_tool().resolved = s["resolved"]
    # Create Form: the hands cannot pull on a form yet, greyed with that reason (it was offered,
    # and refused only after the click)
    form = [c for items in palette().items for c in items if c is not None and c.label == "Create Form"]
    from fission180 import vr_view

    was, vr_view.running = vr_view.running, lambda: True  # (this test drives the menus without VR)
    for command in form:
        command.refresh(False)
    h.check("E Create Form is in the palette, greyed", form and not any(c.enabled for c in form), len(form))
    vm()._refuse(ctx(), form[0])
    vr_view.running = was
    h.check("E it says why", "made with the mouse" in (commands._TOLD["msg"] or ""), commands._TOLD["msg"])
    vm()._refuse(ctx(), next(c for items in palette().items for c in items
                             if c is not None and c.label == "Joint" and c.resolved))
    h.check("E Joint says what it needs", "two bodies" in (commands._TOLD["msg"] or ""), commands._TOLD["msg"])
    laser_click(palette().spot(("group", group_index("SELECT"))))
    tick()
    h.check("E SELECT picked again folds back", state().get("fanned") is None, state().get("fanned"))
    tick(trigger=1.0)
    h.check("E nothing fanned out: the left trigger closes the palette", ctx().open_panel.name is None,
            ctx().open_panel.name)
    tick()


PIN_TOOL = "Sweep"  # a tool of CREATE's drop-down with no big icon of its own


def pins():
    from fission180 import ribbon_pins

    return ribbon_pins.load()


def ribbon_bigs(tab_id, group_id):
    """The labels of the big icons the desktop ribbon's group shows now (its GroupWidget)."""
    for widget in getattr(ribbon(), "group_widgets", []):
        if widget.tab_id == tab_id and widget.group["id"] == group_id:
            return [b.objectName()[len("Fission180Big_"):].replace("_", " ") for b in widget.buttons]
    return None


def a_click(spot):
    """A (the right mouse button in VR) pressed and let go with the laser on spot."""
    panel, x, y = spot
    if h.check("the laser has a panel to point at", panel is not None and panel.visible, spot):
        panel.click(x, y, button="right")


def solid_with(group_id, label):
    """SOLID's inner arc with label pinned after the group's own tools."""
    out = []
    for g in solid_groups():
        out += on_ring(g["big"]) + ([label] if g["id"] == group_id else [])
    return out


def p_pin():
    """Luca, 2026-12-13: "The toolbar needs a way to unpin and pin stuff in VR. I propose the A
    button to be the right click"."""
    h.check("P nothing pinned to start with", pins() == {}, pins())
    s["runs_before"] = len(s["runs"])
    ctx().open_panel.open("y")
    tick()
    g = group_index("CREATE")
    laser_click(palette().spot(("group", g)))
    tick()
    h.check("P the laser opened CREATE", state().get("fanned") == "CREATE", state().get("fanned"))
    i = state()["fan"].index(PIN_TOOL)
    spot = palette().spot(("item", g, i))
    pin = fake_panels.find(vm().PIN_MENU)
    h.check("P the pin menu waits hidden", pin is not None and not pin.visible)
    a_click(spot)
    tick()
    st = state()
    h.check("P A on %s in CREATE's drop-down: the pin menu, Pin to Toolbar" % PIN_TOOL,
            st.get("pin_menu") == "Pin to Toolbar" and st.get("pin_for") == PIN_TOOL, (st.get("pin_menu"), st.get("pin_for")))
    if pin is not None:
        fan_h = core().panel_size(palette().palette.max_radius())[1]
        want = core().pin_menu_pose(core().PALETTE_FRAME, core().to_plane(spot[1], spot[2], fan_h))
        h.check("P ... on the left controller, at that spot, in front of the palette",
                pin.visible and pin.parent is ctx().room.left and near(pin.pose, want), (pin.visible, pin.pose, want))
        h.check("P ... painted without errors", pin.paints > 0 and not pin.paint_errors, pin.paint_errors)
    h.check("P ... nothing ran, CREATE still fanned out, the palette open",
            len(s["runs"]) == s["runs_before"] and st.get("fanned") == "CREATE" and ctx().open_panel.name == "y",
            (s["runs"][s["runs_before"]:], st.get("fanned"), ctx().open_panel.name))
    h.check("P ... %s lit" % PIN_TOOL, st.get("highlight") == PIN_TOOL, st.get("highlight"))
    picture(vm().PIN_MENU, "p-pin-menu")
    picture(vm().PALETTE_FAN, "p-pin-palette")
    laser_click(palette().pin_spot())  # the trigger on Pin to Toolbar


p_pin.done = lambda: PIN_TOOL in pins().get("solid/create", [])
p_pin.done_what = "Sweep pinned to SOLID's CREATE"


def p_pinned():
    st = state()
    h.check("P Pin to Toolbar pinned it, as the desktop's own does", pins() == {"solid/create": [PIN_TOOL]}, pins())
    expected = solid_with("create", PIN_TOOL)
    h.check("P the inner arc shows it at once, after CREATE's own tools", st.get("tools") == expected,
            (st.get("tools"), expected))
    bigs = ribbon_bigs("solid", "create")
    h.check("P the desktop ribbon's CREATE shows it too", bigs is not None and PIN_TOOL in bigs, bigs)
    h.check("P CREATE still fanned out, %s lit on the inner arc" % PIN_TOOL,
            st.get("fanned") == "CREATE" and st.get("highlight") == PIN_TOOL
            and (palette().palette.highlight or ("",))[0] == "tool", (st.get("fanned"), palette().palette.highlight))
    pin = fake_panels.find(vm().PIN_MENU)
    h.check("P the pin menu closed", st.get("pin_menu") is None and (pin is None or not pin.visible), st.get("pin_menu"))
    h.check("P nothing ran", len(s["runs"]) == s["runs_before"], s["runs"][s["runs_before"]:])
    picture(vm().PALETTE_FAN, "p-pinned")
    # unpinned the same way: A on it on the inner arc
    tick()
    a_click(palette().spot(("tool", tool_index(PIN_TOOL))))
    tick()
    st = state()
    h.check("P A on it on the inner arc: Unpin from Toolbar",
            st.get("pin_menu") == "Unpin from Toolbar" and st.get("pin_for") == PIN_TOOL, (st.get("pin_menu"), st.get("pin_for")))
    laser_click(palette().pin_spot())


p_pinned.done = lambda: pins() == {}
p_pinned.done_what = "Sweep unpinned"


def p_unpinned():
    st = state()
    h.check("P Unpin from Toolbar took it off the inner arc", st.get("tools") == tab_bigs("solid"),
            (st.get("tools"), tab_bigs("solid")))
    bigs = ribbon_bigs("solid", "create")
    h.check("P ... and off the desktop ribbon", bigs is not None and PIN_TOOL not in bigs, bigs)
    h.check("P CREATE still fanned out, %s lit in it" % PIN_TOOL, st.get("fanned") == "CREATE"
            and st.get("highlight") == PIN_TOOL and (palette().palette.highlight or ("",))[0] == "item",
            (st.get("fanned"), palette().palette.highlight))
    pin = fake_panels.find(vm().PIN_MENU)
    # a group's own icon offers Unpin too (any command can come off, Luca 2026-11-06); A again closes
    extrude = palette().spot(("tool", tool_index("Extrude")))
    a_click(extrude)
    tick()
    h.check("P A on Extrude (CREATE's own icon): Unpin from Toolbar", state().get("pin_menu") == "Unpin from Toolbar"
            and state().get("pin_for") == "Extrude", (state().get("pin_menu"), state().get("pin_for")))
    a_click(extrude)
    tick()
    h.check("P A again on it closes the menu", state().get("pin_menu") is None and not pin.visible, state().get("pin_menu"))
    # A on another tool with the menu open (one the menu does not cover): that tool's menu
    a_click(extrude)
    tick()
    shell = palette().spot(("tool", tool_index("Shell")))
    a_click(shell)
    tick()
    h.check("P A on Shell with Extrude's menu open: Shell's", state().get("pin_for") == "Shell"
            and state().get("pin_menu") == "Unpin from Toolbar", (state().get("pin_for"), state().get("pin_menu")))
    # the left trigger closes it first; the palette stays, CREATE stays fanned out
    tick(trigger=1.0)
    st = state()
    h.check("P the left trigger closes the menu first", st.get("pin_menu") is None and not pin.visible, st.get("pin_menu"))
    h.check("P ... the palette stays, CREATE still fanned out", ctx().open_panel.name == "y"
            and st.get("fanned") == "CREATE", (ctx().open_panel.name, st.get("fanned")))
    tick()
    # a trigger click beside the menu (on CREATE's name, which would fold CREATE) only closes it
    a_click(shell)
    tick()
    laser_click(palette().spot(("group", group_index("CREATE"))))
    tick()
    st = state()
    h.check("P the trigger beside the menu only closes it", st.get("pin_menu") is None and st.get("fanned") == "CREATE",
            (st.get("pin_menu"), st.get("fanned")))
    # the stick pressed in with the menu open only closes it (nothing runs)
    a_click(shell)
    tick()
    tick(click=True)
    tick()
    h.check("P the stick pressed in only closes it", state().get("pin_menu") is None and ctx().open_panel.name == "y",
            (state().get("pin_menu"), ctx().open_panel.name))
    # the laser pointed away from the palette and the menu: it closes
    a_click(shell)
    tick()
    h.check("P open again", state().get("pin_menu") == "Unpin from Toolbar", state().get("pin_menu"))
    pin.hover(*palette().pin_spot()[1:])
    tick()
    h.check("P the laser on the menu keeps it", state().get("pin_menu") is not None, state().get("pin_menu"))
    for panel in (fake_panels.find(vm().PALETTE), fake_panels.find(vm().PALETTE_FAN), pin):
        panel.leave()
    tick()
    h.check("P pointed away: the menu closes", state().get("pin_menu") is None and not pin.visible,
            state().get("pin_menu"))
    h.check("P nothing was pinned or unpinned on the way, nothing ran",
            pins() == {} and len(s["runs"]) == s["runs_before"], (pins(), s["runs"][s["runs_before"]:]))
    ctx().open_panel.close()
    tick()
    h.check("P the palette closed: the menu with it", not pin.visible and state().get("pin_menu") is None)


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
    want = core().menu_pose(core().PALETTE_FRAME, panel.width_m, panel.height_m)
    h.check("F the menu fixed in the controller's space (no facing the head)",
            all(near(p, want) for p in panel.poses), (panel.poses[-3:], want))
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
    menu = layer().menu
    for action in (("tab", "mesh"), ("tab", "solid"), ("workspace", "design"), ("tab", "sheet_metal"), None):
        # the laser over its buttons: these alone are painted again (palette: c_bit_by_bit)
        if action is None:
            panel.on_leave()
        else:
            panel.on_hover(*menu.spot(action)[1:])
        next_frame()
        share = panel.painted_area / float(panel.size_px[0] * panel.size_px[1]) if panel.painted_area else 1.0
        h.check("F the laser on %s: only the buttons it left and came to are painted" % (action,), share < 0.2, share)
    was = panel.image.copy()
    menu.dirty = True
    next_frame()
    h.check("F ...and the picture is the one painted in one go", panel.painted_area is None and was == panel.image)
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
    check_rings("F SURFACE")
    ribbon().select_tab("mesh", user=True)  # (the desktop's tab changed while the palette shows)
    tick()
    h.check("F the open palette follows the desktop to MESH", state().get("tools") == tab_bigs("mesh"),
            state().get("tools"))
    check_rings("F MESH")
    ribbon().select_tab("utilities", user=True)
    tick()
    h.check("F ... and to UTILITIES", state().get("tools") == tab_bigs("utilities"), state().get("tools"))
    check_rings("F UTILITIES")
    h.check("F UTILITIES fixed in the controller's space", near(fake_panels.find(vm().PALETTE).pose,
                                                                fixed_palette_pose()))
    tick(stick=stick_at(palette().palette.layout.tools.slots[1].centre, 0.8))
    picture(vm().PALETTE, "f-utilities")
    tick()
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
    laser_click(layer().menu.spot(("view_page",)))
    tick()
    h.check("I Display & grid opens the page with VR's draw styles", layer().menu.model.find(("style", "as_is")),
            state().get("menu_page"))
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
    ticked = [a for a, _label, checked in state()["menu"] if checked]
    h.check("I As is ticked again", ("style", "as_is") in ticked and ("style", "wireframe") not in ticked, ticked)
    laser_click(layer().menu.spot(("back",)))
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


def _view():
    return state().get("view") or {}


def _nav_path(*names):
    """The place in ribbon_config.NAV_BAR (indices, separators counted) of a sub-menu or an entry."""
    from fission180 import ribbon_config as cfg

    entries, path = cfg.NAV_BAR, ()
    for name in names:
        i = [k for k, e in enumerate(entries) if e is not None and e["label"] == name][0]
        path += (i,)
        entries = entries[i].get("submenu") or []
    return path


def _nav_entry(*names):
    from fission180 import ribbon_config as cfg

    entries, entry = cfg.NAV_BAR, None
    for i in _nav_path(*names):
        entry = entries[i]
        entries = entry.get("submenu") or []
    return entry


def _nav_labels(entries=None, names=()):
    """Every entry of the bar (not separators or sub-menus) as its labels' path."""
    from fission180 import ribbon_config as cfg

    out = []
    for entry in cfg.NAV_BAR if entries is None else entries:
        if entry is None:
            continue
        if "submenu" in entry:
            out += _nav_labels(entry["submenu"], names + (entry["label"],))
        else:
            out.append(names + (entry["label"],))
    return out


def _desktop_nav():
    """What the desktop's navigation bar shows now: {labels' path: (enabled, checked)} for every
    entry: its buttons, and its drop-downs as they are when they open (each menu's aboutToShow
    reads them again); checked None for an entry without a tick."""
    from fission180 import navbar_ui, ribbon_config as cfg

    bar = navbar_ui.bar()
    out = {}
    if bar is None:
        return out
    row = bar.layout()
    buttons = [row.itemAt(i).widget() for i in range(row.count())]
    from fission180 import layout_items  # (no item objects kept: layout_items.py)

    layout_items.release(row)
    buttons = [b for b in buttons if b is not None and b.objectName() != navbar_ui.HOLOGRAM]

    def walk(menu, names):
        menu.aboutToShow.emit()
        subs = getattr(menu, "_sf_submenus", [])
        for action in menu.actions():
            if action.isSeparator():
                continue
            sub = [m for m in subs if m.menuAction() is action or m.menuAction() == action]
            if sub:
                walk(sub[0], names + (sub[0].title(),))
                continue
            label = action.text().split("\t")[0]
            out[names + (label,)] = (action.isEnabled(), action.isChecked() if action.isCheckable() else None)

    for button, entry in zip(buttons, cfg.NAV_BAR):
        if "submenu" in entry:
            walk(button.menu(), (entry["label"],))
        else:
            out[(entry["label"],)] = (button.isEnabled(), None)
    return out


def _view_tick(*names):
    return (_view().get("entries") or {}).get(tuple(names), (None, None))[1]


def _snap():
    from fission180 import grid_ui

    return grid_ui.snap_on()


def _style():
    from fission180 import display_ui

    return display_ui.get("VisualStyle")


def _ran(label, *names):
    """Whether the runs since runs_before are exactly what the desktop's bar runs for the entry."""
    from fission180 import registry, ribbon_ui

    resolved = ribbon_ui.resolve(_nav_entry(*names)["command"], registry.available_commands())
    runs = s["runs"][s["runs_before"]:]
    return runs == [(resolved, label)], (runs, resolved)


def i_view():
    """The VR audit's item 8: the desktop's navigation bar floats over its 3D view, so VR never
    shows it; the ≡ menu's View page has it, from the same list (ribbon_config.NAV_BAR)."""
    tick()
    h.check("I3 the ≡ menu has the navigation bar's row", layer().menu.model.find(("view_page",)) is not None)
    laser_click(layer().menu.spot(("view_page",)))
    tick()
    h.check("I3 it opens the View page", state().get("menu_page") == "view", state().get("menu_page"))
    entries = _view().get("entries") or {}
    want = _nav_labels()
    h.check("I3 every entry of the desktop's navigation bar", sorted(entries) == sorted(want),
            sorted(set(entries) ^ set(want)))
    desktop = _desktop_nav()
    differ = dict((k, (entries.get(k), desktop.get(k))) for k in set(entries) | set(desktop)
                  if entries.get(k) != desktop.get(k))
    h.check("I3 greyed and ticked as the desktop's bar and its drop-downs", desktop and not differ, differ)
    panel = fake_panels.find(vm().MENU)
    h.check("I3 shown and painted without errors", panel is not None and panel.visible and not panel.paint_errors,
            panel and panel.paint_errors)
    h.shot("i3-view")
    picture(vm().MENU, "i3-view")
    s["snap"] = _snap()
    h.check("I3 Snap to Grid shows its state", _view_tick("Grid and Snaps", "Snap to Grid") == s["snap"],
            (_view_tick("Grid and Snaps", "Snap to Grid"), s["snap"]))
    s["runs_before"] = len(s["runs"])
    laser_click(layer().menu.spot(("nav", _nav_path("Grid and Snaps", "Snap to Grid"))))


i_view.done = lambda: _snap() != s["snap"]
i_view.done_what = "Snap to Grid switched from the View page"


def i_view_snap():
    tick()
    ok, detail = _ran("Snap to Grid", "Grid and Snaps", "Snap to Grid")
    h.check("I3 Snap to Grid ran what the desktop's bar runs", ok, detail)
    h.check("I3 the View page stays open", state().get("menu_page") == "view", state().get("menu_page"))
    h.check("I3 its tick follows", _view_tick("Grid and Snaps", "Snap to Grid") is (not s["snap"]),
            _view_tick("Grid and Snaps", "Snap to Grid"))
    desk = _desktop_nav().get(("Grid and Snaps", "Snap to Grid"))
    h.check("I3 the desktop bar's Snap to Grid changed the same way", desk == (True, not s["snap"]), desk)
    laser_click(layer().menu.spot(("nav", _nav_path("Grid and Snaps", "Snap to Grid"))))


i_view_snap.done = lambda: _snap() == s["snap"]
i_view_snap.done_what = "Snap to Grid back as it was"


def _increments():
    """The desktop's Set Increments dialog when it is shown, else None."""
    from fission180 import grid_ui

    dialog = grid_ui._DIALOG.get("widget")
    try:
        return dialog if isinstance(dialog, grid_ui.IncrementsDialog) and dialog.isVisible() else None
    except RuntimeError:
        return None


def i_view_dialog():
    tick()
    h.check("I3 ...and its tick back", _view_tick("Grid and Snaps", "Snap to Grid") == s["snap"])
    s["runs_before"] = len(s["runs"])
    laser_click(layer().menu.spot(("nav", _nav_path("Grid and Snaps", "Set Increments"))))


i_view_dialog.done = lambda: _increments() is not None
i_view_dialog.done_what = "the desktop's Set Increments dialog shown"


def i_view_dialog_check():
    from fission180 import vr_keypad

    dialog = _increments()
    ok, detail = _ran("Set Increments", "Grid and Snaps", "Set Increments")
    h.check("I3 Set Increments ran what the desktop's bar runs (its dialog)", ok, detail)
    h.check("I3 ...whose number boxes take VR's number pad",
            dialog is not None and all(vr_keypad.value_field(f.widget) is not None
                                       for f in (dialog.linear, dialog.angular)))
    tick()
    h.check("I3 the View page stays open", state().get("menu_page") == "view", state().get("menu_page"))
    if dialog is not None:
        dialog.reject()


i_view_dialog_check.done = lambda: _increments() is None
i_view_dialog_check.done_what = "the Set Increments dialog closed"


def i_view_style():
    tick()
    laser_click(layer().menu.spot(("nav_open", _nav_path("Display Settings"))))
    tick()
    h.check("I3 Display Settings opens as a page", _view().get("path") == _nav_path("Display Settings"),
            _view().get("path"))
    laser_click(layer().menu.spot(("nav_open", _nav_path("Display Settings", "Visual Style"))))
    tick()
    h.check("I3 Visual Style opens as a page", _view().get("path") == _nav_path("Display Settings", "Visual Style"),
            _view().get("path"))
    styles = [label for a, label, _c in state()["menu"] if a[0] == "nav"]
    want = [e["label"] for e in _nav_entry("Display Settings", "Visual Style")["submenu"] if e is not None]
    h.check("I3 ...with the desktop's visual styles", styles == want, styles)
    s["style"] = _style()
    s["child"] = _switch_child()
    s["runs_before"] = len(s["runs"])
    laser_click(layer().menu.spot(("nav", _nav_path("Display Settings", "Visual Style", "Wireframe"))))


i_view_style.done = lambda: _style() == "Wireframe" and _switch_child() != s["child"]
i_view_style.done_what = "the box drawn as wires by Visual Style > Wireframe"


def i_view_style_check():
    tick()
    entries = _view().get("entries") or {}
    ticked = [k[-1] for k, v in sorted(entries.items()) if k[:-1] == ("Display Settings", "Visual Style") and v[1]]
    h.check("I3 Wireframe ticked on the page, only it", ticked == ["Wireframe"], ticked)
    lit = [label for _a, label, checked in state()["menu"] if checked]
    h.check("I3 ...and lit", lit == ["Wireframe"], lit)
    desk = _desktop_nav().get(("Display Settings", "Visual Style", "Wireframe"))
    h.check("I3 the desktop bar's Visual Style ticks Wireframe too", desk == (True, True), desk)
    ok, detail = _ran("Wireframe", "Display Settings", "Visual Style", "Wireframe")
    h.check("I3 Wireframe ran what the desktop's bar runs", ok, detail)
    panel = fake_panels.find(vm().MENU)
    h.check("I3 painted without errors", panel is not None and not panel.paint_errors, panel and panel.paint_errors)
    h.shot("i3-visual-style")
    picture(vm().MENU, "i3-visual-style")
    s["wire"] = _switch_child()
    tick(trigger=1.0)
    h.check("I3 the left trigger goes one page up, the menu stays open",
            _view().get("path") == _nav_path("Display Settings") and ctx().open_panel.name == "menu",
            (_view().get("path"), ctx().open_panel.name))
    tick()
    laser_click(layer().menu.spot(("nav_open", _nav_path("Display Settings", "Visual Style"))))
    tick()
    laser_click(layer().menu.spot(("nav", _nav_path("Display Settings", "Visual Style", s["style"]))))


i_view_style_check.done = lambda: _style() == s["style"] and _switch_child() != s["wire"]
i_view_style_check.done_what = "the visual style as it was"


def i_view_back():
    tick()
    laser_click(layer().menu.spot(("back",)))
    tick()
    h.check("I3 Back: one page up", _view().get("path") == _nav_path("Display Settings"), _view().get("path"))
    tick(trigger=1.0)
    tick()
    h.check("I3 the left trigger: the View page's top",
            state().get("menu_page") == "view" and _view().get("path") == (),
            (state().get("menu_page"), _view().get("path")))
    tick(trigger=1.0)
    tick()
    h.check("I3 ...and again: the ≡ menu, which stays open",
            state().get("menu_page") == "main" and ctx().open_panel.name == "menu",
            (state().get("menu_page"), ctx().open_panel.name))


def vr_state():
    return state().get("vr") or {}


def j_vr_page():
    tick()
    button = layer().menu.model.find(("vr_page",))
    h.check("J the VR section has the VR page's button", button is not None)
    laser_click(layer().menu.spot(("vr_page",)))
    tick()
    st = state()
    h.check("J it opens the VR page", st.get("menu_page") == "vr", st.get("menu_page"))
    actions = [a for a, _label, _c in st.get("menu", [])]
    for action in [("keying",), ("preset", "green"), ("preset", "blue"), ("preset", "magenta"), ("preset", "black"),
                   ("rgb", 0), ("rgb", 1), ("rgb", 2), ("skybox", "off"), ("skybox", "vaporwave"),
                   ("skybox", "matrix"), ("skybox", "city"), ("skybox", "gradient"), ("smoothing", "off"),
                   ("smoothing", "normal"), ("smoothing", "strong")]:
        h.check("J the VR page has %s" % (action,), action in actions)
    h.check("J the numbers shown: vr_settings' colour", vr_state().get("numbers") == ["0", "0", "0"],
            vr_state().get("numbers"))
    panel = fake_panels.find(vm().MENU)
    h.check("J the page's panel fixed in the controller's space", near(
        panel.pose, core().menu_pose(core().PALETTE_FRAME, panel.width_m, panel.height_m)))
    # drag G from the left end to the right end with the laser + trigger
    menu = layer().menu
    green = menu.model.find(("rgb", 1))
    x, y, w, hh = [v * core().PX_PER_M for v in green.rect]
    s["applied"] = len([c for c in ctx().calls if c[0] == "apply_settings"])
    laser_drag(panel, (x + 2, y + hh / 2), (x + w + 40, y + hh / 2))
    tick()
    h.check("J dragging G all the way: vr_settings gets (0, 255, 0)", ctx().settings.rgb == (0, 255, 0),
            ctx().settings.calls[-3:])
    applied = [c for c in ctx().calls if c[0] == "apply_settings"][s["applied"]:]
    h.check("J ...and VR reads its settings again", applied, ctx().calls[-3:])
    h.check("J ...a few times during the drag, not at every move", len(applied) <= 2, applied)
    h.check("J ...the last time with the colour let go on", applied and applied[-1][1] == (0, 255, 0), applied[-1:])
    h.check("J the numbers follow", vr_state().get("numbers") == ["0", "255", "0"], vr_state().get("numbers"))
    # R half way
    red = menu.model.find(("rgb", 0))
    x, y, w, hh = [v * core().PX_PER_M for v in red.rect]
    laser_drag(panel, (x + w - 2, y + hh / 2), (core().knob_x(red, 128) * core().PX_PER_M, y + hh / 2))
    tick()
    h.check("J R dragged to the middle: 128", ctx().settings.rgb == (128, 255, 0), ctx().settings.rgb)
    h.check("J R is the highlighted slider", vr_state().get("focus") == 0, vr_state().get("focus"))
    # the left stick nudges it by 1 (right +1, left -1)
    tick(stick=(0.9, 0.0), dt=0.02)
    tick(stick=(0.0, 0.0), dt=0.02)
    h.check("J the stick right: R 129", ctx().settings.rgb == (129, 255, 0), ctx().settings.rgb)
    tick(stick=(-0.9, 0.0), dt=0.02)
    tick(stick=(-0.9, 0.0), dt=0.02)
    tick(stick=(0.0, 0.0), dt=0.02)
    h.check("J the stick left (one push): R 128", ctx().settings.rgb == (128, 255, 0), ctx().settings.rgb)
    tick(stick=(0.3, 0.0), dt=0.02)  # a drift
    h.check("J a drift nudges nothing", ctx().settings.rgb == (128, 255, 0), ctx().settings.rgb)
    tick()
    # the presets
    laser_click(menu.spot(("preset", "magenta")))
    tick()
    h.check("J Magenta: (255, 0, 255)", ctx().settings.rgb == (255, 0, 255), ctx().settings.rgb)
    h.check("J the numbers show magenta", vr_state().get("numbers") == ["255", "0", "255"], vr_state().get("numbers"))
    # the warning: the look uses a colour near the key (vr_look.key_conflicts, another workstream's)
    from fission180 import vr_look

    s["had_conflicts"] = getattr(vr_look, "key_conflicts", None)
    vr_look.key_conflicts = lambda rgb: ["accent", "primary"] if tuple(rgb) == (0, 255, 0) else []
    h.check("J no warning for magenta", not vr_state().get("warning"), vr_state().get("note"))
    laser_click(menu.spot(("preset", "green")))
    tick()
    st = vr_state()
    h.check("J Green: (0, 255, 0)", ctx().settings.rgb == (0, 255, 0), ctx().settings.rgb)
    h.check("J the look uses a colour near green: the warning", st.get("warning") is True
            and "accent" in (st.get("note") or ""), st.get("note"))
    h.check("J painted without errors", not panel.paint_errors, panel.paint_errors)
    h.shot("j-vr-page")
    picture(vm().MENU, "j-vr-page")
    # keying off: a plain dark void, no warning
    laser_click(menu.spot(("keying",)))
    tick()
    h.check("J Keying off", ctx().settings.on is False and vr_state().get("keying") is False,
            (ctx().settings.on, vr_state().get("keying")))
    h.check("J keying off: no warning", not vr_state().get("warning"), vr_state().get("note"))
    applied = [c for c in ctx().calls if c[0] == "apply_settings"]
    h.check("J ...and VR told", applied and applied[-1][2] is False, applied[-2:])
    laser_click(menu.spot(("keying",)))
    tick()
    h.check("J Keying on again", ctx().settings.on is True, ctx().settings.on)
    # the skybox and smoothing
    laser_click(menu.spot(("skybox", "vaporwave")))
    tick()
    h.check("J Skybox vaporwave", ctx().settings.sky == "vaporwave" and vr_state().get("skybox") == "vaporwave",
            (ctx().settings.sky, vr_state().get("skybox")))
    laser_click(menu.spot(("smoothing", "strong")))
    tick()
    h.check("J Smoothing strong", ctx().settings.smooth == "strong" and vr_state().get("smoothing") == "strong",
            (ctx().settings.smooth, vr_state().get("smoothing")))
    h.check("J no exception anywhere in the page", not panel.paint_errors)
    if s["had_conflicts"] is None:
        del vr_look.key_conflicts
    else:
        vr_look.key_conflicts = s["had_conflicts"]
    # the left trigger: back to the ≡ menu, which stays open
    tick(trigger=1.0)
    h.check("J the left trigger backs out of the VR page to the ≡ menu",
            state().get("menu_page") == "main" and ctx().open_panel.name == "menu",
            (state().get("menu_page"), ctx().open_panel.name))
    tick()
    picture(vm().MENU, "j-menu")
    page = layer().menu.model.find(("vr_page",))
    h.check("J the VR section's button shows the key colour", page is not None and page.value == (0, 255, 0),
            page and page.value)


def j_passthrough():
    menu = layer().menu
    tick()
    h.check("J no Passthrough where the headset cannot show the real room", menu.model.find(("passthrough",)) is None,
            [b.action for b in menu.model.buttons][-6:])
    ctx().passthrough_available = True
    tick()
    row = menu.model.find(("passthrough",))
    h.check("J where it can: Passthrough, to tick, beside Reset to true size",
            row is not None and row.label == "Passthrough" and row.kind == "toggle"
            and row.rect[1] == menu.model.find(("reset",)).rect[1], row and (row.label, row.rect))
    h.check("J ... not ticked while a green-screen colour is keyed out", row is not None and not row.checked,
            (ctx().settings.on, row and row.checked))
    s["applied"] = len([c for c in ctx().calls if c[0] == "apply_settings"])
    laser_click(menu.spot(("passthrough",)))
    tick()
    row = menu.model.find(("passthrough",))
    h.check("J the row turns passthrough on (ticked) and keying off", row is not None and row.checked
            and ctx().settings.on is False, (row and row.checked, ctx().settings.on))
    h.check("J ... and VR reads its settings again", len([c for c in ctx().calls if c[0] == "apply_settings"])
            > s["applied"], ctx().calls[-2:])
    picture(vm().MENU, "j-passthrough-menu")
    # the VR page: Passthrough above GREEN SCREEN; keying and passthrough exclude each other
    laser_click(menu.spot(("vr_page",)))
    tick()
    st = vr_state()
    h.check("J the VR page has Passthrough, ticked", st.get("passthrough") is True, st.get("passthrough"))
    h.check("J ... above Keying", menu.model.find(("passthrough",)).rect[1] < menu.model.find(("keying",)).rect[1])
    h.check("J ... the green screen's note says the room shows", st.get("note") == core().NOTE_PASSTHROUGH_ON,
            st.get("note"))
    panel = fake_panels.find(vm().MENU)
    h.check("J ... painted without errors", panel is not None and not panel.paint_errors,
            panel and panel.paint_errors)
    h.shot("j-passthrough-page")
    picture(vm().MENU, "j-passthrough-page")
    laser_click(menu.spot(("keying",)))
    tick()
    st = vr_state()
    h.check("J Keying on turns passthrough off", ctx().settings.on is True and st.get("passthrough") is False,
            (ctx().settings.on, st.get("passthrough")))
    laser_click(menu.spot(("passthrough",)))
    tick()
    st = vr_state()
    h.check("J Passthrough on turns keying off", ctx().settings.on is False and st.get("passthrough") is True,
            (ctx().settings.on, st.get("passthrough")))
    tick(trigger=1.0)
    h.check("J the left trigger backs out to the ≡ menu", state().get("menu_page") == "main",
            state().get("menu_page"))
    tick()
    ctx().passthrough_available = False  # (the headset lost its cameras)
    tick()
    h.check("J the row goes when the headset cannot show the room any more",
            menu.model.find(("passthrough",)) is None)
    laser_click(menu.spot(("vr_page",)))
    tick()
    h.check("J ... and on the VR page", menu.model.find(("passthrough",)) is None and vr_state().get("passthrough") is None,
            vr_state().get("passthrough"))
    tick(trigger=1.0)
    tick()


def j_vr_section():
    tick()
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
        a_static,
        a_key_colour,
        b_wheel,
        c_full_tilt,
        c_bit_by_bit,
        d_extrude,
        d_extrude_check,
        d_stick_click,
        d_stick_click_check,
        d_stick_in_group,
        d_stick_in_group_check,
        e_greyed,
        e_nothing,
        p_pin,
        p_pinned,
        p_unpinned,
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
        i_view,
        i_view_snap,
        i_view_dialog,
        i_view_dialog_check,
        i_view_style,
        i_view_style_check,
        i_view_back,
        j_vr_page,
        j_passthrough,
        j_vr_section,
        k_close,
    ],
    paced_by="state",
)
