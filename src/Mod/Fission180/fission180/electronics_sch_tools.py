# SPDX-License-Identifier: LGPL-2.1-or-later
"""The schematic editor's tools: what the pointer does (electronics_canvas.Tool). They change the design only through the
page (electronics_sch_ui.SchematicPage.do), which makes each step one undo step.

As in Fusion: a part stays on the pointer for the next one until Esc, a right click turns it and a middle click turns it over; a net
goes corner by corner, a right click takes the other way round the corner, a click on a pin or a net ends it, a double click ends it in
the open; Backspace or Ctrl+Z takes back the last corner."""

import copy
import time

from . import electronics_draw as draw
from . import electronics_sch_draw as sch_draw
from .compat import QtCore, QtGui
from .ecad import annotate, netlist, place, sch_ops
from .ecad import model as m
from .electronics_canvas import ALT, CTRL, SHIFT, Tool
from .i18n import tr

G = 1_270_000
CELL = 5_080_000


# ------------------------------------------------------------------------------------------------- where things join
class Targets:
    """Where a wire can join on a sheet, quick to ask while the pointer moves."""

    def __init__(self, design, sheet):
        here = sch_ops.sheet_of(design, sheet)
        self.ends = sch_ops.attached(design, sheet)
        self.wires = here.wires
        self.lines = netlist.Lines(list(enumerate(here.wires)))
        self.cells = {}
        self.ways = {}  # {(x, y): (dx, dy)}: from a pin's end away from its part
        for spot in self.ends:
            self.cells.setdefault((spot[0] // CELL, spot[1] // CELL), []).append(spot)
        for symbol in here.symbols:
            drawn = netlist.drawing(design.schematic, symbol)
            if drawn is None:
                continue
            matrix = place.symbol_matrix(symbol)
            for pin, x, y in place.pins_of(symbol, drawn):
                c, s = place.cos_sin(pin.angle)
                way = (round(-(matrix[0] * c + matrix[2] * s)), round(-(matrix[1] * c + matrix[3] * s)))
                self.ways[(x, y)] = way
        for box in here.sheets:
            for pin in box.pins:
                c, s = place.cos_sin(pin.angle)
                self.ways[(pin.x, pin.y)] = (round(c), round(-s))
        self.pins = [spot for spot, there in self.ends.items() if any(k in ("pin", "sheet_pin") for k, _o in there)]
        self.bodies = [sch_ops.body_of(design, one) for one in here.symbols] + [(b.x, b.y, b.x + b.width, b.y + b.height) for b in here.sheets]

    def end(self, x, y, reach):
        """The nearest end of something within `reach`, or None."""
        best, found = reach * reach, None
        for cx in range(int((x - reach) // CELL), int((x + reach) // CELL) + 1):
            for cy in range(int((y - reach) // CELL), int((y + reach) // CELL) + 1):
                for spot in self.cells.get((cx, cy), ()):
                    far = (spot[0] - x) ** 2 + (spot[1] - y) ** 2
                    if far <= best:
                        best, found = far, spot
        return found

    def through(self, x, y):
        """The wires through a point."""
        return [self.wires[n] for n in self.lines.at(x, y)]

    def kind(self, x, y):
        """What is there to join: "pin", "wire", "bus", "label" or ""."""
        kinds = {k for k, _one in self.ends.get((x, y), ())}
        if kinds & {"pin", "sheet_pin"}:
            return "pin"
        there = self.through(x, y)
        if any(not one.bus for one in there):
            return "wire"
        if "label" in kinds or "entry" in kinds:
            return "label"
        return "bus" if there else ""


def aim(page, x, y, mods=frozenset(), wires=True):
    """((x, y), what is there to join) of a pointer at (x, y): a pin's or a wire's end that is near, else the grid."""
    canvas, targets = page.canvas, page.targets
    if SHIFT not in mods:
        spot = targets.end(x, y, min(canvas.reach * 1.6 / canvas.view.scale, 2 * G))
        if spot is not None:
            return spot, targets.kind(*spot)
    put = canvas.grid.put(x, y, ALT in mods)
    kind = targets.kind(*put)
    if kind or not wires:
        return put, kind
    reach = canvas.reach / canvas.view.scale
    if reach < canvas.grid.step:  # (a wire that is not on the grid)
        for found in canvas.pick(x, y, only=lambda key: isinstance(key, str)):
            wire = page.thing(found)
            if isinstance(wire, m.Wire):
                (x1, y1), (x2, y2) = wire.points
                if y1 == y2 and y1 != put[1] and min(x1, x2) <= put[0] <= max(x1, x2):
                    return (put[0], y1), "bus" if wire.bus else "wire"
                if x1 == x2 and x1 != put[0] and min(y1, y2) <= put[1] <= max(y1, y2):
                    return (x1, put[1]), "bus" if wire.bus else "wire"
    return put, ""


def paint_target(painter, view, palette, spot, role="select"):
    """The ring that says: this click joins."""
    k = 1 / view.scale
    painter.setPen(QtGui.QPen(palette.colour(role), 2 * k))
    painter.setBrush(QtCore.Qt.NoBrush)
    painter.drawEllipse(QtCore.QPointF(*spot), 7 * k, 7 * k)


# ------------------------------------------------------------------------------------------------- a trial
def _light(one):
    """A copy whose place, turn and texts can change without touching the first one."""
    made = copy.copy(one)
    for name in ("fields", "pins"):
        many = getattr(one, name, None)
        if many:
            setattr(made, name, [_light(inner) for inner in many])
    if getattr(one, "style", None) is not None:
        made.style = copy.copy(one.style)
    return made


def _shelf(library):
    """The design's library for a trial: what a part that hangs on the pointer brings along is not in the design yet."""
    made = copy.copy(library)
    made.symbols, made.footprints, made.parts = list(library.symbols), list(library.footprints), list(library.parts)
    return made


def trial(design, sheet, chosen=()):
    """A Design with only this sheet, for trying a step out: moving, turning and pasting there leaves `design` alone."""
    here, want = sch_ops.sheet_of(design, sheet), set(chosen)
    copied = copy.copy(here)
    copied.symbols = [_light(one) if one.uid in want else one for one in here.symbols]
    copied.sheets = [_light(one) if one.uid in want else one for one in here.sheets]
    copied.graphics = [_light(one) if one.uid in want else one for one in here.graphics]
    copied.wires = [copy.copy(one) for one in here.wires]
    copied.entries = [copy.copy(one) for one in here.entries]
    copied.labels = [_light(one) for one in here.labels]
    copied.junctions, copied.no_connects = list(here.junctions), [copy.copy(one) for one in here.no_connects]
    made = m.Design(name=design.name, library=_shelf(design.library))
    made.schematic = m.Schematic(root=sheet, sheets={sheet: copied}, symbols=dict(design.schematic.symbols))
    return made


class Ghost:
    """What a step would do to the sheet, painted instead of what is there now."""

    def __init__(self, page):
        self.page = page
        self.items, self.took = [], 0.0

    def clear(self):
        self.items = []
        self.page.canvas.lift(())

    def show(self, chosen, step):
        """`step(design)` is done on a trial: its Did is painted, and what it changes is not painted twice."""
        began = time.perf_counter()
        page = self.page
        design = trial(page.design, page.sheet, chosen)
        did = step(design)
        maker = sch_draw.Sheet(design, page.sheet, page.path)
        self.items = [item for one in did.changed + did.added for item in maker.of(one)]
        gone = [one.uid for one in did.changed + did.removed]
        keys = set(gone) | {("field", uid, f.name) for uid in gone for f in getattr(page.thing(uid), "fields", ())}
        keys |= {pin.uid for uid in gone for pin in getattr(page.thing(uid), "pins", ())}
        page.canvas.lift(keys)
        self.took = time.perf_counter() - began
        return did

    def paint(self, painter, view, palette):
        draw.paint_items(painter, self.items, palette, view.scale)


class PageTool(Tool):
    def __init__(self, page):
        super().__init__(page.canvas)
        self.page = page


# ------------------------------------------------------------------------------------------------- moving
class MoveTool(PageTool):
    """Moves what is chosen, its wires follow. Started by a drag (press comes at once), or by M: then the first click takes
    hold (or takes the thing under it) and the next one puts it down."""

    name = tr("Move")
    keys = ("R", "Space", "X", "Y", "Shift+R")
    WAIT = tr("Move: click what to move")
    GO = tr("Click to put it down; right click or R turns it, middle click or Y turns it over, Esc leaves it")

    def __init__(self, page, uids=(), drag=False):
        super().__init__(page)
        self.uids, self.by_drag = list(uids), drag
        self.hint = self.GO if self.uids else self.WAIT
        self.held_at, self.at, self.turns, self.flips = None, None, 0, ""
        self.ghost = Ghost(page)
        self.shown = None
        self.pressed = False
        self.late = QtCore.QTimer()
        self.late.setSingleShot(True)
        self.late.timeout.connect(self._show)

    def start(self):
        if self.uids and not self.by_drag and self.canvas.at is not None and self.page.box_of(self.uids) is not None:
            self._take(*self.canvas.at)

    def _take(self, x, y):
        """Takes hold: by the thing's own nearest end, so that it comes to lie on the grid."""
        x, y = self.canvas.grid.put(x, y, True)
        self.held_at, self.at = (x, y), (x, y)
        self.say(self.GO)

    def press(self, x, y, mods=frozenset()):
        if self.held_at is not None:
            if not self.by_drag:
                self.move(x, y, mods)
                self.finish()
            return
        if not self.uids:
            found = [key for key in self.canvas.pick(x, y) if self.page.movable(key)]
            if not found:
                return
            self.uids = self.canvas.selection if found[0] in self.canvas.selection else [found[0]]
            self.canvas.choose(self.uids)
        self._take(x, y)
        self.pressed = True

    def move(self, x, y, mods=frozenset()):
        if self.held_at is None:
            self.canvas.hover([key for key in self.canvas.pick(x, y) if self.page.movable(key)])
            return
        hx, hy = self.held_at
        grid = self.canvas.grid
        step = grid.fine if ALT in mods or self._small() else grid.step
        if not grid.snap:
            step = 10_000
        dx, dy = (int(round((v - h) / step)) * step for v, h in ((x, hx), (y, hy)))
        self.at = (hx + dx, hy + dy)
        self._soon()

    def _small(self):
        """Only texts are moved: they need not lie on the grid of the pins."""
        return all(not isinstance(key, str) for key in self.uids)

    def release(self, x, y, mods=frozenset()):
        if self.held_at is None:
            return
        moved = self.at != self.held_at
        if self.by_drag or (self.pressed and moved):
            self.move(x, y, mods)
            self.finish()
        self.pressed = False

    def right(self, x, y, mods=frozenset()):
        if self.held_at is None:
            return False
        self._turn(-1 if SHIFT in mods else 1)
        return True

    def middle(self, x, y, mods=frozenset()):
        if self.held_at is None:
            return False
        self._flip("y")
        return True

    def key(self, name, mods=frozenset()):
        if self.held_at is None:
            return False
        if name in ("R", "Space", "Shift+R"):
            self._turn(-1 if name == "Shift+R" else 1)
        elif name in ("X", "Y"):
            self._flip(name.lower())
        elif name in ("Left", "Right", "Up", "Down"):
            step = self.canvas.grid.step
            dx, dy = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}[name]
            self.at = (self.at[0] + dx * step, self.at[1] + dy * step)
            self._show()
        elif name == "Enter":
            self.finish()
        else:
            return False
        return True

    def _turn(self, way):
        self.turns = (self.turns + (way if not self.flips else -way)) % 4
        self._show()

    def _flip(self, axis):
        if self.flips and self.flips != axis:
            self.turns, self.flips = (self.turns + 2) % 4, ""
        else:
            self.flips = "" if self.flips else axis
        self._show()

    def _step(self, design):
        dx, dy = self.at[0] - self.held_at[0], self.at[1] - self.held_at[1]
        return move_step(design, self.uids, dx, dy, self.turns, self.flips, self.page.sheet)

    def _soon(self):
        if self.ghost.took > 0.05:
            if not self.late.isActive():
                self.late.start(int(min(250, self.ghost.took * 1500)))
        else:
            self._show()

    def _show(self):
        now = (self.at, self.turns, self.flips)
        if self.held_at is None or now == self.shown:
            return
        self.shown = now
        try:
            if self.at == self.held_at and not self.turns and not self.flips:
                self.ghost.clear()
            else:
                self.ghost.show([key if isinstance(key, str) else key[1] for key in self.uids], self._step)
        except sch_ops.NotPossible as exc:
            self.ghost.clear()
            self.canvas.tell(str(exc))
        self.update()

    def finish(self):
        self.late.stop()
        done = self.held_at is not None and (self.at != self.held_at or self.turns or self.flips)
        self.ghost.clear()
        if done:
            self.page.do(tr("Move"), self._step)
        self.held_at, self.at, self.turns, self.flips, self.shown = None, None, 0, "", None
        self.uids = []
        if self.by_drag or not self.page.keep_moving:
            self.canvas.stop(self)
        else:
            self.say(self.WAIT)

    def cancel(self):
        if self.held_at is None:
            return False
        self.late.stop()
        self.ghost.clear()
        self.held_at, self.shown, self.turns, self.flips = None, None, 0, ""
        if self.by_drag:
            return False
        self.uids = []
        self.say(self.WAIT)
        return True

    def stop(self):
        self.late.stop()
        self.ghost.clear()

    def redraw(self):
        gone = [key for key in self.uids if self.page.thing(key if isinstance(key, str) else key[1]) is None]
        if gone:
            self.ghost.clear()
            self.uids = [key for key in self.uids if key not in gone]
            if not self.uids:
                self.held_at = None
                self.say(self.WAIT)

    def paint(self, painter, view, palette):
        self.ghost.paint(painter, view, palette)


def move_step(design, keys, dx, dy, turns, flip, sheet):
    """Move, with turning and turning over, as one Did. Texts (("field", uid, name)) move by themselves."""
    uids = [key for key in keys if isinstance(key, str)]
    texts = [key for key in keys if not isinstance(key, str) and key[1] not in uids]
    did = sch_ops.Did(sheet)
    if texts:
        for _kind, uid, name in texts:
            _join(did, sch_ops.move_field(design, uid, name, dx, dy, turns, sheet))
    if not uids:
        return did
    if flip:
        _join(did, sch_ops.mirror(design, uids, flip, sheet))
    if turns:
        _join(did, sch_ops.turn(design, uids, 90 * turns, sheet))
    if dx or dy:
        _join(did, sch_ops.move(design, uids, dx, dy, sheet))
    return did


def _join(did, more):
    """Two steps as one: what came and went again counts for nothing."""
    for one in more.added:
        if one not in did.added:
            did.added.append(one)
    for one in more.changed:
        if one not in did.added and one not in did.changed:
            did.changed.append(one)
    for one in more.removed:
        if any(one is x for x in did.added):
            did.added = [x for x in did.added if x is not one]
        else:
            did.changed = [x for x in did.changed if x is not one]
            did.removed.append(one)
    did.notes += [text for text in more.notes if text not in did.notes]
    did.board = more.board or did.board
    return did


# ------------------------------------------------------------------------------------------------- placing
class PlaceTool(PageTool):
    """A part on the pointer, one after the other. `what`: a Part, a Symbol, or a name."""

    name = tr("Place Component")
    keys = ("R", "Space", "X", "Y", "Shift+R")

    def __init__(self, page, what, angle=0, mirror=""):
        super().__init__(page)
        self.what, self.angle, self.flipped = what, angle, mirror
        self.unit, self.units, self.reference = 1, 1, None
        self.items, self.pins, self.at = [], [], None
        self.words = getattr(what, "name", what)
        self._make()

    def start(self):
        self._say()
        if self.canvas.at is not None:
            self.move(*self.canvas.at)

    def _say(self):
        if self.units < 2:
            self.say(tr("Click to place {part}; right click or R turns it, middle click or Y turns it over, Esc ends", part=self.words))
        else:
            self.say(tr("Click to place {part}, unit {unit} of {units}; right click or R turns it, middle click or Y turns it over, Esc ends",
                        part=self.words, unit=sch_draw.unit_name(self.unit), units=self.units))

    def _make(self):
        """The picture of it, at (0, 0)."""
        page = self.page
        design = m.Design(library=_shelf(page.design.library))
        design.schematic = m.Schematic(root="s", sheets={"s": m.Sheet()}, symbols=dict(page.design.schematic.symbols))
        placed = sch_ops.place_part(design, self.what, 0, 0, angle=self.angle, mirror=self.flipped, unit=self.unit).thing
        drawn = netlist.drawing(design.schematic, placed)
        self.units = 1 if drawn is None else drawn.units
        path = sch_ops.paths_of(design)[0]
        reference = self.reference
        if reference is None and drawn is not None:
            prefix = annotate.split(netlist.reference_of(placed, path))[0]
            reference = annotate.next_reference(page.design, prefix)
        placed.instances[path] = [reference, self.unit]
        self.placed = placed
        self.pins = [(x, y) for pin, x, y in sch_ops.pin_places(design, placed) if not pin.hidden]
        self.items = sch_draw.Sheet(design, "s", path).of(placed)

    def _again(self):
        self._make()
        if self.at is not None and self.canvas.at is not None:
            self.move(*self.canvas.at)
        self.update()

    def move(self, x, y, mods=frozenset()):
        """The part's first pin comes to lie on the grid: that is where nets go."""
        px, py = self.pins[0] if self.pins else (0, 0)
        gx, gy = self.canvas.grid.put(x + px, y + py, ALT in mods)
        self.at = (gx - px, gy - py)

    def press(self, x, y, mods=frozenset()):
        self.move(x, y, mods)
        x, y = self.at
        did = self.page.do(
            tr("Place Component"), sch_ops.place_part, self.what, x, y, self.page.sheet, self.angle, self.flipped, self.unit, self.reference,
            connects=True,
        )
        if did is None:
            return
        placed = did.thing
        if self.units > 1:
            self.reference = netlist.reference_of(placed, self.page.path)
            free = self.page.free_units(self.reference)
            if free:
                self.unit = free[0]
            else:
                self.unit, self.reference = 1, None
        self._make()
        self._say()

    def right(self, x, y, mods=frozenset()):
        self._turn(-90 if SHIFT in mods else 90)
        return True

    def middle(self, x, y, mods=frozenset()):
        self._flip("y")
        return True

    def key(self, name, mods=frozenset()):
        if name in ("R", "Space", "Shift+R"):
            self._turn(-90 if name == "Shift+R" else 90)
        elif name in ("X", "Y"):
            self._flip(name.lower())
        else:
            return False
        return True

    def _turn(self, degrees):
        self.angle = (self.angle + (degrees if not self.flipped else -degrees)) % 360
        self._again()

    def _flip(self, axis):
        if self.flipped and self.flipped != axis:
            self.angle, self.flipped = (self.angle + 180) % 360, ""
        else:
            self.flipped = "" if self.flipped else axis
        self._again()

    def cancel(self):
        if self.reference is not None:  # (half of its units are placed: the rest is left out)
            self.unit, self.reference = 1, None
            self._make()
            self._say()
            return True
        return False

    def redraw(self):
        try:
            if self.reference is not None and not sch_ops.symbol_called(self.page.design, self.reference):
                self.unit, self.reference = 1, None
            self._make()
        except sch_ops.NotPossible:
            pass

    def paint(self, painter, view, palette):
        if self.at is None:
            return
        painter.save()
        painter.translate(*self.at)
        draw.paint_items(painter, self.items, palette, view.scale, alpha=0.85)
        painter.restore()
        for px, py in self.pins:
            spot = (px + self.at[0], py + self.at[1])
            if self.page.targets.kind(*spot):
                paint_target(painter, view, palette, spot)


# ------------------------------------------------------------------------------------------------- nets
def _hits(targets, chain):
    """How many pins the chain runs over that it does not end on."""
    ends, count = (chain[0], chain[-1]), 0
    for a, b in zip(chain, chain[1:]):
        x1, x2, y1, y2 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        count += sum(1 for x, y in targets.pins if x1 <= x <= x2 and y1 <= y <= y2 and (x, y) not in ends)
    return count


def _clean(targets, chain):
    """Whether the chain keeps off other pins, runs through no symbol and has no corner on a wire that is there."""
    if _hits(targets, chain) or any(targets.through(*spot) for spot in chain[1:-1]):
        return False
    for a, b in zip(chain, chain[1:]):
        x1, x2, y1, y2 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        if any(x1 < box[2] and x2 > box[0] and y1 < box[3] and y2 > box[1] for box in targets.bodies):
            return False
    return True


def ways(targets, start, end, first=None, before=None, step=2 * G):
    """The ways with right angles from `start` to `end`, the best one first: out of a pin the way it points, into one the same,
    over no other pin, with few corners. `first`: "h" or "v": what the pointer's movement asks for; `before`: the point before `start`."""
    (x1, y1), (x2, y2) = start, end
    if x1 == x2 or y1 == y2:
        plain = [[start, end]]
    else:
        plain = []
    mx = round((x1 + x2) / 2 / step) * step if abs(x2 - x1) > step else None
    my = round((y1 + y2) / 2 / step) * step if abs(y2 - y1) > step else None
    chains = plain or [[start, (x2, y1), end], [start, (x1, y2), end]]
    if not plain and mx is not None and mx not in (x1, x2):
        chains.append([start, (mx, y1), (mx, y2), end])
    if not plain and my is not None and my not in (y1, y2):
        chains.append([start, (x1, my), (x2, my), end])
    out, into = targets.ways.get(start), targets.ways.get(end)

    def cost(chain):
        (ax, ay), (bx, by) = chain[0], chain[1]
        go = ((bx > ax) - (bx < ax), (by > ay) - (by < ay))
        (cx, cy), (dx, dy) = chain[-1], chain[-2]
        come = ((dx > cx) - (dx < cx), (dy > cy) - (dy < cy))
        total = 20 * _hits(targets, chain) + 1.5 * len(chain)
        for way, meant in ((go, out), (come, into)):
            if meant is not None and way != meant:
                total += 12 if (way[0], way[1]) == (-meant[0], -meant[1]) else 4
        if before is not None:
            px, py = before
            if (go[0] and (px > ax) - (px < ax) == go[0] and py == ay) or (go[1] and (py > ay) - (py < ay) == go[1] and px == ax):
                total += 30  # (back over the last piece)
        if first and out is None and go[0 if first == "v" else 1]:
            total += 1
        return total

    return sorted(chains, key=cost)


class WireTool(PageTool):
    """Net (and Bus): corner by corner."""

    keys = ("Backspace", "Ctrl+Z", "Space", "Enter")
    BEGIN = {False: tr("Click where the net begins: a pin, a net, or anywhere"), True: tr("Click where the bus begins: a pin, a net, or anywhere")}
    ON = tr("Click the corners, and a pin or a net to end it; right click: the other way round; double click: end here")

    def __init__(self, page, bus=False, start=None):
        super().__init__(page)
        self.bus = bus
        self.name = tr("Bus") if bus else tr("Net")
        self.hint = self.BEGIN[self.bus]
        self.points, self.legs = [], []  # the fixed points, and how many of them each click has added
        self.aim_, self.kind, self.way, self.free = None, "", 0, False
        self.chain, self.pressed, self.first = [], None, None
        self.round = (None, None)  # (from where to where, the way round what stands between)
        if start is not None:
            self.points, self.legs = [tuple(start)], [1]
            self.hint = self.ON

    def move(self, x, y, mods=frozenset()):
        spot, kind = aim(self.page, x, y, mods)
        self.aim_, self.kind = spot, kind
        if self.points:
            px, py = self.points[-1]
            if self.canvas.pixels(x - px, y - py) > 12 and self.first is None:
                self.first = "h" if abs(x - px) >= abs(y - py) else "v"
        self._route()

    def _route(self):
        self.chain = []
        if not self.points or self.aim_ is None or self.aim_ == self.points[-1]:
            return
        start = self.points[-1]
        if self.free:
            self.chain = [start, self.aim_]
            return
        found = ways(self.page.targets, start, self.aim_, self.first, self.points[-2] if len(self.points) > 1 else None)
        if self.kind and not self.bus and not _clean(self.page.targets, found[0]):
            other = self._round(start)
            if other:
                found = [other] + [one for one in found if one != other]
        self.chain = found[self.way % len(found)]

    def _round(self, start):
        """The way to the aim that joins nothing else on its way, or None."""
        asked = (id(self.page.targets), start, self.aim_, self.first)
        if self.round[0] != asked:
            self.round = asked, sch_ops.way(self.page.design, self.page.nets, self.page.sheet, start, self.aim_, self.first or "h")
        return self.round[1]

    def press(self, x, y, mods=frozenset()):
        self.move(x, y, mods)
        self.pressed = (x, y)
        self._fix()

    def release(self, x, y, mods=frozenset()):
        if self.pressed is None:
            return
        px, py = self.pressed
        self.pressed = None
        if self.points and self.canvas.pixels(x - px, y - py) > 3 * self.canvas.slip:  # (drawn by dragging)
            self.move(x, y, mods)
            if self.chain:
                self._fix()

    def _fix(self):
        """A click at the aim."""
        if self.aim_ is None:
            return
        if not self.points:
            self.points, self.legs = [self.aim_], [1]
            self.first, self.way = None, 0
            self.say(self.ON)
            return
        if not self.chain:
            return
        if self.kind and self._ends_here():
            self.points += self.chain[1:]
            self._commit(self.kind)
            return
        self.points += self.chain[1:]
        self.legs.append(len(self.chain) - 1)
        self.chain, self.first, self.way = [], None, 0

    def _ends_here(self):
        return self.kind == "bus" if self.bus and self.kind != "bus" and self.kind != "label" else True

    def double(self, x, y, mods=frozenset()):
        if len(self.points) > 1:
            self._commit("")

    def right(self, x, y, mods=frozenset()):
        if not self.points:
            return False
        self.way += 1
        self._route()
        return True

    def half_done(self):
        return bool(self.points)

    def key(self, name, mods=frozenset()):
        if name in ("Backspace", "Ctrl+Z") and self.points:
            count = self.legs.pop()
            del self.points[len(self.points) - count:]
            if not self.points:
                self.say(self.BEGIN[self.bus])
            self.way, self.first = 0, None
            self._route()
        elif name == "Space" and self.points:
            self.way += 1
            self._route()
        elif name == "Enter" and self.points:
            if self.chain:
                self.points += self.chain[1:]
            if len(self.points) > 1:
                self._commit(self.kind)
        else:
            return False
        return True

    def _commit(self, kind):
        points, self.points, self.legs, self.chain = self.points, [], [], []
        self.way, self.first = 0, None
        self.page.join_net(points, self.bus, kind)
        self.say(self.BEGIN[self.bus])

    def cancel(self):
        if not self.points:
            return False
        self.points, self.legs, self.chain = [], [], []
        self.say(self.BEGIN[self.bus])
        return True

    def redraw(self):
        self._route()

    def paint(self, painter, view, palette):
        role = "bus" if self.bus else "wire"
        width = sch_draw.BUS if self.bus else sch_draw.WIRE
        prims = []
        if len(self.points) > 1:
            prims.append(("line", self.points, width, role))
        items = [draw.Item(None, "wires", prims)] if prims else []
        if items:
            draw.paint_items(painter, items, palette, view.scale, grow=1.0)
        if self.chain:
            draw.paint_items(painter, [draw.Item(None, "wires", [("line", self.chain, width, role)])], palette, view.scale, "ghost", 1.0)
        if self.aim_ is not None and self.kind:
            paint_target(painter, view, palette, self.aim_)


# ------------------------------------------------------------------------------------------------- one click each
class PointTool(PageTool):
    """A click at a pin, a net or a free place: `click(spot, kind, x, y)` does it. `items(spot)`: what hangs on the pointer."""

    def __init__(self, page, name, hint, click, items=None, wires=True, turn=None):
        super().__init__(page)
        self.name, self.hint = name, hint
        self._click, self._items, self._wires, self._turn = click, items, wires, turn
        self.spot, self.kind = None, ""
        self.keys = ("R", "Space") if turn else ()

    def move(self, x, y, mods=frozenset()):
        self.spot, self.kind = aim(self.page, x, y, mods, self._wires)

    def press(self, x, y, mods=frozenset()):
        self.move(x, y, mods)
        self._click(self.spot, self.kind, x, y)

    def right(self, x, y, mods=frozenset()):
        if self._turn is None:
            return False
        self._turn()
        return True

    def key(self, name, mods=frozenset()):
        if self._turn is not None and name in ("R", "Space"):
            self._turn()
            return True
        return False

    def paint(self, painter, view, palette):
        if self.spot is None:
            return
        if self._items is not None:
            draw.paint_items(painter, self._items(self.spot), palette, view.scale, alpha=0.85)
        if self.kind:
            paint_target(painter, view, palette, self.spot)


class PickTool(PageTool):
    """Click a thing: `click(key)`; `may(key)`: which ones count."""

    cursor = QtCore.Qt.PointingHandCursor

    def __init__(self, page, name, hint, click, may, once=False):
        super().__init__(page)
        self.name, self.hint = name, hint
        self._click, self._may, self._once = click, may, once

    def move(self, x, y, mods=frozenset()):
        self.canvas.hover([key for key in self.canvas.pick(x, y) if self._may(key)][:1])

    def press(self, x, y, mods=frozenset()):
        found = [key for key in self.canvas.pick(x, y) if self._may(key)]
        if not found:
            return
        if self._once:
            self.canvas.stop(self)
        self._click(found[0], x, y)


class SplitTool(PageTool):
    """Split: a click takes hold of a wire, the next one says where its new corner goes (or in one drag)."""

    cursor = QtCore.Qt.PointingHandCursor
    keys = ("Space",)
    BEGIN = tr("Click a wire: it gets a corner there")
    ON = tr("Click where the corner goes; right click: the other end goes along; Shift: straight")

    def __init__(self, page):
        super().__init__(page)
        self.name, self.hint = tr("Split"), self.BEGIN
        self.uid, self.side, self.from_, self.at, self.free = None, "b", None, None, False

    def _wire(self):
        one = self.page.thing(self.uid) if self.uid else None
        return one if isinstance(one, m.Wire) else None

    def move(self, x, y, mods=frozenset()):
        if self._wire() is None:
            self.uid = None
            self.canvas.hover([key for key in self.canvas.pick(x, y) if isinstance(self.page.thing(key), m.Wire)][:1])
            return
        self.at, self.free = self.canvas.grid.put(x, y, ALT in mods), SHIFT in mods

    def press(self, x, y, mods=frozenset()):
        if self._wire() is not None:
            self.move(x, y, mods)
            self._done()
            return
        found = [key for key in self.canvas.pick(x, y) if isinstance(self.page.thing(key), m.Wire)]
        if not found:
            return
        self.uid, self.from_ = found[0], (x, y)
        (x1, y1), (x2, y2) = self._wire().points
        self.side = "a" if abs(x - x1) + abs(y - y1) < abs(x - x2) + abs(y - y2) else "b"  # (the shorter part goes along)
        self.canvas.hover([])
        self.say(self.ON)
        self.move(x, y, mods)

    def release(self, x, y, mods=frozenset()):
        if self.from_ is None:
            return
        (px, py), self.from_ = self.from_, None
        if self._wire() is not None and self.canvas.pixels(x - px, y - py) > 3 * self.canvas.slip:  # (in one drag)
            self.move(x, y, mods)
            self._done()

    def _done(self):
        if self.page.split_wire(self.uid, self.at, self.side, self.free):
            self._drop()

    def _drop(self):
        self.uid, self.at, self.from_ = None, None, None
        self.say(self.BEGIN)

    def right(self, x, y, mods=frozenset()):
        if self._wire() is None:
            return False
        self.side = "a" if self.side == "b" else "b"
        return True

    def key(self, name, mods=frozenset()):
        return name == "Space" and self.right(0, 0)

    def half_done(self):
        return self.uid is not None

    def cancel(self):
        if self.uid is None:
            return False
        self._drop()
        return True

    def paint(self, painter, view, palette):
        wire = self._wire()
        if wire is None or self.at is None:
            return
        chain = sch_ops.split_way(wire, *self.at, side=self.side, free=self.free)
        if len(chain) > 2:
            shown = ("line", chain, sch_draw.BUS if wire.bus else sch_draw.WIRE, "bus" if wire.bus else "wire")
            draw.paint_items(painter, [draw.Item(None, "wires", [shown])], palette, view.scale, "ghost", 1.0)


class ShapeTool(PageTool):
    """Decoration: Line (a chain), Rectangle, Circle, Arc; and the box of a sheet. `make(points)` puts it down."""

    keys = ("Backspace", "Ctrl+Z", "Enter")
    HINTS = {
        "line": tr("Click the points; double click or Enter ends it. A line is only a drawing: Net connects"),
        "poly": tr("Click the corners; double click or Enter closes it"),
        "rect": tr("Click two opposite corners"), "circle": tr("Click the middle, then a point on the circle"),
        "arc": tr("Click the beginning, the end, then a point on the arc"),
    }
    NEED = {"rect": 2, "circle": 2, "arc": 3}

    def __init__(self, page, kind, name, make, hint=""):
        super().__init__(page)
        self.kind, self.name, self.make = kind, name, make
        self.hint = hint or self.HINTS[kind]
        self.points, self.at = [], None

    def move(self, x, y, mods=frozenset()):
        self.at = self.snap(x, y, mods)

    def press(self, x, y, mods=frozenset()):
        self.move(x, y, mods)
        if self.points and self.points[-1] == self.at:
            return
        self.points.append(self.at)
        if len(self.points) == self.NEED.get(self.kind, 0):
            self._end()

    def release(self, x, y, mods=frozenset()):
        self.move(x, y, mods)
        if self.kind in ("rect", "circle") and len(self.points) == 1:
            px, py = self.points[0]
            if self.canvas.pixels(x - px, y - py) > 3 * self.canvas.slip and self.at != self.points[0]:
                self.points.append(self.at)
                self._end()

    def double(self, x, y, mods=frozenset()):
        if self.kind in ("line", "poly") and len(self.points) > 1:
            self._end()

    def half_done(self):
        return bool(self.points)

    def key(self, name, mods=frozenset()):
        if name in ("Backspace", "Ctrl+Z") and self.points:
            self.points.pop()
            return True
        if name == "Enter" and len(self.points) > 1 and self.kind in ("line", "poly"):
            self._end()
            return True
        return False

    def _end(self):
        points, self.points = self.points, []
        self.make(points)

    def cancel(self):
        if self.points:
            self.points = []
            return True
        return False

    def drawn(self):
        """The Graphic as it is so far, or None."""
        points = self.points + ([self.at] if self.at is not None and self.points and self.at != self.points[-1] else [])
        if len(points) < 2:
            return None
        kind = self.kind
        if kind == "arc":
            kind, points = ("arc", [points[0], points[2], points[1]]) if len(points) == 3 else ("line", points)
        elif kind == "poly" and len(points) < 3:
            kind = "polyline"
        return m.Graphic(kind="polyline" if kind == "line" else kind, points=points)

    def paint(self, painter, view, palette):
        one = self.drawn()
        if one is not None:
            _behind, front = sch_draw.graphic_prims(one, None, "note")
            draw.paint_items(painter, [draw.Item(None, "notes", front)], palette, view.scale, grow=0.5)


class PasteTool(PageTool):
    """What was copied hangs on the pointer; a click puts it down (`again`: and the next one too)."""

    name = tr("Paste")
    hint = tr("Click to put it down, Esc leaves it")

    def __init__(self, page, clip, name=tr("Paste")):
        super().__init__(page)
        self.name, self.clip = name, clip
        design = trial(page.design, page.sheet)
        for key in sch_ops.LISTS:
            setattr(design.schematic.top, key, [])
        did = sch_ops.paste(design, clip, keep_references=True)
        maker = sch_draw.Sheet(design, page.sheet, page.path)
        self.items = [item for one in did.added for item in maker.of(one)]
        box = draw.join([item.box for item in self.items if item.box]) or (0, 0, 0, 0)
        anchors = [spot for one in did.added for spot in sch_ops._anchors(design, one)]
        middle = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        self.hold = min(anchors, key=lambda p: (p[0] - middle[0]) ** 2 + (p[1] - middle[1]) ** 2) if anchors else (int(middle[0]), int(middle[1]))
        self.shift = None

    def start(self):
        if self.canvas.at is not None:
            self.move(*self.canvas.at)

    def move(self, x, y, mods=frozenset()):
        gx, gy = self.canvas.grid.put(x, y, ALT in mods)
        self.shift = (gx - self.hold[0], gy - self.hold[1])

    def press(self, x, y, mods=frozenset()):
        self.move(x, y, mods)
        did = self.page.do(self.name, sch_ops.paste, self.clip, *self.shift, self.page.sheet, connects=True)
        if did is not None:
            self.page.canvas.choose([one.uid for one in did.added if not isinstance(one, m.Junction)])
        if CTRL not in mods:
            self.canvas.stop(self)

    def paint(self, painter, view, palette):
        if self.shift is None:
            return
        painter.save()
        painter.translate(*self.shift)
        draw.paint_items(painter, self.items, palette, view.scale, alpha=0.8)
        painter.restore()
