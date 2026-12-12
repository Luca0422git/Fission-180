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

The palette lies in a flat plane at the controller. In that plane x goes right and y up, in
metres, with the arcs' centre at the controller. Angles: +90 degrees is the top of the palette,
0 straight right, -90 the bottom (the half circle opens to the right of the left hand).

The thumbstick is a selection wheel: tilted past DEAD_ZONE it highlights the tool in that
direction (pushed away = the top, pulled back = the bottom), tilted all the way (FULL_TILT) on a
group it fans that group out, the stick pressed in chooses. Inside the dead zone the highlight
stays, so letting the stick go back to the middle and pressing it chooses what was highlighted.

The ≡ menu (Menu): rows of buttons, top to bottom: the open documents (each with its x), quick
access (Home, File, New, Open, Save, Undo, Redo: Luca's sketch 3), the workspaces, the toolbar
tabs, and VR's own section (reset to true size, close VR, Hologram and the draw styles, the
background colour). File turns the menu to its File page (FileMenu): the desktop's File menu
(ribbon_config.FILE_MENU), two to a row, with Back.
Sizes are in metres; with 1600 pixels per metre (the panels' resolution) its text is at least
14 pixels tall, about 9 mm: readable at arm's length.

Pure Python (vr_math only): unit tested in Fission180Tests/unit/test_vr_menus_core.py.
"""

import math

from . import vr_math as vm

PX_PER_M = 1600  # the panels' pixels per metre (vr_panels.Panel's default)

DEAD_ZONE = 0.3  # the stick tilted less than this: nothing changes
FULL_TILT = 0.95  # tilted this far on a group: the group fans out

TOP = math.pi / 2
BOTTOM = -math.pi / 2

# -- sizes of the palette (metres; Luca can have them changed after trying them) ----------------
SLOT_M = 0.020  # arc length a tool's icon gets on its ring
ICON_M = 0.016  # an icon's size (about 26 px)
TOOL_DEPTH = 0.030  # the tools ring's width (inner to outer edge)
MIN_TOOL_RADIUS = 0.075  # the hole round the controller (the controller sits in it)
RING_GAP = 0.004  # between the tools ring and the groups ring
GROUP_DEPTH = 0.022  # the groups ring's width (one line of the group's name)
TITLE_CHAR_M = 0.0066  # how wide a capital of a group's name is drawn (TITLE_PX, bold)
SEP_SLOTS = 0.5  # a separator of a drop-down: a gap half a tool wide
FAN_GAP = 0.010  # between the groups ring and a fanned-out group
FAN_DEPTH = 0.030  # the fanned-out tools' ring
FAN_LABEL_M = 0.085  # room for a fanned-out tool's name, written outwards
MARGIN = 0.006  # round the palette's picture
LIFT = (0.0, 0.03, 0.0)  # the arcs' centre: a little above the controller's grip

# -- the ≡ menu ----------------------------------------------------------------------------------
TEXT_PX = 15  # button text (px at PX_PER_M: about 9.4 mm tall)
SMALL_TEXT_PX = 14  # section names, quick-access captions
TITLE_PX = 14  # the palette's group names (bold)
MENU_W = 0.26
PAD = 0.006
ROW_M = 0.026
GAP = 0.003
HEAD_M = 0.016
QUICK_H = 0.040
COLUMNS = 3
MIN_DOC_ROWS = 2
MAX_DOC_ROWS = 5
MENU_GAP = 0.05  # from the controller to the menu's left edge
MENU_TOP = 0.10  # the menu's top edge above the controller

# quick access: labels of ribbon_config.QUICK_ACCESS, and File (the desktop's quick-access Menu
# button holds it; here it opens the File page)
QUICK = ("Home", "File", "New", "Open", "Save", "Undo", "Redo")
FILE = "File"
FILE_W = 0.40  # the File page: two to a row, room for "Project and Recovery Settings"
FILE_COLUMNS = 2

# FreeCAD's Std_DrawStyle entries (CommandView.cpp: 0 As Is, 2 Wireframe, 3 Hidden Line,
# 5 Shaded, 6 Flat Lines): (name, what the menu says, the command's index)
DRAW_STYLES = (
    ("as_is", "As is", 0),
    ("shaded", "Shaded", 5),
    ("wireframe", "Wireframe", 2),
    ("flat_lines", "Flat lines", 6),
    ("hidden_line", "Hidden line", 3),
)

# The void's colours (Luca's R1: Virtual Desktop keys one colour out; the plan's vr_settings
# list): (name, what the menu says, (r, g, b) 0..1)
BACKGROUNDS = (
    ("black", "Black", (0.0, 0.0, 0.0)),
    ("green", "Green", (0.0, 1.0, 0.0)),
    ("blue", "Blue", (0.0, 0.0, 1.0)),
    ("magenta", "Magenta", (1.0, 0.0, 1.0)),
    ("white", "White", (1.0, 1.0, 1.0)),
)


def background_rgb(name):
    for key, _label, rgb in BACKGROUNDS:
        if key == name:
            return rgb
    return None


def background_name(rgb):
    """The name of a background colour (r, g, b), or None when it is none of them."""
    try:
        for key, _label, value in BACKGROUNDS:
            if all(abs(float(a) - b) < 0.02 for a, b in zip(tuple(rgb)[:3], value)):
                return key
    except Exception:
        pass
    return None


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


def _title_slots(title):
    return int(math.ceil(len(title or "") * TITLE_CHAR_M / SLOT_M - 1e-9))


def palette_layout(groups):
    """groups: [(title, [labels of its pinned tools])] in the ribbon's order. Each group gets as
    many slots as it has tools (at least one, more when its name needs them); its tools sit in
    the middle of them. The half circle is shared out by slots; the tools ring lies far enough
    out that a slot is SLOT_M long (never nearer than MIN_TOOL_RADIUS)."""
    units = [max(len(tools), _title_slots(title), 1) for title, tools in groups]
    total = float(sum(units))
    mid = max(MIN_TOOL_RADIUS + TOOL_DEPTH / 2.0, total * SLOT_M / math.pi)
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

    def fan(self):
        """The fanned-out group's ring, or None."""
        return self.fans[self.fanned] if self.fanned is not None else None

    def radius(self):
        """How far out the palette reaches now."""
        fan = self.fan()
        return fan.reach if fan is not None else self.layout.radius

    def max_radius(self):
        """How far out it can reach (any group fanned out)."""
        return max([self.layout.radius] + [f.reach for f in self.fans if f.slots])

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

    def stick(self, stick):
        """The stick this frame. Returns "fan" when a full tilt fanned a group out, "highlight"
        when the highlight moved, else None (in the dead zone the highlight stays)."""
        magnitude, angle = stick_angle(stick)
        if magnitude < DEAD_ZONE:
            return None
        fan = self.fan()
        if fan is None and magnitude > FULL_TILT:
            group = self.layout.groups.nearest(angle)
            if group is not None:
                self.fanned = group.index
                fan = self.fan()
                slot = fan.nearest(angle) if fan.slots else None
                self.highlight = ("item", self.fanned, slot.index) if slot is not None else None
                return "fan"
        if fan is not None:
            slot = fan.nearest(angle)
            target = ("item", self.fanned, slot.index) if slot is not None else None
        else:
            slot = self._tool_towards(angle)
            target = ("tool", slot.index) if slot is not None else None
        if target is None or target == self.highlight:
            return None
        self.highlight = target
        return "highlight"


# -- controller space ----------------------------------------------------------------------------

_S = math.sqrt(0.5)
# Without a head to face: the palette's plane faces up and back (towards the eyes of someone
# looking down at their left hand), its x to the controller's right, its top forward.
DEFAULT_FRAME = (LIFT, vm.from_axes((1.0, 0.0, 0.0), (0.0, _S, -_S), (0.0, _S, _S)))


def palette_frame(grip, head_position):
    """Where the palette's plane lies in the left controller's space when it opens: its centre
    a little above the grip, facing the head (upright, no roll) as it was at that moment; then
    it moves with the controller. grip: the left grip pose in the room; head_position: the
    head's position in the room. Either missing: DEFAULT_FRAME."""
    if grip is None or head_position is None:
        return DEFAULT_FRAME
    centre = vm.pose_apply(grip, LIFT)
    if vm.length(vm.sub(head_position, centre)) < 1e-6:
        return DEFAULT_FRAME
    turn = vm.billboard(centre, head_position)
    return (LIFT, vm.qnormalized(vm.qmul(vm.qconj(grip[1]), turn)))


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


def arc_poses(n, radius, frame=DEFAULT_FRAME):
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
    "choice", "toggle", "action", "swatch", "file" (an entry of the File page); checked: shown as
    the current choice; enabled: False shows it greyed (it does nothing)."""

    __slots__ = ("rect", "action", "label", "kind", "checked", "enabled")

    def __init__(self, rect, action, label, kind="choice", checked=False, enabled=True):
        self.rect, self.action, self.label, self.kind, self.checked = rect, action, label, kind, checked
        self.enabled = bool(enabled)

    def contains(self, x, y):
        bx, by, bw, bh = self.rect
        return bx <= x <= bx + bw and by <= y <= by + bh

    def __repr__(self):
        return "Button(%r)" % (self.action,)


def doc_rows_for(count):
    """How many document rows the menu makes room for, with count documents open."""
    return min(max(count, MIN_DOC_ROWS), MAX_DOC_ROWS)


class Menu:
    """The ≡ menu's buttons for what is open now.

    docs: the document tabs' names (Home included, in the tabs' order), current_doc: the index of
    the one in front; workspaces / tabs: [(id, label)], current_workspace / current_tab: ids;
    hologram: on; style: a DRAW_STYLES name; background: a BACKGROUNDS name; doc_rows: room for
    this many documents (doc_rows_for by default; scroll: the first one shown)."""

    def __init__(self, docs, current_doc, workspaces, current_workspace, tabs, current_tab, hologram=False,
                 style="as_is", background="black", doc_rows=None, scroll=0):
        docs = list(docs)
        self.doc_rows = doc_rows_for(len(docs)) if doc_rows is None else max(1, int(doc_rows))
        self.scroll_limit = max(0, len(docs) - self.doc_rows)
        self.scroll = min(max(int(scroll), 0), self.scroll_limit)
        self.width = MENU_W
        self.buttons = []
        self.headers = []  # (rect, text)
        inner = MENU_W - 2 * PAD
        y = PAD
        # the document tabs, each with its x
        for k in range(self.doc_rows):
            i = self.scroll + k
            if i < len(docs):
                self._add((PAD, y, inner - ROW_M - GAP, ROW_M), ("doc", i), docs[i], "doc", i == current_doc)
                self._add((MENU_W - PAD - ROW_M, y, ROW_M, ROW_M), ("doc_close", i), "×", "close")
            y += ROW_M + GAP
        y += PAD - GAP
        # quick access
        width = (inner - (len(QUICK) - 1) * GAP) / len(QUICK)
        for k, label in enumerate(QUICK):
            action = ("file_menu",) if label == FILE else ("quick", label)
            self._add((PAD + k * (width + GAP), y, width, QUICK_H), action, label, "quick")
        y += QUICK_H + PAD
        y = self._grid(y, "WORKSPACE", [(("workspace", w), label, "choice", w == current_workspace)
                                        for w, label in workspaces])
        y = self._grid(y, "TOOLBAR", [(("tab", t), title, "choice", t == current_tab) for t, title in tabs])
        # VR's own section
        self.headers.append(((PAD, y, inner, HEAD_M), "VR"))
        y += HEAD_M
        cell = (inner - (COLUMNS - 1) * GAP) / COLUMNS
        self._add((PAD, y, 2 * cell + GAP, ROW_M), ("reset",), "Reset to true size", "action")
        self._add((PAD + 2 * (cell + GAP), y, cell, ROW_M), ("close_vr",), "Close VR", "action")
        y += ROW_M + GAP
        views = [(("hologram",), "Hologram", "toggle", bool(hologram))]
        views += [(("style", name), label, "choice", name == style) for name, label, _i in DRAW_STYLES]
        for k, (action, label, kind, checked) in enumerate(views):
            row, col = divmod(k, COLUMNS)
            self._add((PAD + col * (cell + GAP), y + row * (ROW_M + GAP), cell, ROW_M), action, label, kind, checked)
        y += ((len(views) + COLUMNS - 1) // COLUMNS) * (ROW_M + GAP)
        self.headers.append(((PAD, y, cell, ROW_M), "Background"))
        swatch = (inner - cell - GAP - (len(BACKGROUNDS) - 1) * GAP) / len(BACKGROUNDS)
        for k, (name, label, _rgb) in enumerate(BACKGROUNDS):
            x = PAD + cell + GAP + k * (swatch + GAP)
            self._add((x, y, swatch, ROW_M), ("background", name), label, "swatch", name == background)
        y += ROW_M + PAD
        self.height = y

    def _add(self, rect, action, label, kind="choice", checked=False):
        self.buttons.append(Button(rect, action, label, kind, checked))

    def _grid(self, y, title, entries):
        inner = MENU_W - 2 * PAD
        self.headers.append(((PAD, y, inner, HEAD_M), title))
        y += HEAD_M
        cell = (inner - (COLUMNS - 1) * GAP) / COLUMNS
        for k, (action, label, kind, checked) in enumerate(entries):
            row, col = divmod(k, COLUMNS)
            self._add((PAD + col * (cell + GAP), y + row * (ROW_M + GAP), cell, ROW_M), action, label, kind, checked)
        rows = (len(entries) + COLUMNS - 1) // COLUMNS
        return y + rows * (ROW_M + GAP) - GAP + PAD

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


class FileMenu:
    """The ≡ menu's File page: the desktop's File menu in its order, FILE_COLUMNS to a row; each
    part between the desktop menu's separators starts a new row, a little apart. Back at the top
    (the left trigger goes back too). entries: [(label, enabled), or None for a separator]; the
    entries' actions are ("file", i), i counting the entries only. The same reading as Menu
    (width, height, buttons, headers, scroll_limit, hit, find)."""

    def __init__(self, entries):
        self.width = FILE_W
        self.buttons = []
        self.headers = []
        self.doc_rows = 0
        self.scroll = self.scroll_limit = 0
        inner = FILE_W - 2 * PAD
        cell = (inner - (FILE_COLUMNS - 1) * GAP) / FILE_COLUMNS
        y = PAD
        back = (inner - (COLUMNS - 1) * GAP) / COLUMNS  # (as wide as a cell of the ≡ menu)
        self.buttons.append(Button((PAD, y, back, ROW_M), ("back",), "‹ Back", "action"))
        self.headers.append(((PAD + back + GAP, y, inner - back - GAP, ROW_M), "FILE"))
        y += ROW_M + PAD
        col, index, apart = 0, 0, False
        for entry in entries:
            if entry is None:
                if col:  # a separator: the next part starts a new row...
                    y += ROW_M + GAP
                    col = 0
                apart = index > 0  # ... a little apart
                continue
            if apart:
                y += PAD - GAP
                apart = False
            label, enabled = entry
            self.buttons.append(Button((PAD + col * (cell + GAP), y, cell, ROW_M), ("file", index), label, "file",
                                       enabled=enabled))
            index += 1
            col += 1
            if col == FILE_COLUMNS:
                y += ROW_M + GAP
                col = 0
        if col:
            y += ROW_M + GAP
        self.height = y - GAP + PAD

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
