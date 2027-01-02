# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR menus on the left controller, as plain data and arithmetic (the VR port's Task 5:
docs/superpowers/plans/2026-12-11-vr-port.md; Luca's sketches 2 and 3 in
docs/fission180/vr-ui-drafts/). vr_menus.py draws them and runs what is chosen.

The Y palette ("like a paint pallet", Luca): half circles around the left controller,
  - the inner arc: the pinned tools (the big icons of each group of the ribbon's active tab), in
    the ribbon's order from the top down;
  - the ring around it: the groups (CREATE, MODIFY, ...), each spanning the angles of its own
    tools (a little wider when its name needs the room);
  - a group picked: a bigger half circle "fans out" with all its tools (the group's drop-down;
    the separators of the drop-down become small gaps), names written outwards.

Every tab's rings are the same size (Luca, 2026-12-12: UTILITIES' ring was much smaller than
SOLID's, "make them as big as possible. Probably match the solid toolbar in size"): the tools
ring starts at RING_INNER_M and the groups ring ends at RING_OUTER_M; a tab with fewer tools
spreads them over the same half circle. (The number pad goes in the hole inside RING_INNER_M.)

The palette lies in a flat plane fixed in the left controller's space (PALETTE_FRAME; Luca:
"static to wherever the controller is rotated. I don't want it to follow my gaze"). In that
plane x goes right and y up, in metres, with the arcs' centre at the controller. Angles: +90
degrees is the top of the palette, 0 straight right, -90 the bottom (the half circle opens to the
right of the left hand).

The thumbstick is a selection wheel: tilted past DEAD_ZONE it highlights the tool in that
direction (pushed away = the top, pulled back = the bottom) and a marker on the ring shows where
it points (Palette.pointer); pressed in, it chooses. It never opens a group's drop-down (Luca: his
stick drifts; "Only with the pointer can you open the drop down, and then you can select the
options from the drop down using the joystick"): a group the laser opened, the stick walks its
tools. Against drift: a big dead zone, and the highlight moves on only when the stick clearly
points at another tool (STICKY). Inside the dead zone the highlight stays, so letting the stick
go back to the middle and pressing it chooses what was highlighted.

Pin to Toolbar (Luca, 2026-12-13: "The toolbar needs a way to unpin and pin stuff in VR. I
propose the A button to be the right click"): A (the right mouse button in VR) let go on a tool of
the palette (an inner-arc tool, or any tool of the group fanned out: Palette.pin_subject) opens a
small menu there (PinMenu, a little in front of the palette: pin_menu_pose) with what the desktop's
right-click / three-dot menu offers for it, in its words and by its rule (pin_option: ribbon_pins.
option): Pin to Toolbar or Unpin from Toolbar. right_click says what A does with the menu open
(another tool: its menu; anything else: it closes). After the choice the inner arc shows
pinned_after, and the palette keeps its place (Palette.after_pin: the group still fanned out, the
tool lit where it is now).

The ≡ menu (Menu): wide and low, a row of buttons for each kind of thing, top to bottom: the open
documents side by side (each with its x), quick access (Home, File, New, Open, Save, Undo, Redo: Luca's sketch 3), the workspaces, the toolbar tabs, what VR is
switched with (Reset to true size, Passthrough where the headset can show the real room, Hologram,
the AI panel: it opens and closes the desktop's, which VR then shows: vr_ai), and the pages
(Display & grid, VR settings, Messages) with Close VR. (It was one narrow column 59 cm tall until
Luca, 2026-12-31: "I feel like I'm looking at a scroll every time I open the menu".) File
turns the menu to its File page (FileMenu): the desktop's File menu (ribbon_config.FILE_MENU), its
parts side by side, with Back.
Messages turns it to the Messages page (MessagesMenu): what VR's message line said and Fission's
own report lines, newest first, with Back. A note (one dim line, the Quest's "... are on the PC")
can stand beside WORKSPACE and at the end of a page. Display & grid turns it to its View page
(ViewMenu): VR's draw styles and the desktop's navigation bar (ribbon_config.NAV_BAR:
orbit, zoom, Display Settings with the visual styles, Grid and Snaps, Viewports), which floats
over the desktop's 3D view and so is never in VR; sub-menus are sections, or pages of their own
when they would not fit. VR settings turns it to the VR page (VrMenu), two columns:
Passthrough there too (YOUR ROOM: only where the headset can show the real room, the Quest running
Fission itself), the green-screen colour
as three sliders R, G, B (0-255, Virtual Desktop's own numbers), Keying on / off, presets, a
warning when the look uses a colour near the key; the skybox; smoothing. It reads and changes
vr_settings through Settings (the round-2 plan's contracts, with fallbacks). Keying and passthrough
exclude each other (turning one on turns the other off).
Sizes are in metres; with 1600 pixels per metre (the panels' resolution) its text is at least
14 pixels tall, about 9 mm: readable at arm's length.

Pure Python (vr_math, vr_settings_core, ribbon_pins' pure part only): unit tested in
Fission180Tests/unit/test_vr_menus_core.py.
"""

import math

from . import ribbon_pins
from . import vr_math as vm
from . import vr_settings_core
from .i18n import shown, tjoin, tr

PX_PER_M = 1600  # the panels' pixels per metre (vr_panels.Panel's default)

DEAD_ZONE = 0.45  # the stick tilted less than this: nothing changes (Luca's stick drifts)
STICKY = 0.3  # the highlight stays while the stick points this much of its width past it...
STICKY_MIN = math.radians(3.0)  # ... and at least this far
POINTER_STEP = math.radians(2.0)  # the stick's marker moves in steps this big (fewer repaints)

TOP = math.pi / 2
BOTTOM = -math.pi / 2

# -- sizes of the palette (metres; Luca can have them changed after trying them) ----------------
SLOT_M = 0.020  # arc length a tool's icon gets on its ring (SOLID's, and a drop-down's)
MIN_SLOT_M = 0.018  # never less (a tab with more tools than SOLID: its rings grow)
ICON_M = 0.016  # an icon's size (about 26 px)
TOOL_DEPTH = 0.030  # the tools ring's width (inner to outer edge)
RING_GAP = 0.004  # between the tools ring and the groups ring
GROUP_DEPTH = 0.022  # the groups ring's width (one line of the group's name)
# The rings of every tab: SOLID's (28 slots of SLOT_M on the half circle). Inside RING_INNER_M
# is the hole round the controller (the controller and the number pad sit in it).
RING_INNER_M = 0.163
RING_OUTER_M = RING_INNER_M + TOOL_DEPTH + RING_GAP + GROUP_DEPTH
TITLE_CHAR_M = 0.0066  # how wide a capital of a group's name is drawn (TITLE_PX, bold)
SEP_SLOTS = 0.5  # a separator of a drop-down: a gap half a tool wide
FAN_GAP = 0.010  # between the groups ring and a fanned-out group
FAN_DEPTH = 0.030  # the fanned-out tools' ring
FAN_LABEL_M = 0.085  # room for a fanned-out tool's name, written outwards
MARGIN = 0.006  # round the palette's picture
POINTER_M = 0.012  # the stick's marker: a small triangle just inside the ring it walks

# -- the ≡ menu ----------------------------------------------------------------------------------
TEXT_PX = 15  # button text (px at PX_PER_M: about 9.4 mm tall)
SMALL_TEXT_PX = 14  # section names, quick-access captions
TITLE_PX = 14  # the palette's group names (bold)
# Wide and low (Luca, 2026-12-31, of a menu 26 cm wide and 59 cm tall: "I feel like I'm looking at a scroll
# every time I open the menu"): one row for each kind of thing, what is rarely used on pages behind it.
MENU_W = 0.42
PAD = 0.006
ROW_M = 0.026
GAP = 0.003
HEAD_M = 0.016
QUICK_H = 0.040
COLUMNS = 3
MENU_COLUMNS = 4  # the main page's workspaces
DOC_COLUMNS = 3  # the open designs side by side, as the desktop's tabs (Luca's sketch 3); one or two: half the width each
MIN_DOC_ROWS = 1
MAX_DOC_ROWS = 2
TAB_CHAR_M = 0.0057  # how wide a capital of a toolbar tab's name is drawn (TEXT_PX, bold)
TAB_EDGE_M = 0.005  # beside a tab's name
MENU_GAP = 0.05  # from the controller to the menu's left edge
MENU_TOP = 0.10  # the menu's top edge above the controller

# quick access: labels of ribbon_config.QUICK_ACCESS, and File (the desktop's quick-access Menu
# button holds it; here it opens the File page)
QUICK = (tr("Home"), tr("File"), tr("New"), tr("Open"), tr("Save"), tr("Undo"), tr("Redo"))
# the AI panel's row (Luca, 2026-12-14: "I'd like to be able to open the AI tab and see the AI
# working in real time in VR"): ticked while the desktop's AI panel shows (VR shows it too, vr_ai)
AI_LABEL = tr("AI panel")
FILE = tr("File")
# QUEST HOOK (fission180/quest_mode.py sets it to "Quit Fission 180"; None on a PC): on the Quest
# VR is the only screen, so Close VR becomes this button (the menu's last one). The action stays
# ("close_vr",): Quest mode's wrapper of vr_view.Context.close_vr quits Fission.
QUIT_LABEL = None
LINE_M = 0.018  # a note's line (the Quest's "... are on the PC")
WORKSPACE_M = 0.062  # the main page's heading WORKSPACE, the note beside it
FILE_W = 0.50  # the File page: three to a row, room for "Project and Recovery Settings" beside its icon
FILE_COLUMNS = 3

# FreeCAD's Std_DrawStyle entries (CommandView.cpp: 0 As Is, 2 Wireframe, 3 Hidden Line,
# 5 Shaded, 6 Flat Lines): (name, what the menu says, the command's index)
DRAW_STYLES = (
    ("as_is", tr("As is"), 0),
    ("shaded", tr("Shaded"), 5),
    ("wireframe", tr("Wireframe"), 2),
    ("flat_lines", tr("Flat lines"), 6),
    ("hidden_line", tr("Hidden line"), 3),
)

# -- arcs ----------------------------------------------------------------------------------------


class Slot:
    """One thing on an arc: kind "tool", "group", "item" (a fanned-out tool) or "gap" (a
    separator). index: the tool's / group's / item's number; group: the group it belongs to.
    It spans the angles lo..hi (radians, hi nearer the top)."""

    __slots__ = ("kind", "index", "group", "label", "lo", "hi")

    def __init__(self, kind, index, group, label, lo, hi):
        self.kind, self.index, self.group, self.label, self.lo, self.hi = kind, index, group, label, lo, hi

    @property
    def centre(self):
        return (self.lo + self.hi) / 2.0

    def contains(self, angle):
        return self.lo - 1e-9 <= angle <= self.hi + 1e-9

    def __repr__(self):
        return "Slot(%s %r %s..%s)" % (self.kind, self.label, round(self.lo, 3), round(self.hi, 3))


class Ring:
    """A half circle of slots between the radii r0 and r1 (reach: how far out a spot still
    counts as on it: a fanned-out tool's name lies beyond r1)."""

    def __init__(self, r0, r1, slots, reach=None):
        self.r0, self.r1, self.slots = r0, r1, slots
        self.reach = r1 if reach is None else reach

    @property
    def mid(self):
        return (self.r0 + self.r1) / 2.0

    def hit(self, r, angle):
        if not (self.r0 <= r <= self.reach):
            return None
        for slot in self.slots:
            if slot.kind != "gap" and slot.contains(angle):
                return slot
        return None

    def nearest(self, angle):
        """The slot (not a gap) at the angle, or the one nearest to it."""
        best, distance = None, None
        for slot in self.slots:
            if slot.kind == "gap":
                continue
            if slot.contains(angle):
                return slot
            d = min(abs(angle - slot.lo), abs(angle - slot.hi))
            if distance is None or d < distance:
                best, distance = slot, d
        return best


class Layout:
    """The palette without a group fanned out: tools (inner ring), groups (the ring round it)."""

    def __init__(self, tools, groups):
        self.tools = tools
        self.groups = groups

    @property
    def radius(self):
        return self.groups.r1


# A ribbon group that has no place of its own on the ring: its tools and its drop-down join a
# neighbour's. (CONFIGURE's name needs three slots for one tool: the ring had to grow by 2 cm, or
# every icon to shrink. ASSEMBLE has room for two more tools under its own name. Luca knows the
# ring's size by hand: 2026-12-22.)
GUESTS = {"configure": "assemble"}
# Pinned in the ribbon, not on the ring (it stays in its group's drop-down): Create Form would be the
# 29th tool of SOLID and shrink every icon, and the FORM workspace has no VR hands yet.
NOT_PINNED = {"Create Form"}  # (labels)  # no-tr


def with_guests(groups):
    """groups: [(ribbon group, its big icons: labels or (label, entry))] in the ribbon's order. Returns one list per place
    on the ring: [(group, bigs), ...], the group whose name it has first, then its guests. A guest
    whose neighbour is not in the tab keeps a place of its own."""
    groups = [(group, [b for b in bigs if (b[0] if isinstance(b, tuple) else b) not in NOT_PINNED])
              for group, bigs in groups]  # fmt: skip
    ids = [group["id"] for group, _bigs in groups]
    places = [[entry] for entry in groups if GUESTS.get(entry[0]["id"]) not in ids]
    for entry in groups:
        host = GUESTS.get(entry[0]["id"])
        for place in places:
            if host is not None and place[0][0]["id"] == host:
                place.append(entry)
    return places


def _title_slots(title):
    return int(math.ceil(len(title or "") * TITLE_CHAR_M / SLOT_M - 1e-9))


def palette_layout(groups):
    """groups: [(title, [labels of its pinned tools])] in the ribbon's order. Each group gets as
    many slots as it has tools (at least one, more when its name needs them); its tools sit in
    the middle of them. The half circle is shared out by slots. The rings are the same for every
    tab (RING_INNER_M to RING_OUTER_M): fewer slots are wider; only a tab with so many that a
    slot would be shorter than MIN_SLOT_M gets rings further out."""
    units = [max(len(tools), _title_slots(title), 1) for title, tools in groups]
    total = float(sum(units))
    mid = max(RING_INNER_M + TOOL_DEPTH / 2.0, total * MIN_SLOT_M / math.pi)
    tool_r0, tool_r1 = mid - TOOL_DEPTH / 2.0, mid + TOOL_DEPTH / 2.0
    group_r0 = tool_r1 + RING_GAP
    group_r1 = group_r0 + GROUP_DEPTH
    tools, rings = [], []
    if not total:
        return Layout(Ring(tool_r0, tool_r1, []), Ring(group_r0, group_r1, []))
    step = math.pi / total
    at = TOP
    for g, ((title, labels), n) in enumerate(zip(groups, units)):
        hi, lo = at, at - n * step
        rings.append(Slot("group", g, g, title, lo, hi))
        start = hi - (n - len(labels)) * step / 2.0
        for j, label in enumerate(labels):
            tools.append(Slot("tool", len(tools), g, label, start - (j + 1) * step, start - j * step))
        at = lo
    rings[-1].lo = BOTTOM  # (no rounding leftover at the bottom)
    return Layout(Ring(tool_r0, tool_r1, tools), Ring(group_r0, group_r1, rings))


def fan_ring(labels, r_min):
    """A group fanned out: labels = its drop-down in order, None for a separator (a gap; at the
    ends or doubled they are dropped). Items are numbered in order without the separators.
    The ring starts at r_min or further out, so each tool gets SLOT_M."""
    cleaned = []
    for label in labels:
        if label is None:
            if cleaned and cleaned[-1] is not None:
                cleaned.append(None)
        else:
            cleaned.append(label)
    while cleaned and cleaned[-1] is None:
        cleaned.pop()
    units = sum(SEP_SLOTS if x is None else 1.0 for x in cleaned)
    mid = max(r_min + FAN_DEPTH / 2.0, units * SLOT_M / math.pi)
    r0, r1 = mid - FAN_DEPTH / 2.0, mid + FAN_DEPTH / 2.0
    slots = []
    if units:
        step = math.pi / units
        at, index = TOP, 0
        for label in cleaned:
            width = step * (SEP_SLOTS if label is None else 1.0)
            if label is None:
                slots.append(Slot("gap", -1, None, None, at - width, at))
            else:
                slots.append(Slot("item", index, None, label, at - width, at))
                index += 1
            at -= width
        slots[-1].lo = BOTTOM
    return Ring(r0, r1, slots, reach=r1 + FAN_LABEL_M)


# -- the plane: metres, pixels, polar ------------------------------------------------------------


def polar(x, y):
    """(radius, angle) of a spot in the palette's plane."""
    return math.hypot(x, y), math.atan2(y, x)


def at(radius, angle):
    """The spot at this radius and angle."""
    return radius * math.cos(angle), radius * math.sin(angle)


def panel_size(radius):
    """(width, height) in metres of a picture holding the arcs out to radius: the arcs' centre
    is the middle of its left edge."""
    return radius + MARGIN, 2.0 * (radius + MARGIN)


def to_plane(x_px, y_px, height_m, ppm=PX_PER_M):
    """A pixel of the palette's picture (from its top-left corner) as a spot in the plane."""
    return x_px / float(ppm), height_m / 2.0 - y_px / float(ppm)


def to_px(x, y, height_m, ppm=PX_PER_M):
    return x * ppm, (height_m / 2.0 - y) * ppm


# -- the stick -----------------------------------------------------------------------------------


def stick_angle(stick):
    """(how far the stick is tilted 0..1, the palette angle it points at). Pushed away is the
    top, pulled back the bottom; pushed left (away from the palette) counts as the nearer end."""
    x, y = float(stick[0]), float(stick[1])
    magnitude = min(math.hypot(x, y), 1.0)
    angle = math.atan2(y, x)
    if angle > TOP:
        angle = TOP
    elif angle < BOTTOM:
        angle = BOTTOM
    return magnitude, angle


class Palette:
    """The Y palette's state: its arcs (layout), the group fanned out (fanned, or None) and the
    highlighted thing (highlight): ("tool", i), ("group", g) or ("item", g, i).

    groups: [(title, [labels of the pinned tools], [labels of the drop-down, None = separator])]."""

    def __init__(self, groups):
        groups = list(groups)
        self.layout = palette_layout([(title, list(tools)) for title, tools, _items in groups])
        r_min = self.layout.radius + FAN_GAP
        self.fans = [fan_ring(list(items), r_min) for _title, _tools, items in groups]
        self.fanned = None
        self.highlight = None
        self.pointer = None  # where the stick points (an angle, in POINTER_STEPs), None: let go

    def fan(self):
        """The fanned-out group's ring, or None."""
        return self.fans[self.fanned] if self.fanned is not None else None

    def radius(self):
        """How far out the palette reaches now."""
        fan = self.fan()
        return fan.reach if fan is not None else self.layout.radius

    def max_radius(self):
        """How far out it can reach (any group fanned out), whole pixels further than the rings do: the
        picture with a group fanned out can then begin as a copy of the one without (vr_menus)."""
        radius = self.layout.radius
        reach = max([radius] + [f.reach for f in self.fans if f.slots])
        return max(radius + math.ceil((reach - radius) * PX_PER_M - 1e-6) / float(PX_PER_M), reach)

    def choose_group(self, g):
        """A group picked: it fans out; picked again: it folds back."""
        self.fanned = None if self.fanned == g else g
        if self.highlight is not None and self.highlight[0] == "item":
            self.highlight = None

    def hit(self, x, y):
        """What is at a spot of the plane: ("tool", i), ("group", g), ("item", g, i) or None."""
        r, angle = polar(x, y)
        if x < -1e-9:
            return None
        fan = self.fan()
        if fan is not None:
            slot = fan.hit(r, angle)
            if slot is not None:
                return ("item", self.fanned, slot.index)
        slot = self.layout.groups.hit(r, angle)
        if slot is not None:
            return ("group", slot.index)
        slot = self.layout.tools.hit(r, angle)
        if slot is not None:
            return ("tool", slot.index)
        return None

    def slot(self, target):
        """The Slot of a target, or None."""
        try:
            kind = target[0]
            if kind == "tool":
                return self.layout.tools.slots[target[1]]
            if kind == "group":
                return self.layout.groups.slots[target[1]]
            if kind == "item":
                for s in self.fans[target[1]].slots:
                    if s.kind == "item" and s.index == target[2]:
                        return s
        except (IndexError, TypeError):
            pass
        return None

    def label(self, target):
        s = self.slot(target) if target is not None else None
        return s.label if s is not None else ""

    def pin_subject(self, target):
        """(group index, label) of the tool at target, as the desktop's pins name it: an
        inner-arc tool (its big icon's label) or a tool of a fanned-out group; None for a group
        or nothing."""
        if not can_pin(target):
            return None
        s = self.slot(target)
        if s is None:
            return None
        return (s.group if target[0] == "tool" else target[1]), s.label

    def find(self, kind, group, label):
        """The target of a group's tool by its label: on the inner arc (kind "tool") or in the
        group's drop-down ("item"); None when it is not there."""
        if kind == "tool":
            for s in self.layout.tools.slots:
                if s.group == group and s.label == label:
                    return ("tool", s.index)
        elif kind == "item" and isinstance(group, int) and 0 <= group < len(self.fans):
            for s in self.fans[group].slots:
                if s.kind == "item" and s.label == label:
                    return ("item", group, s.index)
        return None

    def after_pin(self, group, label, fanned=None):
        """Built again after a tool was pinned or unpinned: the group fanned out as before
        (fanned, while there is such a group), and the tool lit where it is now: on the inner
        arc (where a pin put it), else in the fanned-out drop-down, else nothing."""
        self.fanned = fanned if isinstance(fanned, int) and 0 <= fanned < len(self.fans) else None
        self.pointer = None
        target = self.find("tool", group, label)
        if target is None and self.fanned is not None and self.fanned == group:
            target = self.find("item", group, label)
        self.highlight = target

    def _tool_towards(self, angle):
        """The tool the stick points at: within a group's stretch of the ring, the nearest of
        that group's tools (a group wider than its tools for its name still picks its own),
        else the nearest tool."""
        group = self.layout.groups.nearest(angle)
        if group is not None:
            mine = Ring(0.0, 0.0, [s for s in self.layout.tools.slots if s.group == group.index])
            slot = mine.nearest(angle)
            if slot is not None:
                return slot
        return self.layout.tools.nearest(angle)

    def pointer_ring(self):
        """The ring the stick walks (its marker sits just inside it): the tools ring, or the
        group the laser fanned out."""
        fan = self.fan()
        return fan if fan is not None else self.layout.tools

    def _walk(self, angle):
        """What the stick points at: a tool, or a tool of the group fanned out (never a group)."""
        fan = self.fan()
        if fan is not None:
            slot = fan.nearest(angle)
            return ("item", self.fanned, slot.index) if slot is not None else None
        slot = self._tool_towards(angle)
        return ("tool", slot.index) if slot is not None else None

    def _keeps(self, angle):
        """The highlight stays while the stick points at it or only a little past it (STICKY):
        a stick that wobbles on a border never makes it flicker."""
        target = self.highlight
        if target is None:
            return False
        if self.fanned is not None:
            if target[0] != "item" or target[1] != self.fanned:
                return False
        elif target[0] != "tool":
            return False
        slot = self.slot(target)
        if slot is None:
            return False
        margin = max(STICKY * (slot.hi - slot.lo), STICKY_MIN)
        return slot.lo - margin <= angle <= slot.hi + margin

    def stick(self, stick):
        """The stick this frame. Returns "highlight" when the highlight moved, "pointer" when only
        the marker of where it points moved (or went: back in the dead zone), else None. In the
        dead zone the highlight stays. It never fans a group out (only the laser does)."""
        magnitude, angle = stick_angle(stick)
        if magnitude < DEAD_ZONE:
            if self.pointer is None:
                return None
            self.pointer = None
            return "pointer"
        pointer = round(angle / POINTER_STEP) * POINTER_STEP
        moved = pointer != self.pointer
        self.pointer = pointer
        if not self._keeps(angle):
            target = self._walk(angle)
            if target is not None and target != self.highlight:
                self.highlight = target
                return "highlight"
        return "pointer" if moved else None


def stick_can_choose(target):
    """The stick pressed in chooses a tool or a tool of an open group; a group never (only the
    laser opens one)."""
    return target is not None and target[0] in ("tool", "item")


# -- Pin to Toolbar: A on a tool ------------------------------------------------------------------

PIN_MENU_W = 0.13  # the pin menu: one row as tall as the ≡ menu's, "Unpin from Toolbar" fits
PIN_LIFT_M = 0.005  # it floats this far in front of the palette (the laser meets it first)


def can_pin(target):
    """A tool of the palette (inner arc or fanned out) can be pinned or unpinned; a group not."""
    return target is not None and target[0] in ("tool", "item")


def right_click(open_for, target):
    """A (the right mouse button) let go on the palette at target, with the pin menu open for
    open_for (a target) or not (None): "open" (the menu for target), "close" (the open menu
    closes: A again on its tool, on a group or beside the arcs) or None (nothing happens)."""
    if can_pin(target) and target != open_for:
        return "open"
    if open_for is not None:
        return "close"
    return None


def pin_option(store, context, label):
    """(text, on) the pin menu offers for a tool: the desktop's own rule and words
    (ribbon_pins.option). context: the tool's group as the desktop ribbon's GroupWidget.context():
    (tab id, group id, the labels of the group's own big icons)."""
    tab_id, group_id, built_in = context
    return ribbon_pins.option(store, tab_id, group_id, label, built_in)


def pinned_after(store, context, label, on):
    """The tools the group's part of the inner arc shows after the choice (on: pinned), as the
    desktop's set_pinned leaves the store (ribbon_pins.pin / unpin, then shown)."""
    tab_id, group_id, built_in = context
    change = ribbon_pins.pin if on else ribbon_pins.unpin
    return ribbon_pins.shown(change(store, tab_id, group_id, label, built_in), tab_id, group_id, built_in)


def pin_menu_pose(frame, spot):
    """The pin menu's pose (controller space): its middle at spot (x, y) of the palette's plane,
    PIN_LIFT_M in front of the palette."""
    return (vm.pose_apply(frame, (float(spot[0]), float(spot[1]), PIN_LIFT_M)), frame[1])


class PinMenu:
    """The small menu A opens on a tool: one button, Pin to Toolbar or Unpin from Toolbar (text;
    its action ("pin", on)), its middle at the spot of the palette's plane where the laser was
    (centre), so a trigger pull right there chooses it. The same reading as Menu (width, height,
    buttons, headers, scroll_limit, hit, find)."""

    def __init__(self, text, on, spot):
        self.width = PIN_MENU_W
        self.height = ROW_M + 2 * PAD
        self.headers = []
        self.doc_rows = 0
        self.scroll = self.scroll_limit = 0
        self.centre = tuple(spot)
        self.buttons = [Button((PAD, PAD, PIN_MENU_W - 2 * PAD, ROW_M), ("pin", bool(on)), text, "action")]

    def hit(self, x, y):
        for button in self.buttons:
            if button.contains(x, y):
                return button
        return None

    def find(self, action):
        for button in self.buttons:
            if button.action == action:
                return button
        return None


# -- controller space ----------------------------------------------------------------------------

# The palette's plane in the left controller's own space, fixed (no turning to the head: Luca,
# 2026-12-12, "static to wherever the controller is rotated. I don't want it to follow my gaze").
# vr_room.Room.left is OpenXR's grip space: x to the right, -z along the handle from the little
# finger to the thumb (up the controller), +y from the handle towards you. The palette faces +y,
# leaned up by TILT towards the thumb end: held as you hold a controller to look at it (its top
# leaning forward), it faces your eyes. Its x is the controller's x (its writing level), its top
# towards the thumbstick; its centre LIFT a little towards you and up the handle.
TILT = math.radians(20.0)
LIFT = (0.0, 0.03, -0.03)
_FACE = (0.0, math.cos(TILT), -math.sin(TILT))
_TOP = (0.0, -math.sin(TILT), -math.cos(TILT))
PALETTE_FRAME = (LIFT, vm.from_axes((1.0, 0.0, 0.0), _TOP, _FACE))
DEFAULT_FRAME = PALETTE_FRAME  # (its name before round 2)


def in_controller(frame, x, y):
    """A spot of the palette's plane in the controller's space."""
    return vm.pose_apply(frame, (x, y, 0.0))


def panel_pose(frame, cx, cy):
    """The pose (controller space) of a panel whose middle is at (cx, cy) of the plane."""
    return (in_controller(frame, cx, cy), frame[1])


def slot_pose(frame, angle, radius):
    """The centre of a thing on an arc, and its turn (its up pointing away from the controller),
    in the controller's space."""
    x, y = at(radius, angle)
    turn = vm.qnormalized(vm.qmul(frame[1], vm.axis_angle((0.0, 0.0, 1.0), angle - TOP)))
    return (in_controller(frame, x, y), turn)


def arc_poses(n, radius, frame=PALETTE_FRAME):
    """n things side by side on a half circle around the controller, from the top down: their
    centres and turns in the controller's space."""
    if n <= 0:
        return []
    step = math.pi / n
    return [slot_pose(frame, TOP - (i + 0.5) * step, radius) for i in range(n)]


def palette_panel_pose(frame, radius):
    """The pose of the palette's picture (panel_size(radius)): the arcs' centre in the middle of
    its left edge."""
    width, _height = panel_size(radius)
    return panel_pose(frame, width / 2.0, 0.0)


def menu_pose(frame, width, height):
    """The ≡ menu's pose: right of the controller (its left edge MENU_GAP away), its top edge
    MENU_TOP above it."""
    return panel_pose(frame, MENU_GAP + width / 2.0, MENU_TOP - height / 2.0)


# -- the ≡ menu ----------------------------------------------------------------------------------


class Button:
    """A place on the ≡ menu that does something when clicked. rect: (x, y, w, h) in metres from
    the menu's top-left corner; action: a tuple (vr_menus runs it); kind: "doc", "close", "quick",
    "choice", "toggle", "action", "swatch" (a colour preset), "slider" (dragged with the laser),
    "page" (opens the VR page), "file" (an entry of the File page), "nav" (an entry of the View
    page: value "toggle" or "choice", its kind of tick), "sub" (opens a page: the View page, a
    sub-menu of it, the Messages page); checked: shown as the current choice (a
    slider: the one the stick nudges); enabled: False shows it greyed (it does nothing); value: a
    slider's number (0-255), a swatch's colour (r, g, b) 0-255 (the VR page's button: the key
    colour, None with keying off)."""

    __slots__ = ("rect", "action", "label", "kind", "checked", "enabled", "value")

    def __init__(self, rect, action, label, kind="choice", checked=False, enabled=True, value=None):
        self.rect, self.action, self.label, self.kind, self.checked = rect, action, label, kind, checked
        self.enabled = bool(enabled)
        self.value = value

    def contains(self, x, y):
        bx, by, bw, bh = self.rect
        return bx <= x <= bx + bw and by <= y <= by + bh

    def __repr__(self):
        return "Button(%r)" % (self.action,)


def in_rows(blocks, y, width, columns):
    """Groups of buttons under one another, `columns` buttons to a row, each group a little apart from the one before.
    blocks: [(heading or "", [cell, ...])]. Returns ([(rect, cell)], [(rect, heading)], the end's y)."""
    cell = (width - (columns - 1) * GAP) / columns
    placed, headings = [], []
    for k, (heading, cells) in enumerate(blocks):
        y += PAD - GAP if k else 0.0
        if heading:
            headings.append(((PAD, y, width, HEAD_M), heading))
            y += HEAD_M
        for i, what in enumerate(cells):
            row, col = divmod(i, columns)
            placed.append(((PAD + col * (cell + GAP), y + row * (ROW_M + GAP), cell, ROW_M), what))
        y += -(-len(cells) // columns) * (ROW_M + GAP)
    return placed, headings, y - GAP


def in_columns(blocks, y, width, columns):
    """The same groups as lists side by side, as the columns of a wide menu: read down, then the next column. No group
    is cut in two; they are shared out so that the longest column is as short as it can be."""
    cell = (width - (columns - 1) * GAP) / columns
    ends = [in_rows([block], 0.0, cell, 1)[2] for block in blocks]

    def height(first, last):
        return sum(ends[first:last]) + (last - first - 1) * PAD

    def shared(first, columns):  # (the longest column, where each column ends)
        if columns == 1 or first == len(blocks) - 1:
            return height(first, len(blocks)), (len(blocks),)
        best = None
        for last in range(first + 1, len(blocks) + 1):
            rest = shared(last, columns - 1) if last < len(blocks) else (0.0, ())
            tried = (max(height(first, last), rest[0]), (last,) + rest[1])
            best = tried if best is None or tried[0] < best[0] - 1e-9 else best
        return best

    placed, headings, first = [], [], 0
    longest, stops = shared(0, columns) if blocks else (0.0, ())
    for k, last in enumerate(stops):
        across = k * (cell + GAP)
        for kind, found in zip((placed, headings), in_rows(blocks[first:last], y, cell, 1)):
            kind.extend(((rx + across, ry, rw, rh), what) for (rx, ry, rw, rh), what in found)
        first = last
    return placed, headings, y + longest


def lower(blocks, y, width, columns):
    """in_rows or in_columns, whichever is less tall."""
    return min((make(blocks, y, width, columns) for make in (in_rows, in_columns)), key=lambda made: round(made[2], 6))


def doc_rows_for(count):
    """How many rows the menu makes room for, with count documents open (DOC_COLUMNS to a row)."""
    return min(max(-(-int(count) // DOC_COLUMNS), MIN_DOC_ROWS), MAX_DOC_ROWS)


def doc_scroll(current, scroll, rows):
    """The first row shown (scroll) so that document `current` is among the `rows` rows shown."""
    row = current // DOC_COLUMNS
    if current < 0 or scroll <= row < scroll + rows:
        return scroll
    return row if row < scroll else row - rows + 1


def strip_rows(widths, room):
    """Things side by side, each as wide as its name needs (widths) and an equal share of what is left of `room`:
    [[(x, width), ...] for each row]. More than one row only when they need more than the room (none is cut)."""
    rows, used = [[]], 0.0
    for width in widths:
        width = min(width, room)
        if rows[-1] and used + GAP + width > room + 1e-9:
            rows.append([])
            used = 0.0
        used += width + (GAP if rows[-1] else 0.0)
        rows[-1].append(width)
    out = []
    for row in rows:
        more = (room - sum(row) - (len(row) - 1) * GAP) / len(row) if row else 0.0
        x, placed = 0.0, []
        for width in row:
            placed.append((x, width + more))
            x += width + more + GAP
        out.append(placed)
    return out


class Menu:
    """The ≡ menu's buttons for what is open now, one row for each kind of thing: the open designs side by side
    (DOC_COLUMNS to a row), quick access, the workspaces, the toolbar tabs, what VR is switched with (Reset to true
    size, Passthrough, Hologram, the AI panel) and the pages (the navigation bar, VR's settings, the messages) with
    Close VR.

    docs: the document tabs' names (Home included, in the tabs' order), current_doc: the index of
    the one in front; workspaces / tabs: [(id, label)], current_workspace / current_tab: ids;
    hologram: on; key: the green-screen colour (r, g, b) 0-255, None with keying off (the VR page's button shows
    it); doc_rows: room for this many rows of documents (doc_rows_for by default; scroll: the first one shown);
    note: one dim line beside WORKSPACE ("" none); ai: the AI panel shows (its button is ticked); passthrough: None where the headset cannot show the
    real room (no button), else whether it shows (ticked)."""

    def __init__(self, docs, current_doc, workspaces, current_workspace, tabs, current_tab, hologram=False,
                 key=None, doc_rows=None, scroll=0, note="", ai=False, passthrough=None):
        docs = list(docs)
        self.doc_rows = doc_rows_for(len(docs)) if doc_rows is None else max(1, int(doc_rows))
        self.scroll_limit = max(0, -(-len(docs) // DOC_COLUMNS) - self.doc_rows)
        self.scroll = min(max(int(scroll), 0), self.scroll_limit)
        self.width = MENU_W
        self.buttons = []
        self.headers = []  # (rect, text)
        self.notes = []  # (rect, text): dim lines
        self.inner = inner = MENU_W - 2 * PAD
        y = PAD
        # the document tabs, each with its x
        across = DOC_COLUMNS if len(docs) >= DOC_COLUMNS else 2
        width = (inner - (across - 1) * GAP) / across
        for k in range(self.doc_rows * across):
            row, col = divmod(k, across)
            i = self.scroll * across + k
            if i < len(docs):
                x, top = PAD + col * (width + GAP), y + row * (ROW_M + GAP)
                self._add((x, top, width - ROW_M, ROW_M), ("doc", i), docs[i], "doc", i == current_doc)
                self._add((x + width - ROW_M, top, ROW_M, ROW_M), ("doc_close", i), "×", "close")
        y += self.doc_rows * (ROW_M + GAP) - GAP + PAD
        # quick access
        width = (inner - (len(QUICK) - 1) * GAP) / len(QUICK)
        for k, label in enumerate(QUICK):
            action = ("file_menu",) if label == FILE else ("quick", label)
            self._add((PAD + k * (width + GAP), y, width, QUICK_H), action, label, "quick")
        y += QUICK_H + PAD
        self.headers.append(((PAD, y, WORKSPACE_M if note else inner, HEAD_M), tr("WORKSPACE")))
        if note:
            self.notes.append(((PAD + WORKSPACE_M, y, inner - WORKSPACE_M, HEAD_M), str(note)))
        y = self._row(y + HEAD_M, [(("workspace", w), label, "choice", w == current_workspace)
                                   for w, label in workspaces], MENU_COLUMNS) + PAD
        self.headers.append(((PAD, y, inner, HEAD_M), tr("TOOLBAR")))
        y += HEAD_M
        left = iter(tabs)
        for places in strip_rows([len(shown(title)) * TAB_CHAR_M + 2 * TAB_EDGE_M for _t, title in tabs], inner):
            for (x, width), (t, title) in zip(places, left):
                self._add((PAD + x, y, width, ROW_M), ("tab", t), title, "choice", t == current_tab)
            y += ROW_M + GAP
        y += 2 * PAD - GAP
        # what VR is switched with, then the pages and the way out
        switches = [(("reset",), tr("Reset to true size"), "action", False)]
        if passthrough is not None:  # (only where the headset can show the real room)
            switches.append((("passthrough",), PASSTHROUGH_SHORT, "toggle", bool(passthrough)))
        switches.append((("hologram",), tr("Hologram"), "toggle", bool(hologram)))
        switches.append((("ai_panel",), AI_LABEL, "toggle", bool(ai)))  # (as UTILITIES > AI does)
        y = self._row(y, switches, len(switches)) + GAP
        pages = [(("view_page",), VIEW_LABEL, "sub", False), (("vr_page",), VR_PAGE_LABEL, "page", False),
                 (("messages_page",), MESSAGES_LABEL, "sub", False),
                 (("close_vr",), QUIT_LABEL or tr("Close VR"), "action", False)]  # (QUIT_LABEL: a QUEST HOOK)
        y = self._row(y, pages, len(pages)) + PAD
        self.find(("vr_page",)).value = clean_rgb(key)
        self.height = y

    def _add(self, rect, action, label, kind="choice", checked=False, value=None):
        self.buttons.append(Button(rect, action, label, kind, checked, value=value))

    def _row(self, y, entries, columns):
        """entries: [(action, label, kind, checked)], `columns` to a row, all as wide. Returns the last row's end."""
        cell = (self.inner - (columns - 1) * GAP) / columns
        for k, (action, label, kind, checked) in enumerate(entries):
            row, col = divmod(k, columns)
            self._add((PAD + col * (cell + GAP), y + row * (ROW_M + GAP), cell, ROW_M), action, label, kind, checked)
        return y + max(-(-len(entries) // columns), 1) * (ROW_M + GAP) - GAP

    def hit(self, x, y):
        """The button at a spot (metres from the top-left corner), or None."""
        for button in self.buttons:
            if button.contains(x, y):
                return button
        return None

    def find(self, action):
        for button in self.buttons:
            if button.action == action:
                return button
        return None


def page_top(inner, title):
    """A page's first row: Back (as wide as a cell of three to a row) and the page's name. Returns (buttons, headers,
    where the page goes on)."""
    back = (inner - (COLUMNS - 1) * GAP) / COLUMNS
    return ([Button((PAD, PAD, back, ROW_M), ("back",), tr("‹ Back"), "action")],
            [((PAD + back + GAP, PAD, inner - back - GAP, ROW_M), title)], PAD + ROW_M + PAD)


class FileMenu:
    """The ≡ menu's File page: the desktop's File menu in its order, each part between that menu's separators a list of
    its own, side by side (lower: FILE_COLUMNS; or in rows, where that is less tall). Back at the top (the left trigger
    goes back too). entries: [(label, enabled), or None for a separator]; the
    entries' actions are ("file", i), i counting the entries only. The same reading as Menu
    (width, height, buttons, headers, notes, scroll_limit, hit, find). note: one dim line at the end
    ("" none)."""

    def __init__(self, entries, note=""):
        self.width = FILE_W
        self.notes = []
        self.doc_rows = 0
        self.scroll = self.scroll_limit = 0
        inner = FILE_W - 2 * PAD
        self.buttons, self.headers, y = page_top(inner, tr("FILE"))
        blocks, index = [("", [])], 0
        for entry in entries:
            if entry is None:
                blocks.append(("", []))
                continue
            blocks[-1][1].append((index,) + tuple(entry))
            index += 1
        placed, _none, y = lower([block for block in blocks if block[1]], y, inner, FILE_COLUMNS)
        for rect, (index, label, enabled) in placed:
            self.buttons.append(Button(rect, ("file", index), label, "file", enabled=enabled))
        if note:
            self.notes.append(((PAD, y + GAP, inner, LINE_M), str(note)))
            y += GAP + LINE_M
        self.height = y + PAD

    def hit(self, x, y):
        for button in self.buttons:
            if button.contains(x, y):
                return button
        return None

    def find(self, action):
        for button in self.buttons:
            if button.action == action:
                return button
        return None


# -- the ≡ menu's Messages page: what VR's message line said, and Fission's report ----------------

MESSAGES_LABEL = tr("Messages")
MESSAGES_W = FILE_W  # (the File page's width: about 88 characters a line)
MESSAGE_ROWS = 14  # lines shown at once (the right stick over the page scrolls the others)
MESSAGE_LINE_M = 0.014  # a line of the list (SMALL_TEXT_PX, with room between lines)
STAMP_M = 0.052  # the time column ("12:34:56")
MESSAGE_LINES = 3  # lines one message takes at most
SCROLL_LINES = 3  # lines the stick scrolls a step
EMPTY_MESSAGES = tr("Nothing yet: refusals, tool prompts and problems are listed here.")


def message_chars(width_m=MESSAGES_W):
    """Characters a line of the Messages page holds beside its time column (an average letter a
    little over half the text's height)."""
    text_px = (width_m - 2 * PAD - STAMP_M) * PX_PER_M
    return max(int(text_px / (SMALL_TEXT_PX * 0.56)), 10)


class MessagesMenu:
    """The ≡ menu's Messages page: Back at the top (the left trigger goes back too), then the last
    messages (vr_messages.history(): (time, kind, text), newest first), each cut into lines of the
    page's width (at most MESSAGE_LINES), its time beside its first line. MESSAGE_ROWS lines at
    once, from the scroll-th (the right stick scrolls); the page is always as tall. lines: (rect,
    time, text, kind) of the lines shown (kind "empty": the note when there is nothing). The same
    reading as Menu (width, height, buttons, headers, scroll, scroll_limit, hit, find)."""

    def __init__(self, entries, scroll=0):
        from . import vr_messages_core  # (here: it imports vr_room_core, which imports this module)

        self.width = MESSAGES_W
        self.lines = []
        self.doc_rows = 0
        inner = MESSAGES_W - 2 * PAD
        self.buttons, self.headers, y = page_top(inner, MESSAGES_LABEL.upper())
        rows = []
        chars = message_chars()
        for stamp, kind, text in entries:
            for k, line in enumerate(vr_messages_core.wrap(text, chars, MESSAGE_LINES)):
                rows.append((stamp if k == 0 else "", line, kind))
        if not rows:
            rows = [("", line, "empty") for line in vr_messages_core.wrap(EMPTY_MESSAGES, chars, MESSAGE_LINES)]
        self.total = len(rows)
        self.scroll_limit = max(0, len(rows) - MESSAGE_ROWS)
        self.scroll = min(max(int(scroll), 0), self.scroll_limit)
        for k, (stamp, text, kind) in enumerate(rows[self.scroll:self.scroll + MESSAGE_ROWS]):
            self.lines.append(((PAD, y + k * MESSAGE_LINE_M, inner, MESSAGE_LINE_M), stamp, text, kind))
        self.height = y + MESSAGE_ROWS * MESSAGE_LINE_M + PAD

    def hit(self, x, y):
        for button in self.buttons:
            if button.contains(x, y):
                return button
        return None

    def find(self, action):
        for button in self.buttons:
            if button.action == action:
                return button
        return None


# -- the ≡ menu's View page: the desktop's navigation bar ----------------------------------------

VIEW_LABEL = tr("Display & grid")  # the ≡ menu's button that opens the View page
VIEW_TITLE = tr("DISPLAY & GRID")
VIEW_W = 0.42  # three to a row, or two where a name is long ("Wireframe with Visible Edges Only" beside its icon)
VIEW_COLUMNS = 3
VIEW_MAX_H = 0.55  # a page taller than this with its sub-menus in place opens them as pages


def nav_entries(entries, read, path=(), left_out=None):
    """The navigation bar's entries (ribbon_config.NAV_BAR, or a sub-menu of it) as ViewMenu
    takes them: None for a separator, ("sub", label, entries) for a sub-menu, ("item", label,
    enabled, checked, mark) for an entry. read(entry, path) -> (enabled, checked) is what the
    desktop shows for it now (vr_menus: resolved, greyed and ticked as the bar's button or
    drop-down); path: its place in the bar, indices with the separators counted. mark: "choice"
    (one of a sub-menu's choices, ticked when it is the current one: ribbon_config's checked=),
    "toggle" (on or off by itself: toggle=) or None (no tick; checked None). left_out(entry): True
    for one that is not offered here: ("gone",) keeps its place, so the others keep their path."""
    out = []
    for i, entry in enumerate(entries):
        here = path + (i,)
        if entry is None:
            out.append(None)
        elif left_out is not None and left_out(entry):
            out.append(("gone",))
        elif "submenu" in entry:
            out.append(("sub", entry.get("label", ""), nav_entries(entry["submenu"], read, here, left_out)))
        else:
            enabled, checked = read(entry, here)
            mark = "choice" if entry.get("checked") else "toggle" if entry.get("toggle") else None
            checked = None if mark is None or checked is None else bool(checked)
            out.append(("item", entry.get("label", ""), bool(enabled), checked, mark))
    return tuple(out)


def nav_level(entries, path):
    """(path, the entries shown there): the sub-menus opened along path (indices with the
    separators counted); a path that does not lead to a sub-menu: the top ((), entries)."""
    level = entries
    for i in path:
        entry = level[i] if 0 <= i < len(level) else None
        if entry is None or entry[0] != "sub":
            return (), entries
        level = entry[2]
    return tuple(path), level


def view_back(path):
    """Where Back (or the left trigger) goes from the View page at path: (page, path), one
    sub-menu up; from the top, the ≡ menu ("main", ())."""
    path = tuple(path)
    return ("view", path[:-1]) if path else ("main", ())


def name_letters(width_m):
    """How many letters of a name fit in a button of the View page this wide, beside its icon (a letter is about
    0.55 of the text's height)."""
    return int(((width_m - 0.016) * PX_PER_M - 22) / (0.55 * TEXT_PX))


def _leaf(entry):
    """A sub-menu of entries only (no sub-menus in it): shown in place, as a section."""
    return entry[0] == "sub" and all(e is None or e[0] in ("item", "gone") for e in entry[2])


class ViewMenu:
    """The ≡ menu's View page: the desktop's navigation bar (the bar floats over the desktop's
    3D view, so VR never shows it), from the same list (nav_entries of ribbon_config.NAV_BAR) so
    it can never drift from the desktop. Back and the page's name at the top. The page at path
    shows its sub-menu's entries in the bar's order, VIEW_COLUMNS side by side or two where a name needs the
    room (lower: lists side by side or rows; a separator starts a new group, a little apart); a sub-menu of entries only is a section in place (its name as the
    heading: ORBIT, GRID AND SNAPS ...), one holding sub-menus a button that opens it as a page
    (Display Settings). When the sections in place would make the page taller than VIEW_MAX_H,
    every sub-menu of that page opens as a page of its own (inline False).

    style: VR's draw style (a DRAW_STYLES name): the first page ends with a section DRAW STYLE of them, the one
    chosen lit (None: no section).

    Entries: kind "nav", action ("nav", path), value the mark ("toggle": ☑ / ☐; "choice": lit
    when current), checked, enabled; a sub-menu's button: kind "sub", action ("nav_open", path).
    The same reading as Menu (width, height, buttons, headers, scroll_limit, hit, find)."""

    def __init__(self, entries, path=(), style=None):
        self.path, level = nav_level(entries, path)
        names, here = [], entries
        for i in self.path:
            names.append(here[i][1])
            here = here[i][2]
        self.title = tjoin(" › ", [VIEW_TITLE] + [name.upper() for name in names])
        self.width = VIEW_W
        self.doc_rows = 0
        self.scroll = self.scroll_limit = 0
        self.inline = True
        styles = []
        if style is not None and not self.path:
            styles = [(tr("DRAW STYLE"), [(("style", name), label, "nav", True, name == style, "choice")
                                      for name, label, _index in DRAW_STYLES])]
        self._build(level, styles)
        if self.height > VIEW_MAX_H:
            self.inline = False
            self._build(level, styles)

    def _build(self, level, styles):
        inner = VIEW_W - 2 * PAD
        self.buttons, self.headers, y = page_top(inner, self.title)
        blocks = self._blocks(level, self.path) + styles
        cells = [cell for _heading, cells in blocks for cell in cells]
        letters = max([len(shown(label)) + (2 if kind == "sub" or value == "toggle" else 0)
                       for _action, label, kind, _enabled, _checked, value in cells] or [0])
        columns = VIEW_COLUMNS
        if letters > name_letters((inner - (columns - 1) * GAP) / columns):
            columns = 2
        placed, headings, y = lower(blocks, y, inner, columns)
        self.headers += headings
        for rect, (action, label, kind, enabled, checked, value) in placed:
            self.buttons.append(Button(rect, action, label, kind, checked, enabled, value))
        self.height = y + PAD

    def _blocks(self, level, path, heading=""):
        """The entries as groups (in_rows): a separator, or a section shown in place, starts a new one."""
        blocks = [(heading, [])]
        for i, entry in enumerate(level):
            here = path + (i,)
            if entry is None:
                blocks.append(("", []))
            elif entry[0] == "sub" and self.inline and not heading and _leaf(entry):
                blocks += self._blocks(entry[2], here, entry[1].upper()) + [("", [])]
            elif entry[0] == "sub":
                blocks[-1][1].append((("nav_open", here), entry[1], "sub", True, False, None))
            elif entry[0] == "item":
                _kind, label, enabled, checked, mark = entry
                blocks[-1][1].append((("nav", here), label, "nav", enabled, bool(checked), mark))
        return [block for block in blocks if block[1]]

    def hit(self, x, y):
        for button in self.buttons:
            if button.contains(x, y):
                return button
        return None

    def find(self, action):
        for button in self.buttons:
            if button.action == action:
                return button
        return None


# -- the ≡ menu's VR page: the green screen, the skybox, smoothing --------------------------------

VR_COLUMN_W = 0.238  # the VR page's two columns, each room for KEEP_MOVING_LABEL
VR_PAGE_LABEL = tr("VR settings")  # (its page: the green screen, the skybox, smoothing, the controllers)
# Virtual Desktop keys out one colour (its "green screen"); the presets (name, label, colour)
KEY_PRESETS = (
    ("green", tr("Green"), (0, 255, 0)),
    ("blue", tr("Blue"), (0, 0, 255)),
    ("magenta", tr("Magenta"), (255, 0, 255)),
    ("black", tr("Black"), (0, 0, 0)),
)
CHANNELS = ("R", "G", "B")
DEFAULT_KEY = (0, 0, 0)  # (vr_settings' own default, black, when it cannot be read)
DARK_VOID = (0.03, 0.03, 0.04)  # keying off: a plain dark void (0..1)
# (name, label) of what vr_settings offers, when it does not say (the round-2 plan)
SKYBOXES = (("off", tr("Off")), ("gradient", tr("Gradient")), ("vaporwave", "Vaporwave"), ("matrix", "Matrix"),
            ("city", tr("City")))
SMOOTHINGS = (("off", tr("Off")), ("normal", tr("Normal", about="strength")), ("strong", tr("Strong", about="strength")))
# the drawn controllers' size (Luca, 2026-12-13: "a tad bit small"): vr_settings_core's choices
CONTROLLER_SIZES = vr_settings_core.CONTROLLER_SIZES
DEFAULT_CONTROLLER_SIZE = vr_settings_core.DEFAULT_CONTROLLER_SIZE

SLIDER_LABEL_M = 0.016  # "R" left of its slider
SLIDER_NUMBER_M = 0.030  # "255" right of it
SWATCH_M = 0.036  # the colour, beside the three sliders
KNOB_R = 0.005  # the knob's radius (its middle never leaves the slider)
NOTE_M = 0.018  # the line under the sliders: the warning, or what the numbers are for

NOTE_MATCH = tr("Set Virtual Desktop's green screen to these numbers")
NOTE_OFF = tr("Keying off: a plain dark void")
NOTE_PASSTHROUGH_ON = tr("Keying off: passthrough shows your room")
KEEP_MOVING_LABEL = tr("Keep the picture moving while Fission computes")

# Passthrough (where the headset can show the real room: the Quest running Fission itself): the ≡
# menu's row and the VR page's switch (plain words for a beginner)
PASSTHROUGH_LABEL = tr("Passthrough: see your room")
PASSTHROUGH_SHORT = tr("Passthrough")  # (the ≡ menu's button)

# the left stick left / right nudges the highlighted slider by 1; held, again and again
NUDGE_AT = 0.6
NUDGE_LET_GO = 0.3
NUDGE_DELAY_S = 0.45
NUDGE_EVERY_S = 0.08


def clean_rgb(value):
    """(r, g, b) whole numbers 0-255 from numbers (rounded, kept in range) or "#rrggbb"; None
    for anything else."""
    try:
        if isinstance(value, str):
            text = value.strip()
            if len(text) == 7 and text.startswith("#"):
                return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))
            return None
        numbers = [float(v) for v in value]
        if len(numbers) != 3 or any(math.isnan(n) or math.isinf(n) for n in numbers):
            return None
        return tuple(int(min(max(math.floor(n + 0.5), 0), 255)) for n in numbers)
    except (TypeError, ValueError):
        return None


def nudge(rgb, channel, steps):
    """rgb with one channel moved by steps (kept 0-255)."""
    out = list(clean_rgb(rgb) or DEFAULT_KEY)
    out[channel] = int(min(max(out[channel] + int(steps), 0), 255))
    return tuple(out)


def warning_text(conflicts):
    """The VR page's warning for vr_look.key_conflicts(rgb): what of the look is near the key
    (names, or (name, colour) pairs); "" when nothing is."""
    names = []
    for item in conflicts or ():
        if isinstance(item, (tuple, list)) and item:
            item = item[0]
        name = str(item)
        if name and name not in names:
            names.append(name)
    if not names:
        return ""
    more = "…" if len(names) > 3 else ""
    return tr("⚠ Near the key in this look: {colours}", colours=tjoin(", ", names[:3]) + more)


def _label(name):
    return str(name).replace("_", " ").capitalize()


def choices(entries, fallback):
    """[(name, label)] of what vr_settings lists (names, (name, label, ...) tuples, or a dict of
    names); fallback when it lists nothing usable."""
    try:
        if not entries:
            return list(fallback)
        if isinstance(entries, dict):
            entries = list(entries)
        out = []
        for entry in entries:
            if isinstance(entry, (tuple, list)):
                name = str(entry[0])
                out.append((name, str(entry[1]) if len(entry) > 1 and isinstance(entry[1], str) else _label(name)))
            else:
                out.append((str(entry), _label(entry)))
        return out or list(fallback)
    except Exception:
        return list(fallback)


def knob_x(button, value):
    """Where a slider's knob is drawn for value (metres, the menu's x)."""
    x, _y, w, _h = button.rect
    return x + KNOB_R + (w - 2.0 * KNOB_R) * min(max(float(value), 0.0), 255.0) / 255.0


def slider_value(button, x):
    """The value (0-255) of a slider for the laser at x (dragged past an end: that end)."""
    bx, _y, bw, _h = button.rect
    t = (float(x) - bx - KNOB_R) / max(bw - 2.0 * KNOB_R, 1e-9)
    return int(min(max(math.floor(t * 255.0 + 0.5), 0), 255))


class VrMenu:
    """The ≡ menu's VR page (Back, or the left trigger, goes back to the ≡ menu), in two columns side by side: what is
    round the design (YOUR ROOM, GREEN SCREEN, SKYBOX), and the picture and the controllers (the others).

    YOUR ROOM (only where the headset can show it: passthrough not None): Passthrough on / off
    (the whole width: PASSTHROUGH_LABEL, as on the ≡ menu).
    GREEN SCREEN: Keying (on / off: off is a plain dark void), the presets; R, G and B as sliders
    with their numbers (Virtual Desktop's own 0-255, so the two can be matched) and the colour
    beside them; a note line: the warning when the look uses a colour near the key, else what
    the numbers are for (always there: a warning never resizes the page during a drag).
    SKYBOX: vr_settings' skyboxes. SMOOTHING: off, normal, strong.
    PICTURE (only with a VR module that can: keep_moving not None): KEEP_MOVING_LABEL on / off.

    rgb: the key colour 0-255; keying: on; skyboxes / smoothings: [(name, label)]; skybox /
    smoothing: the current names; warning: warning_text(...); focus: the slider (0, 1, 2) the
    stick nudges, or None. The same reading as Menu (width, height, buttons, headers, scroll_limit,
    hit, find); numbers: [(rect, text)] of the sliders' numbers, labels: [(rect, text)] of their
    letters, swatch: its rect, note: (rect, text, is_warning); passthrough: None (not offered) or
    whether it shows."""

    def __init__(self, rgb, keying=True, skybox="off", smoothing=vr_settings_core.DEFAULT_SMOOTHING, skyboxes=SKYBOXES,
                 smoothings=SMOOTHINGS, warning="", focus=None, controller_size=DEFAULT_CONTROLLER_SIZE,
                 controller_fit=(0.0, 0.0), passthrough=None, keep_moving=None):
        self.width = 2 * VR_COLUMN_W + 4 * PAD
        self._left = PAD  # the column being filled
        self.buttons = []
        self.headers = []
        self.numbers = []
        self.labels = []
        self.doc_rows = 0
        self.scroll = self.scroll_limit = 0
        self.rgb = clean_rgb(rgb) or DEFAULT_KEY
        self.keying = bool(keying)
        self.passthrough = None if passthrough is None else bool(passthrough)
        self.keep_moving = None if keep_moving is None else bool(keep_moving)
        inner = VR_COLUMN_W
        cell = (inner - (COLUMNS - 1) * GAP) / COLUMNS
        y = PAD
        self.buttons.append(Button((PAD, y, cell, ROW_M), ("back",), tr("‹ Back"), "action"))
        self.headers.append(((PAD + cell + GAP, y, inner - cell - GAP, ROW_M), VR_PAGE_LABEL.upper()))
        y += ROW_M + PAD
        start = y
        # the real room (only where the headset can show it)
        if self.passthrough is not None:
            self.headers.append(((PAD, y, inner, HEAD_M), tr("YOUR ROOM")))
            y += HEAD_M
            self.buttons.append(Button((PAD, y, inner, ROW_M), ("passthrough",), PASSTHROUGH_LABEL, "toggle",
                                       self.passthrough))
            y += ROW_M + PAD
        # the green screen
        self.headers.append(((PAD, y, inner, HEAD_M), tr("GREEN SCREEN")))
        y += HEAD_M
        self.buttons.append(Button((PAD, y, cell, ROW_M), ("keying",), tr("Keying", about="green screen: the headset makes the chosen colour see-through"), "toggle", self.keying))
        room = inner - cell - GAP
        width = (room - (len(KEY_PRESETS) - 1) * GAP) / len(KEY_PRESETS)
        for k, (name, label, colour) in enumerate(KEY_PRESETS):
            self.buttons.append(Button((PAD + cell + GAP + k * (width + GAP), y, width, ROW_M), ("preset", name), label,
                                       "swatch", colour == self.rgb, value=colour))
        y += ROW_M + GAP
        top = y
        track_x = PAD + SLIDER_LABEL_M + GAP
        swatch_x = PAD + inner - SWATCH_M
        number_x = swatch_x - GAP - SLIDER_NUMBER_M
        track_w = number_x - GAP - track_x
        for i, name in enumerate(CHANNELS):
            self.labels.append(((PAD, y, SLIDER_LABEL_M, ROW_M), name))
            self.buttons.append(Button((track_x, y, track_w, ROW_M), ("rgb", i), name, "slider", focus == i,
                                       value=self.rgb[i]))
            self.numbers.append(((number_x, y, SLIDER_NUMBER_M, ROW_M), str(self.rgb[i])))
            y += ROW_M + GAP
        self.swatch = (swatch_x, top, SWATCH_M, y - GAP - top)
        if warning and self.keying:
            self.note = ((PAD, y, inner, NOTE_M), warning, True)
        else:
            off = NOTE_PASSTHROUGH_ON if self.passthrough else NOTE_OFF
            self.note = ((PAD, y, inner, NOTE_M), NOTE_MATCH if self.keying else off, False)
        y += NOTE_M + PAD
        y = self._grid(y, tr("SKYBOX"), [(("skybox", name), label, name == skybox) for name, label in skyboxes])
        end, y = y, start  # (the second column)
        self._left = PAD + inner + 2 * PAD
        y = self._grid(y, tr("SMOOTHING", about="against the hand's shaking"), [(("smoothing", name), label, name == smoothing) for name, label in smoothings])
        if self.keep_moving is not None:
            self.headers.append(((self._left, y, inner, HEAD_M), tr("PICTURE")))
            y += HEAD_M
            self.buttons.append(Button((self._left, y, inner, ROW_M), ("keep_moving",), KEEP_MOVING_LABEL, "toggle",
                                       self.keep_moving))
            y += ROW_M + PAD
        y = self._grid(y, tr("CONTROLLER SIZE"), [(("controller_size", size), label, abs(size - controller_size) < 1e-9)
                                              for size, label in CONTROLLER_SIZES], 4)
        self.controller_size = controller_size
        y = self._fit_rows(y, vr_settings_core.clean_controller_fit(controller_fit))
        self.height = max(end, y)

    def _fit_rows(self, y, fit):
        """CONTROLLER POSITION (Luca, 2026-12-13: "their location in real space is definitely
        off"): the drawn controllers half a centimetre lower / higher, back / forward a press, on top
        of the runtime's own fix (vr_settings_core.controller_fit_m); the middle button shows how
        far and puts it back to 0."""
        up, forward = fit
        up_cm, forward_cm = ("%+.1f" % cm if cm else "0.0" for cm in (up, forward))
        rows = (("up", (tr("Lower", about="move down"), tr("Up {distance} cm", distance=up_cm), tr("Higher", about="move up"))),
                ("forward", (tr("Back", about="move backwards"), tr("Fwd {distance} cm", distance=forward_cm),
                             tr("Forward", about="move forwards"))))
        inner = VR_COLUMN_W
        self.headers.append(((self._left, y, inner, HEAD_M), tr("CONTROLLER POSITION")))
        y += HEAD_M
        cell = (inner - (COLUMNS - 1) * GAP) / COLUMNS
        for axis, labels in rows:
            for col, (step, label) in enumerate(zip((-1, 0, 1), labels)):
                self.buttons.append(Button((self._left + col * (cell + GAP), y, cell, ROW_M), ("controller_fit", axis, step),
                                           label, "action"))
            y += ROW_M + GAP
        return y - GAP + PAD

    def _grid(self, y, title, entries, columns=COLUMNS):
        inner = VR_COLUMN_W
        self.headers.append(((self._left, y, inner, HEAD_M), title))
        y += HEAD_M
        cell = (inner - (columns - 1) * GAP) / columns
        for k, (action, label, checked) in enumerate(entries):
            row, col = divmod(k, columns)
            self.buttons.append(Button((self._left + col * (cell + GAP), y + row * (ROW_M + GAP), cell, ROW_M), action,
                                       label, "choice", checked))
        rows = (len(entries) + columns - 1) // columns
        return y + rows * (ROW_M + GAP) - GAP + PAD

    def slider_value(self, button, x):
        return slider_value(button, x)

    def hit(self, x, y):
        for button in self.buttons:
            if button.contains(x, y):
                return button
        return None

    def find(self, action):
        for button in self.buttons:
            if button.action == action:
                return button
        return None


class Nudger:
    """The left stick left / right as steps for a slider: past NUDGE_AT one step at once, held
    NUDGE_DELAY_S one more every NUDGE_EVERY_S; back under NUDGE_LET_GO it is let go. A drift
    smaller than NUDGE_AT never steps."""

    def __init__(self):
        self.direction = 0
        self.next_at = 0.0

    def reset(self):
        self.direction = 0

    def update(self, x, now):
        """Steps this frame: -1, 0 or +1."""
        try:
            x, now = float(x), float(now)
        except (TypeError, ValueError):
            return 0
        if self.direction and self.direction * x < NUDGE_LET_GO:
            self.direction = 0
        if not self.direction:
            if abs(x) < NUDGE_AT:
                return 0
            self.direction = 1 if x > 0 else -1
            self.next_at = now + NUDGE_DELAY_S
            return self.direction
        if now >= self.next_at:
            self.next_at += NUDGE_EVERY_S
            if self.next_at < now:
                self.next_at = now + NUDGE_EVERY_S
            return self.direction
        return 0


_MISSING = object()


class Settings:
    """VR's settings as the VR page reads and changes them, through vr_settings (module: the
    module, ctx.settings, or None). The round-2 plan's contracts: background_rgb() /
    set_background_rgb((r, g, b)) 0-255, keying() / set_keying(on), skybox() / set_skybox(name)
    with SKYBOXES, smoothing() / set_smoothing(level). What the module cannot keep (an older
    vr_settings: five named colours, 0..1; or none) is kept here, so the page still works.
    Nothing here raises; errors: what failed (vr_menus reports each once)."""

    def __init__(self, module):
        self.module = module
        self.own = {}
        self.errors = []

    def _fn(self, name):
        module = self.module
        fn = getattr(module, name, None) if module is not None else None
        return fn if callable(fn) else None

    def _call(self, name, *args):
        fn = self._fn(name)
        if fn is None:
            return _MISSING
        try:
            return fn(*args)
        except Exception as exc:
            self.errors.append("%s: %s" % (name, exc))
            return _MISSING

    def _read(self, getter, setter, default, clean, legacy=None):
        if self._fn(setter) is not None:
            value = clean(self._call(getter))
            if value is not None:
                return value
            return self.own.get(setter, default)
        if setter in self.own:
            return self.own[setter]
        if legacy is not None:
            value = legacy()
            if value is not None:
                return value
        return default

    def _write(self, setter, value):
        self.own[setter] = value
        self._call(setter, value)

    @staticmethod
    def _name(value):
        return value if isinstance(value, str) and value else None

    def rgb(self):
        def legacy():  # (vr_settings before round 2: background_rgb() is 0..1)
            value = self._call("background_rgb")
            try:
                return clean_rgb([float(c) * 255.0 for c in value]) if value is not _MISSING else None
            except (TypeError, ValueError):
                return None

        return self._read("background_rgb", "set_background_rgb", DEFAULT_KEY,
                          lambda v: clean_rgb(v) if v is not _MISSING else None, legacy)

    def set_rgb(self, rgb):
        rgb = clean_rgb(rgb)
        if rgb is not None:
            self._write("set_background_rgb", rgb)

    def keying(self):
        return self._read("keying", "set_keying", True, lambda v: bool(v) if v is not _MISSING else None)

    def set_keying(self, on):
        """Keying on or off; on turns passthrough off (they exclude each other)."""
        on = bool(on)
        self._write("set_keying", on)
        if on and self.passthrough():
            self._write("set_passthrough", False)

    def passthrough(self):
        return self._read("passthrough", "set_passthrough", vr_settings_core.DEFAULT_PASSTHROUGH,
                          lambda v: bool(v) if v is not _MISSING and v is not None else None)

    def set_passthrough(self, on):
        """Passthrough on or off; on turns keying off (they exclude each other)."""
        on = bool(on)
        self._write("set_passthrough", on)
        if on and self.keying():
            self._write("set_keying", False)

    def passthrough_offer(self, available):
        """What the ≡ menu shows for passthrough: None where the headset cannot show the real room
        (not offered), else whether it shows (chosen, and no green-screen colour keyed out)."""
        if not available:
            return None
        return vr_settings_core.passthrough_shown(True, self.passthrough(), self.keying())

    def skyboxes(self):
        return choices(getattr(self.module, "SKYBOXES", None) if self.module is not None else None, SKYBOXES)

    def skybox(self):
        return self._read("skybox", "set_skybox", "off", lambda v: self._name(v) if v is not _MISSING else None)

    def set_skybox(self, name):
        self._write("set_skybox", str(name))

    def smoothings(self):
        module = self.module
        for name in ("SMOOTHING_LEVELS", "SMOOTHINGS", "SMOOTHING"):
            entries = getattr(module, name, None) if module is not None else None
            if entries and not callable(entries):
                return choices(entries, SMOOTHINGS)
        return list(SMOOTHINGS)

    def smoothing(self):
        return self._read("smoothing", "set_smoothing", vr_settings_core.DEFAULT_SMOOTHING,
                          lambda v: self._name(v) if v is not _MISSING else None)

    def set_smoothing(self, level):
        self._write("set_smoothing", str(level))

    def keep_moving(self):
        """The picture is kept moving while Fission computes; None: these settings do not know it."""
        if self._fn("set_keep_moving") is None:
            return None
        return self._read("keep_moving", "set_keep_moving", False,
                          lambda v: bool(v) if v is not _MISSING and v is not None else None)

    def set_keep_moving(self, on):
        self._write("set_keep_moving", bool(on))

    def controller_size(self):
        def clean(value):
            if value is _MISSING or value is None:
                return None
            try:
                return float(value)
            except (TypeError, ValueError):
                return None

        return self._read("controller_size", "set_controller_size", DEFAULT_CONTROLLER_SIZE, clean)

    def set_controller_size(self, size):
        self._write("set_controller_size", float(size))

    def controller_fit(self):
        def clean(value):
            if value is _MISSING or value is None:
                return None
            return vr_settings_core.clean_controller_fit(value)

        return self._read("controller_fit", "set_controller_fit", (0.0, 0.0), clean)

    def set_controller_fit(self, fit):
        self._write("set_controller_fit", vr_settings_core.clean_controller_fit(fit))

    def apply(self, ctx):
        """VR shows the settings now: ctx.apply_settings() (it reads them all again) when VR has
        it, else ctx.set_background with the key colour (0..1), or a plain dark void with keying
        off. True when one of them went through."""
        if ctx is None:
            return False
        for name in ("apply_settings", "set_background"):
            try:
                fn = getattr(ctx, name, None)
                if not callable(fn):
                    continue
                if name == "apply_settings":
                    fn()
                else:
                    fn(tuple(c / 255.0 for c in self.rgb()) if self.keying() else DARK_VOID)
                return True
            except Exception as exc:
                self.errors.append("%s: %s" % (name, exc))
        return False
