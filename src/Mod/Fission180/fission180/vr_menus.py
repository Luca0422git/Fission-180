# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR menus on the left controller (the VR port's Task 5; Luca's sketches 2 and 3 in
docs/fission180/vr-ui-drafts/): the Y toolbar palette and the ≡ menu.

Luca (2026-12-11): "I want the left controller to act as a digital 'paint pallet' that is
connected to the rendered controller. Everything starts hidden, and pressing the button expands
the menu. for the toolbar, it starts with the pinned tools which can be selected in one of two
ways. either using the right controller as a pointer and selecting the tool with the trigger, or
using the thumbstick as a sort of 'thumbstick weapon selection wheel'. to access the deeper
dropdown of the list, a push in the direction of the dropdown button or a click with the pointer
would expand another half circle with all tools in the dropdown."

- **Y palette** (while ctx.open_panel is "y"): the desktop ribbon's ACTIVE tab, as arcs around
  the left controller: the pinned tools (each group's big icons, ribbon_ui.big_entries), the
  ring of groups, and a group picked fanned out with its whole drop-down. Every tab's rings are
  SOLID's size (Luca, 2026-12-12). The icons are the ribbon's own (ui_icon); a command the
  desktop greys is greyed. Picking: the laser + right trigger, or the left thumbstick (tilt
  highlights, a marker on the ring shows where it points, pressed in chooses). Only the laser
  opens a group's drop-down (Luca: "Only with the pointer can you open the drop down, and then
  you can select the options from the drop down using the joystick"). Choosing a tool runs
  exactly what the ribbon's button runs (ribbon_ui.resolve + ribbon_ui.run), then the palette
  closes. The left trigger backs out: a group fanned out folds back first, a second pull closes
  the palette (OpenPanel.on_back, vr_view).
  Pin to Toolbar (Luca, 2026-12-13: "The toolbar needs a way to unpin and pin stuff in VR. I
  propose the A button to be the right click"): A (the right mouse button in VR) on a tool, on the
  inner arc or in a fanned-out group, opens a small menu there (PIN_MENU, a panel just in front of
  the palette) with what the desktop's right-click / three-dot menu offers for it (Pin to Toolbar
  or Unpin from Toolbar: ribbon_pins.option through vr_menus_core). Chosen with the laser +
  trigger, it runs the desktop's own command_options.set_pinned (the desktop ribbon changes too),
  and the palette is built again at once (the group stays fanned out, the tool lit where it is
  now). The menu closes with A again, the left trigger (first), a trigger click or the stick
  pressed in beside it (that is all they do), or the laser pointed away from the palette and
  the menu.
- **≡ menu** (while ctx.open_panel is "menu"): the document tabs (switch, x to close, Home is a
  tab too), quick access (Home, New, Open, Save, Undo, Redo: the quick-access bar's own
  commands; and File: a page with the desktop's File menu, ribbon_config.FILE_MENU, whose
  entries run what the desktop's run, greyed as there; Back or the left trigger go back), the
  workspaces (ribbon_ui.switch_workspace, as the workspace button's menu), the
  toolbar tabs (a click on the desktop ribbon's own tab button, so the Y palette shows it too),
  the View page (the row "Navigation bar: display, grid, snaps": the desktop's navigation bar,
  which floats over the desktop's 3D view and so is never in VR, from the same list,
  ribbon_config.NAV_BAR: each entry runs what the bar's button or drop-down runs, greyed and
  ticked as there, and the page stays open, so a tick changes in front of you; its sub-menus are
  sections or pages, Back or the left trigger go one page up; Grid Settings and Set Increments
  open the desktop's dialogs, which VR shows on the left of the controller),
  the AI panel (one row, ticked while it shows: it opens and closes the desktop's AI panel as
  UTILITIES > AI does, and VR shows it on the left controller: vr_ai.py), and VR's own section:
  Passthrough (only where the headset can show the real room: ctx.passthrough_available; on turns
  keying off), Reset to true size, Close VR, Hologram (View's button: view_ui),
  FreeCAD's draw styles, and the VR page: Passthrough again (YOUR ROOM), the green-screen colour as R, G, B sliders (dragged
  with the laser + trigger; the left stick left / right nudges the one the laser last touched by
  1), Keying on / off, presets, a warning when the look uses a colour near the key
  (vr_look.key_conflicts); the skybox; smoothing. They are vr_settings' (core.Settings), and VR
  reads them again at once (ctx.apply_settings, else ctx.set_background). Last, Messages: a page
  with what VR's message line said (refusals, problems) and Fission's own report lines, newest
  first (vr_messages.history; the right stick scrolls it; Back or the left trigger go back): in
  the headset the report view is never seen.

Both stay where they are on the left controller (vr_menus_core.PALETTE_FRAME): they never turn
to face the head (Luca: "I don't want it to follow my gaze").

On the Quest (Quest mode: fission180/quest_shell.py sets QUICK and LEAVE_OUT; a PC keeps both
as they are): the quick-access row has Recent where Home is (Home is a tab VR cannot show), and
Recent turns the menu to its Recent page, Home's recent designs (quest_shell_core.recent_rows):
one opens as Home's tile does, a design not found is greyed. What the first Quest version leaves
out (Luca, 2026-12-14: drawings, Simulation, Manufacture, video export, DWG; and the VR item: VR
is the only screen there) is not offered: the workspaces and toolbar tabs, the File page's and
the palette's entries (quest_shell_core.keep_items), and the document rows list only the tabs VR
can show (the designs' 3D views: no Home, no drawing sheet). One dim line says where they are
(quest_shell_core.ON_THE_PC).

The arcs and the menu's rows are worked out in vr_menus_core (pure, unit tested); here they are
painted with QPainter on panels (vr_panels.Panel, contract C5) in the look's colours (theme; while
the green screen keys, moved clear of its colour: vr_look.palette_for_key), and what is chosen is
run. Commands run from Qt's event loop after the VR frame (never inside it: a
command that opens a dialog would hold the headset's frame). Nothing here lets an exception out
of a frame or a callback: it is reported once, VR keeps running.
"""

import time

from . import log, ribbon_config as cfg, vr_menus_core as core, vr_paint, warn
from .compat import QtCore, QtGui

PANELS = None  # tests: a module with a Panel class (contract C5); None: fission180.vr_panels

PALETTE = "vr palette"
PALETTE_FAN = "vr palette fan"
PIN_MENU = "vr palette pin"
MENU = "vr menu"
REFRESH_S = 0.5  # how often an open menu re-reads what is greyed / ticked / open
PAINT_EVERY_S = 0.04  # a panel is painted again at most this often (a stick or a drag moving)
# The headset's frame waits while a picture is painted, and a whole palette with a long drop-down open takes
# longer than a frame (17 ms on a PC, on the Quest several frames): only what changed is painted again, and a
# picture that is new comes in over a few frames (Luca, 2026-12-29: "Everything gets choppy when those drop
# downs are open").
NEW_A_FRAME = 4  # tools (or groups) painted per frame while a new picture comes in
ASK_A_FRAME = 4  # tools asked per frame whether they are greyed or ticked (REFRESH_S)
TILE_PX = 288  # the palette's pictures go to the graphics card in pieces of about this size
APPLY_EVERY_S = 0.05  # a slider being dragged: VR reads its settings again at most this often
_WARNED = set()
# QUEST HOOKS (fission180/quest_shell.py sets them on the Quest; a PC keeps these): the quick-
# access row's labels (the Quest's: quest_shell_core.QUICK, Recent in Home's place), and what the
# first Quest version leaves out: None (nothing) or quest_shell_core (left_out_workspace,
# left_out_tab, keep_items, ON_THE_PC; the document rows then list only the tabs VR can show).
QUICK = core.QUICK
LEAVE_OUT = None
# QUEST HOOK (as LEAVE_OUT): what the View page leaves out (what only moves the 3D view's camera)
LEAVE_OUT_VIEW = None
POINTER, CAPTION = ("pointer",), ("caption",)  # the palette's passing parts (PaletteUI._parts)
VIEW_CLASS = "Gui::View3DInventor"  # (a tab VR can show: a design's 3D view)


def layer(ctx):
    """The menus layer for vr_view (name "menus"): update(ctx) every frame, close() at the end."""
    return MenusLayer(ctx)


# -- small helpers -------------------------------------------------------------------------------


def _panels():
    if PANELS is not None:
        return PANELS
    from . import vr_panels

    return vr_panels


def _warn_once(what, exc):
    key = "%s: %s" % (what, exc)
    if key not in _WARNED:
        _WARNED.add(key)
        warn("VR menus: %s" % key)


def _safely(what, fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        _warn_once(what, exc)
        return None


def _later(what, fn, *args):
    """fn(*args) from Qt's event loop, right after this VR frame. Not in the middle of a long piece of
    work: VR goes on drawing then, and its menus are not held back by the progress window."""
    from . import progress_window

    try:
        if progress_window.working():
            from . import commands

            commands.tell("Fission 180 is still working: wait for it, or press Cancel.")
            return
        QtCore.QTimer.singleShot(0, lambda: _safely(what, fn, *args))
    except Exception as exc:
        _warn_once(what, exc)


def _open_name(ctx):
    """Which left-hand panel is open: "x", "y", "menu" or None (ctx.open_panel, C4)."""
    op = getattr(ctx, "open_panel", None)
    if op is None or isinstance(op, str):
        return op
    for name in ("y", "menu", "x"):
        if op == name:
            return name
    return getattr(op, "name", None)


def _close_panel(ctx):
    """The open left-hand panel closed (ctx.open_panel.close(), C4)."""
    op = getattr(ctx, "open_panel", None)
    if op is not None and hasattr(op, "close"):
        op.close()
    elif hasattr(ctx, "close_panel"):
        ctx.close_panel()
    else:
        ctx.open_panel = None


def _is_left(button):
    """The left mouse button (the right trigger, C5), however the panels name it."""
    if button is None:
        return True
    if isinstance(button, str):
        return button.lower() in ("left", "leftbutton", "trigger")
    try:
        return int(button) == 1 or button == QtCore.Qt.LeftButton
    except Exception:
        return "left" in str(button).lower()


def _is_right(button):
    """The right mouse button (A on the right controller in VR, C5), however the panels name it."""
    if button is None:
        return False
    if isinstance(button, str):
        return button.lower() in ("right", "rightbutton")
    try:
        return int(button) == 2 or button == QtCore.Qt.RightButton
    except Exception:
        return "right" in str(button).lower()


def _buzz(ctx, strength=0.25, seconds=0.015):
    """A short buzz in the left hand (the palette's hand)."""
    haptic = getattr(ctx, "haptic", None)
    if haptic is not None:
        _safely("buzz", haptic, 0, seconds, strength)


def _left_hand(ctx):
    """The left vr_input.Hand this frame, or None."""
    frame = getattr(ctx, "frame", None)
    if frame is None:
        return None
    hands = getattr(frame, "hands", None) or [None]
    return hands[0]


def _now(ctx):
    """This VR frame's time (seconds), or the clock's when there is no frame."""
    try:
        return float(ctx.frame.time)
    except Exception:
        return time.monotonic()


def _ribbon():
    try:
        from . import shell

        return shell.ribbon()
    except Exception:
        return None


def _colours():
    """The look's colours (theme.palette(); Dark's names, Neon Lights adds its own), kept clear
    of the green-screen colour while keying is on, as VR's other own colours are (vr_look.
    palette_for_key: Virtual Desktop keys out every pixel of that colour, and a black key made
    the dark fills see-through); keying off, exactly the look's."""
    from . import theme

    p = dict(theme.DARK)
    try:
        p.update(theme.palette())
    except Exception:
        pass
    try:
        from . import vr_look

        p = vr_look.palette_for_key(p, vr_look.key_rgb())
    except Exception as exc:
        _warn_once("the menus' colours off the green-screen colour", exc)
    return {k: QtGui.QColor(v) for k, v in p.items() if isinstance(v, str) and v.startswith("#")}


def _own(colour):
    """A colour of the menus' own ("#rrggbb": a ticked tool's dot, the warning, a slider's
    channel) kept clear of the green-screen colour while keying is on (vr_look.safe)."""
    try:
        from . import vr_look

        return QtGui.QColor(vr_look.safe(colour))
    except Exception:
        return QtGui.QColor(colour)


def _look_key():
    """Something that changes when the look or the green-screen colour does (vr_look.key()):
    the menus are painted again then."""
    from . import vr_look

    return vr_look.key()


def _alpha(colour, a):
    c = QtGui.QColor(colour)
    c.setAlphaF(a)
    return c


def _font(px, bold=False):
    font = QtGui.QFont()
    font.setPixelSize(int(px))
    font.setBold(bool(bold))
    return font


def _icon(name):
    from . import ui_icon

    return ui_icon(name)


def _flags(*flags):
    """Qt flags of different kinds as one int (PySide6's enums do not mix with |)."""
    out = 0
    for flag in flags:
        out |= int(getattr(flag, "value", flag))
    return out


class _Command:
    """A ribbon entry and what it runs: resolved as the ribbon resolves it."""

    __slots__ = ("entry", "resolved", "enabled", "checked")

    def __init__(self, entry, available):
        from . import ribbon_ui

        self.entry = entry
        self.resolved = ribbon_ui.resolve(entry.get("command"), available)
        self.enabled = bool(self.resolved)
        self.checked = None

    @property
    def label(self):
        return self.entry.get("label", "")

    def refresh(self, busy):
        """Greyed as the ribbon's drop-down greys it (unavailable, or FreeCAD says it cannot run
        now, unless a command is running: a click then ends that one first); ticked as there."""
        from . import ribbon_ui

        before = (self.enabled, self.checked)
        self.enabled = bool(self.resolved) and (busy or ribbon_ui.is_active(self.resolved))
        spec = self.entry.get("checked") or self.entry.get("toggle")
        self.checked = ribbon_ui.is_checked(spec) if spec and self.resolved else None
        return before != (self.enabled, self.checked)

    def run(self):
        """Exactly what the ribbon's button runs."""
        from . import ribbon_ui

        log("VR menus: %s" % self.label)
        ribbon_ui.run(self.resolved, self.label)


def _refuse(ctx, command):
    """A greyed entry clicked: nothing runs; a dull buzz, and VR's message line says why. The
    desktop's tooltip says it there; the buzz alone looked like a laser that had missed."""
    _buzz(ctx, 0.1, 0.03)
    try:
        from . import commands

        name = command.resolved[0] if command.resolved else None  # (resolved: name, its entry)
        commands.say_why_not(name, command.label, command.entry.get("note", ""))
    except Exception as exc:
        warn("VR menus: why %s is greyed: %s" % (command.label, exc))


def _flat_items(entries):
    """A group's drop-down in order, submenus opened in place; None for a separator."""
    out = []
    for entry in entries:
        if entry is cfg.SEP:
            out.append(None)
        elif "submenu" in entry:
            out.extend(_flat_items(entry["submenu"]))
        else:
            out.append(entry)
    return out


def _busy():
    from . import ribbon_ui

    try:
        return ribbon_ui._command_running()
    except Exception:
        return False


# -- the layer -----------------------------------------------------------------------------------


class MenusLayer:
    """vr_view's "menus" layer: the Y palette and the ≡ menu, shown while ctx.open_panel says."""

    name = "menus"

    def __init__(self, ctx=None):
        self.ctx = ctx
        self.palette = PaletteUI(self)
        self.menu = MenuUI(self)
        self.look = None  # vr_look.key() when last painted (_look_key)
        # the left trigger backs out (Luca's drafts): in the palette it first folds a fanned-out
        # group back (vr_view's OpenPanel asks before it closes the panel)
        register = getattr(getattr(ctx, "open_panel", None), "on_back", None)
        if callable(register):
            _safely("the left trigger", register, "y", lambda: bool(_safely("palette", self.palette.back)))
            # ... and in the ≡ menu it goes back from its File page
            _safely("the left trigger", register, "menu", lambda: bool(_safely("menu", self.menu.back)))

    def update(self, ctx):
        self.ctx = ctx
        look = _safely("the look", _look_key)
        if look != self.look:
            # the look or the green-screen colour changed: painted again in the new colours
            self.look = look
            self.palette.new_colours()
            self.menu.dirty = True
        which = _safely("which panel is open", _open_name, ctx)
        _safely("palette", self.palette.update, ctx, which == "y")
        _safely("menu", self.menu.update, ctx, which == "menu")

    def close(self):
        for part in (self.palette, self.menu):
            _safely("close", part.destroy)

    def state(self):
        """What the menus show now (tests, and the VR check's test hook)."""
        out = {"open": _open_name(self.ctx)}
        _safely("state", self.palette.state, out)
        _safely("state", self.menu.state, out)
        return out


# -- the Y palette -------------------------------------------------------------------------------


class PaletteUI:
    def __init__(self, owner):
        self.owner = owner
        self.shown = False
        self.tab_id = None
        self.signature = None
        self.palette = None  # vr_menus_core.Palette
        self.tools = []  # _Command per tool slot
        self.items = []  # per group: _Command per fanned-out item (separators left out)
        self.titles = []
        # per group: [(labels, (tab id, group id, its own big icons) as GroupWidget.context())]: the
        # group's own tools, then those of a group that shares its place (core.GUESTS)
        self.contexts = []
        self.base = None  # the panel without a fan (smaller)
        self.fan = None  # the panel with room for any group fanned out
        # Pin to Toolbar: the small menu A opens on a tool (its panel, its model, what it is for)
        self.pin = None
        self.pin_menu = None  # vr_menus_core.PinMenu while it is open
        self.pin_for = None  # the target A opened it on
        self.pin_what = None  # (group index, label) of that tool
        self.pin_hover = None
        self.pin_pressed = None
        self.right_pressed = None  # the target A went down on
        self.laser_on = set()  # "palette" / "pin": the panels the laser is on (pointing away closes the menu)
        self.frame = core.PALETTE_FRAME  # fixed in the left controller's space
        self.hover = None
        self.pressed = None
        self.dirty = True  # something on it may look otherwise than its picture (_paint_changed finds what)
        self.checked_at = 0.0
        self.painted_at = None
        # per panel's name: what its picture shows, {part: (how it looks, its place)}; no entry: nothing painted yet
        self.drawn = {}
        self.fan_of = None  # the group the fan's picture is of
        self.coming_in = False  # a new picture is not complete yet: some more of it every frame
        self.old_colours = set()  # the panels whose whole picture has to be painted again at once
        self.places = {}  # {part: its place} (_place)
        self.asking = []  # the tools still to be asked whether they are greyed (_ask)
        self.busy = False  # (a command was running when they were begun)

    # -- building --
    def _read_tab(self):
        """(tab id, [(group, [(label, entry)])]) of the desktop ribbon's active tab."""
        from . import ribbon_ui

        ribbon = _ribbon()
        tab_id = None
        if ribbon is not None:
            tab_id = _safely("the active tab", ribbon.current_tab)
        tabs = {t["id"]: t for t in cfg.TABS}
        if tab_id not in tabs or (LEAVE_OUT is not None and LEAVE_OUT.left_out_tab(tab_id)):
            tab_id = "solid"
        groups = []
        for group in tabs[tab_id]["groups"]:
            bigs = [(label, entry) for label, entry, _pinned in ribbon_ui.big_entries(group, tab_id, report=False)]
            if LEAVE_OUT is not None:  # (the Quest: what its first version leaves out is not offered)
                items = LEAVE_OUT.keep_items(group["items"], cfg.SEP)
                if not items:
                    continue  # (a group with nothing left: PUBLISH's Publish Video)
                group = dict(group, items=items)  # (a copy: the ribbon's own data stays)
                bigs = [(label, entry) for label, entry in bigs if not LEAVE_OUT.left_out_entry(entry)]
            groups.append((group, bigs))
        return tab_id, groups

    @staticmethod
    def _signature(tab_id, groups):
        return (tab_id, tuple((g["id"], tuple(label for label, _e in bigs)) for g, bigs in groups))

    def _build(self, ctx):
        from . import registry

        tab_id, groups = self._read_tab()
        signature = self._signature(tab_id, groups)
        if signature == self.signature and self.palette is not None:
            return
        available = registry.available_commands()
        self.destroy()
        self.tab_id, self.signature = tab_id, signature
        core_groups, self.tools, self.items, self.titles, self.contexts = [], [], [], [], []
        for place in core.with_guests(groups):
            title = place[0][0]["title"]
            bigs = [entry for _group, some in place for entry in some]
            flat, contexts = [], []
            for group, some in place:
                items = _flat_items(group["items"])
                flat += ([None] if flat else []) + items
                labels = {e["label"] for e in items if e is not None} | {label for label, _e in some}
                contexts.append((labels, (tab_id, group["id"], tuple(group["big"]))))
            core_groups.append((title, [label for label, _e in bigs],
                                [None if e is None else e["label"] for e in flat]))
            self.tools.extend(_Command(entry, available) for _label, entry in bigs)
            self.items.append([_Command(e, available) for e in flat if e is not None])
            self.titles.append(title)
            self.contexts.append(contexts)
        self.palette = core.Palette(core_groups)
        module = _panels()
        parent = ctx.room.left
        self.base = self._panel(module, PALETTE, parent, self.palette.layout.radius)
        self.fan = self._panel(module, PALETTE_FAN, parent, self.palette.max_radius())
        self.pin = self._pin_panel(module, parent)
        log("VR menus: the palette of the %s tab (%d tools)" % (tab_id, len(self.tools)))

    def _panel(self, module, name, parent, radius):
        """A panel for the arcs out to radius (their centre: the middle of its left edge)."""
        w, h = core.panel_size(radius)
        panel = module.Panel(name, w, h, parent, core.PX_PER_M, tile_px=TILE_PX)
        panel.visible = False
        panel.on_hover = lambda x, y: _safely("palette", self._hover, h, x, y)
        panel.on_press = lambda b, x, y: _safely("palette", self._press, h, b, x, y)
        panel.on_release = lambda b, x, y: _safely("palette", self._release, h, b, x, y)
        panel.on_leave = lambda: _safely("palette", self._leave)
        panel.on_wheel = lambda steps: None
        return panel

    def _pin_panel(self, module, parent):
        """The pin menu's panel (hidden until A opens it)."""
        model = core.PinMenu("", True, (0.0, 0.0))
        panel = module.Panel(PIN_MENU, model.width, model.height, parent, core.PX_PER_M)
        panel.visible = False
        panel.on_hover = lambda x, y: _safely("pin menu", self._pin_hover, x, y)
        panel.on_press = lambda b, x, y: _safely("pin menu", self._pin_press, b, x, y)
        panel.on_release = lambda b, x, y: _safely("pin menu", self._pin_release, b, x, y)
        panel.on_leave = lambda: _safely("pin menu", self._pin_leave)
        panel.on_wheel = lambda steps: None
        return panel

    def destroy(self):
        self._close_pin()
        for panel in (self.base, self.fan, self.pin):
            if panel is not None:
                _safely("palette", panel.destroy)
        self.base = self.fan = self.pin = None
        self.palette = None
        self.signature = None
        self.shown = False
        self.drawn, self.places, self.asking = {}, {}, []
        self.old_colours = set()
        self.fan_of = None
        self.coming_in = False

    def new_colours(self):
        """The look changed: its pictures are painted again, each in one go when it shows next."""
        self.old_colours = set(self.drawn)
        self.dirty = True

    # -- every frame --
    def update(self, ctx, want):
        if want and not self.shown:
            self._open(ctx)
        elif not want and self.shown:
            self._hide()
        if not self.shown or self.palette is None:
            return
        if self.pin_for is not None and not self.laser_on:
            self._close_pin()  # the laser pointed away from the palette and its pin menu
        hand = _left_hand(ctx)
        if hand is not None and getattr(hand, "source", None) == "controller":
            if self.pin_for is not None:
                # the pin menu holds the input, as a menu does: the stick pressed in only closes it
                if hand.pressed("stick"):
                    self._close_pin()
                    _buzz(ctx, 0.3)
            else:
                event = self.palette.stick(hand.stick)
                if event is not None:
                    self.dirty = True
                    if event == "highlight":
                        _buzz(ctx, 0.2)
                # pressed in: a tool, or a tool of the group the laser opened (never a group)
                if hand.pressed("stick") and core.stick_can_choose(self.palette.highlight):
                    self.choose(self.palette.highlight)
                    if not self.shown:
                        return
        now = time.monotonic()
        if now - self.checked_at > REFRESH_S:
            self.checked_at = now
            if self._signature(*self._read_tab()) != self.signature:
                # the desktop's ribbon went to another tab (a sketch started: SKETCH) or a tool
                # was pinned: the palette follows
                self._hide()
                self._open(ctx)
                return
            self.busy = _busy()
            self.asking = self._shown_commands()
        self._ask()
        self._show(_now(ctx))

    def _open(self, ctx):
        self._build(ctx)
        if self.palette is None:
            return
        self.palette.fanned = None
        self.palette.highlight = None
        self.palette.pointer = None
        self.hover = self.pressed = None
        self.frame = core.PALETTE_FRAME  # (where it is on the controller: never turned to the head)
        self.base.set_pose(core.palette_panel_pose(self.frame, self.palette.layout.radius))
        self.fan.set_pose(core.palette_panel_pose(self.frame, self.palette.max_radius()))
        self.shown = True
        self.checked_at = time.monotonic()
        self.busy = _busy()
        self.asking = self._shown_commands()
        self._ask(len(self.asking))
        self.dirty = True
        self.painted_at = None
        self._show(_now(ctx))

    def _hide(self):
        self._close_pin()
        self.laser_on.clear()
        self.right_pressed = None
        self.shown = False
        self.asking = []
        for panel in (self.base, self.fan):
            if panel is not None:
                panel.visible = False
        if self.palette is not None:
            self.palette.fanned = None
            self.palette.highlight = None
            self.palette.pointer = None
        self.hover = self.pressed = None

    def _shown_commands(self):
        fanned = self.palette.fanned
        return self.tools + (self.items[fanned] if fanned is not None else [])

    def _ask(self, count=ASK_A_FRAME):
        """The next few tools: greyed? ticked? (All of them at once took a frame of its own.)"""
        now, self.asking = self.asking[:count], self.asking[count:]
        for command in now:
            if command.refresh(self.busy):
                self.dirty = True

    def settled(self):
        """Its picture is complete and says how the tools are now (tests)."""
        return not (self.shown and (self.dirty or self.asking))

    def _show(self, now=None):
        """The panel for now (with or without a group fanned out) shown, and painted again where
        anything on it changed: at most every PAINT_EVERY_S while the stick moves, at once when the
        other panel shows, and every frame until a new picture is complete."""
        fanned = self.palette.fanned is not None
        visible, hidden = (self.fan, self.base) if fanned else (self.base, self.fan)
        if hidden.visible:
            hidden.visible = False
        swapped = not visible.visible or (fanned and self.fan_of != self.palette.fanned)
        if swapped:
            visible.visible = True
            self.dirty = True
        now = time.monotonic() if now is None else now
        due = (swapped or self.coming_in or self.painted_at is None
               or not (0.0 <= now - self.painted_at < PAINT_EVERY_S))
        if self.dirty and due:
            self.painted_at = now
            self.coming_in = self.dirty = self._paint_changed(visible)

    # -- the laser --
    def _target(self, height, x, y):
        px, py = core.to_plane(x, y, height)
        return self.palette.hit(px, py)

    def _hover(self, height, x, y):
        if self.palette is None:
            return
        self.laser_on.add("palette")
        if self.pin_for is not None:
            return  # (the pin menu is open: the tool it is for stays lit)
        target = self._target(height, x, y)
        if target != self.hover:
            self.hover = target
            if target is not None:
                self.palette.highlight = target
            self.dirty = True

    def _leave(self):
        self.laser_on.discard("palette")
        if self.hover is not None:
            self.hover = None
            self.dirty = True
        self.pressed = None
        self.right_pressed = None

    def _press(self, height, button, x, y):
        if self.palette is None:
            return
        if _is_left(button):
            if self.pin_for is not None:
                # a click beside the open pin menu only closes it (as beside a desktop menu)
                self._close_pin()
                self.pressed = None
                return
            self.pressed = self._target(height, x, y)
        elif _is_right(button):
            self.right_pressed = self._target(height, x, y)

    def _release(self, height, button, x, y):
        if self.palette is None:
            return
        target = self._target(height, x, y)
        if _is_right(button):
            # A pressed and let go on the same spot (a right click): the pin menu
            pressed, self.right_pressed = self.right_pressed, None
            if target == pressed:
                self._right_click(target, core.to_plane(x, y, height))
            return
        if not _is_left(button):
            return
        pressed, self.pressed = self.pressed, None
        if target is not None and target == pressed:
            self.choose(target)

    # -- Pin to Toolbar: A on a tool --
    def _right_click(self, target, spot):
        what = core.right_click(self.pin_for, target)
        if what == "open":
            self._open_pin(target, spot)
        elif what == "close":
            self._close_pin()
            _buzz(self.owner.ctx, 0.3)

    def _open_pin(self, target, spot):
        """The pin menu for the tool at target, its middle at spot (the palette's plane)."""
        from . import ribbon_pins

        subject = self.palette.pin_subject(target)
        if subject is None or self.pin is None:
            return
        group, label = subject
        text, on = core.pin_option(ribbon_pins.load(), self._context(group, label), label)
        self.pin_menu = core.PinMenu(text, on, spot)
        self.pin_for, self.pin_what = target, subject
        self.pin_hover = self.pin_pressed = None
        self.pin.set_pose(core.pin_menu_pose(self.frame, spot))
        self.pin.visible = True
        self.base.takes_all = self.fan.takes_all = True  # (a click beside the menu only closes it)
        self._paint_pin_now()
        self.palette.highlight = target
        self.palette.pointer = None
        self.dirty = True
        _buzz(self.owner.ctx, 0.3)

    def _close_pin(self):
        if self.pin_for is None and self.pin_menu is None:
            return
        self.pin_for = self.pin_what = self.pin_menu = None
        self.pin_hover = self.pin_pressed = None
        self.laser_on.discard("pin")
        for panel in (self.base, self.fan):
            if panel is not None:
                panel.takes_all = False
        if self.pin is not None:
            self.pin.visible = False

    def _paint_pin_now(self):
        if self.pin is not None and self.pin_menu is not None:
            self.pin.paint(self._paint_pin)

    def _pin_button(self, x, y):
        if self.pin_menu is None:
            return None
        return self.pin_menu.hit(x / float(core.PX_PER_M), y / float(core.PX_PER_M))

    def _pin_hover(self, x, y):
        if self.pin_menu is None:
            return
        self.laser_on.add("pin")
        button = self._pin_button(x, y)
        action = button.action if button is not None else None
        if action != self.pin_hover:
            self.pin_hover = action
            self._paint_pin_now()

    def _pin_leave(self):
        self.laser_on.discard("pin")
        self.pin_pressed = None
        if self.pin_hover is not None:
            self.pin_hover = None
            self._paint_pin_now()

    def _pin_press(self, button, x, y):
        if self.pin_menu is None:
            return
        if _is_left(button):
            hit = self._pin_button(x, y)
            self.pin_pressed = hit.action if hit is not None else None

    def _pin_release(self, button, x, y):
        if self.pin_menu is None:
            return
        if _is_right(button):
            self._close_pin()  # A again: the menu closes
            _buzz(self.owner.ctx, 0.3)
            return
        if not _is_left(button):
            return
        hit = self._pin_button(x, y)
        pressed, self.pin_pressed = self.pin_pressed, None
        if hit is not None and hit.action == pressed:
            self._choose_pin(hit)

    def _choose_pin(self, button):
        """Pin to Toolbar / Unpin from Toolbar chosen: the desktop's own set_pinned, right after
        the VR frame (it rebuilds the desktop ribbon); then the palette is built again."""
        group, label = self.pin_what
        context = self._context(group, label)
        on = button.action[1]
        fanned = self.palette.fanned
        self._close_pin()
        _buzz(self.owner.ctx, 0.5)
        log("VR menus: %s: %s" % (button.label, label))
        _later(button.label, self._set_pinned, context, group, label, on, fanned)

    def _context(self, group, label):
        """The ribbon group a tool of the ring's `group` belongs to (its pins are kept there)."""
        for labels, context in self.contexts[group]:
            if label in labels:
                return context
        return self.contexts[group][0][1]

    def _set_pinned(self, context, group, label, on, fanned):
        from . import command_options

        tab_id, group_id, built_in = context
        command_options.set_pinned(tab_id, group_id, label, on, built_in)
        self.repin(group, label, fanned)

    def repin(self, group, label, fanned):
        """The palette built again at once after a tool was pinned or unpinned (its inner arc
        reads the pins again), keeping its place: the group still fanned out, the tool lit."""
        ctx = self.owner.ctx
        if not self.shown or ctx is None:
            return  # (it is built afresh when it opens)
        tab_id = self.tab_id
        self._hide()
        self._open(ctx)
        if self.palette is None or self.tab_id != tab_id:
            return
        self.palette.after_pin(group, label, fanned)
        if self.palette.fanned is not None:
            busy = _busy()
            for command in self.items[self.palette.fanned]:
                command.refresh(busy)
        self.dirty = True
        self.painted_at = None
        self._show(_now(ctx))

    def back(self):
        """The left trigger (it backs out, one step at a time): the pin menu closes first; then
        a group fanned out folds back and the palette stays open (True); nothing fanned out:
        False (the palette closes)."""
        if self.shown and self.pin_for is not None:
            self._close_pin()
            _buzz(self.owner.ctx, 0.3)
            return True
        if not self.shown or self.palette is None or self.palette.fanned is None:
            return False
        self.palette.fanned = None
        if self.palette.highlight is not None and self.palette.highlight[0] == "item":
            self.palette.highlight = None
        self.pressed = None
        self.dirty = True
        _buzz(self.owner.ctx, 0.3)
        return True

    # -- choosing --
    def command(self, target):
        """The _Command of a tool / fanned-out item target, or None."""
        try:
            if target[0] == "tool":
                return self.tools[target[1]]
            if target[0] == "item":
                return self.items[target[1]][target[2]]
        except (IndexError, TypeError):
            pass
        return None

    def choose(self, target):
        """A target chosen (trigger released on it, or the stick pressed in): a group fans out
        or folds back; an enabled tool runs and the palette closes; a greyed one runs nothing and
        says why."""
        ctx = self.owner.ctx
        if target is None or self.palette is None:
            return
        if target[0] == "group":
            self.palette.choose_group(target[1])
            if self.palette.fanned is not None:
                busy = _busy()
                for command in self.items[self.palette.fanned]:
                    command.refresh(busy)
            self.asking = []
            self.dirty = True
            _buzz(ctx, 0.4)
            return
        command = self.command(target)
        if command is None:
            return
        busy = _busy()
        command.refresh(busy)
        if not command.enabled:
            self.dirty = True
            _refuse(ctx, command)
            return
        _buzz(ctx, 0.5)
        _close_panel(ctx)
        self._hide()
        _later(command.label, command.run)

    # -- painting --
    def _parts(self):
        """What the palette shows now, in the order it is drawn: [(part, how it looks)]. A part that looks
        the same is the same pixels (in the look's colours: new_colours)."""
        layout, highlight, fanned = self.palette.layout, self.palette.highlight, self.palette.fanned
        out = []
        for slot in layout.tools.slots:
            command, part = self.tools[slot.index], ("tool", slot.index)
            out.append((part, (highlight == part, command.enabled, command.checked)))
        for slot in layout.groups.slots:
            part = ("group", slot.index)
            out.append((part, (fanned == slot.index, highlight == part)))
        if fanned is not None:
            for slot in self.palette.fan().slots:
                if slot.kind == "item":
                    command, part = self.items[fanned][slot.index], ("item", fanned, slot.index)
                    out.append((part, (highlight == part, command.enabled, command.checked)))
        if self.palette.pointer is not None:  # where the stick points
            ring = self.palette.pointer_ring()
            inside = layout.groups.r1 if ring is not layout.tools else 0.0
            out.append((POINTER, (self.palette.pointer, ring.r0, inside)))
        name = self.palette.label(highlight) if highlight else ""
        if name:  # the name of what is highlighted, in the middle
            out.append((CAPTION, name))
        return out

    def _slot(self, part):
        """(the ring, the slot) of a tool, a group or a fanned-out tool."""
        layout = self.palette.layout
        ring = {"tool": layout.tools, "group": layout.groups}.get(part[0]) or self.palette.fans[part[1]]
        return ring, self.palette.slot(part)

    def _place(self, part, look, h):
        """The pixels (QRegion, of a picture h high) the part is drawn in: its shape with a little round it, not
        the box round that, which its neighbours reach into (they would be painted again with it)."""
        s, cy = core.PX_PER_M, h / 2.0
        if part == POINTER:
            box = _pointer_path(s, cy, look[1], look[2], look[0]).boundingRect().adjusted(-3, -3, 3, 3)
            return QtGui.QRegion(box.toAlignedRect())
        if part == CAPTION:
            box = _caption_box(s, cy, self.palette.layout.tools.r0, look)
            return QtGui.QRegion() if box is None else QtGui.QRegion(box[1].adjusted(-3, -3, 3, 3).toAlignedRect())
        place = self.places.get((part, h))
        if place is None:
            ring, slot = self._slot(part)
            room = 2.0 / s  # (its line is drawn thick when it is lit: 1.75 pixels beyond its edge, and that lies
            turn = room / ring.r0  # 1 mm within r0 and r1)
            path = _sector_path(s, cy, ring.r0 - room, ring.r1 + room, slot.lo - turn, slot.hi + turn)
            place = QtGui.QRegion(path.toFillPolygon().toPolygon())
            if part[0] != "group":
                x, y = core.at(ring.mid, slot.centre)
                half = core.ICON_M * s * 0.65 + 1.0  # (the icon and its tick's dot)
                box = QtCore.QRectF(x * s - half, cy - y * s - half, 2 * half, 2 * half)
                place = place.united(QtGui.QRegion(box.toAlignedRect()))
            if part[0] == "item":
                for lit in (False, True):
                    place = place.united(_radial_region(s, cy, ring.r1 + 0.004, slot.centre, self.command(part), lit))
            self.places[(part, h)] = place
        return place

    def _paint_changed(self, panel):
        """The parts that look otherwise than in the panel's picture painted again, a few per frame: what
        is lit now first (what was lit goes out a frame later), then those new to it. True when there are more."""
        height = panel.size_px[1]
        parts = self._parts()
        whole, under = False, None
        if panel is self.fan and self.fan_of != self.palette.fanned:
            # another group fanned out: it begins as the picture without, which is what was seen till now
            self.fan_of = self.palette.fanned
            self.old_colours.discard(panel.name)  # (nothing of its last picture is kept)
            under, lift = self.base.image, (height - self.base.size_px[1]) // 2
            before = self.drawn.get(self.base.name, {}) if under is not None else {}
            drawn = {part: (look, place.translated(0, lift)) for part, (look, place) in before.items()}
            whole = True
            if self.base.name in self.old_colours:
                drawn, under = {}, None
        else:
            drawn = self.drawn.get(panel.name)
            if drawn is None or panel.image is None:
                drawn, whole = {}, True
        at_once = panel.name in self.old_colours
        if at_once:
            self.old_colours.discard(panel.name)
            drawn, whole, under = {}, True, None
        now, places = {}, []
        changed = [(part, look) for part, look in parts if part not in drawn or drawn[part][0] != look]
        passing = [entry for entry in changed if entry[0] in (POINTER, CAPTION)]
        others = [entry for entry in changed if entry[0] not in (POINTER, CAPTION)]
        others.sort(key=lambda entry: (entry[0] != self.palette.highlight, entry[0] not in drawn))
        count = len(others)
        if not at_once:
            # (a new picture comes in by several at once, else one a frame: that is what the laser waits for)
            count = NEW_A_FRAME if any(part not in drawn for part, _look in others) else 1
        for part, look in others[:count] + passing:
            was = drawn.get(part)
            now[part] = (look, self._place(part, look, height))
            places.append(now[part][1])
            if was is not None:
                places.append(was[1])
        shown = {part for part, _look in parts}
        places += [place for part, (_look, place) in drawn.items() if part not in shown]
        after = {part: now.get(part) or drawn[part] for part, _look in parts if part in now or part in drawn}

        def paint(painter, w, h):
            if whole:
                vr_paint.clear(painter, w, h)
                if under is not None:
                    painter.drawImage(0, lift, under)
                painter.setClipRegion(vr_paint.region_of(places, w, h))
                vr_paint.clear(painter, w, h)
            self._paint(painter, h, after)

        more = len(others) > count
        if not (whole or places):
            return more
        done = panel.paint(paint) if whole else panel.paint(paint, places)
        if done is False:
            self.drawn.pop(panel.name, None)
            return False
        self.drawn[panel.name] = after
        return more

    def _paint(self, painter, h, parts):
        """The parts {part: (how it looks, its place)} where the painter's clip lets something of them
        through (the arcs' centre: the middle of the picture's left edge)."""
        wanted = vr_paint.in_clip(painter)
        painter.save()
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
            s = core.PX_PER_M
            cy = h / 2.0
            c = _colours()
            for part, (look, place) in parts.items():
                if not wanted(place):
                    continue
                if part == POINTER:
                    _pointer(painter, _pointer_path(s, cy, look[1], look[2], look[0]), c)
                    continue
                if part == CAPTION:
                    _caption(painter, _caption_box(s, cy, self.palette.layout.tools.r0, look), look, c)
                    continue
                ring, slot = self._slot(part)
                if part[0] == "group":
                    fill = _alpha(c["accent"], 0.85) if look[0] else None
                    _sector(painter, s, cy, ring.r0, ring.r1, slot, c, look[0] or look[1], fill=fill,
                            base=c.get("header", c["chrome"]))
                    _arc_text(painter, s, cy, ring.mid, slot, slot.label, c["text"])
                    continue
                command, lit = self.command(part), look[0]
                _sector(painter, s, cy, ring.r0, ring.r1, slot, c, lit)
                _icon_at(painter, s, cy, ring.mid, slot.centre, command)
                if part[0] == "item":
                    _radial_text(painter, s, cy, ring.r1 + 0.004, slot.centre, command, c, lit)
        finally:
            painter.restore()

    def _paint_pin(self, painter, w, h):
        """The pin menu: its one button on the menus' ground (as the ≡ menu's)."""
        vr_paint.clear(painter, w, h)
        painter.save()
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
            s = w / float(self.pin_menu.width)
            c = _colours()
            painter.setPen(QtGui.QPen(c["line"], 1.5))
            painter.setBrush(_alpha(c.get("menu", c["chrome"]), 0.96))
            painter.drawRoundedRect(QtCore.QRectF(1, 1, w - 2, h - 2), 8, 8)
            for button in self.pin_menu.buttons:
                _menu_button(painter, s, button, c, button.action == self.pin_hover, None)
        finally:
            painter.restore()

    # -- tests --
    def pin_spot(self):
        """(panel, x_px, y_px) of the pin menu's button's middle (None, 0, 0 while it is shut)."""
        if self.pin_menu is None:
            return None, 0.0, 0.0
        x, y, w, h = self.pin_menu.buttons[0].rect
        return self.pin, (x + w / 2.0) * core.PX_PER_M, (y + h / 2.0) * core.PX_PER_M

    def spot(self, target):
        """(panel, x_px, y_px): where the laser has to point to hit target now."""
        slot = self.palette.slot(target)
        if target[0] == "tool":
            ring = self.palette.layout.tools
        elif target[0] == "group":
            ring = self.palette.layout.groups
        else:
            ring = self.palette.fans[target[1]]
        x, y = core.at(ring.mid, slot.centre)
        fanned = self.palette.fanned is not None
        panel = self.fan if fanned else self.base
        height = core.panel_size(self.palette.max_radius() if fanned else self.palette.layout.radius)[1]
        px, py = core.to_px(x, y, height)
        return panel, px, py

    def state(self, out):
        out["tab"] = self.tab_id
        if self.palette is None:
            return
        out["tools"] = [c.label for c in self.tools]
        out["groups"] = list(self.titles)
        out["enabled"] = {c.label: c.enabled for c in self.tools}
        fanned = self.palette.fanned
        out["fanned"] = self.titles[fanned] if fanned is not None else None
        out["fan"] = [c.label for c in self.items[fanned]] if fanned is not None else []
        out["fan_enabled"] = {c.label: c.enabled for c in self.items[fanned]} if fanned is not None else {}
        out["fan_gaps"] = len([s for s in self.palette.fan().slots if s.kind == "gap"]) if fanned is not None else 0
        out["highlight"] = self.palette.label(self.palette.highlight) if self.palette.highlight else None
        out["pointer"] = self.palette.pointer
        out["rings"] = (self.palette.layout.tools.r0, self.palette.layout.groups.r1)
        out["palette_shown"] = self.shown
        out["pin_menu"] = self.pin_menu.buttons[0].label if self.pin_menu is not None else None
        out["pin_for"] = self.pin_what[1] if self.pin_what is not None else None


def _sector_path(s, cy, r0, r1, lo, hi):
    import math

    path = QtGui.QPainterPath()
    outer = QtCore.QRectF(-r1 * s, cy - r1 * s, 2 * r1 * s, 2 * r1 * s)
    inner = QtCore.QRectF(-r0 * s, cy - r0 * s, 2 * r0 * s, 2 * r0 * s)
    a, b = math.degrees(lo), math.degrees(hi)
    path.arcMoveTo(outer, a)
    path.arcTo(outer, a, b - a)
    path.arcTo(inner, b, a - b)
    path.closeSubpath()
    return path


def _sector(painter, s, cy, r0, r1, slot, c, lit, fill=None, base=None):
    """One slot of a ring: a piece of the half circle, with a hair of space round it. Lit (the
    highlight): filled with the accent and outlined thick, to be seen at a glance."""
    pad = 0.0012 / max((r0 + r1) / 2.0, 1e-3)  # (radians: about 1.2 mm)
    path = _sector_path(s, cy, r0 + 0.001, r1 - 0.001, slot.lo + pad, slot.hi - pad)
    if fill is not None:
        brush = _alpha(fill, 0.94)
    elif lit:
        brush = _mix(c["hover"], c["accent"], 0.45)
    else:
        brush = _alpha(base or c["chrome"], 0.94)
    painter.setBrush(brush)
    painter.setPen(QtGui.QPen(c["accent"] if lit else c["line"], 3.5 if lit else 1.0))
    painter.drawPath(path)


def _mix(a, b, t):
    """The colour t of the way from a to b (opaque)."""
    a, b = QtGui.QColor(a), QtGui.QColor(b)
    return QtGui.QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                        int(a.blue() + (b.blue() - a.blue()) * t))


def _pointer_path(s, cy, ring_r0, inside_r, angle):
    """Where the stick points: a small triangle just inside the ring it walks, its tip at the
    ring (Luca: "There has to be some sort of indication where the thumbstick is pointing")."""
    import math

    tip = ring_r0 - 0.0015
    length = min(core.POINTER_M, max(tip - inside_r - 0.001, 0.004))
    base = tip - length
    half = length * 0.5
    dx, dy = math.cos(angle), math.sin(angle)
    nx, ny = -dy, dx

    def point(r, side):
        x, y = r * dx + side * nx, r * dy + side * ny
        return QtCore.QPointF(x * s, cy - y * s)

    path = QtGui.QPainterPath()
    path.moveTo(point(tip, 0.0))
    path.lineTo(point(base, half))
    path.lineTo(point(base, -half))
    path.closeSubpath()
    return path


def _pointer(painter, path, c):
    painter.save()
    painter.setBrush(c["accent"])
    painter.setPen(QtGui.QPen(c.get("text", QtGui.QColor("#ffffff")), 1.5))
    painter.drawPath(path)
    painter.restore()


def _icon_at(painter, s, cy, radius, angle, command):
    x, y = core.at(radius, angle)
    size = core.ICON_M * s
    rect = QtCore.QRectF(x * s - size / 2.0, cy - y * s - size / 2.0, size, size)
    icon = _icon(command.entry.get("icon"))
    mode = QtGui.QIcon.Normal if command.enabled else QtGui.QIcon.Disabled
    painter.save()
    if not command.enabled:
        painter.setOpacity(0.5)
    icon.paint(painter, rect.toRect(), QtCore.Qt.AlignCenter, mode)
    painter.restore()
    if command.checked:
        painter.save()
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(_own("#3fa9f5"))
        painter.drawEllipse(QtCore.QPointF(rect.right(), rect.top()), size * 0.14, size * 0.14)
        painter.restore()


def _arc_text(painter, s, cy, radius, slot, text, colour):
    """A group's name along its stretch of the ring, readable: on the upper half the letters
    stand outwards and run clockwise; on the lower half they stand inwards and run the other
    way, so the name never reads upside down."""
    import math

    font = _font(core.TITLE_PX, bold=True)
    metrics = QtGui.QFontMetricsF(font)
    room = (slot.hi - slot.lo) * radius * s - 6
    text = metrics.elidedText(text, QtCore.Qt.ElideRight, max(room, 1.0))
    width = metrics.horizontalAdvance(text)
    r = radius * s
    upper = slot.centre >= 0
    sign = -1.0 if upper else 1.0  # angle change as the text runs on
    angle = slot.centre - sign * (width / 2.0) / r
    shift = (metrics.ascent() - metrics.descent()) / 2.0
    painter.save()
    painter.setFont(font)
    painter.setPen(colour)
    for char in text:
        advance = metrics.horizontalAdvance(char)
        middle = angle + sign * (advance / 2.0) / r
        x, y = r * math.cos(middle), cy - r * math.sin(middle)
        painter.save()
        painter.translate(x, y)
        painter.rotate(90.0 - math.degrees(middle) if upper else -90.0 - math.degrees(middle))
        painter.drawText(QtCore.QPointF(-advance / 2.0, shift), char)
        painter.restore()
        angle += sign * advance / r
    painter.restore()


FIT_LEAST = 0.8  # a name too long for its button is written this much smaller at most, then cut


def _fitted(painter, text, width):
    """`text` as it fits in `width` pixels: with the painter's font a little smaller when that is
    enough ("SHEET METAL" of the ≡ menu, bold while it is on, was cut to "SHEET MET..."), else cut."""
    font = painter.font()
    needed = QtGui.QFontMetricsF(font).horizontalAdvance(text)
    if needed > width > 0:
        font.setPixelSize(max(int(font.pixelSize() * max(width / needed, FIT_LEAST)), 1))
        painter.setFont(font)
    return QtGui.QFontMetricsF(font).elidedText(text, QtCore.Qt.ElideRight, width)


def _name_lines(metrics, name, width):
    """A tool's name in one line, or in the two most even ones when it is wider than `width`
    ("Axis Through Two / Planes": cut to one line it read as "Axis Through Two / Points" did);
    a line still too wide is cut."""
    lines = [name]
    words = name.split(" ")
    if metrics.horizontalAdvance(name) > width and len(words) > 1:
        pairs = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
        lines = min(pairs, key=lambda pair: max(metrics.horizontalAdvance(line) for line in pair))
    return [metrics.elidedText(line, QtCore.Qt.ElideRight, width) for line in lines]


_LABELS = {}  # (_radial_label: as many as there are tools, in one or two fonts)


def _radial_label(s, command, lit):
    """A fanned-out tool's name: (its font, the metrics, its lines, the step between them, its box round
    the spot it is written from, before it is turned)."""
    font = _font(core.SMALL_TEXT_PX, bold=lit)
    key = (command.label, font.key(), s)
    found = _LABELS.get(key)
    if found is None:
        metrics = QtGui.QFontMetricsF(font)
        lines = _name_lines(metrics, command.label, core.FAN_LABEL_M * s - 8)
        step = metrics.height() * 0.95
        tall = metrics.height() + step * (len(lines) - 1) + 4
        box = QtCore.QRectF(-2, -tall / 2.0, max(metrics.horizontalAdvance(line) for line in lines) + 10, tall)
        found = _LABELS[key] = (font, metrics, lines, step, box)
    return found


def _radial_region(s, cy, radius, angle, command, lit):
    """The pixels its name lies in (_radial_text), a little more."""
    import math

    turned = QtGui.QTransform()
    turned.translate(radius * s * math.cos(angle), cy - radius * s * math.sin(angle))
    turned.rotate(-math.degrees(angle))
    box = _radial_label(s, command, lit)[4].adjusted(-2, -2, 2, 2)
    return QtGui.QRegion(turned.map(QtGui.QPolygonF(box)).toPolygon())


def _radial_text(painter, s, cy, radius, angle, command, c, lit):
    """A fanned-out tool's name, written outwards from its icon (a long one in two lines)."""
    import math

    font, metrics, lines, step, box = _radial_label(s, command, lit)
    painter.save()
    painter.translate(radius * s * math.cos(angle), cy - radius * s * math.sin(angle))
    painter.rotate(-math.degrees(angle))
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(_alpha(c["hover"] if lit else c["chrome"], 0.85))
    painter.drawRoundedRect(box, 4, 4)
    painter.setFont(font)
    painter.setPen(c["text"] if command.enabled else c.get("disabled", c["text_dim"]))
    for i, line in enumerate(lines):
        painter.drawText(QtCore.QPointF(3, box.top() + 2 + metrics.ascent() + step * i), line)
    painter.restore()


def _caption_box(s, cy, inner_radius, text):
    """(the rectangle the name is written in, its box round it, the font, the flags), None: no room."""
    left = 0.035 * s
    right = (inner_radius - 0.008) * s
    if right - left < 40:
        return None
    rect = QtCore.QRectF(left, cy - 0.03 * s, right - left, 0.06 * s)
    font = _font(core.TEXT_PX + 2, bold=True)
    flags = _flags(QtCore.Qt.AlignCenter, QtCore.Qt.TextWordWrap)
    return rect, QtGui.QFontMetricsF(font).boundingRect(rect, flags, text).adjusted(-8, -5, 8, 5), font, flags


def _caption(painter, box, text, c):
    """The highlighted thing's name in the hole of the arcs, right of the controller."""
    if box is None:
        return
    rect, bound, font, flags = box
    painter.save()
    painter.setFont(font)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(_alpha(c["chrome"], 0.9))
    painter.drawRoundedRect(bound, 6, 6)
    painter.setPen(c["text"])
    painter.drawText(rect, flags, text)
    painter.restore()


# -- the ≡ menu ----------------------------------------------------------------------------------


class MenuUI:
    def __init__(self, owner):
        self.owner = owner
        self.shown = False
        self.panel = None
        self.panel_size = None
        self.model = None  # vr_menus_core.Menu (FileMenu on the File and Recent pages, ViewMenu on the View page,
        # VrMenu on the VR page, MessagesMenu on the Messages page)
        self.page = "main"  # or "file": the desktop's File menu; "recent": Home's recent designs; "view": its
        # navigation bar; "vr": the VR page; "messages"
        self.messages_scroll = 0  # the Messages page's first line shown
        self.file_entries = None  # the File page's _Command per entry (None: a separator)
        self.recent = []  # the Recent page's rows: (name, path, found)
        self.recent_data = None  # what the Recent page shows (read when it opens)
        self.doc_tabs = []  # the document rows' tab indices (the Quest lists only tabs VR can show)
        self.view_path = ()  # the View page: the navigation bar's sub-menus opened (vr_menus_core.ViewMenu)
        self.view_commands = None  # the View page's _Command per entry, by its place in the bar
        self.view_available = None  # the commands Fission 180 has (registry), when the page opened
        self.data = None  # what the model was made from
        self.icons = []  # the document tabs' icons
        self.hover = None
        self.pressed = None
        self.scroll = 0
        self.doc_rows = core.MIN_DOC_ROWS
        self.frame = core.PALETTE_FRAME  # fixed in the left controller's space
        self.style = "as_is"  # the draw style VR chose last (FreeCAD has no getter for it)
        self.settings = None  # vr_menus_core.Settings over ctx.settings (vr_settings)
        self.focus = None  # the VR page's slider the stick nudges (the laser's last), or None
        self.dragging = None  # the slider the laser + trigger drags, or None
        self.nudger = core.Nudger()
        self.unapplied = False  # a colour set that VR has not read yet (a drag going on)
        self.applied_at = None
        self.read_at = 0.0
        self.painted_at = None
        self.dirty = True  # anything on it may have changed: painted again as a whole
        self.touched = []  # only these places changed (QRectF: the button the laser left and the one it is on)

    def destroy(self):
        self._drop_panel()
        self.shown = False

    def _drop_panel(self):
        if self.panel is not None:
            _safely("menu", self.panel.destroy)
        self.panel = None
        self.panel_size = None

    # -- what the menu shows --
    def _read(self, ctx):
        """Everything the menu shows, read from the desktop now."""
        if self.page == "file":
            return self._read_file(), []
        if self.page == "recent":
            return self._read_recent(), []
        if self.page == "view":
            return self._read_view(), []
        if self.page == "vr":
            return self._read_vr(ctx), []
        if self.page == "messages":
            return self._read_messages(), []
        from . import doc_tabs, ribbon_ui

        ribbon = _ribbon()
        docs, icons, current = [], [], -1
        self.doc_tabs = []
        tabs_widget = getattr(ribbon, "doc_tabs", None) if ribbon is not None else None
        try:
            if tabs_widget is not None:
                entries, current = tabs_widget.entries()
            else:
                bar = doc_tabs.mdi_tabs()
                names = doc_tabs.shown_names([bar.tabText(i) for i in range(bar.count())]) if bar else []
                entries = [(name, bar.tabIcon(i)) for i, name in enumerate(names)]
                current = bar.currentIndex() if bar else -1
            self.doc_tabs = list(range(len(entries)))
            if LEAVE_OUT is not None:  # (the Quest: only the tabs VR can show, the designs' 3D views)
                self.doc_tabs = _shown_tabs([text for text, _icon in entries])
                current = self.doc_tabs.index(current) if current in self.doc_tabs else -1
            docs = [entries[i][0] for i in self.doc_tabs]
            icons = [entries[i][1] for i in self.doc_tabs]
        except Exception as exc:
            _warn_once("document tabs", exc)
        workspace = "design"
        try:
            from . import workspace_switch

            workspace = workspace_switch.current()
        except Exception as exc:
            _warn_once("workspace", exc)
        tabs, tab = [], None
        if ribbon is not None:
            tab = _safely("tabs", ribbon.current_tab)
            buttons = getattr(ribbon, "tab_buttons", {})
            tabs = [(t["id"], t["title"]) for t in cfg.TABS if t["id"] in buttons and not buttons[t["id"]].isHidden()]
        else:
            tabs = [(t["id"], t["title"]) for t in cfg.TABS if not t.get("contextual")]
        workspaces = tuple(ribbon_ui.WORKSPACES)
        note = ""
        if LEAVE_OUT is not None:  # (the Quest: what its first version leaves out, and one line)
            tabs = [(t, title) for t, title in tabs if not LEAVE_OUT.left_out_tab(t)]
            workspaces = tuple((w, label) for w, label in workspaces if not LEAVE_OUT.left_out_workspace(w))
            note = LEAVE_OUT.ON_THE_PC
        hologram = False
        try:
            from . import neon_view

            hologram = bool(neon_view.hologram())
        except Exception as exc:
            _warn_once("hologram", exc)
        settings = self._settings(ctx)
        key = settings.rgb() if settings.keying() else None
        passthrough = settings.passthrough_offer(_passthrough_available(ctx))
        self._report(settings)
        data = (tuple(docs), current, workspaces, workspace, tuple(tabs), tab, hologram, self.style, key, tuple(QUICK),
                note, bool(_safely("the AI panel", _ai_shown)), passthrough)
        return data, icons

    def _settings(self, ctx):
        """VR's settings (core.Settings over ctx.settings, the vr_settings module)."""
        module = getattr(ctx, "settings", None)
        if module is None:
            from . import vr_settings as module
        if self.settings is None or self.settings.module is not module:
            self.settings = core.Settings(module)
        return self.settings

    def _report(self, settings):
        """What failed in VR's settings, once each (the page works on with what it keeps)."""
        while settings.errors:
            _warn_once("VR settings", settings.errors.pop(0))

    def _read_vr(self, ctx):
        """The VR page: passthrough (where the headset can show the real room), the green screen,
        the skybox, smoothing (vr_settings), and the warning when the look uses a colour near the
        key."""
        st = self._settings(ctx)
        rgb, keying = st.rgb(), st.keying()
        warning = core.warning_text(_key_conflicts(rgb)) if keying else ""
        data = ("vr", rgb, keying, st.skybox(), st.smoothing(), tuple(st.skyboxes()), tuple(st.smoothings()),
                warning, self.focus, st.controller_size(), st.controller_fit(),
                st.passthrough_offer(_passthrough_available(ctx)),
                st.keep_moving() if getattr(ctx, "can_keep_moving", False) else None)
        self._report(st)
        return data

    def _read_messages(self):
        """The Messages page: what VR's message line said and Fission's report lines, newest
        first (vr_messages.history)."""
        from . import vr_messages

        return ("messages", tuple(vr_messages.history()))

    def _read_file(self):
        """The File page: the desktop's File menu (what the quick-access Menu button's File holds,
        ribbon_ui._fill_file_menu), each entry resolved and greyed as it is there."""
        if self.file_entries is None:
            from . import registry

            available = registry.available_commands()
            entries = cfg.FILE_MENU
            if LEAVE_OUT is not None:  # (the Quest: New Drawing... are not offered)
                entries = LEAVE_OUT.keep_items(entries, cfg.SEP)
            self.file_entries = [None if e is cfg.SEP else _Command(e, available) for e in entries]
        out = []
        for command in self.file_entries:
            if command is None:
                out.append(None)
                continue
            command.refresh(False)  # (the desktop's File menu: available and able to run now)
            out.append((command.label, command.enabled))
        return ("file", tuple(out), LEAVE_OUT.ON_THE_PC if LEAVE_OUT is not None else "")

    def _read_recent(self):
        """The Recent page: Home's recent designs (pinned first, then newest first), a design
        not found greyed. Read once each time the page opens (not every REFRESH_S: each row
        looks at its file)."""
        if self.recent_data is None:
            import os

            from . import home_core, home_ui

            places = home_ui.places()
            entries = home_core.ordered(home_ui.load_state())
            rows = _shell_core().recent_rows(entries, lambda e: home_core.resolve(e, places), os.path.isfile)
            self.recent = rows
            self.recent_data = ("recent", tuple((name, found) for name, _path, found in rows))
        return self.recent_data

    def _file_command(self, index):
        """The File page's index-th entry (separators not counted), or None."""
        entries = [c for c in self.file_entries or [] if c is not None]
        return entries[index] if 0 <= index < len(entries) else None

    def _read_view(self):
        """The View page: the desktop's navigation bar (ribbon_config.NAV_BAR, what navbar_ui.NavBar
        is built from), each entry resolved, greyed and ticked as the bar shows it: its own buttons
        greyed only when the command is not in Fission 180, the entries of its drop-downs as
        ribbon_ui.build_menu greys and ticks them when they open."""
        if self.view_commands is None:
            from . import registry

            self.view_commands = {}
            self.view_available = registry.available_commands()
        busy = _busy()

        def read(entry, path):
            command = self._view_command(path, entry)
            command.refresh(busy)
            if len(path) == 1:  # (a button of the bar itself: navbar_ui.NavBar)
                command.enabled = bool(command.resolved)
            return command.enabled, command.checked

        return ("view", self.view_path, core.nav_entries(
            cfg.NAV_BAR, read, left_out=LEAVE_OUT_VIEW.left_out_entry if LEAVE_OUT_VIEW is not None else None))

    def _view_command(self, path, entry=None):
        """The View page's _Command for the bar's entry at path (made when first asked), or None."""
        commands = self.view_commands if self.view_commands is not None else {}
        command = commands.get(path)
        if command is None:
            entry = entry if entry is not None else _nav_entry(path)
            if entry is None or "submenu" in entry:
                return None
            available = self.view_available
            if available is None:
                from . import registry

                available = self.view_available = registry.available_commands()
            command = commands[path] = _Command(entry, available)
        return command

    def _turn(self, page):
        """The ≡ menu shows its main page, its File page or its VR page (from the next frame on)."""
        self._flush()
        self.page = page
        self.hover = self.pressed = None
        self.focus = self.dragging = None
        self.nudger.reset()
        self.data = None
        if page == "file":
            self.file_entries = None  # (resolved afresh each time it opens)
        if page == "messages":
            self.messages_scroll = 0  # (the newest first)
        if page == "recent":
            self.recent_data = None  # (read afresh each time it opens)
        if page == "view":
            self.view_path = ()
            self.view_commands = None  # (resolved afresh each time it opens)
        self.read_at = 0.0
        self.dirty = True

    def back(self):
        """The left trigger (it backs out): on the File, Recent, VR or Messages page, back to the
        ≡ menu, which stays open (True); on the View page one page up (vr_menus_core.view_back); on
        the main page False (the menu closes)."""
        if not self.shown or self.page not in ("file", "recent", "vr", "messages", "view"):
            return False
        self._back()
        _buzz(self.owner.ctx, 0.3)
        return True

    def _back(self):
        """Back (the button or the left trigger): one View page up, else the ≡ menu."""
        if self.page == "view":
            page, path = core.view_back(self.view_path)
            if page == "view":
                self._open_view(path)
                return
        self._turn("main")

    def _open_view(self, path):
        """The View page at path (a sub-menu of the navigation bar opened as a page)."""
        self.view_path = tuple(path)
        self.hover = self.pressed = None
        self.data = None
        self.read_at = 0.0
        self.dirty = True

    def _remodel(self, ctx, force=False, read=None):
        """The menu's buttons again when anything they show changed (or force). More documents
        than it has rows for: more rows (up to MAX_DOC_ROWS, then the wheel scrolls them); the
        document in front is always among the rows shown."""
        data, icons = read or self._read(ctx)
        if data == self.data and self.model is not None and not force:
            return False
        if self.page == "file":
            self.data, self.icons = data, icons
            self.model = core.FileMenu(data[1], note=data[2])
            self.dirty = True
            return True
        if self.page == "recent":
            self.data, self.icons = data, icons
            self.model = core.FileMenu(data[1], title=core.RECENT.upper(), action="recent",
                                       note="" if data[1] else _shell_core().NO_RECENT)
            self.dirty = True
            return True
        if self.page == "messages":
            self.data, self.icons = data, icons
            self.model = core.MessagesMenu(data[1], scroll=self.messages_scroll)
            self.messages_scroll = self.model.scroll
            self.dirty = True
            return True
        if self.page == "view":
            self.data, self.icons = data, icons
            self.model = core.ViewMenu(data[2], data[1])
            self.view_path = self.model.path  # (a place that is gone: the top)
            self.dirty = True
            return True
        if self.page == "vr":
            self.data, self.icons = data, icons
            _vr, rgb, keying, skybox, smoothing, skyboxes, smoothings, warning, focus, size, fit, passthrough, keep = data
            self.model = core.VrMenu(rgb, keying, skybox, smoothing, skyboxes, smoothings, warning, focus, size, fit,
                                     passthrough=passthrough, keep_moving=keep)
            self.dirty = True
            return True
        before = self.data
        self.data, self.icons = data, icons
        docs, current, workspaces, workspace, tabs, tab, hologram, style, key, quick, note, ai, passthrough = data
        self.doc_rows = max(self.doc_rows, core.doc_rows_for(len(docs)))
        if before is None or before[1] != current or before[0] != docs:
            if 0 <= current < self.scroll or current >= self.scroll + self.doc_rows:
                self.scroll = max(0, current - self.doc_rows + 1) if current >= self.scroll else current
        self.model = core.Menu(docs, current, workspaces, workspace, tabs, tab, hologram=hologram, style=style,
                               key=key, doc_rows=self.doc_rows, scroll=self.scroll, quick=quick, note=note,
                               ai=ai, passthrough=passthrough)
        self.scroll = self.model.scroll
        self.dirty = True
        return True

    def _fit_panel(self, ctx):
        """A panel of the model's size (a new one when the size changed: more documents)."""
        size = (self.model.width, self.model.height)
        if self.panel is not None and self.panel_size == size:
            return
        self._drop_panel()
        self.panel = _panels().Panel(MENU, size[0], size[1], ctx.room.left, core.PX_PER_M, tile_px=TILE_PX)
        self.panel_size = size
        self.panel.on_hover = lambda x, y: _safely("menu", self._hover, x, y)
        self.panel.on_press = lambda b, x, y: _safely("menu", self._press, b, x, y)
        self.panel.on_release = lambda b, x, y: _safely("menu", self._release, b, x, y)
        self.panel.on_leave = lambda: _safely("menu", self._leave)
        self.panel.on_wheel = lambda steps: _safely("menu", self._wheel, steps)
        self.panel.set_pose(core.menu_pose(self.frame, size[0], size[1]))
        self.panel.visible = self.shown
        self.dirty = True
        self.painted_at = None  # (a new panel: painted at once)

    # -- every frame --
    def update(self, ctx, want):
        if want and not self.shown:
            self._open(ctx)
        elif not want and self.shown:
            self._hide()
        if not self.shown:
            return
        if self.page == "vr":
            self._stick(ctx)
        now = time.monotonic()
        if now - self.read_at > REFRESH_S:
            self.read_at = now
            if self._remodel(ctx):
                self._fit_panel(ctx)
        self._paint_now(_now(ctx))

    def _paint_now(self, now):
        """Painted again when anything on it changed, at most every PAINT_EVERY_S (a slider being
        dragged changes it every frame; the picture is a few milliseconds)."""
        if not (self.dirty or self.touched) or self.panel is None:
            return
        if self.painted_at is not None and 0.0 <= now - self.painted_at < PAINT_EVERY_S:
            return
        places = None if self.dirty else self.touched
        self.dirty, self.touched = False, []
        self.painted_at = now
        self.panel.paint(self._paint, places)

    def _stick(self, ctx):
        """The VR page: the left stick left / right nudges the slider the laser last touched."""
        hand = _left_hand(ctx)
        if self.focus is None or hand is None or getattr(hand, "source", None) != "controller":
            self.nudger.reset()
            return
        steps = self.nudger.update(hand.stick[0], _now(ctx))
        if steps:
            rgb = self._settings(ctx).rgb()
            self._set_rgb(core.nudge(rgb, self.focus, steps))
            _buzz(ctx, 0.12, 0.01)

    def _open(self, ctx):
        self.scroll = 0
        self.page = "main"
        self.hover = self.pressed = None
        self.focus = self.dragging = None
        self.nudger.reset()
        self.frame = core.PALETTE_FRAME  # (where it is on the controller: never turned to the head)
        data, icons = self._read(ctx)
        self.data = None
        self.doc_rows = core.doc_rows_for(len(data[0]))
        self._remodel(ctx, force=True, read=(data, icons))
        self._fit_panel(ctx)
        self.panel.set_pose(core.menu_pose(self.frame, self.model.width, self.model.height))
        self.panel.visible = True
        self.shown = True
        self.read_at = time.monotonic()
        self.dirty = True
        self.painted_at = None

    def _hide(self):
        self._flush()
        self.shown = False
        self.hover = self.pressed = None
        self.focus = self.dragging = None
        if self.panel is not None:
            self.panel.visible = False

    # -- the laser --
    def _button(self, x, y):
        if self.model is None:
            return None
        return self.model.hit(x / float(core.PX_PER_M), y / float(core.PX_PER_M))

    def _hover(self, x, y):
        if self.dragging is not None:  # (the trigger held on a slider: it follows the laser)
            self._drag(x)
            return
        button = self._button(x, y)
        action = button.action if button is not None else None
        self._light(action)
        if button is not None and button.kind == "slider":
            self._focus(button.action[1])

    def _light(self, action):
        """The button the laser is on (None: none): it and the one before are painted again."""
        if action == self.hover:
            return
        for button in self.model.buttons if self.model is not None else ():
            if button.action in (self.hover, action):
                self.touched.append(self._button_box(button).adjusted(-3, -3, 3, 3))
        self.hover = action

    def _button_box(self, button):
        x, y, w, h = button.rect
        s = core.PX_PER_M
        return QtCore.QRectF(x * s, y * s, w * s, h * s)

    def _leave(self):
        self._light(None)
        self.pressed = None
        self.dragging = None

    def _press(self, button, x, y):
        if _is_left(button):
            hit = self._button(x, y)
            self.pressed = hit.action if hit is not None else None
            if hit is not None and hit.kind == "slider":
                self._focus(hit.action[1])
                self.dragging = hit.action[1]
                self._drag(x)

    def _release(self, button, x, y):
        if not _is_left(button):
            return
        if self.dragging is not None:
            self._drag(x)
            self.dragging = self.pressed = None
            self._flush()
            return
        hit = self._button(x, y)
        pressed, self.pressed = self.pressed, None
        if hit is not None and hit.action == pressed:
            self.do(hit.action)

    # -- the VR page's sliders --
    def _focus(self, channel):
        """The slider the stick nudges (lit on the page)."""
        if channel != self.focus:
            self.focus = channel
            self.nudger.reset()
            self._remodel(self.owner.ctx, force=True)

    def _drag(self, x):
        """The dragged slider's value where the laser is (x: pixels of the panel)."""
        if self.model is None or self.dragging is None or self.page != "vr":
            return
        button = self.model.find(("rgb", self.dragging))
        if button is None:
            return
        rgb = list(self._settings(self.owner.ctx).rgb())
        rgb[self.dragging] = core.slider_value(button, x / float(core.PX_PER_M))
        self._set_rgb(tuple(rgb), dragging=True)

    def _set_rgb(self, rgb, dragging=False):
        """A new green-screen colour: into vr_settings, VR reads it again (while a slider is
        dragged at most every APPLY_EVERY_S, and once more when it is let go); the page follows."""
        ctx = self.owner.ctx
        settings = self._settings(ctx)
        if core.clean_rgb(rgb) != settings.rgb():
            settings.set_rgb(rgb)
            self.unapplied = True
            self._remodel(ctx, force=True)
        due = self.applied_at is None or not (0.0 <= _now(ctx) - self.applied_at < APPLY_EVERY_S)
        if self.unapplied and (not dragging or due):
            self._flush()
        self._report(settings)

    def _flush(self):
        """VR reads its settings again if a colour was set that it has not read yet."""
        if not self.unapplied:
            return
        ctx = self.owner.ctx
        self.unapplied = False
        self.applied_at = _now(ctx)
        settings = self._settings(ctx)
        settings.apply(ctx)
        self._report(settings)

    def _wheel(self, steps):
        if self.model is None or not self.model.scroll_limit:
            return
        if self.page == "messages":  # (the stick pushed away: towards the newest, at the top)
            self.messages_scroll = min(max(self.messages_scroll - int(steps) * core.SCROLL_LINES, 0),
                                       self.model.scroll_limit)
        else:
            self.scroll = min(max(self.scroll - int(steps), 0), self.model.scroll_limit)
        self._remodel(self.owner.ctx, force=True)

    # -- what a button does --
    def do(self, action):
        """Runs a button's action (the desktop's own code; anything that may open a dialog runs
        right after the VR frame)."""
        ctx = self.owner.ctx
        kind = action[0]
        command = None
        recent = None
        if kind == "file":
            command = self._file_command(action[1])
            if command is None:
                return
            command.refresh(False)
            if not command.enabled:  # (greyed, as on the desktop)
                self.dirty = True
                _refuse(ctx, command)
                return
        if kind == "recent":
            recent = self.recent[action[1]] if 0 <= action[1] < len(self.recent) else None
            if recent is None or not recent[2]:  # (not found: greyed)
                self.dirty = True
                _buzz(ctx, 0.1, 0.03)
                if recent is not None:
                    from . import commands

                    commands.tell("%s is not there any more: use Open to look for it." % recent[0])
                return
        if kind == "nav":
            command = self._view_command(action[1])
            if command is None:
                return
            command.refresh(_busy())
            if len(action[1]) == 1:  # (a button of the bar itself)
                command.enabled = bool(command.resolved)
            if not command.enabled:  # (greyed, as on the desktop's bar)
                self.dirty = True
                _refuse(ctx, command)
                return
        _buzz(ctx, 0.35)
        log("VR menus: %s" % (" ".join(str(a) for a in action),))
        if kind == "doc":
            _later("document tab", _switch_document, self._tab_of(action[1]))
        elif kind == "doc_close":
            _later("close the document", _close_document, self._tab_of(action[1]))
        elif kind == "quick":
            _later(action[1], _quick, action[1])
        elif kind == "file_menu":
            self._turn("file")
        elif kind == "recent_page":
            self._turn("recent")
        elif kind == "recent":
            _later("open a recent design", _open_recent, recent[1])
            self._turn("main")
        elif kind == "vr_page":
            self._turn("vr")
        elif kind == "messages_page":
            self._turn("messages")
        elif kind == "back":
            self._back()
        elif kind == "view_page":
            self._turn("view")
        elif kind == "nav_open":
            self._open_view(action[1])
        elif kind == "nav":
            # exactly what the bar's button or drop-down runs; the page stays (the tick follows)
            _later(command.label, command.run)
        elif kind == "file":
            _later(command.label, command.run)  # (exactly what the desktop's File menu runs)
            self._turn("main")
        elif kind == "workspace":
            from . import ribbon_ui

            _later("workspace", ribbon_ui.switch_workspace, action[1])
        elif kind == "tab":
            _later("toolbar tab", _choose_tab, action[1])
        elif kind == "reset":
            _safely("reset", ctx.reset_world)
        elif kind == "close_vr":
            _later("close VR", ctx.close_vr)
        elif kind == "hologram":
            from . import view_ui

            _later("Hologram", view_ui.toggle_hologram)
        elif kind == "style":
            self.style = action[1]
            _later("draw style", _draw_style, action[1])
        elif kind == "ai_panel":
            from . import vr_ai

            _later("the AI panel", vr_ai.toggle)  # (what UTILITIES > AI does; VR shows it: vr_ai)
        elif kind in ("keying", "passthrough", "preset", "skybox", "smoothing", "keep_moving", "controller_size",
                      "controller_fit"):
            self._setting(ctx, action)
        self.read_at = 0.0  # (read again at the next frame)
        self.dirty = True

    def _tab_of(self, row):
        """The document tab (its index on the tab bar) of a document row."""
        return self.doc_tabs[row] if 0 <= row < len(self.doc_tabs) else row

    def _setting(self, ctx, action):
        """A VR page's button: into vr_settings, then VR reads its settings again."""
        settings = self._settings(ctx)
        kind = action[0]
        if kind == "preset":
            colour = dict((name, rgb) for name, _label, rgb in core.KEY_PRESETS).get(action[1])
            if colour is not None:
                settings.set_rgb(colour)
                if not settings.keying():  # (a key colour chosen: it is keyed)
                    settings.set_keying(True)
        elif kind == "keying":
            settings.set_keying(not settings.keying())
        elif kind == "passthrough":  # (on turns keying off: Settings.set_passthrough)
            settings.set_passthrough(not settings.passthrough_offer(_passthrough_available(ctx)))
        elif kind == "skybox":
            settings.set_skybox(action[1])
        elif kind == "smoothing":
            settings.set_smoothing(action[1])
        elif kind == "keep_moving":
            settings.set_keep_moving(not settings.keep_moving())
        elif kind == "controller_size":
            settings.set_controller_size(action[1])
        elif kind == "controller_fit":
            settings.set_controller_fit(core.vr_settings_core.nudge_fit(settings.controller_fit(), action[1], action[2]))
        settings.apply(ctx)
        self._report(settings)
        self._remodel(ctx, force=True)

    # -- painting --
    def _paint(self, painter, w, h):
        vr_paint.clear(painter, w, h)
        painter.save()
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
            s = w / float(self.model.width)
            wanted = vr_paint.in_clip(painter)
            c = _colours()
            painter.setPen(QtGui.QPen(c["line"], 1.5))
            painter.setBrush(_alpha(c.get("menu", c["chrome"]), 0.96))
            painter.drawRoundedRect(QtCore.QRectF(1, 1, w - 2, h - 2), 12, 12)
            painter.setFont(_font(core.SMALL_TEXT_PX, bold=True))
            painter.setPen(c["text_dim"])
            for (x, y, bw, bh), text in self.model.headers:
                painter.drawText(QtCore.QRectF(x * s + 4, y * s, bw * s - 4, bh * s),
                                 QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
            painter.setFont(_font(core.SMALL_TEXT_PX))
            for (x, y, bw, bh), text in getattr(self.model, "notes", ()):  # (dim lines: the Quest's "on the PC")
                painter.drawText(QtCore.QRectF(x * s + 4, y * s, bw * s - 4, bh * s),
                                 QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
            for button in self.model.buttons:
                if wanted(self._button_box(button).adjusted(-3, -3, 3, 3)):
                    _menu_button(painter, s, button, c, button.action == self.hover, self._icon_for(button))
            if self.model.scroll_limit and isinstance(self.model, core.Menu):
                _scroll_marks(painter, s, self.model, c)
            if isinstance(self.model, core.VrMenu):
                _vr_page_extras(painter, s, self.model, c)
            if isinstance(self.model, core.MessagesMenu):
                _messages_page_extras(painter, s, self.model, c)
        finally:
            painter.restore()

    def _icon_for(self, button):
        kind = button.action[0]
        if kind == "doc":
            i = button.action[1]
            return self.icons[i] if 0 <= i < len(self.icons) else None
        if kind == "file_menu":
            return _icon("document")  # (the icon of the desktop's File menu)
        if kind == "recent_page":
            return _icon("recent")
        if kind == "recent":
            return _icon("document")
        if kind == "quick":
            entry = _quick_entry(button.action[1])
            return _icon(entry.get("icon")) if entry else None
        if kind == "file":
            command = self._file_command(button.action[1])
            return _icon(command.entry.get("icon")) if command is not None else None
        if kind == "view_page":
            return _icon("nav_display")  # (the icon of the bar's Display Settings)
        if kind in ("nav", "nav_open"):
            entry = _nav_entry(button.action[1])
            return _icon(entry.get("icon")) if entry is not None and entry.get("icon") else None
        return None

    # -- tests --
    def spot(self, action):
        """(panel, x_px, y_px) of a button's middle."""
        button = self.model.find(action)
        x, y, w, h = button.rect
        return self.panel, (x + w / 2.0) * core.PX_PER_M, (y + h / 2.0) * core.PX_PER_M

    def state(self, out):
        if self.model is None:
            return
        out["menu"] = [(b.action, b.label, b.checked) for b in self.model.buttons]
        out["menu_shown"] = self.shown
        out["menu_page"] = self.page
        out["menu_notes"] = [text for _rect, text in getattr(self.model, "notes", ())]
        if self.page == "file":
            out["file_enabled"] = {b.label: b.enabled for b in self.model.buttons if b.kind == "file"}
        if isinstance(self.model, core.MessagesMenu):
            out["messages"] = [(stamp, text, kind) for _rect, stamp, text, kind in self.model.lines]
        if self.page == "recent":
            out["recent"] = [(name, path, found) for name, path, found in self.recent]
        if isinstance(self.model, core.ViewMenu) and self.data is not None:
            out["view"] = {
                "path": self.model.path,
                "title": self.model.title,
                "inline": self.model.inline,
                "entries": _nav_shown(self.data[2]),  # {labels' path: (enabled, checked)}, every page's
            }
        if isinstance(self.model, core.VrMenu):
            model = self.model
            checked = lambda kind: next((b.action[1] for b in model.buttons  # noqa: E731
                                         if b.action[0] == kind and b.checked), None)
            out["vr"] = {
                "rgb": model.rgb,
                "keying": model.keying,
                "passthrough": model.passthrough,
                "numbers": [text for _rect, text in model.numbers],
                "note": model.note[1],
                "warning": model.note[2],
                "skybox": checked("skybox"),
                "smoothing": checked("smoothing"),
                "keep_moving": model.keep_moving,
                "controller_size": checked("controller_size"),
                "controller_fit": next((b.label for b in model.buttons if b.action[:3] == ("controller_fit", "up", 0)),
                                       None),
                "focus": self.focus,
            }


def _menu_button(painter, s, button, c, hovered, icon):
    x, y, w, h = button.rect
    rect = QtCore.QRectF(x * s, y * s, w * s, h * s)
    kind = button.kind
    painter.save()
    if kind == "swatch":
        painter.setBrush(QtGui.QColor(*(button.value or (0, 0, 0))))
        edge = c["accent"] if (button.checked or hovered) else c["line"]
        painter.setPen(QtGui.QPen(edge, 3.0 if button.checked else 1.5))
        painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 5, 5)
        painter.restore()
        return
    if kind == "slider":
        _slider(painter, s, button, c, hovered)
        painter.restore()
        return
    if button.checked:
        fill = _alpha(c["accent"], 0.55)
    elif hovered:
        fill = c["hover"]
    else:
        fill = _alpha(c.get("button", c["chrome"]), 0.95)
    painter.setBrush(fill)
    painter.setPen(QtGui.QPen(c["accent"] if hovered else c["line"], 2.0 if hovered else 1.0))
    painter.drawRoundedRect(rect, 5, 5)
    painter.setPen(c["text"])
    if kind == "quick":
        size = 0.018 * s
        if icon is not None:
            icon.paint(painter, QtCore.QRectF(rect.center().x() - size / 2, rect.top() + 4, size, size).toRect())
        painter.setFont(_font(core.SMALL_TEXT_PX))
        painter.drawText(QtCore.QRectF(rect.left(), rect.top() + size + 4, rect.width(), rect.height() - size - 6),
                         QtCore.Qt.AlignHCenter | QtCore.Qt.AlignVCenter, button.label)
    elif kind == "close":
        painter.setFont(_font(core.TEXT_PX + 4, bold=True))
        painter.drawText(rect, QtCore.Qt.AlignCenter, "×")
    else:
        painter.setFont(_font(core.TEXT_PX, bold=button.checked))
        text_rect = rect.adjusted(8, 0, -8, 0)
        if not button.enabled:  # (greyed, as the desktop greys it)
            painter.setPen(c.get("disabled", c["text_dim"]))
        if kind in ("doc", "file", "nav", "sub") and icon is not None:
            size = 0.016 * s
            spot = QtCore.QRectF(rect.left() + 6, rect.center().y() - size / 2, size, size).toRect()
            if button.enabled:
                icon.paint(painter, spot)
            else:
                painter.save()
                painter.setOpacity(0.5)
                icon.paint(painter, spot, QtCore.Qt.AlignCenter, QtGui.QIcon.Disabled)
                painter.restore()
            text_rect = rect.adjusted(size + 14, 0, -8, 0)
        if kind == "page":  # the VR page's button: the key colour (keying off: an empty box)
            size = 0.016 * s
            spot = QtCore.QRectF(rect.left() + 8, rect.center().y() - size / 2, size, size)
            painter.save()
            painter.setBrush(QtGui.QColor(*button.value) if button.value is not None else QtCore.Qt.NoBrush)
            painter.setPen(QtGui.QPen(c["line"], 1.5))
            painter.drawRoundedRect(spot, 3, 3)
            painter.restore()
            text_rect = rect.adjusted(size + 18, 0, -8, 0)
        if kind == "sub":  # opens a page: an arrow at the right
            painter.drawText(rect.adjusted(0, 0, -8, 0), QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter, "›")
            text_rect = text_rect.adjusted(0, 0, -14, 0)
        if kind == "toggle" or (kind == "nav" and button.value == "toggle"):
            mark = "☑ " if button.checked else "☐ "
            text = mark + button.label
        else:
            text = button.label
        text = _fitted(painter, text, text_rect.width())
        align = QtCore.Qt.AlignLeft if kind in ("doc", "file", "page", "link", "nav", "sub") else QtCore.Qt.AlignHCenter
        painter.drawText(text_rect, align | QtCore.Qt.AlignVCenter, text)
    painter.restore()


_CHANNEL_COLOURS = ("#ff3b30", "#34c759", "#0a84ff")  # the sliders' own colours: R, G, B


def _slider(painter, s, button, c, hovered):
    """A slider of the VR page: its rail filled up to its value in its channel's colour, the
    knob, and (the one the stick nudges) an accent outline."""
    x, y, w, h = button.rect
    mid = (y + h / 2.0) * s
    left, right = (x + core.KNOB_R) * s, (x + w - core.KNOB_R) * s
    knob = core.knob_x(button, button.value or 0) * s
    rail = 0.0022 * s
    if button.checked or hovered:
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.setPen(QtGui.QPen(c["accent"], 2.5 if button.checked else 1.5))
        painter.drawRoundedRect(QtCore.QRectF(x * s, y * s, w * s, h * s).adjusted(1, 1, -1, -1), 6, 6)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(_alpha(c["line"], 0.9))
    painter.drawRoundedRect(QtCore.QRectF(left, mid - rail / 2, right - left, rail), rail / 2, rail / 2)
    painter.setBrush(_own(_CHANNEL_COLOURS[button.action[1] % 3]))
    painter.drawRoundedRect(QtCore.QRectF(left, mid - rail / 2, max(knob - left, 0.0), rail), rail / 2, rail / 2)
    radius = core.KNOB_R * s
    painter.setBrush(c["text"])
    painter.setPen(QtGui.QPen(c["accent"] if (button.checked or hovered) else c["line"], 2.0))
    painter.drawEllipse(QtCore.QPointF(knob, mid), radius, radius)


def _vr_page_extras(painter, s, model, c):
    """The VR page's letters and numbers beside the sliders, the colour, the note line."""
    painter.save()
    painter.setFont(_font(core.TEXT_PX, bold=True))
    painter.setPen(c["text"])
    for (x, y, w, h), text in model.labels:
        painter.drawText(QtCore.QRectF(x * s, y * s, w * s, h * s), QtCore.Qt.AlignCenter, text)
    painter.setFont(_font(core.TEXT_PX))
    for (x, y, w, h), text in model.numbers:
        painter.drawText(QtCore.QRectF(x * s, y * s, w * s - 2, h * s), QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter,
                         text)
    x, y, w, h = model.swatch
    painter.setBrush(_alpha(QtGui.QColor(*model.rgb), 1.0 if model.keying else 0.35))
    painter.setPen(QtGui.QPen(c["line"], 1.5))
    painter.drawRoundedRect(QtCore.QRectF(x * s, y * s, w * s, h * s), 6, 6)
    (x, y, w, h), text, warning = model.note
    painter.setFont(_font(core.SMALL_TEXT_PX, bold=warning))
    painter.setPen(_own("#ffb000") if warning else c["text_dim"])
    rect = QtCore.QRectF(x * s + 4, y * s, w * s - 8, h * s)
    text = QtGui.QFontMetricsF(painter.font()).elidedText(text, QtCore.Qt.ElideRight, rect.width())
    painter.drawText(rect, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
    painter.restore()


def _messages_page_extras(painter, s, model, c):
    """The Messages page's lines: the time in the dim colour, the text in the text colour,
    refusals and problems in the warning colour (as in VR's message line); ▲ / ▼ when the stick
    can scroll."""
    from . import vr_messages_core

    painter.save()
    painter.setFont(_font(core.SMALL_TEXT_PX))
    metrics = QtGui.QFontMetricsF(painter.font())
    warning = _own("#ffb000")
    left = QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter
    for (x, y, w, h), stamp, text, kind in model.lines:
        if stamp:
            painter.setPen(c["text_dim"])
            painter.drawText(QtCore.QRectF(x * s + 4, y * s, core.STAMP_M * s, h * s), left, stamp)
        if vr_messages_core.is_warning(kind):
            painter.setPen(warning)
        else:
            painter.setPen(c["text_dim"] if kind == "empty" else c["text"])
        rect = QtCore.QRectF((x + core.STAMP_M) * s + 4, y * s, (w - core.STAMP_M) * s - 22, h * s)
        painter.drawText(rect, left, metrics.elidedText(text, QtCore.Qt.ElideRight, rect.width()))
    if model.scroll_limit and model.lines:
        painter.setPen(c["text_dim"])
        x = (model.width - core.PAD) * s - 16
        top, bottom = model.lines[0][0][1] * s, (model.lines[-1][0][1] + core.MESSAGE_LINE_M) * s
        if model.scroll > 0:
            painter.drawText(QtCore.QPointF(x, top + 12), "▲")
        if model.scroll < model.scroll_limit:
            painter.drawText(QtCore.QPointF(x, bottom - 2), "▼")
    painter.restore()


def _passthrough_available(ctx):
    """The headset can show the real room (vr_view.Context.passthrough_available; a VR app without
    it: no). Never raises."""
    try:
        return bool(getattr(ctx, "passthrough_available", False))
    except Exception as exc:
        _warn_once("passthrough", exc)
        return False


def _key_conflicts(rgb):
    """What of the look is near the green-screen colour: vr_look.key_conflicts(rgb) (another
    workstream adds it; nothing until then)."""
    try:
        from . import vr_look

        fn = getattr(vr_look, "key_conflicts", None)
        return list(fn(tuple(rgb)) or []) if callable(fn) else []
    except Exception as exc:
        _warn_once("the look's colours near the key", exc)
        return []


def _scroll_marks(painter, s, model, c):
    """▲ / ▼ at the document rows when more documents are open than shown (the wheel scrolls)."""
    painter.save()
    painter.setFont(_font(core.SMALL_TEXT_PX))
    painter.setPen(c["text_dim"])
    top = core.PAD * s
    bottom = (core.PAD + model.doc_rows * (core.ROW_M + core.GAP)) * s
    x = (core.MENU_W - core.PAD - core.ROW_M - core.GAP) * s - 18
    if model.scroll > 0:
        painter.drawText(QtCore.QPointF(x, top + 14), "▲")
    if model.scroll < model.scroll_limit:
        painter.drawText(QtCore.QPointF(x, bottom - 4), "▼")
    painter.restore()


# -- what the ≡ menu's buttons run (the desktop's own code) --------------------------------------


def _switch_document(index):
    """A document tab chosen: as a click on the top bar's tab (doc_tabs)."""
    ribbon = _ribbon()
    tabs = getattr(ribbon, "doc_tabs", None) if ribbon is not None else None
    if tabs is not None:
        tabs.sync()
        if 0 <= index < tabs.count() and tabs.currentIndex() != index:
            tabs.setCurrentIndex(index)  # (DocumentTabs: FreeCAD's own tab bar activates it)
        return
    from . import doc_tabs

    bar = doc_tabs.mdi_tabs()
    if bar is not None and 0 <= index < bar.count():
        bar.setCurrentIndex(index)


def _close_document(index):
    """A document tab's x: as the top bar's x (FreeCAD's own: it may ask to save first)."""
    ribbon = _ribbon()
    tabs = getattr(ribbon, "doc_tabs", None) if ribbon is not None else None
    if tabs is not None:
        tabs.sync()
        if 0 <= index < tabs.count():
            tabs.tabCloseRequested.emit(index)
        return
    from . import doc_tabs

    bar = doc_tabs.mdi_tabs()
    if bar is not None and 0 <= index < bar.count():
        bar.tabCloseRequested.emit(index)


def _shell_core():
    from . import quest_shell_core

    return quest_shell_core


def _shown_tabs(texts):
    """The Quest: the tab indices (of the tab bar's `texts`) VR can show, the designs' 3D views.
    Home and a drawing sheet are tabs too, but VR shows only a design (an empty world for them):
    a tab whose title is one of those windows' is left out (compared without the "changed" mark:
    the tab shows "*" where the window's title has "[*]", and without FreeCAD's window number,
    which a tab leaves out)."""
    from . import doc_tabs

    def plain(title):
        return doc_tabs.shown_names([title])[0].rstrip("*").strip()

    area = doc_tabs._area()
    unseen = set()
    for sub in area.subWindowList() if area is not None else []:
        try:
            widget = sub.widget()
            if widget is None or widget.metaObject().className() != VIEW_CLASS:
                unseen.add(plain(sub.windowTitle()))
        except RuntimeError:
            continue  # (a tab already on its way out)
    return [i for i, text in enumerate(texts) if plain(text) not in unseen]


def _open_recent(path):
    """A design of the Recent page: opened as Home's tile opens it (brought to the front when
    it is open already)."""
    from . import home_ui

    home_ui.open_design(path)


def _nav_entry(path):
    """The navigation bar's entry (or sub-menu) at path (ribbon_config.NAV_BAR, indices with the
    separators counted), or None."""
    entries, entry = cfg.NAV_BAR, None
    for i in path:
        if entries is None or not 0 <= i < len(entries) or entries[i] is None:
            return None
        entry = entries[i]
        entries = entry.get("submenu")
    return entry


def _nav_shown(entries, names=()):
    """What the View page shows for every entry of the bar, on all its pages: {labels' path:
    (enabled, checked)} (tests compare it with the desktop's bar)."""
    out = {}
    for entry in entries:
        if entry is None or entry[0] == "gone":
            continue
        if entry[0] == "sub":
            out.update(_nav_shown(entry[2], names + (entry[1],)))
        else:
            out[names + (entry[1],)] = (entry[2], entry[3])
    return out


def _ai_shown():
    """The desktop's AI panel shows (the ≡ menu's AI row is ticked)."""
    from . import ai_panel_ui

    return ai_panel_ui.is_shown()


def _quick_entry(label):
    for entry in cfg.QUICK_ACCESS:
        if entry.get("label") == label:
            return entry
    return None


def _quick(label):
    """A quick-access button: what the desktop's quick-access bar runs for it."""
    from . import registry, ribbon_ui

    entry = _quick_entry(label)
    if entry is None:
        return
    resolved = ribbon_ui.resolve(entry["command"], registry.available_commands())
    if resolved:
        ribbon_ui.run(resolved, label)


def _choose_tab(tab_id):
    """A toolbar tab: a click on the desktop ribbon's own tab button (so the Y palette, which
    shows the ribbon's active tab, follows)."""
    ribbon = _ribbon()
    button = getattr(ribbon, "tab_buttons", {}).get(tab_id) if ribbon is not None else None
    if button is not None:
        button.click()


# FreeCAD's View > Draw style entries (the actions of Std_DrawStyle, CommandView.cpp)
_STYLE_ACTIONS = {
    "as_is": "Std_DrawStyleAsIs",
    "shaded": "Std_DrawStyleShaded",
    "wireframe": "Std_DrawStyleWireframe",
    "flat_lines": "Std_DrawStyleFlatLines",
    "hidden_line": "Std_DrawStyleHiddenLine",
}


def _draw_style(name):
    """FreeCAD's View > Draw style entry: its own action when it can be found (so the desktop's
    draw-style button shows it ticked too), else Std_DrawStyle with the entry's number."""
    import FreeCADGui as Gui

    index = dict((n, i) for n, _label, i in core.DRAW_STYLES).get(name)
    if index is None:
        return
    try:
        actions = Gui.Command.get("Std_DrawStyle").getAction() or []
    except Exception:
        actions = []
    for action in actions:
        try:
            if action is not None and action.objectName() == _STYLE_ACTIONS.get(name):
                action.trigger()
                return
        except RuntimeError:
            continue
    Gui.runCommand("Std_DrawStyle", index)
